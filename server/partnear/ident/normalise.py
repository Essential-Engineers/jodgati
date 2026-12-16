"""Text normalisation for part requests and stock lines (SRS ID-1).

Turns mixed English / Hindi / Marathi / Hinglish / Roman Marathi input into an
upper-case Latin string with canonical trade tokens, and pulls out quantity,
unit and urgency. Pure functions, no I/O.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Canonical tokens: BEARING, SEAL, BELT, CHAIN. Order matters: longer phrases first.
TRADE_WORDS: list[tuple[str, str]] = [
    # oil seal
    (r"ऑइल\s*सील|ऑयल\s*सील|आयल\s*सील|ऑईल\s*सील", " SEAL "),
    (r"\boil\s*-?\s*seals?\b|\bo/?\s*seals?\b|\boilseals?\b", " SEAL "),
    (r"सील", " SEAL "),
    (r"\bseals?\b", " SEAL "),
    # bearing
    (r"बेयरिंग|बियरिंग|बेअरिंग|बेरिंग|बैरिंग|बिअरिंग", " BEARING "),
    (r"\b(?:bearings?|beyrings?|bearing|bairing|biyaring|bering|brgs?)\b", " BEARING "),
    # belt
    (r"बेल्ट|पट्टा|पट्टी", " BELT "),
    (r"\b(?:v\s*-?\s*belts?|belts?|patta)\b", " BELT "),
    # chain
    (r"चेन", " CHAIN "),
    (r"\bchains?\b", " CHAIN "),
]

# Seal-type words used in descriptions ("bearing 25x52x15 sealed")
SEAL_TYPE_WORDS: list[tuple[str, str]] = [
    (r"\b(?:rubber\s*seal(?:ed)?|sealed|rubber|both\s*side\s*seal)\b|रबर", " SEALTYPE_CONTACT2 "),
    (r"\b(?:metal\s*shield(?:ed)?|shielded|shield|metal\s*cover)\b|मेटल|लोखंडी", " SEALTYPE_SHIELD2 "),
    (r"\b(?:open|khula|ughada)\b|खुला|उघडा", " SEALTYPE_OPEN "),
]

URGENCY_WORDS: list[tuple[str, str]] = [
    (r"\b(?:urgent|urgently|turant|jaldi|lagech|asap|emergency|breakdown|line\s*down|line\s*band|"
     r"machine\s*band|plant\s*band|immediately|tatkal|tabadtob)\b|तुरंत|जल्दी|लगेच|ताबडतोब|तत्काल|"
     r"लाइन\s*बंद|मशीन\s*बंद|ब्रेकडाउन|अर्जंट", "line_down"),
    (r"\b(?:today|aaj|aj|kal\s*tak|tomorrow|within\s*24\s*h(?:ours?)?|24\s*h(?:rs|ours)?)\b|आज|कल\s*तक|उद्या",
     "24h"),
    (r"\b(?:planned|next\s*week|no\s*hurry|stock\s*ke\s*liye)\b", "planned"),
]

NEED_WORDS = (
    r"\b(?:chahiye|chahie|chaiye|pahije|pahijet|hava|havi|have\s*to|need|needed|want|required|require|"
    r"jarurat|zaroorat|dena|bhejo|milega|milel|kya|hai|ahe|aahe|ka|ki|ke|please|pls|plz|sir|bhai|"
    r"dada|anna|ji)\b|चाहिए|चाहिये|पाहिजे|हवा|हवी|हवे|जरूरत|है|आहे|क्या|का|की|के|कृपया|भेजो|मिलेगा|मिळेल"
)

BRAND_WORDS = (
    r"\b(?:skf|fag|ina|nsk|ntn|snr|timken|koyo|jtekt|zkl|nbc|nrb|urb|nachi|fbj|ors|tata|"
    r"fenner|gates|dunlop|optibelt|nok|cfw|corteco|trelleborg|tvs|rolon|diamond|make|brand|company|co)\b"
)

UNIT_PCS = r"(?:nos?\.?|numbers?|pcs?\.?|pieces?|piece|nag|nags|units?|ea|each|नग|पीस|नंबर)"
UNIT_SET = r"(?:sets?|jodi|jodis|pairs?|जोड़ी|जोडी|जोड़|सेट)"


@dataclass
class Normalised:
    raw: str
    text: str  # upper-case, canonical tokens, quantity/urgency/need words removed
    qty: int | None = None
    unit: str | None = None  # "pcs" or "set"
    qty_flag: str | None = None  # "needs_review" for set/jodi
    urgency: str | None = None
    intent_need: bool = False
    family_hint: str | None = None  # BEARING / SEAL / BELT / CHAIN
    seal_type_hint: str | None = None  # contact2 / shield2 / open
    notes: list[str] = field(default_factory=list)


def basic_clean(raw: str) -> str:
    s = unicodedata.normalize("NFKC", raw or "")
    s = s.translate(DEVANAGARI_DIGITS)
    s = s.replace("×", "x").replace("*", "x").replace("–", "-").replace("—", "-")
    s = re.sub(r"[,;|]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _sub_all(pattern: str, repl: str, s: str) -> tuple[str, bool]:
    new, n = re.subn(pattern, repl, s, flags=re.IGNORECASE)
    return new, n > 0


def normalise(raw: str) -> Normalised:
    s = basic_clean(raw)
    out = Normalised(raw=raw, text="")

    # Trade words first, so short need-words below cannot eat parts of them.
    for pat, tok in TRADE_WORDS:
        s, _ = _sub_all(pat, tok, s)
    for pat, tok in SEAL_TYPE_WORDS:
        s, _ = _sub_all(pat, tok, s)

    for pat, level in URGENCY_WORDS:
        s, hit = _sub_all(pat, " ", s)
        if hit and out.urgency is None:
            out.urgency = level

    s, need = _sub_all(NEED_WORDS, " ", s)
    out.intent_need = need

    s, _ = _sub_all(BRAND_WORDS, " ", s)

    s = _extract_qty(s, out)

    s = re.sub(r"\s+", " ", s).strip().upper()
    for fam in ("BEARING", "SEAL", "BELT", "CHAIN"):
        if re.search(rf"\b{fam}\b", s):
            out.family_hint = out.family_hint or fam
    m = re.search(r"\bSEALTYPE_(CONTACT2|SHIELD2|OPEN)\b", s)
    if m:
        out.seal_type_hint = m.group(1).lower()
        s = re.sub(r"\bSEALTYPE_\w+\b", " ", s)
    out.text = re.sub(r"\s+", " ", s).strip()
    return out


def _set_qty(out: Normalised, n: int, unit: str) -> None:
    if out.qty is not None:
        return
    out.qty = n
    out.unit = unit
    if unit == "set":
        out.qty_flag = "needs_review"


def _extract_qty(s: str, out: Normalised) -> str:
    """Pull explicit quantity patterns out of the string. Leftover bare integers are
    handled later by the engine, once the part tokens are known."""
    # Protect size codes ("25 x 52 x 15", "25 x 52") so their "x" is not read as a quantity.
    num = r"(\d{1,3}(?:\.\d{1,2})?)"
    s = re.sub(rf"(?<![\d.]){num}\s*[xX]\s*{num}\s*[xX]\s*{num}(?![\d.])", r"\1x\2x\3", s)

    def _pair(m: re.Match) -> str:
        a, b = float(m.group(1)), float(m.group(2))
        return f"{m.group(1)}x{m.group(2)}" if 3 <= a < b else m.group(0)

    s = re.sub(rf"(?<![\d.]){num}\s+[xX]\s+{num}(?![\d.])", _pair, s)
    patterns: list[tuple[str, str]] = [
        (rf"\b(?:qty|quantity|qnty|matra|मात्रा)\s*[:=\-]?\s*(\d{{1,4}})\s*{UNIT_SET}(?![A-Za-z])", "set"),
        (rf"\b(?:qty|quantity|qnty|matra|मात्रा)\s*[:=\-]?\s*(\d{{1,4}})", "pcs"),
        (rf"(?<![A-Za-z0-9])(\d{{1,4}})\s*{UNIT_SET}(?![A-Za-z])", "set"),
        (rf"(?<![A-Za-z0-9])(\d{{1,4}})\s*{UNIT_PCS}(?![A-Za-z])", "pcs"),
        (r"(?<![A-Za-z0-9])[xX]\s*(\d{1,4})(?![0-9])", "pcs"),
        (r"(?<![A-Za-z0-9])(\d{1,4})\s*[xX](?![A-Za-z0-9])", "pcs"),
        (r"(?<![A-Za-z0-9\-])(\d{1,4})\s*-\s*$", "pcs"),
    ]
    for pat, unit in patterns:
        m = re.search(pat, s, flags=re.IGNORECASE)
        if m:
            _set_qty(out, int(m.group(1)), unit)
            s = s[: m.start()] + " " + s[m.end():]
            break
    return s
