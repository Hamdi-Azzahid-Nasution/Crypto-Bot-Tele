
from database.connection import get_connection
from database.repository import CryptoRepository

from strategy.scoring_engine import calculate_timeframe_score


INDICATOR_VERSION = "1.0"


def collect_latest_scores():

    repository = CryptoRepository()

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

    if len(records) != 10:

        raise RuntimeError(
            f"Expected 10 records, received {len(records)}."
        )

    total_success = 0
    total_failed = 0

    print("=" * 70)
    print("INDICATOR SCORING COLLECTION")
    print("=" * 70)

    for row in records:

        symbol = row["symbol"]
        timeframe = row["timeframe"]

        print("\n" + "=" * 70)

        print(f"PROCESSING {symbol} - {timeframe}")

        try:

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

            saved = repository.update_indicator_score(
                symbol_id=row["symbol_id"],
                timeframe=timeframe,
                candle_open_time=row["candle_open_time"],
                score=result["score"],
                indicator_version=INDICATOR_VERSION
            )

            if saved is None:

                raise RuntimeError(
                    "Gagal memperbarui skor snapshot."
                )

            print(
                f"Score       : {result['score']:+d}"
            )

            print(
                f"Market Bias : {result['bias']}"
            )

            print(
                f"Flags       : {result['flags']}"
            )

            print(
                f"Snapshot ID : {saved['id']}"
            )

            print("Status      : SUCCESS")

            total_success += 1

        except Exception as error:

            print("Status      : FAILED")
            print(f"Error       : {error}")

            total_failed += 1

    # ========================================================
    # SUMMARY
    # ========================================================

    print("\n" + "=" * 70)
    print("SCORING COLLECTION SUMMARY")
    print("=" * 70)

    print(f"Expected combinations : 10")
    print(f"Successful            : {total_success}")
    print(f"Failed                : {total_failed}")

    success = (
        total_success == 10
        and total_failed == 0
    )

    if success:

        print("\nALL SCORES SAVED SUCCESSFULLY!")

    else:

        print("\nSCORING COLLECTION COMPLETED WITH ERRORS.")

    return success


if __name__ == "__main__":

    success = collect_latest_scores()

    if not success:
        raise SystemExit(1)
