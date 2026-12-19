"""Keep every supplied fastener qualifier and manufacturer reference in the match key."""
import re

from .spec import Spec

FASTENERS = {"BOLT", "NUT", "SCREW", "WASHER", "STUD"}
KINDS = re.compile(r"\b(BOLT|NUT|SCREW|WASHER|STUD)S?\b")
NUMBER = r"(?:[1-9]\d{0,3}(?:\.\d+)?|0\.\d*[1-9]\d*)"
THREAD = re.compile(rf"(?<!\w)M\s*({NUMBER})((?:\s*X\s*{NUMBER}){{0,2}})(?:\s*MM)?(?![\w.])")


def parse_spare(text: str) -> tuple[bool, Spec | None]:
    """Recognised but incomplete input must never fall through to a different parser."""
    value = " ".join(text.upper().split())
    if re.match(r"^OEM\b", value):
        # A make and a complete catalogue reference, including punctuation and revision.
        if len(value) <= 100 and re.fullmatch(r"OEM [A-Z0-9][\w&.-]* [\w./+() -]+", value):
            code = value.split(" ", 2)[2]
            if len(code) >= 3 and any(c.isdigit() for c in code):
                return True, Spec.make("OEM", value[4:])
        return True, None
    kinds = list(KINDS.finditer(value))
    if not kinds:
        return False, None
    if len(kinds) != 1 or len(value) > 100:
        return True, None
    family = kinds[0][1]
    value = KINDS.sub(" ", value).replace("×", "X")
    sizes = list(THREAD.finditer(value))
    if len(sizes) != 1:
        return True, None
    size = sizes[0]
    dimensions = re.sub(r"\s+", "", size[2])
    if family in {"BOLT", "SCREW", "STUD"} and not dimensions:
        return True, None
    qualifiers = " ".join(THREAD.sub(" ", value).split())
    if qualifiers and (not re.fullmatch(r"[\w ./+()-]+", qualifiers)
                       or re.match(r"X(?:\s|\d|$)", qualifiers)):
        return True, None
    return True, Spec.make(family, f"M{size[1]}{dimensions} {qualifiers}".strip())
