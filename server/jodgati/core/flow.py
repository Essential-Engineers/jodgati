"""Request, broadcast, deal and hand-off lifecycle (SRS RQ, BC, DL).

Request: DRAFT -> IDENTIFIED -> BROADCASTING -> OFFERED -> ACCEPTED -> IN_TRANSIT -> DELIVERED -> CLOSED
         BROADCASTING -> UNFILLED;  any non-terminal -> CANCELLED
Deal:    DRAFT -> PROPOSED -> ACCEPTED (pickup || approval || challan) -> RELEASED -> PICKED -> DELIVERED
         PROPOSED -> DECLINED;  ACCEPTED/... -> VOID when the request is cancelled

Every function takes a Session and leaves committing to the caller.
"""

from __future__ import annotations

import datetime as dt
import time
from collections import defaultdict, deque

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..convo.i18n import t
from ..convo.render import btn, part_label, reasons_text, tier_label, urgency_label
from ..ident.spec import Spec, Tier, compare
from . import clock, reservations
from .reservations import FlowError
from .events import log
from .matching import category_members, find_matches, is_open
from .models import Broadcast, Deal, HandoffTask, Member, Outbox, Request, Stock, Unmet, User

W1_MAX, W1_KM = 5, 15.0
ACTIVE = ("BROADCASTING", "OFFERED")
TERMINAL = ("CLOSED", "UNFILLED", "CANCELLED", "EXPIRED")
URGENCY_COUNTS_DOWNTIME = ("line_down",)

# One worker, serialized under the writer lock. Demo resets and clock jumps keep this window.
_recent = defaultdict(deque)


def _limit(member_id, spec_id):
    now = time.monotonic()
    history = _recent[member_id]
    while history and history[0][0] <= now - 86400:
        history.popleft()
    if sum(t > now - 3600 for t, _ in history) >= 10 or sum(k == spec_id for _, k in history) >= 3:
        raise FlowError("Search limit reached. Try another part or wait for the real-time limit to reset.")
    history.append((now, spec_id))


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
    note: str | None = None, photo_ref: str | None = None, baseline_days: float = 1.0,
    budget_min: int = 40, draft: bool = False, hourly_rate: int | None = None,
) -> Request:
    Spec.parse(spec_id)
    if type(qty) is not int or qty <= 0 or type(budget_min) is not int or budget_min <= 0:
        raise FlowError("Invalid quantity or deadline")
    if hourly_rate is None:
        hourly_rate = s.get(Member, user.member_id).rs_per_hour
    now = clock.now()
    req = Request(
        requester_member_id=user.member_id, requester_user_id=user.id, spec_id=spec_id, qty=qty,
        urgency=urgency or "line_down", raw_text=raw_text, note=note, photo_ref=photo_ref, status="IDENTIFIED",
        baseline_days=baseline_days, created_at=now, budget_min=budget_min,
        stopped_at=now if urgency == "line_down" else None, hourly_rate=hourly_rate,
    )
    s.add(req)
    s.flush()
    log(s, "request", req.id, "IDENTIFIED", spec_id=spec_id, qty=req.qty, urgency=req.urgency, by=user.id)
    if not draft:
        start_broadcast(s, req)
    return req


def start_broadcast(s: Session, req: Request) -> None:
    if req.status != "IDENTIFIED":
        return
    _limit(req.requester_member_id, req.spec_id)
    req.status = "BROADCASTING"
    req.broadcast_at = clock.now()
    req.needed_by_at = req.broadcast_at + dt.timedelta(minutes=req.budget_min)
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
    matches = [m for m in find_matches(s, req.spec_id, requester, now, req.qty, req.raw_text)
               if m.member.id not in asked and m.tier == Tier.EXACT]
    open_first = lambda ms: sorted(ms, key=lambda m: not is_open(m.member, now))  # noqa: E731 (stable sort)
    if wave == 1:
        # BC-6: outside hours, wave 1 only goes to members who are open (24x7 first); the rest wait for wave 2
        picked = [m for m in matches if m.tier == Tier.EXACT and m.distance_km <= W1_KM and is_open(m.member, now)]
        return picked[:W1_MAX]
    if wave == 2:
        return open_first([m for m in matches if m.distance_km <= 25])
    if wave == 3:
        repairs = category_members(s, req.spec_id, requester, ("repair",))
        ids = asked | {m.member.id for m in matches}
        return matches + [m for m in repairs if m.member.id not in ids]
    return []


