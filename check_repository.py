
from database.repository import CryptoRepository


def main():

    repository = CryptoRepository()

    # ============================================
    # 1. READ: Mengambil daftar cryptocurrency
    # ============================================

    print("\n1. READ SYMBOLS")

    symbols = repository.list_symbols()

    for symbol in symbols:
        print(
            f"{symbol['symbol']} | "
            f"Active: {symbol['is_active']}"
        )

    print(f"Total cryptocurrency: {len(symbols)}")


    # ============================================
    # 2. CREATE: Membuat data pengujian
    # ============================================

    print("\n2. CREATE TEST SYMBOL")

    test_symbol = repository.upsert_symbol(
        exchange="LOCAL_TEST",
        symbol="ZZTESTUSDT",
        base_asset="ZZTEST",
        quote_asset="USDT",
        is_active=True
    )

    print("Created:", test_symbol["symbol"])


    try:

        # ========================================
        # 3. READ: Mengambil data pengujian
        # ========================================

        print("\n3. READ TEST SYMBOL")

        result = repository.get_symbol(
            "ZZTESTUSDT",
            exchange="LOCAL_TEST"
        )

        print("Found:", result["symbol"])


        # ========================================
        # 4. UPDATE: Mengubah status
        # ========================================

        print("\n4. UPDATE TEST SYMBOL")

        updated = repository.update_symbol_status(
            "ZZTESTUSDT",
            False,
            exchange="LOCAL_TEST"
        )

        if updated is None:
           print("UPDATE FAILED: Record tidak ditemukan!")
        else:
            print("Updated symbol:", updated["symbol"])
            print("Updated status:", updated["is_active"])
        assert updated["is_active"] is False


    finally:

        # ========================================
        # 5. DELETE: Membersihkan data pengujian
        # ========================================

        print("\n5. DELETE TEST SYMBOL")

        deleted = repository.delete_symbol(
            "ZZTESTUSDT",
            exchange="LOCAL_TEST"
        )

        print("Deleted:", deleted)


    # ============================================
    # 6. Verifikasi data produksi tetap 5 koin
    # ============================================

    print("\n6. FINAL SYMBOL CHECK")

    final_symbols = repository.list_symbols()

    print(
        "Total active production symbols:",
        len(final_symbols)
    )

    print("\nREPOSITORY TEST FINISHED")


if __name__ == "__main__":
    main()
