
def score_macd(macd_histogram):
    """
    Menentukan skor berdasarkan MACD Histogram.

    Histogram > 0 : Bullish
    Histogram < 0 : Bearish
    Histogram = 0 : Neutral
    """

    macd_histogram = float(macd_histogram)

    if macd_histogram > 0:

        return {
            "score": 1,
            "condition": "BULLISH_MOMENTUM",
            "flags": []
        }

    elif macd_histogram < 0:

        return {
            "score": -1,
            "condition": "BEARISH_MOMENTUM",
            "flags": []
        }

    return {
        "score": 0,
        "condition": "NEUTRAL_MOMENTUM",
        "flags": []
    }
