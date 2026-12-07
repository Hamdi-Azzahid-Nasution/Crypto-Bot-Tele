
from collector.binance_rest import BinanceRESTClient
from database.repository import CryptoRepository


# ============================================================
# CONFIGURATION
# ============================================================

TIMEFRAMES = ["5m", "15m", "1h"]

CANDLE_LIMIT = 200

TARGET_EXCHANGE = "BINANCE"


# ============================================================
# HISTORICAL DATA COLLECTOR
# ============================================================

def collect_initial_history():

    repository = CryptoRepository()

    # ========================================================
    # 1. GET ACTIVE CRYPTOCURRENCIES
    # ========================================================

    all_symbols = repository.list_symbols(active_only=True)

    # Hanya mengambil cryptocurrency dari Binance
    symbols = [
        item for item in all_symbols
        if item["exchange"].upper() == TARGET_EXCHANGE
    ]

    if not symbols:
        raise RuntimeError(
            "Tidak ada cryptocurrency aktif "
            f"pada exchange {TARGET_EXCHANGE}."
        )

    # Jumlah kombinasi pair dan timeframe
    expected_combinations = (
        len(symbols) * len(TIMEFRAMES)
    )

    print("=" * 65)
    print("HISTORICAL MARKET DATA COLLECTION")
    print("=" * 65)

    print(f"Exchange      : {TARGET_EXCHANGE}")
    print(f"Total symbols : {len(symbols)}")
    print(f"Timeframes    : {TIMEFRAMES}")
    print(f"Candle limit  : {CANDLE_LIMIT}")
    print(f"Expected jobs : {expected_combinations}")

    # ========================================================
    # 2. INITIALIZE COUNTERS
    # ========================================================

    total_upserted = 0

    total_closed = 0
    total_open = 0

    successful_combinations = 0

    failures = []

    # ========================================================
    # 3. CONNECT TO BINANCE
    # ========================================================

    with BinanceRESTClient() as binance:

        for symbol_data in symbols:

            symbol = symbol_data["symbol"]
            symbol_id = symbol_data["id"]

            print("\n" + "=" * 65)
            print(f"PROCESSING {symbol}")
            print("=" * 65)

            # =================================================
            # 4. VALIDATE SYMBOL
            # =================================================

            try:

                info = binance.get_symbol_info(symbol)

                if (
                    info["status"] != "TRADING"
                    or not info["is_spot_allowed"]
                ):

                    reason = (
                        f"{symbol} tidak aktif "
                        "untuk Binance Spot Trading."
                    )

                    print(f"SKIPPED: {reason}")

                    # Satu simbol memiliki dua timeframe.
                    # Tandai keduanya sebagai gagal.
                    for timeframe in TIMEFRAMES:

                        failures.append({
                            "item": f"{symbol}-{timeframe}",
                            "reason": reason
                        })

                    continue

            except Exception as error:

                reason = str(error)

                print(
                    f"SYMBOL VALIDATION FAILED: {reason}"
                )

                for timeframe in TIMEFRAMES:

                    failures.append({
                        "item": f"{symbol}-{timeframe}",
                        "reason": reason
                    })

                continue

            # =================================================
            # 5. COLLECT EACH TIMEFRAME
            # =================================================

            for timeframe in TIMEFRAMES:

                combination = f"{symbol}-{timeframe}"

                print(
                    f"\nFetching {combination}..."
                )

                try:

                    # -----------------------------------------
                    # FETCH CANDLES
                    # -----------------------------------------

                    candles = binance.get_klines(
                        symbol=symbol,
                        interval=timeframe,
                        limit=CANDLE_LIMIT
                    )

                    if not candles:

                        raise RuntimeError(
                            "Binance tidak mengembalikan "
                            "data candlestick."
                        )

                    # -----------------------------------------
                    # VALIDATE RETURNED DATA
                    # -----------------------------------------

                    for candle in candles:

                        if candle["symbol"] != symbol:
                            raise ValueError(
                                "Symbol candle tidak sesuai."
                            )

                        if candle["timeframe"] != timeframe:
                            raise ValueError(
                                "Timeframe candle tidak sesuai."
                            )

                    # Memeriksa urutan candle
                    open_times = [
                        candle["open_time"]
                        for candle in candles
                    ]

                    if open_times != sorted(open_times):
                        raise ValueError(
                            "Urutan candle tidak kronologis."
                        )

                    # Informasi jika Binance memberikan
                    # kurang dari jumlah yang diminta
                    if len(candles) < CANDLE_LIMIT:

                        print(
                            "WARNING: Jumlah candle yang diterima "
                            "lebih sedikit dari target."
                        )

                    # -----------------------------------------
                    # COUNT CLOSED AND OPEN CANDLES
                    # -----------------------------------------

                    closed_count = sum(
                        1 for candle in candles
                        if candle["is_closed"]
                    )

                    open_count = sum(
                        1 for candle in candles
                        if not candle["is_closed"]
                    )

                    # -----------------------------------------
                    # SAVE TO POSTGRESQL
                    # -----------------------------------------

                    upserted = repository.upsert_candles(
                        symbol_id=symbol_id,
                        candles=candles
                    )

                    if upserted != len(candles):

                        raise RuntimeError(
                            "Jumlah data UPSERT tidak sesuai "
                            "dengan jumlah candle."
                        )

                    # -----------------------------------------
                    # UPDATE COUNTERS
                    # -----------------------------------------

                    total_upserted += upserted

                    total_closed += closed_count
                    total_open += open_count

                    successful_combinations += 1

                    # -----------------------------------------
                    # DISPLAY RESULT
                    # -----------------------------------------

                    print(
                        f"Received candles : {len(candles)}"
                    )

                    print(
                        f"Upserted candles : {upserted}"
                    )

                    print(
                        f"Closed candles   : {closed_count}"
                    )

                    print(
                        f"Open candles     : {open_count}"
                    )

                    print("Status: SUCCESS")

                except Exception as error:

                    print(
                        f"FAILED {combination}: {error}"
                    )

                    failures.append({
                        "item": combination,
                        "reason": str(error)
                    })

    # ========================================================
    # 6. COLLECTION SUMMARY
    # ========================================================

    failed_combinations = len(failures)

    print("\n" + "=" * 65)
    print("HISTORICAL COLLECTION SUMMARY")
    print("=" * 65)

    print(f"Exchange                 : {TARGET_EXCHANGE}")

    print(f"Total symbols            : {len(symbols)}")

    print(f"Expected combinations    : {expected_combinations}")

    print(f"Successful combinations  : {successful_combinations}")

    print(f"Failed combinations      : {failed_combinations}")

    print(f"Total upserted candles   : {total_upserted}")

    print(f"Closed candles           : {total_closed}")

    print(f"Open candles             : {total_open}")

    # ========================================================
    # 7. DISPLAY FAILURES
    # ========================================================

    if failures:

        print("\nFAILED ITEMS:")

        for failure in failures:

            print(
                f"- {failure['item']}: "
                f"{failure['reason']}"
            )

    print("=" * 65)

    # ========================================================
    # 8. FINAL STATUS
    # ========================================================

    success = (
        successful_combinations == expected_combinations
        and failed_combinations == 0
    )

    if success:

        print(
            "\nHISTORICAL COLLECTION COMPLETED SUCCESSFULLY!"
        )

    else:

        print(
            "\nHISTORICAL COLLECTION COMPLETED WITH ERRORS."
        )

    return success


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    success = collect_initial_history()

    if not success:
        raise SystemExit(1)
