"""Rehearsal data goes through the real accounts path and supports the recorded demo."""
import re

import pytest
from fastapi.testclient import TestClient

from jodgati.api.main import app
from jodgati.core.models import DATA_DIR, init_db
from jodgati.rehearsal import cluster_mix, seed_rehearsal


@pytest.fixture
def seeded():
    init_db(drop=True)
    info = seed_rehearsal()
    with TestClient(app) as c:
        yield c, info


def login(c, email, passphrase):
    r = c.post("/api/auth/login", json={"email": email, "password": passphrase})
    assert r.status_code == 200, r.text
    return r.json()


def test_rehearsal_logins_and_pickup(seeded):
    c, info = seeded
    text = (DATA_DIR / "rehearsal-logins.txt").read_text()
    assert info["passphrase"] in text and all(e.endswith("@example.org") for e in info["logins"])
    buyer = login(c, "buyer@example.org", info["passphrase"])
    assert buyer["approved"] and buyer["business"].startswith("Woven sack unit H-07")
    r = c.post("/api/requests", json={"user_id": buyer["user_id"], "marking": "6205-2RS1 C3", "qty": 2,
                                      "urgency": "line_down", "hourly_rate": 20000, "baseline_hours": 24,
                                      "budget_min": 60}).json()
    assert c.post(f"/api/requests/{r['id']}/confirm", json={}).status_code == 200
    assert c.get(f"/api/requests/{r['id']}").json()["asked"] >= 1
    c.post("/api/auth/logout")
    dealer = login(c, "dealer@example.org", info["passphrase"])
    alerts = c.get("/api/inbox", params={"user_id": dealer["user_id"]}).json()["alerts"]
    assert [a["part"] for a in alerts] == ["6205-2RS1 C3"]


def test_rehearsal_refuses_second_run_and_uses_real_mix(seeded):
    with pytest.raises(SystemExit):
        seed_rehearsal()
    mix = cluster_mix()
    assert sum(mix["Hingna MIDC"].values()) > sum(mix["Butibori MIDC"].values()) > 0


def test_rehearsal_phone_numbers_cannot_reach_anyone(seeded):
    from jodgati.core.models import Member, SessionLocal

    with SessionLocal() as s:
        phones = [m.phone for m in s.query(Member)]
    assert phones and all(re.fullmatch(r"\+910000\d{6}", p) for p in phones)
