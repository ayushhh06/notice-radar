"""Checks for the backend: python test_local.py"""
import json, os, sys, tempfile
sys.path.insert(0, "backend")
os.environ["USE_BEDROCK"] = "0"
os.environ["LOCAL_DIR"] = tempfile.mkdtemp()
import app, reminders, store

def as_user(sub, admin=False):
    return {"jwt": {"claims": {"sub": sub, "email": f"{sub}@t.dev", "cognito:groups": "[admin]" if admin else ""}}}

def call(user, method, path, body=None):
    ev = {"requestContext": {"http": {"method": method}, "authorizer": user}, "rawPath": path, "body": json.dumps(body or {})}
    r = app.handler(ev)
    return r["statusCode"], json.loads(r["body"])

amy, ben, admin = as_user("amy"), as_user("ben"), as_user("root", True)

# profile
assert call(amy, "PUT", "/me", {"branch": "CSE", "year": "3"})[0] == 200
assert call(amy, "PUT", "/me", {"branch": "XYZ", "year": "3"})[0] == 400
assert call(amy, "GET", "/me")[1]["branch"] == "CSE"

# create + extraction
c, n1 = call(amy, "POST", "/notices", {"text": "3rd year CSE and IT students must complete end-sem exam form registration by 20 Dec 5 pm."})
assert c == 201 and n1["deadline"].startswith("2026-12-20T17:00") and n1["can_delete"] and not n1["official"]
c, n2 = call(amy, "POST", "/notices", {"text": "Hostel fee for 2nd year students is due 18th December 2026."})
c, n3 = call(amy, "POST", "/notices", {"text": "Guest lecture on cloud computing next month. All welcome."})
assert call(amy, "POST", "/notices", {})[0] == 400

# duplicate detection across students
c, dup = call(ben, "POST", "/notices", {"text": "REMINDER: exam form registration for 3rd year CSE, IT closes 20 Dec at 5 pm"})
assert c == 200 and dup["duplicate"] and dup["id"] == n1["id"] and dup["seen_by"] == 2
assert not dup["can_delete"]

# only the owner or an admin may delete; only admins can post official
assert call(ben, "DELETE", f"/notices/{n1['id']}")[0] == 403
c, off = call(admin, "POST", "/notices", {"text": "Library closed on 25 Dec", "official": True})
assert off["official"]
c, n = call(ben, "POST", "/notices", {"text": "Canteen menu changes from 30 Dec", "official": True})
assert not n["official"]

# done state is stored per user
assert call(amy, "POST", "/me/done", {"id": n1["id"], "done": True})[1]["done"] == [n1["id"]]
assert call(ben, "GET", "/me")[1]["done"] == []

# ask: amy has done n1, so it must not be offered
c, a = call(amy, "POST", "/ask", {"question": "What is due this week?"})
assert c == 200 and "exam form" not in a["answer"].lower(), a
print("ask:", a["answer"].replace("\n", " | "))

# reminders fire once per threshold
epoch = n2["deadline_epoch"]
assert reminders.run(now=epoch - 2 * 3600)["sent"] >= 1
assert reminders.run(now=epoch - 2 * 3600)["sent"] == 0
assert call(amy, "POST", "/me/reminders")[0] == 200

# list order: dated first, undated last; delete works for owner
items = call(amy, "GET", "/notices")[1]["notices"]
dated = [i for i in items if i["deadline_epoch"]]
assert items[:len(dated)] == dated
assert call(amy, "DELETE", f"/notices/{n3['id']}")[0] == 200
print("ALL TESTS PASSED")
