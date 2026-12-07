
from database.connection import get_connection

from strategy.scoring_engine import calculate_timeframe_score


EXPECTED_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "BNBUSDT"
]

TIMEFRAMES = ["15m", "1h"]

INDICATOR_VERSION = "1.0"


def main():

    query = """
        SELECT DISTINCT ON (s.symbol, i.timeframe)

            s.symbol,
            i.symbol_id,
            i.timeframe,
            i.candle_open_time,

            c.close_price,

            i.ema_20,
            i.ema_50,
            i.rsi_14,

            i.macd_line,
            i.macd_signal,
            i.macd_histogram,

            i.bb_upper,
            i.bb_middle,
            i.bb_lower,

            i.adx_14,
            i.plus_di,
            i.minus_di

        FROM indicator_snapshots AS i

        JOIN symbols AS s
            ON s.id = i.symbol_id

        JOIN candles AS c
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

    print("=" * 75)
    print("CRYPTO SIGNAL SCORING TEST")
    print("=" * 75)

    print(f"Total records: {len(records)}")

    results = []

    for row in records:

        symbol = row["symbol"]
        timeframe = row["timeframe"]

        indicators = {
            "ema_20": row["ema_20"],
            "ema_50": row["ema_50"],
            "rsi_14": row["rsi_14"],
            "macd_histogram": row["macd_histogram"],
            "bb_upper": row["bb_upper"],
            "bb_middle": row["bb_middle"],
            "bb_lower": row["bb_lower"],
            "adx_14": row["adx_14"],
            "plus_di": row["plus_di"],
            "minus_di": row["minus_di"]
        }

        result = calculate_timeframe_score(
            close_price=row["close_price"],
            indicators=indicators
        )

        results.append({
            "symbol": symbol,
            "timeframe": timeframe,
            "score": result["score"],
            "bias": result["bias"],
            "components": result["components"],
            "flags": result["flags"]
        })

        print("\n" + "=" * 75)

        print(f"SYMBOL       : {symbol}")
        print(f"TIMEFRAME    : {timeframe}")
        print(f"CANDLE TIME  : {row['candle_open_time']}")
        print(f"CLOSE PRICE  : {row['close_price']}")

        print("\nINDICATOR SCORES:")

        for name, component in result["components"].items():

            print(
                f"{name:<15}: "
                f"{component['score']:+d} | "
                f"{component['condition']}"
            )

        print("\nTOTAL SCORE:")

        print(f"Score        : {result['score']:+d}")
        print(f"Market Bias  : {result['bias']}")

        print(f"Warning Flags: {result['flags']}")

    # ========================================================
    # SUMMARY
    # ========================================================

    expected_count = (
        len(EXPECTED_SYMBOLS) * len(TIMEFRAMES)
    )

    print("\n" + "=" * 75)
    print("SCORING SUMMARY")
    print("=" * 75)

    print(f"Expected combinations : {expected_count}")
    print(f"Processed combinations: {len(results)}")

    print("\nRESULT BY CRYPTOCURRENCY:")

    for symbol in EXPECTED_SYMBOLS:

        symbol_results = [
            item for item in results
            if item["symbol"] == symbol
        ]

        print(f"\n{symbol}")

        for item in symbol_results:

            print(
                f"  {item['timeframe']}: "
                f"{item['score']:+d} "
                f"({item['bias']})"
            )

    if len(results) != expected_count:

        raise RuntimeError(
            "Jumlah kombinasi scoring tidak sesuai target."
        )

    print("\nALL SCORING CALCULATIONS COMPLETED!")

    print("Database has not been modified.")


if __name__ == "__main__":
    main()
