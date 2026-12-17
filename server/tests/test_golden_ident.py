"""Golden identification tests (SRS VR-1). 100% must pass on every commit."""

import pytest

from yantrasetu.ident.engine import alias_key, identify
from yantrasetu.ident.parsers import display, snap_bearing
from yantrasetu.ident.spec import Spec, Tier, compare

B6205 = "BRG-DGBB:25x52x15"

# (input, expected single spec_id or None for no match)
PARSE_CASES = [
    # bearings: designation + suffix
    ("6205-2RS", f"{B6205}:clr=CN:seal=contact2"),
    ("6205 2RS", f"{B6205}:clr=CN:seal=contact2"),
    ("6205-2rs skf", f"{B6205}:clr=CN:seal=contact2"),
    ("brg 6205 2rs", f"{B6205}:clr=CN:seal=contact2"),
    ("skf 6205 2rs1/c3", f"{B6205}:clr=C3:seal=contact2"),
    ("6205-2RS1/C3", f"{B6205}:clr=C3:seal=contact2"),
    ("62052RS1", f"{B6205}:clr=CN:seal=contact2"),
    ("6205LLU", f"{B6205}:clr=CN:seal=contact2"),
    ("NTN 6205LLUC3", f"{B6205}:clr=C3:seal=contact2"),
    ("6205DDU", f"{B6205}:clr=CN:seal=contact2"),
    ("6205DDUCM", f"{B6205}:clr=CM:seal=contact2"),
    ("FAG 6205.2RSR.C3", f"{B6205}:clr=C3:seal=contact2"),
    ("NSK 6205ZZ", f"{B6205}:clr=CN:seal=shield2"),
    ("6205-2Z", f"{B6205}:clr=CN:seal=shield2"),
    ("6205 ZZ", f"{B6205}:clr=CN:seal=shield2"),
    ("6205-Z", f"{B6205}:clr=CN:seal=shield1"),
    ("6205-RS", f"{B6205}:clr=CN:seal=contact1"),
    ("6205-2RSL", f"{B6205}:clr=CN:seal=noncontact2"),
    ("6205VV", f"{B6205}:clr=CN:seal=noncontact2"),
    ("6205LLB", f"{B6205}:clr=CN:flag=llb:seal=noncontact2"),
    ("6205", f"{B6205}:clr=CN:seal=open"),
    ("6205 C3", f"{B6205}:clr=C3:seal=open"),
    ("6205 E", f"{B6205}:clr=CN:seal=open:x=E"),
    ("6000", "BRG-DGBB:10x26x8:clr=CN:seal=open"),
    ("6001-2RS", "BRG-DGBB:12x28x8:clr=CN:seal=contact2"),
    ("6002 zz", "BRG-DGBB:15x32x9:clr=CN:seal=shield2"),
    ("6003-2Z", "BRG-DGBB:17x35x10:clr=CN:seal=shield2"),
    ("6304 zz", "BRG-DGBB:20x52x15:clr=CN:seal=shield2"),
    ("6306-2RS C4", "BRG-DGBB:30x72x19:clr=C4:seal=contact2"),
    ("SKF 6310 2Z/C3", "BRG-DGBB:50x110x27:clr=C3:seal=shield2"),
    ("6801 2rs", "BRG-DGBB:12x21x5:clr=CN:seal=contact2"),
    ("6905ZZ", "BRG-DGBB:25x42x9:clr=CN:seal=shield2"),
    ("NBC 6207 ZZ", "BRG-DGBB:35x72x17:clr=CN:seal=shield2"),
    ("koyo 6204 2rs", "BRG-DGBB:20x47x14:clr=CN:seal=contact2"),
    ("6208-2Z C3", "BRG-DGBB:40x80x18:clr=C3:seal=shield2"),
    ("6215", "BRG-DGBB:75x130x25:clr=CN:seal=open"),
    ("6312-2RS", "BRG-DGBB:60x130x31:clr=CN:seal=contact2"),
    # bearings by size
    ("bearing 25x52x15 sealed", f"{B6205}:seal=contact2"),
    ("bearing 25 x 52 x 15 metal shield", f"{B6205}:seal=shield2"),
    ("bearing id 25 od 52", B6205),
    ("bearing 25 52", B6205),
    ("बेयरिंग 25x52x15 रबर", f"{B6205}:seal=contact2"),
    # oil seals
    ("35 52 7 TC", "SEAL-RSS:35x52x7:profile=TC"),
    ("35x52x7 TC", "SEAL-RSS:35x52x7:profile=TC"),
    ("TC 35*52*7", "SEAL-RSS:35x52x7:profile=TC"),
    ("35-52-7 tc nbr", "SEAL-RSS:35x52x7:mat=NBR:profile=TC"),
    ("oil seal 40x62x8 viton", "SEAL-RSS:40x62x8:mat=FKM"),
    ("oil seal 40 x 62 x 8 SC", "SEAL-RSS:40x62x8:profile=SC"),
    ("ऑइल सील 35 52 7 TC", "SEAL-RSS:35x52x7:profile=TC"),
    ("o/seal 30-47-7", "SEAL-RSS:30x47x7"),
    # V-belts
    ("B-42", "VBELT:B:42in"),
    ("B42", "VBELT:B:42in"),
    ("b 42 fenner", "VBELT:B:42in"),
    ("V belt B 60", "VBELT:B:60in"),
    ("A-36", "VBELT:A:36in"),
    ("C 120", "VBELT:C:120in"),
    ("बेल्ट B42", "VBELT:B:42in"),
    ("patta b42", "VBELT:B:42in"),
    # chain
    ("08B-1", "CHAIN:ISO08B:strands=1"),
    ("ANSI 40-1", "CHAIN:ANSI40:strands=1"),
    ("chain 40-1", "CHAIN:ANSI40:strands=1"),
    ("10B-2 chain", "CHAIN:ISO10B:strands=2"),
    # mixed language
    ("बेयरिंग 6205", f"{B6205}:clr=CN:seal=open"),
    ("६२०५ बेयरिंग ४ नग", f"{B6205}:clr=CN:seal=open"),
    ("beyring 6205 chahiye urgent", f"{B6205}:clr=CN:seal=open"),
    ("6205 pahije 2", f"{B6205}:clr=CN:seal=open"),
    ("6205 2rs c3 urgent", f"{B6205}:clr=C3:seal=contact2"),
    ("bhai 6205 zz milega kya", f"{B6205}:clr=CN:seal=shield2"),
    ("६२०५ २RS पाहिजे", f"{B6205}:clr=CN:seal=contact2"),
]


