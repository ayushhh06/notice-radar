"""Runs on a schedule (EventBridge) and sends reminders 72h, 24h and 3h before a deadline."""
import json
import os
import re
import time

import store

THRESHOLDS = [72, 24, 3]
TOPIC_ARN = os.environ.get("TOPIC_ARN")


def run(now=None):
    now = now or time.time()
    sent = 0
    for n in store.notices.list_all():
        deadline = n.get("deadline_epoch")
        if n.get("status", "approved") != "approved":  # a person must approve before anything is sent
            continue
        if not deadline or float(deadline) < now:
            continue
        hours_left = (float(deadline) - now) / 3600
        done = {int(x) for x in n.get("reminded", [])}
        due = [t for t in THRESHOLDS if hours_left <= t and t not in done]
        if not due:
            continue
        _notify(n, hours_left)
        n["reminded"] = sorted(done | set(due))
        store.notices.put(n)
        sent += 1
    return {"sent": sent}


def _notify(n, hours_left):
    when = f"{hours_left:.0f} hours" if hours_left < 48 else f"{hours_left / 24:.0f} days"
    subject = re.sub(r"[^\x20-\x7E]", "", f"Notice Radar: {n['title']} - due in {when}")[:99]
    message = (
        f"{n['title']}\n\nDue in about {when} ({n.get('deadline', '')}).\n"
        f"What to do: {n.get('action') or n.get('summary')}\n\nOpen Notice Radar to mark it done."
    )
    _publish(n, subject, message)


def alert_change(n, changes):
    """Tells the students a notice applies to that a deadline or room moved."""
    subject = re.sub(r"[^\x20-\x7E]", "", f"Notice Radar CHANGE: {n['title']}")[:99]
    message = (f"{n['title']}\n\n" + "\n".join(changes) +
               f"\n\nWhat to do: {n.get('action') or n.get('summary')}\n\n"
               "Open Notice Radar and press 'Got it' so the organiser knows you have seen the change.")
    _publish(n, subject, message)


def _publish(n, subject, message):
    branches = n.get("branches") or ["ALL"]
    years = [str(y) for y in n.get("years", [])] or ["ALL"]
    if TOPIC_ARN:
        import boto3
        boto3.client("sns").publish(
            TopicArn=TOPIC_ARN, Subject=subject, Message=message,
            MessageAttributes={
                "branch": {"DataType": "String.Array", "StringValue": json.dumps(branches)},
                "year": {"DataType": "String.Array", "StringValue": json.dumps(years)},
            },
        )
    else:
        print(f"[alert] {subject}\n{message}\n")
