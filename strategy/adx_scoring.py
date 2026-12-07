
def score_adx(adx_14, plus_di, minus_di):
    """
    Menentukan skor berdasarkan kekuatan dan arah tren.

    ADX >= 25 dan +DI > -DI : Bullish
    ADX >= 25 dan -DI > +DI : Bearish
    ADX < 25                : Neutral
    +DI = -DI               : Neutral
    """

    adx_14 = float(adx_14)
    plus_di = float(plus_di)
    minus_di = float(minus_di)

    for name, value in [
        ("ADX", adx_14),
        ("Plus DI", plus_di),
        ("Minus DI", minus_di)
    ]:

        if not 0 <= value <= 100:
            raise ValueError(
                f"{name} harus berada antara 0 dan 100."
            )

    if adx_14 < 25:

        return {
            "score": 0,
            "condition": "WEAK_TREND",
            "flags": ["ADX_WEAK_TREND"]
        }

    elif plus_di > minus_di:

        return {
            "score": 1,
            "condition": "STRONG_BULLISH_TREND",
            "flags": []
        }

    elif minus_di > plus_di:

        return {
            "score": -1,
            "condition": "STRONG_BEARISH_TREND",
            "flags": []
        }

    return {
        "score": 0,
        "condition": "DIRECTION_NEUTRAL",
        "flags": []
    }