def _send_wave(s: Session, req: Request, wave: int) -> int:
    cands = _wave_candidates(s, req, wave)
    req.wave = wave
    return _broadcast(s, req, cands, f"WAVE_{wave}")


def check_emergency_stock(s: Session, member_id: int) -> None:
    """After the final wave, new stock or approval can still rescue a stopped line."""
    member = s.get(Member, member_id)
    if not member.vouched_by or member.status != "active":
        return
    stock = select(Stock.spec_id).where(Stock.member_id == member_id,
                                        Stock.qty > Stock.minimum_keep + Stock.reserved_qty)
    asked = select(Broadcast.request_id).where(Broadcast.member_id == member_id)
    pending = select(Request).where(
        Request.status.in_(ACTIVE), Request.urgency == "line_down", Request.wave == 3,
        Request.needed_by_at > clock.now(), Request.requester_member_id != member_id,
        Request.spec_id.in_(stock), Request.id.not_in(asked))
    for req in s.scalars(pending):
        requester = s.get(Member, req.requester_member_id)
        matches = find_matches(s, req.spec_id, requester, clock.now(), req.qty, req.raw_text)
        eligible = [m for m in matches if m.member.id == member_id and m.tier == Tier.EXACT]
        if eligible:
            _broadcast(s, req, eligible, "NEW_STOCK")


def _broadcast(s: Session, req: Request, cands: list, event: str) -> int:
    wave = req.wave
    now = clock.now()
    requester = s.get(Member, req.requester_member_id)
    for m in cands:
        tier = m.tier.value if m.stock is not None else ("MAYBE_REPAIR" if m.member.type == "repair" else "MAYBE")
        b = Broadcast(request_id=req.id, member_id=m.member.id, stock_id=m.stock.id if m.stock else None, wave=wave,
                      tier=tier, reasons=m.reasons, score=m.score, distance_km=m.distance_km, sent_at=now,
                      offered_spec_id=m.stock.spec_id if m.stock else None)
        s.add(b)
        s.flush()
        if now >= req.needed_by_at:
            continue
        for u in member_users(s, m.member.id, "holder"):
            _send_alert(s, u, req, b, m, requester)
    log(s, "request", req.id, event, asked=len(cands))
    ru = s.get(User, req.requester_user_id)
    if cands and now < req.needed_by_at:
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
    now = clock.now()
    budget = req.budget_min
    elapsed = (now - req.broadcast_at).total_seconds() / 60
    due = {2: min(10, budget / 3), 3: min(25, 2 * budget / 3)}
    while req.status in ACTIVE and req.wave < 3:
        if elapsed < due[req.wave + 1] and not _all_replied_no(s, req, req.wave):
            break
        _send_wave(s, req, req.wave + 1)
    if req.status in ACTIVE and now >= req.needed_by_at and not reservations.offers(s, req, now)["confirmed"]:
        _unfilled(s, req)


def tick(s: Session) -> int:
    reqs = s.scalars(select(Request).where(Request.status.in_(ACTIVE))).all()
    for r in reqs:
        _advance(s, r)
    now = clock.now()
    expired = s.scalars(select(Deal).where(Deal.status == "ACCEPTED", Deal.expires_at <= now))
    for deal in expired:
        reservations.finish_hold(s, deal, s.get(Request, deal.request_id), "EXPIRED", now)
    return len(reqs)


def _unfilled(s: Session, req: Request) -> None:
    req.status, req.closed_at = "UNFILLED", clock.now()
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
    if user.id != req.requester_user_id or req.status in (*TERMINAL, "IN_TRANSIT", "DELIVERED"):
        raise FlowError("Cannot cancel this request")
    if req.status == "ACCEPTED":
        deal = s.get(Deal, req.accepted_deal_id)
        now = clock.now()
        reservations.finish_hold(s, deal, req, "EXPIRED" if now >= deal.expires_at else "CANCELLED", now)
        return
    req.status, req.closed_at = "CANCELLED", clock.now()
    log(s, "request", req.id, "CANCELLED", by=user.id)
    for b in s.scalars(select(Broadcast).where(Broadcast.request_id == req.id)).all():
        if b.reply in (None, "have", "equivalent"):
            for u in member_users(s, b.member_id, "holder"):
                notify(s, u, "alert.cancelled", part=part_label(u.lang, req.spec_id))
    for d in s.scalars(select(Deal).where(Deal.request_id == req.id)).all():
        if d.status not in ("DELIVERED", "DECLINED"):
            d.status = "VOID"


