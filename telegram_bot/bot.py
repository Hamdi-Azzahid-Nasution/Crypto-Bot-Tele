
import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import TELEGRAM_BOT_TOKEN


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# ============================================================
# COMMAND: /start
# ============================================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    message = (
        "Halo! Selamat datang di Crypto Signal Bot.\n\n"
        "Bot ini digunakan untuk memantau "
        "pergerakan cryptocurrency Binance Spot.\n\n"

        "Pair yang dipantau:\n"
        "• BTCUSDT\n"
        "• ETHUSDT\n"
        "• SOLUSDT\n"
        "• XRPUSDT\n"
        "• BNBUSDT\n\n"

        "Timeframe:\n"
        "• 15 menit — timeframe utama\n"
        "• 1 jam — konfirmasi tren\n\n"

        "Gunakan /help untuk melihat daftar perintah."
    )

    await update.effective_message.reply_text(message)


# ============================================================
# COMMAND: /help
# ============================================================

async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    message = (
        "DAFTAR PERINTAH CRYPTO SIGNAL BOT\n\n"

        "/start - Menampilkan pesan selamat datang\n"
        "/help - Menampilkan daftar perintah\n"
        "/chatid - Menampilkan Telegram Chat ID\n\n"

        "Notifikasi otomatis tersedia untuk sinyal "
        "BUY dan SELL."
    )

    await update.effective_message.reply_text(message)


# ============================================================
# COMMAND: /chatid
# ============================================================

async def chatid_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    chat = update.effective_chat

    if chat is None:
        return

    message = (
        "TELEGRAM CHAT ID\n\n"
        f"{chat.id}\n\n"
        "Masukkan angka tersebut ke TELEGRAM_CHAT_ID "
        "di file .env."
    )

    await update.effective_message.reply_text(message)


# ============================================================
# HANDLE NORMAL TEXT
# ============================================================

async def handle_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.effective_message.reply_text(
        "Pesan berhasil diterima!\n\n"
        "Gunakan /help untuk melihat perintah yang tersedia."
    )


# ============================================================
# MAIN APPLICATION
# ============================================================

def main():

    if not TELEGRAM_BOT_TOKEN:

        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN tidak ditemukan. "
            "Periksa konfigurasi .env."
        )

    application = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .build()
    )

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("help", help_command)
    )

    application.add_handler(
        CommandHandler("chatid", chatid_command)
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_text
        )
    )

    logger.info(
        "Crypto Signal Telegram Bot is starting..."
    )

    application.run_polling()


if __name__ == "__main__":
    main()
