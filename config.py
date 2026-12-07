
import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent

ENV_FILE = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_FILE)

DATABASE_URL = os.getenv("DATABASE_URL")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL tidak ditemukan. "
        "Periksa file .env"
    )


APP_ENV = os.getenv("APP_ENV", "development")
TIMEZONE = os.getenv("TIMEZONE", "Asia/Jakarta")

BINANCE_REST_BASE_URL = os.getenv(
    "BINANCE_REST_BASE_URL",
    "https://data-api.binance.vision"
)

BINANCE_WS_BASE_URL = os.getenv(
    "BINANCE_WS_BASE_URL",
    "wss://data-stream.binance.vision:443"
)
