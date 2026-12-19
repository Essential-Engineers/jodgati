"""Identification engine: text to candidate specs with reasons (SRS ID-1 to ID-9, ID-13).

Never guesses: a spec is only produced from a table hit or a well-formed size code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import parsers as P
from .normalise import Normalised, normalise
from .spares import parse_spare
from .spec import Reason, Spec


@dataclass
class Candidate:
    spec_id: str
    display: str
    family: str
    source: str  # designation | dims | snap | alias
    designation: str | None = None
    notes: list[Reason] = field(default_factory=list)
    error_mm: float | None = None

    def as_dict(self) -> dict:
        return {
            "spec_id": self.spec_id,
            "display": self.display,
            "dims": P.dims_text(self.spec_id),
            "family": self.family,
            "source": self.source,
            "designation": self.designation,
            "notes": [r.as_dict() for r in self.notes],
            "error_mm": self.error_mm,
        }


@dataclass
class IdentifyResult:
    raw: str
    norm: str
    candidates: list[Candidate] = field(default_factory=list)
    qty: int | None = None
    unit: str | None = None
    qty_flag: str | None = None
    urgency: str | None = None
    question: Reason | None = None

    @property
    def ok(self) -> bool:
        return len(self.candidates) == 1 and self.question is None

    @property
    def best(self) -> Candidate | None:
        return self.candidates[0] if self.candidates else None

    def as_dict(self) -> dict:
        return {
            "raw": self.raw,
            "norm": self.norm,
            "candidates": [c.as_dict() for c in self.candidates],
            "qty": self.qty,
            "unit": self.unit,
            "qty_flag": self.qty_flag,
            "urgency": self.urgency,
            "question": self.question.as_dict() if self.question else None,
            "ok": self.ok,
        }


def alias_key(text: str) -> str:
    return normalise(text).text


def _cand(h: P.Hit) -> Candidate:
    return Candidate(h.spec.id, P.display(h.spec.id), h.spec.family, h.source, h.designation, list(h.notes),
                     h.error_mm)


def _blank(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for a, b in spans:
        for i in range(a, min(b, len(chars))):
            chars[i] = " "
    return "".join(chars)


def identify(text: str, aliases: dict[str, str] | None = None) -> IdentifyResult:
    # Parse before quantity extraction so that M10 x 40 never means 40 pieces.
    recognised, spare = parse_spare(text)
    if recognised:
        result = IdentifyResult(raw=text, norm=text.strip())
        if spare:
            result.candidates.append(Candidate(spare.id, P.display(spare.id), spare.family, "designation"))
        else:
            result.question = Reason("what_part", {})
        return result
    n = normalise(text)
    res = IdentifyResult(raw=text, norm=n.text, qty=n.qty, unit=n.unit, qty_flag=n.qty_flag, urgency=n.urgency)

    if aliases and n.text in aliases:
        sid = aliases[n.text]
        res.candidates = [Candidate(sid, P.display(sid), Spec.parse(sid).family, "alias")]
        return res

    hits, spans, question = _parse_parts(n)
    res.question = question
    seen: set[str] = set()
    for h in hits:
        if h.spec.id not in seen:
            seen.add(h.spec.id)
            res.candidates.append(_cand(h))

    if res.qty is None:
        left = _blank(n.text, spans)
        left = re.sub(r"\b[A-Z_]+\b", " ", left)
        nums = re.findall(r"(?<![0-9.])(\d{1,3})(?![0-9.])", left)
        if len(nums) == 1 and 0 < int(nums[0]) <= 999:
            res.qty, res.unit = int(nums[0]), "pcs"

    if not res.candidates and res.question is None:
        res.question = Reason("what_part", {})
    return res


def _parse_parts(n: Normalised) -> tuple[list[P.Hit], list[tuple[int, int]], Reason | None]:
    t = n.text
    hint = n.family_hint
    seal_hint = n.seal_type_hint
    hits: list[P.Hit] = []
    spans: list[tuple[int, int]] = []
    question: Reason | None = None

    # 1. bearing designations
    brg = P.parse_bearing_designations(t) if hint in (None, "BEARING") else []
    unknown = [h for h in brg if h.spec.family == "UNKNOWN"]
    good = [h for h in brg if h.spec.family != "UNKNOWN"]
    for h in brg:
        spans.append(h.span)
    hits += good
    if unknown and not good:
        question = Reason("unknown_designation", {"d": unknown[0].designation or ""})

    rest = _blank(t, spans)

    # 2. dimensions (bearing by size, oil seal)
    if not good:
        m = P.ID_OD_WORDS_RE.search(rest)
        dim_hits: list[P.Hit] = []
        if m and hint in (None, "BEARING"):
            d, D = float(m.group(1)), float(m.group(2))
            B = float(m.group(3)) if m.group(3) else None
            dim_hits = P.snap_bearing(d, D, B, seal_hint)
            spans.append(m.span())
        else:
            m3 = P.DIMS3_RE.search(rest)
            if m3 and (hint == "BEARING" or seal_hint):
                d, D, B = (float(g) for g in m3.groups())
                dim_hits = P.bearing_from_dims(d, D, B, seal_hint, m3.span())
                if not dim_hits:
                    dim_hits = P.snap_bearing(d, D, B, seal_hint)
                spans.append(m3.span())
            elif not m3 and hint == "BEARING":
                m2 = P.DIMS2_RE.search(rest)
                if m2:
                    d, D = float(m2.group(1)), float(m2.group(2))
                    dim_hits = P.snap_bearing(d, D, None, seal_hint)
                    spans.append(m2.span())
        if dim_hits:
            hits += dim_hits
            if len(dim_hits) > 1:
                question = Reason("ask_width", {"n": str(len(dim_hits))})
        elif hint == "BEARING" and (m or P.DIMS3_RE.search(rest)) and question is None:
            question = Reason("no_standard_size", {})

        if not dim_hits:
            seal_hits = P.parse_seal(rest, hint)
            ambiguous = [h for h in seal_hits if any(r.code == "family_ambiguous" for r in h.notes)]
            if ambiguous:
                h = ambiguous[0]
                i, o, w = (float(x) for x in h.spec.dims.split("x"))
                brg_alt = P.bearing_from_dims(i, o, w, None, h.span)
                if brg_alt:
                    hits += brg_alt
                    hits.append(P.Hit(Spec.make("SEAL-RSS", h.spec.dims), h.span, "dims", None,
                                      [Reason("profile_unknown", {"want": "?", "have": "?"})]))
                    question = Reason("bearing_or_seal", {})
                else:
                    hits.append(P.Hit(Spec.make("SEAL-RSS", h.spec.dims), h.span, "dims", None,
                                      [Reason("profile_unknown", {"want": "?", "have": "?"})]))
                    question = Reason("confirm_seal", {})
                spans.append(h.span)
            else:
                hits += seal_hits
                spans += [h.span for h in seal_hits]

    rest = _blank(t, spans)

    # 3. belts and chains
    if not hits:
        belt = P.parse_belt(rest, hint)
        hits += belt
        spans += [h.span for h in belt]
        chain = P.parse_chain(rest, hint)
        hits += chain
        spans += [h.span for h in chain]

    if len(hits) > 1 and question is None:
        fams = {h.spec.family for h in hits}
        question = Reason("which_part", {"n": str(len(hits))}) if len(fams) > 1 or len(hits) > 1 else None
    if hits and question and question.code == "unknown_designation":
        question = None
    return hits, spans, question
