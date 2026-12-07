
import asyncio

from telegram import Bot

from config import TELEGRAM_BOT_TOKEN


async def main():

    # ==============================================
    # 1. VALIDATE TOKEN CONFIGURATION
    # ==============================================

    if not TELEGRAM_BOT_TOKEN:

        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN tidak ditemukan. "
            "Periksa file .env dan config.py."
        )

    print("=" * 60)
    print("TELEGRAM BOT API CONNECTION TEST")
    print("=" * 60)

    # ==============================================
    # 2. CONNECT TO TELEGRAM
    # ==============================================

    try:

        async with Bot(
            token=TELEGRAM_BOT_TOKEN
        ) as bot:

            # ======================================
            # 3. GET BOT INFORMATION
            # ======================================

            bot_info = await bot.get_me()

            print("\nConnection: SUCCESS")

            print("\nBOT INFORMATION")
            print("-" * 60)

            print(f"Bot ID       : {bot_info.id}")
            print(f"Bot Name     : {bot_info.first_name}")
            print(f"Bot Username : @{bot_info.username}")
            print(f"Can Join Group: {bot_info.can_join_groups}")
            print(f"Can Read Group Messages: {bot_info.can_read_all_group_messages}")

            print("-" * 60)

            print("\nTELEGRAM BOT CONNECTION TEST SUCCESSFUL!")

    except Exception as error:

        print("\nTELEGRAM CONNECTION FAILED")

        print(f"Error: {error}")

        raise


if __name__ == "__main__":

    asyncio.run(main())
