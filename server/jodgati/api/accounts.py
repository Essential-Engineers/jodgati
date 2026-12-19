"""Email/password accounts and revocable browser sessions."""
import datetime as dt
import hashlib
import hmac
import os
import re
import secrets
import threading
import unicodedata
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from ..core.areas import AREAS
from ..core.limits import consume
from ..core.models import Account, LoginSession, Member, SessionLocal, User
from ..core.reservations import real_now

router = APIRouter(prefix="/api/auth")
SESSION_SECONDS = 12 * 3600
_hash_slots = threading.BoundedSemaphore(2)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def derive(password, salt):
    if not _hash_slots.acquire(timeout=2):
        raise HTTPException(503, "Sign-in is busy. Please retry shortly.")
    try:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1,
                              maxmem=192 * 1024**2, dklen=32)
    finally:
        _hash_slots.release()


def password_hash(password):
    if len(password) < 15 or not password.strip() or len(set(password)) < 3:
        raise HTTPException(422, "Use a passphrase of at least 15 characters.")
    salt = secrets.token_bytes(16)
    return f"scrypt-v1:{salt.hex()}:{derive(password, salt).hex()}"


def matches(password, stored):
    _, salt, expected = stored.split(":")
    return hmac.compare_digest(derive(password, bytes.fromhex(salt)), bytes.fromhex(expected))


def normalize_email(value):
    email = value.strip().lower()
    local, _, domain = email.partition("@")
    if (len(local) > 64 or local.startswith(".") or local.endswith(".") or ".." in email
            or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+", local)
            or "." not in domain or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                                        for part in domain.split("."))):
        raise ValueError("Enter a valid work email.")
    return email


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)
    app: bool = False  # the Capture phone app has no cookie jar; it asks for the token in the reply

    @field_validator("email")
    @classmethod
    def email_format(cls, value):
        return normalize_email(value)


class Registration(Credentials):
    name: str = Field(min_length=2, max_length=80)
    business: str = Field(min_length=2, max_length=120)
    business_type: Literal["factory", "dealer", "repair"]
    area: str

    @field_validator("name", "business", mode="before")
    @classmethod
    def clean(cls, value):
        if not isinstance(value, str) or any(unicodedata.category(c) == "Cc" for c in value):
            raise ValueError("Enter a name without control characters.")
        return " ".join(value.split())


class Recovery(Credentials):
    recovery: SecretStr = Field(min_length=1, max_length=100)


class ChangePassword(BaseModel):
    current: SecretStr = Field(max_length=256)
    password: SecretStr = Field(max_length=256)


def describe(s, account):
    user = s.get(User, account.user_id)
    member = s.get(Member, user.member_id)
    return {"always_open": member.is_24x7, "user_id": user.id, "member_id": member.id,
            "roles": user.roles, "name": user.name,
            "email": account.email, "business": member.name, "area": member.area, "business_type": member.type,
            "approved": bool(member.vouched_by), "pickup": member.contact_name if member.phone else "",
            "phone": member.phone or "", "prep_min": member.prep_min}


def session_cookie(request, response, token):
    secure = request.url.scheme == "https" or os.getenv("APP_ORIGIN", "").startswith("https://")
    response.set_cookie("jodgati_session", token, httponly=True, samesite="lax", secure=secure,
                        max_age=SESSION_SECONDS, path="/")


