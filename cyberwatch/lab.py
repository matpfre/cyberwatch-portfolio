"""Tiny loopback-only HTTP demo. No real records or external destinations."""
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from hmac import compare_digest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from secrets import token_hex
from threading import Thread
from time import perf_counter

HOST = "127.0.0.1"
HEADER = "X-CyberWatch-Lab"
MAX_BODY = 512
HISTORY = 60
ACTIONS = {
    "sales": ("GET", "/sales", None),
    "post": ("POST", "/sales", b'{"product":"Caderno demo","amount_cents":2490}'),
    "invalid": ("POST", "/sales", b'{"product":"Caderno demo"}'),
    "analytics": ("GET", "/analytics", None),
}


class DemoSales:
    def __init__(self):
        self.sales: list[dict] = []

    def dispatch(self, method: str, route: str, body: bytes = b"") -> tuple[int, dict]:
        if (method, route) == ("GET", "/analytics"):
            return 200, {"sales": len(self.sales), "revenue_cents": sum(s["amount_cents"] for s in self.sales)}
        if (method, route) == ("GET", "/sales"):
            return 200, {"sales": len(self.sales), "last_sale": self.sales[-1] if self.sales else None}
        if (method, route) != ("POST", "/sales"):
            return 404, {"error": "route_not_found"}
        try:
            obj = json.loads(body)
        except (ValueError, RecursionError):
            return 400, {"error": "invalid_json"}
        if not isinstance(obj, dict) or set(obj) != {"product", "amount_cents"}:
            return 400, {"error": "missing_or_extra_field"}
        if (obj["product"] != "Caderno demo" or type(obj["amount_cents"]) is not int
                or not 1 <= obj["amount_cents"] <= 100_000):
            return 400, {"error": "invalid_sale"}
        if len(self.sales) >= 100:
            return 409, {"error": "session_capacity"}
        self.sales.append(obj)
        return 201, {"sale_id": len(self.sales), "amount_cents": obj["amount_cents"]}


class _Server(HTTPServer):
    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(1.0)
        return sock, addr

    def handle_error(self, request, client_address):
        # Socket timeouts or closed connections never expose request data.
        pass


def _handler(key, sales):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.respond()

        def do_POST(self):
            self.respond()

        def respond(self):
            token = self.headers.get(HEADER, "")
            if not token.isascii() or not compare_digest(token, key):
                return self.reply(403, {"error": "local_session_required"})
            body = b""
            if self.command == "POST":
                raw_size = self.headers.get("Content-Length", "")
                if not raw_size.isascii() or not raw_size.isdecimal() or len(raw_size) > 4:
                    return self.reply(400, {"error": "invalid_content_length"})
                size = int(raw_size)
                if size > MAX_BODY:
                    return self.reply(413, {"error": "body_too_large"})
                body = self.rfile.read(size)
                if len(body) != size:
                    return self.reply(400, {"error": "invalid_content_length"})
            self.reply(*sales.dispatch(self.command, self.path, body))

        def reply(self, code, data):
            payload = json.dumps(data, ensure_ascii=True).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
    return Handler


@dataclass(frozen=True, slots=True)
class RequestSample:
    number: int
    time_utc: str
    method: str
    route: str
    status: int
    latency_ms: float
    reply: dict


class LabSession:
    """Open a private, ephemeral local server on the first requested operation."""

    def __init__(self):
        self._server = None
        self._thread = None
        self._key = None
        self.history: deque[RequestSample] = deque(maxlen=HISTORY)
        self.total = self.client_errors = self.server_errors = 0

    @property
    def active(self) -> bool:
        return self._server is not None

    def _start(self):
        self._key = token_hex(16)
        server = _Server((HOST, 0), _handler(self._key, DemoSales()))
        self._thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        try:
            self._thread.start()
        except RuntimeError:
            server.server_close()
            raise
        self._server = server

    def request(self, action: str) -> RequestSample:
        if action not in ACTIONS:
            raise ValueError("unknown_lab_action")
        method, path, body = ACTIONS[action]
        if not self.active:
            self._start()
        client = HTTPConnection(HOST, self._server.server_port, timeout=1.5)
        start = perf_counter()
        try:
            client.request(method, path, body, {HEADER: self._key, "Content-Type": "application/json"})
            reply = client.getresponse()
            data = json.loads(reply.read(2048))
            elapsed = (perf_counter() - start) * 1000
        finally:
            client.close()
        self.total += 1
        self.client_errors += 400 <= reply.status < 500
        self.server_errors += 500 <= reply.status < 600
        sample = RequestSample(self.total, datetime.now(UTC).strftime("%H:%M:%S"), method, path,
                               reply.status, elapsed, data)
        self.history.append(sample)
        return sample

    def reset(self):
        self.close()
        self.history.clear()
        self.total = self.client_errors = self.server_errors = 0

    def close(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(timeout=1.2)
            self._server = self._thread = self._key = None
