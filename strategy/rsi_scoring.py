
def score_rsi(rsi_14):
    """
    Scoring RSI periode 14.

    55 <= RSI < 70 : Bullish
    45 < RSI < 55  : Neutral
    30 < RSI <= 45 : Bearish
    RSI >= 70      : Overbought warning
    RSI <= 30      : Oversold warning
    """

    rsi_14 = float(rsi_14)

    if not 0 <= rsi_14 <= 100:
        raise ValueError("RSI harus berada antara 0 dan 100.")

    if rsi_14 >= 70:

        return {
            "score": 0,
            "condition": "OVERBOUGHT",
            "flags": ["RSI_OVERBOUGHT"]
        }

    elif rsi_14 <= 30:

        return {
            "score": 0,
            "condition": "OVERSOLD",
            "flags": ["RSI_OVERSOLD"]
        }

    elif rsi_14 >= 55:

        return {
            "score": 1,
            "condition": "BULLISH_MOMENTUM",
            "flags": []
        }

    elif rsi_14 > 45:

        return {
            "score": 0,
            "condition": "NEUTRAL_MOMENTUM",
            "flags": []
        }

    else:

        return {
            "score": -1,
            "condition": "BEARISH_MOMENTUM",
            "flags": []
        }
