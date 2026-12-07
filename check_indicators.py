
from database.repository import CryptoRepository
from indicators.engine import calculate_indicators


# ============================================================
# CONFIGURATION
# ============================================================

TIMEFRAMES = ["15m", "1h"]

TARGET_EXCHANGE = "BINANCE"

CANDLE_LIMIT = 200


# ============================================================
# MAIN TEST
# ============================================================

def main():

    repository = CryptoRepository()

    symbols = repository.list_symbols(
        active_only=True
    )

    # Filter Binance
    symbols = [
        item for item in symbols
        if item["exchange"].upper() == TARGET_EXCHANGE
    ]

    if not symbols:

        raise RuntimeError(
            "Tidak ada cryptocurrency aktif di Binance."
        )

    successful = 0

    failed = 0

    print("=" * 70)
    print("CRYPTO TECHNICAL INDICATOR ENGINE TEST")
    print("=" * 70)

    print(f"Total symbols: {len(symbols)}")
    print(f"Timeframes: {TIMEFRAMES}")

    # ========================================================
    # PROCESS SYMBOLS
    # ========================================================

    for symbol_data in symbols:

        symbol = symbol_data["symbol"]

        symbol_id = symbol_data["id"]

        print("\n" + "=" * 70)
        print(f"ANALYZING {symbol}")
        print("=" * 70)

        for timeframe in TIMEFRAMES:

            print(f"\nTimeframe: {timeframe}")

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

                print(
                    f"Closed candle history: {len(candles)}"
                )

                # --------------------------------------------
                # CALCULATE INDICATORS
                # --------------------------------------------

                result = calculate_indicators(
                    candles=candles,
                    symbol=symbol,
                    timeframe=timeframe
                )

                indicators = result["indicators"]

                # --------------------------------------------
                # DISPLAY RESULTS
                # --------------------------------------------

                print(
                    f"Latest candle: "
                    f"{result['candle_open_time']}"
                )

                print(
                    f"Latest price: "
                    f"{result['close_price']}"
                )

                print("\nINDICATOR RESULTS:")

                for name, value in indicators.items():

                    print(
                        f"{name:<20}: {value:.8f}"
                    )

                print(
                    "\nStatus: SUCCESS"
                )

                successful += 1

            except Exception as error:

                print(
                    f"\nStatus: FAILED"
                )

                print(f"Error: {error}")

                failed += 1

    # ========================================================
    # FINAL SUMMARY
    # ========================================================

    total = successful + failed

    print("\n" + "=" * 70)
    print("TECHNICAL INDICATOR TEST SUMMARY")
    print("=" * 70)

    print(f"Total combinations : {total}")

    print(f"Successful         : {successful}")

    print(f"Failed             : {failed}")

    if failed == 0 and total == len(symbols) * len(TIMEFRAMES):

        print(
            "\nALL TECHNICAL INDICATORS CALCULATED SUCCESSFULLY!"
        )

        return True

    print(
        "\nTECHNICAL INDICATOR TEST FAILED."
    )

    return False


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    success = main()

    if not success:
        raise SystemExit(1)
