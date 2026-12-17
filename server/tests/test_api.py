"""API smoke test through FastAPI's TestClient."""

from fastapi.testclient import TestClient

from jodgati.api.main import app


def test_api_smoke(legacy_client_access):
    with TestClient(app) as c:
        seeded = c.post("/api/admin/seed").json()
        req_u = seeded["personas"]["requester"]
        assert c.get("/api/health").json()["ok"]
        r = c.post("/api/identify/text", json={"text": "6205 2rs c3", "lang": "hi"}).json()
        assert r["ok"] and "बेयरिंग" in r["candidates"][0]["label"]
        c.post(f"/api/sim/{req_u}/send", json={"text": "6205-2RS1 C3 x2 urgent"})
        msgs = c.get(f"/api/sim/{req_u}/messages").json()["items"]
        assert msgs[-1]["key"] == "need.confirm"
        c.post(f"/api/sim/{req_u}/send", json={"data": "cf:yes"})
        reqs = c.get(f"/api/requests?user_id={req_u}").json()
        assert reqs[0]["status"] == "BROADCASTING" and reqs[0]["asked"] == 2
        detail = c.get(f"/api/requests/{reqs[0]['id']}").json()
        assert detail["broadcasts"][0]["tier"] == "EXACT" and "ranking" not in detail
        c.post("/api/admin/clock", json={"advance_min": 11})
        assert c.get(f"/api/requests/{reqs[0]['id']}").json()["wave"] == 2
        m = c.get("/api/dashboard/metrics").json()
        assert m["requests"] >= 20 and m["rs_saved"] > 0
        # Dashboard series: 8 weeks oldest first, summing to the requests that fall in that window,
        # and area-level counts only (no business names or positions).
        assert len(m["weekly"]) == 8 and m["weekly"] == sorted(m["weekly"], key=lambda w: w["week"])
        assert 0 < sum(w["filled"] + w["unfilled"] + w["open"] for w in m["weekly"]) <= m["requests"]
        assert {a["area"] for a in m["areas"]} >= {"Hingna MIDC", "Butibori MIDC"}
        assert all(set(a) == {"area", "x", "y", "members", "suppliers", "requests"} for a in m["areas"])
        assert sum(a["members"] for a in m["areas"]) == sum(m["members_by_type"].values())
        assert m["median_to_part_min"] and m["map"]["src"] == "/nagpur-map.png"
        assert len(c.get("/api/dashboard/unmet").json()) == 5
        files = {"file": ("s.csv", b"Item,Qty\n6204 ZZ,5\nfoo,1\n", "text/csv")}
        imp = c.post("/api/stock/import", data={"member_id": "1"}, files=files).json()
        assert imp["n_ok"] == 1 and imp["n_review"] == 1
        assert c.post(f"/api/stock/import/{imp['id']}/commit").json() == {"saved": 1, "review": 1}
        st = c.get("/api/stock?member_id=1").json()
        assert any(x["spec_id"].startswith("BRG-DGBB:20x47x14") for x in st["lines"]) and st["review"]
