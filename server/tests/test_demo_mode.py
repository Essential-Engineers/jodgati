"""The local three-phone demo switch (JODGATI_DEMO=1). Mode is read at import, so use subprocesses."""

import os
import subprocess
import sys
import textwrap

SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(code: str, **env):
    base = {k: v for k, v in os.environ.items()
            if k not in ("JODGATI_TEST_DATABASE", "DATABASE_URL", "JODGATI_DATA", "APP_ORIGIN")}
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], check=False, cwd=SERVER, capture_output=True,
                          text=True, env={**base, "JODGATI_DEMO": "1", "JODGATI_FIXTURES_ONLY": "1", **env}, timeout=60)


def test_demo_refuses_the_accounts_folder_and_public_hosts(tmp_path):
    r = _run("import jodgati.api.main", JODGATI_DATA=str(tmp_path),
             DATABASE_URL=f"sqlite:///{tmp_path}/jodgati-accounts.db")
    assert r.returncode and "run-demo.sh" in r.stderr
    r = _run("import jodgati.api.main", JODGATI_DATA=str(tmp_path), APP_ORIGIN="https://example.org",
             DATABASE_URL=f"sqlite:///{tmp_path}/jodgati-sim.db")
    assert r.returncode and "run-demo.sh" in r.stderr


def test_demo_seeds_personas_and_runs_the_chat_without_logins(tmp_path):
    r = _run("""
        from fastapi.testclient import TestClient
        from jodgati.api.main import app
        with TestClient(app) as c:
            assert c.get("/api/health").json() == {"ok": True, "demo": True}
            ps = c.get("/api/sim/personas").json()
            buyer = next(p["id"] for p in ps if "H-07" in p["name"])
            assert c.post(f"/api/sim/{buyer}/send", json={"text": "6205-2RS1 C3 x2 urgent"}).status_code == 200
            out = c.get(f"/api/sim/{buyer}/messages").json()["items"][-1]
            assert "6205-2RS C3" in out["text"], out
        from sqlalchemy import select
        from jodgati.core.models import Member, SessionLocal
        with SessionLocal() as s:  # synthetic numbers that cannot reach anyone
            assert all(p.startswith("+91 00000") for p in s.scalars(select(Member.phone)) if p)
        print("ok")
    """, JODGATI_DATA=str(tmp_path), DATABASE_URL=f"sqlite:///{tmp_path}/jodgati-sim.db")
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), r.stderr[-2000:]
