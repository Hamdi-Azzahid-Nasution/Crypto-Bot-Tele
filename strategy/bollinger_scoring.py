
def score_bollinger(
    close_price,
    bb_upper,
    bb_middle,
    bb_lower
):
    """
    Menentukan skor berdasarkan posisi Close
    terhadap Bollinger Bands.

    Middle < Close <= Upper : Bullish
    Lower <= Close < Middle : Bearish
    Close = Middle          : Neutral
    Close > Upper           : Upper breakout warning
    Close < Lower           : Lower breakout warning
    """

    close_price = float(close_price)
    bb_upper = float(bb_upper)
    bb_middle = float(bb_middle)
    bb_lower = float(bb_lower)

    if not bb_lower <= bb_middle <= bb_upper:

        raise ValueError(
            "Urutan Bollinger Bands tidak valid."
        )

    if close_price > bb_upper:

        return {
            "score": 0,
            "condition": "UPPER_BAND_BREAKOUT",
            "flags": ["BB_UPPER_BREAKOUT"]
        }

    elif close_price < bb_lower:

        return {
            "score": 0,
            "condition": "LOWER_BAND_BREAKDOWN",
            "flags": ["BB_LOWER_BREAKDOWN"]
        }

    elif bb_middle < close_price <= bb_upper:

        return {
            "score": 1,
            "condition": "BULLISH_PRICE_POSITION",
            "flags": []
        }

    elif bb_lower <= close_price < bb_middle:

        return {
            "score": -1,
            "condition": "BEARISH_PRICE_POSITION",
            "flags": []
        }

    return {
        "score": 0,
        "condition": "MIDDLE_BAND_NEUTRAL",
        "flags": []
    }
