"""Notice Radar API: one Lambda behind API Gateway (HTTP API with a Cognito JWT authorizer).
Also handles the scheduled reminder run from EventBridge."""
import base64
import hashlib
import json
import os
import re
import time
import traceback
import uuid

import extractor
import media
import metrics
import reminders
import store

TOPIC_ARN = os.environ.get("TOPIC_ARN")
FRONTEND_BUCKET = os.environ.get("FRONTEND_BUCKET")
HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
}
BRANCHES = {"ALL", "CSE", "CSSE", "IT", "ECE", "EEE", "ME", "CE"}
IMAGE_FORMATS = {"png", "jpeg", "jpg", "webp", "gif"}


class HttpError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status, self.msg = status, msg


def _resp(status, body=None):
    return {"statusCode": status, "headers": HEADERS,
            "body": json.dumps(body if body is not None else {}, default=store.json_default)}


def handler(event, context=None):
    if event.get("source") == "aws.events":  # EventBridge schedule
        result = reminders.run()
        metrics.emit("RemindersSent", result["sent"])
        return result
    http = event.get("requestContext", {}).get("http", {})
    method, path = http.get("method", "GET"), event.get("rawPath", "/")
    if method == "OPTIONS":
        return _resp(204)
    try:
        return _route(event, method, path)
    except HttpError as e:
        return _resp(e.status, {"error": e.msg})
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        metrics.emit("ServerErrors")
        return _resp(500, {"error": "Something went wrong on our side. Try again."})


def _user(event):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if not claims:  # local mode, no login
        return {"sub": "local", "email": "local@demo.test", "admin": True}
    return {"sub": claims["sub"], "email": claims.get("email", ""),
            "admin": "admin" in str(claims.get("cognito:groups", ""))}


def _static(key, content_type):
    if not FRONTEND_BUCKET:
        raise HttpError(404, "Not found.")
    import boto3
    obj = boto3.client("s3").get_object(Bucket=FRONTEND_BUCKET, Key=key)
    return {
        "statusCode": 200,
        "headers": {"Content-Type": content_type, "Cache-Control": "no-store"},
        "body": obj["Body"].read().decode("utf-8"),
    }


def _route(event, method, path):
    if method == "GET" and path in ("/", "/index.html", "/config.js"):
        return _static(
            "config.js" if path == "/config.js" else "index.html",
            "text/javascript; charset=utf-8" if path == "/config.js" else "text/html; charset=utf-8",
        )
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        raise HttpError(400, "Body must be valid JSON.")
    user = _user(event)

    if path == "/health":
        return _resp(200, {"ok": True})
    if path == "/me" and method == "GET":
        return _resp(200, _me_public(_profile(user)))
    if path == "/me" and method == "PUT":
        return _update_profile(user, body)
    if path == "/me/done" and method == "POST":
        return _set_done(user, body)
    if path == "/me/reminders" and method == "POST":
        return _enable_reminders(user)
    if path == "/notices" and method == "GET":
        items = [n for n in store.notices.list_all() if _visible(n, user)]
        items.sort(key=lambda n: (n.get("deadline_epoch") is None, n.get("deadline_epoch") or 0))
        return _resp(200, {"notices": [_public(n, user) for n in items]})
    if path == "/notices" and method == "POST":
        return _create_notice(user, body)
    if path.startswith("/notices/"):
        parts = path.strip("/").split("/")
        nid, action = parts[1], (parts[2] if len(parts) > 2 else "")
        if method == "DELETE" and not action:
            return _delete_notice(user, nid)
        if method == "PUT" and not action:
            return _edit_notice(user, nid, body)
        if method == "POST" and action == "approve":
            return _approve_notice(user, nid)
        if method == "POST" and action == "seen":
            return _mark_seen(user, nid)
    if path == "/ask" and method == "POST":
        return _ask(user, body)
    raise HttpError(404, "Not found.")


# ---------- profile ----------
def _profile(user):
    p = store.users.get(user["sub"]) or {"id": user["sub"], "branch": "ALL", "year": "ALL",
                                         "done": [], "subscribed": False}
    p["email"], p["admin"] = user["email"], user["admin"]
    return p


def _me_public(p):
    return {k: p.get(k) for k in ("email", "branch", "year", "done", "subscribed", "admin")}


def _update_profile(user, body):
    branch, year = str(body.get("branch", "ALL")).upper(), str(body.get("year", "ALL")).upper()
    if branch not in BRANCHES or year not in {"ALL", "1", "2", "3", "4"}:
        raise HttpError(400, "Pick a valid branch and year.")
    p = _profile(user)
    p["branch"], p["year"] = branch, year
    store.users.put(p)
    if p.get("subscribed"):
        _subscribe(p)
    return _resp(200, _me_public(p))


