"""Yantrasetu server package. Loads server/.env (never committed) for secrets such as
ANTHROPIC_API_KEY and TELEGRAM_BOT_TOKEN; real environment variables win."""

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
