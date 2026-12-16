"""Append-only event log (AN-6, NF-10)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from . import clock
from .models import Event


def log(s: Session, entity: str, entity_id: int, type_: str, **payload) -> Event:
    ev = Event(entity=entity, entity_id=entity_id, type=type_, payload=payload, at=clock.now())
    s.add(ev)
    return ev