def _set_done(user, body):
    nid, done = str(body.get("id", "")), bool(body.get("done"))
    p = _profile(user)
    ids = [i for i in p.get("done", []) if i != nid]
    if done:
        ids.append(nid)
    p["done"] = ids[-500:]
    store.users.put(p)
    return _resp(200, {"done": p["done"]})


def _enable_reminders(user):
    p = _profile(user)
    if not p["email"]:
        raise HttpError(400, "Your account has no email address.")
    _subscribe(p)
    p["subscribed"] = True
    store.users.put(p)
    msg = ("Check your inbox and confirm the email from AWS to start getting reminders."
           if TOPIC_ARN else "Reminders on (local mode: they print in the server console).")
    return _resp(200, {"message": msg})


def _subscribe(p):
    """Email subscription whose filter policy matches the student's branch and year."""
    if not TOPIC_ARN:
        print(f"[subscribe] {p['email']} branch={p['branch']} year={p['year']}")
        return
    import boto3
    from botocore.exceptions import ClientError
    sns = boto3.client("sns")
    policy = {"FilterPolicy": json.dumps({"branch": [p["branch"], "ALL"], "year": [str(p["year"]), "ALL"]}),
              "FilterPolicyScope": "MessageAttributes"}
    try:
        sns.subscribe(TopicArn=TOPIC_ARN, Protocol="email", Endpoint=p["email"], Attributes=policy)
    except ClientError:
        for page in sns.get_paginator("list_subscriptions_by_topic").paginate(TopicArn=TOPIC_ARN):
            for s in page["Subscriptions"]:
                if s["Endpoint"] == p["email"] and s["SubscriptionArn"].startswith("arn:"):
                    for k, v in policy.items():
                        sns.set_subscription_attributes(SubscriptionArn=s["SubscriptionArn"],
                                                        AttributeName=k, AttributeValue=v)


# ---------- notices ----------
def _matches(n, p):
    branch_ok = p["branch"] == "ALL" or "ALL" in n.get("branches", ["ALL"]) or p["branch"] in n.get("branches", [])
    year_ok = p["year"] == "ALL" or not n.get("years") or int(p["year"]) in [int(y) for y in n["years"]]
    return branch_ok and year_ok


def _visible(n, user):
    """Drafts are only visible to the person who posted them and to admins."""
    return n.get("status", "approved") == "approved" or n.get("added_by") == user["sub"] or user["admin"]


def _public(n, user):
    out = {k: v for k, v in n.items() if k not in ("fingerprint", "image_key", "added_by", "reminded", "acks")}
    out["status"] = n.get("status", "approved")
    out["image_url"] = media.url(n.get("image_key"))
    mine = n.get("added_by") == user["sub"] or user["admin"]
    out["can_delete"] = out["can_edit"] = mine
    acks = n.get("acks", [])
    out["ack_count"], out["acked_by_me"] = len(acks), user["sub"] in acks
    return out


def _fingerprint(f):
    if f.get("deadline_epoch"):
        base = (f"{f['deadline_epoch']}|{f['category']}|{','.join(sorted(f['branches']))}|"
                f"{','.join(str(y) for y in f['years'])}")
    else:
        base = re.sub(r"\W+", "", f["title"].lower())
    return hashlib.sha1(base.encode()).hexdigest()[:16]


def _create_notice(user, body):
    text = (body.get("text") or "").strip()[:6000]
    image_bytes, image_format = None, "png"
    if body.get("image_b64"):
        fmt = (body.get("image_format") or "png").lower()
        image_format = "jpeg" if fmt == "jpg" else fmt
        if image_format not in IMAGE_FORMATS:
            raise HttpError(400, "Use a PNG, JPEG, WEBP or GIF image.")
        image_bytes = base64.b64decode(body["image_b64"])
        if len(image_bytes) > 5_000_000:
            raise HttpError(400, "Image is larger than 5 MB.")
    if not text and not image_bytes:
        raise HttpError(400, "Paste the notice text or add a screenshot.")

    fields, method = extractor.extract(text, image_bytes, image_format)
    fp = _fingerprint(fields)
    for existing in store.notices.list_all():  # same notice already on the board?
        if existing.get("fingerprint") == fp:
            existing["seen_by"] = int(existing.get("seen_by", 1)) + 1
            store.notices.put(existing)
            metrics.emit("DuplicateNotices")
            out = _public(existing, user)
            out["duplicate"] = True
            return _resp(200, out)

    nid = uuid.uuid4().hex[:12]
    notice = {
        "id": nid, "created_at": int(time.time()), "source_text": text, "extracted_by": method,
        "reminded": [], "fingerprint": fp, "seen_by": 1, "added_by": user["sub"],
        "official": bool(body.get("official")) and user["admin"], "status": "pending",
        "version": 0, "acks": [], "history": [], **fields,
    }
    if image_bytes:
        notice["image_key"] = media.put(nid, image_bytes, image_format)
    store.notices.put(notice)
    metrics.emit("NoticesCreated")
    return _resp(201, _public(notice, user))