@pytest.mark.parametrize("text,expected", PARSE_CASES)
def test_parse(text, expected):
    r = identify(text)
    ids = [c.spec_id for c in r.candidates]
    assert ids == [expected], f"{text!r}: {ids} q={r.question}"


NO_MATCH = ["6299", "6216", "asdf qwer", "", "hello", "machine kharab hai", "12345", "motor jal gaya"]


@pytest.mark.parametrize("text", NO_MATCH)
def test_no_match_asks(text):
    r = identify(text)
    assert r.candidates == []
    assert r.question is not None


def test_unknown_designation_question():
    assert identify("6299").question.code == "unknown_designation"


QTY_CASES = [
    ("6205 4 nos", 4, None),
    ("6205 4 pcs", 4, None),
    ("6205 qty 4", 4, None),
    ("6205 x4", 4, None),
    ("6205 x 4", 4, None),
    ("6205 4-", 4, None),
    ("6205 4 no.", 4, None),
    ("6205 2 set", 2, "needs_review"),
    ("6205 1 jodi", 1, "needs_review"),
    ("६२०५ बेयरिंग ४ नग", 4, None),
    ("6205 pahije 2", 2, None),
    ("35 52 7 TC x10", 10, None),
    ("V belt B 60 fenner x2", 2, None),
    ("6205-2RS", None, None),
    ("B-42", None, None),
]


@pytest.mark.parametrize("text,qty,flag", QTY_CASES)
def test_qty(text, qty, flag):
    r = identify(text)
    assert r.candidates, text
    assert r.qty == qty
    assert r.qty_flag == flag


URGENCY_CASES = [
    ("6205 urgent", "line_down"),
    ("6205 line down", "line_down"),
    ("6205 turant chahiye", "line_down"),
    ("6205 लगेच पाहिजे", "line_down"),
    ("6205 तुरंत", "line_down"),
    ("6205 aaj chahiye", "24h"),
    ("6205 planned", "planned"),
    ("6205", None),
]


@pytest.mark.parametrize("text,level", URGENCY_CASES)
def test_urgency(text, level):
    assert identify(text).urgency == level


def _sid(text):
    r = identify(text)
    assert r.candidates, text
    return Spec.parse(r.candidates[0].spec_id)


