"""Run the whole app on your laptop with no AWS account:  python local_server.py
Serves the frontend and the same Lambda handler. Uses Bedrock only if you set AWS credentials
and USE_BEDROCK=1; otherwise the rule-based extractor runs."""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "backend"))
os.environ.setdefault("USE_BEDROCK", "0")
os.environ.setdefault("LOCAL_DIR", os.path.join(HERE, "local_data"))
os.makedirs(os.environ["LOCAL_DIR"], exist_ok=True)

import app  # noqa: E402
import reminders  # noqa: E402

API_PREFIXES = ("/notices", "/me", "/ask", "/health")
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
         ".png": "image/png", ".jpeg": "image/jpeg", ".jpg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


class Handler(BaseHTTPRequestHandler):
    def _api(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        event = {"requestContext": {"http": {"method": self.command}},
                 "rawPath": self.path.split("?")[0], "body": body}
        r = app.handler(event)
        data = r["body"].encode()
        self.send_response(r["statusCode"])
        for k, v in r["headers"].items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _static(self):
        name = "index.html" if self.path in ("/", "") else self.path.split("?")[0].lstrip("/")
        root = os.path.join(HERE, "frontend")
        if name.startswith("uploads/"):
            root, name = os.path.join(os.environ["LOCAL_DIR"], "local_uploads"), name[len("uploads/"):]
        path = os.path.normpath(os.path.join(root, name))
        if not path.startswith(root) or not os.path.isfile(path):
            self.send_error(404)
            return
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._api() if self.path.startswith(API_PREFIXES) else self._static()

    def do_POST(self):
        self._api()

    def do_DELETE(self):
        self._api()

    def do_PUT(self):
        self._api()

    def do_OPTIONS(self):
        self._api()

    def log_message(self, *args):
        pass


def reminder_loop():
    while True:
        time.sleep(60)
        r = reminders.run()
        if r["sent"]:
            print(f"Sent {r['sent']} reminder(s)")


if __name__ == "__main__":
    threading.Thread(target=reminder_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 8000))
    print(f"Notice Radar running at http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
