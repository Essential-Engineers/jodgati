"""End-to-end flow through the conversation engine (SRS VR-2, VR-4; journeys J1 to J5)."""

import pytest
from sqlalchemy import select

from yantrasetu.convo.engine import handle
from yantrasetu.core import clock, flow
from yantrasetu.core.models import Broadcast, Deal, HandoffTask, Member, Outbox, Request, SessionLocal, Stock, Unmet, User
from yantrasetu.seed import seed


@pytest.fixture()
def env():
    info = seed()
    s = SessionLocal()
    p = {k: s.get(User, v) for k, v in info["personas"].items()}
    yield s, p
    s.close()
    clock.reset()


def last(s, user, n=1):
    rows = s.scalars(select(Outbox).where(Outbox.user_id == user.id).order_by(Outbox.id.desc())).all()[:n]
    return rows[0] if n == 1 else rows


def press(s, user, key_prefix):
    """Press the first button whose data starts with key_prefix in the user's latest messages."""
    for ob in s.scalars(select(Outbox).where(Outbox.user_id == user.id).order_by(Outbox.id.desc())).all():
        for row in ob.buttons:
            for b in row:
                if b["data"].startswith(key_prefix):
                    handle(s, user, {"data": b["data"]})
                    s.commit()
                    return b["data"]
    raise AssertionError(f"no button {key_prefix} for user {user.id}")


def member_code(s, member_id):
    return s.get(Member, member_id).name.split(",")[0].split()[-1]


def test_full_journey(env):
    s, p = env
    req_u, nb, dealer = p["requester"], p["neighbour"], p["dealer"]

    handle(s, req_u, {"text": "6205 2rs c3 urgent"}); s.commit()
    assert last(s, req_u).key == "need.confirm"
    press(s, req_u, "cf:yes")
    assert last(s, req_u).key == "need.ask_qty"
    press(s, req_u, "qn:2")
    req = s.scalars(select(Request)).all()[-1]
    assert req.status == "BROADCASTING" and req.urgency == "line_down" and req.qty == 2

    w1 = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id, Broadcast.wave == 1)).all()
    assert [member_code(s, b.member_id) for b in w1] == ["H-12"]  # H-03 keeps its last one; Butibori is far
    assert last(s, nb).key == "alert.full"
    assert "H-07" not in last(s, nb).text  # blind broadcast

    press(s, nb, f"bc:{w1[0].id}:no")
    assert s.get(Stock, w1[0].stock_id).qty == 0  # BC-8
    s.refresh(req)
    assert req.wave == 2  # everyone in wave 1 said no -> wave 2 immediately
    w2 = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id, Broadcast.wave == 2)).all()
    codes = {member_code(s, b.member_id): b for b in w2}
    assert "D-1" in codes and codes["D-1"].tier == "EQUIVALENT"
    assert "B-05" in codes and codes["B-05"].tier == "EXACT"

    press(s, dealer, f"bc:{codes['D-1'].id}:equivalent")
    assert last(s, dealer).key == "deal.ask_type"
    press(s, dealer, "dl:")  # first button: sell
    assert last(s, dealer).key == "deal.ask_price"
    handle(s, dealer, {"text": "450"}); s.commit()
    offer = last(s, req_u)
    assert offer.key == "deal.offer"
    assert "C3" in offer.text and "450" in offer.text
    deal = s.scalars(select(Deal).where(Deal.request_id == req.id)).one()
    assert deal.tier == "EQUIVALENT" and deal.reasons[0]["code"] == "clearance_cm_c3"

    press(s, req_u, f"of:{deal.id}:accept")
    s.refresh(req)
    assert req.status == "ACCEPTED"
    tasks = s.scalars(select(HandoffTask).where(HandoffTask.deal_id == deal.id)).all()
    assert sorted(t.kind for t in tasks) == ["approval", "challan", "pickup"]
    assert len({t.started_at for t in tasks}) == 1  # DL-3: all three started at once

    # late yes from B-05 after acceptance -> already sourced (BC-9)
    b05 = s.scalars(select(User).where(User.member_id == codes["B-05"].member_id)).first()
    handle(s, b05, {"data": f"bc:{codes['B-05'].id}:have"}); s.commit()
    assert last(s, b05).key == "alert.already_sourced"

    press(s, dealer, f"ho:{deal.id}:approve")
    press(s, req_u, f"ho:{deal.id}:picked")
    s.refresh(req)
    assert req.status == "IN_TRANSIT"
    clock.advance(95)
    press(s, req_u, f"ho:{deal.id}:delivered")
    press(s, req_u, f"ho:{deal.id}:restarted")
    s.refresh(req)
    assert req.status == "CLOSED"
    assert req.hours_saved > 40 and req.rs_saved > 0
    assert last(s, req_u).key == "ho.closed"


def test_double_tap_is_idempotent(env):
    s, p = env
    u = p["requester"]
    req = flow.create_request(s, u, "BRG-DGBB:25x52x15:clr=C3:seal=contact2", 1, "line_down"); s.commit()
    b = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id)).first()
    nb = p["neighbour"]
    assert flow.reply(s, b.id, nb, "no") == "recorded"
    assert flow.reply(s, b.id, nb, "no") == "already_replied"


