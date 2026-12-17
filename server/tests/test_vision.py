"""Vision through fixtures (ID-10, ST-2, AD-4). Runs with networking off."""

from pathlib import Path

from sqlalchemy import select

from yantrasetu.convo.engine import handle
from yantrasetu.core.models import Outbox, SessionLocal, User
from yantrasetu.seed import seed
from yantrasetu.vision import markings, register

DEMO = Path(__file__).resolve().parents[2] / "demo"


def test_markings_fixture_goes_through_canonical_check():
    text, r = markings.read_markings(None, str(DEMO / "demo-markings.jpg"), None)
    assert text == "6205-2RS1/C3"
    assert r.candidates[0].spec_id == "BRG-DGBB:25x52x15:clr=C3:seal=contact2"


def test_unknown_photo_without_fixture_is_unreadable(tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(b"not really an image")
    assert markings.read_markings(None, str(p), None) is None


def test_register_rows_review_and_merge():
    info = seed()
    s = SessionLocal()
    rows = register.extract_rows(s, str(DEMO / "demo-register.jpg"))
    ok = {r["spec_id"]: r for r in rows if r["status"] == "ok"}
    review = {r["raw"]: r["reason"] for r in rows if r["status"] != "ok"}
    assert ok["BRG-DGBB:30x62x16:clr=CN:seal=shield2"]["qty"] == 6  # 6206 ZZ x4 + brg 6206-zz skf x2
    assert "Grease 1 kg" in review and review["6204 zz"] == "unit_set"
    assert "CHAIN:ISO08B:strands=1" in ok
    s.close()


def test_photo_in_chat_asks_for_confirmation():
    info = seed()
    s = SessionLocal()
    u = s.get(User, info["personas"]["requester"])
    handle(s, u, {"photo": str(DEMO / "demo-markings.jpg"), "caption": "urgent 2 nos"})
    s.commit()
    msgs = s.scalars(select(Outbox).where(Outbox.user_id == u.id).order_by(Outbox.id)).all()
    assert [m.key for m in msgs[-2:]] == ["photo.read", "need.confirm"]
    assert u.state["qty"] == 2 and u.state["urgency"] == "line_down"
    s.close()
