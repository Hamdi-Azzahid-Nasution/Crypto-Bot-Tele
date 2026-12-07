
import pandas as pd

from ta.volatility import BollingerBands


def calculate_bollinger(close: pd.Series) -> dict:
    """
    Menghitung Bollinger Bands periode 20
    dengan standar deviasi 2.
    """

    indicator = BollingerBands(
        close=close,
        window=20,
        window_dev=2,
        fillna=False
    )

    return {
        "bb_upper": indicator.bollinger_hband(),
        "bb_middle": indicator.bollinger_mavg(),
        "bb_lower": indicator.bollinger_lband()
    }
