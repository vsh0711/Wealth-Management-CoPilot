"""A small web server for this computer only, built on the standard library.

All model and database work runs on one thread, so one request is answered at a time; the
steps of a running request can be read, and it can be cancelled, meanwhile. Requests from other web
pages are refused: the host and origin must be this server, and changes need JSON.
"""

import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from copilot.console.app import ApiError

HOST = "127.0.0.1"  # never changed by configuration
STATIC_DIR = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
POLICY = ("default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
          "frame-ancestors 'none'")


def static_files(folder: Path = STATIC_DIR) -> dict[str, tuple[bytes, str]]:
    """The built page, read once. Only these exact paths can ever be served."""
    found = {}
    for file in sorted(folder.rglob("*")):
        if file.is_file() and file.suffix in TYPES:
            found["/" + file.relative_to(folder).as_posix()] = (file.read_bytes(),
                                                               TYPES[file.suffix])
    if "/index.html" in found:
        found["/"] = found["/index.html"]
    return found


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, make_console, port: int, max_body: int, files: dict | None = None):
        self.worker = ThreadPoolExecutor(max_workers=1)
        # Models and databases are created on the thread that will use them.
        self.console = self.worker.submit(make_console).result()
        self.files = static_files() if files is None else files
        self.max_body = max_body
        super().__init__((HOST, port), Handler)
        port = self.server_address[1]
        self.hosts = {f"{HOST}:{port}", f"localhost:{port}"}

    def run(self, function, *arguments):
        return self.worker.submit(function, *arguments).result()

    def server_close(self):
        super().server_close()
        self.worker.shutdown(wait=True)


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "copilot-console", ""
    timeout = 30

    def log_message(self, *arguments):
        pass  # prompts and session IDs stay out of the terminal

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                            ("Content-Security-Policy", POLICY),
                            ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value) -> None:
        body = json.dumps(value, ensure_ascii=False, default=str).encode()
        self._send(status, body, "application/json; charset=utf-8")

    def _own_origin(self) -> None:
        if self.headers.get("Host") not in self.server.hosts:
            raise ApiError(403, "wrong_host")
        origin = self.headers.get("Origin")
        if origin is not None and origin.removeprefix("http://") not in self.server.hosts:
            raise ApiError(403, "wrong_origin")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            raise ApiError(403, "wrong_origin")

    def _body(self) -> dict:
        if self.headers.get_content_type() != "application/json":
            raise ApiError(415, "json_needed")
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError as exc:
            raise ApiError(411, "length_needed") from exc
        if not 0 <= length <= self.server.max_body:
            raise ApiError(413, "too_large")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ApiError(400, "invalid_json") from exc
        if not isinstance(body, dict):
            raise ApiError(400, "invalid_json")
        return body

    def _answer(self, handle) -> None:
        try:
            self._own_origin()
            handle()
        except ApiError as exc:
            self._json(exc.status, {"error": exc.code, "detail": exc.detail})
        except Exception:  # the page gets a safe message; the terminal gets the cause
            traceback.print_exc(file=sys.stderr)
            self._json(500, {"error": "internal_error", "detail": ""})

    def do_GET(self):
        self._answer(self._get)

    def do_POST(self):
        self._answer(self._post)

    def _get(self):
        url = urlsplit(self.path)
        parts = [unquote(p) for p in url.path.split("/") if p]
        session = parse_qs(url.query).get("session_id", [""])[0]
        console, run = self.server.console, self.server.run
        if len(parts) == 3 and parts[:2] == ["api", "progress"]:
            return self._json(200, console.progress(parts[2], session))
        if parts == ["api", "meta"]:
            return self._json(200, run(console.meta))
        if parts == ["api", "actions"]:
            return self._json(200, run(console.actions, session))
        if len(parts) == 3 and parts[:2] == ["api", "actions"]:
            return self._json(200, run(console.action, parts[2], session))
        if url.path in self.server.files:
            return self._send(200, *self.server.files[url.path])
        raise ApiError(404, "not_found")

    def _post(self):
        parts = [unquote(p) for p in urlsplit(self.path).path.split("/") if p]
        body = self._body()
        console, run = self.server.console, self.server.run
        if parts == ["api", "ask"]:
            ticket = console.begin(body)
            try:
                return self._json(200, run(console.ask, body))
            finally:
                console.finish(ticket)
        if parts == ["api", "cancel"]:
            return self._json(200, console.cancel(body))
        if parts == ["api", "feedback"]:
            return self._json(200, run(console.feedback, body))
        if len(parts) == 4 and parts[:2] == ["api", "actions"]:
            return self._json(200, run(console.decide, parts[2], parts[3], body))
        raise ApiError(404, "not_found")
