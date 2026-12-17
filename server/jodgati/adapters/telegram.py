"""Telegram adapter (M7). Long polling, so no public URL is needed.

Set TELEGRAM_BOT_TOKEN in the environment (or server/.env). Each phone links to a
demo persona with /start u<user_id> (deep link: t.me/<bot>?start=u1) or /link <user_id>.
Inbound messages go through the same conversation engine as the web simulator;
outbound messages are delivered from the Outbox, so the simulator mirrors them.
"""

from __future__ import annotations

import asyncio
import os

from sqlalchemy import select

from ..core import clock
from ..core.events import log
from ..core.models import DATA_DIR, Outbox, User

_app = None
_task = None


def _token() -> str | None:
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if tok:
        return tok.strip()
    env = DATA_DIR.parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip() or None
    return None


async def start_if_configured() -> None:
    global _app, _task
    if os.getenv("BOT_MODE", "off") == "off":
        return
    tok = _token()
    if not tok:
        print("telegram: TELEGRAM_BOT_TOKEN not set, adapter off (web simulator still works)")
        return
    from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

    _app = Application.builder().token(tok).build()
    _app.add_handler(CommandHandler(["start", "link"], _on_start))
    _app.add_handler(CallbackQueryHandler(_on_callback))
    _app.add_handler(MessageHandler(filters.PHOTO, _on_photo))
    _app.add_handler(MessageHandler(filters.TEXT, _on_text))
    await _app.initialize()
    await _app.start()
    await _app.updater.start_polling(drop_pending_updates=True)
    _task = asyncio.create_task(_deliver_loop())
    print("telegram: polling started")


async def stop() -> None:
    global _app, _task
    if os.getenv("BOT_MODE", "off") == "off":
        return
    if _task:
        _task.cancel()
    if _app:
        await _app.updater.stop()
        await _app.stop()
        await _app.shutdown()
    _app = _task = None


def _db():
    from ..api.main import db

    return db()


def _user_for_chat(s, chat_id: int) -> User | None:
    return s.scalars(select(User).where(User.tg_chat_id == str(chat_id))).first()


async def _on_start(update, context) -> None:
    chat_id = update.effective_chat.id
    arg = (context.args[0] if context.args else "").lstrip("u")
    reply = None

    def work():
        nonlocal reply
        from ..convo.engine import handle

        with _db() as s:
            if arg.isdigit():
                u = s.get(User, int(arg))
                if u is None:
                    reply = "Unknown link code."
                    return
                for other in s.scalars(select(User).where(User.tg_chat_id == str(chat_id))).all():
                    other.tg_chat_id = None
                    other.channel = "sim"
                u.tg_chat_id, u.channel = str(chat_id), "telegram"
                for ob in s.scalars(select(Outbox).where(Outbox.user_id == u.id, Outbox.delivered_at.is_(None))):
                    ob.delivered_at = clock.now()  # do not flood the phone with history
                log(s, "user", u.id, "LINKED_TELEGRAM")
                handle(s, u, {"text": "/start"})
                return
            u = _user_for_chat(s, chat_id) or _new_user(s, update, chat_id)
            handle(s, u, {"text": "/start"})

    await asyncio.to_thread(work)
    if reply:
        await update.effective_chat.send_message(reply)


async def _inbound(update, msg: dict) -> None:
    chat_id = update.effective_chat.id
    linked = True

    def work():
        nonlocal linked
        from ..convo.engine import handle

        with _db() as s:
            u = _user_for_chat(s, chat_id)
            if u is None:
                u = _new_user(s, update, chat_id)
                handle(s, u, {"text": "/start"})
                return
            log(s, "user", u.id, "INBOUND", text=msg.get("text") or msg.get("caption"), data=msg.get("data"),
                photo=os.path.basename(msg["photo"]) if msg.get("photo") else None)
            handle(s, u, msg)

    await asyncio.to_thread(work)
    if not linked:
        await update.effective_chat.send_message("Send /start to begin.")


def _new_user(s, update, chat_id: int) -> User:
    """Unknown chat: create a user with no member; the engine starts the join flow (ON-2)."""
    tg = update.effective_user
    u = User(member_id=None, name=(tg.full_name if tg else None) or "New user", lang="en", roles=[],
             channel="telegram", tg_chat_id=str(chat_id), created_at=clock.now())
    s.add(u)
    s.flush()
    log(s, "user", u.id, "LINKED_TELEGRAM", new=True)
    return u


async def _on_text(update, context) -> None:
    await _inbound(update, {"text": update.message.text})


async def _on_callback(update, context) -> None:
    q = update.callback_query
    await q.answer()
    await _inbound(update, {"data": q.data})


async def _on_photo(update, context) -> None:
    photo = update.message.photo[-1]  # largest size
    f = await photo.get_file()
    path = DATA_DIR / "uploads" / f"tg_{photo.file_unique_id}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    await f.download_to_drive(custom_path=str(path))
    from ..vision import llm

    await asyncio.to_thread(llm.run, "markings", str(path))  # slow call outside the DB lock
    await _inbound(update, {"photo": str(path), "caption": update.message.caption or ""})


async def _deliver_loop() -> None:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    while True:
        await asyncio.sleep(0.8)
        try:
            pending = await asyncio.to_thread(_pending)
            for ob_id, chat_id, text, buttons in pending:
                markup = None
                if buttons:
                    markup = InlineKeyboardMarkup(
                        [[InlineKeyboardButton(b["label"], callback_data=b["data"]) for b in row] for row in buttons]
                    )
                try:
                    await _app.bot.send_message(chat_id=int(chat_id), text=text, reply_markup=markup)
                except Exception as e:  # keep going; mark delivered to avoid a resend storm
                    print("telegram send failed:", e)
                await asyncio.to_thread(_mark, ob_id)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print("telegram deliver loop:", e)


def _pending():
    with _db() as s:
        rows = s.execute(
            select(Outbox.id, User.tg_chat_id, Outbox.text, Outbox.buttons)
            .join(User, User.id == Outbox.user_id)
            .where(User.channel == "telegram", User.tg_chat_id.is_not(None), Outbox.delivered_at.is_(None))
            .order_by(Outbox.id)
            .limit(30)
        ).all()
        return [tuple(r) for r in rows]


def _mark(ob_id: int) -> None:
    with _db() as s:
        ob = s.get(Outbox, ob_id)
        if ob:
            ob.delivered_at = clock.now()
