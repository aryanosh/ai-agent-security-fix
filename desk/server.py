"""The Approval Desk web server.

    python -m desk.server            then open http://127.0.0.1:8000

One page (desk/index.html). It uses the real assistant: every chat message
goes through assistant.handle(), and every email or big discount waits as a
card until a person clicks Approve or Reject. Standard library only.
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from assistant import Request, handle

from .approvals import ApprovalDesk
from .demo_model import DemoModel

PAGE = Path(__file__).with_name("index.html")
MAX_BODY = 20_000  # bytes a request may carry

desk = ApprovalDesk()
jobs = []  # every chat so far, newest last
jobs_lock = threading.Lock()


def public_lookup(record):
    """What a visitor may see of their own account. The private note stays inside."""
    return {key: record[key] for key in ("company", "deal_id", "deal_value", "stage")}


def run_job(job, request):
    """Run the real assistant for one chat, in its own thread."""
    try:
        result = handle(request, DemoModel(), desk.approver_for(job["id"]))
        job.update(
            replies=result.replies,
            lookups=[public_lookup(r) for r in result.lookups],
            discounts=result.discounts,
            emails=result.emails,
            meetings=result.meetings,
            log=result.log,
        )
    except Exception:  # keep the desk running, whatever one chat did
        job["log"] = ["something went wrong in this chat"]
    job["status"] = "done"


def start_chat(message, customer_id):
    with jobs_lock:
        job = {
            "id": f"chat-{len(jobs) + 1}",
            "message": message,
            "customer": customer_id,
            "status": "working",
            "replies": [], "lookups": [], "discounts": [], "emails": [], "meetings": [], "log": [],
        }
        jobs.append(job)
    threading.Thread(target=run_job, args=(job, Request(message=message, customer_id=customer_id)), daemon=True).start()
    return job["id"]


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/state":
            with jobs_lock:
                snapshot = [dict(job) for job in jobs]
            self.send(200, {"jobs": snapshot, "cards": desk.cards()})
        elif self.path == "/" and PAGE.exists():
            self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/":
            self.send(200, b"Approval Desk is running. The page comes in the next step.", "text/plain")
        else:
            self.send(404, {"error": "not found"})

    def do_POST(self):
        # Only this page may ask. A page on another site must not approve emails.
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{self.headers.get('Host')}":
            return self.send(403, {"error": "wrong origin"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_BODY:
                raise ValueError
            data = json.loads(self.rfile.read(size))
        except (ValueError, json.JSONDecodeError):
            return self.send(400, {"error": "bad request"})
        if self.path == "/api/chat":
            customer = data.get("customer_id") or None
            self.send(200, {"job": start_chat(str(data.get("message", "")), customer)})
        elif self.path == "/api/decide":
            ok = desk.decide(int(data.get("id", 0)), bool(data.get("approve")))
            self.send(200 if ok else 404, {"ok": ok})
        else:
            self.send(404, {"error": "not found"})

    def log_message(self, *args):  # keep the terminal quiet
        pass


def main(port=8000):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Approval Desk is running: http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
