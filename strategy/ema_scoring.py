
def score_ema(close_price, ema_20, ema_50):
    """
    Menentukan skor berdasarkan EMA 20 dan EMA 50.

    Bullish:
        EMA20 > EMA50 dan Close > EMA20

    Bearish:
        EMA20 < EMA50 dan Close < EMA20

    Selain itu:
        Neutral
    """

    close_price = float(close_price)
    ema_20 = float(ema_20)
    ema_50 = float(ema_50)

    if ema_20 > ema_50 and close_price > ema_20:

        return {
            "score": 1,
            "condition": "BULLISH_TREND",
            "flags": []
        }

    elif ema_20 < ema_50 and close_price < ema_20:

        return {
            "score": -1,
            "condition": "BEARISH_TREND",
            "flags": []
        }

    return {
        "score": 0,
        "condition": "MIXED_OR_TRANSITIONAL",
        "flags": []
    }
