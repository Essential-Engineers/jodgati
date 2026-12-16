"""Canonical spec IDs and match tiers (SRS section 6, items 1 and 2).

Spec ID format: FAMILY:dims[:attr=value...], attributes sorted alphabetically.
Unknown attributes are omitted, never guessed.

Examples:
    BRG-DGBB:25x52x15:clr=C3:seal=contact2
    SEAL-RSS:35x52x7:profile=TC
    VBELT:B:42in
    CHAIN:ISO08B:strands=1
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Tier(str, Enum):
    EXACT = "EXACT"
    EQUIVALENT = "EQUIVALENT"
    CLOSE = "CLOSE"
    NONE = "NONE"


TIER_ORDER = {Tier.EXACT: 0, Tier.EQUIVALENT: 1, Tier.CLOSE: 2, Tier.NONE: 3}
TIER_WEIGHT = {Tier.EXACT: 1.0, Tier.EQUIVALENT: 0.7, Tier.CLOSE: 0.4, Tier.NONE: 0.0}


@dataclass(frozen=True)
class Spec:
    family: str
    dims: str
    attrs: tuple[tuple[str, str], ...] = ()

    @property
    def id(self) -> str:
        parts = [self.family, self.dims] + [f"{k}={v}" for k, v in sorted(self.attrs)]
        return ":".join(parts)

    def attr(self, key: str) -> str | None:
        return dict(self.attrs).get(key)

    @staticmethod
    def make(family: str, dims: str, **attrs: str | None) -> "Spec":
        clean = tuple(sorted((k, v) for k, v in attrs.items() if v))
        return Spec(family, dims, clean)

    @staticmethod
    def parse(spec_id: str) -> "Spec":
        bits = spec_id.split(":")
        if len(bits) < 2:
            raise ValueError(f"bad spec id: {spec_id}")
        rest = bits[2:]
        dims = bits[1]
        if bits[0] == "VBELT" and rest and "=" not in rest[0]:
            dims, rest = f"{bits[1]}:{rest[0]}", rest[1:]
        attrs = []
        for b in rest:
            k, _, v = b.partition("=")
            attrs.append((k, v))
        return Spec(bits[0], dims, tuple(sorted(attrs)))


@dataclass
class Reason:
    """A machine-readable reason; `code` is an i18n key, `params` fill it."""

    code: str
    params: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"code": self.code, "params": self.params}


# Chain pairs that share pitch but differ in roller/plate dims: always CLOSE.
CHAIN_CLOSE_PAIRS = {
    frozenset({"ISO06B", "ANSI35"}),
    frozenset({"ISO08B", "ANSI40"}),
    frozenset({"ISO10B", "ANSI50"}),
    frozenset({"ISO12B", "ANSI60"}),
    frozenset({"ISO16B", "ANSI80"}),
}

SEAL_LABEL = {
    "open": "open",
    "shield1": "1 metal shield",
    "shield2": "2 metal shields",
    "contact1": "1 rubber seal",
    "contact2": "2 rubber seals",
    "noncontact2": "2 non-contact seals",
}


def compare(want: Spec, have: Spec) -> tuple[Tier, list[Reason]]:
    """Tier of `have` as a substitute for `want`, with reasons. Symmetric enough for
    ranking; reasons are phrased from the requester's side."""
    if want.id == have.id:
        return Tier.EXACT, []
    if want.family != have.family:
        return Tier.NONE, []

    if want.family == "CHAIN":
        if want.dims == have.dims:
            return _attr_tier(want, have, ["strands"], close_keys={"strands"})
        if frozenset({want.dims, have.dims}) not in CHAIN_CLOSE_PAIRS:
            return Tier.NONE, []
        sa, sb = want.attr("strands"), have.attr("strands")
        if sa and sb and sa != sb:
            return Tier.NONE, []
        reasons = [Reason("chain_iso_ansi", {"want": want.dims, "have": have.dims})]
        if not (sa and sb):
            reasons.append(Reason("strands_unknown", {"want": sa or "?", "have": sb or "?"}))
        return Tier.CLOSE, reasons

    if want.dims != have.dims:
        return Tier.NONE, []

    if want.family == "BRG-DGBB":
        return _bearing_tier(want, have)
    if want.family == "SEAL-RSS":
        return _attr_tier(want, have, ["profile", "mat"], close_keys=set())
    if want.family == "VBELT":
        return Tier.EXACT, []
    return Tier.NONE, []


def _attr_tier(want: Spec, have: Spec, keys: list[str], close_keys: set[str]) -> tuple[Tier, list[Reason]]:
    tier = Tier.EXACT
    reasons: list[Reason] = []
    for k in keys:
        a, b = want.attr(k), have.attr(k)
        if a == b:
            continue
        if a is None or b is None:
            reasons.append(Reason(f"{k}_unknown", {"want": a or "?", "have": b or "?"}))
            tier = _worse(tier, Tier.EQUIVALENT)
        else:
            reasons.append(Reason(f"{k}_differs", {"want": a, "have": b}))
            tier = _worse(tier, Tier.CLOSE if k in close_keys else Tier.EQUIVALENT)
    return tier, reasons


def _bearing_tier(want: Spec, have: Spec) -> tuple[Tier, list[Reason]]:
    tier = Tier.EXACT
    reasons: list[Reason] = []

    sa, sb = want.attr("seal"), have.attr("seal")
    if sa != sb:
        if sa is None or sb is None:
            reasons.append(Reason("seal_unknown", {"want": sa or "?", "have": sb or "?"}))
            tier = _worse(tier, Tier.EQUIVALENT)
        elif {sa, sb} == {"contact2", "noncontact2"}:
            reasons.append(Reason("seal_contact_vs_noncontact", {"want": sa, "have": sb}))
            tier = _worse(tier, Tier.CLOSE)
        else:
            reasons.append(Reason("seal_differs", {"want": sa, "have": sb}))
            tier = _worse(tier, Tier.EQUIVALENT)

    ca, cb = want.attr("clr"), have.attr("clr")
    if ca != cb:
        if ca is None or cb is None:
            reasons.append(Reason("clearance_unknown", {"want": ca or "?", "have": cb or "?"}))
            tier = _worse(tier, Tier.EQUIVALENT)
        elif {ca, cb} == {"CM", "C3"}:
            reasons.append(Reason("clearance_cm_c3", {"want": ca, "have": cb}))
            tier = _worse(tier, Tier.EQUIVALENT)
        else:
            reasons.append(Reason("clearance_differs", {"want": ca, "have": cb}))
            tier = _worse(tier, Tier.CLOSE)

    xa, xb = want.attr("x"), have.attr("x")
    if xa != xb:
        reasons.append(Reason("extra_suffix", {"want": xa or "-", "have": xb or "-"}))
        tier = _worse(tier, Tier.EQUIVALENT)

    for flagged in (want, have):
        if flagged.attr("flag") == "llb":
            reasons.append(Reason("llb_conflict", {}))
            tier = _worse(tier, Tier.EQUIVALENT)
            break
    return tier, reasons


def _worse(a: Tier, b: Tier) -> Tier:
    return a if TIER_ORDER[a] >= TIER_ORDER[b] else b
