
import logging

from database.repository import CryptoRepository
from indicators.engine import calculate_indicators
from strategy.scoring_engine import calculate_timeframe_score

logger = logging.getLogger(__name__)

CANDLE_LIMIT = 200
INDICATOR_VERSION = "1.0"



def process_pending_closed_candles(
    symbol_id,
    symbol,
    timeframe
):
    """
    Memproses candle tertutup yang belum diproses.

    Proses:
    1. Mengambil candle pending.
    2. Menghitung indikator.
    3. Menghitung skor indikator.
    4. Menyimpan snapshot beserta skor.
    5. Menandai candle sebagai processed.
    """

    repository = CryptoRepository()

    pending_candles = repository.get_pending_closed_candles(
        symbol_id=symbol_id,
        timeframe=timeframe,
        limit=500
    )

    if not pending_candles:
        return []

    processed_results = []

    logger.info(
        "PENDING INDICATORS | %s | %s | %s candles",
        symbol,
        timeframe,
        len(pending_candles)
    )

    for target_candle in pending_candles:

        target_open_time = target_candle["open_time"]

        # ====================================================
        # 1. GET HISTORICAL CANDLES
        # ====================================================

        candles = repository.get_candles_until(
            symbol_id=symbol_id,
            timeframe=timeframe,
            until_open_time=target_open_time,
            limit=CANDLE_LIMIT
        )

        if len(candles) < 60:

            raise RuntimeError(
                f"Historical data tidak mencukupi untuk "
                f"{symbol} {timeframe}."
            )

        if candles[-1]["open_time"] != target_open_time:

            raise RuntimeError(
                "Candle target tidak cocok."
            )

        # ====================================================
        # 2. CALCULATE INDICATORS
        # ====================================================

        result = calculate_indicators(
            candles=candles,
            symbol=symbol,
            timeframe=timeframe
        )

        if result["candle_open_time"] != target_open_time:

            raise RuntimeError(
                "Hasil indikator tidak sesuai candle target."
            )

        indicators = result["indicators"]

        # ====================================================
        # 3. CALCULATE SCORING
        # ====================================================

        scoring_result = calculate_timeframe_score(
            close_price=result["close_price"],
            indicators=indicators
        )

        score = scoring_result["score"]

        # ====================================================
        # 4. SAVE SNAPSHOT WITH SCORE
        # ====================================================

        snapshot = repository.upsert_indicator_snapshot(
            symbol_id=symbol_id,
            timeframe=timeframe,
            candle_open_time=target_open_time,
            indicators=indicators,
            score=score,
            indicator_version="1.0"
        )

        if snapshot is None:

            raise RuntimeError(
                "Snapshot indikator gagal disimpan."
            )

        # ====================================================
        # 5. MARK CANDLE PROCESSED
        # ====================================================

        marked = repository.mark_candle_processed(
            symbol_id=symbol_id,
            timeframe=timeframe,
            open_time=target_open_time
        )

        if not marked:

            raise RuntimeError(
                "Candle gagal ditandai processed."
            )

        # ====================================================
        # 6. SAVE PROCESSING RESULT
        # ====================================================

        processed_results.append({

            "symbol": symbol,

            "timeframe": timeframe,

            "open_time": target_open_time,

            "snapshot_id": snapshot["id"],

            "close_price": result["close_price"],

            "score": score,

            "bias": scoring_result["bias"],

            "components": scoring_result["components"],

            "flags": scoring_result["flags"]

        })

        logger.info(
            "INDICATOR PROCESSED | "
            "%s | %s | Snapshot ID: %s | Score: %+d | Bias: %s",
            symbol,
            timeframe,
            snapshot["id"],
            score,
            scoring_result["bias"]
        )

    return processed_results
