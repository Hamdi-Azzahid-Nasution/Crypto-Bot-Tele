"""Signal service for Multi-Timeframe Reversal Confirmation Strategy v3.0."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from database.connection import get_connection
from database.repository import CryptoRepository
from strategy.reversal_scoring import calculate_reversal_score, evaluate_trend_context
from strategy.signal_engine import STRATEGY_VERSION, decide_signal


TARGET_EXCHANGE = "BINANCE"
INDICATOR_VERSION = "1.0"
MAX_GAP_15M_MINUTES = 10
MAX_GAP_1H_MINUTES = 55
MAX_PENDING_SIGNALS = 1000
HISTORY_LIMIT = 6

logger = logging.getLogger(__name__)


def _as_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp histori harus timezone-aware.")
        return value
    raise TypeError("Timestamp histori tidak berupa datetime.")


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _validate_history_sequence(history: list[dict[str, Any]], timeframe: str, required_count: int) -> None:
    """Ensure the latest evidence window contains consecutive closed candles."""
    interval_minutes = {"5m": 5, "15m": 15, "1h": 60}[timeframe]
    if len(history) < required_count:
        raise RuntimeError(
            f"Histori {timeframe} tidak mencukupi: perlu {required_count}, tersedia {len(history)}."
        )
    relevant = history[-required_count:]
    expected_seconds = interval_minutes * 60
    for previous, current in zip(relevant, relevant[1:]):
        previous_open = _as_datetime(previous["candle_open_time"])
        current_open = _as_datetime(current["candle_open_time"])
        gap_seconds = (current_open - previous_open).total_seconds()
        if gap_seconds != expected_seconds:
            raise RuntimeError(
                f"Histori {timeframe} tidak berurutan: jeda {gap_seconds} detik, "
                f"seharusnya {expected_seconds} detik. Evaluasi reversal ditahan."
            )


def _latest_indicators(history_row: dict[str, Any]) -> dict[str, Any]:
    return {
        "ema_20": history_row["ema_20"],
        "ema_50": history_row["ema_50"],
        "rsi_14": history_row["rsi_14"],
        "macd_line": history_row.get("macd_line"),
        "macd_signal": history_row.get("macd_signal"),
        "macd_histogram": history_row["macd_histogram"],
        "bb_upper": history_row["bb_upper"],
        "bb_middle": history_row["bb_middle"],
        "bb_lower": history_row["bb_lower"],
        "adx_14": history_row["adx_14"],
        "plus_di": history_row["plus_di"],
        "minus_di": history_row["minus_di"],
    }


def initialize_strategy_states(repository: CryptoRepository | None = None) -> dict[str, list[str]]:
    """Seed each symbol's v3 state at its latest processed 5m candle.

    This prevents the first v3 startup from replaying historical candles and
    sending old BUY/SELL alerts. It does not create signal_events.
    """
    repository = repository or CryptoRepository()
    initialized: list[str] = []
    skipped: list[str] = []
    now = datetime.now(timezone.utc)

    for symbol_row in repository.list_symbols(active_only=True):
        if str(symbol_row["exchange"]).upper() != TARGET_EXCHANGE:
            continue
        symbol_id = symbol_row["id"]
        symbol = symbol_row["symbol"]
        current_state = repository.get_signal_state(symbol_id)
        if current_state and current_state.get("strategy_version") == STRATEGY_VERSION:
            continue

        history = repository.get_indicator_history(
            symbol_id=symbol_id,
            timeframe="5m",
            until_close_time=now,
            limit=3,
            indicator_version=INDICATOR_VERSION,
        )
        if not history:
            skipped.append(symbol)
            logger.warning("V3 BASELINE SKIPPED | %s | No processed 5m snapshot", symbol)
            continue

        latest = history[-1]
        repository.upsert_signal_state(
            symbol_id=symbol_id,
            signal="HOLD",
            score_5m=0,
            score_15m=0,
            score_1h=0,
            last_price=latest["close_price"],
            last_candle_open_time=latest["candle_open_time"],
            last_candle_close_time=latest["candle_close_time"],
            reasons={
                "strategy_version": STRATEGY_VERSION,
                "initialization": True,
                "message": "State awal v3.0; evaluasi dimulai dari candle 5m berikutnya.",
                "baseline_candle_open_time": latest["candle_open_time"].isoformat(),
            },
            strategy_version=STRATEGY_VERSION,
        )
        initialized.append(symbol)
        logger.info(
            "V3 BASELINE INITIALIZED | %s | %s",
            symbol,
            latest["candle_open_time"],
        )

    return {"initialized": initialized, "skipped": skipped}


def fetch_pending_signal_candidates(limit: int = MAX_PENDING_SIGNALS):
    """Fetch closed 5m candidates only after fresh 15m/1h snapshots exist."""
    query = """
        SELECT
            s.id AS symbol_id,
            s.symbol,
            c5.open_time AS candle_open_time_5m,
            c5.close_time AS candle_close_time_5m,
            c5.close_price AS close_price_5m
        FROM symbols AS s
        JOIN candles AS c5
          ON c5.symbol_id = s.id
         AND c5.timeframe = '5m'
        JOIN indicator_snapshots AS i5
          ON i5.symbol_id = c5.symbol_id
         AND i5.timeframe = c5.timeframe
         AND i5.candle_open_time = c5.open_time
         AND i5.indicator_version = %s
        JOIN signal_states AS st
          ON st.symbol_id = s.id
         AND st.strategy_version = %s
        JOIN LATERAL (
            SELECT c15.close_time
            FROM candles AS c15
            JOIN indicator_snapshots AS i15
              ON i15.symbol_id = c15.symbol_id
             AND i15.timeframe = c15.timeframe
             AND i15.candle_open_time = c15.open_time
             AND i15.indicator_version = %s
            WHERE c15.symbol_id = s.id
              AND c15.timeframe = '15m'
              AND c15.is_closed = TRUE
              AND c15.processed_at IS NOT NULL
              AND c15.close_time <= c5.close_time
              AND c15.close_time >= c5.close_time - (%s * INTERVAL '1 minute')
            ORDER BY c15.close_time DESC
            LIMIT 1
        ) AS fresh15 ON TRUE
        JOIN LATERAL (
            SELECT c1.close_time
            FROM candles AS c1
            JOIN indicator_snapshots AS i1
              ON i1.symbol_id = c1.symbol_id
             AND i1.timeframe = c1.timeframe
             AND i1.candle_open_time = c1.open_time
             AND i1.indicator_version = %s
            WHERE c1.symbol_id = s.id
              AND c1.timeframe = '1h'
              AND c1.is_closed = TRUE
              AND c1.processed_at IS NOT NULL
              AND c1.close_time <= c5.close_time
              AND c1.close_time >= c5.close_time - (%s * INTERVAL '1 minute')
            ORDER BY c1.close_time DESC
            LIMIT 1
        ) AS fresh1h ON TRUE
        WHERE s.exchange = %s
          AND s.is_active = TRUE
          AND c5.is_closed = TRUE
          AND c5.processed_at IS NOT NULL
          AND c5.open_time > st.last_candle_open_time
          AND NOT EXISTS (
              SELECT 1
              FROM signal_events AS e
              WHERE e.symbol_id = s.id
                AND e.candle_open_time = c5.open_time
                AND e.strategy_version = %s
          )
        ORDER BY s.symbol, c5.open_time ASC
        LIMIT %s
    """
    params = (
        INDICATOR_VERSION,
        STRATEGY_VERSION,
        INDICATOR_VERSION,
        MAX_GAP_15M_MINUTES,
        INDICATOR_VERSION,
        MAX_GAP_1H_MINUTES,
        TARGET_EXCHANGE,
        STRATEGY_VERSION,
        limit,
    )
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()


def fetch_latest_market_report_candidates(candle_close_time, limit: int = MAX_PENDING_SIGNALS):
    """Fetch the exact 5m close for each active symbol for periodic reports."""
    query = """
        SELECT
            s.id AS symbol_id,
            s.symbol,
            c5.open_time AS candle_open_time_5m,
            c5.close_time AS candle_close_time_5m,
            c5.close_price AS close_price_5m
        FROM symbols AS s
        JOIN candles AS c5
          ON c5.symbol_id = s.id
         AND c5.timeframe = '5m'
        JOIN indicator_snapshots AS i5
          ON i5.symbol_id = c5.symbol_id
         AND i5.timeframe = c5.timeframe
         AND i5.candle_open_time = c5.open_time
         AND i5.indicator_version = %s
        WHERE s.exchange = %s
          AND s.is_active = TRUE
          AND c5.is_closed = TRUE
          AND c5.processed_at IS NOT NULL
          AND c5.close_time = %s
        ORDER BY s.symbol
        LIMIT %s
    """
    with get_connection() as conn:
        return conn.execute(
            query,
            (INDICATOR_VERSION, TARGET_EXCHANGE, candle_close_time, limit),
        ).fetchall()


def evaluate_signal_candidate(row, enforce_freshness: bool = True) -> dict[str, Any]:
    """Evaluate one 5m close using 1h context, 15m setup, and 5m trigger."""
    repository = CryptoRepository()
    symbol_id = row["symbol_id"]
    symbol = row["symbol"]
    candidate_open = _as_datetime(row["candle_open_time_5m"])
    candidate_close = _as_datetime(row["candle_close_time_5m"])

    histories: dict[str, list[dict[str, Any]]] = {}
    for timeframe in ("5m", "15m", "1h"):
        histories[timeframe] = repository.get_indicator_history(
            symbol_id=symbol_id,
            timeframe=timeframe,
            until_close_time=candidate_close,
            limit=HISTORY_LIMIT,
            indicator_version=INDICATOR_VERSION,
        )

    required_history = {"5m": 5, "15m": 6, "1h": 3}
    for timeframe, required_count in required_history.items():
        _validate_history_sequence(histories[timeframe], timeframe, required_count)

    latest5 = histories["5m"][-1]
    if latest5["candle_open_time"] != candidate_open:
        raise RuntimeError(
            f"Snapshot 5m terbaru tidak cocok dengan candle kandidat untuk {symbol}."
        )

    latest15 = histories["15m"][-1]
    latest1h = histories["1h"][-1]
    gap15 = candidate_close - _as_datetime(latest15["candle_close_time"])
    gap1h = candidate_close - _as_datetime(latest1h["candle_close_time"])
    if gap15 < timedelta(0) or gap1h < timedelta(0):
        raise RuntimeError(f"Snapshot masa depan terdeteksi untuk {symbol}.")

    freshness_warnings: list[str] = []
    if gap15 > timedelta(minutes=MAX_GAP_15M_MINUTES):
        freshness_warnings.append(f"Snapshot 15m berumur {gap15}; batas {MAX_GAP_15M_MINUTES} menit.")
    if gap1h > timedelta(minutes=MAX_GAP_1H_MINUTES):
        freshness_warnings.append(f"Snapshot 1h berumur {gap1h}; batas {MAX_GAP_1H_MINUTES} menit.")

    # Histori 1h digunakan untuk trend context serta skor reversal informatif.
    context_1h = evaluate_trend_context(histories["1h"][-3:])
    score_1h = calculate_reversal_score(
        histories["1h"], active_window=3, price_max_age=2, momentum_max_age=2
    )
    setup_15m = calculate_reversal_score(
        histories["15m"], active_window=4, price_max_age=3, momentum_max_age=3
    )
    trigger_5m = calculate_reversal_score(
        histories["5m"], active_window=3, price_max_age=1, momentum_max_age=2
    )

    decision = decide_signal(context_1h, setup_15m, trigger_5m)
    if freshness_warnings:
        decision = {
            **decision,
            "signal": "HOLD",
            "reason": "Konfirmasi timeframe tidak cukup terbaru; keputusan BUY/SELL ditahan.",
        }

    latest_by_tf = {tf: histories[tf][-1] for tf in histories}
    indicators = {tf: _latest_indicators(latest_by_tf[tf]) for tf in histories}
    scores = {
        "5m": trigger_5m["score"],
        "15m": setup_15m["score"],
        "1h": score_1h["score"],
    }
    components = {
        "5m": trigger_5m["components"],
        "15m": setup_15m["components"],
        "1h": score_1h["components"],
    }

    timeframe_reasons = {}
    for tf in ("5m", "15m", "1h"):
        latest = latest_by_tf[tf]
        timeframe_reasons[tf] = {
            "candle_open_time": latest["candle_open_time"].isoformat(),
            "candle_close_time": latest["candle_close_time"].isoformat(),
            "close_price": str(latest["close_price"]),
            "indicator_values": _json_safe(indicators[tf]),
            "reversal_score": scores[tf],
            "components": _json_safe(components[tf]),
            "history_count": len(histories[tf]),
        }

    reasons = {
        "indicator_version": INDICATOR_VERSION,
        "reversal_scoring_version": "1.0",
        "strategy_version": STRATEGY_VERSION,
        "decision": decision["signal"],
        "decision_reason": decision["reason"],
        "thresholds": decision["thresholds"],
        "data_freshness_warnings": freshness_warnings,
        "context_1h": _json_safe(context_1h),
        "setup_15m": _json_safe(setup_15m),
        "trigger_5m": _json_safe(trigger_5m),
        "timeframes": timeframe_reasons,
    }

    return {
        "symbol": symbol,
        "symbol_id": symbol_id,
        "signal": decision["signal"],
        "reason": decision["reason"],
        "score_5m": scores["5m"],
        "score_15m": scores["15m"],
        "score_1h": scores["1h"],
        "price": latest5["close_price"],
        "close_price_5m": latest5["close_price"],
        "close_price_15m": latest15["close_price"],
        "close_price_1h": latest1h["close_price"],
        "indicators_5m": indicators["5m"],
        "indicators_15m": indicators["15m"],
        "indicators_1h": indicators["1h"],
        "components_5m": components["5m"],
        "components_15m": components["15m"],
        "components_1h": components["1h"],
        "flags_5m": [],
        "flags_15m": [],
        "flags_1h": [],
        "context_1h": context_1h,
        "setup_15m": setup_15m,
        "trigger_5m": trigger_5m,
        "data_freshness_warnings": freshness_warnings,
        "candle_open_time": candidate_open,
        "candle_close_time": candidate_close,
        "strategy_version": STRATEGY_VERSION,
        "reasons": reasons,
    }


def build_signal_output(result, previous_signal=None, notification_candidate=False, event_created=False):
    """Build a notifier-friendly payload."""
    return {
        "symbol": result["symbol"],
        "previous_signal": previous_signal,
        "current_signal": result["signal"],
        "score_5m": result["score_5m"],
        "score_15m": result["score_15m"],
        "score_1h": result["score_1h"],
        "price": result["price"],
        "close_price_5m": result["close_price_5m"],
        "close_price_15m": result["close_price_15m"],
        "close_price_1h": result["close_price_1h"],
        "indicators_5m": result["indicators_5m"],
        "indicators_15m": result["indicators_15m"],
        "indicators_1h": result["indicators_1h"],
        "components_5m": result["components_5m"],
        "components_15m": result["components_15m"],
        "components_1h": result["components_1h"],
        "flags_5m": result["flags_5m"],
        "flags_15m": result["flags_15m"],
        "flags_1h": result["flags_1h"],
        "context_1h": result["context_1h"],
        "setup_15m": result["setup_15m"],
        "trigger_5m": result["trigger_5m"],
        "candle_open_time": result["candle_open_time"],
        "candle_close_time": result["candle_close_time"],
        "reason": result["reason"],
        "data_freshness_warnings": result["data_freshness_warnings"],
        "strategy_version": result["strategy_version"],
        "event_created": event_created,
        "notification_candidate": notification_candidate,
    }


def get_periodic_market_report(candle_close_time, limit: int = MAX_PENDING_SIGNALS):
    rows = fetch_latest_market_report_candidates(candle_close_time, limit)
    items, failures = [], []
    for row in rows:
        try:
            result = evaluate_signal_candidate(row, enforce_freshness=False)
            items.append(build_signal_output(result, notification_candidate=False, event_created=False))
        except Exception as error:
            failures.append({"symbol": row["symbol"], "reason": str(error)})
            logger.exception("MARKET REPORT EVALUATION FAILED | %s", row["symbol"])
    return {"items": items, "failed": failures, "candidate_count": len(rows)}


def process_pending_signal_events(limit: int = MAX_PENDING_SIGNALS):
    repository = CryptoRepository()
    baseline = initialize_strategy_states(repository)
    if baseline["skipped"]:
        logger.warning("V3 BASELINE PENDING | %s", baseline["skipped"])

    records = fetch_pending_signal_candidates(limit=limit)
    if not records:
        logger.info("NO PENDING V3 REVERSAL SIGNAL EVENTS")
        return {"processed": [], "failed": [], "baseline": baseline}

    processed_results, failures = [], []
    blocked_symbols: set[str] = set()

    for row in records:
        symbol = row["symbol"]
        if symbol in blocked_symbols:
            continue
        try:
            result = evaluate_signal_candidate(row, enforce_freshness=True)
            saved = repository.record_signal_decision(
                symbol_id=result["symbol_id"],
                signal=result["signal"],
                score_5m=result["score_5m"],
                score_15m=result["score_15m"],
                score_1h=result["score_1h"],
                price=result["price"],
                candle_open_time=result["candle_open_time"],
                candle_close_time=result["candle_close_time"],
                reasons=result["reasons"],
                strategy_version=STRATEGY_VERSION,
            )
            if saved.get("stale") or not saved.get("event_created"):
                logger.info("V3 SIGNAL SKIPPED | %s | stale=%s", symbol, saved.get("stale"))
                continue

            previous_signal = saved.get("previous_signal")
            notification_candidate = (
                result["signal"] in ("BUY", "SELL")
                and previous_signal != result["signal"]
            )
            output = build_signal_output(
                result,
                previous_signal=previous_signal,
                notification_candidate=notification_candidate,
                event_created=True,
            )
            processed_results.append(output)
            logger.info(
                "V3 REVERSAL SIGNAL | %s | %s | Context=%s | 15m=%+d | 5m=%+d",
                symbol,
                result["signal"],
                result["context_1h"]["prior_trend"],
                result["score_15m"],
                result["score_5m"],
            )
        except Exception as error:
            failures.append({
                "symbol": symbol,
                "candle_open_time": row["candle_open_time_5m"],
                "reason": str(error),
            })
            blocked_symbols.add(symbol)
            logger.exception("V3 SIGNAL PROCESSING FAILED | %s", symbol)

    logger.info("V3 SIGNAL SERVICE SUMMARY | Processed=%s | Failed=%s", len(processed_results), len(failures))
    return {"processed": processed_results, "failed": failures, "baseline": baseline}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    summary = process_pending_signal_events()
    print("=" * 70)
    print("REVERSAL STRATEGY v3.0 SERVICE SUMMARY")
    print("=" * 70)
    print(f"Processed: {len(summary['processed'])}")
    print(f"Failed: {len(summary['failed'])}")
    for item in summary["processed"]:
        print(
            f"{item['symbol']} | {item['current_signal']} | "
            f"Context: {item['context_1h']['prior_trend']} | "
            f"15m: {item['score_15m']:+d} | 5m: {item['score_5m']:+d}"
        )
