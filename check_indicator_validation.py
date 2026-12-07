
import math
import numpy as np
import pandas as pd

from database.repository import CryptoRepository
from indicators.engine import calculate_indicators


# ============================================================
# CONFIGURATION
# ============================================================

TIMEFRAMES = ["15m", "1h"]

EXPECTED_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "BNBUSDT"
]

CANDLE_LIMIT = 200

REL_TOL = 1e-9
ABS_TOL = 1e-8


# ============================================================
# REFERENCE CALCULATIONS
# Menggunakan Pandas primitives sebagai pembanding
# ============================================================

def reference_ema(close, period):
    """
    Perhitungan EMA referensi.
    """

    return close.ewm(
        span=period,
        min_periods=period,
        adjust=False
    ).mean().iloc[-1]


def reference_rsi(close, period=14):
    """
    Perhitungan RSI referensi menggunakan
    exponential smoothing.
    """

    delta = close.diff(1)

    gain = delta.where(delta > 0, 0.0)

    loss = -delta.where(delta < 0, 0.0)

    average_gain = gain.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False
    ).mean()

    average_loss = loss.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False
    ).mean()

    latest_gain = average_gain.iloc[-1]
    latest_loss = average_loss.iloc[-1]

    if latest_loss == 0:
        return 100.0

    relative_strength = latest_gain / latest_loss

    return 100 - (100 / (1 + relative_strength))


def reference_macd(close):
    """
    Perhitungan MACD referensi:
    Fast EMA = 12
    Slow EMA = 26
    Signal = 9
    """

    fast_ema = close.ewm(
        span=12,
        min_periods=12,
        adjust=False
    ).mean()

    slow_ema = close.ewm(
        span=26,
        min_periods=26,
        adjust=False
    ).mean()

    macd_line = fast_ema - slow_ema

    signal_line = macd_line.ewm(
        span=9,
        min_periods=9,
        adjust=False
    ).mean()

    histogram = macd_line - signal_line

    return {
        "macd_line": macd_line.iloc[-1],
        "macd_signal": signal_line.iloc[-1],
        "macd_histogram": histogram.iloc[-1]
    }


def reference_bollinger(close, period=20, multiplier=2):
    """
    Perhitungan Bollinger Bands referensi.
    Menggunakan population standard deviation.
    """

    middle = close.rolling(
        window=period,
        min_periods=period
    ).mean()

    std = close.rolling(
        window=period,
        min_periods=period
    ).std(ddof=0)

    upper = middle + multiplier * std

    lower = middle - multiplier * std

    return {
        "bb_upper": upper.iloc[-1],
        "bb_middle": middle.iloc[-1],
        "bb_lower": lower.iloc[-1]
    }


# ============================================================
# NUMERICAL COMPARISON
# ============================================================

def compare_values(name, actual, expected):
    """
    Membandingkan nilai aktual dengan referensi.
    """

    actual = float(actual)
    expected = float(expected)

    if not math.isfinite(actual):
        return False

    if not math.isfinite(expected):
        return False

    passed = math.isclose(
        actual,
        expected,
        rel_tol=REL_TOL,
        abs_tol=ABS_TOL
    )

    difference = abs(actual - expected)

    print(
        f"{name:<20} "
        f"Actual: {actual:.10f} | "
        f"Reference: {expected:.10f} | "
        f"Diff: {difference:.2e} | "
        f"{'PASS' if passed else 'FAIL'}"
    )

    return passed


# ============================================================
# ADX VALIDATION
# ============================================================

def validate_adx(indicators):
    """
    Memvalidasi rentang nilai ADX, +DI, dan -DI.

    Pemeriksaan ini merupakan sanity check,
    bukan perbandingan independen formula ADX.
    """

    values = {
        "adx_14": indicators["adx_14"],
        "plus_di": indicators["plus_di"],
        "minus_di": indicators["minus_di"]
    }

    passed = True

    print("\nADX / DMI VALIDATION:")

    for name, value in values.items():

        value = float(value)

        valid = (
            math.isfinite(value)
            and 0 <= value <= 100
        )

        print(
            f"{name:<20} "
            f"Value: {value:.8f} | "
            f"{'PASS' if valid else 'FAIL'}"
        )

        if not valid:
            passed = False

    return passed


# ============================================================
# SINGLE DATASET VALIDATION
# ============================================================

