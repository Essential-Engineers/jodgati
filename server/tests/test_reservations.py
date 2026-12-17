import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from jodgati.api.main import app
from jodgati.core import clock, flow, reservations
from jodgati.core.models import Deal, Request, SessionLocal, Stock, User
from jodgati.ident.evidence import assess

PART = "6205-2RS1 C3"


@pytest.fixture()
def client(legacy_client_access):
    with TestClient(app) as c:
        assert c.post("/api/admin/seed").is_success
        yield c


def create(c, budget=60, qty=2):
    result = c.post("/api/requests", json={"user_id": 1, "marking": PART, "qty": qty,
                                         "budget_min": budget, "baseline_hours": 12})
    assert result.is_success, result.text
    url = "/api/requests/" + str(result.json()["id"])
    deadline = c.post(url + "/confirm").json()["deadline"]
    assert c.post(url + "/confirm").json()["deadline"] == deadline
    return url


def respond(c, who=4):
    a = c.get(f"/api/inbox?user_id={who}").json()["alerts"][0]
    reply = c.post(f"/api/broadcasts/{a['id']}/reply", json={"user_id": who, "kind": "have"})
    assert reply.is_success
    return a["id"]


def book(c):
    url = create(c)
    offer = respond(c)
    result = c.post(url + "/accept", json={"offer_id": offer})
    assert result.is_success, result.text
    return url, "/api/deals/" + str(result.json()["deal_id"]), result.json()["code"]


def stock(c):
    rows = c.get("/api/stock?member_id=13&q=6205").json()["lines"]
    return rows[0]["qty"], rows[0]["reserved_qty"]


def advance(c, n):
    assert c.post("/api/admin/clock", json={"advance_min": n}).is_success


def test_evidence_and_deadline():
    for raw in ("6205", "6205-2RS1 C3 XYZ", "6205DDUCM", "6205LLU C3"):
        assert assess(PART, raw)[0] == "NEEDS_VERIFICATION"
    for raw in ("6205-2RS1 CN", "6299", "6905"):
        assert assess(PART, raw)[0] == "NONE"
    assert assess(PART, "6205 ZZ C3")[0] == "CLOSE"
    now = dt.datetime(2026, 12, 17, 10, 15)
    due = now + dt.timedelta(minutes=15)
    assert reservations.estimate(now, due, 25, 0)[1]["late_min"] == 10
    assert not reservations.estimate(now, due, 15, 0)[1]["late"]
    for km, prep, approval, eta in [(2, 15, 60, 82.8), (5, 5, 0, 24.5), (8, 9, 0, 40.2)]:
        assert reservations.estimate(now, due, prep, km, approval)[1]["eta"] == eta


def test_handoff(client):
    c = client
    c.post("/api/admin/clock", json={"speed": 0})
    before = c.get("/api/dashboard/metrics").json()
    url, deal, code = book(c)
    assert stock(c) == (10, 2)
    assert code not in c.get(url).text
    assert c.post(deal + "/delivered", json={"user_id": 1}).status_code == 409
    assert c.post(deal + "/picked", json={"user_id": 1, "code": code}).status_code == 409
    assert c.post(deal + "/picked", json={"user_id": 4, "code": code}).is_success
    assert c.post(deal + "/picked", json={"user_id": 4, "code": code}).status_code == 409
    assert stock(c) == (8, 0)
    advance(c, 45)
    assert c.post(deal + "/delivered", json={"user_id": 1}).is_success
    advance(c, 15)
    assert c.post(deal + "/restarted", json={"user_id": 1}).is_success
    advance(c, 180)
    assert c.get(url).json()["rs_saved"] == 220000
    assert c.get("/api/dashboard/metrics").json()["requests"] == before["requests"] + 1


