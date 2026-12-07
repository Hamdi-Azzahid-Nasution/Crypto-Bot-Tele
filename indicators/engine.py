
import math

import pandas as pd

from indicators.ema import calculate_ema
from indicators.rsi import calculate_rsi
from indicators.macd import calculate_macd
from indicators.bollinger import calculate_bollinger
from indicators.adx import calculate_adx


# ============================================================
# CONFIGURATION
# ============================================================

MIN_HISTORY = 60

ALLOWED_TIMEFRAMES = ("5m","15m", "1h")


INDICATOR_COLUMNS = [
    "ema_20",
    "ema_50",
    "rsi_14",
    "macd_line",
    "macd_signal",
    "macd_histogram",
    "bb_upper",
    "bb_middle",
    "bb_lower",
    "adx_14",
    "plus_di",
    "minus_di"
]


# ============================================================
# TECHNICAL INDICATOR ENGINE
# ============================================================

def calculate_indicators(
    candles,
    symbol,
    timeframe
):
    """
    Menghitung seluruh indikator teknikal.

    Input:
    - candles: Data candlestick dari PostgreSQL.
    - symbol: BTCUSDT, ETHUSDT, dan seterusnya.
    - timeframe: 15m atau 1h.

    Output:
    - Nilai 12 komponen indikator pada candle terakhir.
    - Waktu candle.
    - Harga penutupan terakhir.
    """

    # ========================================================
    # 1. INPUT VALIDATION
    # ========================================================

    if timeframe not in ALLOWED_TIMEFRAMES:

        raise ValueError(
            f"Timeframe tidak didukung: {timeframe}"
        )

    if not candles:

        raise ValueError(
            f"Tidak ada data candle untuk {symbol} {timeframe}."
        )

    if len(candles) < MIN_HISTORY:

        raise ValueError(
            f"Data tidak mencukupi untuk indikator. "
            f"Minimal {MIN_HISTORY} candle, "
            f"diterima {len(candles)}."
        )

    # ========================================================
    # 2. CONVERT TO DATAFRAME
    # ========================================================

    df = pd.DataFrame(candles)

    required_columns = [
        "open_time",
        "close_time",
        "high_price",
        "low_price",
        "close_price",
        "is_closed"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:

        raise ValueError(
            f"Kolom candle tidak lengkap: {missing_columns}"
        )

    # Memastikan seluruh data berasal dari candle tertutup
    if not df["is_closed"].map(
        lambda value: value is True or value == True
    ).all():

        raise ValueError(
            "Indicator Engine hanya menerima candle yang sudah closed."
        )

    # ========================================================
    # 3. TIMESTAMP NORMALIZATION
    # ========================================================

    df["open_time"] = pd.to_datetime(
        df["open_time"],
        utc=True,
        errors="coerce"
    )

    df["close_time"] = pd.to_datetime(
        df["close_time"],
        utc=True,
        errors="coerce"
    )

    if (
        df["open_time"].isna().any()
        or df["close_time"].isna().any()
    ):

        raise ValueError(
            "Terdapat timestamp candle yang tidak valid."
        )

    df = (
        df.sort_values("open_time")
        .reset_index(drop=True)
    )

    if df["open_time"].duplicated().any():

        raise ValueError(
            "Ditemukan candle dengan open_time duplikat."
        )

    # ========================================================
    # 4. NUMERIC CONVERSION
    # ========================================================

    numeric_columns = [
        "high_price",
        "low_price",
        "close_price"
    ]

    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

        if df[column].isna().any():

            raise ValueError(
                f"Data numerik tidak valid pada kolom {column}."
            )

    # Memastikan nilai harga finite
    for column in numeric_columns:

        if not df[column].map(math.isfinite).all():

            raise ValueError(
                f"Nilai non-finite ditemukan pada {column}."
            )

    if (df["high_price"] < df["low_price"]).any():

        raise ValueError(
            "Ditemukan High lebih rendah dari Low."
        )

    if (df["close_price"] <= 0).any():

        raise ValueError(
            "Harga penutupan harus positif."
        )

    # ========================================================
    # 5. PREPARE PRICE SERIES
    # ========================================================

    close = df["close_price"]

    high = df["high_price"]

    low = df["low_price"]

    # ========================================================
    # 6. CALCULATE EMA
    # ========================================================

    ema_results = calculate_ema(close)

    df["ema_20"] = ema_results["ema_20"]

    df["ema_50"] = ema_results["ema_50"]

    # ========================================================
    # 7. CALCULATE RSI
    # ========================================================

    df["rsi_14"] = calculate_rsi(close)

    # ========================================================
    # 8. CALCULATE MACD
    # ========================================================

    macd_results = calculate_macd(close)

    for column, values in macd_results.items():

        df[column] = values

    # ========================================================
    # 9. CALCULATE BOLLINGER BANDS
    # ========================================================

    bb_results = calculate_bollinger(close)

    for column, values in bb_results.items():

        df[column] = values

    # ========================================================
    # 10. CALCULATE ADX
    # ========================================================

    adx_results = calculate_adx(
        high=high,
        low=low,
        close=close
    )

    for column, values in adx_results.items():

        df[column] = values

    # ========================================================
    # 11. GET LATEST CANDLE
    # ========================================================

    latest = df.iloc[-1]

    indicator_values = {}

    for column in INDICATOR_COLUMNS:

        value = latest[column]

        if pd.isna(value):

            raise ValueError(
                f"Nilai indikator {column} belum tersedia "
                f"untuk {symbol} {timeframe}."
            )

        value = float(value)

        if not math.isfinite(value):

            raise ValueError(
                f"Nilai indikator {column} tidak finite."
            )

        indicator_values[column] = value

    # ========================================================
    # 12. RETURN RESULTS
    # ========================================================

    return {
        "symbol": symbol,
        "timeframe": timeframe,

        "candle_open_time": (
            latest["open_time"].to_pydatetime()
        ),

        "candle_close_time": (
            latest["close_time"].to_pydatetime()
        ),

        "close_price": float(
            latest["close_price"]
        ),

        "history_count": len(df),

        "indicators": indicator_values
    }
