
from database.repository import CryptoRepository
from indicators.engine import calculate_indicators


# ============================================================
# CONFIGURATION
# ============================================================

TIMEFRAMES = ["15m", "1h"]

TARGET_EXCHANGE = "BINANCE"

CANDLE_LIMIT = 200

INDICATOR_VERSION = "1.0"


# ============================================================
# INDICATOR COLLECTOR
# ============================================================

def collect_indicators():

    repository = CryptoRepository()

    # ========================================================
    # 1. GET ACTIVE SYMBOLS
    # ========================================================

    all_symbols = repository.list_symbols(
        active_only=True
    )

    symbols = [
        item for item in all_symbols
        if item["exchange"].upper() == TARGET_EXCHANGE
    ]

    if not symbols:
        raise RuntimeError(
            "Tidak ada cryptocurrency aktif di Binance."
        )

    expected_jobs = len(symbols) * len(TIMEFRAMES)

    total_success = 0
    total_failed = 0

    failures = []

    print("=" * 70)
    print("TECHNICAL INDICATOR COLLECTION")
    print("=" * 70)

    print(f"Exchange      : {TARGET_EXCHANGE}")
    print(f"Total symbols : {len(symbols)}")
    print(f"Timeframes    : {TIMEFRAMES}")
    print(f"Candle limit  : {CANDLE_LIMIT}")
    print(f"Expected jobs : {expected_jobs}")

    # ========================================================
    # 2. PROCESS SYMBOLS
    # ========================================================

    for symbol_data in symbols:

        symbol = symbol_data["symbol"]
        symbol_id = symbol_data["id"]

        print("\n" + "=" * 70)
        print(f"PROCESSING {symbol}")
        print("=" * 70)

        for timeframe in TIMEFRAMES:

            combination = f"{symbol}-{timeframe}"

            print(f"\nAnalyzing {combination}...")

            try:

                # --------------------------------------------
                # GET CLOSED CANDLES
                # --------------------------------------------

                candles = repository.get_candles(
                    symbol_id=symbol_id,
                    timeframe=timeframe,
                    limit=CANDLE_LIMIT,
                    closed_only=True
                )

                if not candles:
                    raise RuntimeError(
                        "Tidak ada candle tertutup."
                    )

                # --------------------------------------------
                # CALCULATE INDICATORS
                # --------------------------------------------

                result = calculate_indicators(
                    candles=candles,
                    symbol=symbol,
                    timeframe=timeframe
                )

                # --------------------------------------------
                # GET INDICATOR VALUES
                # --------------------------------------------

                indicators = result["indicators"]

                # --------------------------------------------
                # SAVE INDICATOR SNAPSHOT
                # --------------------------------------------

                snapshot = repository.upsert_indicator_snapshot(
                    symbol_id=symbol_id,
                    timeframe=timeframe,
                    candle_open_time=result["candle_open_time"],
                    indicators=indicators,
                    score=None,
                    indicator_version=INDICATOR_VERSION
                )

                if snapshot is None:
                    raise RuntimeError(
                        "Snapshot indikator gagal disimpan."
                    )

                # --------------------------------------------
                # MARK CANDLE AS PROCESSED
                # --------------------------------------------

                marked = repository.mark_candle_processed(
                    symbol_id=symbol_id,
                    timeframe=timeframe,
                    open_time=result["candle_open_time"]
                )

                if not marked:
                    raise RuntimeError(
                        "Snapshot tersimpan, tetapi candle "
                        "tidak berhasil ditandai processed."
                    )

                # --------------------------------------------
                # DISPLAY RESULT
                # --------------------------------------------

                print(
                    f"History candles : {result['history_count']}"
                )

                print(
                    f"Latest candle   : {result['candle_open_time']}"
                )

                print(
                    f"Latest price    : {result['close_price']}"
                )

                print(
                    f"EMA 20          : {indicators['ema_20']:.8f}"
                )

                print(
                    f"EMA 50          : {indicators['ema_50']:.8f}"
                )

                print(
                    f"RSI 14          : {indicators['rsi_14']:.8f}"
                )

                print(
                    f"MACD Line       : {indicators['macd_line']:.8f}"
                )

                print(
                    f"MACD Signal     : {indicators['macd_signal']:.8f}"
                )

                print(
                    f"MACD Histogram  : {indicators['macd_histogram']:.8f}"
                )

                print(
                    f"BB Upper        : {indicators['bb_upper']:.8f}"
                )

                print(
                    f"BB Middle       : {indicators['bb_middle']:.8f}"
                )

                print(
                    f"BB Lower        : {indicators['bb_lower']:.8f}"
                )

                print(
                    f"ADX 14          : {indicators['adx_14']:.8f}"
                )

                print(
                    f"+DI             : {indicators['plus_di']:.8f}"
                )

                print(
                    f"-DI             : {indicators['minus_di']:.8f}"
                )

                print(
                    f"Snapshot ID     : {snapshot['id']}"
                )

                print(
                    f"Score           : {snapshot['score']}"
                )

                print("Processed       : True")

                print("Status          : SUCCESS")

                total_success += 1

            except Exception as error:

                print(f"Status: FAILED")
                print(f"Error: {error}")

                failures.append({
                    "combination": combination,
                    "reason": str(error)
                })

                total_failed += 1

    # ========================================================
    # 3. FINAL SUMMARY
    # ========================================================

    print("\n" + "=" * 70)
    print("INDICATOR COLLECTION SUMMARY")
    print("=" * 70)

    print(f"Expected combinations : {expected_jobs}")

    print(f"Successful            : {total_success}")

    print(f"Failed                : {total_failed}")

    if failures:

        print("\nFAILED ITEMS:")

        for failure in failures:

            print(
                f"- {failure['combination']}: "
                f"{failure['reason']}"
            )

    print("=" * 70)

    success = (
        total_success == expected_jobs
        and total_failed == 0
    )

    if success:
        print(
            "\nALL INDICATOR SNAPSHOTS SAVED SUCCESSFULLY!"
        )
    else:
        print(
            "\nINDICATOR COLLECTION COMPLETED WITH ERRORS."
        )

    return success


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    success = collect_indicators()

    if not success:
        raise SystemExit(1)