def test_failed_attempts_and_regeneration(client, monkeypatch):
    c = client
    url, deal, code = book(c)
    bad = str((int(code) + 1) % 1000000).zfill(6)
    for attempt in [bad] * 5 + [code]:
        assert c.post(deal + "/picked", json={"user_id": 4, "code": attempt}).status_code == 409
    real = reservations.real_now()
    assert c.post(deal + "/regenerate", json={"user_id": 1}).status_code == 409
    monkeypatch.setattr(reservations, "real_now", lambda: real + dt.timedelta(minutes=1))
    new = c.post(deal + "/regenerate", json={"user_id": 1}).json()["code"]
    assert new != code
    assert c.post(deal + "/picked", json={"user_id": 4, "code": code}).status_code == 409
    monkeypatch.setattr(reservations, "real_now", lambda: real + dt.timedelta(minutes=20))
    assert c.post(deal + "/picked", json={"user_id": 4, "code": new}).status_code == 409
    advance(c, 120)
    advance(c, 30)
    assert c.get(url).json()["status"] == "EXPIRED" and stock(c) == (10, 0)


def test_deadline_and_pending(client):
    c = client
    url = create(c, 30)
    respond(c, 2)
    pending = c.get(url + "/offers").json()["pending"][0]
    assert pending["name"] is None
    assert c.post(url + "/accept", json={"offer_id": pending["id"]}).status_code == 409
    bid = respond(c)
    assert not c.get(url + "/offers").json()["confirmed"][0]["late"]
    advance(c, 31)
    assert c.post(url + "/accept", json={"offer_id": bid}).status_code == 409
    assert c.post(url + "/accept", json={"offer_id": bid, "acknowledge": True}).is_success
    assert c.post(url + "/cancel", json={"user_id": 1, "kind": "cancel"}).is_success
    assert stock(c) == (10, 0)


def test_wave_jump(client):
    c = client
    url = create(c, 10)
    advance(c, 20)
    advance(c, 10)
    r = c.get(url).json()
    assert [e["type"] for e in r["timeline"]][-4:] == ["WAVE_1", "WAVE_2", "WAVE_3", "UNFILLED"]
    assert len({b["member_id"] for b in r["broadcasts"]}) == len(r["broadcasts"])
    assert c.post("/api/admin/clock", json={"advance_min": -1}).status_code == 422
    for n in (0, -1, 1.5):
        assert c.post("/api/requests", json={"user_id": 1, "marking": PART, "qty": n}).status_code == 422


def test_samples(client):
    c = client
    for name in ("stock.csv", "stock.xlsx", "register.png"):
        data = c.get("/api/sample/" + name)
        assert data.is_success
        route = "register-photo" if name.endswith("png") else "import"
        preview = c.post("/api/stock/" + route, data={"member_id": 13}, files={"file": (name, data.content)})
        assert preview.json()["n_ok"] == 1
        commit = f"/api/stock/import/{preview.json()['id']}/commit"
        assert c.post(commit).is_success
        assert c.post(commit).status_code == 409
        assert stock(c) == (10, 0)
    preview = c.post("/api/stock/import", data={"member_id": 13}, files={"file": ("s.csv", b"Part,Qty\n6205-2RS1 C3,10")})
    book(c)
    assert c.post(f"/api/stock/import/{preview.json()['id']}/commit").status_code == 409
    assert stock(c) == (10, 2)
    photo = c.get("/api/sample/markings.jpg")
    assert c.post("/api/identify/markings", files={"file": ("photo.jpg", photo.content)}).json()["text"] == "6205-2RS1/C3"
    assert c.post("/api/identify/markings", files={"file": ("none.jpg", b"x")}).json()["text"] is None


