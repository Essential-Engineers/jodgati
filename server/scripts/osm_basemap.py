"""Build the static network base map from OpenStreetMap tiles, once.

Usage (from server/): uv run --with pillow python scripts/osm_basemap.py [zoom] [width] [height]

Fetches the handful of standard OSM tiles around the industrial areas in core/areas.py,
stitches and crops them, and writes web/public/nagpur-map.png plus the projection in
jodgati/data/nagpur_map.json so the app can place area markers. Nothing is fetched at
runtime. Map data and tiles (c) OpenStreetMap contributors, ODbL; the app shows that credit.
Tile policy: https://operations.osmfoundation.org/policies/tiles/ (light, one-off use).
"""

from __future__ import annotations

import io
import json
import math
import sys
import time
from pathlib import Path

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jodgati.core.areas import AREAS

ROOT = Path(__file__).resolve().parents[2]
PNG = ROOT / "web" / "public" / "nagpur-map.png"
META = ROOT / "server" / "jodgati" / "data" / "nagpur_map.json"
TILE = 256


def world_px(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """Web Mercator pixel position at this zoom."""
    n = TILE * 2 ** zoom
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def main(zoom: int = 12, width: int = 640, height: int = 640) -> None:
    pts = [world_px(lat, lon, zoom) for lat, lon in AREAS.values()]
    cx = (min(x for x, _ in pts) + max(x for x, _ in pts)) / 2
    cy = (min(y for _, y in pts) + max(y for _, y in pts)) / 2
    left, top = round(cx - width / 2), round(cy - height / 2)
    for x, y in pts:
        assert 30 < x - left < width - 30 and 30 < y - top < height - 30, "areas do not fit; lower the zoom"
    canvas = Image.new("RGB", (width, height))
    headers = {"User-Agent": "static-basemap-script/1.0 (one-off build)"}
    with httpx.Client(headers=headers, timeout=20) as client:
        for tx in range(left // TILE, (left + width - 1) // TILE + 1):
            for ty in range(top // TILE, (top + height - 1) // TILE + 1):
                r = client.get(f"https://tile.openstreetmap.org/{zoom}/{tx}/{ty}.png")
                r.raise_for_status()
                canvas.paste(Image.open(io.BytesIO(r.content)).convert("RGB"), (tx * TILE - left, ty * TILE - top))
                time.sleep(0.5)  # be gentle with the volunteer-run tile servers
    PNG.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(PNG, optimize=True)
    META.write_text(json.dumps({"zoom": zoom, "left": left, "top": top, "width": width, "height": height,
                                "credit": "© OpenStreetMap contributors"}, indent=1) + "\n", encoding="utf-8")
    print("wrote", PNG, PNG.stat().st_size // 1024, "KB and", META)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