def _delete_notice(user, nid):
    n = store.notices.get(nid)
    if not n:
        raise HttpError(404, "Notice not found.")
    if n.get("added_by") != user["sub"] and not user["admin"]:
        raise HttpError(403, "Only the person who added a notice, or an admin, can delete it.")
    store.notices.delete(nid)
    return _resp(200, {"deleted": True})


def _owned(user, nid):
    n = store.notices.get(nid)
    if not n or not _visible(n, user):
        raise HttpError(404, "Notice not found.")
    if n.get("added_by") != user["sub"] and not user["admin"]:
        raise HttpError(403, "Only the person who added a notice, or an admin, can change it.")
    return n


def _when(iso):
    return str(iso)[:16].replace("T", " ") if iso else "no deadline"


def _approve_notice(user, nid):
    """A person checks what Radar read, then approves. Nothing is sent before this."""
    n = _owned(user, nid)
    if n.get("status", "approved") != "approved":
        n.update({"status": "approved", "approved_by": user["sub"], "approved_at": int(time.time())})
        store.notices.put(n)
        metrics.emit("NoticesApproved")
    return _resp(200, _public(n, user))


def _edit_notice(user, nid, body):
    """Fix a misread date, or move a deadline or room. Moves on an approved notice send a change alert."""
    n = _owned(user, nid)
    merged = {k: n.get(k) for k in ("title", "summary", "deadline", "category", "branches", "years", "action", "room")}
    for k in ("title", "action", "room", "category", "summary"):
        if k in body:
            merged[k] = str(body[k] or "").strip()
    if "deadline" in body:
        merged["deadline"] = str(body["deadline"]).strip() if body["deadline"] else None
    if "branches" in body:
        merged["branches"] = [str(b).upper() for b in body["branches"]] or ["ALL"]
        if any(b not in BRANCHES for b in merged["branches"]):
            raise HttpError(400, "Pick valid branches.")
    if "years" in body:
        merged["years"] = body["years"]
    fields = extractor._normalize(merged, n.get("source_text", ""))
    if merged["deadline"] and not fields["deadline"]:
        raise HttpError(400, "Could not read that date. Use the date picker.")

    changes = []
    old_epoch, new_epoch = n.get("deadline_epoch"), fields["deadline_epoch"]
    if (old_epoch is None) != (new_epoch is None) or (old_epoch is not None and int(old_epoch) != int(new_epoch)):
        changes.append(f"Deadline moved: {_when(n.get('deadline'))} -> {_when(fields['deadline'])}")
    if (n.get("room") or "") != fields["room"]:
        changes.append(f"Room changed: {n.get('room') or 'none'} -> {fields['room'] or 'none'}")

    n.update(fields)
    n["fingerprint"] = _fingerprint(fields)
    if changes and n.get("status", "approved") == "approved":
        n["version"] = int(n.get("version", 0)) + 1
        n["acks"] = []  # everyone needs to see the new version
        n["last_change"] = "; ".join(changes)
        n["history"] = (n.get("history") or [])[-9:] + [{"at": int(time.time()), "changes": changes}]
        if new_epoch:  # thresholds already passed are not sent again
            left = (float(new_epoch) - time.time()) / 3600
            n["reminded"] = [t for t in reminders.THRESHOLDS if left <= t]
        else:
            n["reminded"] = []
        reminders.alert_change(n, changes)
        metrics.emit("ChangeAlerts")
    store.notices.put(n)
    return _resp(200, _public(n, user))


def _mark_seen(user, nid):
    """A student confirms they have seen the notice or its latest change."""
    n = store.notices.get(nid)
    if not n or not _visible(n, user) or n.get("status", "approved") != "approved":
        raise HttpError(404, "Notice not found.")
    acks = list(n.get("acks", []))
    if user["sub"] not in acks:
        acks.append(user["sub"])
        n["acks"] = acks
        store.notices.put(n)
    return _resp(200, _public(n, user))


def _ask(user, body):
    question = (body.get("question") or "").strip()[:300]
    if not question:
        raise HttpError(400, "Type a question first.")
    p = _profile(user)
    now = time.time()
    open_notices = [n for n in store.notices.list_all()
                    if n.get("status", "approved") == "approved" and _matches(n, p) and n["id"] not in p.get("done", [])
                    and (not n.get("deadline_epoch") or float(n["deadline_epoch"]) >= now)]
    open_notices.sort(key=lambda n: (n.get("deadline_epoch") is None, n.get("deadline_epoch") or 0))
    answer, method = extractor.ask(question, open_notices[:30], p)
    metrics.emit("AskQuestions")
    return _resp(200, {"answer": answer, "extracted_by": method})
