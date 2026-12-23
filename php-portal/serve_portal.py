"""Optional local proxy for the demo backend (no PHP required)."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import os
import requests

API_URL = os.getenv("ATLAS_API_URL", "http://127.0.0.1:8000").rstrip("/")


class PortalHandler(BaseHTTPRequestHandler):
    def forward(self):
        path = urlsplit(self.path)
        routes = {"GET": {"/", "/forecasts", "/source", "/assets/portal.js", "/assets/portal.css", "/assets/licenses.txt"}, "POST": {"/chat", "/feedback"}}
        if path.path not in routes[self.command]:
            return self.send_error(404)
        size = int(self.headers.get("Content-Length", 0))
        if not 0 <= size <= 65536:
            return self.send_error(413)
        try:
            res = requests.request(self.command, API_URL + path.path, params=path.query,
                                   headers={"Content-Type": "application/json"},
                                   data=self.rfile.read(size) if size else None, timeout=100)
        except requests.RequestException:
            return self.send_error(502)
        self.send_response(res.status_code)
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Content-Type", res.headers.get("Content-Type", "application/json"))
        self.end_headers()
        self.wfile.write(res.content)

    do_GET = do_POST = forward


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8080), PortalHandler).serve_forever()
