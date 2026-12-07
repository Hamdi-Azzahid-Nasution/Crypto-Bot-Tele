
from strategy.signal_engine import decide_signal


# ============================================================
# TEST CASES
# ============================================================

TEST_CASES = [

    {
        "name": "Strong BUY",
        "score_15m": 4,
        "score_1h": 3,
        "expected": "BUY"
    },

    {
        "name": "BUY at exact threshold",
        "score_15m": 3,
        "score_1h": 2,
        "expected": "BUY"
    },

    {
        "name": "15m bullish but 1h insufficient",
        "score_15m": 4,
        "score_1h": 1,
        "expected": "HOLD"
    },

    {
        "name": "1h bullish but 15m insufficient",
        "score_15m": 2,
        "score_1h": 4,
        "expected": "HOLD"
    },

    {
        "name": "Strong SELL",
        "score_15m": -4,
        "score_1h": -3,
        "expected": "SELL"
    },

    {
        "name": "SELL at exact threshold",
        "score_15m": -3,
        "score_1h": -2,
        "expected": "SELL"
    },

    {
        "name": "15m bearish but 1h insufficient",
        "score_15m": -4,
        "score_1h": -1,
        "expected": "HOLD"
    },

    {
        "name": "Opposite bullish and bearish",
        "score_15m": 4,
        "score_1h": -3,
        "expected": "HOLD"
    },

    {
        "name": "Opposite bearish and bullish",
        "score_15m": -4,
        "score_1h": 3,
        "expected": "HOLD"
    },

    {
        "name": "Both neutral",
        "score_15m": 0,
        "score_1h": 0,
        "expected": "HOLD"
    },

    {
        "name": "Both weak bullish",
        "score_15m": 2,
        "score_1h": 1,
        "expected": "HOLD"
    },

    {
        "name": "Both weak bearish",
        "score_15m": -2,
        "score_1h": -1,
        "expected": "HOLD"
    }
]


# ============================================================
# MAIN TEST
# ============================================================

def main():

    successful = 0
    failed = 0

    print("=" * 75)
    print("MULTI-TIMEFRAME SIGNAL DECISION TEST")
    print("=" * 75)

    for test in TEST_CASES:

        result = decide_signal(
            score_15m=test["score_15m"],
            score_1h=test["score_1h"]
        )

        actual = result["signal"]

        passed = actual == test["expected"]

        print(
            f"{test['name']:<45} "
            f"{'PASS' if passed else 'FAIL'}"
        )

        print(
            f"  15m: {test['score_15m']:+d} | "
            f"1h: {test['score_1h']:+d} | "
            f"Expected: {test['expected']} | "
            f"Actual: {actual}"
        )

        if passed:

            successful += 1

        else:

            failed += 1

    # ========================================================
    # VALIDATION TESTS
    # ========================================================

    print("\n" + "=" * 75)
    print("INPUT VALIDATION TEST")
    print("=" * 75)

    invalid_inputs = [
        (6, 2),
        (-6, -2),
        (3.5, 2),
        (True, 2),
        (None, 2)
    ]

    for score_15m, score_1h in invalid_inputs:

        try:

            decide_signal(
                score_15m=score_15m,
                score_1h=score_1h
            )

            raise AssertionError(
                "Invalid score seharusnya ditolak."
            )

        except (TypeError, ValueError):

            print(
                f"Invalid input ({score_15m}, {score_1h}) PASS"
            )

            successful += 1

    # ========================================================
    # FINAL SUMMARY
    # ========================================================

    print("\n" + "=" * 75)
    print("SIGNAL DECISION TEST SUMMARY")
    print("=" * 75)

    print(f"Successful : {successful}")
    print(f"Failed     : {failed}")

    if failed == 0:

        print("\nALL SIGNAL DECISION TESTS PASSED!")

    else:

        print("\nSIGNAL DECISION TEST FAILED.")

        raise SystemExit(1)


if __name__ == "__main__":
    main()
