"""Family parsers (SRS ID-2 to ID-5, ID-8, ID-9). Input is `Normalised.text`
(upper case). Each parser returns a list of Hit objects with the text span used."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .spec import Reason, Spec

TABLES = Path(__file__).parent / "tables"

# ---------------------------------------------------------------- tables


@dataclass(frozen=True)
class BearingRow:
    designation: str
    d: float
    D: float
    B: float

    @property
    def dims(self) -> str:
        return f"{_fmt(self.d)}x{_fmt(self.D)}x{_fmt(self.B)}"


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


@lru_cache(maxsize=1)
def bearing_table() -> dict[str, BearingRow]:
    rows: dict[str, BearingRow] = {}
    with open(TABLES / "dgbb.csv", newline="") as f:
        for r in csv.DictReader(f):
            rows[r["designation"]] = BearingRow(r["designation"], float(r["d"]), float(r["D"]), float(r["B"]))
    return rows


@lru_cache(maxsize=1)
def bearing_by_dims() -> dict[str, BearingRow]:
    return {row.dims: row for row in bearing_table().values()}


# ---------------------------------------------------------------- hits


@dataclass
class Hit:
    spec: Spec
    span: tuple[int, int]
    source: str  # "designation" | "dims" | "snap"
    designation: str | None = None
    notes: list[Reason] = field(default_factory=list)
    error_mm: float | None = None


# ---------------------------------------------------------------- bearings

SEAL_CODES: list[tuple[str, str]] = [
    ("2RSL", "noncontact2"),
    ("2RSH", "contact2"),
    ("2RS1", "contact2"),
    ("2RSR", "contact2"),
    ("2RZ", "noncontact2"),
    ("2RS", "contact2"),
    ("2ZR", "shield2"),
    ("ZZS", "shield2"),
    ("2Z", "shield2"),
    ("ZZ", "shield2"),
    ("DDU", "contact2"),
    ("LLU", "contact2"),
    ("LLB", "noncontact2"),
    ("VV", "noncontact2"),
    ("RSH", "contact1"),
    ("RS1", "contact1"),
    ("RSR", "contact1"),
    ("RS", "contact1"),
    ("DU", "contact1"),
    ("LU", "contact1"),
    ("ZR", "shield1"),
    ("Z", "shield1"),
]
CLEARANCE_CODES = ["C2", "CN", "C3", "C4", "C5", "CM"]
EXTRA_CODES = ["TN9", "P6", "P5", "P4", "NR", "HT", "E", "M", "J", "N", "K"]
_ALL_CODES = sorted(
    [(c, "seal", v) for c, v in SEAL_CODES]
    + [(c, "clr", c) for c in CLEARANCE_CODES]
    + [(c, "x", c) for c in EXTRA_CODES],
    key=lambda t: -len(t[0]),
)
SEP = " -/."
DESIGNATION_RE = re.compile(r"(?<![0-9A-Z])(60|62|63|68|69)(\d{2})(?=$|[^0-9]|2RS|2Z|2RZ)")


def _consume_suffix(rest: str) -> tuple[dict[str, list[str]], int]:
    """Greedily read suffix codes from the start of `rest`. Returns codes by kind and
    the number of characters consumed. A code must end at a separator, the end of
    the string, or the start of another code."""
    found: dict[str, list[str]] = {"seal": [], "clr": [], "x": [], "raw": []}
    i = 0
    n = len(rest)
    while i < n:
        j = i
        while j < n and rest[j] in SEP:
            j += 1
        if j >= n:
            break
        matched = None
        for code, kind, val in _ALL_CODES:
            if rest.startswith(code, j):
                end = j + len(code)
                if end == n or rest[end] in SEP or _starts_code(rest, end):
                    matched = (code, kind, val, end)
                    break
        if not matched:
            break
        code, kind, val, end = matched
        found[kind].append(val)
        found["raw"].append(code)
        i = end
    return found, i


def _starts_code(s: str, pos: int) -> bool:
    return any(s.startswith(code, pos) for code, _, _ in _ALL_CODES)


def parse_bearing_designations(text: str) -> list[Hit]:
    hits: list[Hit] = []
    table = bearing_table()
    for m in DESIGNATION_RE.finditer(text):
        desig = m.group(1) + m.group(2)
        codes, used = _consume_suffix(text[m.end():])
        span = (m.start(), m.end() + used)
        row = table.get(desig)
        if row is None:
            hits.append(
                Hit(Spec("UNKNOWN", desig), span, "designation", desig, [Reason("unknown_designation", {"d": desig})])
            )
            continue
        seal = codes["seal"][0] if codes["seal"] else "open"
        clr = codes["clr"][0] if codes["clr"] else "CN"
        notes: list[Reason] = []
        flag = None
        if "LLB" in codes["raw"]:
            flag = "llb"
            notes.append(Reason("llb_conflict", {}))
        if clr == "CM":
            notes.append(Reason("clearance_cm_c3", {"want": "CM", "have": "C3"}))
        extra = ",".join(sorted(set(codes["x"]))) or None
        spec = Spec.make("BRG-DGBB", row.dims, seal=seal, clr=clr, x=extra, flag=flag)
        hits.append(Hit(spec, span, "designation", desig, notes))
    return hits


NUM = r"(\d{1,3}(?:\.\d{1,2})?)"
DIMS3_RE = re.compile(rf"(?<![0-9A-Z.]){NUM}\s*(?:X|-|\s)\s*{NUM}\s*(?:X|-|\s)\s*{NUM}(?![0-9.])")
DIMS2_RE = re.compile(rf"(?<![0-9A-Z.]){NUM}\s*(?:X|-|\s)\s*{NUM}(?![0-9.])")
ID_OD_WORDS_RE = re.compile(
    rf"(?:ID|BORE)\s*[:=]?\s*{NUM}.*?(?:OD|OUTER)\s*[:=]?\s*{NUM}(?:.*?(?:W|WIDTH|THK|B)\s*[:=]?\s*{NUM})?"
)


def bearing_from_dims(d: float, D: float, B: float | None, seal: str | None, span, tol=0.26) -> list[Hit]:
    out = []
    for row in bearing_table().values():
        if abs(row.d - d) <= tol and abs(row.D - D) <= tol and (B is None or abs(row.B - B) <= tol):
            notes = [Reason("clearance_unknown", {"want": "?", "have": "?"})]
            if seal is None:
                notes.append(Reason("seal_unknown", {"want": "?", "have": "?"}))
            out.append(Hit(Spec.make("BRG-DGBB", row.dims, seal=seal), span, "dims", row.designation, notes))
    return out


def snap_bearing(
    d: float, D: float, B: float | None = None, seal: str | None = None, tol_d: float = 1.0, tol_D: float = 1.5,
    tol_B: float = 1.0,
) -> list[Hit]:
    """Snap measured dimensions to the table (ID-8, ID-9). Sorted by error."""
    out = []
    for row in bearing_table().values():
        ed, eD = abs(row.d - d), abs(row.D - D)
        if ed > tol_d or eD > tol_D:
            continue
        eB = abs(row.B - B) if B is not None else 0.0
        if B is not None and eB > tol_B:
            continue
        notes = [Reason("clearance_unknown", {"want": "?", "have": "?"})]
        if seal is None:
            notes.append(Reason("seal_unknown", {"want": "?", "have": "?"}))
        err = round(ed + eD + eB, 2)
        out.append(
            Hit(Spec.make("BRG-DGBB", row.dims, seal=seal), (0, 0), "snap", row.designation, notes, error_mm=err)
        )
    out.sort(key=lambda h: (h.error_mm, h.designation))
    return out


# ---------------------------------------------------------------- oil seals

PROFILES = ["TC", "SC", "TB", "SB", "TA", "SA", "VC", "KC"]
PROFILE_RE = re.compile(r"(?<![A-Z0-9])(TC|SC|TB|SB|TA|SA|VC|KC)(?![A-Z])")
MAT_RE = re.compile(r"(?<![A-Z])(NBR|FKM|VITON|FPM|SILICON|SILICONE|PTFE)(?![A-Z])")
MAT_MAP = {"NBR": "NBR", "FKM": "FKM", "VITON": "FKM", "FPM": "FKM", "SILICON": "VMQ", "SILICONE": "VMQ",
           "PTFE": "PTFE"}


def _plausible_seal(i: float, o: float, w: float) -> bool:
    return 3 <= i < o <= 600 and 2 <= w <= 30 and (o - i) >= 4


def parse_seal(text: str, family_hint: str | None) -> list[Hit]:
    hits: list[Hit] = []
    prof = PROFILE_RE.search(text)
    mat = MAT_RE.search(text)
    if family_hint not in (None, "SEAL") and not prof:
        return hits
    for m in DIMS3_RE.finditer(text):
        i, o, w = (float(g) for g in m.groups())
        if not _plausible_seal(i, o, w):
            continue
        if family_hint is None and not prof and not mat:
            # bare "35 52 7": only a seal candidate if we have a hint; engine asks otherwise
            hits.append(
                Hit(Spec.make("SEAL-RSS", f"{_fmt(i)}x{_fmt(o)}x{_fmt(w)}"), m.span(), "dims", None,
                    [Reason("family_ambiguous", {})])
            )
            continue
        spec = Spec.make(
            "SEAL-RSS",
            f"{_fmt(i)}x{_fmt(o)}x{_fmt(w)}",
            profile=prof.group(1) if prof else None,
            mat=MAT_MAP[mat.group(1)] if mat else None,
        )
        notes = [] if prof else [Reason("profile_unknown", {"want": "?", "have": "?"})]
        span = (min(m.start(), prof.start() if prof else m.start()), max(m.end(), prof.end() if prof else m.end()))
        hits.append(Hit(spec, span, "dims", None, notes))
    return hits


# ---------------------------------------------------------------- V-belts

BELT_RE = re.compile(r"(?<![A-Z0-9])([ABC])\s*-?\s*(\d{2,3})(?![0-9])")
BELT_LIMITS = {"A": (15, 200), "B": (20, 300), "C": (40, 400)}


def parse_belt(text: str, family_hint: str | None) -> list[Hit]:
    if family_hint not in (None, "BELT"):
        return []
    hits = []
    for m in BELT_RE.finditer(text):
        sec, length = m.group(1), int(m.group(2))
        lo, hi = BELT_LIMITS[sec]
        if lo <= length <= hi:
            hits.append(Hit(Spec.make("VBELT", f"{sec}:{length}in"), m.span(), "designation", f"{sec}{length}",
                            [Reason("belt_matched_set", {})]))
    return hits


# ---------------------------------------------------------------- chain

ISO_CHAIN_RE = re.compile(r"(?<![A-Z0-9])(0[4-9]|1[0-9]|2[0-9]|3[0-2])B(?:\s*-\s*([123]))?(?![0-9A-Z])")
ANSI_CHAIN_RE = re.compile(r"(?:ANSI\s*)(25|35|40|41|50|60|80|100|120|140|160)(?:\s*-\s*([123]))?(?![0-9])")
ANSI_CTX_RE = re.compile(r"(?<![0-9A-Z])(25|35|40|41|50|60|80|100|120|140|160)\s*-\s*([123])(?![0-9])")


def parse_chain(text: str, family_hint: str | None) -> list[Hit]:
    hits = []
    for m in ISO_CHAIN_RE.finditer(text):
        hits.append(Hit(Spec.make("CHAIN", f"ISO{m.group(1)}B", strands=m.group(2)), m.span(), "designation",
                        f"{m.group(1)}B" + (f"-{m.group(2)}" if m.group(2) else "")))
    patterns = [ANSI_CHAIN_RE] + ([ANSI_CTX_RE] if family_hint == "CHAIN" else [])
    for rx in patterns:
        for m in rx.finditer(text):
            if any(h.span[0] <= m.start() < h.span[1] for h in hits):
                continue
            hits.append(Hit(Spec.make("CHAIN", f"ANSI{m.group(1)}", strands=m.group(2)), m.span(), "designation",
                            f"{m.group(1)}" + (f"-{m.group(2)}" if m.group(2) else "")))
    return hits


# ---------------------------------------------------------------- display

SEAL_SUFFIX = {"open": "", "shield1": "Z", "shield2": "ZZ", "contact1": "RS", "contact2": "2RS",
               "noncontact2": "2RSL", "noncontact1": "RSL"}


def display(spec_id: str) -> str:
    from .spares import FASTENERS

    s = Spec.parse(spec_id)
    if s.family in FASTENERS:
        return f"{s.family.title()} {s.dims}"
    if s.family == "OEM":
        return f"OEM {s.dims}"
    if s.family == "BRG-DGBB":
        row = bearing_by_dims().get(s.dims)
        base = row.designation if row else s.dims
        seal = s.attr("seal")
        suf = SEAL_SUFFIX.get(seal, "") if seal else ""
        name = base + (f"-{suf}" if suf else "")
        if s.attr("flag") == "llb":
            name = base + "-LLB"
        clr = s.attr("clr")
        if clr and clr != "CN":
            name += f" {clr}"
        if s.attr("x"):
            name += " " + s.attr("x").replace(",", " ")
        return name
    if s.family == "SEAL-RSS":
        bits = [s.dims.replace("x", " x ")]
        if s.attr("profile"):
            bits.append(s.attr("profile"))
        if s.attr("mat"):
            bits.append(s.attr("mat"))
        return "Oil seal " + " ".join(bits)
    if s.family == "VBELT":
        sec, length = s.dims.split(":") if ":" in s.dims else (s.dims, "")
        return f"V-belt {sec}{length.replace('in', '')}"
    if s.family == "CHAIN":
        dims = s.dims.replace("ISO", "").replace("ANSI", "ANSI ")
        st = s.attr("strands")
        return f"Chain {dims}" + (f"-{st}" if st else "")
    return spec_id


def dims_text(spec_id: str) -> str:
    s = Spec.parse(spec_id)
    if s.family in ("BRG-DGBB", "SEAL-RSS"):
        return s.dims.replace("x", " x ") + " mm"
    return ""
