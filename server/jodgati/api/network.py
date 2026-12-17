"""Only public area centres and active supplier counts leave this service."""
import logging
import os

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, select

from ..core.areas import AREAS
from ..core.limits import consume
from ..core.models import Member, SessionLocal
from .access import _actor

router = APIRouter(prefix="/api/network")
# HTTPX logs the full request URL at INFO and the Maps URL includes a server secret.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@router.get("")
def network():
    actor = _actor.get()
    with SessionLocal() as s:
        counts = dict(s.execute(select(Member.area, func.count(Member.id)).where(
            Member.id != actor["member_id"], Member.status == "active", Member.vouched_by.is_not(None)
        ).group_by(Member.area)).all())
    return {"home": actor["area"], "areas": [
        {"area": area, "count": counts.get(area, 0)} for area in AREAS
    ]}


def fetch_map(params):
    with httpx.Client(timeout=5, trust_env=False) as client:
        return client.get("https://maps.googleapis.com/maps/api/staticmap", params=params)


@router.get("/map")
def area_map(request: Request):
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    unavailable = HTTPException(503, "Map unavailable. Use the area list.")
    if not key:
        raise unavailable
    actor = _actor.get()
    ip = request.client.host if request.client else "unknown"
    consume((f"map:user:{actor['user_id']}", 12, 600), (f"map:ip:{ip}", 60, 600))
    data = network()
    params = [("size", "640x360"), ("scale", "2"), ("format", "png"), ("key", key)]
    params.append(("visible", "|".join(f"{lat},{lng}" for lat, lng in AREAS.values())))
    for row in data["areas"]:
        area = row["area"]
        lat, lng = AREAS[area]
        if area == data["home"] or row["count"]:
            color = "blue" if area == data["home"] else "green"
            params.append(("markers", f"color:{color}|{lat},{lng}"))
    try:
        result = fetch_map(params)
    except (httpx.HTTPError, OSError):
        raise unavailable from None
    if (result.status_code != 200 or "x-staticmap-api-warning" in result.headers
            or result.headers.get("content-type", "").split(";")[0] != "image/png"
            or not result.content.startswith(b"\x89PNG\r\n\x1a\n")):
        raise unavailable
    return Response(result.content, media_type="image/png")
