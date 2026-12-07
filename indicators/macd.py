
import pandas as pd

from ta.trend import MACD


def calculate_macd(close: pd.Series) -> dict:
    """
    Menghitung MACD, Signal Line,
    dan MACD Histogram.
    """

    indicator = MACD(
        close=close,
        window_fast=12,
        window_slow=26,
        window_sign=9,
        fillna=False
    )

    return {
        "macd_line": indicator.macd(),
        "macd_signal": indicator.macd_signal(),
        "macd_histogram": indicator.macd_diff()
    }
