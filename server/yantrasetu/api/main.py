"""FastAPI server (SRS section 5.2). Run: uv run uvicorn yantrasetu.api.main:app --port 8765"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import statistics
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select

from ..convo.engine import handle
from ..convo.render import part_label, reason_text, tier_label
from ..core import clock, flow
from ..core.events import log
from ..core.matching import find_matches
from ..core.models import (DATA_DIR, Broadcast, Capture, Deal, Event, HandoffTask, Member, Outbox, Request,
                           ReviewItem, SessionLocal, Stock, StockImport, Unmet, User, init_db)
from ..ident.engine import identify
from ..ident.parsers import snap_bearing
from ..ident.spec import Spec
from ..intake import rows as intake

_db_lock = threading.RLock()
UPLOADS = DATA_DIR / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
STATIC = Path(os.environ.get("YANTRASETU_STATIC", Path(__file__).resolve().parents[2] / "static"))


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
    init_db()
    with db() as s:
        if s.scalar(select(func.count(Member.id))) == 0:
            from ..seed import seed

            seed()
    task = asyncio.create_task(_scheduler())
    try:
        from ..adapters import telegram

        await telegram.start_if_configured()
    except Exception as e:
        print("telegram adapter not started:", e)
    yield
    task.cancel()
    try:
        from ..adapters import telegram

        await telegram.stop()
    except Exception:
        pass


app = FastAPI(title="Yantrasetu", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _user(s, user_id: int) -> User:
    u = s.get(User, user_id)
    if u is None:
        raise HTTPException(404, "user not found")
    return u


def _ob(o: Outbox) -> dict:
    return {"id": o.id, "dir": "out", "key": o.key, "text": o.text, "buttons": o.buttons,
            "at": o.created_at.isoformat()}


# ------------------------------------------------------------------ health, admin, clock


@app.get("/api/health")
def health():
    return {"ok": True, "clock": clock.state()}


@app.post("/api/admin/seed")
def admin_seed():
    with _db_lock:
        from ..seed import seed

        return seed()


class ClockIn(BaseModel):
    advance_min: float | None = None
    speed: float | None = None
    jump: str | None = None  # "work" (11:00 on a working day) | "sunday_night" (Sun 22:00 IST)
    tick: bool = True


@app.get("/api/admin/clock")
def get_clock():
    return clock.state()


@app.post("/api/admin/clock")
def set_clock(body: ClockIn):
    if body.jump == "work":
        clock.set_to(clock.working_morning())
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


@app.get("/api/sim/personas")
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


@app.post("/api/sim/{user_id}/send")
def sim_send(user_id: int, body: SimIn):
    with db() as s:
        u = _user(s, user_id)
        log(s, "user", u.id, "INBOUND", text=body.text, data=body.data)
        handle(s, u, {"text": body.text} if body.text is not None else {"data": body.data})
    return {"ok": True}


@app.post("/api/sim/{user_id}/photo")
async def sim_photo(user_id: int, file: UploadFile = File(...), caption: str = Form("")):
    data = await file.read()
    path = _save_upload(file.filename or "photo.jpg", data)
    await _prefetch_vision("markings", path)
    with db() as s:
        u = _user(s, user_id)
        log(s, "user", u.id, "INBOUND", photo=path.name, text=caption or None)
        handle(s, u, {"photo": str(path), "caption": caption})
    return {"ok": True}


@app.get("/api/sim/{user_id}/messages")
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


@app.post("/api/users/{user_id}/lang")
def set_lang(user_id: int, body: LangIn):
    with db() as s:
        u = _user(s, user_id)
        if body.lang in ("en", "hi", "mr"):
            u.lang = body.lang
        return {"id": u.id, "lang": u.lang}


# ------------------------------------------------------------------ identification


class TextIn(BaseModel):
    text: str
    lang: str = "en"


def _ident_out(res: dict, lang: str) -> dict:
    for c in res["candidates"]:
        c["label"] = part_label(lang, c["spec_id"])
        c["notes_text"] = [reason_text(lang, n) for n in c["notes"]]
    return res


@app.post("/api/identify/text")
def identify_text(body: TextIn):
    from ..convo.engine import _aliases

    with db() as s:
        return _ident_out(identify(body.text, _aliases(s)).as_dict(), body.lang)


class VernierIn(BaseModel):
    id: float
    od: float
    w: float | None = None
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


def _save_upload(name: str, data: bytes) -> Path:
    h = hashlib.sha256(data).hexdigest()
    ext = Path(name).suffix.lower() or ".bin"
    path = UPLOADS / f"{h[:16]}{ext}"
    path.write_bytes(data)
    return path


@app.post("/api/identify/markings")
async def identify_markings(file: UploadFile = File(...), user_id: int = Form(0), lang: str = Form("en")):
    from ..vision import markings

    data = await file.read()
    path = _save_upload(file.filename or "photo.jpg", data)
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
        return {"text": text, "result": out, "capture_id": cap.id}


@app.post("/api/identify/measure")
async def identify_measure(file: UploadFile = File(...), user_id: int = Form(0), lang: str = Form("en"),
                           seal: str = Form("")):
    from ..measure import measure as M

    data = await file.read()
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


@app.get("/api/card.png")
def card_png():
    import cv2
    from fastapi.responses import Response

    from ..measure.measure import card_image

    ok, buf = cv2.imencode(".png", card_image())
    return Response(buf.tobytes(), media_type="image/png",
                    headers={"Content-Disposition": 'inline; filename="yantrasetu-measuring-card.png"'})


# ------------------------------------------------------------------ stock


def _stock_out(s, ln: Stock, lang: str = "en") -> dict:
    days = int((clock.now() - ln.last_confirmed_at).total_seconds() // 86400)
    return {"id": ln.id, "spec_id": ln.spec_id, "label": part_label(lang, ln.spec_id), "family": ln.family,
            "qty": ln.qty, "minimum_keep": ln.minimum_keep, "location": ln.location, "source": ln.source,
            "raw_texts": ln.raw_texts, "days_since": days, "stale": days > 90,
            "last_confirmed_at": ln.last_confirmed_at.isoformat()}


@app.get("/api/members")
def members():
    with db() as s:
        out = []
        for m in s.scalars(select(Member).order_by(Member.id)).all():
            n = s.scalar(select(func.count(Stock.id)).where(Stock.member_id == m.id))
            out.append({"id": m.id, "name": m.name, "type": m.type, "area": m.area, "lat": m.lat, "lon": m.lon,
                        "vouched": bool(m.vouched_by), "trust": m.trust, "stock_lines": n,
                        "categories": m.categories, "rs_per_hour": m.rs_per_hour})
        return out


@app.post("/api/members/{member_id}/vouch")
def vouch(member_id: int):
    """ON-3: association admin vouches a member: badge and starting trust 0.8."""
    with db() as s:
        m = s.get(Member, member_id)
        if m is None:
            raise HTTPException(404)
        if not m.vouched_by:
            m.vouched_by, m.trust = "Cluster association", max(m.trust, 0.8)
            log(s, "member", m.id, "VOUCHED")
        return {"id": m.id, "vouched": True, "trust": m.trust}


@app.get("/api/stock")
def list_stock(member_id: int, lang: str = "en", q: str = "", family: str = ""):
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
    qty: int | None = None
    minimum_keep: int | None = None
    confirm: bool = False


@app.patch("/api/stock/{stock_id}")
def patch_stock(stock_id: int, body: StockPatch):
    with db() as s:
        ln = s.get(Stock, stock_id)
        if ln is None:
            raise HTTPException(404)
        if body.qty is not None:
            ln.qty = max(0, body.qty)
        if body.minimum_keep is not None:
            ln.minimum_keep = max(0, body.minimum_keep)
        if body.confirm or body.qty is not None:
            ln.last_confirmed_at = clock.now()
        return _stock_out(s, ln)


class ConfirmIn(BaseModel):
    member_id: int
    ids: list[int] | None = None


@app.post("/api/stock/confirm")
def confirm_stock(body: ConfirmIn):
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


@app.post("/api/stock/chat")
def stock_chat(body: ChatStockIn):
    from ..convo.engine import _aliases

    with db() as s:
        rows = intake.parse_chat(body.text, _aliases(s))
        res = None
        if body.commit:
            res = intake.commit_rows(s, s.get(Member, body.member_id), rows, "chat")
        return {"rows": rows, "committed": res}


@app.post("/api/stock/import")
async def stock_import(member_id: int = Form(...), file: UploadFile = File(...)):
    data = await file.read()
    from ..convo.engine import _aliases

    try:
        table = intake.read_table(file.filename or "upload.csv", data)
    except Exception as e:
        raise HTTPException(400, f"could not read file: {e}")
    mapping = intake.guess_mapping(table)
    with db() as s:
        rows = intake.rows_from_table(table, mapping, _aliases(s))
        imp = StockImport(member_id=member_id, filename=file.filename or "upload", mapping=mapping, rows=rows,
                          created_at=clock.now())
        s.add(imp)
        s.flush()
        imp_id = imp.id
    _IMPORT_TABLES[imp_id] = table
    return {"id": imp_id, "mapping": mapping, "rows": rows, "n_ok": sum(r["status"] == "ok" for r in rows),
            "n_review": sum(r["status"] != "ok" for r in rows), "preview_header": table[:3]}


_IMPORT_TABLES: dict[int, list] = {}


class RemapIn(BaseModel):
    columns: dict[str, int | None]
    header_row: int


@app.post("/api/stock/import/{imp_id}/remap")
def stock_remap(imp_id: int, body: RemapIn):
    from ..convo.engine import _aliases

    table = _IMPORT_TABLES.get(imp_id)
    if table is None:
        raise HTTPException(404, "upload expired, please upload again")
    with db() as s:
        imp = s.get(StockImport, imp_id)
        mapping = {"columns": body.columns, "header_row": body.header_row, "header": imp.mapping.get("header", [])}
        imp.mapping = mapping
        imp.rows = intake.rows_from_table(table, mapping, _aliases(s))
        return {"id": imp.id, "mapping": mapping, "rows": imp.rows}


@app.post("/api/stock/import/{imp_id}/commit")
def stock_commit(imp_id: int):
    with db() as s:
        imp = s.get(StockImport, imp_id)
        if imp is None or imp.status != "preview":
            raise HTTPException(409, "already committed or missing")
        res = intake.commit_rows(s, s.get(Member, imp.member_id), imp.rows, "excel")
        imp.status = "committed"
        return res


@app.post("/api/stock/register-photo")
async def register_photo(member_id: int = Form(...), file: UploadFile = File(...)):
    from ..vision import register

    data = await file.read()
    path = _save_upload(file.filename or "register.jpg", data)
    await _prefetch_vision("register", path)
    with db() as s:
        rows = register.extract_rows(s, str(path))
        if rows is None:
            return {"rows": None, "error": "unreadable"}
        imp = StockImport(member_id=member_id, filename=path.name, mapping={"source": "photo"}, rows=rows,
                          created_at=clock.now())
        s.add(imp)
        s.flush()
        return {"id": imp.id, "rows": rows, "n_ok": sum(r["status"] == "ok" for r in rows),
                "n_review": sum(r["status"] != "ok" for r in rows)}


class FixIn(BaseModel):
    text: str
    qty: int | None = None


@app.post("/api/review/{item_id}/fix")
def review_fix(item_id: int, body: FixIn):
    with db() as s:
        item = s.get(ReviewItem, item_id)
        if item is None:
            raise HTTPException(404)
        return intake.fix_review_item(s, item, body.text, body.qty)


@app.post("/api/review/{item_id}/drop")
def review_drop(item_id: int):
    with db() as s:
        item = s.get(ReviewItem, item_id)
        if item is None:
            raise HTTPException(404)
        item.status = "dropped"
        return {"ok": True}


# ------------------------------------------------------------------ requests


class RequestIn(BaseModel):
    user_id: int
    spec_id: str
    qty: int = 1
    urgency: str = "line_down"
    note: str | None = None


@app.post("/api/requests")
def create_request(body: RequestIn):
    with db() as s:
        u = _user(s, body.user_id)
        try:
            Spec.parse(body.spec_id)
        except ValueError:
            raise HTTPException(400, "bad spec_id")
        r = flow.create_request(s, u, body.spec_id, body.qty, body.urgency, note=body.note)
        return {"id": r.id, "status": r.status}


@app.get("/api/requests")
def list_requests(user_id: int | None = None, limit: int = 30, live: bool = False):
    """live=true: only requests made through the app (seeded history has no event trail)."""
    with db() as s:
        stmt = select(Request)
        if user_id:
            stmt = stmt.where(Request.requester_user_id == user_id)
        if live:
            live_ids = select(Event.entity_id).where(Event.entity == "request", Event.type == "IDENTIFIED")
            stmt = stmt.where(Request.id.in_(live_ids))
        stmt = stmt.order_by(Request.id.desc()).limit(limit)
        return [_req_out(s, r) for r in s.scalars(stmt).all()]


def _req_out(s, r: Request, lang: str = "en") -> dict:
    asked = s.scalar(select(func.count(Broadcast.id)).where(Broadcast.request_id == r.id))
    yes = s.scalar(select(func.count(Broadcast.id)).where(Broadcast.request_id == r.id,
                                                          Broadcast.reply.in_(["have", "equivalent"])))
    m = s.get(Member, r.requester_member_id)
    return {"id": r.id, "spec_id": r.spec_id, "label": part_label(lang, r.spec_id), "qty": r.qty,
            "urgency": r.urgency, "status": r.status, "wave": r.wave, "asked": asked, "yes": yes,
            "requester": m.name if m else None, "requester_member_id": r.requester_member_id,
            "first_yes_at": r.first_yes_at.isoformat() if r.first_yes_at else None,
            "delivered_at": r.delivered_at.isoformat() if r.delivered_at else None, "created_at": r.created_at.isoformat(),
            "rs_saved": r.rs_saved, "hours_saved": r.hours_saved}


@app.get("/api/requests/{req_id}")
def get_request(req_id: int, lang: str = "en"):
    with db() as s:
        r = s.get(Request, req_id)
        if r is None:
            raise HTTPException(404)
        out = _req_out(s, r, lang)
        out["timeline"] = [{"type": e.type, "at": e.at.isoformat(), "payload": e.payload}
                           for e in s.scalars(select(Event).where(Event.entity == "request", Event.entity_id == r.id)
                                              .order_by(Event.id)).all()]
        out["broadcasts"] = []
        for b in s.scalars(select(Broadcast).where(Broadcast.request_id == r.id).order_by(Broadcast.id)).all():
            hm = s.get(Member, b.member_id)
            out["broadcasts"].append({"id": b.id, "member_id": b.member_id, "wave": b.wave, "tier": b.tier, "tier_label": tier_label(lang, b.tier),
                                      "member": hm.name, "member_type": hm.type, "distance_km": b.distance_km,
                                      "score": round(b.score, 3), "reply": b.reply,
                                      "sent_at": b.sent_at.isoformat(),
                                      "replied_at": b.replied_at.isoformat() if b.replied_at else None})
        deal = s.get(Deal, r.accepted_deal_id) if r.accepted_deal_id else None
        if deal:
            out["deal"] = {"id": deal.id, "type": deal.type, "price": deal.price, "tier": deal.tier,
                           "status": deal.status,
                           "tasks": [{"kind": t.kind, "status": t.status, "started_at": t.started_at.isoformat(),
                                      "updated_at": t.updated_at.isoformat(), "detail": t.detail}
                                     for t in s.scalars(select(HandoffTask).where(HandoffTask.deal_id == deal.id))]}
        requester = s.get(Member, r.requester_member_id)
        out["ranking"] = [m.explain() | {"member": m.member.name}
                          for m in find_matches(s, r.spec_id, requester, clock.now(), r.qty)[:10]]
        return out


class ReplyIn(BaseModel):
    user_id: int
    kind: str


@app.post("/api/broadcasts/{bid}/reply")
def broadcast_reply(bid: int, body: ReplyIn):
    with db() as s:
        try:
            return {"outcome": flow.reply(s, bid, _user(s, body.user_id), body.kind)}
        except flow.FlowError as e:
            raise HTTPException(400, e.code)


@app.post("/api/requests/{req_id}/cancel")
def cancel(req_id: int, body: ReplyIn):
    with db() as s:
        r = s.get(Request, req_id)
        if r is None:
            raise HTTPException(404)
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
        reqs = s.scalars(select(Request).where(Request.status != "CANCELLED")).all()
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


@app.get("/api/dashboard/unmet")
def dashboard_unmet(limit: int = 5, lang: str = "en"):
    with db() as s:
        rows = s.scalars(select(Unmet).order_by(Unmet.count.desc()).limit(limit)).all()
        return [{"spec_id": u.spec_id, "label": part_label(lang, u.spec_id), "count": u.count,
                 "last_requested_at": u.last_requested_at.isoformat()} for u in rows]


@app.get("/api/dashboard/events")
def dashboard_events(limit: int = 40):
    with db() as s:
        evs = s.scalars(select(Event).where(Event.type != "INBOUND").order_by(Event.id.desc()).limit(limit)).all()
        return [{"id": e.id, "entity": e.entity, "entity_id": e.entity_id, "type": e.type, "at": e.at.isoformat(),
                 "payload": e.payload} for e in evs]


# ------------------------------------------------------------------ web app


if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = STATIC / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(STATIC / "index.html")
