"""HTTP-level protections, as plain ASGI middleware (cheap, and safe for any response type).

- SecurityHeaders: no sniffing, no framing, no caching of personal data, HSTS in production.
- OriginCheck:     blocks state-changing requests sent from other websites (CSRF),
                   on top of the SameSite=Lax session cookie.
- BodyLimit:       rejects oversized request bodies before they're read.
- RateLimit:       per-IP limits, tighter on sign-in and demo creation.
"""

import logging
import math
import time
from collections import OrderedDict, deque
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Message, Receive, Scope, Send

audit = logging.getLogger("jobpilot.audit")

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


def client_ip(scope: Scope) -> str:
    # uvicorn --proxy-headers has already replaced this with the forwarded client address.
    client = scope.get("client")
    return client[0] if client else "unknown"


async def _send_json(send: Send, status: int, detail: str, headers: list[tuple[bytes, bytes]] | None = None) -> None:
    body = ('{"detail":"%s"}' % detail).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        + (headers or []),
    })
    await send({"type": "http.response.body", "body": body})


class SecurityHeaders:
    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        self.app, self.hsts = app, hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"server"]
                headers += [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cross-origin-opener-policy", b"same-origin"),
                    (b"cross-origin-resource-policy", b"same-origin"),
                    # The API only returns JSON and redirects: nothing may run or embed it.
                    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    # Responses carry personal data: never store them in shared or browser caches.
                    (b"cache-control", b"no-store"),
                ]
                if self.hsts:
                    headers.append((b"strict-transport-security", b"max-age=63072000; includeSubDomains"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


class OriginCheck:
    """Browsers always send Origin on cross-site POST/PATCH/DELETE; refuse any that
    isn't our own site. Requests without Origin/Referer (curl, server-to-server)
    carry no session cookie from a victim's browser, so they're let through."""

    def __init__(self, app: ASGIApp, *, allowed: list[str], exempt_prefixes: tuple[str, ...] = ()) -> None:
        self.app = app
        self.allowed = {_origin(u) for u in allowed}
        self.exempt_prefixes = exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (scope["type"] == "http" and scope["method"] in UNSAFE_METHODS
                and not scope["path"].startswith(self.exempt_prefixes)):
            headers = dict(scope.get("headers", []))
            source = headers.get(b"origin") or headers.get(b"referer")
            if source and _origin(source.decode("latin-1")) not in self.allowed:
                audit.warning("csrf_blocked ip=%s path=%s origin=%s", client_ip(scope), scope["path"], source[:100])
                return await _send_json(send, 403, "Cross-site request blocked")
        await self.app(scope, receive, send)


class BodyLimit:
    def __init__(self, app: ASGIApp, *, default: int, overrides: dict[str, int]) -> None:
        self.app, self.default, self.overrides = app, default, overrides

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = self.overrides.get(scope["path"], self.default)
        length = dict(scope.get("headers", [])).get(b"content-length")
        if length is not None and (not length.isdigit() or int(length) > limit):
            return await _send_json(send, 413, "Request too large")

        # Also enforce it for bodies sent without a Content-Length (chunked).
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _TooLarge:
            await _send_json(send, 413, "Request too large")


class _TooLarge(Exception):
    pass


class RateLimit:
    """Sliding-window limits per (client IP, rule). Rules match by method + path prefix;
    the first match wins, and everything else falls under the default rule."""

    MAX_KEYS = 20_000

    def __init__(self, app: ASGIApp, *, rules: list[tuple[str, str, int, int]], default: tuple[int, int],
                 exempt: set[str] = frozenset(), enabled: bool = True) -> None:
        self.app, self.rules, self.default, self.exempt, self.enabled = app, rules, default, exempt, enabled
        self.hits: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    def _rule(self, method: str, path: str) -> tuple[str, int, int]:
        for rule_method, prefix, limit, window in self.rules:
            if method == rule_method and path.startswith(prefix):
                return prefix, limit, window
        return "*", *self.default

    def check(self, ip: str, method: str, path: str, now: float | None = None) -> float:
        """Record a hit; returns 0 if allowed, else seconds until the next one is."""
        now = time.monotonic() if now is None else now
        name, limit, window = self._rule(method, path)
        key = (ip, name)
        q = self.hits.pop(key, None) or deque()
        while q and q[0] <= now - window:
            q.popleft()
        self.hits[key] = q  # most recently used last
        while len(self.hits) > self.MAX_KEYS:
            self.hits.popitem(last=False)
        if len(q) >= limit:
            return max(0.0, q[0] + window - now)
        q.append(now)
        return 0.0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled or scope["path"] in self.exempt:
            return await self.app(scope, receive, send)
        wait = self.check(client_ip(scope), scope["method"], scope["path"])
        if wait:
            audit.warning("rate_limited ip=%s %s %s", client_ip(scope), scope["method"], scope["path"])
            return await _send_json(send, 429, "Too many requests, slow down a little",
                                    [(b"retry-after", str(math.ceil(wait)).encode())])
        await self.app(scope, receive, send)
