"""Local helper for working on the interface: serves ui/index.html from disk and forwards
API calls to the running stack with the development login added, so the browser does not
ask for it. Development only; binds to 127.0.0.1.

    python3 tools/ui_dev_proxy.py [port]      then open http://127.0.0.1:8765/decisionclock/api/ui
"""
import base64
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TARGET = os.environ.get("SCO_BASE", "http://127.0.0.1:52773")
TOKEN = base64.b64encode(("%s:%s" % (os.environ.get("SCO_USER", "SuperUser"), os.environ.get("SCO_PASSWORD", "SYS"))).encode()).decode()
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui", "index.html")
PREFIX = "/decisionclock/api/"


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def forward(self):
        if self.path.split("?")[0].rstrip("/") == PREFIX + "ui":
            with open(PAGE, "rb") as f:
                return self.answer(200, "text/html; charset=utf-8", f.read())
        if not self.path.startswith(PREFIX):
            # Links that leave the application (the SCO dashboard) open on the stack itself, which asks for its own login.
            self.send_response(302)
            self.send_header("Location", TARGET + self.path)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        length = int(self.headers.get("Content-Length") or 0)
        request = urllib.request.Request(TARGET + self.path, method=self.command, data=self.rfile.read(length) if length else None,
                                         headers={"Authorization": "Basic " + TOKEN, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                self.answer(response.status, response.headers.get("Content-Type", "application/json"), response.read())
        except urllib.error.HTTPError as error:
            with error:
                self.answer(error.code, error.headers.get("Content-Type", "application/json"), error.read())

    do_GET = do_POST = forward

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
