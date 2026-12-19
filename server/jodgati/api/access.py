"""The public web service only exposes account and marketplace operations."""
import os
import re
from contextvars import ContextVar
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ..core.limits import consume
from . import accounts

_actor = ContextVar("actor", default=None)
# Local three-phone demo: one operator drives every persona, so there are no logins.
# main.py refuses this mode unless the data folder is separate and the host is localhost.
DEMO = os.getenv("JODGATI_DEMO") == "1"
PUBLIC = {("GET", "/api/health"), ("GET", "/api/auth/areas"), ("GET", "/api/auth/demo-logins")} | {
    ("POST", "/api/auth/" + action) for action in ("register", "login", "recover", "logout")
}


def check_member(member_id):
    actor = _actor.get()
    if actor and actor["member_id"] != member_id:
        raise HTTPException(403, "Private inventory")


def check_user(user_id):
    actor = _actor.get()
    if actor and actor["user_id"] != user_id:
        raise HTTPException(403, "Wrong operator")


def authorize(request):
    path = request.url.path
    if DEMO or (request.method, path) in PUBLIC:
        return None
    actor = accounts.who(request)
    allowed = [r"/api/auth/(me|password)", r"/api/account/pickup", r"/api/network",
               r"/api/time", r"/api/identify/(text|vernier|markings|measure)"]
    if "requester" in actor["roles"]:
        allowed += [r"/api/requests(/\d+(/(offers|confirm|cancel|accept))?)?",
                    r"/api/deals/\d+/(regenerate|delivered|restarted)"]
    if "holder" in actor["roles"]:
        allowed += [r"/api/inbox", r"/api/broadcasts/\d+/reply", r"/api/deals/\d+/picked",
                    r"/api/stock(/(\d+|confirm|register-photo|import(/\d+/(remap|commit))?))?",
                    r"/api/review/\d+/(fix|drop)"]
    if "admin" in actor["roles"]:
        allowed += [r"/api/dashboard/(metrics|unmet)", r"/api/approvals", r"/api/members/\d+/vouch"]
    if not any(re.fullmatch(pattern, path) for pattern in allowed):
        raise HTTPException(403, "Access denied.")
    if request.method == "POST" and path == "/api/stock/import":
        consume((f"import:user:{actor['user_id']}", 20, 600))
    return actor


def check_origin(request):
    public = os.getenv("APP_ORIGIN", "").rstrip("/")
    expected = public or str(request.base_url).rstrip("/")
    if public:
        if request.headers.get("host") != urlsplit(public).netloc:
            raise HTTPException(403, "Unexpected host.")
    elif request.url.hostname not in {"127.0.0.1", "localhost", "::1", "testserver"}:
        raise HTTPException(403, "Configure APP_ORIGIN for this host.")
    if request.method not in {"GET", "HEAD"}:
        origin = request.headers.get("origin")
        if ((origin and origin != expected)
                or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}):
            raise HTTPException(403, "Cross-origin submission blocked.")
        size = request.headers.get("content-length", "0")
        multipart = request.headers.get("content-type", "").startswith("multipart/form-data")
        limit = 6_000_000 if multipart else 64_000
        if not size.isdecimal() or len(size) > 10 or int(size) > limit:
            raise HTTPException(413, "Request too large.")


def install(app):
    app.include_router(accounts.router)

    @app.get("/api/auth/me")
    def me():
        return _actor.get()

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Validation errors may include the complete request body, including secrets.
        return JSONResponse({"detail": "Check the format and length of your entries."}, status_code=422)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        api = request.url.path.startswith("/api/")
        try:
            check_origin(request)
            actor = await run_in_threadpool(authorize, request) if api else None
            token = _actor.set(actor)
            try:
                response = await call_next(request)
            finally:
                _actor.reset(token)
        except HTTPException as exc:
            response = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        if api or response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response
