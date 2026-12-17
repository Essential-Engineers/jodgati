"""Seed a realistic, fully synthetic cluster (SRS AD-1, DR-1).

Names are type + area labels only; no real company names, no real contacts.
Re-runnable: drops and recreates all tables. Deterministic (fixed RNG seed).

H-07 requests two 6205-2RS1 C3 bearings. H-12 needs approval, D-1 can supply immediately.
"""

from __future__ import annotations

import datetime as dt
import random

from sqlalchemy.orm import Session

from .core import clock
from .core.events import log
from .core.models import Broadcast, Deal, Member, Request, SessionLocal, Stock, Unmet, User, init_db
from .ident.engine import identify
from .ident.parsers import bearing_table
from .ident.spec import Spec

from .core.areas import AREAS

FACTORIES = [
    # code, industry label, area, Rs/h downtime
    ("H-07", "Woven sack unit", "Hingna MIDC", 20000),
    ("H-12", "Auto components unit", "Hingna MIDC", 25000),
    ("H-03", "Food processing unit", "Hingna MIDC", 15000),
    ("H-15", "Steel fabrication unit", "Hingna MIDC", 12000),
    ("H-21", "Plastic moulding unit", "Hingna MIDC", 14000),
    ("H-26", "Pharma packaging unit", "Hingna MIDC", 30000),
    ("W-02", "Paper converting unit", "Wanadongri", 9000),
    ("B-05", "Cotton spinning mill", "Butibori MIDC", 40000),
    ("B-09", "Steel rolling mill", "Butibori MIDC", 55000),
    ("B-14", "Solvent extraction plant", "Butibori MIDC", 35000),
    ("B-18", "Chemical unit", "Butibori MIDC", 28000),
    ("M-04", "Electrical panels unit", "MIHAN", 16000),
]
DEALERS = [
    ("D-1", "Bearing dealer", "Wanadongri", ["BEARING", "SEAL"]),
    ("D-2", "Power transmission dealer", "Hingna MIDC", ["BEARING", "BELT", "CHAIN"]),
    ("D-3", "Seals and belts dealer", "Butibori MIDC", ["SEAL", "BELT"]),
]
REPAIR = [
    ("R-1", "Motor rewinding and machining shop", "Hingna MIDC", ["BEARING", "SEAL", "CHAIN"]),
    ("R-2", "Fabrication and turning shop", "Butibori MIDC", ["BEARING", "BELT", "CHAIN"]),
]

COMMON_TEXT = [
    "6201 2RS", "6202 ZZ", "6203 2RS", "6204 2RS", "6204 ZZ C3", "6206 2RS C3", "6206 ZZ", "6207 2RS C3",
    "6208 ZZ C3", "6209 2RS", "6210 2RS C3", "6212 ZZ C3", "6303 2RS", "6304 ZZ", "6305 2RS C3", "6306 ZZ C3",
    "6307 2RS C3", "6308 ZZ C3", "6309 2RS C3", "6310 ZZ C3", "6004 2RS", "6005 ZZ", "6006 2RS", "6007 ZZ",
    "6008 2RS", "6010 ZZ", "6802 2RS", "6904 2RS", "6005 2RS C3", "6305 ZZ", "6206", "6306",
    "25 40 7 TC", "30 47 7 TC", "35 52 7 TC", "40 62 8 TC", "45 62 8 TC", "50 72 8 TC", "55 80 10 TC",
    "30 52 10 SC", "40 55 7 TC", "60 80 10 TC", "35 52 7 TC viton", "45 65 10 TC",
    "A36", "A42", "A48", "B42", "B48", "B54", "B60", "B66", "B72", "C75", "C90", "C120",
    "08B-1", "10B-1", "12B-1", "ANSI 40-1", "ANSI 50-1",
]
EXCLUDE_PREFIX = "BRG-DGBB:25x52x15"  # keep the 6205 demo deterministic

UNMET_SEED = [("6312 2RS C3", 6), ("55 80 10 TC viton", 5), ("C120", 4), ("6215 2RS", 3), ("16B-1", 3)]


def _spec(text: str) -> str:
    r = identify(text)
    assert len(r.candidates) == 1, (text, r.candidates)
    return r.candidates[0].spec_id


def _jitter(rng: random.Random, lat: float, lon: float, km: float = 1.5) -> tuple[float, float]:
    d = km / 111.0
    return lat + rng.uniform(-d, d), lon + rng.uniform(-d, d)


