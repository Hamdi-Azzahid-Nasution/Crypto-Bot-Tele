"""Multi-timeframe reversal confirmation decision engine v3.0."""

STRATEGY_VERSION = "3.0"

MIN_SETUP_SCORE = 2
MIN_TRIGGER_SCORE = 2


def _is_valid_stage(stage: dict, direction: str, minimum_score: int) -> bool:
    if not isinstance(stage, dict):
        return False
    score = stage.get("score")
    if isinstance(score, bool) or not isinstance(score, int):
        return False
    if direction == "BULLISH":
        return (
            score >= minimum_score
            and bool(stage.get("has_price_bullish"))
            and bool(stage.get("has_momentum_bullish"))
            and int(stage.get("opposing_count_for_bullish", 99)) <= 1
        )
    return (
        score <= -minimum_score
        and bool(stage.get("has_price_bearish"))
        and bool(stage.get("has_momentum_bearish"))
        and int(stage.get("opposing_count_for_bearish", 99)) <= 1
    )


def decide_signal(context_1h: dict, setup_15m: dict, trigger_5m: dict) -> dict:
    """Return BUY/SELL/HOLD from 1h context, 15m setup and 5m trigger."""
    if not all(isinstance(item, dict) for item in (context_1h, setup_15m, trigger_5m)):
        raise TypeError("Context 1h, setup 15m, dan trigger 5m harus berupa dictionary.")

    prior_trend = context_1h.get("prior_trend")
    context_valid = bool(context_1h.get("valid")) and bool(context_1h.get("exhaustion_confirmed"))

    bullish_context = context_valid and prior_trend == "BEARISH" and context_1h.get("potential_reversal") == "BULLISH"
    bearish_context = context_valid and prior_trend == "BULLISH" and context_1h.get("potential_reversal") == "BEARISH"

    bullish_setup = _is_valid_stage(setup_15m, "BULLISH", MIN_SETUP_SCORE)
    bearish_setup = _is_valid_stage(setup_15m, "BEARISH", MIN_SETUP_SCORE)
    bullish_trigger = _is_valid_stage(trigger_5m, "BULLISH", MIN_TRIGGER_SCORE)
    bearish_trigger = _is_valid_stage(trigger_5m, "BEARISH", MIN_TRIGGER_SCORE)

    if bullish_context and bullish_setup and bullish_trigger:
        signal = "BUY"
        reason = (
            "Bullish reversal confirmed: tren sebelumnya bearish mulai melemah, "
            "setup 15m terpenuhi, dan trigger 5m terkonfirmasi."
        )
    elif bearish_context and bearish_setup and bearish_trigger:
        signal = "SELL"
        reason = (
            "Bearish reversal confirmed: tren sebelumnya bullish mulai melemah, "
            "setup 15m terpenuhi, dan trigger 5m terkonfirmasi."
        )
    else:
        signal = "HOLD"
        if not context_valid:
            reason = "Trend context 1h belum menunjukkan tren sebelumnya yang jelas beserta bukti pelemahan."
        elif bullish_context and not bullish_setup:
            reason = "Konteks bullish reversal tersedia, tetapi setup 15m belum memenuhi syarat."
        elif bearish_context and not bearish_setup:
            reason = "Konteks bearish reversal tersedia, tetapi setup 15m belum memenuhi syarat."
        elif bullish_context and bullish_setup and not bullish_trigger:
            reason = "Setup bullish reversal 15m tersedia, tetapi trigger 5m belum terkonfirmasi."
        elif bearish_context and bearish_setup and not bearish_trigger:
            reason = "Setup bearish reversal 15m tersedia, tetapi trigger 5m belum terkonfirmasi."
        else:
            reason = "Arah konteks, setup, dan trigger belum selaras; sinyal ditahan."

    return {
        "signal": signal,
        "reason": reason,
        "strategy_version": STRATEGY_VERSION,
        "context_1h_valid": context_valid,
        "setup_15m_valid_bullish": bullish_setup,
        "setup_15m_valid_bearish": bearish_setup,
        "trigger_5m_valid_bullish": bullish_trigger,
        "trigger_5m_valid_bearish": bearish_trigger,
        "thresholds": {
            "setup_15m_min_abs_score": MIN_SETUP_SCORE,
            "trigger_5m_min_abs_score": MIN_TRIGGER_SCORE,
            "max_opposing_evidence": 1,
            "min_price_evidence": 1,
            "min_momentum_evidence": 1,
        },
    }
