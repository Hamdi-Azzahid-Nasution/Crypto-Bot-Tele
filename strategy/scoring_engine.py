
import math

from strategy.ema_scoring import score_ema
from strategy.rsi_scoring import score_rsi
from strategy.macd_scoring import score_macd
from strategy.bollinger_scoring import score_bollinger
from strategy.adx_scoring import score_adx


# ============================================================
# CONFIGURATION
# ============================================================

INDICATOR_VERSION = "1.0"

MIN_SCORE = -5
MAX_SCORE = 5


# ============================================================
# VALIDATION
# ============================================================

def validate_number(name, value):
    """
    Memastikan input numerik finite.
    """

    try:
        value = float(value)

    except (TypeError, ValueError):

        raise ValueError(
            f"{name} harus berupa angka."
        )

    if not math.isfinite(value):

        raise ValueError(
            f"{name} harus berupa angka finite."
        )

    return value


# ============================================================
# MAIN SCORING ENGINE
# ============================================================

def calculate_timeframe_score(
    close_price,
    indicators
):
    """
    Menghitung skor lima indikator untuk satu timeframe.

    Output:
    - Total score (-5 sampai +5).
    - Bias pasar.
    - Skor setiap indikator.
    - Kondisi masing-masing indikator.
    - Warning flags.
    """

    if not isinstance(indicators, dict):

        raise TypeError(
            "Indicators harus berupa dictionary."
        )

    required_fields = [
        "ema_20",
        "ema_50",
        "rsi_14",
        "macd_histogram",
        "bb_upper",
        "bb_middle",
        "bb_lower",
        "adx_14",
        "plus_di",
        "minus_di"
    ]

    missing_fields = [
        field
        for field in required_fields
        if field not in indicators
    ]

    if missing_fields:

        raise ValueError(
            f"Indikator tidak lengkap: {missing_fields}"
        )

    close_price = validate_number(
        "close_price",
        close_price
    )

    if close_price <= 0:

        raise ValueError(
            "Close price harus lebih besar dari 0."
        )

    values = {
        field: validate_number(field, indicators[field])
        for field in required_fields
    }

    # ========================================================
    # 1. EMA SCORING
    # ========================================================

    ema_result = score_ema(
        close_price=close_price,
        ema_20=values["ema_20"],
        ema_50=values["ema_50"]
    )

    # ========================================================
    # 2. RSI SCORING
    # ========================================================

    rsi_result = score_rsi(
        values["rsi_14"]
    )

    # ========================================================
    # 3. MACD SCORING
    # ========================================================

    macd_result = score_macd(
        values["macd_histogram"]
    )

    # ========================================================
    # 4. BOLLINGER BANDS SCORING
    # ========================================================

    bollinger_result = score_bollinger(
        close_price=close_price,
        bb_upper=values["bb_upper"],
        bb_middle=values["bb_middle"],
        bb_lower=values["bb_lower"]
    )

    # ========================================================
    # 5. ADX SCORING
    # ========================================================

    adx_result = score_adx(
        adx_14=values["adx_14"],
        plus_di=values["plus_di"],
        minus_di=values["minus_di"]
    )

    # ========================================================
    # 6. COMBINE SCORES
    # ========================================================

    components = {
        "ema": ema_result,
        "rsi": rsi_result,
        "macd": macd_result,
        "bollinger": bollinger_result,
        "adx": adx_result
    }

    total_score = sum(
        component["score"]
        for component in components.values()
    )

    if not MIN_SCORE <= total_score <= MAX_SCORE:

        raise RuntimeError(
            "Total score berada di luar rentang."
        )

    # ========================================================
    # 7. DETERMINE MARKET BIAS
    # ========================================================

    if total_score > 0:

        bias = "BULLISH"

    elif total_score < 0:

        bias = "BEARISH"

    else:

        bias = "NEUTRAL"

    # ========================================================
    # 8. COLLECT WARNING FLAGS
    # ========================================================

    flags = []

    for component in components.values():

        flags.extend(component["flags"])

    # Menghindari flag duplikat
    flags = list(dict.fromkeys(flags))

    # ========================================================
    # 9. BUILD EXPLANATION
    # ========================================================

    reasons = {
        "indicator_version": INDICATOR_VERSION,
        "close_price": close_price,
        "total_score": total_score,
        "bias": bias,
        "components": components,
        "flags": flags
    }

    # ========================================================
    # 10. RETURN RESULT
    # ========================================================

    return {
        "score": total_score,
        "bias": bias,
        "components": components,
        "flags": flags,
        "reasons": reasons
    }
