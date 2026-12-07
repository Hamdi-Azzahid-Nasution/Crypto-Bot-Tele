
from strategy.ema_scoring import score_ema
from strategy.rsi_scoring import score_rsi
from strategy.macd_scoring import score_macd
from strategy.bollinger_scoring import score_bollinger
from strategy.adx_scoring import score_adx
from strategy.scoring_engine import calculate_timeframe_score


def check(name, actual, expected):
    passed = actual == expected

    print(
        f"{name:<45} "
        f"{'PASS' if passed else 'FAIL'}"
    )

    if not passed:
        raise AssertionError(
            f"{name}: expected {expected}, got {actual}"
        )


def main():

    print("=" * 70)
    print("SCORING RULES UNIT TEST")
    print("=" * 70)

    # ========================================================
    # EMA
    # ========================================================

    print("\n1. EMA SCORING")

    check(
        "EMA bullish",
        score_ema(105, 103, 100)["score"],
        1
    )

    check(
        "EMA bearish",
        score_ema(95, 97, 100)["score"],
        -1
    )

    check(
        "EMA mixed",
        score_ema(105, 99, 100)["score"],
        0
    )

    # ========================================================
    # RSI
    # ========================================================

    print("\n2. RSI SCORING")

    check("RSI 70 overbought", score_rsi(70)["score"], 0)
    check("RSI 69 bullish", score_rsi(69)["score"], 1)
    check("RSI 55 bullish boundary", score_rsi(55)["score"], 1)
    check("RSI 50 neutral", score_rsi(50)["score"], 0)
    check("RSI 45 bearish boundary", score_rsi(45)["score"], -1)
    check("RSI 31 bearish", score_rsi(31)["score"], -1)
    check("RSI 30 oversold", score_rsi(30)["score"], 0)

    # ========================================================
    # MACD
    # ========================================================

    print("\n3. MACD SCORING")

    check("MACD positive histogram", score_macd(1)["score"], 1)
    check("MACD negative histogram", score_macd(-1)["score"], -1)
    check("MACD zero histogram", score_macd(0)["score"], 0)

    # ========================================================
    # BOLLINGER BANDS
    # ========================================================

    print("\n4. BOLLINGER SCORING")

    check(
        "BB bullish",
        score_bollinger(105, 110, 100, 90)["score"],
        1
    )

    check(
        "BB bearish",
        score_bollinger(95, 110, 100, 90)["score"],
        -1
    )

    check(
        "BB middle neutral",
        score_bollinger(100, 110, 100, 90)["score"],
        0
    )

    check(
        "BB upper breakout",
        score_bollinger(115, 110, 100, 90)["score"],
        0
    )

    check(
        "BB lower breakdown",
        score_bollinger(85, 110, 100, 90)["score"],
        0
    )

    # ========================================================
    # ADX
    # ========================================================

    print("\n5. ADX SCORING")

    check(
        "ADX strong bullish",
        score_adx(30, 30, 15)["score"],
        1
    )

    check(
        "ADX strong bearish",
        score_adx(30, 15, 30)["score"],
        -1
    )

    check(
        "ADX weak trend",
        score_adx(20, 30, 15)["score"],
        0
    )

    check(
        "ADX equal DI",
        score_adx(30, 20, 20)["score"],
        0
    )

    # ========================================================
    # COMBINED SCORING ENGINE
    # ========================================================

    print("\n6. COMBINED SCORING")

    bullish_indicators = {
        "ema_20": 103,
        "ema_50": 100,
        "rsi_14": 60,
        "macd_histogram": 1,
        "bb_upper": 110,
        "bb_middle": 100,
        "bb_lower": 90,
        "adx_14": 30,
        "plus_di": 30,
        "minus_di": 15
    }

    bullish_result = calculate_timeframe_score(
        close_price=105,
        indicators=bullish_indicators
    )

    check(
        "Combined bullish score",
        bullish_result["score"],
        5
    )

    bearish_indicators = {
        "ema_20": 97,
        "ema_50": 100,
        "rsi_14": 40,
        "macd_histogram": -1,
        "bb_upper": 110,
        "bb_middle": 100,
        "bb_lower": 90,
        "adx_14": 30,
        "plus_di": 15,
        "minus_di": 30
    }

    bearish_result = calculate_timeframe_score(
        close_price=95,
        indicators=bearish_indicators
    )

    check(
        "Combined bearish score",
        bearish_result["score"],
        -5
    )

    print("\n" + "=" * 70)
    print("ALL SCORING RULES PASSED!")
    print("=" * 70)


if __name__ == "__main__":
    main()
