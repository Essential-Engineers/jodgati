"""Marking read from a photo (SRS ID-10). The vision model only transcribes; the
identification engine decides. A read that names no valid table row is "unreadable"."""

from __future__ import annotations

from ..ident.engine import IdentifyResult, identify
from . import llm


def read_markings(s, photo_path, user) -> tuple[str, IdentifyResult] | None:
    out = llm.run("markings", photo_path)
    if not out or not out.get("legible"):
        return None
    tries = list(out.get("part_numbers") or []) + [out.get("text") or ""]
    for raw in tries:
        r = identify(raw)
        if len(r.candidates) == 1:
            return raw, r
    return None
