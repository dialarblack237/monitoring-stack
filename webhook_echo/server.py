"""Webhook echo receiver (standard library only).

POST /<anything>   store + log the JSON body (Alertmanager webhook payload)
GET  /alerts       last stored payloads as JSON (newest last)
GET  /healthz      liveness
Run: python -m webhook_echo.server   (PORT env, default 5001)
"""
from __future__ import annotations

import json
import os
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 1_000_000


class EchoServer(ThreadingHTTPServer):
    def __init__(self, addr, handler=None, keep: int = 100):
        super().__init__(addr, handler or Handler)
        self.received: deque = deque(maxlen=keep)
        self.lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server: EchoServer

    def _send(self, code: int, payload) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            return self._send(200, {"status": "ok"})
        if self.path == "/alerts":
            with self.server.lock:
                return self._send(200, list(self.server.received))
        self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self._send(413, {"error": "payload too large"})
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "invalid JSON"})
        entry = {"path": self.path, "payload": data}
        with self.server.lock:
            self.server.received.append(entry)
        print(json.dumps(entry), flush=True)
        self._send(200, {"status": "received"})

    def log_message(self, fmt, *args):  # keep stdout for payloads only
        pass


def main() -> None:
    port = int(os.environ.get("PORT", "5001"))
    EchoServer(("0.0.0.0", port)).serve_forever()


if __name__ == "__main__":
    main()
