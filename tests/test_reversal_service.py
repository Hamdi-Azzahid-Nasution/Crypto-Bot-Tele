import unittest
import sys
import types
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

# Unit tests do not connect to PostgreSQL. Stub the application's existing
# connection module so repository/service imports remain isolated.
connection_module = types.ModuleType("database.connection")
connection_module.get_connection = lambda: None
sys.modules.setdefault("database.connection", connection_module)
repository_module = types.ModuleType("database.repository")
repository_module.CryptoRepository = object
sys.modules.setdefault("database.repository", repository_module)

from services.signal_service import evaluate_signal_candidate


def row(tf_index, *, close, high, low, ema20, ema50, rsi, hist, upper, middle, lower, adx, plus, minus):
    base = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    duration = {"5m": 5, "15m": 15, "1h": 60}.get(tf_index, 5)
    opened = base + timedelta(minutes=duration * (0 if tf_index == "5m" else 10))
    return {
        "candle_open_time": opened,
        "candle_close_time": opened + timedelta(minutes=duration) - timedelta(milliseconds=1),
        "open_price": close - 1,
        "high_price": high,
        "low_price": low,
        "close_price": close,
        "ema_20": ema20,
        "ema_50": ema50,
        "rsi_14": rsi,
        "macd_line": 0.1,
        "macd_signal": 0.05,
        "macd_histogram": hist,
        "bb_upper": upper,
        "bb_middle": middle,
        "bb_lower": lower,
        "adx_14": adx,
        "plus_di": plus,
        "minus_di": minus,
    }


def bullish_history(tf):
    if tf == "5m":
        duration = 5
    elif tf == "15m":
        duration = 15
    else:
        duration = 60
    base = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    rows = [
        dict(row(tf, close=95, high=97, low=89, ema20=100, ema50=105, rsi=24, hist=-120, upper=110, middle=100, lower=92, adx=45, plus=8, minus=25)),
        dict(row(tf, close=98, high=100, low=90, ema20=100, ema50=105, rsi=28, hist=-85, upper=110, middle=100, lower=91, adx=40, plus=12, minus=18)),
        dict(row(tf, close=102, high=104, low=96, ema20=101, ema50=105, rsi=32, hist=-45, upper=112, middle=101, lower=94, adx=35, plus=24, minus=16)),
    ]
    for i, item in enumerate(rows):
        opened = base + timedelta(minutes=duration * i)
        item["candle_open_time"] = opened
        item["candle_close_time"] = opened + timedelta(minutes=duration) - timedelta(milliseconds=1)
    return rows


def pad_history(history, timeframe, target_count):
    duration = {"5m": 5, "15m": 15, "1h": 60}[timeframe]
    while len(history) < target_count:
        first = dict(history[0])
        first_open = first["candle_open_time"] - timedelta(minutes=duration)
        first["candle_open_time"] = first_open
        first["candle_close_time"] = first_open + timedelta(minutes=duration) - timedelta(milliseconds=1)
        history.insert(0, first)
    return history


def bearish_context_history():
    base = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
    rows = []
    values = [
        (90, 100, 110, 42, -120, 45, 8, 30),
        (92, 101, 109, 36, -85, 40, 10, 27),
        (94, 101, 108, 32, -45, 34, 15, 22),
    ]
    for i, (close, ema20, ema50, rsi, hist, adx, plus, minus) in enumerate(values):
        opened = base + timedelta(hours=i)
        rows.append({
            "candle_open_time": opened,
            "candle_close_time": opened + timedelta(hours=1) - timedelta(milliseconds=1),
            "open_price": close + 1,
            "high_price": close + 2,
            "low_price": close - 2,
            "close_price": close,
            "ema_20": ema20,
            "ema_50": ema50,
            "rsi_14": rsi,
            "macd_line": -1.0,
            "macd_signal": -1.1,
            "macd_histogram": hist,
            "bb_upper": close + 10,
            "bb_middle": close + 5,
            "bb_lower": close - 5,
            "adx_14": adx,
            "plus_di": plus,
            "minus_di": minus,
        })
    return rows


class ReversalServiceTests(unittest.TestCase):
    def test_evaluate_reversal_candidate_uses_all_three_stages(self):
        candidate_close = datetime(2026, 12, 6, 14, 14, 59, 999000, tzinfo=timezone.utc)
        h5 = pad_history(bullish_history("5m"), "5m", 5)
        h15 = pad_history(bullish_history("15m"), "15m", 6)
        h1 = bearish_context_history()
        # Align all three histories to realistic consecutive candle intervals.
        base5 = candidate_close - timedelta(minutes=15) + timedelta(milliseconds=1)
        for i, item in enumerate(h5):
            item["candle_open_time"] = base5 + timedelta(minutes=5 * i)
            item["candle_close_time"] = item["candle_open_time"] + timedelta(minutes=5) - timedelta(milliseconds=1)
        h5[-1]["candle_close_time"] = candidate_close

        base15 = candidate_close - timedelta(minutes=45) + timedelta(milliseconds=1)
        for i, item in enumerate(h15):
            item["candle_open_time"] = base15 + timedelta(minutes=15 * i)
            item["candle_close_time"] = item["candle_open_time"] + timedelta(minutes=15) - timedelta(milliseconds=1)
        h15[-1]["candle_close_time"] = candidate_close

        # The latest completed 1h candle closed 15 minutes before this trigger.
        h1[-1]["candle_close_time"] = candidate_close - timedelta(minutes=15)
        h1[-1]["candle_open_time"] = h1[-1]["candle_close_time"] - timedelta(hours=1) + timedelta(milliseconds=1)
        h1[-2]["candle_open_time"] = h1[-1]["candle_open_time"] - timedelta(hours=1)
        h1[-2]["candle_close_time"] = h1[-2]["candle_open_time"] + timedelta(hours=1) - timedelta(milliseconds=1)
        h1[-3]["candle_open_time"] = h1[-2]["candle_open_time"] - timedelta(hours=1)
        h1[-3]["candle_close_time"] = h1[-3]["candle_open_time"] + timedelta(hours=1) - timedelta(milliseconds=1)

        fake_repo = Mock()
        fake_repo.get_indicator_history.side_effect = lambda symbol_id, timeframe, **kwargs: {
            "5m": h5,
            "15m": h15,
            "1h": h1,
        }[timeframe]

        row_data = {
            "symbol_id": 1,
            "symbol": "BTCUSDT",
            "candle_open_time_5m": h5[-1]["candle_open_time"],
            "candle_close_time_5m": candidate_close,
            "close_price_5m": h5[-1]["close_price"],
        }

        with patch("services.signal_service.CryptoRepository", return_value=fake_repo):
            result = evaluate_signal_candidate(row_data)

        self.assertEqual(result["signal"], "BUY")
        self.assertEqual(result["context_1h"]["prior_trend"], "BEARISH")
        self.assertTrue(result["setup_15m"]["valid_bullish"])
        self.assertTrue(result["trigger_5m"]["valid_bullish"])
        self.assertEqual(fake_repo.get_indicator_history.call_count, 3)


if __name__ == "__main__":
    unittest.main()