# ------------------------------------------------------------------ replies


def reply(s: Session, broadcast_id: int, user: User, kind: str, direct=False) -> str:
    """Holder reply (BC-5, BC-8, BC-9). Idempotent. Returns an outcome code."""
    if kind not in ("have", "no", "equivalent", "share"):
        raise FlowError("bad_reply")
    b = s.get(Broadcast, broadcast_id)
    if b is None or b.member_id != user.member_id or "holder" not in user.roles:
        raise FlowError("not_found")
    req = s.get(Request, b.request_id)
    sharing = kind == "share"
    if sharing:
        if not direct or req.urgency != "line_down" or s.get(Member, user.member_id).type != "factory":
            raise FlowError("Sharing is available to factories for emergency requests.")
        kind = "have"
    now = clock.now()
    if req.status in ACTIVE and now >= req.needed_by_at:
        _advance(s, req)
    if req.status not in ACTIVE or now >= req.needed_by_at:
        notify(s, user, "alert.already_sourced")
        return "already_sourced"
    claimed = s.execute(update(Broadcast).where(Broadcast.id == b.id, Broadcast.reply.is_(None))
                        .values(reply=kind, replied_at=now))
    if claimed.rowcount != 1:
        notify(s, user, "alert.already_replied")
        return "already_replied"
    log(s, "broadcast", b.id, f"REPLY_{kind.upper()}", request_id=req.id)
    stock = s.get(Stock, b.stock_id) if b.stock_id else None
    if kind == "no":
        notify(s, user, "alert.thanks_no")
        _advance(s, req)
        return "recorded"

    if stock and kind == "have":
        stock.last_confirmed_at = now
    if kind == "equivalent" and (stock is None or stock.spec_id == req.spec_id):
        user.state = {"await": "equiv_part", "broadcast_id": b.id}
        notify(s, user, "alert.ask_equiv_part")
        return "ask_equiv"
    offered = stock.spec_id if stock else req.spec_id
    return start_deal(s, b, user, offered, direct=direct, sharing=sharing)


def start_deal(s: Session, b: Broadcast, user: User, offered_spec_id: str, direct=False, sharing=False) -> str:
    req = s.get(Request, b.request_id)
    if b.member_id != user.member_id or req.status not in ACTIVE or "holder" not in user.roles:
        raise FlowError("Invalid offer")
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
    if direct:
        deal.type = "share" if sharing else "sell"
        return propose(s, deal)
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
    if req.status in ACTIVE and clock.now() >= req.needed_by_at:
        _advance(s, req)
    if req.status not in ACTIVE:
        hu = s.get(User, deal.holder_user_id)
        notify(s, hu, "alert.already_sourced")
        deal.status = "VOID"
        return "already_sourced"
    item = reservations.decision(s, req, deal, clock.now())
    if item is None:
        deal.status = "VOID"
        notify(s, s.get(User, deal.holder_user_id), "alert.equiv_none", part=deal.offered_spec_id)
        return "needs_verification"
    deal.status = "PROPOSED"
    if item[1]["pending"]:
        return "pending"
    req.status = "OFFERED"
    log(s, "deal", deal.id, "PROPOSED", type=deal.type, price=deal.price)
    log(s, "request", req.id, "OFFERED", deal_id=deal.id)
    holder = s.get(Member, deal.holder_member_id)
    requester = s.get(Member, req.requester_member_id)
    ru = s.get(User, req.requester_user_id)
    hu = s.get(User, deal.holder_user_id)
    b = s.get(Broadcast, deal.broadcast_id)
    L = ru.lang
    terms = (t(L, "deal.share") if deal.type == "share"
             else t(L, "deal.sell_price", price=int(deal.price)) if deal.type == "sell" and deal.price
             else t(L, "deal.sell") if deal.type == "sell"
             else t(L, "deal.borrow", date=deal.due_date.strftime("%d %b")))
    tier_line = (t(L, "deal.tier_exact") if deal.tier == "EXACT"
                 else t(L, "deal.tier_other", tier=tier_label(L, deal.tier), reasons=reasons_text(L, deal.reasons)))
    notify(s, ru, "deal.offer", buttons=[[btn(L, "b.accept", f"of:{deal.id}:accept"),
                                          btn(L, "b.decline", f"of:{deal.id}:decline")]],
           holder=holder.name, contact=holder.contact_name or "-", phone=holder.phone or "-",
           km=round(b.distance_km, 1), part=part_label(L, deal.offered_spec_id), tier_line=tier_line, terms=terms)
    # DL-1: reveal the requester to this holder only
    notify(s, hu, "deal.revealed", requester=requester.name, contact=requester.contact_name or "-",
           phone=requester.phone or "-")
    return "proposed"


