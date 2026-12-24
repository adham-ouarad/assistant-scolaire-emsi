"""Protections for a server reachable from the internet (Tailscale Funnel, Wi-Fi).

- rate limits: a student (or an address) cannot flood the chat, the quiz generator or the sign-in;
- admin token: after too many wrong tokens from one address, that address is locked out for a while;
- security headers on every response (no framing, no sniffing, a strict Content-Security-Policy on pages).

Counters live in memory: they reset when the server restarts, which is fine for limits measured in minutes.
"""
import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings

_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)       # key -> times of recent requests
_admin_fails: dict[str, deque] = defaultdict(deque)  # address -> times of wrong admin tokens
ADMIN_MAX_FAILS = 10
ADMIN_WINDOW = 15 * 60  # seconds


def reset() -> None:
    """Forget every counter (tests)."""
    with _lock:
        _hits.clear()
        _admin_fails.clear()


def client_ip(request: Request) -> str:
    # uvicorn already replaces the address with X-Forwarded-For when the request comes through the local proxy
    return request.client.host if request.client else "inconnu"


def _too_many(key: str, limit: int, window: float) -> int:
    """Records one request; returns the seconds to wait if the limit is passed, else 0."""
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return int(window - (now - q[0])) + 1
        q.append(now)
        return 0


def check_rate(request: Request, name: str, limit: int, window: float = 60, who: str | None = None) -> None:
    wait = _too_many(f"{name}:{who or client_ip(request)}", limit, window)
    if wait:
        raise HTTPException(429, f"Trop de demandes. Réessayez dans {wait} s.", headers={"Retry-After": str(wait)})


def admin_ok(request: Request, token: str) -> bool:
    """True for the right admin token. Wrong tokens are counted per address and lead to a lockout."""
    ip = client_ip(request)
    now = time.monotonic()
    with _lock:
        fails = _admin_fails[ip]
        while fails and now - fails[0] > ADMIN_WINDOW:
            fails.popleft()
        if len(fails) >= ADMIN_MAX_FAILS:
            raise HTTPException(429, "Trop d'essais de token admin. Réessayez dans 15 minutes.")
    if token and secrets.compare_digest(token.encode(), settings.admin_token.encode()):
        return True
    if token:  # an empty header is a student request, not a guess
        with _lock:
            _admin_fails[ip].append(now)
    return False


CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-src 'self' blob:; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


UPLOAD_PATHS = ("/api/documents", "/api/admin/import")  # the only routes that take files
MAX_BODY = 1024 * 1024  # 1 MB is far more than any question, ticket or quiz request


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        from fastapi.responses import JSONResponse
        size = request.headers.get("content-length", "")
        limit = (settings.max_upload_mb + 1) * 1024 * 1024 if request.url.path.startswith(UPLOAD_PATHS) else MAX_BODY
        if size.isdigit() and int(size) > limit:
            return JSONResponse({"detail": "Requête trop volumineuse"}, status_code=413)
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if not response.headers.get("content-type", "").startswith("application/pdf"):  # the PDF viewer needs none
            h.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/"):  # answers, tickets, tokens: never kept in a shared cache
            h.setdefault("Cache-Control", "no-store")
        if request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https":
            h.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response
