
from datetime import timedelta

from database.connection import get_connection
from database.repository import CryptoRepository

from strategy.scoring_engine import calculate_timeframe_score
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

STRATEGY_VERSION = "1.0"

MAX_TIMEFRAME_GAP = timedelta(minutes=45)


# ============================================================
# FETCH LATEST SCORED SNAPSHOTS
# ============================================================

def fetch_latest_snapshots():

    query = """
        WITH latest_snapshots AS (

            SELECT DISTINCT ON (
                s.symbol,
                i.timeframe
            )

                s.symbol,
                i.symbol_id,
                i.timeframe,
                i.candle_open_time,
                i.score,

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
                i.minus_di,

                c.close_price,
                c.close_time,
                c.is_closed,
                c.processed_at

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

            ORDER BY
                s.symbol,
                i.timeframe,
                i.candle_open_time DESC
        )

        SELECT *
        FROM latest_snapshots

        ORDER BY symbol, timeframe
    """

    with get_connection() as conn:

        result = conn.execute(
            query,
            (INDICATOR_VERSION,)
        )

        return result.fetchall()


# ============================================================
# PREPARE AND VALIDATE MARKET DATA
# ============================================================

def prepare_signal_data(records):

    expected_count = (
        len(EXPECTED_SYMBOLS) * len(TIMEFRAMES)
    )

    if len(records) != expected_count:

        raise RuntimeError(
            f"Expected {expected_count} snapshots, "
            f"received {len(records)}."
        )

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

        if timeframe in market_data[symbol]:

            raise RuntimeError(
                f"Duplicate snapshot: {symbol} {timeframe}"
            )

        if row["score"] is None:

            raise RuntimeError(
                f"Score belum tersedia: {symbol} {timeframe}"
            )

        if not row["is_closed"]:

            raise RuntimeError(
                f"Candle belum ditutup: {symbol} {timeframe}"
            )

        if row["processed_at"] is None:

            raise RuntimeError(
                f"Candle belum diproses: {symbol} {timeframe}"
            )

        market_data[symbol][timeframe] = row

    return market_data


# ============================================================
# VALIDATE AND RECALCULATE TIMEFRAME SCORES
# ============================================================

def validate_timeframe_snapshot(row):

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

    calculated = calculate_timeframe_score(
        close_price=row["close_price"],
        indicators=indicators
    )

    stored_score = row["score"]

    if calculated["score"] != stored_score:

        raise RuntimeError(
            f"Stored score tidak konsisten pada "
            f"{row['symbol']} {row['timeframe']}. "
            f"Stored: {stored_score}, "
            f"Calculated: {calculated['score']}."
        )

    return calculated


# ============================================================
# EVALUATE ONE CRYPTOCURRENCY
# ============================================================

def evaluate_symbol(symbol, symbol_data):

    data_15m = symbol_data["15m"]
    data_1h = symbol_data["1h"]

    # --------------------------------------------------------
    # 1. VALIDATE TIMEFRAME COMPLETENESS
    # --------------------------------------------------------

    if (
        data_15m["candle_open_time"] is None
        or data_1h["candle_open_time"] is None
    ):

        raise RuntimeError(
            f"Timestamp tidak lengkap: {symbol}"
        )

    # --------------------------------------------------------
    # 2. VALIDATE TIMEFRAME FRESHNESS
    # --------------------------------------------------------

    time_gap = (
        data_15m["close_time"]
        - data_1h["close_time"]
    )

    if time_gap < timedelta(0):

        raise RuntimeError(
            f"Candle 1h lebih baru daripada 15m: {symbol}"
        )

    if time_gap > MAX_TIMEFRAME_GAP:

        raise RuntimeError(
            f"Snapshot 1h terlalu lama untuk {symbol}. "
            f"Gap: {time_gap}"
        )

    # --------------------------------------------------------
    # 3. VALIDATE SCORES
    # --------------------------------------------------------

    result_15m = validate_timeframe_snapshot(
        data_15m
    )

    result_1h = validate_timeframe_snapshot(
        data_1h
    )

    score_15m = data_15m["score"]
    score_1h = data_1h["score"]

    # --------------------------------------------------------
    # 4. MAKE FINAL SIGNAL DECISION
    # --------------------------------------------------------

    decision = decide_signal(
        score_15m=score_15m,
        score_1h=score_1h
    )

    # --------------------------------------------------------
    # 5. BUILD REASONS
    # --------------------------------------------------------

    reasons = {
        "strategy_version": STRATEGY_VERSION,

        "indicator_version": INDICATOR_VERSION,

        "decision": decision["signal"],

        "decision_reason": decision["reason"],

        "thresholds": decision["thresholds"],

        "timeframes": {

            "15m": {
                "candle_open_time": (
                    data_15m["candle_open_time"].isoformat()
                ),

                "candle_close_time": (
                    data_15m["close_time"].isoformat()
                ),

                "close_price": str(
                    data_15m["close_price"]
                ),

                "score": score_15m,

                "bias": result_15m["bias"],

                "components": result_15m["components"],

                "flags": result_15m["flags"]
            },

            "1h": {
                "candle_open_time": (
                    data_1h["candle_open_time"].isoformat()
                ),

                "candle_close_time": (
                    data_1h["close_time"].isoformat()
                ),

                "close_price": str(
                    data_1h["close_price"]
                ),

                "score": score_1h,

                "bias": result_1h["bias"],

                "components": result_1h["components"],

                "flags": result_1h["flags"]
            }
        }
    }

    return {
        "symbol": symbol,

        "symbol_id": data_15m["symbol_id"],

        "score_15m": score_15m,

        "score_1h": score_1h,

        "signal": decision["signal"],

        "reason": decision["reason"],

        "price": data_15m["close_price"],

        "candle_open_time": data_15m["candle_open_time"],

        "candle_close_time": data_15m["close_time"],

        "reasons": reasons
    }


