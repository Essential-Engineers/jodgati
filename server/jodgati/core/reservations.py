"""Server-side offer decisions and single-use pickup credentials. Call within a transaction."""
import datetime as dt
import hmac
import os
import secrets

from sqlalchemy import select, update

from ..ident.evidence import assess, eligible_marking
from . import clock
from .events import log
from .matching import drive_minutes
from .models import DATA_DIR, Broadcast, Deal, Member, Request, Stock


def _pickup_key():
    key = os.environ.get("SECRET_KEY")
    if key:
        if len(key) < 32:
            raise RuntimeError("SECRET_KEY must have at least 32 characters")
        return key.encode()
    path = DATA_DIR / "pickup.key"
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    data = path.read_bytes()
    if len(data) != 32:
        raise RuntimeError("Invalid pickup key file.")
    return data


_KEY = _pickup_key()
HOLD_MIN = int(os.environ.get("RESERVATION_MINUTES", 120))
CODE_TTL = dt.timedelta(minutes=15)


class FlowError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def real_now():
    return dt.datetime.now(dt.UTC).replace(tzinfo=None)


def estimate(now, deadline, prep, km, approval=0):
    travel = drive_minutes(km)
    arrival = now + dt.timedelta(minutes=prep + travel + approval)
    return arrival, {
        "prep": prep, "travel": round(travel, 1), "approval": approval,
        "eta": round(prep + travel + approval, 1), "arrival": arrival.isoformat(),
        "deadline": deadline.isoformat(), "late": arrival > deadline,
        "late_min": round(max(0, (arrival - deadline).total_seconds()) / 60, 1),
    }


def decision(s, req, deal, now):
    b = s.get(Broadcast, deal.broadcast_id)
    member = s.get(Member, deal.holder_member_id)
    line = s.get(Stock, b.stock_id) if b.stock_id else None
    if (not line or b.request_id != req.id or deal.request_id != req.id or
            line.member_id != member.id or b.member_id != member.id or member.id == req.requester_member_id or
            not member.vouched_by or member.status != "active" or line.spec_id != req.spec_id or
            deal.offered_spec_id != req.spec_id or deal.tier != "EXACT" or b.reply != "have" or
            line.qty - line.minimum_keep - line.reserved_qty < req.qty or
            not eligible_marking(req.spec_id, req.raw_text, line.raw_texts)):
        return None
    arrival, result = estimate(now, req.needed_by_at, member.prep_min, b.distance_km, member.approval_min)
    result.update(id=b.id, type=deal.type, tier="EXACT", km=round(b.distance_km, 1), quantity=req.qty,
                  pending=bool(member.approval_min), name=None if member.approval_min else member.name,
                  evidence=assess(req.raw_text, line.raw_texts[0])[1] if line.raw_texts and req.raw_text else req.spec_id)
    return arrival, result


def offers(s, req, now):
    ranked, pending = [], []
    for deal in s.scalars(select(Deal).filter_by(request_id=req.id, status="PROPOSED")):
        item = decision(s, req, deal, now)
        if item:
            (pending if item[1]["pending"] else ranked).append(item)
    ranked.sort(key=lambda x: (x[0], x[1]["id"]))
    return {"confirmed": [o for _, o in ranked], "pending": [o for _, o in pending]}


def _digest(deal, code):
    value = f"{deal.id}:{deal.generation}:{code}".encode()
    return hmac.digest(_KEY, value, "sha256").hex()


def issue(deal, real):
    while True:
        code = f"{secrets.randbelow(1_000_000):06d}"
        if _digest(deal, code) != deal.code_hash:
            break
    deal.generation += 1
    deal.code_hash = _digest(deal, code)
    deal.code_issued, deal.attempts = real, 0
    return code


def regenerate(s, deal, user):
    req = s.get(Request, deal.request_id)
    real = real_now()
    if req.requester_user_id != user.id or deal.status != "ACCEPTED" or clock.now() >= deal.expires_at:
        raise FlowError("Reservation unavailable")
    if real - deal.code_issued < dt.timedelta(seconds=15):
        raise FlowError("Wait 15 seconds between pickup codes")
    return issue(deal, real)


def reserve(s, req, deal, user, now, acknowledge):
    item = decision(s, req, deal, now)
    if not item or item[1]["pending"] or deal.status != "PROPOSED":
        raise FlowError("Offer is unavailable or awaiting approval")
    if item[1]["late"] and not acknowledge:
        raise FlowError("Arrival is now late. Review the new estimate.")
    b = s.get(Broadcast, deal.broadcast_id)
    line = s.get(Stock, b.stock_id)
    # Roll back both claims even when the chat adapter handles a FlowError.
    with s.begin_nested():
        claimed = s.execute(update(Request).where(
            Request.id == req.id, Request.status.in_(("BROADCASTING", "OFFERED")),
            Request.accepted_deal_id.is_(None)
        ).values(status="ACCEPTED", accepted_at=now, accepted_deal_id=deal.id))
        if claimed.rowcount != 1:
            raise FlowError("Request already closed")
        stock = s.execute(update(Stock).where(
            Stock.id == line.id, Stock.revision == line.revision,
            Stock.qty >= Stock.minimum_keep + Stock.reserved_qty + req.qty
        ).values(reserved_qty=Stock.reserved_qty + req.qty, revision=Stock.revision + 1))
        if stock.rowcount != 1:
            raise FlowError("Stock changed. Refresh the offers.")
        deal.status, deal.accepted_by, deal.accepted_at = "ACCEPTED", user.id, now
        deal.expires_at = now + dt.timedelta(minutes=HOLD_MIN)
        return issue(deal, real_now())


def finish_hold(s, deal, req, outcome, now):
    pickup = outcome == "PICKED"
    claim = update(Deal).where(Deal.id == deal.id, Deal.status == "ACCEPTED")
    if pickup:
        claim = claim.where(Deal.expires_at > now, Deal.generation == deal.generation,
                            Deal.code_hash == deal.code_hash, Deal.attempts < 5)
    if s.execute(claim.values(status=outcome, code_hash=None)).rowcount != 1:
        raise FlowError("Reservation no longer active")
    b = s.get(Broadcast, deal.broadcast_id)
    moved = s.execute(update(Stock).where(
        Stock.id == b.stock_id, Stock.reserved_qty >= req.qty
    ).values(reserved_qty=Stock.reserved_qty - req.qty, qty=Stock.qty - (req.qty if pickup else 0),
             revision=Stock.revision + 1))
    if moved.rowcount != 1:
        raise RuntimeError("Inconsistent stock reservation")
    if not pickup:
        req.status, req.closed_at = outcome, now
        log(s, "request", req.id, outcome)
    log(s, "deal", deal.id, outcome)


def verify(s, deal, req, user, code, now):
    """Return False on invalid code. Caller must commit failures before returning HTTP error."""
    if user.member_id != deal.holder_member_id or "holder" not in user.roles:
        raise FlowError("Unauthorised operator")
    real = real_now()
    if (deal.status != "ACCEPTED" or now >= deal.expires_at or deal.attempts >= 5
            or real >= deal.code_issued + CODE_TTL or not deal.code_hash):
        return False
    if not hmac.compare_digest(deal.code_hash, _digest(deal, code)):
        s.execute(update(Deal).where(Deal.id == deal.id, Deal.generation == deal.generation,
                                     Deal.status == "ACCEPTED", Deal.attempts < 5)
                  .values(attempts=Deal.attempts + 1))
        return False
    finish_hold(s, deal, req, "PICKED", now)
    return True
