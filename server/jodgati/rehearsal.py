"""Rehearsal data for recording the demo through the real accounts workflow.

Creates approved businesses, web logins and bearing stock in a *separate* data directory,
using the same password hashing and stock intake as the live service. Business names are
type + area labels; no real companies, people or phone numbers. Refuses to touch a
database that already has accounts.

The extra background businesses follow the real mix of sectors per industrial area,
derived from the public MPCB Nagpur inventory (data/nagpur_cluster_mix.csv, built by
scripts/mpcb_cluster.py). Their stock is synthetic.
"""

from __future__ import annotations

import csv
import datetime as dt
import os
import random
import secrets
from pathlib import Path

from sqlalchemy import func, select

from .api.accounts import digest, password_hash
from .core.areas import AREAS
from .core.models import DATA_DIR, DATABASE_URL, Account, Member, SessionLocal, User, init_db
from .ident.evidence import assess
from .intake import rows as intake
from .seed import DEALERS, FACTORIES, REPAIR

VOUCHED = "Cluster association (rehearsal)"
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data"

# Login accounts for the recording. Emails use the reserved example.org domain.
LOGINS = {
    "H-07": ("buyer@example.org", "Maintenance engineer (H-07)"),
    "D-1": ("dealer@example.org", "Counter (D-1)"),
    "H-12": ("storekeeper@example.org", "Store keeper (H-12)"),
    "A-1": ("reviewer@example.org", "Association reviewer"),
    "W-02": ("newmember@example.org", "Owner (W-02)"),
}

# The demo request is 6205-2RS1 C3. D-1 can hand it over at once; H-12 needs internal approval.
DEMO_STOCK = {
    "D-1": [("6205-2RS1 C3", 10), ("6206-2RS1 C3", 6), ("6305-2RS1 C3", 4), ("6204-2Z C3", 8)],
    "H-12": [("6205-2RS1 C3", 2), ("6308-2Z C3", 2)],
    "B-05": [("6205-2RS1 C3", 3), ("6310-2Z C3", 2)],
    "B-09": [("6205-2RS1 C3", 2)],
}
POOL = ["6201-2RS1 CN", "6202-2Z CN", "6204-2RS1 C3", "6206-2Z C3", "6207-2RS1 C3", "6208-2Z C3",
        "6210-2RS1 C3", "6212-2Z C3", "6304-2Z CN", "6306-2Z C3", "6307-2RS1 C3", "6309-2RS1 C3",
        "6004-2RS1 CN", "6006-2RS1 CN", "6008-2Z CN", "6010-2Z CN"]


MIX_FILE = Path(__file__).resolve().parent / "data" / "nagpur_cluster_mix.csv"
BACKGROUND = 24  # extra factories spread like the real cluster
CODE = {"Hingna MIDC": "H", "Butibori MIDC": "B", "MIHAN": "M", "Wanadongri": "W"}


def cluster_mix() -> dict[str, dict[str, int]]:
    """{area: {sector: units}} for the areas the app knows, from the MPCB-derived file."""
    mix: dict[str, dict[str, int]] = {}
    with MIX_FILE.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["area"] in AREAS and row["sector"] not in ("Other", "Power plant", "Healthcare"):
                mix.setdefault(row["area"], {}).setdefault(row["sector"], 0)
                mix[row["area"]][row["sector"]] += int(row["units"])
    return mix


def _fake_phone(n: int) -> str:
    # Indian mobile numbers start with 6 to 9, so a leading 0 can never reach a real person.
    return f"+9100000{n:05d}"


