"""FastAPI server (SRS section 5.2). Run: uv run uvicorn jodgati.api.main:app --port 8765"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import statistics
import threading
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..convo.engine import handle
from ..convo.render import part_label, reason_text
from ..core import clock, flow
from ..core.events import log
from ..core.limits import consume
from ..core import reservations
from ..ident.evidence import assess
from . import access, network
from ..core.models import (DATABASE_URL, DATA_DIR, Account, Broadcast, Capture, Deal, Event, HandoffTask, Member, Outbox, Request,
                           ReviewItem, SessionLocal, Stock, StockImport, Unmet, User, init_db)
from ..ident.engine import identify
from ..ident.parsers import snap_bearing
from ..ident.spec import Spec
from ..intake import rows as intake

_db_lock = threading.RLock()
UPLOADS = DATA_DIR / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
STATIC = Path(os.environ.get("JODGATI_STATIC", Path(__file__).resolve().parents[2] / "static"))
DEMO = access.DEMO
if DEMO and (DATA_DIR.resolve() == (Path(__file__).resolve().parents[2] / "data").resolve()
             or os.getenv("APP_ORIGIN") or not DATABASE_URL.endswith("/jodgati-sim.db")):
    raise RuntimeError("Demo mode needs its own JODGATI_DATA folder, a jodgati-sim.db database and localhost. "
                       "Start it with ./run-demo.sh")


@contextlib.contextmanager
def db():
    """One writer at a time (SQLite). Commits on success."""
    with _db_lock:
        s = SessionLocal()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()


async def _scheduler():
    while True:
        await asyncio.sleep(3)
        try:
            await asyncio.to_thread(_tick)
        except Exception as e:  # keep the loop alive
            print("tick error:", e)


def _tick():
    with db() as s:
        flow.tick(s)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    origin = os.getenv("APP_ORIGIN", "")
    if origin and not origin.startswith("https://"):
        raise RuntimeError("Use the public HTTPS origin, or leave APP_ORIGIN empty for localhost.")
    if "jodgati-demo" in DATABASE_URL and not DEMO:
        raise RuntimeError("Use a dedicated accounts database.")
    clock.reset()
    init_db()
    with db() as s:
        if DEMO:
            if s.scalar(select(Account.user_id).limit(1)) is not None:
                raise RuntimeError("Demo mode cannot open a database with business accounts.")
            empty = not s.scalar(select(func.count(Member.id)))
        elif s.scalar(select(User.id).where(User.channel != "web").limit(1)) is not None:
            raise RuntimeError("Start with a clean accounts database.")
    if DEMO and empty:
        from ..seed import seed

        with _db_lock:
            seed()
    task = asyncio.create_task(_scheduler())
    if DEMO:
        from ..adapters import telegram

        try:
            await telegram.start_if_configured()
        except Exception as e:
            print("telegram adapter not started:", e)
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        if DEMO:
            with contextlib.suppress(Exception):
                await telegram.stop()


app = FastAPI(title="Jodgati", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
access.install(app)
app.include_router(network.router)
legacy = APIRouter()


@app.exception_handler(flow.FlowError)
async def conflict(request, exc):
    return JSONResponse({"detail": exc.code}, status_code=409)


def _user(s, user_id: int) -> User:
    access.check_user(user_id)
    u = s.get(User, user_id)
    if u is None:
        raise HTTPException(404, "user not found")
    return u


def _ob(o: Outbox) -> dict:
    return {"id": o.id, "dir": "out", "key": o.key, "text": o.text, "buttons": o.buttons,
            "at": o.created_at.isoformat()}


# ------------------------------------------------------------------ health, admin, clock


@legacy.get("/api/sample/{name}")
def sample(name: str):
    names = {"markings.jpg": "demo-markings.jpg", "register.png": "register.png",
             "stock.csv": "stock.csv", "stock.xlsx": "stock.xlsx"}
    if name not in names:
        raise HTTPException(404)
    return FileResponse(Path(__file__).resolve().parents[3] / "demo" / names[name])


@app.get("/api/health")
def health():
    return {"ok": True, "demo": True} if DEMO else {"ok": True}


@app.get("/api/time")
def server_time():
    return {"now": clock.now()}


@legacy.post("/api/admin/seed")
def admin_seed():
    with _db_lock:
        from ..seed import seed

        _IMPORT_TABLES.clear()
        return seed()


class ClockIn(BaseModel):
    advance_min: float | None = Field(None, ge=0, le=1440)
    speed: float | None = Field(None, ge=0, le=60)
    jump: str | None = None  # "work" (11:00 on a working day) | "sunday_night" (Sun 22:00 IST)
    tick: bool = True


@legacy.get("/api/admin/clock")
def get_clock():
    return clock.state()


@legacy.post("/api/admin/clock")
def set_clock(body: ClockIn):
    if body.jump == "work":
        target = clock.working_morning()
        if target < clock.now():
            import datetime as dt
            target = clock.working_morning(target + dt.timedelta(days=1))
        clock.set_to(target)
    elif body.jump == "sunday_night":
        clock.set_to(clock.next_sunday_night())
    if body.advance_min:
        clock.advance(body.advance_min)
    if body.speed is not None:
        clock.set_speed(body.speed)
    if body.tick:
        _tick()
    return clock.state()


# ------------------------------------------------------------------ simulator (channel = web)


@legacy.get("/api/sim/personas")
def personas():
    with db() as s:
        out = []
        for u in s.scalars(select(User).order_by(User.id)).all():
            m = s.get(Member, u.member_id) if u.member_id else None
            out.append({"id": u.id, "name": u.name, "lang": u.lang, "roles": u.roles,
                        "member": m.name if m else None, "member_type": m.type if m else None,
                        "member_id": m.id if m else None})
        return out


class SimIn(BaseModel):
    text: str | None = None
    data: str | None = None


@legacy.post("/api/sim/{user_id}/send")
def sim_send(user_id: int, body: SimIn):
    with db() as s:
        u = _user(s, user_id)
        log(s, "user", u.id, "INBOUND", text=body.text, data=body.data)
        handle(s, u, {"text": body.text} if body.text is not None else {"data": body.data})
    return {"ok": True}


@legacy.post("/api/sim/{user_id}/photo")
async def sim_photo(user_id: int, file: UploadFile = File(...), caption: str = Form("")):
    data = await _upload(file)
    path = _save_upload(file.filename or "photo.jpg", data)
    await _prefetch_vision("markings", path)
    with db() as s:
        u = _user(s, user_id)
        log(s, "user", u.id, "INBOUND", photo=path.name, text=caption or None)
        handle(s, u, {"photo": str(path), "caption": caption})
    return {"ok": True}


@legacy.get("/api/sim/{user_id}/messages")
def sim_messages(user_id: int, after: int = 0):
    with db() as s:
        u = _user(s, user_id)
        outs = s.scalars(select(Outbox).where(Outbox.user_id == u.id).order_by(Outbox.id)).all()
        ins = s.scalars(select(Event).where(Event.entity == "user", Event.entity_id == u.id,
                                            Event.type == "INBOUND").order_by(Event.id)).all()
        items = [_ob(o) for o in outs]
        for e in ins:
            label = e.payload.get("text") or e.payload.get("data") or ("[photo]" if e.payload.get("photo") else "")
            if e.payload.get("data"):
                label = _button_label(s, u.id, e.payload["data"]) or label
            items.append({"id": f"in{e.id}", "dir": "in", "text": label, "at": e.at.isoformat(),
                          "is_button": bool(e.payload.get("data"))})
        items.sort(key=lambda x: x["at"])
        return {"user": {"id": u.id, "name": u.name, "lang": u.lang}, "items": items, "clock": clock.state()}


def _button_label(s, user_id: int, data: str) -> str | None:
    for o in s.scalars(select(Outbox).where(Outbox.user_id == user_id).order_by(Outbox.id.desc())).all()[:30]:
        for row in o.buttons:
            for b in row:
                if b["data"] == data:
                    return b["label"]
    return None


class LangIn(BaseModel):
    lang: str


@legacy.post("/api/users/{user_id}/lang")
def set_lang(user_id: int, body: LangIn):
    with db() as s:
        u = _user(s, user_id)
        if body.lang in ("en", "hi", "mr"):
            u.lang = body.lang
        return {"id": u.id, "lang": u.lang}


# ------------------------------------------------------------------ identification


class TextIn(BaseModel):
    text: str = Field(max_length=300)
    lang: str = "en"


def _ident_out(res: dict, lang: str) -> dict:
    for c in res["candidates"]:
        c["label"] = part_label(lang, c["spec_id"])
        c["notes_text"] = [reason_text(lang, n) for n in c["notes"]]
    return res


@app.post("/api/identify/text")
def identify_text(body: TextIn):
    return _ident_out(identify(body.text).as_dict(), body.lang)


class VernierIn(BaseModel):
    id: float = Field(gt=0, le=3000)
    od: float = Field(gt=0, le=3000)
    w: float | None = Field(None, gt=0, le=3000)
    seal: str | None = None
    lang: str = "en"


@app.post("/api/identify/vernier")
def identify_vernier(body: VernierIn):
    hits = snap_bearing(body.id, body.od, body.w, body.seal)
    return {"candidates": [{"spec_id": h.spec.id, "label": part_label(body.lang, h.spec.id),
                            "designation": h.designation, "error_mm": h.error_mm,
                            "notes_text": [reason_text(body.lang, n.as_dict()) for n in h.notes]} for h in hits[:4]],
            "question": "ask_width" if len(hits) > 1 and body.w is None else None}


async def _prefetch_vision(task: str, path: Path) -> None:
    """Run the (possibly slow) live vision call off the event loop and outside the DB lock."""
    from ..vision import llm

    await asyncio.to_thread(llm.run, task, str(path))


async def _upload(file):
    data = await file.read(5_000_001)
    if len(data) > 5_000_000:
        raise HTTPException(413, "File exceeds 5 MB")
    return data


def _save_upload(name: str, data: bytes) -> Path:
    h = hashlib.sha256(data).hexdigest()
    ext = Path(name).suffix.lower() or ".bin"
    path = UPLOADS / f"{h[:16]}{ext}"
    path.write_bytes(data)
    return path


def _photo_actor(kind: str, user_id: int, member_id: int = 0) -> tuple[int, int]:
    """Signed in (accounts app, Capture phone app): the session decides who is asking, whatever
    the form says, and photo reading is rate limited because it can spend the vision API key."""
    actor = access._actor.get()
    if actor is None:  # three-phone demo and tests: no logins
        return user_id, member_id
    consume((f"photo:{kind}:user:{actor['user_id']}", 30, 600))
    return actor["user_id"], actor["member_id"]


@app.post("/api/identify/markings")
async def identify_markings(file: UploadFile = File(...), user_id: int = Form(0), lang: str = Form("en")):
    from ..vision import llm, markings
    if user_id:
        access.check_user(user_id)
    user_id, _ = _photo_actor("markings", user_id)

    data = await _upload(file)
    path = _save_upload(file.filename or "photo.jpg", data)
    recorded = llm.fixture_path("markings", data).exists()
    await _prefetch_vision("markings", path)
    with db() as s:
        u = s.get(User, user_id) if user_id else None
        res = markings.read_markings(s, str(path), u)
        cap = Capture(user_id=user_id or None, mode="markings", file_ref=path.name,
                      sha256=hashlib.sha256(data).hexdigest(), created_at=clock.now())
        if res is None:
            cap.status, cap.result = "unreadable", {}
            s.add(cap)
            return {"text": None, "result": None, "capture_id": None}
        text, ident = res
        out = _ident_out(ident.as_dict(), lang)
        cap.status, cap.result = "read", {"text": text, "candidates": [c["spec_id"] for c in out["candidates"]]}
        s.add(cap)
        s.flush()
        return {"text": text, "result": out, "recorded": recorded, "capture_id": cap.id}


@app.post("/api/identify/measure")
async def identify_measure(file: UploadFile = File(...), user_id: int = Form(0), lang: str = Form("en"),
                           seal: str = Form("")):
    from ..measure import measure as M
    if user_id:
        access.check_user(user_id)
    user_id, _ = _photo_actor("measure", user_id)

    data = await _upload(file)
    path = _save_upload(file.filename or "measure.jpg", data)
    res = M.measure_photo(str(path))
    with db() as s:
        cap = Capture(user_id=user_id or None, mode="measure", file_ref=path.name,
                      sha256=hashlib.sha256(data).hexdigest(), quality=res.get("quality", {}),
                      result=res, status="measured" if res.get("ok") else "retake", created_at=clock.now())
        s.add(cap)
    if res.get("ok"):
        hits = snap_bearing(res["id_mm"], res["od_mm"], None, seal or None)
        res["candidates"] = [{"spec_id": h.spec.id, "label": part_label(lang, h.spec.id), "error_mm": h.error_mm}
                             for h in hits[:4]]
    return res


@legacy.get("/api/card.png")
def card_png():
    import cv2
    from fastapi.responses import Response

    from ..measure.measure import card_image

    ok, buf = cv2.imencode(".png", card_image())
    return Response(buf.tobytes(), media_type="image/png",
                    headers={"Content-Disposition": 'inline; filename="jodgati-measuring-card.png"'})


# ------------------------------------------------------------------ stock


def _stock_out(s, ln: Stock, lang: str = "en") -> dict:
    days = int((clock.now() - ln.last_confirmed_at).total_seconds() // 86400)
    return {"id": ln.id, "spec_id": ln.spec_id, "label": part_label(lang, ln.spec_id), "family": ln.family,
            "qty": ln.qty, "reserved_qty": ln.reserved_qty, "minimum_keep": ln.minimum_keep, "location": ln.location, "source": ln.source,
            "raw_texts": ln.raw_texts, "days_since": days, "stale": days > 90,
            "last_confirmed_at": ln.last_confirmed_at.isoformat()}


@legacy.get("/api/members")
def members():
    with db() as s:
        out = []
        for m in s.scalars(select(Member).order_by(Member.id)).all():
            n = s.scalar(select(func.count(Stock.id)).where(Stock.member_id == m.id))
            out.append({"id": m.id, "name": m.name, "type": m.type, "area": m.area, "lat": m.lat, "lon": m.lon,
                        "vouched": bool(m.vouched_by), "trust": m.trust, "stock_lines": n,
                        "categories": m.categories, "rs_per_hour": m.rs_per_hour})
        if access._actor.get():
            return [{k: x[k] for k in ("id", "type", "lat", "lon", "vouched")} for x in out]
        return out


class PickupIn(BaseModel):
    pickup: str = Field(min_length=5, max_length=80)
    phone: str = Field(pattern=r"^\+?[0-9]{10,15}$")
    prep_min: int = Field(strict=True, ge=1, le=240)
    always_open: bool = False


@app.post("/api/account/pickup")
def pickup(body: PickupIn):
    actor = access._actor.get()
    address = " ".join(body.pickup.split())
    if len(address) < 5:
        raise HTTPException(422, "Enter a pickup address.")
    with db() as s:
        m = s.get(Member, actor["member_id"])
        if (m.phone, m.contact_name) != (body.phone, address):
            if s.scalar(select(Deal.id).filter_by(holder_member_id=m.id, status="ACCEPTED")):
                raise HTTPException(409, "Complete active pickups before changing contact details.")
            m.vouched_by = None
            m.phone, m.contact_name = body.phone, address
            log(s, "member", m.id, "REVIEW_REQUESTED")
        m.prep_min, m.is_24x7 = body.prep_min, body.always_open
        return access.accounts.describe(s, s.get(Account, actor["user_id"]))


def sole_factory_reviewer(s, actor):
    member = s.get(Member, actor["member_id"])
    if not member or member.type != "factory" or member.status != "active":
        return False
    users = s.scalars(select(User).join(Account, Account.user_id == User.id).where(Account.disabled.is_(False)))
    admins = [(u.id, u.member_id) for u in users if "admin" in u.roles]
    return admins == [(actor["user_id"], member.id)]


@app.get("/api/approvals")
def approvals():
    with db() as s:
        actor = access._actor.get()
        allow_self = sole_factory_reviewer(s, actor)
        rows = s.execute(select(Member, Account).join(User, User.member_id == Member.id)
                         .join(Account, Account.user_id == User.id).where(
                             Member.vouched_by.is_(None), Member.phone.is_not(None),
                             Account.disabled.is_(False)))
        return [{"id": m.id, "business": m.name, "area": m.area, "email": a.email,
                 "phone": m.phone, "pickup": m.contact_name, "own": m.id == actor["member_id"]}
                for m, a in rows if allow_self or m.id != actor["member_id"]]


class Approval(BaseModel):
    self_approve: bool = False
    pickup: str
    phone: str


@app.post("/api/members/{member_id}/vouch")
def vouch(member_id: int, body: Approval):
    actor = access._actor.get()
    own = actor["member_id"] == member_id
    with db() as s:
        if own and not (body.self_approve and sole_factory_reviewer(s, actor)):
            raise HTTPException(403, "Only the sole reviewer can confirm their own factory.")
        if body.self_approve and not own:
            raise HTTPException(403, "Self-approval only applies to your own factory.")
        m = s.get(Member, member_id)
        if not m or not m.phone or (m.phone, m.contact_name) != (body.phone, body.pickup):
            raise HTTPException(409, "Refresh the list and verify the current pickup details.")
        if not m.vouched_by:
            m.vouched_by, m.trust = f"reviewer:{actor['user_id']}", max(m.trust, 0.8)
            log(s, "member", m.id, "VOUCHED", reviewer=actor["user_id"], self_approved=own)
            flow.check_emergency_stock(s, m.id)
        return {"id": m.id, "vouched": True}


def verified_part(marking: str, family: str):
    result = identify(marking)
    if not result.ok:
        raise HTTPException(422, "Enter one complete part code, a nut size, a bolt size and length, "
                            "or OEM followed by the manufacturer and part number.")
    if family and result.best.family != family:
        raise HTTPException(422, "The marking does not match the selected part type.")
    if result.best.family == "BRG-DGBB":
        tier, reason = assess(marking, marking)
        if tier != "EXACT":
            raise HTTPException(422, reason)
    else:
        reason = result.best.display
    return result.best, reason


class StockEntry(BaseModel):
    family: str = Field("", max_length=20)
    marking: str = Field(min_length=1, max_length=100)
    qty: int = Field(strict=True, ge=1, le=1000000)


@app.post("/api/stock")
def set_quantity(body: StockEntry):
    row = intake.parse_row(body.marking.strip(), body.qty)
    verified_part(body.marking, body.family)
    if row["status"] != "ok":
        raise HTTPException(422, "Check the marking and quantity in pieces.")
    with db() as s:
        member = s.get(Member, access._actor.get()["member_id"])
        result = intake.commit_rows(s, member, [row], "web")
        flow.check_emergency_stock(s, member.id)
        return result


@app.get("/api/stock")
def list_stock(member_id: int, lang: str = "en", q: str = "", family: str = ""):
    access.check_member(member_id)
    with db() as s:
        stmt = select(Stock).where(Stock.member_id == member_id)
        if family:
            stmt = stmt.where(Stock.family == family)
        lines = [_stock_out(s, ln, lang) for ln in s.scalars(stmt.order_by(Stock.family, Stock.spec_id)).all()]
        if q:
            ql = q.lower()
            lines = [x for x in lines if ql in x["label"].lower() or any(ql in r.lower() for r in x["raw_texts"])]
        reviews = [{"id": r.id, "raw_text": r.raw_text, "qty": r.qty, "reason": r.reason, "source": r.source}
                   for r in s.scalars(select(ReviewItem).where(ReviewItem.member_id == member_id,
                                                               ReviewItem.status == "open")).all()]
        return {"lines": lines, "review": reviews,
                "low": [x for x in lines if x["qty"] <= x["minimum_keep"] or x["qty"] == 0]}


class StockPatch(BaseModel):
    qty: int | None = Field(None, strict=True, ge=0, le=1000000)
    minimum_keep: int | None = Field(None, strict=True, ge=0, le=1000000)
    confirm: bool = False


@app.patch("/api/stock/{stock_id}")
def patch_stock(stock_id: int, body: StockPatch):
    with db() as s:
        ln = s.get(Stock, stock_id)
        if ln is None:
            raise HTTPException(404)
        access.check_member(ln.member_id)
        if body.qty is not None:
            ln.qty = max(0, body.qty)
        if body.minimum_keep is not None:
            ln.minimum_keep = max(0, body.minimum_keep)
        if ln.qty < ln.minimum_keep + ln.reserved_qty:
            raise HTTPException(409, "Quantity must cover the minimum and all reservations")
        if body.confirm or body.qty is not None:
            ln.last_confirmed_at = clock.now()
        flow.check_emergency_stock(s, ln.member_id)
        return _stock_out(s, ln)


class ConfirmIn(BaseModel):
    member_id: int
    ids: list[int] | None = None


@app.post("/api/stock/confirm")
def confirm_stock(body: ConfirmIn):
    access.check_member(body.member_id)
    with db() as s:
        stmt = select(Stock).where(Stock.member_id == body.member_id)
        if body.ids:
            stmt = stmt.where(Stock.id.in_(body.ids))
        n = 0
        for ln in s.scalars(stmt).all():
            ln.last_confirmed_at = clock.now()
            n += 1
        log(s, "member", body.member_id, "STOCK_CONFIRMED", n=n)
        return {"confirmed": n}


class ChatStockIn(BaseModel):
    member_id: int
    text: str
    commit: bool = False


@legacy.post("/api/stock/chat")
def stock_chat(body: ChatStockIn):
    from ..convo.engine import _aliases

    with db() as s:
        rows = intake.parse_chat(body.text, _aliases(s))
        res = None
        if body.commit:
            res = intake.commit_rows(s, s.get(Member, body.member_id), rows, "chat")
        return {"rows": rows, "committed": res}


def _revisions(s, member_id):
    return {str(line.id): line.revision for line in s.scalars(select(Stock).filter_by(member_id=member_id))}


@app.post("/api/stock/import")
async def stock_import(member_id: int = Form(...), file: UploadFile = File(...)):
    access.check_member(member_id)
    if Path(file.filename or "").suffix.lower() not in (".xlsx", ".csv"):
        raise HTTPException(400, "Choose a CSV or XLSX file")
    data = await _upload(file)

    try:
        table = intake.read_table(file.filename or "upload.csv", data)
    except Exception:
        raise HTTPException(400, "Check the spreadsheet format and size.") from None
    if not table or len(table) > 2001:
        raise HTTPException(400, "Choose a sheet with 1–2000 rows")
    mapping = intake.guess_mapping(table)
    if len(table) - mapping["header_row"] - 1 > 2000:
        raise HTTPException(400, "At most 2000 data rows")
    with db() as s:
        rows = intake.rows_from_table(table, mapping)
        imp = StockImport(member_id=member_id, revisions=_revisions(s, member_id), filename=file.filename or "upload", mapping=mapping, rows=rows,
                          created_at=clock.now())
        s.add(imp)
        s.flush()
        imp_id = imp.id
    if len(_IMPORT_TABLES) >= 16:
        _IMPORT_TABLES.pop(next(iter(_IMPORT_TABLES)), None)
    _IMPORT_TABLES[imp_id] = table
    return {"id": imp_id, "mapping": mapping, "rows": rows, "n_ok": sum(r["status"] == "ok" for r in rows),
            "n_review": sum(r["status"] != "ok" for r in rows), "preview_header": table[:3]}


_IMPORT_TABLES: dict[int, list] = {}


class RemapIn(BaseModel):
    columns: dict[str, int | None]
    header_row: int


@app.post("/api/stock/import/{imp_id}/remap")
def stock_remap(imp_id: int, body: RemapIn):
    table = _IMPORT_TABLES.get(imp_id)
    if table is None:
        raise HTTPException(404, "upload expired, please upload again")
    with db() as s:
        imp = s.get(StockImport, imp_id)
        if not imp or imp.status != "preview":
            raise HTTPException(409, "Preview expired")
        access.check_member(imp.member_id)
        if len(table) - body.header_row - 1 > 2000 or not -1 <= body.header_row < len(table) or any(
            i is not None and not 0 <= i < max(map(len, table)) for i in body.columns.values()
        ):
            raise HTTPException(400, "Invalid column mapping")
        mapping = {"columns": body.columns, "header_row": body.header_row, "header": imp.mapping.get("header", [])}
        imp.mapping = mapping
        imp.rows = intake.rows_from_table(table, mapping)
        return {"id": imp.id, "mapping": mapping, "rows": imp.rows}


@app.post("/api/stock/import/{imp_id}/commit")
def stock_commit(imp_id: int):
    with db() as s:
        imp = s.get(StockImport, imp_id)
        if imp is None or imp.status != "preview":
            raise HTTPException(409, "already committed or missing")
        access.check_member(imp.member_id)
        if _revisions(s, imp.member_id) != imp.revisions:
            raise HTTPException(409, "Stock changed. Upload again for a fresh preview.")
        source = imp.mapping.get("source", "excel")
        res = intake.commit_rows(s, s.get(Member, imp.member_id), imp.rows, source)
        flow.check_emergency_stock(s, imp.member_id)
        _IMPORT_TABLES.pop(imp_id, None)
        imp.status = "committed"
        return res


@app.post("/api/stock/register-photo")
async def register_photo(member_id: int = Form(0), file: UploadFile = File(...)):
    if member_id:
        access.check_member(member_id)
    _, member_id = _photo_actor("register", 0, member_id)
    if not member_id:
        raise HTTPException(422, "Choose whose stock this register belongs to.")
    from ..vision import llm, register

    data = await _upload(file)
    path = _save_upload(file.filename or "register.jpg", data)
    recorded = llm.fixture_path("register", data).exists()
    await _prefetch_vision("register", path)
    with db() as s:
        rows = register.extract_rows(s, str(path))
        if rows is None:
            return {"rows": None, "error": "unreadable"}
        imp = StockImport(member_id=member_id, revisions=_revisions(s, member_id), filename=path.name, mapping={"source": "photo"}, rows=rows,
                          created_at=clock.now())
        s.add(imp)
        s.flush()
        return {"id": imp.id, "rows": rows, "recorded": recorded, "n_ok": sum(r["status"] == "ok" for r in rows),
                "n_review": sum(r["status"] != "ok" for r in rows)}


class FixIn(BaseModel):
    text: str
    qty: int | None = None


@app.post("/api/review/{item_id}/fix")
def review_fix(item_id: int, body: FixIn):
    with db() as s:
        item = s.get(ReviewItem, item_id)
        if item:
            access.check_member(item.member_id)
        if item is None:
            raise HTTPException(404)
        result = intake.fix_review_item(s, item, body.text, body.qty)
        if result["status"] == "ok":
            flow.check_emergency_stock(s, item.member_id)
        return result


@app.post("/api/review/{item_id}/drop")
def review_drop(item_id: int):
    with db() as s:
        item = s.get(ReviewItem, item_id)
        if item:
            access.check_member(item.member_id)
        if item is None:
            raise HTTPException(404)
        item.status = "dropped"
        return {"ok": True}


# ------------------------------------------------------------------ requests


class RequestIn(BaseModel):
    family: str = Field("", max_length=20)
    user_id: int
    marking: str = Field(min_length=1, max_length=100)
    budget_min: int = Field(60, strict=True, gt=0, le=1440)
    baseline_hours: float = Field(24, gt=0, le=720)
    hourly_rate: int = Field(20000, strict=True, ge=0, le=10000000)
    qty: int = Field(1, strict=True, gt=0, le=1000000)
    urgency: str = "line_down"
    note: str | None = Field(None, max_length=500)


@app.post("/api/requests")
def create_request(body: RequestIn):
    with db() as s:
        u = _user(s, body.user_id)
        part, reason = verified_part(body.marking, body.family)
        if body.urgency not in ("line_down", "planned", "24h"):
            raise HTTPException(422, "Invalid urgency")
        r = flow.create_request(s, u, part.spec_id, body.qty, body.urgency, note=body.note,
                                raw_text=body.marking, budget_min=body.budget_min, draft=True,
                                baseline_days=body.baseline_hours / 24, hourly_rate=body.hourly_rate)
        return {"id": r.id, "status": r.status, "evidence": reason}


def _owned(s, req_id):
    req = s.get(Request, req_id)
    if not req:
        raise HTTPException(404)
    access.check_user(req.requester_user_id)
    return req


@app.post("/api/requests/{req_id}/confirm")
def confirm_request(req_id: int):
    with db() as s:
        r = _owned(s, req_id)
        flow.start_broadcast(s, r)
        return {"id": r.id, "deadline": r.needed_by_at}


@app.get("/api/requests/{req_id}/offers")
def get_offers(req_id: int):
    with db() as s:
        return reservations.offers(s, _owned(s, req_id), clock.now())


class AcceptIn(BaseModel):
    offer_id: int
    acknowledge: bool = False


@app.post("/api/requests/{req_id}/accept")
def accept(req_id: int, body: AcceptIn):
    with db() as s:
        r = _owned(s, req_id)
        deal = s.scalar(select(Deal).filter_by(request_id=r.id, broadcast_id=body.offer_id, status="PROPOSED"))
        if not deal:
            raise HTTPException(409, "Offer no longer available")
        codes = []
        flow.respond_offer(s, deal.id, _user(s, r.requester_user_id), True, body.acknowledge, codes)
        return {"deal_id": deal.id, "code": codes[0], "expires": deal.expires_at}


class StepIn(BaseModel):
    user_id: int
    code: str = Field("", max_length=6)


@app.post("/api/deals/{deal_id}/{step}")
def handoff(deal_id: int, step: str, body: StepIn):
    with db() as s:
        user = _user(s, body.user_id)
        deal = s.get(Deal, deal_id)
        if not deal:
            raise HTTPException(404)
        if step == "regenerate":
            return {"code": reservations.regenerate(s, deal, user)}
        result = flow.handoff(s, deal_id, user, step, body.code)
    if result == "invalid":
        raise HTTPException(409, "Invalid or expired pickup code")
    return {"outcome": result}


@app.get("/api/inbox")
def inbox(user_id: int):
    with db() as s:
        user = _user(s, user_id)
        rows = []
        member = s.get(Member, user.member_id)
        pending = (select(Broadcast, Request, Member.area)
                   .join(Request, Broadcast.request_id == Request.id)
                   .join(Member, Member.id == Request.requester_member_id)
                   .join(Stock, Stock.id == Broadcast.stock_id)
                   .where(Broadcast.member_id == member.id, Broadcast.reply.is_(None),
                          Request.status.in_(flow.ACTIVE), Request.needed_by_at > clock.now(),
                          Stock.member_id == member.id, Stock.qty >= Stock.minimum_keep + Stock.reserved_qty + Request.qty)
                   .order_by((Request.urgency == "line_down").desc(), Request.needed_by_at))
        if member.vouched_by and member.status == "active":
            for b, req, area in s.execute(pending):
                rows.append({"request_id": req.id, "id": b.id, "part": req.raw_text, "qty": req.qty,
                             "area": area, "wave": b.wave, "deadline": req.needed_by_at,
                             "emergency": req.urgency == "line_down",
                             "can_share": member.type == "factory" and req.urgency == "line_down"})
        holds = s.scalars(select(Deal).filter_by(holder_member_id=user.member_id, status="ACCEPTED"))
        pickup_rows = []
        for deal in holds:
            req = s.get(Request, deal.request_id)
            pickup_rows.append({"id": deal.id, "type": deal.type, "request_id": req.id, "part": req.raw_text, "qty": req.qty,
                                "buyer": s.get(Member, req.requester_member_id).name, "expires": deal.expires_at})
        return {"alerts": rows, "holds": pickup_rows}


@app.get("/api/requests")
def list_requests(user_id: int | None = None, limit: int = 30, live: bool = False):
    """live=true: only requests made through the app (seeded history has no event trail)."""
    with db() as s:
        if access._actor.get():
            if user_id is not None:
                access.check_user(user_id)
            user_id = access._actor.get()["user_id"]
        stmt = select(Request)
        if user_id:
            stmt = stmt.where(Request.requester_user_id == user_id)
        if live:
            live_ids = select(Event.entity_id).where(Event.entity == "request", Event.type == "IDENTIFIED")
            stmt = stmt.where(Request.id.in_(live_ids))
        stmt = stmt.order_by(Request.id.desc()).limit(min(max(limit, 1), 100))
        return [_req_out(s, r) for r in s.scalars(stmt).all()]


def _req_out(s, r: Request, lang: str = "en") -> dict:
    asked = s.scalar(select(func.count(Broadcast.id)).where(Broadcast.request_id == r.id))
    yes = s.scalar(select(func.count(Broadcast.id)).where(Broadcast.request_id == r.id,
                                                          Broadcast.reply.in_(["have", "equivalent"])))
    m = s.get(Member, r.requester_member_id)
    return {"id": r.id, "spec_id": r.spec_id, "label": part_label(lang, r.spec_id), "qty": r.qty,
            "marking": r.raw_text, "deadline": r.needed_by_at, "budget": r.budget_min,
            "hourly_rate": r.hourly_rate, "baseline": r.baseline_days * 24, "stopped": r.stopped_at,
            "closed": r.closed_at, "user_id": r.requester_user_id,
            "urgency": r.urgency, "status": r.status, "wave": r.wave, "asked": asked, "yes": yes,
            "requester": m.name if m else None, "requester_member_id": r.requester_member_id,
            "first_yes_at": r.first_yes_at.isoformat() if r.first_yes_at else None,
            "delivered_at": r.delivered_at.isoformat() if r.delivered_at else None, "created_at": r.created_at.isoformat(),
            "rs_saved": r.rs_saved, "hours_saved": r.hours_saved}


@app.get("/api/requests/{req_id}")
def get_request(req_id: int, lang: str = "en"):
    with db() as s:
        r = _owned(s, req_id)
        out = _req_out(s, r, lang)
        out["now"] = clock.now()
        out["timeline"] = [{"type": e.type, "at": e.at.isoformat(), "payload": e.payload}
                           for e in s.scalars(select(Event).where(Event.entity == "request", Event.entity_id == r.id)
                                              .order_by(Event.id)).all()]
        out["offers"] = reservations.offers(s, r, clock.now())
        out["broadcasts"] = []
        if access._actor.get() is None:
            for b in s.scalars(select(Broadcast).filter_by(request_id=r.id).order_by(Broadcast.id)):
                out["broadcasts"].append({"id": b.id, "member_id": b.member_id, "wave": b.wave,
                                          "tier": b.tier, "reply": b.reply})
        deal = s.get(Deal, r.accepted_deal_id) if r.accepted_deal_id else None
        if deal:
            out["deal"] = {"id": deal.id, "type": deal.type, "price": deal.price, "tier": deal.tier,
                           "status": deal.status, "expires": deal.expires_at,
                           "holder": s.get(Member, deal.holder_member_id).name, "operator": deal.holder_user_id,
                           "tasks": [{"kind": t.kind, "status": t.status, "started_at": t.started_at.isoformat(),
                                      "updated_at": t.updated_at.isoformat(), "detail": t.detail}
                                     for t in s.scalars(select(HandoffTask).where(HandoffTask.deal_id == deal.id))]}
            if deal.status == "ACCEPTED":
                supplier = s.get(Member, deal.holder_member_id)
                out["deal"].update(pickup=supplier.contact_name, phone=supplier.phone, area=supplier.area)
        return out


class ReplyIn(BaseModel):
    user_id: int
    kind: str
    marking: str = Field("", max_length=100)


@app.post("/api/broadcasts/{bid}/reply")
def broadcast_reply(bid: int, body: ReplyIn):
    with db() as s:
        try:
            user = _user(s, body.user_id)
            if body.kind == "equivalent":
                b = s.get(Broadcast, bid)
                if not b or b.member_id != user.member_id or "holder" not in user.roles:
                    raise HTTPException(403)
                r = s.get(Request, b.request_id)
                tier, reason = assess(r.raw_text or "", body.marking)
                if tier != "EXACT":
                    raise HTTPException(409, reason)
            kind = "have" if body.kind == "equivalent" else body.kind
            return {"outcome": flow.reply(s, bid, user, kind, direct=True)}
        except flow.FlowError as e:
            raise HTTPException(400, e.code)


@app.post("/api/requests/{req_id}/cancel")
def cancel(req_id: int, body: ReplyIn):
    with db() as s:
        r = _owned(s, req_id)
        try:
            flow.cancel_request(s, r, _user(s, body.user_id))
        except flow.FlowError as e:
            raise HTTPException(400, e.code)
        return {"status": r.status}


# ------------------------------------------------------------------ dashboard


def _median(xs):
    return round(statistics.median(xs), 1) if xs else None


@app.get("/api/dashboard/metrics")
def dashboard_metrics():
    with db() as s:
        reqs = s.scalars(select(Request).where(Request.broadcast_at.is_not(None))).all()
        done = [r for r in reqs if r.status in ("CLOSED", "UNFILLED", "DELIVERED")]
        first_yes = [(r.first_yes_at - r.created_at).total_seconds() / 60 for r in reqs if r.first_yes_at]
        to_part = [(r.delivered_at - r.created_at).total_seconds() / 3600 for r in reqs if r.delivered_at]
        matched = [r for r in done if r.first_yes_at]
        filled = [r for r in done if r.status in ("CLOSED", "DELIVERED")]
        by_family: dict[str, dict] = {}
        for r in done:
            fam = Spec.parse(r.spec_id).family
            d = by_family.setdefault(fam, {"family": fam, "requests": 0, "filled": 0})
            d["requests"] += 1
            d["filled"] += r.status in ("CLOSED", "DELIVERED")
        lines = s.scalars(select(Stock)).all()
        now = clock.now()
        fresh = sum(1 for ln in lines if (now - ln.last_confirmed_at).days <= 30)
        types = dict(s.execute(select(Member.type, func.count(Member.id)).group_by(Member.type)).all())
        return {
            "median_to_part_min": _median([h * 60 for h in to_part]),
            "weekly": _weekly(reqs, now), "areas": _areas(s, reqs),
            "map": {"src": "/nagpur-map.png", **{k: network.MAP[k] for k in ("width", "height", "credit")}},
            "acceptance_rate": sum(r.accepted_at is not None for r in reqs) / len(reqs) if reqs else None,
            "delivery_rate": len(filled) / len(reqs) if reqs else None,
            "requests": len(reqs), "open": sum(r.status not in flow.TERMINAL for r in reqs),
            "median_first_yes_min": _median(first_yes), "median_to_part_h": _median(to_part),
            "match_rate": round(len(matched) / len(done), 3) if done else None,
            "fill_rate": round(len(filled) / len(done), 3) if done else None,
            "rs_saved": round(sum(r.rs_saved or 0 for r in reqs)),
            "hours_saved": round(sum(r.hours_saved or 0 for r in reqs), 1),
            "stock_lines": len(lines), "fresh_30d_pct": round(100 * fresh / len(lines), 1) if lines else None,
            "members_by_type": types, "by_family": sorted(by_family.values(), key=lambda d: -d["requests"]),
            "clock": clock.state(),
        }


def _weekly(reqs, now, weeks: int = 8) -> list[dict]:
    """Requests per week (Monday start, IST cluster clock), oldest first."""
    import datetime as dt

    start = (now - dt.timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = [{"week": (start - dt.timedelta(weeks=weeks - 1 - i)).date().isoformat(),
             "filled": 0, "unfilled": 0, "open": 0} for i in range(weeks)]
    first = start - dt.timedelta(weeks=weeks - 1)
    for r in reqs:
        if r.created_at < first:
            continue
        row = rows[min(weeks - 1, (r.created_at - first).days // 7)]
        key = ("filled" if r.status in ("CLOSED", "DELIVERED") else
               "open" if r.status not in flow.TERMINAL else "unfilled")
        row[key] += 1
    return rows


def _areas(s, reqs) -> list[dict]:
    """Members, approved suppliers and requests per industrial area (area level only)."""
    members = s.execute(select(Member.id, Member.area, Member.vouched_by, Member.status)).all()
    area_of = {m.id: m.area for m in members}
    out = []
    for area in network.AREAS:
        x, y = network.map_position(*network.AREAS[area])
        here = [m for m in members if m.area == area]
        out.append({"area": area, "x": x, "y": y, "members": len(here),
                    "suppliers": sum(m.vouched_by is not None and m.status == "active" for m in here),
                    "requests": sum(area_of.get(r.requester_member_id) == area for r in reqs)})
    return out


@app.get("/api/dashboard/unmet")
def dashboard_unmet(limit: int = 5, lang: str = "en"):
    with db() as s:
        rows = s.scalars(select(Unmet).order_by(Unmet.count.desc()).limit(limit)).all()
        results = []
        for u in rows:
            total = s.scalar(select(func.count(Request.id)).where(
                Request.spec_id == u.spec_id, Request.broadcast_at.is_not(None)))
            ratio = u.count / total if total else 0
            results.append({"spec_id": u.spec_id, "label": part_label(lang, u.spec_id), "count": u.count,
                            "risk": "High" if ratio >= .30 else "Medium" if ratio >= .20 else "Low",
                            "last_requested_at": u.last_requested_at.isoformat()})
        return results


@legacy.get("/api/dashboard/events")
def dashboard_events(limit: int = 40):
    with db() as s:
        evs = s.scalars(select(Event).where(Event.type != "INBOUND").order_by(Event.id.desc()).limit(limit)).all()
        return [{"id": e.id, "entity": e.entity, "entity_id": e.entity_id, "type": e.type, "at": e.at.isoformat(),
                 "payload": e.payload} for e in evs]


# ------------------------------------------------------------------ web app


# Never register fixture handlers in the accounts service; only in tests or the local demo.
if DEMO or (DATABASE_URL == os.getenv("JODGATI_TEST_DATABASE") and DATABASE_URL.endswith("/tests.db")):
    app.include_router(legacy)


if (STATIC / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = (STATIC / path).resolve()
        if path.startswith("api/"):
            raise HTTPException(404)
        if path and f.is_relative_to(STATIC.resolve()) and f.is_file():
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")
