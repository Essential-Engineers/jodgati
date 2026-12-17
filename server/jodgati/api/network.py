"""Only public area centres and active supplier counts leave this service.

The base map is a static OpenStreetMap picture built once by scripts/osm_basemap.py and
served with the web app, so no map service is called at runtime and no key is needed.
"""
import json
import math
from pathlib import Path

from fastapi import APIRouter
from sqlalchemy import func, select

from ..core.areas import AREAS
from ..core.models import Member, SessionLocal
from .access import _actor

router = APIRouter(prefix="/api/network")
MAP = json.loads((Path(__file__).resolve().parents[1] / "data" / "nagpur_map.json").read_text(encoding="utf-8"))


def map_position(lat: float, lon: float) -> tuple[float, float]:
    """Percent position on the base map (Web Mercator, same maths as the build script)."""
    n = 256 * 2 ** MAP["zoom"]
    s = math.sin(math.radians(lat))
    x = (lon + 180) / 360 * n - MAP["left"]
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n - MAP["top"]
    return round(100 * x / MAP["width"], 2), round(100 * y / MAP["height"], 2)


@router.get("")
def network():
    actor = _actor.get()
    with SessionLocal() as s:
        counts = dict(s.execute(select(Member.area, func.count(Member.id)).where(
            Member.id != actor["member_id"], Member.status == "active", Member.vouched_by.is_not(None)
        ).group_by(Member.area)).all())
    areas = []
    for area, (lat, lon) in AREAS.items():
        x, y = map_position(lat, lon)
        areas.append({"area": area, "count": counts.get(area, 0), "lat": lat, "lon": lon, "x": x, "y": y})
    return {"home": actor["area"], "areas": areas,
            "map": {"src": "/nagpur-map.png", "width": MAP["width"], "height": MAP["height"], "credit": MAP["credit"]}}
