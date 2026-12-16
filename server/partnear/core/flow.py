"""Request, broadcast, deal and hand-off lifecycle (SRS RQ, BC, DL).

Request: DRAFT -> IDENTIFIED -> BROADCASTING -> OFFERED -> ACCEPTED -> IN_TRANSIT -> DELIVERED -> CLOSED
         BROADCASTING -> UNFILLED;  any non-terminal -> CANCELLED
Deal:    DRAFT -> PROPOSED -> ACCEPTED (pickup || approval || challan) -> RELEASED -> PICKED -> DELIVERED
         PROPOSED -> DECLINED;  ACCEPTED/... -> VOID when the request is cancelled

Every function takes a Session and leaves committing to the caller.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..convo.i18n import t
from ..convo.render import btn, part_label, reasons_text, tier_label, urgency_label
from ..ident.spec import Spec, Tier, compare
from . import clock
from .events import log
from .matching import category_members, find_matches, is_open
from .models import Broadcast, Deal, HandoffTask, Member, Outbox, Request, Stock, Unmet, User

WAVE_MIN = {2: 10, 3: 25, 4: 40}  # minutes after first broadcast (BC-1 to BC-4)
W1_MAX, W1_KM = 5, 15.0
W2_MAX = 6
W3_MAX = 4
ACTIVE = ("BROADCASTING", "OFFERED")
TERMINAL = ("CLOSED", "UNFILLED", "CANCELLED")
URGENCY_COUNTS_DOWNTIME = ("line_down",)


class FlowError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ------------------------------------------------------------------ messaging


def notify(s: Session, user: User, key: str, buttons: list | None = None, **params) -> Outbox:
    text = t(user.lang, key, **params)
    ob = Outbox(user_id=user.id, key=key, params={k: str(v) for k, v in params.items()}, text=text,
                buttons=buttons or [], created_at=clock.now())
    s.add(ob)
    return ob


def member_users(s: Session, member_id: int, role: str | None = None) -> list[User]:
    users = s.scalars(select(User).where(User.member_id == member_id).order_by(User.id)).all()
    if role:
        picked = [u for u in users if role in (u.roles or [])]
        return picked or users[:1]
    return list(users)


def _ago(lang: str, days: int | None) -> str:
    if days is None:
        return t(lang, "ago.unknown")
    if days <= 0:
        return t(lang, "ago.today")
    return t(lang, "ago.days", n=days)


# ------------------------------------------------------------------ requests


def create_request(
    s: Session, user: User, spec_id: str, qty: int = 1, urgency: str = "line_down", raw_text: str | None = None,
    note: str | None = None, photo_ref: str | None = None, baseline_days: float = 2.0,
) -> Request:
    Spec.parse(spec_id)  # validates
    now = clock.now()
    req = Request(
        requester_member_id=user.member_id, requester_user_id=user.id, spec_id=spec_id, qty=max(1, int(qty or 1)),
        urgency=urgency or "line_down", raw_text=raw_text, note=note, photo_ref=photo_ref, status="IDENTIFIED",
        baseline_days=baseline_days, created_at=now,
    )
    s.add(req)
    s.flush()
    log(s, "request", req.id, "IDENTIFIED", spec_id=spec_id, qty=req.qty, urgency=req.urgency, by=user.id)
    start_broadcast(s, req)
    return req


def start_broadcast(s: Session, req: Request) -> None:
    req.status = "BROADCASTING"
    req.broadcast_at = clock.now()
    log(s, "request", req.id, "BROADCASTING")
    local = clock.ist()
    if local.weekday() == 6 or not ("09:00" <= local.strftime("%H:%M") < "18:00"):
        ru = s.get(User, req.requester_user_id)
        notify(s, ru, "req.off_hours")
        log(s, "request", req.id, "OFF_HOURS_ROUTING")
    _advance(s, req, force_wave=1)


def _asked_member_ids(s: Session, req: Request) -> set[int]:
    return set(s.scalars(select(Broadcast.member_id).where(Broadcast.request_id == req.id)).all())


def _wave_candidates(s: Session, req: Request, wave: int) -> list:
    requester = s.get(Member, req.requester_member_id)
    now = clock.now()
    asked = _asked_member_ids(s, req)
    matches = [m for m in find_matches(s, req.spec_id, requester, now, req.qty) if m.member.id not in asked]
    open_first = lambda ms: sorted(ms, key=lambda m: not is_open(m.member, now))  # noqa: E731 (stable sort)
    if wave == 1:
        # BC-6: outside hours, wave 1 only goes to members who are open (24x7 first); the rest wait for wave 2
        picked = [m for m in matches if m.tier == Tier.EXACT and m.distance_km <= W1_KM and is_open(m.member, now)]
        return picked[:W1_MAX]
    if wave == 2:
        stocked = open_first([m for m in matches if m.reach > 0.05])[:W2_MAX]
        ids = {m.member.id for m in stocked}
        dealers = open_first([d for d in category_members(s, req.spec_id, requester, ("dealer",))
                              if d.member.id not in asked and d.member.id not in ids and d.reach > 0.05])
        return stocked + dealers[:3]
    if wave == 3:
        return open_first([r for r in category_members(s, req.spec_id, requester, ("repair",))
                           if r.member.id not in asked and r.reach > 0.05])[:W3_MAX]
    return []


def _send_wave(s: Session, req: Request, wave: int) -> int:
    cands = _wave_candidates(s, req, wave)
    req.wave = wave
    now = clock.now()
    requester = s.get(Member, req.requester_member_id)
    for m in cands:
        tier = m.tier.value if m.stock is not None else ("MAYBE_REPAIR" if m.member.type == "repair" else "MAYBE")
        b = Broadcast(request_id=req.id, member_id=m.member.id, stock_id=m.stock.id if m.stock else None, wave=wave,
                      tier=tier, reasons=m.reasons, score=m.score, distance_km=round(m.distance_km, 1), sent_at=now,
                      offered_spec_id=m.stock.spec_id if m.stock else None)
        s.add(b)
        s.flush()
        for u in member_users(s, m.member.id, "holder"):
            _send_alert(s, u, req, b, m, requester)
    log(s, "request", req.id, f"WAVE_{wave}", asked=len(cands), member_ids=[m.member.id for m in cands])
    ru = s.get(User, req.requester_user_id)
    if cands:
        notify(s, ru, "req.wave_sent", wave=wave, n=len(cands))
    return len(cands)


def _send_alert(s: Session, u: User, req: Request, b: Broadcast, m, requester: Member) -> None:
    L = u.lang
    lines = [t(L, "alert.head", urgency=urgency_label(L, req.urgency), part=part_label(L, req.spec_id), qty=req.qty,
               area=requester.area)]
    if m.stock is not None:
        have_spec = m.stock.spec_id
        if b.tier == "EXACT":
            lines.append(t(L, "alert.you_have", have=part_label(L, have_spec), ago=_ago(L, m.days_since)))
        else:
            lines.append(t(L, "alert.you_have_tier", have=part_label(L, have_spec), ago=_ago(L, m.days_since),
                           tier=tier_label(L, b.tier), reasons=reasons_text(L, b.reasons)))
        if m.may_have:
            lines.append(t(L, "alert.may_have"))
    elif m.member.type == "repair":
        lines.append(t(L, "alert.repair"))
    else:
        lines.append(t(L, "alert.dealer"))
    if not is_open(m.member, clock.now()):
        lines.append(t(L, "alert.off_hours"))
    lines.append(t(L, "alert.blind"))
    buttons = [[btn(L, "b.have", f"bc:{b.id}:have"), btn(L, "b.no", f"bc:{b.id}:no")],
               [btn(L, "b.equiv", f"bc:{b.id}:equivalent")]]
    if m.member.type == "repair":
        buttons = [[btn(L, "b.can_repair", f"bc:{b.id}:have"), btn(L, "b.no", f"bc:{b.id}:no")]]
    notify(s, u, "alert.full", buttons=buttons, body="\n".join(lines))


def _all_replied_no(s: Session, req: Request, up_to_wave: int) -> bool:
    bs = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id, Broadcast.wave <= up_to_wave)).all()
    return all(b.reply == "no" for b in bs)  # vacuously true if nobody was asked


def _advance(s: Session, req: Request, force_wave: int | None = None) -> None:
    """Send due waves. Loops so that empty waves cascade immediately."""
    if force_wave == 1:
        _send_wave(s, req, 1)
    for _ in range(4):
        if req.status != "BROADCASTING":
            return
        elapsed = (clock.now() - req.broadcast_at).total_seconds() / 60
        nxt = req.wave + 1
        if nxt > 4:
            return
        due = elapsed >= WAVE_MIN[nxt] or _all_replied_no(s, req, req.wave)
        if not due:
            return
        if nxt == 4:
            _unfilled(s, req)
            return
        _send_wave(s, req, nxt)


def tick(s: Session) -> int:
    """Run the scheduler once (BC-10). Returns the number of requests checked."""
    reqs = s.scalars(select(Request).where(Request.status == "BROADCASTING")).all()
    for r in reqs:
        _advance(s, r)
    return len(reqs)


def _unfilled(s: Session, req: Request) -> None:
    req.status = "UNFILLED"
    u = s.get(Unmet, req.spec_id)
    if u is None:
        u = Unmet(spec_id=req.spec_id, count=0, last_requested_at=clock.now())
        s.add(u)
    u.count += 1
    u.last_requested_at = clock.now()
    log(s, "request", req.id, "UNFILLED")
    ru = s.get(User, req.requester_user_id)
    notify(s, ru, "req.unfilled", part=part_label(ru.lang, req.spec_id))


def cancel_request(s: Session, req: Request, user: User) -> None:
    if req.status in TERMINAL:
        raise FlowError("already_closed")
    req.status = "CANCELLED"
    log(s, "request", req.id, "CANCELLED", by=user.id)
    for b in s.scalars(select(Broadcast).where(Broadcast.request_id == req.id)).all():
        if b.reply in (None, "have", "equivalent"):
            for u in member_users(s, b.member_id, "holder"):
                notify(s, u, "alert.cancelled", part=part_label(u.lang, req.spec_id))
    for d in s.scalars(select(Deal).where(Deal.request_id == req.id)).all():
        if d.status not in ("DELIVERED", "DECLINED"):
            d.status = "VOID"


# ------------------------------------------------------------------ replies


def reply(s: Session, broadcast_id: int, user: User, kind: str) -> str:
    """Holder reply (BC-5, BC-8, BC-9). Idempotent. Returns an outcome code."""
    if kind not in ("have", "no", "equivalent"):
        raise FlowError("bad_reply")
    b = s.get(Broadcast, broadcast_id)
    if b is None or b.member_id != user.member_id:
        raise FlowError("not_found")
    req = s.get(Request, b.request_id)
    now = clock.now()
    if b.reply is not None:
        if req.status not in ACTIVE and kind != "no":
            notify(s, user, "alert.already_sourced")
            return "already_sourced"
        notify(s, user, "alert.already_replied")
        return "already_replied"
    b.reply, b.replied_at = kind, now
    log(s, "broadcast", b.id, f"REPLY_{kind.upper()}", request_id=req.id, member_id=b.member_id)
    stock = s.get(Stock, b.stock_id) if b.stock_id else None

    if req.status not in ACTIVE:
        if kind != "no":
            notify(s, user, "alert.already_sourced")
            if stock:
                stock.last_confirmed_at = now
            return "already_sourced"
        if stock:
            stock.qty = 0
        return "recorded"

    if kind == "no":
        if stock:
            stock.qty = 0  # BC-8
            stock.last_confirmed_at = now
        notify(s, user, "alert.thanks_no")
        _advance(s, req)
        return "recorded"

    if stock:
        stock.last_confirmed_at = now  # BC-8
    if kind == "equivalent" and (stock is None or stock.spec_id == req.spec_id):
        user.state = {"await": "equiv_part", "broadcast_id": b.id}
        notify(s, user, "alert.ask_equiv_part")
        return "ask_equiv"
    offered = stock.spec_id if stock else req.spec_id
    return start_deal(s, b, user, offered)


def start_deal(s: Session, b: Broadcast, user: User, offered_spec_id: str) -> str:
    req = s.get(Request, b.request_id)
    tier, reasons = compare(Spec.parse(req.spec_id), Spec.parse(offered_spec_id))
    if tier == Tier.NONE:
        notify(s, user, "alert.equiv_none", part=part_label(user.lang, offered_spec_id))
        b.reply = None
        return "equiv_none"
    b.offered_spec_id = offered_spec_id
    deal = Deal(request_id=req.id, broadcast_id=b.id, holder_member_id=b.member_id, holder_user_id=user.id,
                offered_spec_id=offered_spec_id, tier=tier.value, reasons=[r.as_dict() for r in reasons],
                status="DRAFT", created_at=clock.now())
    s.add(deal)
    s.flush()
    if req.first_yes_at is None:
        req.first_yes_at = clock.now()
    log(s, "deal", deal.id, "DRAFT", request_id=req.id, tier=tier.value)
    L = user.lang
    notify(s, user, "deal.ask_type", buttons=[[btn(L, "b.sell", f"dl:{deal.id}:sell"),
                                                btn(L, "b.borrow", f"dl:{deal.id}:borrow")]])
    return "ask_type"


def set_deal_type(s: Session, deal_id: int, user: User, type_: str) -> str:
    deal = _deal_for_holder(s, deal_id, user)
    if deal.status != "DRAFT":
        notify(s, user, "alert.already_replied")
        return "already"
    if type_ not in ("sell", "borrow"):
        raise FlowError("bad_type")
    deal.type = type_
    if type_ == "sell":
        user.state = {"await": "price", "deal_id": deal.id}
        notify(s, user, "deal.ask_price", buttons=[[btn(user.lang, "b.skip_price", f"dl:{deal.id}:noprice")]])
        return "ask_price"
    deal.due_date = clock.now() + dt.timedelta(days=7)
    return propose(s, deal)


def set_price(s: Session, deal_id: int, user: User, price: float | None) -> str:
    deal = _deal_for_holder(s, deal_id, user)
    if deal.status != "DRAFT":
        return "already"
    deal.price = price
    user.state = {}
    return propose(s, deal)


def _deal_for_holder(s: Session, deal_id: int, user: User) -> Deal:
    deal = s.get(Deal, deal_id)
    if deal is None or deal.holder_member_id != user.member_id:
        raise FlowError("not_found")
    return deal


def propose(s: Session, deal: Deal) -> str:
    req = s.get(Request, deal.request_id)
    if req.status not in ACTIVE:
        hu = s.get(User, deal.holder_user_id)
        notify(s, hu, "alert.already_sourced")
        deal.status = "VOID"
        return "already_sourced"
    deal.status = "PROPOSED"
    req.status = "OFFERED"
    log(s, "deal", deal.id, "PROPOSED", type=deal.type, price=deal.price)
    log(s, "request", req.id, "OFFERED", deal_id=deal.id)
    holder = s.get(Member, deal.holder_member_id)
    requester = s.get(Member, req.requester_member_id)
    ru = s.get(User, req.requester_user_id)
    hu = s.get(User, deal.holder_user_id)
    b = s.get(Broadcast, deal.broadcast_id)
    L = ru.lang
    terms = (t(L, "deal.sell_price", price=int(deal.price)) if deal.type == "sell" and deal.price
             else t(L, "deal.sell") if deal.type == "sell"
             else t(L, "deal.borrow", date=deal.due_date.strftime("%d %b")))
    tier_line = (t(L, "deal.tier_exact") if deal.tier == "EXACT"
                 else t(L, "deal.tier_other", tier=tier_label(L, deal.tier), reasons=reasons_text(L, deal.reasons)))
    notify(s, ru, "deal.offer", buttons=[[btn(L, "b.accept", f"of:{deal.id}:accept"),
                                          btn(L, "b.decline", f"of:{deal.id}:decline")]],
           holder=holder.name, contact=holder.contact_name or "-", phone=holder.phone or "-",
           km=b.distance_km, part=part_label(L, deal.offered_spec_id), tier_line=tier_line, terms=terms)
    # DL-1: reveal the requester to this holder only
    notify(s, hu, "deal.revealed", requester=requester.name, contact=requester.contact_name or "-",
           phone=requester.phone or "-")
    return "proposed"


def respond_offer(s: Session, deal_id: int, user: User, accept: bool) -> str:
    deal = s.get(Deal, deal_id)
    if deal is None:
        raise FlowError("not_found")
    req = s.get(Request, deal.request_id)
    if req.requester_member_id != user.member_id:
        raise FlowError("not_found")
    if deal.status != "PROPOSED":
        notify(s, user, "offer.already")
        return "already"
    now = clock.now()
    if not accept:
        deal.status = "DECLINED"
        log(s, "deal", deal.id, "DECLINED", by=user.id)
        hu = s.get(User, deal.holder_user_id)
        notify(s, hu, "deal.declined")
        others = s.scalars(select(Deal).where(Deal.request_id == req.id, Deal.status == "PROPOSED")).all()
        if not others:
            req.status = "BROADCASTING"
            notify(s, user, "offer.declined_continue")
            _advance(s, req)
        return "declined"

    deal.status = "ACCEPTED"
    deal.accepted_by, deal.accepted_at = user.id, now
    req.status, req.accepted_at, req.accepted_deal_id = "ACCEPTED", now, deal.id
    # DL-6: record the substitute acceptance
    log(s, "deal", deal.id, "ACCEPTED", by=user.id, tier=deal.tier, reasons=deal.reasons, spec=deal.offered_spec_id)
    log(s, "request", req.id, "ACCEPTED", deal_id=deal.id)
    # DL-3: three hand-off tracks start at the same instant
    for kind, status in (("pickup", "arranged"), ("approval", "pending"), ("challan", "drafted")):
        detail = {"challan_no": f"PN-{req.id:04d}-{deal.id:03d}", "hsn": _hsn(deal.offered_spec_id)} \
            if kind == "challan" else {}
        s.add(HandoffTask(deal_id=deal.id, kind=kind, status=status, started_at=now, updated_at=now, detail=detail))
    log(s, "deal", deal.id, "HANDOFF_STARTED", tracks=["pickup", "approval", "challan"])

    holder = s.get(Member, deal.holder_member_id)
    hu = s.get(User, deal.holder_user_id)
    notify(s, hu, "deal.accepted_holder",
           buttons=[[btn(hu.lang, "b.approve", f"ho:{deal.id}:approve")],
                    [btn(hu.lang, "b.handed", f"ho:{deal.id}:picked")]],
           challan=f"PN-{req.id:04d}-{deal.id:03d}")
    for approver in member_users(s, holder.id, "approver"):
        if approver.id != hu.id:
            notify(s, approver, "deal.approval_needed", buttons=[[btn(approver.lang, "b.approve",
                                                                     f"ho:{deal.id}:approve")]],
                   part=part_label(approver.lang, deal.offered_spec_id), qty=req.qty)
    notify(s, user, "deal.accepted_requester",
           buttons=[[btn(user.lang, "b.picked", f"ho:{deal.id}:picked")],
                    [btn(user.lang, "b.received", f"ho:{deal.id}:delivered")]],
           holder=holder.name, phone=holder.phone or "-")
    # RQ-4: tell everyone else
    for b in s.scalars(select(Broadcast).where(Broadcast.request_id == req.id)).all():
        if b.id == deal.broadcast_id or b.reply == "no":
            continue
        for u in member_users(s, b.member_id, "holder"):
            notify(s, u, "alert.already_sourced")
    for d in s.scalars(select(Deal).where(Deal.request_id == req.id, Deal.id != deal.id)).all():
        if d.status in ("DRAFT", "PROPOSED"):
            d.status = "VOID"
    return "accepted"


def _hsn(spec_id: str) -> str:
    fam = Spec.parse(spec_id).family
    return {"BRG-DGBB": "8482", "SEAL-RSS": "8484", "VBELT": "4010", "CHAIN": "7315"}.get(fam, "")


def handoff(s: Session, deal_id: int, user: User, step: str) -> str:
    """Hand-off steps: approve (holder side), picked (either side), delivered (requester),
    restarted (requester, closes the request)."""
    deal = s.get(Deal, deal_id)
    if deal is None:
        raise FlowError("not_found")
    req = s.get(Request, deal.request_id)
    is_holder = user.member_id == deal.holder_member_id
    is_req = user.member_id == req.requester_member_id
    if not (is_holder or is_req):
        raise FlowError("not_found")
    if deal.status in ("VOID", "DECLINED", "DRAFT", "PROPOSED"):
        raise FlowError("not_active")
    now = clock.now()
    tasks = {tk.kind: tk for tk in s.scalars(select(HandoffTask).where(HandoffTask.deal_id == deal.id)).all()}
    ru = s.get(User, req.requester_user_id)
    hu = s.get(User, deal.holder_user_id)

    if step == "approve" and is_holder:
        if tasks["approval"].status == "approved":
            return "already"
        tasks["approval"].status, tasks["approval"].updated_at = "approved", now
        if deal.status == "ACCEPTED":
            deal.status = "RELEASED"
        log(s, "deal", deal.id, "RELEASED", by=user.id)
        notify(s, ru, "ho.released")
        notify(s, user, "ho.ok")
        return "approved"
    if step == "picked":
        if tasks["pickup"].status in ("picked", "delivered"):
            return "already"
        tasks["pickup"].status, tasks["pickup"].updated_at = "picked", now
        deal.status = "PICKED"
        req.status = "IN_TRANSIT"
        log(s, "deal", deal.id, "PICKED", by=user.id)
        log(s, "request", req.id, "IN_TRANSIT")
        other = hu if is_req else ru
        notify(s, other, "ho.picked")
        notify(s, user, "ho.ok")
        return "picked"
    if step == "delivered" and is_req:
        if req.status in ("DELIVERED", "CLOSED"):
            return "already"
        tasks["pickup"].status, tasks["pickup"].updated_at = "delivered", now
        deal.status = "DELIVERED"
        req.status, req.delivered_at = "DELIVERED", now
        log(s, "deal", deal.id, "DELIVERED", by=user.id)
        log(s, "request", req.id, "DELIVERED")
        notify(s, hu, "ho.delivered_holder")
        notify(s, user, "ho.ask_restarted", buttons=[[btn(user.lang, "b.restarted", f"ho:{deal.id}:restarted")]])
        return "delivered"
    if step == "restarted" and is_req:
        if req.status == "CLOSED":
            return "already"
        if req.status != "DELIVERED":
            raise FlowError("not_delivered")
        close_request(s, req)
        notify(s, user, "ho.closed", hours=_fmt_h(_hours(req)), saved=int(req.rs_saved or 0),
               saved_h=round(req.hours_saved or 0, 1))
        notify(s, hu, "ho.closed_holder")
        return "closed"
    raise FlowError("bad_step")


def _hours(req: Request) -> float:
    end = req.delivered_at or clock.now()
    return (end - req.created_at).total_seconds() / 3600


def _fmt_h(h: float) -> str:
    hh, mm = int(h), int(round((h - int(h)) * 60))
    return f"{hh} h {mm:02d} min"


def close_request(s: Session, req: Request) -> None:
    """RQ-6: request-to-part time and Rs saved = downtime hours avoided x Rs/h."""
    req.status, req.closed_at = "CLOSED", clock.now()
    to_part = _hours(req)
    member = s.get(Member, req.requester_member_id)
    if req.urgency in URGENCY_COUNTS_DOWNTIME:
        req.hours_saved = max(0.0, req.baseline_days * 24 - to_part)
        req.rs_saved = req.hours_saved * (member.rs_per_hour or 0)
    else:
        req.hours_saved, req.rs_saved = 0.0, 0.0
    log(s, "request", req.id, "CLOSED", hours_to_part=round(to_part, 2), hours_saved=round(req.hours_saved, 2),
        rs_saved=round(req.rs_saved))
