"""Public application tests with real sessions and isolated storage."""
import datetime as dt

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from jodgati.api import network
from jodgati.api.main import app
from jodgati.core.areas import AREAS
from jodgati.core.models import Account, LoginSession, SessionLocal, init_db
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
    for path in ("auth/me", "admin/clock", "network", "network/map", "stock", "requests"):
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


def test_account_isolation_and_reservation(client):
    buyer = client
    register(buyer, "buyer")
    seller = TestClient(app)
    register(seller, "seller")
    assert seller.post("/api/account/pickup", json=PICKUP).is_success
    assert seller.post("/api/stock", json={"qty": 4, "marking": PART}).is_success
    assert seller.post("/api/stock", json={"qty": 5, "marking": "6205"}).status_code == 422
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
    payload = {"user_id": 1, "marking": PART, "qty": 2}
    assert seller.post(url, json=payload).status_code == 403
    url += "/" + str(buyer.post(url, json=payload).json()["id"])
    assert seller.get(url).status_code == 403
    assert buyer.post(url + "/confirm").is_success
    inbox = seller.get("/api/inbox?user_id=2").json()
    bid = inbox["alerts"][0]["id"]
    assert seller.post(f"/api/broadcasts/{bid}/reply", json={"user_id": 2, "kind": "have"}).is_success
    assert PICKUP["phone"] not in buyer.get(url).text
    hold = buyer.post(url + "/accept", json={"offer_id": bid}).json()
    assert buyer.get(url).json()["deal"]["phone"] == PICKUP["phone"]
    assert seller.post("/api/account/pickup", json=dict(PICKUP, pickup="New gate")).status_code == 409
    assert "code" not in seller.get("/api/inbox?user_id=2").text
    path = f"/api/deals/{hold['deal_id']}/"
    assert seller.post(path + "picked", json={"user_id": 2, "code": hold["code"]}).is_success
    assert seller.get("/api/stock?member_id=2").json()["lines"][0]["qty"] == 2
    for action in ("delivered", "restarted"):
        assert buyer.post(path + action, json={"user_id": 1}).is_success
    assert buyer.get(url).json()["status"] == "CLOSED"
    assert not seller.post("/api/account/pickup", json=dict(PICKUP, pickup="New gate")).json()["approved"]


def test_private_google_map_and_fallback(client, monkeypatch):
    actor = register(client)["actor"]
    assert client.get("/api/network/map").status_code == 503
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "unit-test-secret")
    png = b"\x89PNG\r\n\x1a\nexample"

    def fake_get(self, url, params):
        assert url == "https://maps.googleapis.com/maps/api/staticmap"
        assert dict(params)["key"] == "unit-test-secret"
        assert actor["email"] not in str(params)
        lat, lon = AREAS["Hingna MIDC"]
        assert ("markers", f"color:blue|{lat},{lon}") in params
        return httpx.Response(200, content=png, headers={"content-type": "image/png"})

    class MapsClient(httpx.Client):
        get = fake_get

    monkeypatch.setattr(network.httpx, "Client", MapsClient)
    result = client.get("/api/network/map")
    assert result.content == png and "no-store" in result.headers["cache-control"]
    monkeypatch.setattr(network, "fetch_map", lambda p: httpx.Response(403, text="unit-test-secret"))
    result = client.get("/api/network/map")
    assert result.status_code == 503 and "unit-test-secret" not in result.text


def test_sessions_and_empty_inventory_survive_restart(client):
    actor = register(client)["actor"]
    cookie = client.cookies["jodgati_session"]
    with TestClient(app) as restarted:
        restarted.cookies.set("jodgati_session", cookie)
        assert restarted.get("/api/auth/me").json() == actor
        assert restarted.get("/api/stock?member_id=1").json()["lines"] == []
        assert restarted.get("/api/requests").json() == []
