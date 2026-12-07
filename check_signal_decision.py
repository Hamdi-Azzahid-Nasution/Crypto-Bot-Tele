
from datetime import timedelta

from database.connection import get_connection
from strategy.signal_engine import decide_signal


# ============================================================
# CONFIGURATION
# ============================================================

EXPECTED_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "BNBUSDT"
]

TIMEFRAMES = ["15m", "1h"]

INDICATOR_VERSION = "1.0"

MAX_TIMEFRAME_GAP = timedelta(hours=1)


# ============================================================
# MAIN
# ============================================================

def main():

    query = """
        SELECT DISTINCT ON (
            s.symbol,
            i.timeframe
        )

            s.symbol,
            i.symbol_id,
            i.timeframe,
            i.candle_open_time,
            i.score,

            c.close_price,
            c.close_time

        FROM indicator_snapshots i

        JOIN symbols s
            ON s.id = i.symbol_id

        JOIN candles c
            ON c.symbol_id = i.symbol_id
            AND c.timeframe = i.timeframe
            AND c.open_time = i.candle_open_time

        WHERE s.exchange = 'BINANCE'
          AND s.is_active = TRUE
          AND i.indicator_version = %s
          AND c.is_closed = TRUE

        ORDER BY
            s.symbol,
            i.timeframe,
            i.candle_open_time DESC
    """

    with get_connection() as conn:

        records = conn.execute(
            query,
            (INDICATOR_VERSION,)
        ).fetchall()

    # ========================================================
    # 1. VALIDATE RECORD COUNT
    # ========================================================

    expected_records = (
        len(EXPECTED_SYMBOLS) * len(TIMEFRAMES)
    )

    if len(records) != expected_records:

        raise RuntimeError(
            f"Expected {expected_records} records, "
            f"received {len(records)}."
        )

    # ========================================================
    # 2. ORGANIZE RECORDS
    # ========================================================

    market_data = {
        symbol: {}
        for symbol in EXPECTED_SYMBOLS
    }

    for row in records:

        symbol = row["symbol"]
        timeframe = row["timeframe"]

        if symbol not in market_data:
            raise RuntimeError(
                f"Unexpected symbol: {symbol}"
            )

        if timeframe not in TIMEFRAMES:
            raise RuntimeError(
                f"Unexpected timeframe: {timeframe}"
            )

        if row["score"] is None:
            raise RuntimeError(
                f"Score belum tersedia: {symbol} {timeframe}"
            )

        if timeframe in market_data[symbol]:
            raise RuntimeError(
                f"Duplicate timeframe: {symbol} {timeframe}"
            )

        market_data[symbol][timeframe] = row

    # ========================================================
    # 3. CALCULATE FINAL SIGNAL
    # ========================================================

    results = []

    print("=" * 75)
    print("MULTI-TIMEFRAME SIGNAL DECISION")
    print("=" * 75)

    for symbol in EXPECTED_SYMBOLS:

        symbol_data = market_data[symbol]

        if set(symbol_data.keys()) != set(TIMEFRAMES):

            raise RuntimeError(
                f"Timeframe data incomplete: {symbol}"
            )

        data_15m = symbol_data["15m"]
        data_1h = symbol_data["1h"]

        # ----------------------------------------------------
        # TIMEFRAME FRESHNESS VALIDATION
        # ----------------------------------------------------

        time_gap = (
            data_15m["close_time"]
            - data_1h["close_time"]
        )

        if time_gap < timedelta(0):

            raise RuntimeError(
                f"1h candle lebih baru daripada 15m: {symbol}"
            )

        if time_gap > MAX_TIMEFRAME_GAP:

            raise RuntimeError(
                f"Data 1h terlalu lama untuk {symbol}."
            )

        # ----------------------------------------------------
        # APPLY SIGNAL DECISION
        # ----------------------------------------------------

        result = decide_signal(
            score_15m=data_15m["score"],
            score_1h=data_1h["score"]
        )

        results.append({
            "symbol": symbol,

            "score_15m": data_15m["score"],

            "score_1h": data_1h["score"],

            "signal": result["signal"],

            "reason": result["reason"],

            "price": data_15m["close_price"],

            "candle_open_time": data_15m["candle_open_time"]

        })

        # ----------------------------------------------------
        # DISPLAY RESULTS
        # ----------------------------------------------------

        print("\n" + "=" * 75)

        print(f"SYMBOL       : {symbol}")

        print(f"15m SCORE    : {data_15m['score']:+d}")

        print(f"1h SCORE     : {data_1h['score']:+d}")

        print(f"PRICE        : {data_15m['close_price']}")

        print(f"15m CANDLE   : {data_15m['candle_open_time']}")

        print(f"1h CANDLE    : {data_1h['candle_open_time']}")

        print(f"SIGNAL       : {result['signal']}")

        print(f"REASON       : {result['reason']}")

    # ========================================================
    # 4. FINAL SUMMARY
    # ========================================================

    buy_count = sum(
        1 for item in results
        if item["signal"] == "BUY"
    )

    sell_count = sum(
        1 for item in results
        if item["signal"] == "SELL"
    )

    hold_count = sum(
        1 for item in results
        if item["signal"] == "HOLD"
    )

    print("\n" + "=" * 75)
    print("FINAL SIGNAL SUMMARY")
    print("=" * 75)

    print(f"Total symbols : {len(results)}")

    print(f"BUY           : {buy_count}")

    print(f"SELL          : {sell_count}")

    print(f"HOLD          : {hold_count}")

    print("=" * 75)

    if len(results) != len(EXPECTED_SYMBOLS):

        raise RuntimeError(
            "Jumlah hasil signal tidak sesuai."
        )

    print("\nALL SIGNAL DECISIONS COMPLETED!")

    print("Database has not been modified.")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