def respond_offer(s: Session, deal_id: int, user: User, accept: bool, acknowledge=False,
                  codes: list | None = None) -> str:
    deal = s.get(Deal, deal_id)
    if deal is None:
        raise FlowError("not_found")
    req = s.get(Request, deal.request_id)
    if req.requester_user_id != user.id or req.status not in ACTIVE:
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

    code = reservations.reserve(s, req, deal, user, now, acknowledge)
    if codes is not None:
        codes.append(code)
    # DL-6: record the substitute acceptance
    log(s, "deal", deal.id, "ACCEPTED", by=user.id, tier=deal.tier, reasons=deal.reasons, spec=deal.offered_spec_id)
    log(s, "request", req.id, "ACCEPTED", deal_id=deal.id)
    # DL-3: three hand-off tracks start at the same instant
    for kind, status in (("pickup", "arranged"), ("approval", "not required"), ("challan", "drafted")):
        detail = {"challan_no": f"PN-{req.id:04d}-{deal.id:03d}", "hsn": _hsn(deal.offered_spec_id)} \
            if kind == "challan" else {}
        s.add(HandoffTask(deal_id=deal.id, kind=kind, status=status, started_at=now, updated_at=now, detail=detail))
    log(s, "deal", deal.id, "HANDOFF_STARTED", tracks=["pickup", "approval", "challan"])

    hu = s.get(User, deal.holder_user_id)
    notify(s, hu, "alert.full", body="Reserved. Verify the pickup code in Live request.")
    notify(s, user, "alert.full", body="Reserved. Open Live request for pickup and receipt.")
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


def handoff(s: Session, deal_id: int, user: User, step: str, code: str = "") -> str:
    """Holder verifies pickup. Only the requester can confirm delivery and restart."""
    deal = s.get(Deal, deal_id)
    if deal is None:
        raise FlowError("not_found")
    req = s.get(Request, deal.request_id)
    is_holder = user.member_id == deal.holder_member_id
    is_req = user.id == req.requester_user_id
    if not (is_holder or is_req):
        raise FlowError("not_found")
    if deal.status in ("VOID", "DECLINED", "DRAFT", "PROPOSED"):
        raise FlowError("not_active")
    now = clock.now()
    tasks = {tk.kind: tk for tk in s.scalars(select(HandoffTask).where(HandoffTask.deal_id == deal.id)).all()}
    ru = s.get(User, req.requester_user_id)
    hu = s.get(User, deal.holder_user_id)

    if step == "picked":
        if not reservations.verify(s, deal, req, user, code, now):
            return "invalid"
        tasks["pickup"].status, tasks["pickup"].updated_at = "picked", now
        deal.status = "PICKED"
        req.status = "IN_TRANSIT"
        log(s, "request", req.id, "IN_TRANSIT")
        other = hu if is_req else ru
        notify(s, other, "ho.picked")
        notify(s, user, "ho.ok")
        return "picked"
    if step == "delivered" and is_req:
        if req.status in ("DELIVERED", "CLOSED"):
            return "already"
        if deal.status != "PICKED" or req.status != "IN_TRANSIT":
            raise FlowError("Verify pickup first")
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
    end = req.closed_at or clock.now()
    return (end - (req.stopped_at or req.created_at)).total_seconds() / 3600


def _fmt_h(h: float) -> str:
    hh, mm = int(h), int(round((h - int(h)) * 60))
    return f"{hh} h {mm:02d} min"


def close_request(s: Session, req: Request) -> None:
    """RQ-6: request-to-part time and Rs saved = downtime hours avoided x Rs/h."""
    req.status, req.closed_at = "CLOSED", clock.now()
    to_part = _hours(req)
    if req.urgency in URGENCY_COUNTS_DOWNTIME:
        req.hours_saved = max(0.0, req.baseline_days * 24 - to_part)
        req.rs_saved = req.hours_saved * req.hourly_rate
    else:
        req.hours_saved, req.rs_saved = 0.0, 0.0
    log(s, "request", req.id, "CLOSED", hours_to_part=round(to_part, 2), hours_saved=round(req.hours_saved, 2),
        rs_saved=round(req.rs_saved))
