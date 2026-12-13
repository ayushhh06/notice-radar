"""Turns a messy notice (text and/or screenshot) into structured data.

Primary: Amazon Bedrock (Nova) through the Converse API.
Fallback: a rule-based parser, so the app still works offline or if Bedrock is unavailable.
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
MODEL_PARAM = os.environ.get("MODEL_PARAM")  # SSM Parameter Store name (deployed)
MODEL_DEFAULT = os.environ.get("MODEL_ID", "apac.amazon.nova-lite-v1:0")
_model_cache = None
USE_BEDROCK = os.environ.get("USE_BEDROCK", "1") == "1"

CATEGORIES = ["exam", "fee", "registration", "event", "scholarship", "placement", "hostel", "general"]

PROMPT = """You read college notices that students receive on WhatsApp, email and notice boards.
Today is {today} (IST). Return ONLY a JSON object, no other text, with these keys:
- title: short title, max 80 characters
- summary: plain-language summary, max 200 characters
- deadline: the date and time the student must act by, ISO 8601 with +05:30 offset, or null if there is none.
  Resolve words like "tomorrow" or "this Friday" using today's date. If only a date is given, use 23:59.
- category: one of {cats}
- branches: list of branch codes the notice applies to (for example "CSE", "ECE", "IT", "ME", "CE", "EE"), or ["ALL"]
- years: list of study years (1 to 4) it applies to, or [] if it applies to everyone
- action: what the student must do, max 120 characters
- room: the room, hall or venue if one is named (for example "Room 204, Block C"), or ""
Notice:
"""

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DATE_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/]*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?['’]?"
    r"(?:[\s,\-/]*(\d{4}))?", re.I)
TIME_RE = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)\b", re.I)
BRANCHES = ["CSE", "CSSE", "IT", "ECE", "EEE", "EE", "ME", "CE", "CSCE", "AIML"]
KEYWORDS = {
    "exam": ["exam", "mid-sem", "end-sem", "test", "admit card", "hall ticket", "backlog"],
    "fee": ["fee", "fees", "payment", "dues", "fine"],
    "registration": ["register", "registration", "enrol", "enroll", "apply", "form"],
    "scholarship": ["scholarship", "stipend"],
    "placement": ["placement", "internship", "campus drive", "recruit", "hiring"],
    "hostel": ["hostel", "mess", "warden"],
    "event": ["workshop", "fest", "seminar", "hackathon", "webinar", "competition"],
}


def model_id():
    """Reads the model from Parameter Store once per Lambda container, so it can change without a redeploy."""
    global _model_cache
    if _model_cache is None:
        _model_cache = MODEL_DEFAULT
        if MODEL_PARAM:
            try:
                import boto3
                _model_cache = boto3.client("ssm").get_parameter(Name=MODEL_PARAM)["Parameter"]["Value"]
            except Exception as exc:  # noqa: BLE001
                print(f"Parameter Store read failed, using default model: {exc}")
    return _model_cache


def now_ist():
    return datetime.now(IST)


def _textract_ocr(image_bytes):
    import boto3
    resp = boto3.client("textract").detect_document_text(Document={"Bytes": image_bytes})
    lines = [b["Text"] for b in resp.get("Blocks", []) if b.get("BlockType") == "LINE" and b.get("Text")]
    return "\n".join(lines).strip()


def extract(text, image_bytes=None, image_format="png"):
    """Returns (fields, method) where method is 'bedrock' or 'rules'."""
    fields = None
    method = "rules"
    if USE_BEDROCK and (text or image_bytes):
        try:
            fields = _bedrock(text, image_bytes, image_format)
            method = "bedrock"
        except Exception as exc:  # noqa: BLE001 - any failure falls back to rules
            print(f"Bedrock extraction failed, using rules: {exc}")
    if fields is None:
        ocr_text = text or ""
        if not ocr_text and image_bytes and USE_BEDROCK:
            try:
                ocr_text = _textract_ocr(image_bytes)
            except Exception as exc:  # noqa: BLE001
                print(f"Textract OCR failed: {exc}")
        fields = _rules(ocr_text)
        return _normalize(fields, ocr_text), method
    return _normalize(fields, text or ""), method


def _bedrock(text, image_bytes, image_format):
    import boto3
    client = boto3.client("bedrock-runtime")
    content = []
    if image_bytes:
        content.append({"image": {"format": image_format, "source": {"bytes": image_bytes}}})
    prompt = PROMPT.format(today=now_ist().strftime("%A, %d %B %Y, %H:%M"), cats=", ".join(CATEGORIES))
    content.append({"text": prompt + (text or "(the notice is in the attached image)")})
    resp = client.converse(
        modelId=model_id(),
        messages=[{"role": "user", "content": content}],
        inferenceConfig={"maxTokens": 600, "temperature": 0},
    )
    out = resp["output"]["message"]["content"][0]["text"]
    start, end = out.find("{"), out.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("model returned no JSON")
    return json.loads(out[start:end + 1])


def _pick_deadline(text, now):
    matches = list(DATE_RE.finditer(text))
    if not matches:
        if "tomorrow" in text.lower():
            d = now + timedelta(days=1)
            return d.replace(hour=23, minute=59, second=0, microsecond=0).isoformat()
        return None

    cues = ("on or before", "before", "by", "due", "deadline", "last date", "closes", "till", "until", "submit", "register")
    best = None
    best_score = -10**9
    for m in matches:
        day, month = int(m.group(1)), MONTHS[m.group(2)[:3].lower()]
        year = int(m.group(3)) if m.group(3) else now.year
        window_after = text[m.end():m.end() + 30]
        t = TIME_RE.search(window_after) or TIME_RE.search(text[max(0, m.start() - 25):m.end() + 40])
        hour, minute = 23, 59
        if t:
            hour = int(t.group(1)) % 12 + (12 if t.group(3).lower() == "pm" else 0)
            minute = int(t.group(2) or 0)
        try:
            dt = datetime(year, month, day, hour, minute, tzinfo=IST)
        except ValueError:
            continue
        if not m.group(3) and dt < now - timedelta(days=1):
            dt = dt.replace(year=year + 1)

        ctx_before = text[max(0, m.start() - 40):m.start()].lower()
        score = 0
        if any(c in ctx_before for c in cues):
            score += 50
        if re.search(r"\bdate\s*:\s*$", ctx_before):
            score -= 40
        if dt >= now - timedelta(hours=12):
            score += 20
        if t:
            score += 5
        if score > best_score:
            best_score = score
            best = dt.isoformat()
    return best


def _rules(text):
    lower = text.lower()
    now = now_ist()
    deadline = _pick_deadline(text, now)

    category = "general"
    for cat, words in KEYWORDS.items():
        if any(w in lower for w in words):
            category = cat
            break

    branches = [b for b in BRANCHES if re.search(rf"\b{b}\b", text)] or ["ALL"]
    years = sorted({int(y) for y in re.findall(r"\b([1-4])(?:st|nd|rd|th)?[\s-]*year", lower)})
    if "final year" in lower:
        years = sorted(set(years) | {4})

    rm = re.search(r"\b(?:room|hall|lab|auditorium|venue)\s*(?:no\.?\s*)?[A-Za-z]?-?\d[\w-]*(?:,?\s*(?:block|building)\s*\w+)?", text, re.I)
    room = rm.group(0).strip(" ,.-")[:60] if rm else ""

    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "Notice")
    return {
        "title": first[:80],
        "summary": " ".join(text.split())[:200],
        "deadline": deadline,
        "category": category,
        "branches": branches,
        "years": years,
        "room": room,
        "action": "Read the notice and act before the deadline." if deadline else "Read the notice.",
    }


def _normalize(f, source_text):
    deadline = f.get("deadline")
    epoch = None
    if deadline:
        try:
            dt = datetime.fromisoformat(str(deadline).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            epoch = int(dt.timestamp())
            deadline = dt.astimezone(IST).isoformat()
        except ValueError:
            deadline = None
    category = f.get("category") if f.get("category") in CATEGORIES else "general"
    branches = [str(b).upper() for b in (f.get("branches") or ["ALL"])] or ["ALL"]
    years = sorted({int(y) for y in (f.get("years") or []) if str(y).isdigit() and 1 <= int(y) <= 4})
    return {
        "title": str(f.get("title") or "Notice")[:80],
        "summary": str(f.get("summary") or source_text)[:240],
        "deadline": deadline,
        "deadline_epoch": epoch,
        "category": category,
        "branches": branches,
        "years": years,
        "action": str(f.get("action") or "")[:140],
        "room": str(f.get("room") or "")[:60],
    }


ASK_PROMPT = """You are Notice Radar, an assistant for a college student (branch {branch}, year {year}).
Today is {today} (IST). Answer using ONLY the notices below. Be brief: at most 5 short lines, plain words,
say deadlines as dates and days left. If nothing matches, say so.
Notices:
{ctx}
Question: {q}"""


def ask(question, notices, profile):
    """Answers a student's question from their open notices. Returns (answer, method)."""
    ctx = "\n".join(
        f"- {n['title']} | due {n.get('deadline') or 'no deadline'} | {n.get('action') or n.get('summary', '')}"
        for n in notices) or "(no open notices)"
    if USE_BEDROCK and notices:
        try:
            import boto3
            prompt = ASK_PROMPT.format(branch=profile.get("branch", "ALL"), year=profile.get("year", "ALL"),
                                       today=now_ist().strftime("%A, %d %B %Y, %H:%M"), ctx=ctx, q=question)
            resp = boto3.client("bedrock-runtime").converse(
                modelId=model_id(), messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": 400, "temperature": 0.2})
            return resp["output"]["message"]["content"][0]["text"].strip(), "bedrock"
        except Exception as exc:  # noqa: BLE001
            print(f"Bedrock ask failed, using rules: {exc}")
    soon = [n for n in notices if n.get("deadline_epoch") and
            0 <= float(n["deadline_epoch"]) - now_ist().timestamp() <= 7 * 86400]
    if not notices:
        return "You have no open notices for your branch and year.", "rules"
    if not soon:
        return "Nothing is due in the next 7 days.", "rules"
    lines = [f"{n['title']} (due {n['deadline'][:16].replace('T', ' ')})" for n in soon[:5]]
    return "Due in the next 7 days:\n" + "\n".join(lines), "rules"
