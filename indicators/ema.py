
import pandas as pd

from ta.trend import EMAIndicator


def calculate_ema(close: pd.Series) -> dict:
    """
    Menghitung EMA periode 20 dan 50.
    """

    ema20 = EMAIndicator(
        close=close,
        window=20,
        fillna=False
    ).ema_indicator()

    ema50 = EMAIndicator(
        close=close,
        window=50,
        fillna=False
    ).ema_indicator()

    return {
        "ema_20": ema20,
        "ema_50": ema50
    }
