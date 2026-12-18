"""Claude vision calls with fixture mode (SRS ID-10, ST-2, AD-4).

Every response is stored under vision/fixtures/, keyed by task + image hash, so a
demo can replay it with networking off. Order of lookup:
  1. fixture file for this image (recorded or synthetic demo fixture)
  2. live API call, unless JODGATI_FIXTURES_ONLY=1 or no credentials -> None

The model output is never trusted directly: callers push every string through the
rule-based identification engine, which only accepts table hits.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"
# OpenRouter (OPENROUTER_API_KEY) serves Claude through its Anthropic-compatible endpoint, with
# its own model ids and fallback list; otherwise the Anthropic API is called directly.
OPENROUTER = "https://openrouter.ai/api"  # the SDK appends /v1/messages
OPENROUTER_FALLBACK = os.environ.get("JODGATI_VISION_FALLBACK", "anthropic/claude-sonnet-5.5")
MODEL = os.environ.get("JODGATI_VISION_MODEL") or (
    "anthropic/claude-opus-5.5" if os.environ.get("OPENROUTER_API_KEY") else "claude-opus-5-5")
# Small JSON answers; a tight limit also keeps the credit a gateway reserves per request low.
MAX_TOKENS = {"markings": 1000, "register": 3000}
MAX_SIDE = 1800  # px; keeps uploads small and well under the API image limit
_FAILED: set[str] = set()  # image keys whose live call failed in this process; not retried

SCHEMAS = {
    "markings": {
        "type": "object",
        "properties": {
            "legible": {"type": "boolean"},
            "text": {"type": "string"},
            "part_numbers": {"type": "array", "items": {"type": "string"}},
            "brand": {"type": ["string", "null"]},
        },
        "required": ["legible", "text", "part_numbers", "brand"],
        "additionalProperties": False,
    },
    "register": {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "raw": {"type": "string"},
                        "qty": {"type": ["integer", "null"]},
                        "unit": {"type": ["string", "null"]},
                    },
                    "required": ["raw", "qty", "unit"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["rows"],
        "additionalProperties": False,
    },
}

PROMPTS = {
    "markings": (
        "This is a photo of an industrial spare part (ball bearing, oil seal, V-belt or chain) or its box. "
        "Transcribe the printed or stamped markings exactly as written, including suffixes like 2RS1, ZZ, "
        "LLU, DDU, C3, and seal sizes like 35x52x7 TC. Put each candidate part designation in part_numbers "
        "as written. Do not guess characters you cannot see; if the markings are not readable set legible "
        "to false and leave part_numbers empty. Never estimate sizes from the picture."
    ),
    "register": (
        "This is a photo of a factory store register or stock list, possibly handwritten, in English, Hindi "
        "or Marathi. Return one row per stock line: raw is the item description exactly as written "
        "(keep part numbers, sizes and Devanagari text as written), qty is the quantity as an integer if "
        "clearly written, else null, and unit is the unit word as written (nos, pcs, set, jodi, नग) or null. "
        "Skip headings, totals, dates and signatures. Do not invent rows or correct part numbers."
    ),
}


def image_key(task: str, data: bytes) -> str:
    return f"{task}_{hashlib.sha256(data).hexdigest()[:20]}"


def fixture_path(task: str, data: bytes) -> Path:
    return FIXTURES / f"{image_key(task, data)}.json"


def _prepare(data: bytes, path: str) -> tuple[str, str]:
    """Downscale large photos; return (media_type, base64)."""
    ext = Path(path).suffix.lower()
    media = {".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "image/jpeg")
    try:
        import cv2
        import numpy as np

        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is not None and max(img.shape[:2]) > MAX_SIDE:
            k = MAX_SIDE / max(img.shape[:2])
            img = cv2.resize(img, (int(img.shape[1] * k), int(img.shape[0] * k)), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
            if ok:
                data, media = buf.tobytes(), "image/jpeg"
    except ImportError:
        pass
    return media, base64.standard_b64encode(data).decode("utf-8")


def _live_allowed() -> bool:
    if os.getenv("AI_MODE", "replay") == "replay" or os.getenv("JODGATI_FIXTURES_ONLY") == "1":
        return False
    return bool(os.environ.get("OPENROUTER_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
                or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_PROFILE"))


def run(task: str, image_path: str) -> dict | None:
    """Blocking. Callers on the event loop should run it in a thread *before* taking the DB
    lock (prefetch); the later call inside the lock is then a fixture hit."""
    data = Path(image_path).read_bytes()
    fx = fixture_path(task, data)
    if fx.exists():
        return json.loads(fx.read_text(encoding="utf-8"))["output"]
    key = image_key(task, data)
    if not _live_allowed() or key in _FAILED:
        return None
    out = _call(task, data, image_path)
    if out is None:
        _FAILED.add(key)
    else:
        FIXTURES.mkdir(parents=True, exist_ok=True)
        fx.write_text(json.dumps({"task": task, "model": MODEL, "source": "recorded", "output": out},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _call(task: str, data: bytes, image_path: str) -> dict | None:
    import anthropic

    media, b64 = _prepare(data, image_path)
    key = os.environ.get("OPENROUTER_API_KEY")
    if key:
        client = anthropic.Anthropic(base_url=OPENROUTER, api_key=key, timeout=30.0, max_retries=1)
        route = {"extra_body": {"fallbacks": [{"model": OPENROUTER_FALLBACK}]}}
    else:
        client = anthropic.Anthropic(timeout=30.0, max_retries=1)  # a demo cannot wait minutes
        route = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS[task],
            **route,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMAS[task]}},
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}},
                    {"type": "text", "text": PROMPTS[task]},
                ],
            }],
        )
    except anthropic.RateLimitError as e:
        print("vision: rate limited", e.message)
        return None
    except anthropic.APIStatusError as e:
        print(f"vision: API error {e.status_code}: {e.message}")
        return None
    except anthropic.APIConnectionError:
        print("vision: network error, no fixture for this image")
        return None
    if resp.stop_reason == "refusal":
        print("vision: refused", getattr(resp.stop_details, "category", None))
        return None
    text = next((b.text for b in resp.content if b.type == "text"), None)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:  # a gateway may wrap the JSON in a code fence
        start, end = text.find("{"), text.rfind("}")
        try:
            return json.loads(text[start:end + 1]) if start >= 0 else None
        except json.JSONDecodeError:
            return None
