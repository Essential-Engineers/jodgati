"""Simulated clock (SRS AD-3, BC-10). now() = real time + offset, optionally sped up.
All business code must call clock.now(), never datetime.now()."""

from __future__ import annotations

import datetime as dt
import threading

_lock = threading.Lock()
_state = {"offset": 0.0, "speed": 1.0, "base_real": None}


def _real() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(tzinfo=None)


def now() -> dt.datetime:
    with _lock:
        real = _real()
        base = _state["base_real"] or real
        elapsed = (real - base).total_seconds()
        return base + dt.timedelta(seconds=elapsed * _state["speed"] + _state["offset"])


def advance(minutes: float) -> dt.datetime:
    with _lock:
        _state["offset"] += minutes * 60
    return now()


def set_speed(speed: float) -> None:
    """Change speed without a jump: fold elapsed sped-up time into the offset."""
    current = now()
    with _lock:
        real = _real()
        _state["base_real"] = real
        _state["offset"] = (current - real).total_seconds()
        _state["speed"] = max(0.0, float(speed))


def reset() -> None:
    with _lock:
        _state.update(offset=0.0, speed=1.0, base_real=None)


def state() -> dict:
    return {"now": now().isoformat(), "offset_min": round(_state["offset"] / 60, 2), "speed": _state["speed"]}


IST = dt.timedelta(hours=5, minutes=30)


def ist(t: dt.datetime | None = None) -> dt.datetime:
    """Cluster local time (naive IST) for a naive-UTC instant."""
    return (t or now()) + IST


def set_to(target_utc: dt.datetime) -> dt.datetime:
    """Jump the simulated clock to a given naive-UTC instant (speed kept)."""
    with _lock:
        real = _real()
        _state["base_real"] = real
        _state["offset"] = (target_utc - real).total_seconds()
    return now()


def working_morning(from_utc: dt.datetime | None = None) -> dt.datetime:
    """11:00 IST today if today is Mon-Sat, else next Monday. Returned as naive UTC."""
    local = ist(from_utc)
    day = local.replace(hour=11, minute=0, second=0, microsecond=0)
    while day.weekday() == 6:
        day += dt.timedelta(days=1)
    return day - IST


def next_sunday_night(from_utc: dt.datetime | None = None) -> dt.datetime:
    local = ist(from_utc)
    day = local.replace(hour=22, minute=0, second=0, microsecond=0)
    day += dt.timedelta(days=(6 - day.weekday()) % 7)
    if day <= local:
        day += dt.timedelta(days=7)
    return day - IST
