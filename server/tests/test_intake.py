"""Spreadsheet intake (ST-1, ST-4, ST-5)."""

import io

from openpyxl import Workbook

from yantrasetu.intake.rows import guess_mapping, read_table, rows_from_table


def test_csv_hindi_headers_with_title_rows():
    csv_text = (
        "Store register Dec,,\n"
        ",,\n"
        "क्रमांक,विवरण,मात्रा,रैक\n"
        "1,बेयरिंग 6205 2RS,4,R1\n"
        "2,6205-2rs skf,2 nos,R1\n"
        "3,Oil seal 35x52x7 TC,10,R2\n"
        "4,B-42 fenner,3,R3\n"
        "5,grease gun,1,R4\n"
        "6,6206 ZZ,1 set,R1\n"
    )
    rows = read_table("register.csv", csv_text.encode())
    m = guess_mapping(rows)
    assert m["columns"]["part"] == 1 and m["columns"]["qty"] == 2 and m["columns"]["location"] == 3
    out = rows_from_table(rows, m)
    ok = [r for r in out if r["status"] == "ok"]
    review = [r for r in out if r["status"] == "review"]
    b = next(r for r in ok if r["spec_id"] == "BRG-DGBB:25x52x15:clr=CN:seal=contact2")
    assert b["qty"] == 6 and len(b["raws"]) == 2  # merged
    assert {r["raw"] for r in review} == {"grease gun", "6206 ZZ"}


def test_xlsx_without_headers_maps_by_values():
    wb = Workbook()
    ws = wb.active
    for r in [("6204 ZZ", 5), ("B60", 2), ("40 62 8 TC", 7)]:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    rows = read_table("stock.xlsx", buf.getvalue())
    m = guess_mapping(rows)
    out = rows_from_table(rows, m)
    assert [r["qty"] for r in out] == [5, 2, 7]
    assert all(r["status"] == "ok" for r in out)
