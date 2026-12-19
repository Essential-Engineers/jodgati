import pytest

from jodgati.ident.engine import identify
from jodgati.ident.spec import Spec, Tier, compare
from jodgati.intake.rows import merge, parse_row


@pytest.mark.parametrize("text", ["nut", "bolt M10", "bolt M8x0", "bolt M8x30 nut", "OEM pump", "OEM A 12"])
def test_incomplete_parts_need_review(text):
    assert not identify(text).ok
    assert parse_row(text, 3)["status"] == "review"


def test_import_preserves_size_grade_and_family():
    rows = merge([parse_row(text, 2) for text in [
        "M8 x 30 bolt 8.8", "Bolt M8×30 8.8", "Bolt M8x30 10.9", "Bolt M8x35 8.8",
        "Screw M8x30 8.8", "Stud M8x30 8.8", "Washer M8", "Nut M8", "Nut M8x1",
        "OEM Acme P-201", "OEM Acme P-201B", "OEM Zenith P-201",
    ]])
    assert len(rows) == 11
    assert sum(row["qty"] for row in rows) == 24
    specs = [Spec.parse(row["spec_id"]) for row in rows]
    for i, spec in enumerate(specs):
        assert all(compare(spec, other)[0] == Tier.NONE for other in specs[i+1:])
    assert identify("Bolt M8 x 30").qty is None
