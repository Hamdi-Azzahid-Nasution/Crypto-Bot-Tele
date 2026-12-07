
import logging

from telegram_bot.notifier import TelegramNotifier


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def main():

    notifier = TelegramNotifier()

    if not notifier.enabled:

        raise RuntimeError(
            "Telegram notifier belum aktif. "
            "Periksa TELEGRAM_BOT_TOKEN dan TELEGRAM_CHAT_ID "
            "di file .env."
        )

    message = (
        "✅ TEST NOTIFIKASI CRYPTO SIGNAL BOT\n\n"
        "Pengujian pengiriman pesan berhasil.\n\n"
        "Bot siap untuk diintegrasikan dengan "
        "sistem sinyal cryptocurrency."
    )

    success = notifier.send_text_sync(message)

    if success:

        print("=" * 60)
        print("TEST NOTIFICATION: SUCCESS")
        print("=" * 60)

    else:

        raise RuntimeError(
            "Pengiriman notifikasi gagal. "
            "Periksa log untuk mengetahui penyebabnya."
        )


if __name__ == "__main__":
    main()