def test_waves_escalate_on_clock_then_unfilled(env):
    s, p = env
    u = p["requester"]
    spec = "BRG-DGBB:60x130x31:clr=C3:seal=contact2"  # 6312-2RS C3, not in anyone's stock
    req = flow.create_request(s, u, spec, 1, "line_down"); s.commit()
    # no exact holders -> cascades straight to wave 2 (dealers who handle bearings)
    assert req.wave == 2
    clock.advance(26); flow.tick(s); s.commit()
    assert req.wave == 3
    w3 = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id, Broadcast.wave == 3)).all()
    assert w3 and all(s.get(Member, b.member_id).type == "repair" for b in w3)
    clock.advance(15); flow.tick(s); s.commit()
    assert req.status == "UNFILLED"
    assert s.get(Unmet, spec).count >= 1


def test_wave2_waits_for_clock_when_no_reply(env):
    s, p = env
    req = flow.create_request(s, p["requester"], "BRG-DGBB:25x52x15:clr=C3:seal=contact2", 1, "line_down")
    s.commit()
    assert req.wave == 1
    clock.advance(5); flow.tick(s)
    assert req.wave == 1
    clock.advance(6); flow.tick(s)
    assert req.wave == 2


def test_vernier_route(env):
    s, p = env
    u = p["requester"]
    for text in ["/vernier", "25", "52", "15"]:
        handle(s, u, {"text": text}); s.commit()
    press(s, u, "vs:contact2")
    msgs = last(s, u, 2)
    assert msgs[1].key == "v.snapped" and "6205" in msgs[1].text
    assert msgs[0].key == "need.confirm"


def test_stock_by_chat(env):
    s, p = env
    u = p["requester"]
    handle(s, u, {"text": "/stock"}); s.commit()
    handle(s, u, {"text": "6206 2rs x4, B42 x2, 35 52 7 TC x10, 6206-2RS 1 nos, xyz 3"}); s.commit()
    echo = last(s, u)
    assert echo.key == "stock.echo" and "x5" in echo.text and "??" in echo.text
    press(s, u, "st:save")
    assert last(s, u).key == "stock.saved"
    line = s.scalars(select(Stock).where(Stock.member_id == u.member_id,
                                         Stock.spec_id == "BRG-DGBB:30x62x16:clr=CN:seal=contact2")).one()
    assert line.qty == 5 and line.source == "chat"


def test_hindi_messages(env):
    s, p = env
    u = p["requester"]  # seeded with lang=hi
    handle(s, u, {"text": "६२०५ बेयरिंग ४ नग"}); s.commit()
    assert "बेयरिंग" in last(s, u).text and "6205" in last(s, u).text


def test_join_flow_creates_unvouched_member(env):
    s, p = env
    from yantrasetu.core import clock as _c

    u = User(member_id=None, name="New phone", lang="en", roles=[], channel="sim", created_at=_c.now())
    s.add(u); s.commit()
    handle(s, u, {"text": "/start"}); s.commit()
    press(s, u, "lang:mr")
    assert last(s, u).key == "join.welcome"
    handle(s, u, {"text": "Gear unit G-4"}); s.commit()
    press(s, u, "jt:factory")
    press(s, u, "ja:0")
    m = s.get(Member, u.member_id)
    assert m.name.startswith("Gear unit G-4") and m.vouched_by is None and m.trust == 0.5
    assert last(s, u).key == "terms.ask"
    press(s, u, "terms:ok")
    handle(s, u, {"text": "6205 2rs c3 x1 urgent"}); s.commit()
    assert last(s, u).key == "need.confirm"


def test_sunday_night_asks_24x7_plants_first(env):
    s, p = env
    clock.set_to(clock.next_sunday_night())
    req = flow.create_request(s, p["requester"], "BRG-DGBB:25x52x15:clr=C3:seal=contact2", 1, "line_down")
    s.commit()
    assert last(s, p["requester"], 3)[-1].key == "req.off_hours"
    w1 = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id, Broadcast.wave == 1)).all()
    assert w1 == []  # H-12 is closed on Sunday night, so wave 1 is empty and wave 2 goes at once
    w2 = s.scalars(select(Broadcast).where(Broadcast.request_id == req.id, Broadcast.wave == 2)
                   .order_by(Broadcast.id)).all()
    first = [member_code(s, b.member_id) for b in w2[:2]]
    assert set(first) == {"B-05", "B-09"}  # the 24x7 mills
    nb_alert = [o for o in s.scalars(select(Outbox).where(Outbox.user_id == p["neighbour"].id)).all()
                if o.key == "alert.full"]
    assert nb_alert
    assert "कामाच्या वेळेबाहेर" in nb_alert[-1].text  # neighbour is Marathi; told it came outside their hours


def test_reset_keeps_telegram_links(env):
    s, p = env
    u = p["neighbour"]
    u.tg_chat_id, u.channel = "12345", "telegram"
    s.commit()
    s.close()
    seed()
    s2 = SessionLocal()
    again = s2.get(User, u.id)
    assert again.tg_chat_id == "12345" and again.channel == "telegram"
    s2.close()
