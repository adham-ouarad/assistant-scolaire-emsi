"""Student sign-in with a one-time code sent by email (no password).

1. POST /api/auth/request {email}        -> a 6-digit code is emailed (valid 10 min)
2. POST /api/auth/verify  {email, code}  -> a signed session token (valid 30 days)
3. Student API calls send "Authorization: Bearer <token>"; require_student() checks it.

Codes are stored hashed, expire, allow 5 tries, and an address cannot request more than
5 codes an hour (one a minute). The token is HMAC-signed with a secret kept in data/secret.key,
so sessions survive a server restart without a sessions table.
"""
import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import access, notifications, security
from .config import settings
from .db import LoginCode, get_db

log = logging.getLogger("auth")
CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
RESEND_AFTER = timedelta(seconds=60)
MAX_CODES_PER_HOUR = 5
SESSION_DAYS = 7
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")


def _secret() -> bytes:
    if settings.session_secret:
        return settings.session_secret.encode()
    db_path = settings.database_url.replace("sqlite:///", "") if settings.database_url.startswith("sqlite:///") else "data/x"
    f = Path(db_path).parent / "secret.key"
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_hex(32), encoding="utf-8")
    return f.read_text(encoding="utf-8").strip().encode()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # SQLite returns naive datetimes


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Adresse email invalide")
    domains = [d.strip().lower().lstrip("@") for d in settings.allowed_email_domains.split(",") if d.strip()]
    if domains and email.rsplit("@", 1)[1] not in domains:
        raise HTTPException(403, "Utilisez votre adresse de l'école (" + ", ".join("@" + d for d in domains) + ")")
    return email


def _hash(email: str, code: str) -> str:
    return hmac.new(_secret(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def make_token(email: str, days: int = SESSION_DAYS) -> str:
    now = int(time.time())
    body = base64.urlsafe_b64encode(json.dumps({"e": email, "i": now, "x": now + days * 86400}).encode()).decode().rstrip("=")
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{body}.{sig}"


def read_token(token: str) -> str | None:
    try:
        body, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()[:32]):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if data["x"] <= time.time() or data.get("i", 0) < access.sessions_since():  # expired, or everyone signed out
            return None
        return data["e"]
    except Exception:  # noqa: BLE001 - any malformed token is just "not signed in"
        return None


def require_student(authorization: str = Header(default="")) -> str | None:
    """FastAPI dependency: the signed-in student's email (or None when login is turned off)."""
    if not settings.require_login:
        return None
    email = read_token(authorization.removeprefix("Bearer ").strip()) if authorization else None
    if not email:
        raise HTTPException(401, "Connectez-vous avec votre email pour utiliser l'assistant")
    if not access.still_allowed(email):  # removed from Admin → Accès after signing in
        raise HTTPException(401, "Votre accès a été retiré. Contactez l'administrateur.")
    return email


class CodeRequest(BaseModel):
    email: str = Field(max_length=254)
    invite: str = Field(default="", max_length=64)


class CodeVerify(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(min_length=4, max_length=12)


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config")
def config(db: Session = Depends(get_db)):
    return {"require_login": settings.require_login, "invite_required": bool(access.invite_code(db)),
            "domains": [d.strip().lstrip("@") for d in settings.allowed_email_domains.split(",") if d.strip()]}


@router.post("/request")
def request_code(body: CodeRequest, request: Request, db: Session = Depends(get_db)):
    security.check_rate(request, "code-request", 10, 600)  # one address cannot ask codes for many emails
    email = normalize_email(body.email)
    access.check_sign_in(db, email, body.invite)
    now = _now()
    db.query(LoginCode).filter(LoginCode.created_at < now - timedelta(days=1)).delete()  # old codes are useless
    recent = db.query(LoginCode).filter(LoginCode.email == email, LoginCode.created_at >= now - timedelta(hours=1)).all()
    if recent:
        last = max(_aware(c.created_at) for c in recent)
        if now - last < RESEND_AFTER:
            wait = int((RESEND_AFTER - (now - last)).total_seconds()) + 1
            raise HTTPException(429, f"Patientez {wait} s avant de demander un nouveau code")
    if len(recent) >= MAX_CODES_PER_HOUR:
        raise HTTPException(429, "Trop de codes demandés. Réessayez dans une heure.")
    code = f"{secrets.randbelow(10**6):06d}"
    for old in recent:  # only the newest code works
        old.used = True
    db.add(LoginCode(email=email, code_hash=_hash(email, code), created_at=now, expires_at=now + CODE_TTL))
    db.commit()
    sent = notifications.send_email(
        [email], f"Votre code de connexion : {code}",
        f"Bonjour,\n\nVotre code pour vous connecter à l'assistant scolaire est :\n\n    {code}\n\n"
        f"Il est valable 10 minutes. Si vous n'avez rien demandé, ignorez cet email.\n\n— Assistant scolaire")
    out = {"sent": sent, "expires_in": int(CODE_TTL.total_seconds())}
    if not sent:
        if settings.auth_show_code:  # local demo without working SMTP: the code is shown on screen
            out["dev_code"] = code
        else:
            raise HTTPException(503, "L'email n'a pas pu être envoyé. Réessayez plus tard ou contactez l'administration.")
    return out


@router.post("/verify")
def verify_code(body: CodeVerify, request: Request, db: Session = Depends(get_db)):
    security.check_rate(request, "code-verify", 20, 600)
    email = normalize_email(body.email)
    code = re.sub(r"\D", "", body.code)
    row = (db.query(LoginCode).filter(LoginCode.email == email, LoginCode.used.is_(False))
           .order_by(LoginCode.id.desc()).first())
    if row is None or _aware(row.expires_at) < _now():
        raise HTTPException(400, "Code expiré ou inexistant. Demandez un nouveau code.")
    if row.attempts >= MAX_ATTEMPTS:
        raise HTTPException(429, "Trop d'essais. Demandez un nouveau code.")
    if not hmac.compare_digest(row.code_hash, _hash(email, code)):
        row.attempts += 1
        db.commit()
        left = MAX_ATTEMPTS - row.attempts
        raise HTTPException(400, f"Code incorrect ({left} essai{'s' if left > 1 else ''} restant{'s' if left > 1 else ''})"
                            if left else "Trop d'essais. Demandez un nouveau code.")
    row.used = True
    db.commit()
    return {"token": make_token(email), "email": email}


@router.get("/me")
def me(email: str | None = Depends(require_student)):
    return {"email": email}
