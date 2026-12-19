"""Turn specs, tiers and reasons into user-language text. Part numbers and sizes stay
in Latin script (LO-2)."""

from __future__ import annotations

from ..ident.parsers import dims_text, display
from ..ident.spec import Spec
from .i18n import strings, t


def part_label(lang: str, spec_id: str) -> str:
    from ..ident.spares import FASTENERS

    fam = Spec.parse(spec_id).family
    name = display(spec_id)
    if fam in FASTENERS or fam == "OEM":
        return name
    for prefix in ("Oil seal ", "V-belt ", "Chain "):
        if name.startswith(prefix):
            name = name[len(prefix):]
    dims = dims_text(spec_id)
    fam_word = t(lang, f"fam.{fam}")
    return f"{fam_word} {name}" + (f" ({dims})" if dims and fam == "BRG-DGBB" else "")


def _val(lang: str, v: str) -> str:
    key = f"val.{v}"
    return strings(lang).get(key) or strings("en").get(key) or v


def reason_text(lang: str, reason: dict) -> str:
    params = {k: _val(lang, str(v)) for k, v in (reason.get("params") or {}).items()}
    return t(lang, f"reason.{reason['code']}", **params)


def reasons_text(lang: str, reasons: list[dict]) -> str:
    return "; ".join(reason_text(lang, r) for r in reasons)


def tier_label(lang: str, tier: str) -> str:
    return t(lang, f"tier.{tier}")


def urgency_label(lang: str, urgency: str) -> str:
    return t(lang, f"urg.{urgency}")


def btn(lang: str, key: str, data: str) -> dict:
    return {"label": t(lang, key), "data": data}
