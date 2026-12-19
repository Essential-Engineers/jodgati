"""Data model (SRS section 4.1). One ORM layer for SQLite and Postgres (NF-12)."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

from sqlalchemy import CheckConstraint, UniqueConstraint, JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATA_DIR = Path(os.environ.get("JODGATI_DATA", Path(__file__).resolve().parents[2] / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR / 'jodgati-accounts.db'}")


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, list: JSON}


class Member(Base):
    __tablename__ = "member"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(20))  # factory | dealer | repair | association
    area: Mapped[str] = mapped_column(String(60))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    prep_min: Mapped[int] = mapped_column(default=10)
    approval_min: Mapped[int] = mapped_column(default=0)
    industry: Mapped[str | None] = mapped_column(String(60))
    categories: Mapped[list] = mapped_column(default=list)  # families a dealer/repair shop handles
    status: Mapped[str] = mapped_column(String(20), default="active")  # pending | active
    vouched_by: Mapped[str | None] = mapped_column(String(60))
    trust: Mapped[float] = mapped_column(Float, default=0.5)
    rs_per_hour: Mapped[int] = mapped_column(Integer, default=0)
    hours: Mapped[dict] = mapped_column(default=dict)  # {"open": "09:00", "close": "18:00", "days": [0..5]}
    is_24x7: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_name: Mapped[str | None] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id"))
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(20))
    lang: Mapped[str] = mapped_column(String(2), default="en")
    roles: Mapped[list] = mapped_column(default=list)  # requester, holder, approver, admin
    channel: Mapped[str] = mapped_column(String(12), default="sim")  # sim | telegram | whatsapp
    tg_chat_id: Mapped[str | None] = mapped_column(String(40), index=True)
    terms_accepted_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    state: Mapped[dict] = mapped_column(default=dict)  # conversation state
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class Account(Base):
    __tablename__ = "account"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(180))
    recovery_hash: Mapped[str] = mapped_column(String(64))
    disabled: Mapped[bool] = mapped_column(default=False)


class LoginSession(Base):
    __tablename__ = "login_session"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("account.user_id"), index=True)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime, index=True)


class LimitEntry(Base):
    __tablename__ = "limit_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    bucket: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime, index=True)


class Alias(Base):
    __tablename__ = "alias"
    raw_norm: Mapped[str] = mapped_column(String(200), primary_key=True)
    spec_id: Mapped[str] = mapped_column(String(120))
    confirmed_count: Mapped[int] = mapped_column(Integer, default=1)
    last_used_at: Mapped[dt.datetime] = mapped_column(DateTime)


class Stock(Base):
    __tablename__ = "stock"
    __table_args__ = (
        CheckConstraint("minimum_keep >= 0 AND reserved_qty >= 0 AND qty >= minimum_keep + reserved_qty"),
    )
    reserved_qty: Mapped[int] = mapped_column(default=0)
    revision: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": revision}
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"), index=True)
    spec_id: Mapped[str] = mapped_column(String(120), index=True)
    family: Mapped[str] = mapped_column(String(20), index=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    minimum_keep: Mapped[int] = mapped_column(Integer, default=0)
    location: Mapped[str | None] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(String(10))  # excel | photo | chat | reply | seed
    raw_texts: Mapped[list] = mapped_column(default=list)
    last_confirmed_at: Mapped[dt.datetime] = mapped_column(DateTime)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class ReviewItem(Base):
    """Rows that could not be parsed safely (ST-2, ST-5). Never saved as stock until fixed."""

    __tablename__ = "review_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"), index=True)
    source: Mapped[str] = mapped_column(String(10))
    raw_text: Mapped[str] = mapped_column(Text)
    qty: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | fixed | dropped
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class StockImport(Base):
    __tablename__ = "stock_import"
    revisions: Mapped[dict] = mapped_column(default=dict)
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"))
    filename: Mapped[str] = mapped_column(String(200))
    mapping: Mapped[dict] = mapped_column(default=dict)
    rows: Mapped[list] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(String(12), default="preview")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class Request(Base):
    __tablename__ = "request"
    __table_args__ = (CheckConstraint("qty > 0"),)
    budget_min: Mapped[int] = mapped_column(default=40)
    needed_by_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    stopped_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    hourly_rate: Mapped[int] = mapped_column(default=0)
    id: Mapped[int] = mapped_column(primary_key=True)
    requester_member_id: Mapped[int] = mapped_column(ForeignKey("member.id"))
    requester_user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    spec_id: Mapped[str] = mapped_column(String(120))
    raw_text: Mapped[str | None] = mapped_column(Text)
    qty: Mapped[int] = mapped_column(Integer, default=1)
    urgency: Mapped[str] = mapped_column(String(12), default="line_down")
    note: Mapped[str | None] = mapped_column(Text)
    photo_ref: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="DRAFT")
    wave: Mapped[int] = mapped_column(Integer, default=0)
    baseline_days: Mapped[float] = mapped_column(Float, default=2.0)
    accepted_deal_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)
    broadcast_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    first_yes_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    accepted_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    delivered_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    hours_saved: Mapped[float | None] = mapped_column(Float)
    rs_saved: Mapped[float | None] = mapped_column(Float)


class Broadcast(Base):
    __tablename__ = "broadcast"
    __table_args__ = (UniqueConstraint("request_id", "member_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("request.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"))
    stock_id: Mapped[int | None] = mapped_column(Integer)
    wave: Mapped[int] = mapped_column(Integer)
    tier: Mapped[str] = mapped_column(String(12))
    reasons: Mapped[list] = mapped_column(default=list)
    score: Mapped[float] = mapped_column(Float, default=0)
    distance_km: Mapped[float] = mapped_column(Float, default=0)
    sent_at: Mapped[dt.datetime] = mapped_column(DateTime)
    reply: Mapped[str | None] = mapped_column(String(12))  # have | no | equivalent
    replied_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    offered_spec_id: Mapped[str | None] = mapped_column(String(120))


class Deal(Base):
    __tablename__ = "deal"
    __table_args__ = (UniqueConstraint("broadcast_id"),)
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    code_hash: Mapped[str | None] = mapped_column(String(64))
    code_issued: Mapped[dt.datetime | None] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(default=0)
    generation: Mapped[int] = mapped_column(default=0)
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("request.id"), index=True)
    broadcast_id: Mapped[int] = mapped_column(ForeignKey("broadcast.id"))
    holder_member_id: Mapped[int] = mapped_column(ForeignKey("member.id"))
    holder_user_id: Mapped[int | None] = mapped_column(Integer)
    type: Mapped[str | None] = mapped_column(String(8))  # sell | borrow | share
    price: Mapped[float | None] = mapped_column(Float)
    due_date: Mapped[dt.datetime | None] = mapped_column(DateTime)
    offered_spec_id: Mapped[str] = mapped_column(String(120))
    tier: Mapped[str] = mapped_column(String(12))
    reasons: Mapped[list] = mapped_column(default=list)
    accepted_by: Mapped[int | None] = mapped_column(Integer)
    accepted_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    authenticity: Mapped[dict] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(16), default="DRAFT")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class HandoffTask(Base):
    __tablename__ = "handoff_task"
    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deal.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # pickup | approval | challan
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[dt.datetime] = mapped_column(DateTime)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime)
    detail: Mapped[dict] = mapped_column(default=dict)


class Unmet(Base):
    __tablename__ = "unmet"
    spec_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    last_requested_at: Mapped[dt.datetime] = mapped_column(DateTime)


class Capture(Base):
    __tablename__ = "capture"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer)
    mode: Mapped[str] = mapped_column(String(12))  # measure | markings | register
    file_ref: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    device_meta: Mapped[dict] = mapped_column(default=dict)
    quality: Mapped[dict] = mapped_column(default=dict)
    result: Mapped[dict] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(12), default="received")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)


class Outbox(Base):
    """Every outbound message, rendered in the user's language. Adapters deliver it."""

    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    params: Mapped[dict] = mapped_column(default=dict)
    text: Mapped[str] = mapped_column(Text)
    buttons: Mapped[list] = mapped_column(default=list)  # [[{"label":..,"data":..}]]
    created_at: Mapped[dt.datetime] = mapped_column(DateTime)
    delivered_at: Mapped[dt.datetime | None] = mapped_column(DateTime)


class Event(Base):
    """Append-only audit log (AN-6, DR-4)."""

    __tablename__ = "event"
    recorded_at: Mapped[dt.datetime] = mapped_column(default=lambda: dt.datetime.now(dt.UTC).replace(tzinfo=None))
    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(20))
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(default=dict)
    at: Mapped[dt.datetime] = mapped_column(DateTime, index=True)


class Setting(Base):
    __tablename__ = "setting"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(default=dict)


engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith(
    "sqlite") else {})
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def is_demo_db() -> bool:
    """The local three-phone demo (JODGATI_DEMO=1) uses its own resettable synthetic database."""
    return os.getenv("JODGATI_DEMO") == "1" and DATABASE_URL.endswith("/jodgati-sim.db")


def init_db(drop: bool = False) -> None:
    if drop:
        test = os.getenv("JODGATI_TEST_DATABASE") == DATABASE_URL and DATABASE_URL.endswith("/tests.db")
        if not (test or is_demo_db()):
            raise RuntimeError("Destructive seeding is restricted to the isolated test database")
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
