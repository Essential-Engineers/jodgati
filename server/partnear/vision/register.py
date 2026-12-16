"""Register-photo extraction (SRS ST-2). Rows that do not parse go to review, never to stock."""

from __future__ import annotations

import re

from ..ident.normalise import UNIT_SET
from ..intake.rows import _aliases, merge, parse_row
from . import llm


def extract_rows(s, photo_path) -> list[dict] | None:
    out = llm.run("register", photo_path)
    if not out:
        return None
    aliases = _aliases(s)
    rows = []
    for r in out.get("rows") or []:
        raw = (r.get("raw") or "").strip()
        if not raw:
            continue
        row = parse_row(raw, qty=r.get("qty"), aliases=aliases)
        if row["status"] == "ok" and r.get("unit") and re.search(UNIT_SET, r["unit"], flags=re.IGNORECASE):
            row["status"], row["reason"] = "review", "unit_set"
        row["source"] = "photo"
        rows.append(row)
    return merge(rows)