def validate_indicator(
    repository,
    symbol,
    symbol_id,
    timeframe
):

    print("\n" + "=" * 80)
    print(f"VALIDATING {symbol} - {timeframe}")
    print("=" * 80)

    # --------------------------------------------------------
    # 1. GET CLOSED CANDLES
    # --------------------------------------------------------

    candles = repository.get_candles(
        symbol_id=symbol_id,
        timeframe=timeframe,
        limit=CANDLE_LIMIT,
        closed_only=True
    )

    if len(candles) < 60:

        raise ValueError(
            "Jumlah candle tertutup tidak mencukupi."
        )

    # --------------------------------------------------------
    # 2. CALCULATE USING INDICATOR ENGINE
    # --------------------------------------------------------

    result = calculate_indicators(
        candles=candles,
        symbol=symbol,
        timeframe=timeframe
    )

    actual = result["indicators"]

    # --------------------------------------------------------
    # 3. PREPARE REFERENCE DATA
    # --------------------------------------------------------

    df = pd.DataFrame(candles)

    df = df.sort_values(
        "open_time"
    ).reset_index(drop=True)

    close = pd.to_numeric(
        df["close_price"],
        errors="raise"
    ).astype(float)

    # --------------------------------------------------------
    # 4. CALCULATE REFERENCE INDICATORS
    # --------------------------------------------------------

    reference_values = {}

    reference_values["ema_20"] = reference_ema(
        close, 20
    )

    reference_values["ema_50"] = reference_ema(
        close, 50
    )

    reference_values["rsi_14"] = reference_rsi(
        close, 14
    )

    reference_values.update(
        reference_macd(close)
    )

    reference_values.update(
        reference_bollinger(close)
    )

    # --------------------------------------------------------
    # 5. COMPARE NUMERICAL RESULTS
    # --------------------------------------------------------

    comparison_results = []

    print("\nNUMERICAL VALIDATION:")

    for name, expected in reference_values.items():

        passed = compare_values(
            name=name,
            actual=actual[name],
            expected=expected
        )

        comparison_results.append(passed)

    # --------------------------------------------------------
    # 6. CHECK MACD IDENTITY
    # --------------------------------------------------------

    macd_identity = (
        actual["macd_histogram"]
        -
        (
            actual["macd_line"]
            - actual["macd_signal"]
        )
    )

    identity_passed = math.isclose(
        macd_identity,
        0.0,
        rel_tol=REL_TOL,
        abs_tol=ABS_TOL
    )

    print(
        f"\nMACD Histogram Identity: "
        f"{'PASS' if identity_passed else 'FAIL'}"
    )

    comparison_results.append(identity_passed)

    # --------------------------------------------------------
    # 7. CHECK BOLLINGER ORDER
    # --------------------------------------------------------

    bb_passed = (
        actual["bb_lower"]
        <= actual["bb_middle"]
        <= actual["bb_upper"]
    )

    print(
        f"Bollinger Band Order: "
        f"{'PASS' if bb_passed else 'FAIL'}"
    )

    comparison_results.append(bb_passed)

    # --------------------------------------------------------
    # 8. CHECK RSI RANGE
    # --------------------------------------------------------

    rsi = actual["rsi_14"]

    rsi_passed = (
        math.isfinite(rsi)
        and 0 <= rsi <= 100
    )

    print(
        f"RSI Range: "
        f"{'PASS' if rsi_passed else 'FAIL'}"
    )

    comparison_results.append(rsi_passed)

    # --------------------------------------------------------
    # 9. CHECK ADX AND DMI
    # --------------------------------------------------------

    adx_passed = validate_adx(actual)

    comparison_results.append(adx_passed)

    # --------------------------------------------------------
    # 10. FINAL RESULT
    # --------------------------------------------------------

    success = all(comparison_results)

    print("\n" + "-" * 80)

    print(
        f"RESULT: {'PASS' if success else 'FAIL'}"
    )

    print("-" * 80)

    return success


# ============================================================
# MAIN
# ============================================================

def main():

    repository = CryptoRepository()

    all_symbols = repository.list_symbols(
        active_only=True
    )

    symbol_map = {
        item["symbol"]: item
        for item in all_symbols
        if item["exchange"].upper() == "BINANCE"
    }

    missing = [
        symbol
        for symbol in EXPECTED_SYMBOLS
        if symbol not in symbol_map
    ]

    if missing:

        raise RuntimeError(
            f"Symbol tidak ditemukan: {missing}"
        )

    successful = 0
    failed = 0

    print("=" * 80)
    print("TECHNICAL INDICATOR NUMERICAL VALIDATION")
    print("=" * 80)

    for symbol in EXPECTED_SYMBOLS:

        symbol_id = symbol_map[symbol]["id"]

        for timeframe in TIMEFRAMES:

            try:

                passed = validate_indicator(
                    repository=repository,
                    symbol=symbol,
                    symbol_id=symbol_id,
                    timeframe=timeframe
                )

                if passed:
                    successful += 1
                else:
                    failed += 1

            except Exception as error:

                failed += 1

                print(
                    f"\nVALIDATION ERROR "
                    f"{symbol} {timeframe}: {error}"
                )

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    total = successful + failed

    print("\n" + "=" * 80)
    print("NUMERICAL VALIDATION SUMMARY")
    print("=" * 80)

    print(f"Total combinations : {total}")
    print(f"Successful         : {successful}")
    print(f"Failed             : {failed}")

    print("=" * 80)

    if failed == 0 and total == 10:

        print(
            "\nALL NUMERICAL VALIDATIONS PASSED!"
        )

        return True

    print(
        "\nNUMERICAL VALIDATION FAILED."
    )

    return False


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    success = main()

    if not success:
        raise SystemExit(1)
