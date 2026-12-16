"""Strings live in i18n/{en,hi,mr}.json (LO-1). Missing keys fall back to English."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LANGS = ("en", "hi", "mr")
DIR = Path(__file__).parent / "i18n"


@lru_cache(maxsize=None)
def strings(lang: str) -> dict[str, str]:
    path = DIR / f"{lang}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def t(lang: str, key: str, **params) -> str:
    lang = lang if lang in LANGS else "en"
    s = strings(lang).get(key) or strings("en").get(key) or key
    try:
        return s.format(**params)
    except (KeyError, IndexError):
        return s
