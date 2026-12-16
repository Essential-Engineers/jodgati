"""Channel-neutral conversation engine. Adapters (web simulator, Telegram, WhatsApp)
call handle() with an inbound message; replies are written to the Outbox.

Inbound: {"text": str} | {"data": str} (button press) | {"photo": path, "caption": str}
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import clock, flow
from ..core.events import log
from ..core.models import Alias, Broadcast, Member, Request, Stock, User
from ..ident.engine import alias_key, identify
from ..ident.parsers import snap_bearing
from ..ident.spec import Spec
from ..intake import rows as intake
from .i18n import LANGS, t
from .render import btn, part_label, reason_text

URGENCIES = ("line_down", "24h", "planned")
SEAL_CHOICES = ("contact2", "shield2", "open")


def say(s: Session, user: User, key: str, buttons=None, **params):
    return flow.notify(s, user, key, buttons=buttons, **params)


def handle(s: Session, user: User, msg: dict) -> None:
    try:
        if msg.get("data"):
            _on_button(s, user, msg["data"])
        elif msg.get("photo"):
            _on_photo(s, user, msg)
        else:
            _on_text(s, user, (msg.get("text") or "").strip())
    except flow.FlowError as e:
        say(s, user, f"err.{e.code}")


# ------------------------------------------------------------------ text


def _on_text(s: Session, user: User, text: str) -> None:
    st = dict(user.state or {})
    cmd = text.split()[0].lower() if text.startswith("/") else None

    if cmd == "/start":
        user.state = {}
        say(s, user, "start.welcome", buttons=_lang_buttons())
        return
    if cmd == "/lang":
        say(s, user, "lang.pick", buttons=_lang_buttons())
        return
    if cmd == "/help":
        say(s, user, "help")
        return
    if cmd in ("/stock", "/add"):
        user.state = {"await": "stock_lines"}
        say(s, user, "stock.ask")
        return
    if cmd == "/mystores":
        _my_stores(s, user)
        return
    if cmd in ("/vernier", "/measure"):
        user.state = {"await": "v_id"}
        say(s, user, "v.ask_id")
        return
    if cmd == "/status":
        _status(s, user)
        return
    if cmd == "/cancel":
        user.state = {}
        req = _active_request(s, user)
        if req:
            flow.cancel_request(s, req, user)
            say(s, user, "req.cancelled")
        else:
            say(s, user, "req.none_active")
        return
    if cmd == "/need":
        user.state = {}
        say(s, user, "need.ask")
        return
    if cmd:
        say(s, user, "help")
        return

    wait = st.get("await")
    if wait == "join_name":
        name = text.strip()[:80]
        if len(name) < 3:
            say(s, user, "join.ask_name")
            return
        user.state = {"await": "join_type", "name": name}
        L = user.lang
        say(s, user, "join.ask_type", buttons=[[btn(L, f"mt.{k}", f"jt:{k}")] for k in MEMBER_TYPES])
        return
    if user.member_id is None:
        user.state = {"await": "join_name"}
        say(s, user, "join.welcome")
        return

    if user.terms_accepted_at is None:
        say(s, user, "terms.ask", buttons=[[btn(user.lang, "b.terms_ok", "terms:ok")]])
        return

    if wait == "price":
        price = _num(text)
        flow.set_price(s, st["deal_id"], user, price)
        user.state = {}
        return
    if wait == "equiv_part":
        r = identify(text, _aliases(s))
        if len(r.candidates) != 1:
            say(s, user, "alert.ask_equiv_part")
            return
        b = s.get(Broadcast, st["broadcast_id"])
        user.state = {}
        if b is None:
            return
        b.reply = "equivalent"
        flow.start_deal(s, b, user, r.candidates[0].spec_id)
        return
    if wait == "stock_lines":
        rows = intake.parse_chat(text, _aliases(s))
        user.state = {"await": "stock_confirm", "rows": rows}
        _echo_stock(s, user, rows)
        return
    if wait in ("v_id", "v_od", "v_w"):
        _vernier_step(s, user, st, text)
        return
    if wait == "qty":
        q = _num(text)
        if not q:
            say(s, user, "need.ask_qty")
            return
        st["qty"] = int(q)
        user.state = st
        _ask_urgency_or_create(s, user)
        return

    _identify_need(s, user, text)


def _identify_need(s: Session, user: User, text: str) -> None:
    r = identify(text, _aliases(s))
    L = user.lang
    if not r.candidates:
        q = r.question.code if r.question else "what_part"
        say(s, user, f"q.{q}", buttons=[[btn(L, "b.vernier", "vn:start")]], d=(r.question.params or {}).get("d", "")
            if r.question else "")
        return
    base = {"raw": text, "qty": r.qty, "urgency": r.urgency}
    if len(r.candidates) > 1:
        user.state = dict(base, **{"await": "pick", "cands": [c.spec_id for c in r.candidates[:4]]})
        rows = [[{"label": part_label(L, c.spec_id), "data": f"pk:{i}"}] for i, c in enumerate(r.candidates[:4])]
        say(s, user, f"q.{r.question.code if r.question else 'which_part'}", buttons=rows)
        return
    c = r.candidates[0]
    _confirm(s, user, c.spec_id, [n.as_dict() for n in c.notes], dict(base, source=c.source))


def _confirm(s: Session, user: User, spec_id: str, notes: list[dict], ctx: dict) -> None:
    L = user.lang
    user.state = dict(ctx, **{"await": "confirm", "spec": spec_id})
    note_txt = "".join("\n- " + reason_text(L, n) for n in notes if n["code"] != "belt_matched_set")
    say(s, user, "need.confirm", buttons=[[btn(L, "b.yes", "cf:yes"), btn(L, "b.edit", "cf:edit")]],
        part=part_label(L, spec_id), notes=note_txt)


def _ask_urgency_or_create(s: Session, user: User) -> None:
    st = dict(user.state or {})
    if not st.get("urgency"):
        user.state = dict(st, **{"await": "urgency"})
        L = user.lang
        say(s, user, "need.ask_urgency", buttons=[[btn(L, f"urg.{u}", f"ur:{u}")] for u in URGENCIES])
        return
    _create(s, user, st)


def _create(s: Session, user: User, st: dict) -> None:
    if _active_request(s, user) is not None:
        pass  # several open requests are allowed; the newest is "active" for /cancel
    spec_id = st["spec"]
    if st.get("source") != "alias" and st.get("raw"):
        _learn_alias(s, st["raw"], spec_id)
    user.state = {}
    say(s, user, "need.searching", part=part_label(user.lang, spec_id), qty=st.get("qty") or 1)
    flow.create_request(s, user, spec_id, qty=st.get("qty") or 1, urgency=st.get("urgency") or "line_down",
                        raw_text=st.get("raw"))


def _learn_alias(s: Session, raw: str, spec_id: str) -> None:
    """ID-13: store confirmed raw text -> spec only when the raw text did not parse on its own
    to the same spec (keeps the table small and avoids masking parser changes)."""
    key = alias_key(raw)
    if not key:
        return
    r = identify(raw)
    if len(r.candidates) == 1 and r.candidates[0].spec_id == spec_id:
        return
    a = s.get(Alias, key)
    if a is None:
        s.add(Alias(raw_norm=key, spec_id=spec_id, confirmed_count=1, last_used_at=clock.now()))
    else:
        a.spec_id, a.confirmed_count, a.last_used_at = spec_id, a.confirmed_count + 1, clock.now()


# ------------------------------------------------------------------ buttons


def _on_button(s: Session, user: User, data: str) -> None:
    head, _, rest = data.partition(":")
    st = dict(user.state or {})
    L = user.lang

    if head == "lang":
        if rest in LANGS:
            user.lang = rest
            log(s, "user", user.id, "LANG", lang=rest)
            if user.member_id is None:
                user.state = {"await": "join_name"}
                say(s, user, "join.welcome")
            elif user.terms_accepted_at is None:
                say(s, user, "terms.ask", buttons=[[btn(rest, "b.terms_ok", "terms:ok")]])
            else:
                say(s, user, "lang.set")
        return
    if head == "jt":
        if st.get("await") == "join_type" and rest in MEMBER_TYPES:
            user.state = dict(st, **{"await": "join_area", "type": rest})
            say(s, user, "join.ask_area", buttons=[[{"label": a, "data": f"ja:{i}"}] for i, a in enumerate(AREAS)])
        return
    if head == "ja":
        if st.get("await") == "join_area" and rest.isdigit() and int(rest) < len(AREAS):
            _join(s, user, st, AREAS[int(rest)])
        return
    if head == "terms":
        user.terms_accepted_at = clock.now()
        log(s, "user", user.id, "TERMS_ACCEPTED")
        say(s, user, "terms.ok")
        say(s, user, "help")
        return
    if head == "cf":
        if st.get("await") != "confirm":
            return
        if rest == "yes":
            if not st.get("qty"):
                user.state = dict(st, **{"await": "qty"})
                say(s, user, "need.ask_qty", buttons=[[{"label": str(n), "data": f"qn:{n}"} for n in (1, 2, 4)]])
                return
            _ask_urgency_or_create(s, user)
        else:
            user.state = {}
            say(s, user, "need.edit", buttons=[[btn(L, "b.vernier", "vn:start")]])
        return
    if head == "qn":
        if st.get("await") == "qty":
            st["qty"] = int(rest)
            user.state = st
            _ask_urgency_or_create(s, user)
        return
    if head == "pk":
        if st.get("await") != "pick":
            return
        i = int(rest)
        cands = st.get("cands") or []
        if i < len(cands):
            spec_id = cands[i]
            notes = []
            if Spec.parse(spec_id).family == "BRG-DGBB" and not Spec.parse(spec_id).attr("clr"):
                notes.append({"code": "clearance_unknown", "params": {"want": "?", "have": "?"}})
            _confirm(s, user, spec_id, notes, {k: st.get(k) for k in ("raw", "qty", "urgency")} | {"source": "pick"})
        return
    if head == "ur":
        if st.get("await") == "urgency" and rest in URGENCIES:
            st["urgency"] = rest
            _create(s, user, st)
        return
    if head == "vn":
        user.state = {"await": "v_id"}
        say(s, user, "v.ask_id")
        return
    if head == "vw":
        if st.get("await") == "v_w":
            user.state = {"await": "v_seal", "id": st["id"], "od": st["od"], "w": None}
            say(s, user, "v.ask_seal", buttons=[[btn(L, f"seal.{c}", f"vs:{c}")] for c in SEAL_CHOICES]
                + [[btn(L, "b.dont_know", "vs:unknown")]])
        return
    if head == "vs":
        if st.get("await") == "v_seal" and rest in SEAL_CHOICES + ("unknown",):
            _vernier_finish(s, user, st, None if rest == "unknown" else rest)
        return
    if head == "bc":
        bid, _, kind = rest.partition(":")
        flow.reply(s, int(bid), user, kind)
        return
    if head == "dl":
        did, _, what = rest.partition(":")
        if what == "noprice":
            flow.set_price(s, int(did), user, None)
            user.state = {}
        else:
            flow.set_deal_type(s, int(did), user, what)
        return
    if head == "of":
        did, _, what = rest.partition(":")
        flow.respond_offer(s, int(did), user, what == "accept")
        return
    if head == "ho":
        did, _, step = rest.partition(":")
        out = flow.handoff(s, int(did), user, step)
        if out == "already":
            say(s, user, "ho.already")
        return
    if head == "st":
        if st.get("await") != "stock_confirm":
            return
        if rest == "save":
            member = s.get(Member, user.member_id)
            res = intake.commit_rows(s, member, st.get("rows") or [], "chat")
            say(s, user, "stock.saved", n=res["saved"], r=res["review"])
        else:
            say(s, user, "stock.discarded")
        user.state = {}
        return


# ------------------------------------------------------------------ joining (ON-2)

MEMBER_TYPES = ("factory", "dealer", "repair")
AREAS = ("Hingna MIDC", "Butibori MIDC", "Wanadongri", "MIHAN")


def _join(s: Session, user: User, st: dict, area: str) -> None:
    import random

    from ..seed import AREAS as AREA_LATLON

    lat, lon = AREA_LATLON.get(area, (21.10, 78.98))
    rnd = random.Random(user.id)
    cats = ["BEARING", "SEAL", "BELT", "CHAIN"] if st["type"] != "factory" else []
    m = Member(name=f"{st['name']}, {area}", type=st["type"], area=area, lat=lat + rnd.uniform(-0.01, 0.01),
               lon=lon + rnd.uniform(-0.01, 0.01), categories=cats, status="active", vouched_by=None, trust=0.5,
               rs_per_hour=0, hours={"open": "09:00", "close": "18:00", "days": [0, 1, 2, 3, 4, 5]},
               contact_name=user.name, phone=user.phone, created_at=clock.now())
    s.add(m)
    s.flush()
    user.member_id = m.id
    user.roles = ["requester", "holder", "approver"]
    user.state = {}
    log(s, "member", m.id, "JOINED", by=user.id, type=m.type, area=area)
    say(s, user, "join.done", name=m.name)
    say(s, user, "terms.ask", buttons=[[btn(user.lang, "b.terms_ok", "terms:ok")]])


# ------------------------------------------------------------------ vernier (ID-8, ID-9)


def _vernier_step(s: Session, user: User, st: dict, text: str) -> None:
    v = _num(text)
    if v is None or v <= 0 or v > 600:
        say(s, user, "v.bad_number")
        return
    if st["await"] == "v_id":
        user.state = {"await": "v_od", "id": v}
        say(s, user, "v.ask_od")
    elif st["await"] == "v_od":
        if v <= st["id"]:
            say(s, user, "v.od_smaller")
            return
        user.state = {"await": "v_w", "id": st["id"], "od": v}
        say(s, user, "v.ask_w", buttons=[[btn(user.lang, "b.skip", "vw:skip")]])
    else:
        L = user.lang
        user.state = {"await": "v_seal", "id": st["id"], "od": st["od"], "w": v}
        say(s, user, "v.ask_seal", buttons=[[btn(L, f"seal.{c}", f"vs:{c}")] for c in SEAL_CHOICES]
            + [[btn(L, "b.dont_know", "vs:unknown")]])


def _vernier_finish(s: Session, user: User, st: dict, seal: str | None) -> None:
    hits = snap_bearing(st["id"], st["od"], st.get("w"), seal)
    L = user.lang
    if not hits:
        user.state = {}
        say(s, user, "v.no_match", id=st["id"], od=st["od"], w=st.get("w") or "-")
        return
    h = hits[0]
    measured = f"{st['id']:g} x {st['od']:g}" + (f" x {st['w']:g}" if st.get("w") else "")
    say(s, user, "v.snapped", measured=measured, part=part_label(L, h.spec.id))
    if len(hits) > 1:
        user.state = {"await": "pick", "cands": [x.spec.id for x in hits[:4]], "raw": None}
        say(s, user, "q.ask_width", buttons=[[{"label": part_label(L, x.spec.id), "data": f"pk:{i}"}]
                                             for i, x in enumerate(hits[:4])])
        return
    _confirm(s, user, h.spec.id, [n.as_dict() for n in h.notes], {"raw": None, "source": "vernier"})


# ------------------------------------------------------------------ helpers


def _on_photo(s: Session, user: User, msg: dict) -> None:
    from ..vision import markings  # lazy: optional dependency on the LLM client

    res = markings.read_markings(s, msg["photo"], user)
    if res is None:
        say(s, user, "photo.unreadable", buttons=[[btn(user.lang, "b.vernier", "vn:start")]])
        return
    text, ident = res
    if not ident.candidates:
        say(s, user, "photo.unreadable", buttons=[[btn(user.lang, "b.vernier", "vn:start")]])
        return
    say(s, user, "photo.read", text=text)
    if msg.get("caption"):
        cap = identify(msg["caption"])
        ident.qty = ident.qty or cap.qty
        ident.urgency = ident.urgency or cap.urgency
    c = ident.candidates[0]
    _confirm(s, user, c.spec_id, [n.as_dict() for n in c.notes],
             {"raw": None, "qty": ident.qty, "urgency": ident.urgency, "source": "photo"})


def _echo_stock(s: Session, user: User, rows: list[dict]) -> None:
    L = user.lang
    lines = []
    for r in rows:
        if r["status"] == "ok":
            lines.append(f"OK  {part_label(L, r['spec_id'])} x{r['qty']}")
        else:
            lines.append(f"??  {r['raw']}  ({t(L, 'review.' + (r.get('reason') or 'no_match'))})")
    say(s, user, "stock.echo", buttons=[[btn(L, "b.save", "st:save"), btn(L, "b.cancel", "st:cancel")]],
        lines="\n".join(lines) or "-")


def _my_stores(s: Session, user: User) -> None:
    L = user.lang
    lines = s.scalars(select(Stock).where(Stock.member_id == user.member_id).order_by(Stock.family, Stock.spec_id)
                      ).all()
    now = clock.now()
    out = []
    for ln in lines[:20]:
        days = int((now - ln.last_confirmed_at).total_seconds() // 86400)
        stale = " *" if days > 90 else ""
        out.append(f"{part_label(L, ln.spec_id)}  x{ln.qty}  ({days}d){stale}")
    say(s, user, "stores.list", n=len(lines), lines="\n".join(out) or "-")


def _status(s: Session, user: User) -> None:
    reqs = s.scalars(select(Request).where(Request.requester_user_id == user.id).order_by(Request.id.desc())
                     ).all()[:5]
    if not reqs:
        say(s, user, "req.none_active")
        return
    L = user.lang
    lines = [f"#{r.id} {part_label(L, r.spec_id)} x{r.qty}: {t(L, 'st.' + r.status)}" for r in reqs]
    say(s, user, "req.status_list", lines="\n".join(lines))


def _active_request(s: Session, user: User) -> Request | None:
    return s.scalars(select(Request).where(Request.requester_user_id == user.id,
                                           Request.status.not_in(flow.TERMINAL)).order_by(Request.id.desc())).first()


def _aliases(s: Session) -> dict[str, str]:
    return {a.raw_norm: a.spec_id for a in s.scalars(select(Alias)).all()}


def _lang_buttons() -> list:
    return [[{"label": "English", "data": "lang:en"}, {"label": "हिन्दी", "data": "lang:hi"},
             {"label": "मराठी", "data": "lang:mr"}]]


def _num(text: str) -> float | None:
    text = (text or "").translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", text)
    return float(m.group(0)) if m else None
