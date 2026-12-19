"""Matching and ranking (SRS MA-1 to MA-3, section 6 items 3 and 4).

score = tier_weight x freshness x trust x reach
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ident.evidence import eligible_marking
from ..ident.spec import TIER_WEIGHT, Spec, Tier, compare
from . import clock
from .models import Member, Stock

ROAD_FACTOR = 1.3  # straight line to road distance
AVG_KMPH = 20.0  # ring road + MIDC roads, two-wheeler or small tempo
STALE_DAYS = 90
FAMILY_OF = {"BRG-DGBB": "BEARING", "SEAL-RSS": "SEAL", "VBELT": "BELT", "CHAIN": "CHAIN"}


@dataclass
class Match:
    member: Member
    stock: Stock | None
    tier: Tier
    reasons: list = field(default_factory=list)
    distance_km: float = 0.0
    drive_min: float = 0.0
    freshness: float = 0.0
    reach: float = 0.0
    score: float = 0.0
    may_have: bool = False  # confirmed > 90 days ago, or a dealer/repair shop with no stock line
    days_since: int | None = None

    def explain(self) -> dict:
        return {
            "member_id": self.member.id,
            "tier": self.tier.value,
            "tier_weight": TIER_WEIGHT[self.tier],
            "freshness": round(self.freshness, 3),
            "trust": self.member.trust,
            "reach": round(self.reach, 3),
            "score": round(self.score, 4),
            "distance_km": round(self.distance_km, 1),
            "drive_min": round(self.drive_min),
            "days_since": self.days_since,
            "may_have": self.may_have,
        }


def is_open(m: Member, now_utc: dt.datetime) -> bool:
    """BC-6: 24x7 members are always open; others by their hours and working days (IST)."""
    if m.is_24x7:
        return True
    h = m.hours or {}
    local = clock.ist(now_utc)
    days = h.get("days", [0, 1, 2, 3, 4, 5])
    hhmm = local.strftime("%H:%M")
    return local.weekday() in days and h.get("open", "09:00") <= hhmm < h.get("close", "18:00")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def drive_minutes(km: float) -> float:
    return km * ROAD_FACTOR / AVG_KMPH * 60


def reach_weight(minutes: float) -> float:
    return max(0.0, 1 - minutes / 45)


def freshness(days: float) -> float:
    return 0.5 ** (max(days, 0) / 30)


def find_matches(
    s: Session, spec_id: str, requester: Member, now: dt.datetime, qty: int = 1, raw: str | None = None
) -> list[Match]:
    """All stock-backed matches (EXACT/EQUIVALENT/CLOSE), best line per member, sorted by score."""
    want = Spec.parse(spec_id)
    lines = s.scalars(
        select(Stock).where(Stock.family == want.family, Stock.member_id != requester.id, Stock.qty > 0)
    ).all()
    best: dict[int, Match] = {}
    members = {m.id: m for m in s.scalars(select(Member).where(Member.status == "active")).all()}
    for line in lines:
        if line.qty - line.minimum_keep - line.reserved_qty < qty:
            continue
        if not eligible_marking(spec_id, raw, line.raw_texts):
            continue
        m = members.get(line.member_id)
        if m is None or not m.vouched_by:
            continue
        tier, reasons = compare(want, Spec.parse(line.spec_id))
        if tier == Tier.NONE:
            continue
        days = (now - line.last_confirmed_at).total_seconds() / 86400
        km = haversine_km(requester.lat, requester.lon, m.lat, m.lon)
        mins = drive_minutes(km)
        f, rch = freshness(days), reach_weight(mins)
        match = Match(
            member=m, stock=line, tier=tier, reasons=[r.as_dict() for r in reasons], distance_km=km,
            drive_min=mins, freshness=f, reach=rch, score=f * rch,
            may_have=days > STALE_DAYS or (line.qty - line.minimum_keep) < qty, days_since=int(days),
        )
        prev = best.get(m.id)
        if prev is None or match.score > prev.score:
            best[m.id] = match
    return sorted(best.values(), key=lambda x: (-x.score, x.drive_min, x.member.id))


def category_members(s: Session, spec_id: str, requester: Member, kinds: tuple[str, ...]) -> list[Match]:
    """Dealers / repair shops that handle this family even without a stock line (MA-3)."""
    fam = FAMILY_OF.get(Spec.parse(spec_id).family)
    out = []
    for m in s.scalars(select(Member).where(Member.type.in_(kinds), Member.status == "active")).all():
        if not fam or not m.vouched_by or m.id == requester.id or fam not in (m.categories or []):
            continue
        km = haversine_km(requester.lat, requester.lon, m.lat, m.lon)
        mins = drive_minutes(km)
        rch = reach_weight(mins)
        out.append(Match(member=m, stock=None, tier=Tier.CLOSE if m.type == "repair" else Tier.EQUIVALENT,
                         distance_km=km, drive_min=mins, reach=rch, freshness=0.0,
                         score=0.3 * m.trust * rch, may_have=True))
    return sorted(out, key=lambda x: (-x.score, x.drive_min, x.member.id))