def session_token(request):
    """The web app sends the session cookie; the Capture phone app sends the same token as a bearer header."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else request.cookies.get("jodgati_session", "")


def sign_in(s, account, request, response, give_token=False):
    now = real_now()
    old = digest(session_token(request))
    s.execute(delete(LoginSession).where((LoginSession.expires_at <= now) | (LoginSession.token_hash == old)))
    token = secrets.token_urlsafe(32)
    s.add(LoginSession(token_hash=digest(token), user_id=account.user_id,
                       expires_at=now + dt.timedelta(seconds=SESSION_SECONDS)))
    session_cookie(request, response, token)
    actor = describe(s, account)
    return {**actor, "token": token} if give_token else actor


def who(request):
    token = session_token(request)
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    with SessionLocal() as s:
        account = s.scalar(select(Account).join(LoginSession).where(
            LoginSession.token_hash == digest(token), LoginSession.expires_at > real_now(),
            Account.disabled.is_(False)))
        if not account:
            raise HTTPException(401, "Your session expired. Sign in again.")
        return describe(s, account)


def limit(request, email, action):
    ip = request.client.host if request.client else "unknown"
    consume((f"{action}:ip:{ip}", 30 if action == "login" else 10, 900),
            (f"{action}:email:{email}", 8, 900))


@router.get("/areas")
def areas():
    return list(AREAS)


@router.get("/demo-logins")
def demo_logins():
    """Shared rehearsal logins for a public demo copy. Off unless JODGATI_SHOW_LOGINS=1."""
    from ..core.models import DATA_DIR

    path = DATA_DIR / "rehearsal-logins.txt"
    if os.getenv("JODGATI_SHOW_LOGINS") != "1" or not path.exists():
        raise HTTPException(404)
    first, *rows = path.read_text(encoding="utf-8").splitlines()
    logins = [row.split(None, 1) for row in rows if row.strip()]
    return {"password": first.rsplit(": ", 1)[1], "logins": [{"email": e, "role": r} for e, r in logins]}


@router.post("/register", status_code=201)
def register(body: Registration, request: Request, response: Response):
    if body.area not in AREAS:
        raise HTTPException(422, "Select an industrial area.")
    limit(request, body.email, "register")
    password = password_hash(body.password.get_secret_value())
    recovery = secrets.token_urlsafe(24)
    lat, lon = AREAS[body.area]
    try:
        with SessionLocal.begin() as s:
            member = Member(name=body.business, type=body.business_type, area=body.area,
                            lat=lat, lon=lon, categories=[], created_at=real_now())
            s.add(member)
            s.flush()
            user = User(name=body.name, member_id=member.id, roles=["requester", "holder"],
                        channel="web", created_at=real_now())
            s.add(user)
            s.flush()
            account = Account(user_id=user.id, email=body.email, password_hash=password,
                              recovery_hash=digest(recovery))
            s.add(account)
            s.flush()
            return {"actor": sign_in(s, account, request, response), "recovery": recovery}
    except IntegrityError:
        raise HTTPException(409, "Unable to create this account. Try signing in or recovering access.") from None


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    limit(request, body.email, "login")
    with SessionLocal() as s:
        stored = s.scalar(select(Account.password_hash).filter_by(email=body.email))
    valid = matches(body.password.get_secret_value(), stored or "scrypt-v1:" + "00"*16 + ":" + "00"*32)
    with SessionLocal.begin() as s:
        account = s.scalar(select(Account).filter_by(email=body.email, disabled=False, password_hash=stored))
        if not valid or not account:
            raise HTTPException(401, "Incorrect email or password.")
        return sign_in(s, account, request, response, give_token=body.app)


def replace_credentials(request, response, account, password):
    recovery = secrets.token_urlsafe(24)
    with SessionLocal.begin() as s:
        result = s.execute(update(Account).where(
            Account.user_id == account.user_id, Account.recovery_hash == account.recovery_hash,
            Account.password_hash == account.password_hash, Account.disabled.is_(False)
        ).values(password_hash=password, recovery_hash=digest(recovery)))
        if result.rowcount != 1:
            raise HTTPException(409, "Credentials have changed. Sign in again.")
        s.execute(delete(LoginSession).filter_by(user_id=account.user_id))
        return {"actor": sign_in(s, account, request, response), "recovery": recovery}


@router.post("/recover")
def recover(body: Recovery, request: Request, response: Response):
    limit(request, body.email, "recover")
    with SessionLocal() as s:
        account = s.scalar(select(Account).filter_by(email=body.email, disabled=False))
    code = digest(body.recovery.get_secret_value().strip())
    if not account or not hmac.compare_digest(account.recovery_hash, code):
        raise HTTPException(400, "Invalid email or recovery code.")
    return replace_credentials(request, response, account, password_hash(body.password.get_secret_value()))


@router.post("/password")
def change_password(body: ChangePassword, request: Request, response: Response):
    actor = who(request)
    limit(request, actor["email"], "password")
    with SessionLocal() as s:
        account = s.get(Account, actor["user_id"])
    if not matches(body.current.get_secret_value(), account.password_hash):
        raise HTTPException(400, "Incorrect current password.")
    return replace_credentials(request, response, account, password_hash(body.password.get_secret_value()))


@router.post("/logout")
def logout(request: Request, response: Response):
    token = session_token(request)
    with SessionLocal.begin() as s:
        s.execute(delete(LoginSession).filter_by(token_hash=digest(token)))
    response.delete_cookie("jodgati_session", path="/")
    return {"ok": True}
