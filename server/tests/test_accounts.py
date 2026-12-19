"""Public application tests with real sessions and isolated storage."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from jodgati.api.main import app
from jodgati.core.areas import AREAS
from jodgati.core.models import Account, Event, LoginSession, SessionLocal, init_db
from jodgati.manage import reviewer

PASSWORD = "a strong test password 2026"
PART = "6205-2RS1 C3"
PICKUP = {"pickup": "Gate 2, Plot 12", "phone": "9876543210", "prep_min": 10, "always_open": True}


@pytest.fixture
def client():
    init_db(drop=True)
    with TestClient(app) as c:
        yield c


def credentials(name="owner"):
    return {"email": name + "@example.org", "password": PASSWORD}


def registration(name="owner"):
    return dict(credentials(name), name=name.title(), business=name + " industries",
                area="Hingna MIDC", business_type="factory")


def register(c, name="owner"):
    response = c.post("/api/auth/register", json=registration(name))
    assert response.status_code == 201, response.text
    return response.json()


def test_private_by_default_and_validation(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("LOCAL_PRESENTER", "1")
    assert client.get("/api/health").json() == {"ok": True}
    assert "Hingna MIDC" in client.get("/api/auth/areas").json()
    for path in ("auth/me", "admin/clock", "network", "stock", "requests"):
        assert client.get("/api/" + path).status_code == 401
    for body in [dict(password="short"), dict(roles=["admin"]), dict(area="Invalid"),
                 dict(name="    "), dict(email="a@.com"), dict(business_type="association")]:
        response = client.post("/api/auth/register", json={**registration(), **body})
        assert response.status_code == 422 and PASSWORD not in response.text
    assert client.post("/api/auth/register", json=registration(),
                       headers={"Origin": "https://other.invalid"}).status_code == 403
    assert client.get("/api/health", headers={"host": "other.invalid"}).status_code == 403


def test_registration_login_logout_expiration(client):
    result = register(client)
    actor = result["actor"]
    assert actor["roles"] == ["requester", "holder"] and not actor["approved"]
    assert client.get("/api/auth/me").json() == actor
    assert client.get("/api/requests").json() == []
    cookie = client.cookies["jodgati_session"]
    with SessionLocal() as s:
        account = s.get(Account, actor["user_id"])
        assert PASSWORD not in account.password_hash and result["recovery"] != account.recovery_hash
        assert s.scalar(select(LoginSession)).token_hash != cookie
    duplicate = dict(registration(), email="  OWNER@EXAMPLE.ORG  ")
    assert client.post("/api/auth/register", json=duplicate).status_code == 409
    assert client.post("/api/auth/logout").is_success
    client.cookies.set("jodgati_session", cookie)
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.clear()
    auth = credentials()
    assert client.post("/api/auth/login", json=dict(auth, password="wrong")).status_code == 401
    login = client.post("/api/auth/login", json=auth)
    assert login.json() == actor and "HttpOnly" in login.headers["set-cookie"]
    assert "no-store" in login.headers["cache-control"]
    with SessionLocal.begin() as s:
        s.scalar(select(LoginSession)).expires_at = dt.datetime(2000, 1, 1)
    assert client.get("/api/auth/me").status_code == 401


def test_recovery_and_password_change_revoke_sessions(client):
    result = register(client)
    other = TestClient(app)
    assert other.post("/api/auth/login", json=credentials()).is_success
    update = {"current": PASSWORD, "password": "new account passphrase"}
    changed = client.post("/api/auth/password", json=update).json()
    assert other.get("/api/auth/me").status_code == 401
    recover = dict(credentials(), recovery=result["recovery"])
    assert other.post("/api/auth/recover", json=recover).status_code == 400
    recover["recovery"] = changed["recovery"]
    assert other.post("/api/auth/recover", json=recover).is_success
    assert other.post("/api/auth/recover", json=recover).status_code == 400
    assert client.get("/api/auth/me").status_code == 401
    assert other.get("/api/auth/me").json() == result["actor"]


def test_secure_and_limited(client, monkeypatch):
    monkeypatch.setenv("APP_ORIGIN", "https://testserver")
    response = client.post("/api/auth/register", json=registration())
    assert "Secure" in response.headers["set-cookie"]
    for i in range(9):
        r = client.post("/api/auth/recover", json=dict(credentials(), recovery="invalid"))
        assert r.status_code == (400 if i < 8 else 429)


@pytest.mark.parametrize("stock, wanted", [
    (PART, PART), ("Nut M8", "M8 nut"), ("Hex bolt M10 x 40 mm 8.8", "M10×40 hex bolt 8.8"),
    ("OEM Siemens 3RT2016-1BB41", "OEM SIEMENS 3RT2016-1BB41"),
    ("B-42", "B42"), ("35x52x7 TC", "TC 35*52*7"), ("08B-1", "08B-1"),
])
def test_account_isolation_and_reservation(client, stock, wanted):
    buyer = client
    register(buyer, "buyer")
    seller = TestClient(app)
    register(seller, "seller")
    assert seller.post("/api/account/pickup", json=PICKUP).is_success
    assert seller.post("/api/stock", json={"qty": 4, "marking": stock}).is_success
    assert seller.post("/api/stock", json={"qty": 5, "marking": "6205"}).status_code == 422
    mismatch = {"qty": 3, "family": "NUT", "marking": "Bolt M8x40"}
    assert seller.post("/api/stock", json=mismatch).status_code == 422
    assert buyer.post("/api/requests", json=dict(mismatch, user_id=1)).status_code == 422
    line = seller.get("/api/stock?member_id=2").json()["lines"][0]
    imp = seller.post("/api/stock/import", data={"member_id": 2},
                      files={"file": ("a.csv", b"Part,Qty\n6205,2")}).json()
    assert buyer.get("/api/stock?member_id=2").status_code == 403
    assert buyer.patch(f"/api/stock/{line['id']}", json={"qty": 0}).status_code == 403
    assert buyer.post(f"/api/stock/import/{imp['id']}/commit").status_code == 403
    assert buyer.get("/api/inbox?user_id=2").status_code == 403
    assert buyer.get("/api/approvals").status_code == 403
    assert buyer.post("/api/members/2/vouch", json=PICKUP).status_code == 403
    assert all(x["count"] == 0 for x in buyer.get("/api/network").json()["areas"])
    reviewer("buyer@example.org", True)
    assert buyer.get("/api/auth/me").status_code == 401
    assert buyer.post("/api/auth/login", json=credentials("buyer")).is_success
    for endpoint in ["admin/seed", "admin/clock", "auth/demo", "sim/2/send"]:
        assert buyer.post("/api/" + endpoint).status_code == 403
    assert buyer.post("/api/members/1/vouch", json=PICKUP).status_code == 403
    pending = buyer.get("/api/approvals").json()
    assert len(pending) == 1 and pending[0]["id"] == 2
    assert buyer.post("/api/members/2/vouch", json=PICKUP).is_success
    areas = buyer.get("/api/network")
    assert sum(x["count"] for x in areas.json()["areas"]) == 1 and PICKUP["phone"] not in areas.text
    assert buyer.get("/api/stock?member_id=2").status_code == 403
    url = "/api/requests"
    payload = {"user_id": 1, "marking": wanted, "qty": 2}
    assert seller.post(url, json=payload).status_code == 403
    url += "/" + str(buyer.post(url, json=payload).json()["id"])
    assert seller.get(url).status_code == 403
    assert buyer.post(url + "/confirm").is_success
    inbox = seller.get("/api/inbox?user_id=2").json()
    alert = inbox["alerts"][0]
    assert alert["emergency"] and alert["can_share"] and alert["deadline"]
    bid = alert["id"]
    kind = "share" if wanted == "M8 nut" else "have"
    assert seller.post(f"/api/broadcasts/{bid}/reply", json={"user_id": 2, "kind": kind}).is_success
    assert buyer.get(url).json()["offers"]["confirmed"][0]["type"] == ("share" if kind == "share" else "sell")
    assert PICKUP["phone"] not in buyer.get(url).text
    hold = buyer.post(url + "/accept", json={"offer_id": bid}).json()
    assert buyer.get(url).json()["deal"]["phone"] == PICKUP["phone"]
    if kind == "share":
        assert buyer.get(url).json()["deal"]["type"] == "share"
        assert seller.get("/api/inbox?user_id=2").json()["holds"][0]["type"] == "share"
    assert seller.post("/api/account/pickup", json=dict(PICKUP, pickup="New gate")).status_code == 409
    assert "code" not in seller.get("/api/inbox?user_id=2").text
    path = f"/api/deals/{hold['deal_id']}/"
    assert seller.post(path + "picked", json={"user_id": 2, "code": hold["code"]}).is_success
    assert seller.get("/api/stock?member_id=2").json()["lines"][0]["qty"] == 2
    for action in ("delivered", "restarted"):
        assert buyer.post(path + action, json={"user_id": 1}).is_success
    assert buyer.get(url).json()["status"] == "CLOSED"
    assert not seller.post("/api/account/pickup", json=dict(PICKUP, pickup="New gate")).json()["approved"]


def test_emergency_rechecks_factory_surplus_after_approval(client):
    register(client, "plant")
    other = TestClient(app)
    register(other, "neighbor")
    other.post("/api/account/pickup", json=PICKUP).raise_for_status()
    other.post("/api/stock", json={"marking": "Nut M8", "qty": 4}).raise_for_status()
    line = other.get("/api/stock?member_id=2").json()["lines"][0]
    path = f"/api/stock/{line['id']}"
    other.patch(path, json={"minimum_keep": 3}).raise_for_status()
    reviewer("plant@example.org", True)
    client.post("/api/auth/login", json=credentials("plant")).raise_for_status()
    body = {"user_id": 1, "marking": "Nut M8", "qty": 2, "urgency": "line_down"}
    rid = client.post("/api/requests", json=body).json()["id"]
    url = f"/api/requests/{rid}"
    client.post(url + "/confirm").raise_for_status()
    client.post("/api/members/2/vouch", json=PICKUP).raise_for_status()
    inbox = "/api/inbox?user_id=2"
    assert other.get(inbox).json()["alerts"] == []
    for keep in (2, 1):
        other.patch(path, json={"minimum_keep": keep}).raise_for_status()
    assert len(other.get(inbox).json()["alerts"]) == 1
    assert client.get(url).json()["asked"] == 1
    client.post(url + "/cancel", json={"user_id": 1, "kind": "cancel"}).raise_for_status()
    assert not other.get(inbox).json()["alerts"]
    rid = client.post("/api/requests", json=dict(body, urgency="planned")).json()["id"]
    client.post(f"/api/requests/{rid}/confirm").raise_for_status()
    alert = other.get(inbox).json()["alerts"][0]
    assert not alert["can_share"] and not alert["emergency"]
    reply = f"/api/broadcasts/{alert['id']}/reply"
    assert other.post(reply, json={"user_id": 2, "kind": "share"}).status_code == 400


def test_network_map_is_static_and_shows_area_centres_only(client):
    actor = register(client)["actor"]
    data = client.get("/api/network").json()
    assert data["home"] == "Hingna MIDC" and data["map"]["src"] == "/nagpur-map.png"
    assert "OpenStreetMap" in data["map"]["credit"] and actor["email"] not in str(data)
    by = {a["area"]: a for a in data["areas"]}
    assert (by["Hingna MIDC"]["lat"], by["Hingna MIDC"]["lon"]) == AREAS["Hingna MIDC"]
    assert all(0 < a["x"] < 100 and 0 < a["y"] < 100 for a in data["areas"])
    assert by["Hingna MIDC"]["y"] < by["Butibori MIDC"]["y"]  # Butibori is south of Hingna
    assert by["Hingna MIDC"]["x"] < by["MIHAN"]["x"]  # MIHAN is east, by the airport
    assert client.get("/api/network/map").status_code == 403  # no map proxy any more


def test_sessions_and_empty_inventory_survive_restart(client):
    actor = register(client)["actor"]
    cookie = client.cookies["jodgati_session"]
    with TestClient(app) as restarted:
        restarted.cookies.set("jodgati_session", cookie)
        assert restarted.get("/api/auth/me").json() == actor
        assert restarted.get("/api/stock?member_id=1").json()["lines"] == []
        assert restarted.get("/api/requests").json() == []


def test_capture_app_signs_in_with_a_bearer_token_and_uploads_photos(client):
    from pathlib import Path
    demo = Path(__file__).resolve().parents[2] / "demo"
    photo, page = (demo / "demo-markings.jpg").read_bytes(), (demo / "register.png").read_bytes()
    routes = ("identify/markings", "identify/measure", "stock/register-photo")
    for route in routes:  # no session: the 401 the phone used to get
        assert client.post("/api/" + route, files={"file": ("p.jpg", photo)}).status_code == 401
    other = register(client, "other")["actor"]
    client.cookies.clear()
    actor = register(client)["actor"]
    assert "token" not in client.post("/api/auth/login", json=credentials()).json()
    login = client.post("/api/auth/login", json=dict(credentials(), app=True)).json()
    client.cookies.clear()  # the phone has no cookie jar, only the token
    bearer = {"Authorization": "Bearer " + login.pop("token")}
    assert login == actor and client.get("/api/auth/me", headers=bearer).json() == actor
    read = client.post("/api/identify/markings", headers=bearer, data={"user_id": actor["user_id"]},
                       files={"file": ("p.jpg", photo)})
    assert read.json()["text"] == "6205-2RS1/C3"
    # the factory asks nearby straight from the read, as the phone's Ask nearby button does
    req = client.post("/api/requests", headers=bearer, json={"user_id": actor["user_id"], "marking": read.json()["text"],
                                                             "qty": 2, "urgency": "line_down"})
    assert req.is_success, req.text
    assert client.post(f"/api/requests/{req.json()['id']}/confirm", headers=bearer).is_success
    assert client.post("/api/requests", headers=bearer, json={"user_id": other["user_id"], "marking": "6205-2RS1 C3"}).status_code == 403
    assert client.post("/api/identify/markings", headers=bearer, data={"user_id": other["user_id"]},
                       files={"file": ("p.jpg", photo)}).status_code == 403
    assert client.post("/api/stock/register-photo", headers=bearer, data={"member_id": other["member_id"]},
                       files={"file": ("r.png", page)}).status_code == 403
    preview = client.post("/api/stock/register-photo", headers=bearer, files={"file": ("r.png", page)}).json()
    assert preview["n_ok"] == 1
    assert client.post(f"/api/stock/import/{preview['id']}/commit", headers=bearer).is_success
    lines = client.get(f"/api/stock?member_id={actor['member_id']}", headers=bearer).json()["lines"]
    assert [ln["qty"] for ln in lines] == [10]
    for _ in range(30):
        assert client.post("/api/identify/measure", headers=bearer, files={"file": ("m.jpg", b"x")}).is_success
    assert client.post("/api/identify/measure", headers=bearer, files={"file": ("m.jpg", b"x")}).status_code == 429
    assert client.post("/api/auth/logout", headers=bearer).is_success
    assert client.get("/api/auth/me", headers=bearer).status_code == 401


def test_only_sole_reviewer_can_confirm_own_factory(client):
    register(client)
    client.post("/api/account/pickup", json=PICKUP).raise_for_status()
    url = "/api/members/1/vouch"
    body = dict(PICKUP, self_approve=True)
    assert client.post(url, json=body).status_code == 403
    reviewer("owner@example.org", True)
    client.post("/api/auth/login", json=credentials()).raise_for_status()
    assert client.get("/api/approvals").json()[0]["own"]
    assert client.post(url, json=PICKUP).status_code == 403
    assert client.post(url, json=dict(body, pickup="Old address")).status_code == 409
    register(TestClient(app), "second")
    reviewer("second@example.org", True)
    assert client.get("/api/approvals").json() == []
    assert client.post(url, json=body).status_code == 403
    reviewer("second@example.org", False)
    for _ in range(2):
        client.post(url, json=body).raise_for_status()
    assert client.get("/api/auth/me").json()["approved"]
    with SessionLocal() as s:
        event = s.scalars(select(Event).filter_by(type="VOUCHED")).one()
        assert event.payload == {"reviewer": 1, "self_approved": True}
