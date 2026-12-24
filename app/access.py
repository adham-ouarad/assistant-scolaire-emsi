"""Who may sign in: a list of allowed emails and an invitation code, both managed in Admin → Accès.

- list empty and no code: anyone can sign in (as before);
- emails in the list: only those addresses get a sign-in code, and removing an address ends its sessions;
- invitation code set: it must be typed with the email to get a sign-in code.
Both can be used together (the safest).
"""
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .db import AllowedEmail, AppSetting, SessionLocal, get_db

INVITE_KEY = "invite_code"
SINCE_KEY = "sessions_since"  # sessions opened before this time (unix seconds) are no longer valid
_since: list = [0.0, 0]       # [checked at, value]
_cache: dict[str, tuple[float, bool]] = {}  # email -> (time, allowed): spares a query on every request
CACHE_SECONDS = 20


def invite_code(db: Session) -> str:
    row = db.get(AppSetting, INVITE_KEY)
    return row.value if row else ""


def has_list(db: Session) -> bool:
    return db.query(AllowedEmail.email).first() is not None


def email_allowed(db: Session, email: str) -> bool:
    return not has_list(db) or db.get(AllowedEmail, email.lower()) is not None


def still_allowed(email: str) -> bool:
    """For every student request: an address removed from the list loses access within seconds."""
    now = time.monotonic()
    hit = _cache.get(email)
    if hit and now - hit[0] < CACHE_SECONDS:
        return hit[1]
    with SessionLocal() as db:
        ok = email_allowed(db, email)
    _cache[email] = (now, ok)
    return ok


def sessions_since() -> int:
    now = time.monotonic()
    if now - _since[0] > CACHE_SECONDS:
        with SessionLocal() as db:
            row = db.get(AppSetting, SINCE_KEY)
        _since[:] = [now, int(row.value) if row and row.value.isdigit() else 0]
    return _since[1]


def check_sign_in(db: Session, email: str, invite: str) -> None:
    code = invite_code(db)
    if code and not secrets.compare_digest(invite.strip().lower().encode(), code.lower().encode()):
        raise HTTPException(403, "Code d'invitation incorrect. Demandez-le à la personne qui vous a envoyé le lien.")
    if not email_allowed(db, email):
        raise HTTPException(403, "Cette adresse n'est pas autorisée. Demandez à l'administrateur de l'ajouter.")


# ---------- admin ----------

class EmailsIn(BaseModel):
    emails: list[str] = Field(max_length=500)


class CodeIn(BaseModel):
    code: str = Field(default="", max_length=64)


def make_router(require_admin) -> APIRouter:
    r = APIRouter(prefix="/api/admin/access", tags=["access"], dependencies=[Depends(require_admin)])

    @r.get("")
    def show(db: Session = Depends(get_db)):
        rows = db.query(AllowedEmail).order_by(AllowedEmail.email).all()
        return {"emails": [e.email for e in rows], "invite_code": invite_code(db)}

    @r.post("")
    def add(body: EmailsIn, db: Session = Depends(get_db)):
        from .auth import normalize_email
        added = []
        for raw in body.emails:
            for part in raw.replace(";", ",").replace("\n", ",").split(","):
                if part.strip():
                    email = normalize_email(part)
                    if not db.get(AllowedEmail, email):
                        db.add(AllowedEmail(email=email))
                        added.append(email)
        db.commit()
        _cache.clear()
        return {"added": added}

    @r.delete("/{email}", status_code=204)
    def remove(email: str, db: Session = Depends(get_db)):
        row = db.get(AllowedEmail, email.strip().lower())
        if row:
            db.delete(row)
            db.commit()
        _cache.clear()

    @r.put("/code")
    def set_code(body: CodeIn, db: Session = Depends(get_db)):
        code = body.code.strip()
        row = db.get(AppSetting, INVITE_KEY)
        if code:
            if len(code) < 6:
                raise HTTPException(422, "Le code d'invitation doit faire au moins 6 caractères")
            if row:
                row.value = code
            else:
                db.add(AppSetting(key=INVITE_KEY, value=code))
        elif row:
            db.delete(row)
        db.commit()
        return {"invite_code": code}

    @r.post("/logout-all")
    def logout_all(db: Session = Depends(get_db)):
        """Every student must sign in again (e.g. after a link or the invitation code leaked)."""
        value = str(int(time.time()) + 1)
        row = db.get(AppSetting, SINCE_KEY)
        if row:
            row.value = value
        else:
            db.add(AppSetting(key=SINCE_KEY, value=value))
        db.commit()
        _since[:] = [0.0, 0]
        return {"ok": True}

    return r