def test_last_unit_race(client):
    with SessionLocal() as s:
        line = s.scalar(select(Stock).filter_by(member_id=13, spec_id="BRG-DGBB:25x52x15:clr=C3:seal=contact2"))
        line.qty = 1
        s.commit()
    bids = []
    for _ in range(2):
        create(client, qty=1)
        bids.append(respond(client))
    gate = Barrier(2)

    def accept(bid):
        with SessionLocal() as s:
            deal = s.scalar(select(Deal).filter_by(broadcast_id=bid))
            user = s.get(User, 1)
            gate.wait(timeout=5)
            try:
                flow.respond_offer(s, deal.id, user, True)
                s.commit()
                return True
            except flow.FlowError:
                s.rollback()
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(accept, bids)) == [False, True]
    assert stock(client) == (1, 1)
    with SessionLocal() as s:
        assert len(s.scalars(select(Request).filter_by(status="ACCEPTED")).all()) == 1


def test_two_offers_and_pickup_race(client):
    url = create(client)
    respond(client)
    advance(client, 10)
    with SessionLocal() as s:
        holder = s.scalar(select(User).filter_by(member_id=8))
        respond(client, holder.id)
    offers = client.get(url + "/offers").json()["confirmed"]
    assert len(offers) == 2
    gate = Barrier(2)

    def accept(offer):
        with SessionLocal() as s:
            deal = s.scalar(select(Deal).filter_by(broadcast_id=offer["id"]))
            user = s.get(User, 1)
            gate.wait(timeout=5)
            codes = []
            try:
                flow.respond_offer(s, deal.id, user, True, True, codes)
                s.commit()
                return deal.id, codes[0]
            except flow.FlowError:
                s.rollback()
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        won = [v for v in pool.map(accept, offers) if v]
    assert len(won) == 1
    deal_id, code = won[0]
    gate = Barrier(2)

    def finish(pickup):
        with SessionLocal() as s:
            deal = s.get(Deal, deal_id)
            req = s.get(Request, deal.request_id)
            operator = s.get(User, deal.holder_user_id if pickup else 1)
            gate.wait(timeout=5)
            try:
                if pickup:
                    if flow.handoff(s, deal.id, operator, "picked", code) != "picked":
                        return False
                else:
                    flow.cancel_request(s, req, operator)
                s.commit()
                return True
            except flow.FlowError:
                s.rollback()
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        picked, cancelled = pool.map(finish, (True, False))
    assert picked != cancelled
    with SessionLocal() as s:
        deal = s.get(Deal, deal_id)
        assert deal.status == ("PICKED" if picked else "CANCELLED")
        line = s.scalar(select(Stock).filter_by(member_id=deal.holder_member_id, spec_id=deal.offered_spec_id))
        assert line.reserved_qty == 0
        assert line.qty == (10 if deal.holder_member_id == 13 else 3) - (2 if picked else 0)


def test_jump_and_reseed_cannot_reset_limits(client):
    for _ in range(3):
        create(client)
    advance(client, 1440)
    client.post("/api/admin/seed")
    draft = client.post("/api/requests", json={"user_id": 1, "marking": PART}).json()
    assert client.post(f"/api/requests/{draft['id']}/confirm").status_code == 409


def test_six_near_and_one_far(client):
    from jodgati.core.models import Broadcast, Member

    with SessionLocal() as s:
        origin = s.get(Member, 1)
        spec = "BRG-DGBB:25x52x15:clr=C3:seal=contact2"
        for mid in (3, 4, 5, 6, 8):
            m = s.get(Member, mid)
            m.lat, m.lon = origin.lat + (16 if mid == 8 else mid) / 111, origin.lon
            s.add(Stock(member_id=mid, family="BRG-DGBB", raw_texts=[PART], spec_id=spec, qty=2,
                        source="seed", last_confirmed_at=clock.now(), created_at=clock.now()))
        s.get(Member, 9).status = "pending"
        s.commit()
    rid = int(create(client).split("/")[-1])
    advance(client, 10)
    with SessionLocal() as s:
        rows = s.scalars(select(Broadcast).filter_by(request_id=rid)).all()
        assert len([r for r in rows if r.wave == 1]) == 5
        assert len([r for r in rows if r.wave == 2]) == 2
        assert len({r.member_id for r in rows}) == 7
        assert any(r.member_id == 8 and r.wave == 2 for r in rows)