def seed_rehearsal(force_dir: bool = False) -> dict:
    if not force_dir and DATA_DIR.resolve() == DEFAULT_DIR.resolve():
        raise SystemExit("Set JODGATI_DATA to a separate folder, e.g. JODGATI_DATA=data/rehearsal")
    if "jodgati-demo" in DATABASE_URL:
        raise SystemExit("Use a fresh folder, not the old demo database.")
    init_db()
    rng = random.Random(7)
    with SessionLocal.begin() as s:
        if s.scalar(select(func.count()).select_from(Account)):
            raise SystemExit("This database already has accounts. Point JODGATI_DATA at an empty folder.")
        passphrase = "-".join(secrets.choice(_WORDS) for _ in range(4))
        hashed = password_hash(passphrase)  # one scrypt run; every login shares the passphrase
        now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
        members: dict[str, Member] = {}

        def add(code, label, area, mtype, cats=(), rs=0, is24=False, approved=True):
            lat, lon = AREAS[area]
            d = 1.2 / 111
            m = Member(name=f"{label} {code}, {area}", type=mtype, area=area,
                       lat=lat + rng.uniform(-d, d), lon=lon + rng.uniform(-d, d), industry=label,
                       categories=list(cats), status="active", vouched_by=VOUCHED if approved else None,
                       trust=0.8 if approved else 0.5, rs_per_hour=rs, is_24x7=is24,
                       hours={"open": "09:00", "close": "18:00", "days": [0, 1, 2, 3, 4, 5]},
                       contact_name=f"Plot {code} (rehearsal), {area}", phone=_fake_phone(len(members) + 1),
                       prep_min=10, created_at=now - dt.timedelta(days=30))
            s.add(m)
            s.flush()
            members[code] = m

        for code, label, area, rs in FACTORIES:
            add(code, label, area, "factory", rs=rs, is24=code in ("B-05", "B-09"), approved=code != "W-02")
        for code, label, area, cats in DEALERS:
            add(code, label, area, "dealer", cats=cats)
        for code, label, area, cats in REPAIR:
            add(code, label, area, "repair", cats=cats)
        add("A-1", "Cluster association office", "Hingna MIDC", "association")
        mix = cluster_mix()
        total = sum(sum(v.values()) for v in mix.values())
        for area, sectors in mix.items():
            n = round(BACKGROUND * sum(sectors.values()) / total)
            names, weights = zip(*sorted(sectors.items()))
            for i in range(n):
                sector = rng.choices(names, weights)[0]
                add(f"{CODE[area]}-{40 + i}", f"{sector} unit", area, "factory")
        members["H-12"].prep_min, members["H-12"].approval_min = 15, 60
        members["D-1"].prep_min = 5

        for code, (email, name) in LOGINS.items():
            roles = ["requester", "holder"] + (["admin"] if code == "A-1" else [])
            u = User(name=name, member_id=members[code].id, roles=roles, channel="web", created_at=now)
            s.add(u)
            s.flush()
            s.add(Account(user_id=u.id, email=email, password_hash=hashed,
                          recovery_hash=digest(secrets.token_urlsafe(24))))

        def stock(code, text, qty):
            assert assess(text, text)[0] == "EXACT", text  # same rule as the Inventory page
            row = intake.parse_row(text, qty)
            assert row["status"] == "ok", (text, row)
            intake.commit_rows(s, members[code], [row], "rehearsal")

        lines = 0
        for code, items in DEMO_STOCK.items():
            for text, qty in items:
                stock(code, text, qty)
                lines += 1
        for code, m in members.items():
            if code in DEMO_STOCK or code in ("H-07", "A-1") or m.type == "association":
                continue
            for text in rng.sample(POOL, 4):
                stock(code, text, rng.randint(1, 6))
                lines += 1

    out = DATA_DIR / "rehearsal-logins.txt"
    old = os.umask(0o077)
    try:
        out.write_text("Rehearsal logins (synthetic data). Passphrase for all: " + passphrase + "\n"
                       + "".join(f"{email}  {name}\n" for email, name in LOGINS.values()), encoding="utf-8")
    finally:
        os.umask(old)
    return {"members": len(members), "stock_lines": lines, "passphrase": passphrase,
            "logins": [e for e, _ in LOGINS.values()], "file": str(out)}


_WORDS = ("bearing", "spindle", "gearbox", "pulley", "coupling", "shaft", "housing", "sprocket", "roller",
          "grease", "washer", "collar", "bushing", "flange", "casting", "lathe", "turbine", "valve",
          "piston", "spanner", "socket", "anvil", "rivet", "boiler")
