import unittest

from strategy.signal_engine import STRATEGY_VERSION, decide_signal


def make_context(prior_trend="BEARISH", potential_reversal="BULLISH", valid=True, exhausted=True):
    return {
        "valid": valid,
        "prior_trend": prior_trend,
        "potential_reversal": potential_reversal,
        "exhaustion_confirmed": exhausted,
    }


def make_stage(direction="BULLISH", score=2, opposing=0):
    is_bullish = direction == "BULLISH"
    return {
        "score": score,
        "has_price_bullish": is_bullish,
        "has_momentum_bullish": is_bullish,
        "opposing_count_for_bullish": opposing if is_bullish else 0,
        "has_price_bearish": not is_bullish,
        "has_momentum_bearish": not is_bullish,
        "opposing_count_for_bearish": opposing if not is_bullish else 0,
    }


class ThreeTimeframeSignalEngineTests(unittest.TestCase):
    def test_buy_requires_all_three_stages(self):
        result = decide_signal(
            make_context("BEARISH", "BULLISH"),
            make_stage("BULLISH", 2),
            make_stage("BULLISH", 2),
        )
        self.assertEqual(STRATEGY_VERSION, "3.0")
        self.assertEqual(result["signal"], "BUY")

    def test_sell_requires_all_three_stages(self):
        result = decide_signal(
            make_context("BULLISH", "BEARISH"),
            make_stage("BEARISH", -2),
            make_stage("BEARISH", -2),
        )
        self.assertEqual(result["signal"], "SELL")

    def test_hold_when_context_is_missing_or_not_exhausted(self):
        context = make_context("BEARISH", "BULLISH", valid=True, exhausted=False)
        result = decide_signal(context, make_stage(), make_stage())
        self.assertEqual(result["signal"], "HOLD")

    def test_hold_when_15m_setup_does_not_meet_threshold(self):
        result = decide_signal(
            make_context(),
            make_stage("BULLISH", 1),
            make_stage("BULLISH", 2),
        )
        self.assertEqual(result["signal"], "HOLD")

    def test_hold_when_5m_trigger_does_not_meet_threshold(self):
        result = decide_signal(
            make_context(),
            make_stage("BULLISH", 2),
            make_stage("BULLISH", 1),
        )
        self.assertEqual(result["signal"], "HOLD")

    def test_hold_on_timeframe_direction_conflict(self):
        result = decide_signal(
            make_context("BEARISH", "BULLISH"),
            make_stage("BULLISH", 2),
            make_stage("BEARISH", -2),
        )
        self.assertEqual(result["signal"], "HOLD")

    def test_hold_when_opposing_evidence_exceeds_limit(self):
        result = decide_signal(
            make_context(),
            make_stage("BULLISH", 2, opposing=2),
            make_stage("BULLISH", 2),
        )
        self.assertEqual(result["signal"], "HOLD")

    def test_non_dictionary_stage_is_rejected(self):
        with self.assertRaises(TypeError):
            decide_signal(make_context(), 2, make_stage())


if __name__ == "__main__":
    unittest.main()
