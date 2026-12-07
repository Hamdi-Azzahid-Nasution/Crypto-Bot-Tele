import unittest
from strategy.reversal_scoring import calculate_reversal_score, evaluate_trend_context
from strategy.signal_engine import decide_signal


def candle(
    close=95, high=97, low=90, ema20=100, ema50=105, rsi=25,
    macd=-120, upper=110, middle=100, lower=92, adx=35,
    plus=10, minus=20, idx=0,
):
    from datetime import datetime, timezone, timedelta
    return {
        "candle_open_time": datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=5 * idx),
        "candle_close_time": datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=5 * idx + 4),
        "open_price": close - 1,
        "high_price": high,
        "low_price": low,
        "close_price": close,
        "ema_20": ema20,
        "ema_50": ema50,
        "rsi_14": rsi,
        "macd_histogram": macd,
        "bb_upper": upper,
        "bb_middle": middle,
        "bb_lower": lower,
        "adx_14": adx,
        "plus_di": plus,
        "minus_di": minus,
    }


class ReversalScoringTests(unittest.TestCase):
    def test_bullish_reversal_evidence(self):
        history = [
            candle(close=95, low=89, rsi=24, macd=-120, lower=92, plus=8, minus=25, idx=0),
            candle(close=98, low=90, rsi=28, macd=-85, lower=91, plus=12, minus=18, idx=1),
            candle(close=102, high=104, low=96, ema20=101, ema50=105,
                   rsi=32, macd=-45, lower=94, plus=24, minus=16, idx=2),
        ]
        result = calculate_reversal_score(history, active_window=3, price_max_age=1, momentum_max_age=2)
        self.assertEqual(result["score"], 5)
        self.assertTrue(result["valid_bullish"])
        self.assertEqual(result["components"]["rsi"]["condition"], "RSI_EXITED_OVERSOLD")
        self.assertEqual(result["components"]["macd"]["condition"], "MACD_BEARISH_MOMENTUM_WEAKENING")

    def test_rsi_still_falling_in_oversold_is_not_bullish_evidence(self):
        history = [
            candle(rsi=29, macd=-100, idx=0),
            candle(rsi=25, macd=-120, idx=1),
            candle(rsi=21, macd=-145, idx=2),
        ]
        result = calculate_reversal_score(history, active_window=3)
        self.assertEqual(result["components"]["rsi"]["score"], 0)
        self.assertEqual(result["components"]["rsi"]["condition"], "NO_RECENT_REVERSAL_EVIDENCE")

    def test_bearish_reversal_evidence(self):
        history = [
            candle(close=110, high=112, rsi=78, macd=120, upper=108, plus=25, minus=8, idx=0),
            candle(close=108, high=111, low=101, rsi=74, macd=85, upper=109, lower=90, plus=18, minus=12, idx=1),
            candle(close=104, high=106, low=102, ema20=105, ema50=100,
                   rsi=68, macd=45, upper=107, lower=90, plus=16, minus=24, idx=2),
        ]
        # Current close is below current upper; previous high touched previous upper.
        result = calculate_reversal_score(history, active_window=3, price_max_age=1, momentum_max_age=2)
        self.assertEqual(result["score"], -5)
        self.assertTrue(result["valid_bearish"])
        self.assertEqual(result["components"]["rsi"]["condition"], "RSI_EXITED_OVERBOUGHT")

    def test_context_requires_prior_trend_and_exhaustion(self):
        history = [
            candle(close=90, ema20=100, ema50=110, rsi=42, macd=-120, adx=45, plus=8, minus=30, idx=0),
            candle(close=92, ema20=101, ema50=109, rsi=36, macd=-85, adx=40, plus=10, minus=27, idx=1),
            candle(close=94, ema20=101, ema50=108, rsi=32, macd=-45, adx=34, plus=15, minus=22, idx=2),
        ]
        context = evaluate_trend_context(history)
        self.assertEqual(context["prior_trend"], "BEARISH")
        self.assertEqual(context["potential_reversal"], "BULLISH")
        self.assertTrue(context["exhaustion_confirmed"])

    def test_signal_engine_requires_all_three_stages(self):
        context = {
            "valid": True,
            "prior_trend": "BEARISH",
            "potential_reversal": "BULLISH",
            "exhaustion_confirmed": True,
        }
        stage = {
            "score": 3,
            "has_price_bullish": True,
            "has_momentum_bullish": True,
            "opposing_count_for_bullish": 0,
            "has_price_bearish": False,
            "has_momentum_bearish": False,
            "opposing_count_for_bearish": 3,
        }
        self.assertEqual(decide_signal(context, stage, stage)["signal"], "BUY")
        self.assertEqual(decide_signal(context, stage, {**stage, "score": 1})["signal"], "HOLD")


if __name__ == "__main__":
    unittest.main()
