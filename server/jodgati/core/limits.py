"""Rolling limits persisted across restarts."""
import datetime as dt
import hashlib

from fastapi import HTTPException
from sqlalchemy import delete, func, select

from .models import LimitEntry, SessionLocal


def consume(*limits: tuple[str, int, int]):
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    with SessionLocal.begin() as s:
        s.execute(delete(LimitEntry).where(LimitEntry.expires_at <= now))
        for name, maximum, seconds in limits:
            bucket = hashlib.sha256(name.encode()).hexdigest()
            count = s.scalar(select(func.count()).select_from(LimitEntry).filter_by(bucket=bucket))
            if count >= maximum:
                raise HTTPException(429, "Too many attempts. Please try again later.")
            s.add(LimitEntry(bucket=bucket, expires_at=now + dt.timedelta(seconds=seconds)))
