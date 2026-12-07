
import pandas as pd

from ta.momentum import RSIIndicator


def calculate_rsi(close: pd.Series) -> pd.Series:
    """
    Menghitung Relative Strength Index periode 14.
    """

    indicator = RSIIndicator(
        close=close,
        window=14,
        fillna=False
    )

    return indicator.rsi()
