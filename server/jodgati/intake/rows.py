"""Stock intake from imperfect records (SRS ST-1 to ST-6).

All sources (chat line, Excel/CSV, register photo) produce the same row dicts:
    {"raw": str, "spec_id": str|None, "display": str|None, "qty": int|None,
     "location": str|None, "status": "ok"|"review", "reason": str|None}
Rows marked "review" are never saved as stock (ST-2); they go to the review queue.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import clock
from ..core.events import log
from ..core.models import Alias, Member, ReviewItem, Stock
from ..ident.engine import identify
from ..ident.evidence import evidence
from ..core.reservations import FlowError
from ..ident.normalise import UNIT_SET
from ..ident.parsers import display
from ..ident.spec import Spec

# ---------------------------------------------------------------- parse one line


def _aliases(s: Session | None) -> dict[str, str]:
    if s is None:
        return {}
    return {a.raw_norm: a.spec_id for a in s.scalars(select(Alias)).all()}


def parse_row(raw: str, qty: int | None = None, location: str | None = None,
              aliases: dict[str, str] | None = None) -> dict:
    r = identify(raw, aliases)
    q = qty if qty is not None else r.qty
    row = {"raw": raw, "spec_id": None, "display": None, "qty": q, "location": location, "status": "ok",
           "reason": None}
    if len(r.candidates) != 1:
        row["status"] = "review"
        row["reason"] = "no_match" if not r.candidates else "ambiguous"
        if r.candidates:
            row["options"] = [c.spec_id for c in r.candidates[:4]]
        return row
    c = r.candidates[0]
    row["spec_id"], row["display"] = c.spec_id, c.display
    if r.question is not None:
        row["status"], row["reason"] = "review", r.question.code
    elif r.qty_flag == "needs_review":
        row["status"], row["reason"] = "review", "unit_set"
    elif q is not None and (type(q) is not int or not 0 <= q <= 1_000_000):
        row["status"], row["reason"] = "review", "invalid_quantity"
    elif q is None:
        row["status"], row["reason"] = "review", "qty_missing"
    return row


def split_chat_lines(text: str) -> list[str]:
    parts = re.split(r"[\n,;]+", text or "")
    return [p.strip() for p in parts if p.strip()]


def parse_chat(text: str, aliases: dict[str, str] | None = None) -> list[dict]:
    return merge([parse_row(p, aliases=aliases) for p in split_chat_lines(text)])


def merge(rows: list[dict]) -> list[dict]:
    """ST-4: same spec_id within one upload -> one row, quantities summed, raw texts kept."""
    out: list[dict] = []
    by_spec: dict[tuple, dict] = {}
    for r in rows:
        if r["status"] != "ok":
            out.append(r)
            continue
        key = (r["spec_id"], evidence(r["raw"]) if r["spec_id"].startswith("BRG") else None)
        prev = by_spec.get(key)
        if prev is None:
            r = dict(r, raws=[r["raw"]])
            by_spec[key] = r
            out.append(r)
        else:
            prev["qty"] = (prev["qty"] or 0) + (r["qty"] or 0)
            prev["raws"].append(r["raw"])
    return out


# ---------------------------------------------------------------- spreadsheets

HEADER_WORDS = {
    "part": ["part", "item", "description", "desc", "material", "name", "particular", "spare", "product",
             "सामान", "विवरण", "नाम", "पार्ट", "माल", "वस्तू", "वस्तु", "तपशील", "साहित्य", "स्पेयर"],
    "code": ["part no", "part number", "code", "p/n", "pn", "item code", "कोड"],
    "qty": ["qty", "quantity", "stock", "nos", "balance", "bal", "closing", "on hand", "मात्रा", "संख्या", "नग",
            "स्टॉक", "शिल्लक", "शेष", "बाकी"],
    "location": ["location", "rack", "bin", "place", "shelf", "store", "जगह", "रैक", "ठिकाण", "स्थान"],
}


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def read_table(filename: str, data: bytes) -> list[list[str]]:
    ext = Path(filename).suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        from zipfile import ZipFile

        from openpyxl import load_workbook

        with ZipFile(io.BytesIO(data)) as z:
            if sum(info.file_size for info in z.infolist()) > 32_000_000:
                raise ValueError("Spreadsheet is too large")

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        try:
            if (ws.max_column or 0) > 100 or (ws.max_row or 0) > 2001:
                raise ValueError("Spreadsheet exceeds 100 columns or 2000 data rows")
            rows = [[_cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    else:
        text = data.decode("utf-8-sig", errors="replace")
        counts = {d: text[:4096].count(d) for d in (",", ";", "\t", "|")}
        delim = max(counts, key=counts.get) if any(counts.values()) else ","
        rows = []
        for row in csv.reader(io.StringIO(text), delimiter=delim):
            if len(row) > 100 or len(rows) >= 2001:
                raise ValueError("Spreadsheet exceeds 100 columns or 2000 data rows")
            rows.append([_cell(v) for v in row])
    return [r for r in rows if any(c for c in r)]


def _header_score(cells: list[str]) -> int:
    score = 0
    for c in cells:
        lc = c.lower()
        if any(w in lc for words in HEADER_WORDS.values() for w in words):
            score += 1
    return score


def _to_int(v: str) -> int | None:
    v = (v or "").translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    m = re.match(r"\s*\d+(?:\.\d+)?(?=\s|$)", v)
    if not m:
        return None
    f = float(m.group(0))
    return int(f) if f.is_integer() else None


def guess_mapping(rows: list[list[str]]) -> dict:
    """Find the header row and map columns by header words, then by sample values."""
    header_idx = 0
    best = -1
    for i, r in enumerate(rows[:10]):
        sc = _header_score(r)
        if sc > best:
            best, header_idx = sc, i
    if best <= 0:
        header_idx = -1  # no header row
    header = rows[header_idx] if header_idx >= 0 else []
    body = rows[header_idx + 1:] if header_idx >= 0 else rows
    ncol = max((len(r) for r in rows), default=0)
    mapping: dict[str, int | None] = {"part": None, "code": None, "qty": None, "location": None}
    for j, h in enumerate(header):
        lh = h.lower()
        for key in ("code", "qty", "location", "part"):  # code before part: "part no" is a code
            if mapping[key] is None and any(w in lh for w in HEADER_WORDS[key]):
                if key == "part" and j in mapping.values():
                    continue
                mapping[key] = j
                break
    sample = body[:30]
    if mapping["part"] is None and mapping["code"] is None:
        hits = []
        for j in range(ncol):
            n = sum(1 for r in sample if j < len(r) and identify(r[j]).candidates)
            hits.append(n)
        if hits and max(hits) > 0:
            mapping["part"] = hits.index(max(hits))
    if mapping["qty"] is None:
        for j in range(ncol):
            if j in mapping.values():
                continue
            vals = [r[j] for r in sample if j < len(r) and r[j]]
            if vals and sum(1 for v in vals if _to_int(v) is not None) >= 0.7 * len(vals):
                mapping["qty"] = j
                break
    return {"header_row": header_idx, "columns": mapping, "header": header}


def rows_from_table(rows: list[list[str]], mapping: dict, aliases: dict[str, str] | None = None) -> list[dict]:
    cols = mapping["columns"]
    start = mapping["header_row"] + 1
    out = []
    for r in rows[start:]:
        def col(k):
            j = cols.get(k)
            return r[j] if j is not None and j < len(r) else ""
        text = " ".join(x for x in (col("code"), col("part")) if x).strip()
        if not text:
            continue
        qty_cell = col("qty") if cols.get("qty") is not None else ""
        qty = _to_int(qty_cell) if qty_cell else None
        row = parse_row(text, qty=qty, location=col("location") or None, aliases=aliases)
        if row["status"] == "ok" and re.search(UNIT_SET, qty_cell, flags=re.IGNORECASE):
            row["status"], row["reason"] = "review", "unit_set"
        out.append(row)
    return merge(out)


# ---------------------------------------------------------------- commit


def commit_rows(s: Session, member: Member, rows: list[dict], source: str) -> dict:
    """Write ok rows as stock (snapshot semantics: qty is set, not added); review rows to the queue."""
    now = clock.now()
    saved = reviewed = 0
    for r in rows:
        if r["status"] != "ok":
            s.add(ReviewItem(member_id=member.id, source=source, raw_text=r["raw"], qty=r.get("qty"),
                             reason=r.get("reason") or "review", created_at=now))
            reviewed += 1
            continue
        if type(r["qty"]) is not int or not 0 <= r["qty"] <= 1_000_000:
            raise FlowError("Invalid quantity")
        candidates = s.scalars(select(Stock).filter_by(member_id=member.id, spec_id=r["spec_id"]))
        line = next((x for x in candidates if not x.spec_id.startswith("BRG") or
                     all(evidence(t) == evidence(r["raw"]) for t in x.raw_texts)), None)
        if line and line.minimum_keep + line.reserved_qty > r["qty"]:
            raise FlowError("Quantity below minimum plus reserved stock")
        raws = r.get("raws") or [r["raw"]]
        if line is None:
            line = Stock(member_id=member.id, spec_id=r["spec_id"], family=Spec.parse(r["spec_id"]).family,
                         qty=r["qty"] or 0, source=source, raw_texts=raws, location=r.get("location"),
                         last_confirmed_at=now, created_at=now)
            s.add(line)
        else:
            line.qty = r["qty"] or 0
            line.raw_texts = list(dict.fromkeys((line.raw_texts or []) + raws))
            line.last_confirmed_at = now
            line.source = source
            if r.get("location"):
                line.location = r["location"]
        saved += 1
    log(s, "member", member.id, "STOCK_INTAKE", source=source, saved=saved, review=reviewed)
    return {"saved": saved, "review": reviewed}


def fix_review_item(s: Session, item: ReviewItem, text: str, qty: int | None) -> dict:
    row = parse_row(text, qty=qty, aliases=_aliases(s))
    if row["status"] != "ok":
        return row
    member = s.get(Member, item.member_id)
    commit_rows(s, member, [row], item.source)
    item.status = "fixed"
    return row


def describe(spec_id: str) -> str:
    return display(spec_id)