def seed(s: Session | None = None) -> dict:
    own = s is None
    links = _telegram_links()
    init_db(drop=True)
    s = s or SessionLocal()
    clock.reset()
    clock.set_to(clock.working_morning())  # demo starts on a working morning, whatever the real time
    rng = random.Random(42)
    now = clock.now()
    members: dict[str, Member] = {}
    users: dict[str, User] = {}

    def add_member(code, label, area, mtype, rs=0, cats=None, vouched=True, is24=False):
        lat, lon = _jitter(rng, *AREAS[area])
        m = Member(name=f"{label} {code}, {area}", type=mtype, area=area, lat=lat, lon=lon, industry=label,
                   categories=cats or [], status="active", vouched_by="Cluster association" if vouched else None,
                   trust=0.8 if vouched else 0.5, rs_per_hour=rs, is_24x7=is24,
                   hours={"open": "09:00", "close": "18:00", "days": [0, 1, 2, 3, 4, 5]},
                   contact_name=f"{'Store keeper' if mtype == 'factory' else 'Counter'} {code}",
                   # Indian mobiles start with 6 to 9; a leading 0 can never reach a real person.
                   phone=f"+91 00000 {len(members) + 10:05d}", created_at=now - dt.timedelta(days=60))
        s.add(m)
        s.flush()
        members[code] = m
        return m

    def add_user(key, member, name, roles, lang="en"):
        u = User(member_id=member.id if member else None, name=name, roles=roles, lang=lang, channel="sim",
                 terms_accepted_at=now - dt.timedelta(days=30), created_at=now - dt.timedelta(days=30))
        s.add(u)
        s.flush()
        users[key] = u
        return u

    for code, label, area, rs in FACTORIES:
        add_member(code, label, area, "factory", rs=rs, vouched=code != "W-02", is24=code in ("B-05", "B-09"))
    for code, label, area, cats in DEALERS:
        add_member(code, label, area, "dealer", cats=cats)
    for code, label, area, cats in REPAIR:
        add_member(code, label, area, "repair", cats=cats)
    assoc = add_member("A-1", "Cluster association office", "Hingna MIDC", "association")

    members["H-12"].prep_min, members["H-12"].approval_min = 15, 60
    members["D-1"].prep_min = 5
    members["B-05"].prep_min = 9

    # personas for the demo panes
    add_user("requester", members["H-07"], "Maintenance engineer (H-07)", ["requester", "holder"], lang="hi")
    add_user("neighbour", members["H-12"], "Store keeper (H-12)", ["holder", "requester"], lang="mr")
    add_user("neighbour_approver", members["H-12"], "Plant head (H-12)", ["approver"], lang="en")
    add_user("dealer", members["D-1"], "Counter (D-1)", ["holder", "approver"], lang="en")
    add_user("admin", assoc, "Association admin", ["admin"], lang="en")
    for code, m in members.items():
        if code not in ("H-07", "H-12", "D-1", "A-1"):
            add_user(code, m, f"{m.contact_name}", ["holder", "requester", "approver"],
                     lang=rng.choice(["en", "hi", "mr"]))

    def add_stock(code, text, qty, days, keep=0, source="seed"):
        spec_id = _spec(text)
        s.add(Stock(member_id=members[code].id, spec_id=spec_id, family=Spec.parse(spec_id).family, qty=qty,
                    minimum_keep=keep, source=source, raw_texts=[text],
                    last_confirmed_at=now - dt.timedelta(days=days), created_at=now - dt.timedelta(days=max(days, 40))))

    # demo-critical lines
    add_stock("H-12", "6205-2RS1 C3", 2, 12)
    add_stock("H-03", "6205-2RS C3", 1, 8, keep=1)
    add_stock("D-1", "6205-2RS1 C3", 10, 3)
    add_stock("B-05", "6205-2RS1 C3", 3, 5)
    add_stock("B-09", "6205-2RS1 C3", 2, 130)

    pool = [t for t in COMMON_TEXT if not _spec(t).startswith(EXCLUDE_PREFIX)]
    n_lines = 5
    for code, m in members.items():
        if m.type == "association":
            continue
        k = {"factory": rng.randint(18, 30), "dealer": rng.randint(55, 70), "repair": rng.randint(6, 10)}[m.type]
        cats = m.categories or ["BEARING", "SEAL", "BELT", "CHAIN"]
        fam_ok = {"BEARING": "BRG-DGBB", "SEAL": "SEAL-RSS", "BELT": "VBELT", "CHAIN": "CHAIN"}
        allowed = [t for t in pool if Spec.parse(_spec(t)).family in {fam_ok[c] for c in cats}]
        picks = rng.sample(allowed, min(k, len(allowed)))
        for text in picks:
            r = rng.random()
            days = rng.randint(0, 30) if r < 0.5 else rng.randint(31, 90) if r < 0.8 else rng.randint(91, 200)
            qty = rng.randint(1, 4) if m.type == "factory" else rng.randint(2, 20)
            keep = rng.choice([0, 0, 1]) if m.type == "factory" else 0
            add_stock(code, text, qty, days, keep)
            n_lines += 1

    # synthetic history for the dashboard (closed and unfilled requests over the past 6 weeks)
    hist = _history(s, rng, members, users, now)
    for text, count in UNMET_SEED:
        last = now - dt.timedelta(days=rng.randint(1, 20))
        s.add(Unmet(spec_id=_spec(text), count=count, last_requested_at=last))
        for i in range(count):
            when = last - dt.timedelta(days=i)
            s.add(Request(requester_member_id=members["H-07"].id, requester_user_id=users["requester"].id,
                          spec_id=_spec(text), qty=1, status="UNFILLED", created_at=when, broadcast_at=when,
                          closed_at=when + dt.timedelta(minutes=40)))
            hist += 1

    for uid, (chat, channel) in links.items():  # keep phones linked across "Reset demo data"
        u = s.get(User, uid)
        if u is not None:
            u.tg_chat_id, u.channel = chat, channel
    log(s, "system", 0, "SEEDED", members=len(members), stock_lines=n_lines, history=hist)
    s.commit()
    out = {"members": len(members), "stock_lines": n_lines, "history_requests": hist,
           "personas": {k: users[k].id for k in ("requester", "neighbour", "neighbour_approver", "dealer", "admin")}}
    if own:
        s.close()
    return out