# ============================================================
# MAIN SIGNAL COLLECTION
# ============================================================

def collect_signals():

    repository = CryptoRepository()

    print("=" * 75)
    print("CRYPTO SIGNAL COLLECTION")
    print("=" * 75)

    # ========================================================
    # 1. FETCH LATEST SNAPSHOTS
    # ========================================================

    records = fetch_latest_snapshots()

    print(f"Fetched snapshots: {len(records)}")

    # ========================================================
    # 2. PREPARE DATA
    # ========================================================

    market_data = prepare_signal_data(records)

    # ========================================================
    # 3. EVALUATE ALL SYMBOLS
    # ========================================================

    evaluated_results = []

    for symbol in EXPECTED_SYMBOLS:

        print("\n" + "=" * 75)
        print(f"EVALUATING {symbol}")
        print("=" * 75)

        symbol_data = market_data[symbol]

        if set(symbol_data.keys()) != set(TIMEFRAMES):

            raise RuntimeError(
                f"Snapshot timeframe tidak lengkap: {symbol}"
            )

        result = evaluate_symbol(
            symbol=symbol,
            symbol_data=symbol_data
        )

        evaluated_results.append(result)

        print(f"15m Score   : {result['score_15m']:+d}")
        print(f"1h Score    : {result['score_1h']:+d}")
        print(f"Price       : {result['price']}")
        print(f"Signal      : {result['signal']}")
        print(f"Reason      : {result['reason']}")

    # ========================================================
    # 4. SAVE SIGNALS
    # ========================================================

    print("\n" + "=" * 75)
    print("SAVING SIGNAL STATES AND EVENTS")
    print("=" * 75)

    saved_results = []

    for result in evaluated_results:

        try:

            saved = repository.record_signal_decision(
                symbol_id=result["symbol_id"],

                signal=result["signal"],

                score_15m=result["score_15m"],

                score_1h=result["score_1h"],

                price=result["price"],

                candle_open_time=result["candle_open_time"],

                candle_close_time=result["candle_close_time"],

                reasons=result["reasons"],

                strategy_version=STRATEGY_VERSION
            )

            previous_signal = saved["previous_signal"]

            event_created = saved["event_created"]

            state = saved["state"]

            notification_candidate = (
                event_created
                and result["signal"] in ("BUY", "SELL")
                and previous_signal != result["signal"]
            )

            saved_results.append({
                "symbol": result["symbol"],
                "previous_signal": previous_signal,
                "current_signal": result["signal"],
                "event_created": event_created,
                "state_id": state["symbol_id"],
                "notification_candidate": notification_candidate
            })

            print(f"\nSymbol          : {result['symbol']}")

            print(f"Previous Signal : {previous_signal}")

            print(f"Current Signal  : {result['signal']}")

            print(f"Event Created   : {event_created}")

            print(f"State ID        : {state['symbol_id']}")

            print(
                f"Notification Candidate: {notification_candidate}"
            )

            print("Status          : SUCCESS")

        except Exception as error:

            print(
                f"FAILED {result['symbol']}: {error}"
            )

            raise

    # ========================================================
    # 5. FINAL SUMMARY
    # ========================================================

    buy_count = sum(
        1 for item in saved_results
        if item["current_signal"] == "BUY"
    )

    sell_count = sum(
        1 for item in saved_results
        if item["current_signal"] == "SELL"
    )

    hold_count = sum(
        1 for item in saved_results
        if item["current_signal"] == "HOLD"
    )

    event_count = sum(
        1 for item in saved_results
        if item["event_created"]
    )

    print("\n" + "=" * 75)
    print("SIGNAL COLLECTION SUMMARY")
    print("=" * 75)

    print(f"Total symbols       : {len(saved_results)}")

    print(f"BUY                 : {buy_count}")

    print(f"SELL                : {sell_count}")

    print(f"HOLD                : {hold_count}")

    print(f"New signal events   : {event_count}")

    print("=" * 75)

    print("\nALL SIGNALS PROCESSED SUCCESSFULLY!")

    return saved_results


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    collect_signals()
