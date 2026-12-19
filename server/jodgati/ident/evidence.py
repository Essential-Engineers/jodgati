"""Stricter than catalogue lookup. Never infer clearance from the parser's CN default."""
import re
from dataclasses import dataclass

from .normalise import normalise
from .parsers import DESIGNATION_RE, _consume_suffix, bearing_table
from .spec import Spec


@dataclass(frozen=True)
class Evidence:
    designation: str
    clearance: str
    seal: str
    unresolved: str

    @property
    def verified(self):
        return bool(self.designation and self.clearance and self.seal and not self.unresolved)


def evidence(raw: str) -> Evidence:
    text = normalise(raw).text
    hit = DESIGNATION_RE.search(text)
    if not hit or hit[0] not in bearing_table() or hit[1] not in ("60", "62", "63"):
        return Evidence("", "", "", text)
    tail = text[hit.end():]
    codes, end = _consume_suffix(tail)
    other = re.sub(r"\b(?:BEARING|SKF|NSK|NTN|FAG|BRG)\b", "", text[:hit.start()] + " " + tail[end:])
    unresolved = other.strip(" .-/")
    if codes["x"] or len(codes["seal"]) > 1 or len(codes["clr"]) > 1:
        unresolved = text
    seal = next((x for x in codes["raw"] if x not in codes["clr"] + codes["x"]), "")
    return Evidence(hit[0], next(iter(codes["clr"]), ""), seal, unresolved)


def assess(requested: str, offered: str) -> tuple[str, str]:
    from .engine import identify

    result = identify(requested)
    if result.ok and result.best.family != "BRG-DGBB":
        other = identify(offered)
        if other.ok and result.best.spec_id == other.best.spec_id:
            return "EXACT", result.best.display
        return "NONE", "Part specifications differ"
    a, b = evidence(requested), evidence(offered)
    if not a.designation or a.designation != b.designation:
        return "NONE", "Different or unsupported designation"
    if a.clearance and b.clearance and a.clearance != b.clearance:
        if {a.clearance, b.clearance} != {"CM", "C3"}:
            return "NONE", "Incompatible clearance"
        return "NEEDS_VERIFICATION", "CM does not establish C3 clearance"
    if not a.verified or not b.verified:
        return "NEEDS_VERIFICATION", "Check the seal and clearance on the bearing or packaging"
    if a.seal != b.seal:
        from .parsers import SEAL_CODES
        if dict(SEAL_CODES)[a.seal] != dict(SEAL_CODES)[b.seal]:
            return "CLOSE", "Seal or shield differs"
        return "NEEDS_VERIFICATION", "No verified cross-reference for the different suffix"
    return "EXACT", f"{a.designation} · {a.seal} · {a.clearance}"


def eligible_marking(spec_id: str, raw: str | None, markings: list[str]) -> bool:
    if Spec.parse(spec_id).family != "BRG-DGBB":
        return True
    return bool(raw and markings and all(assess(raw, x)[0] == "EXACT" for x in markings))