def _history(s: Session, rng: random.Random, members: dict, users: dict, now: dt.datetime) -> int:
    fac = [c for c, *_ in FACTORIES]
    texts = ["6206 2RS C3", "6305 2RS C3", "B48", "35 52 7 TC", "6208 ZZ C3", "40 62 8 TC", "6309 2RS C3",
             "A42", "6204 2RS", "08B-1", "6310 ZZ C3", "B60"]
    n = 0
    for i in range(28):
        req_code = rng.choice(fac)
        holder_code = rng.choice([c for c in fac + ["D-1", "D-2", "D-3"] if c != req_code])
        req_member, holder = members[req_code], members[holder_code]
        ru = next((u for u in users.values() if u.member_id == req_member.id), None)
        if ru is None:
            continue
        created = now - dt.timedelta(days=rng.randint(2, 42), hours=rng.randint(0, 10))
        spec_id = _spec(rng.choice(texts))
        unfilled = False  # Unfilled history comes from UNMET_SEED.
        first_yes = created + dt.timedelta(minutes=rng.randint(3, 35))
        delivered = first_yes + dt.timedelta(minutes=rng.randint(40, 180))
        urg = rng.choice(["line_down", "line_down", "line_down", "24h", "planned"])
        req = Request(requester_member_id=req_member.id, requester_user_id=ru.id, spec_id=spec_id, qty=rng.randint(1, 3),
                      urgency=urg, status="UNFILLED" if unfilled else "CLOSED", wave=3 if unfilled else rng.choice([1, 1, 2]),
                      created_at=created, broadcast_at=created)
        if not unfilled:
            req.first_yes_at, req.accepted_at, req.delivered_at = first_yes, first_yes + dt.timedelta(minutes=4), delivered
            req.closed_at = delivered + dt.timedelta(minutes=30)
            hours = (req.closed_at - created).total_seconds() / 3600
            req.baseline_days = rng.choice([0.5, 0.75, 1.0, 1.0, 1.5])  # conservative: line would restart sooner
            req.hours_saved = max(0.0, req.baseline_days * 24 - hours) if urg == "line_down" else 0.0
            req.rs_saved = req.hours_saved * req_member.rs_per_hour
        s.add(req)
        s.flush()
        tier = rng.choice(["EXACT", "EXACT", "EQUIVALENT"])
        b = Broadcast(request_id=req.id, member_id=holder.id, wave=1, tier=tier, reasons=[], score=0.5,
                      distance_km=round(rng.uniform(1, 14), 1), sent_at=created,
                      reply=None if unfilled else "have", replied_at=None if unfilled else first_yes)
        s.add(b)
        s.flush()
        if not unfilled:
            s.add(Deal(request_id=req.id, broadcast_id=b.id, holder_member_id=holder.id, type=rng.choice(["sell", "borrow"]),
                       offered_spec_id=spec_id, tier=tier, reasons=[], status="DELIVERED", accepted_at=req.accepted_at,
                       created_at=first_yes))
        n += 1
    return n


def _telegram_links() -> dict[int, tuple[str, str]]:
    from sqlalchemy import inspect, select

    from .core.models import engine

    if not inspect(engine).has_table("user"):
        return {}
    with SessionLocal() as s:
        rows = s.execute(select(User.id, User.tg_chat_id, User.channel).where(User.tg_chat_id.is_not(None))).all()
    return {r[0]: (r[1], r[2]) for r in rows}


def _check_table() -> None:
    assert "6205" in bearing_table()


if __name__ == "__main__":
    print(seed())
