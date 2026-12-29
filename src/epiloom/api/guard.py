"""Who may use the server, how much they may send, and how often.

Epiloom has no user accounts. By default it answers only requests from the same machine, so it
cannot be exposed to a network by accident. To share it with a trusted group, set ``EPILOOM_TOKEN``:
every request then needs that token (opening ``/?token=...`` once sets a cookie in the browser). To
accept other machines without a token, which is only safe behind your own access control, set
``EPILOOM_ALLOW_REMOTE=1``.

Settings, all from the environment:

- ``EPILOOM_TOKEN``: shared access token for a trusted group.
- ``EPILOOM_ALLOW_REMOTE``: ``1`` to accept other machines without a token.
- ``EPILOOM_MAX_BODY``: largest request body in bytes (default 5,000,000).
- ``EPILOOM_RUNS_PER_MINUTE``: experiments one client may run or re-run per minute (default 30;
  0 for no limit).
"""

from __future__ import annotations

import hmac
import ipaddress
import os
import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

COOKIE = "epiloom_token"


def _is_local(host: str | None) -> bool:
    if host in (None, "testclient", "localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Settings:
    def __init__(self, env=os.environ):
        self.token = env.get("EPILOOM_TOKEN") or None
        self.allow_remote = env.get("EPILOOM_ALLOW_REMOTE", "") in ("1", "true", "yes")
        self.max_body = int(env.get("EPILOOM_MAX_BODY", 5_000_000))
        self.runs_per_minute = int(env.get("EPILOOM_RUNS_PER_MINUTE", 30))
        if self.token is not None and len(self.token) < 16:
            raise ValueError("EPILOOM_TOKEN must be at least 16 characters long.")

    @property
    def mode(self) -> str:
        if self.token:
            return "shared with a token"
        return "open to the network" if self.allow_remote else "this machine only"


class Guard(BaseHTTPMiddleware):
    """Access, body size and rate limits, applied before any route."""

    def __init__(self, app, settings: Settings):
        super().__init__(app)
        self.s = settings
        self.recent: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def _token_ok(self, request: Request) -> bool:
        given = request.cookies.get(COOKIE) or ""
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            given = auth[7:]
        return bool(given) and hmac.compare_digest(given.encode(), self.s.token.encode())

    def _too_many(self, client: str) -> bool:
        if self.s.runs_per_minute <= 0:
            return False
        now = time.monotonic()
        with self.lock:
            q = self.recent[client]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.s.runs_per_minute:
                return True
            q.append(now)
            return False

    async def dispatch(self, request: Request, call_next):
        client = request.client.host if request.client else None
        if self.s.token:
            offered = request.query_params.get("token")
            if offered is not None and request.method == "GET":
                if hmac.compare_digest(offered.encode(), self.s.token.encode()):
                    r = RedirectResponse(request.url.path or "/", status_code=303)
                    r.set_cookie(COOKIE, offered, httponly=True, samesite="strict",
                                 secure=request.url.scheme == "https")
                    return r
                return JSONResponse({"detail": "That access token is not right."}, 401)
            if not self._token_ok(request) and request.url.path != "/api/health":
                return JSONResponse({"detail": "This Epiloom needs an access token. Open the link "
                                               "with ?token=... that whoever runs it gave you."}, 401)
        elif not self.s.allow_remote and not _is_local(client):
            return JSONResponse({"detail": "This Epiloom only answers the machine it runs on. To "
                                           "share it with a trusted group, set EPILOOM_TOKEN; see "
                                           "docs/DEPLOYMENT.md."}, 403)
        size = request.headers.get("content-length")
        if size is not None and size.isdigit() and int(size) > self.s.max_body:
            return JSONResponse({"detail": f"The request is larger than {self.s.max_body:,} bytes."},
                                413)
        heavy = request.url.path.startswith("/api/run/") or request.url.path.endswith("/reproduce")
        if request.method == "POST" and heavy and self._too_many(client or "unknown"):
            return JSONResponse({"detail": f"Too many requests: at most "
                                           f"{self.s.runs_per_minute} a minute. Wait a moment."},
                                429, headers={"Retry-After": "60"})
        if request.method == "POST" and size is None:
            body = await request.body()
            if len(body) > self.s.max_body:
                return JSONResponse(
                    {"detail": f"The request is larger than {self.s.max_body:,} bytes."}, 413)
        return await call_next(request)