TIER_CASES = [
    ("6205-2RS1", "6205LLU", Tier.EXACT, []),
    ("6205-2RS1", "6205DDU", Tier.EXACT, []),
    ("6205ZZ", "6205-2Z", Tier.EXACT, []),
    ("6205-2RS C3", "6205DDUCM", Tier.EQUIVALENT, ["clearance_cm_c3"]),
    ("6205", "6205-2Z", Tier.EQUIVALENT, ["seal_differs"]),
    ("6205-2RS", "6205-2RSL", Tier.CLOSE, ["seal_contact_vs_noncontact"]),
    ("6205-2RS C3", "6205-2RS", Tier.CLOSE, ["clearance_differs"]),
    ("bearing 25x52x15 sealed", "6205-2RS C3", Tier.EQUIVALENT, ["clearance_unknown"]),
    ("bearing id 25 od 52", "6205-2RS", Tier.EQUIVALENT, ["seal_unknown", "clearance_unknown"]),
    ("6205", "6206", Tier.NONE, []),
    ("6205", "6305", Tier.NONE, []),
    ("6205 E", "6205", Tier.EQUIVALENT, ["extra_suffix"]),
    ("6205LLB", "6205-2RSL", Tier.EQUIVALENT, ["llb_conflict"]),
    ("35 52 7 TC", "35 52 7 SC", Tier.EQUIVALENT, ["profile_differs"]),
    ("35 52 7 TC", "35x52x7", Tier.EQUIVALENT, ["profile_unknown"]),
    ("35 52 7 TC nbr", "35 52 7 TC viton", Tier.EQUIVALENT, ["mat_differs"]),
    ("35 52 7 TC", "35 52 8 TC", Tier.NONE, []),
    ("B42", "B-42", Tier.EXACT, []),
    ("B42", "B43", Tier.NONE, []),
    ("A42", "B42", Tier.NONE, []),
    ("08B-1", "ANSI 40-1", Tier.CLOSE, ["chain_iso_ansi"]),
    ("08B-1", "ANSI 40-2", Tier.NONE, []),
    ("08B-1", "10B-1", Tier.NONE, []),
    ("6205", "B42", Tier.NONE, []),
]


@pytest.mark.parametrize("want,have,tier,reasons", TIER_CASES)
def test_tiers(want, have, tier, reasons):
    t, rs = compare(_sid(want), _sid(have))
    assert t == tier
    assert [r.code for r in rs] == reasons


SNAP_CASES = [
    ((25, 52, 15), "6205"),
    ((25.3, 51.6, None), "6205"),
    ((24.6, 46.8, None), "6005"),
    ((19.4, 47.2, 14), "6204"),
    ((30.5, 72.6, 19.2), "6306"),
    ((40, 80, 18), "6208"),
]


@pytest.mark.parametrize("dims,designation", SNAP_CASES)
def test_snap(dims, designation):
    hits = snap_bearing(*dims)
    assert hits and hits[0].designation == designation


def test_snap_out_of_tolerance():
    assert snap_bearing(27.5, 55.0, None) == []


def test_snap_uses_width_to_decide():
    # 6205 (25x52x15) vs 6304 (20x52x15) differ on bore; with width 15 both stay out unless bore close
    hits = snap_bearing(25.0, 52.0, 15.0)
    assert [h.designation for h in hits] == ["6205"]


DISPLAY_CASES = [
    (f"{B6205}:clr=C3:seal=contact2", "6205-2RS C3"),
    (f"{B6205}:clr=CN:seal=shield2", "6205-ZZ"),
    (f"{B6205}:clr=CN:seal=open", "6205"),
    ("SEAL-RSS:35x52x7:profile=TC", "Oil seal 35 x 52 x 7 TC"),
    ("VBELT:B:42in", "V-belt B42"),
    ("CHAIN:ISO08B:strands=1", "Chain 08B-1"),
]


@pytest.mark.parametrize("sid,text", DISPLAY_CASES)
def test_display(sid, text):
    assert display(sid) == text


def test_spec_roundtrip():
    for sid in [f"{B6205}:clr=C3:seal=contact2", "VBELT:B:42in", "SEAL-RSS:35x52x7:mat=NBR:profile=TC"]:
        assert Spec.parse(sid).id == sid


def test_alias_resolves_without_parser():
    key = alias_key("motor wala bearing DE side")
    r = identify("motor wala bearing DE side", aliases={key: f"{B6205}:clr=C3:seal=contact2"})
    assert r.candidates[0].source == "alias"
    assert r.candidates[0].spec_id == f"{B6205}:clr=C3:seal=contact2"


def test_bare_three_numbers_asks():
    r = identify("35 52 7")
    assert r.question is not None
    assert r.candidates[0].spec_id == "SEAL-RSS:35x52x7"
