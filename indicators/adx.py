
import pandas as pd

from ta.trend import ADXIndicator


def calculate_adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series
) -> dict:
    """
    Menghitung ADX periode 14,
    termasuk +DI dan -DI.
    """

    indicator = ADXIndicator(
        high=high,
        low=low,
        close=close,
        window=14,
        fillna=False
    )

    return {
        "adx_14": indicator.adx(),
        "plus_di": indicator.adx_pos(),
        "minus_di": indicator.adx_neg()
    }
