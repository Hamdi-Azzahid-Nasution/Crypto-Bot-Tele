
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from database.repository import CryptoRepository


# ============================================================
# VALIDATION CONFIGURATION
# ============================================================

EXPECTED_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "BNBUSDT"
]

TIMEFRAMES = {
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1)
}

EXPECTED_MIN_CANDLES = 200

EXCHANGE = "BINANCE"


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def to_decimal(value):
    """
    Mengubah nilai menjadi Decimal untuk validasi numerik.
    """

    try:
        return Decimal(str(value))

    except (InvalidOperation, TypeError, ValueError):
        return None


def check_timezone(value):
    """
    Memeriksa apakah datetime memiliki timezone.
    """

    return (
        value is not None
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


# ============================================================
# 1. OHLC AND VOLUME VALIDATION
# ============================================================

def validate_ohlc(candle):

    errors = []

    open_price = to_decimal(candle["open_price"])
    high_price = to_decimal(candle["high_price"])
    low_price = to_decimal(candle["low_price"])
    close_price = to_decimal(candle["close_price"])

    base_volume = to_decimal(candle["base_volume"])
    quote_volume = to_decimal(candle["quote_volume"])

    prices = {
        "Open": open_price,
        "High": high_price,
        "Low": low_price,
        "Close": close_price
    }

    # Memeriksa apakah semua harga valid
    for name, value in prices.items():

        if value is None:
            errors.append(
                f"{name} price bukan angka valid."
            )

        elif not value.is_finite() or value <= 0:
            errors.append(
                f"{name} price harus positif dan finite."
            )

    # Memeriksa hubungan OHLC jika semua harga valid
    if all(value is not None for value in prices.values()):

        if all(value.is_finite() for value in prices.values()):

            if high_price < low_price:
                errors.append(
                    "High price lebih rendah daripada Low price."
                )

            if high_price < max(open_price, close_price):
                errors.append(
                    "High price lebih rendah daripada Open/Close."
                )

            if low_price > min(open_price, close_price):
                errors.append(
                    "Low price lebih tinggi daripada Open/Close."
                )

    # Memeriksa volume
    volumes = {
        "Base volume": base_volume,
        "Quote volume": quote_volume
    }

    for name, value in volumes.items():

        if value is None:
            errors.append(
                f"{name} bukan angka valid."
            )

        elif not value.is_finite() or value < 0:
            errors.append(
                f"{name} harus non-negatif dan finite."
            )

    # Memeriksa trade count
    trade_count = candle["trade_count"]

    if trade_count is None or trade_count < 0:
        errors.append(
            "Trade count tidak boleh negatif."
        )

    return errors


# ============================================================
# 2. TIMEFRAME VALIDATION
# ============================================================

def validate_timeframe(candle, timeframe):

    errors = []

    open_time = candle["open_time"]
    close_time = candle["close_time"]

    if not check_timezone(open_time):
        errors.append(
            "Open time tidak memiliki timezone."
        )
        return errors

    if not check_timezone(close_time):
        errors.append(
            "Close time tidak memiliki timezone."
        )
        return errors

    if close_time < open_time:
        errors.append(
            "Close time lebih awal daripada Open time."
        )
        return errors

    duration = TIMEFRAMES[timeframe]

    # Binance menggunakan close timestamp inklusif.
    # Contoh candle 15m:
    # 00:00:00.000 sampai 00:14:59.999

    expected_close_time = (
        open_time
        + duration
        - timedelta(milliseconds=1)
    )

    if close_time != expected_close_time:

        errors.append(
            f"Durasi candle tidak sesuai timeframe {timeframe}."
        )

    # Memastikan open time berada pada batas interval
    if timeframe == "15m":

        valid_minute = open_time.minute % 15 == 0

    else:

        valid_minute = open_time.minute == 0

    if (
        not valid_minute
        or open_time.second != 0
        or open_time.microsecond != 0
    ):

        errors.append(
            f"Open time tidak sesuai batas interval {timeframe}."
        )

    return errors


# ============================================================
# 3. CHRONOLOGICAL AND CONTINUITY VALIDATION
# ============================================================

def validate_candle_sequence(candles, timeframe):

    errors = []

    if not candles:
        return errors

    expected_interval = TIMEFRAMES[timeframe]

    open_times = [
        candle["open_time"]
        for candle in candles
    ]

    # Memeriksa urutan waktu
    if open_times != sorted(open_times):

        errors.append(
            "Candlestick tidak tersusun secara kronologis."
        )

    # Memeriksa duplikasi waktu pembukaan
    if len(open_times) != len(set(open_times)):

        errors.append(
            "Ditemukan duplicate open_time."
        )

    # Memeriksa kontinuitas antar-candle
    for index in range(1, len(candles)):

        previous_time = candles[index - 1]["open_time"]

        current_time = candles[index]["open_time"]

        difference = current_time - previous_time

        if difference != expected_interval:

            errors.append(
                f"Gap waktu ditemukan antara "
                f"{previous_time} dan {current_time}. "
                f"Selisih: {difference}."
            )

    return errors


# ============================================================
# 4. CANDLE STATUS VALIDATION
# ============================================================

def validate_candle_status(candles):

    errors = []

    if not candles:
        return errors

    open_indices = [
        index
        for index, candle in enumerate(candles)
        if not candle["is_closed"]
    ]

    # Maksimal satu candle terbuka dalam satu timeframe
    if len(open_indices) > 1:

        errors.append(
            "Terdapat lebih dari satu candle yang belum ditutup."
        )

    # Candle terbuka harus menjadi candle terakhir
    if open_indices and open_indices[-1] != len(candles) - 1:

        errors.append(
            "Candle yang belum ditutup bukan candle terakhir."
        )

    return errors


# ============================================================
# 5. VALIDATE ONE PAIR AND TIMEFRAME
# ============================================================

def validate_dataset(
    repository,
    symbol,
    symbol_id,
    timeframe
):

    errors = []

    candles = repository.get_candles(
        symbol_id=symbol_id,
        timeframe=timeframe,
        limit=5000,
        closed_only=False
    )

    total_candles = len(candles)

    if total_candles < EXPECTED_MIN_CANDLES:

        errors.append(
            f"Jumlah candle kurang dari "
            f"{EXPECTED_MIN_CANDLES}."
        )

    # Memeriksa semua candle
    for index, candle in enumerate(candles):

        candle_label = (
            f"Candle #{index + 1} "
            f"({candle['open_time']})"
        )

        candle_errors = []

        candle_errors.extend(
            validate_ohlc(candle)
        )

        candle_errors.extend(
            validate_timeframe(candle, timeframe)
        )

        for error in candle_errors:

            errors.append(
                f"{candle_label}: {error}"
            )

    # Memeriksa urutan dan kontinuitas
    errors.extend(
        validate_candle_sequence(
            candles,
            timeframe
        )
    )

    # Memeriksa status candle
    errors.extend(
        validate_candle_status(candles)
    )

    closed_count = sum(
        1 for candle in candles
        if candle["is_closed"]
    )

    open_count = sum(
        1 for candle in candles
        if not candle["is_closed"]
    )

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "total": total_candles,
        "closed": closed_count,
        "open": open_count,
        "first_time": (
            candles[0]["open_time"]
            if candles else None
        ),
        "latest_time": (
            candles[-1]["open_time"]
            if candles else None
        ),
        "errors": errors,
        "status": "PASS" if not errors else "FAIL"
    }


# ============================================================
# 6. MAIN VALIDATION
# ============================================================

def main():

    repository = CryptoRepository()

    print("=" * 75)
    print("CRYPTO MARKET DATA VALIDATION")
    print("=" * 75)

    # Mengambil simbol aktif dari Binance
    all_symbols = repository.list_symbols(
        active_only=True
    )

    binance_symbols = {
        item["symbol"]: item
        for item in all_symbols
        if item["exchange"].upper() == EXCHANGE
    }

    # Memeriksa kelengkapan daftar cryptocurrency
    missing_symbols = [
        symbol
        for symbol in EXPECTED_SYMBOLS
        if symbol not in binance_symbols
    ]

    if missing_symbols:

        print("\nMISSING SYMBOLS:")

        for symbol in missing_symbols:
            print(f"- {symbol}")

        raise SystemExit(
            "Validasi dibatalkan: konfigurasi symbols belum lengkap."
        )

    print(f"\nExchange       : {EXCHANGE}")
    print(f"Total symbols  : {len(EXPECTED_SYMBOLS)}")
    print(f"Timeframes     : {list(TIMEFRAMES.keys())}")
    print(f"Minimum candles: {EXPECTED_MIN_CANDLES}")

    results = []

    # Memeriksa seluruh pasangan dan timeframe
    for symbol in EXPECTED_SYMBOLS:

        symbol_data = binance_symbols[symbol]

        print("\n" + "=" * 75)
        print(f"VALIDATING {symbol}")
        print("=" * 75)

        for timeframe in TIMEFRAMES:

            print(f"\nChecking {symbol} - {timeframe}...")

            try:

                result = validate_dataset(
                    repository=repository,
                    symbol=symbol,
                    symbol_id=symbol_data["id"],
                    timeframe=timeframe
                )

                results.append(result)

                print(f"Total candles : {result['total']}")
                print(f"Closed candles: {result['closed']}")
                print(f"Open candles  : {result['open']}")
                print(f"First candle  : {result['first_time']}")
                print(f"Latest candle : {result['latest_time']}")
                print(f"Status        : {result['status']}")

                for error in result["errors"]:

                    print(f"ERROR: {error}")

            except Exception as error:

                results.append({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "total": 0,
                    "closed": 0,
                    "open": 0,
                    "first_time": None,
                    "latest_time": None,
                    "errors": [str(error)],
                    "status": "FAIL"
                })

                print(f"VALIDATION ERROR: {error}")

    # ========================================================
    # FINAL SUMMARY
    # ========================================================

    successful = sum(
        1 for result in results
        if result["status"] == "PASS"
    )

    failed = len(results) - successful

    total_candles = sum(
        result["total"]
        for result in results
    )

    total_closed = sum(
        result["closed"]
        for result in results
    )

    total_open = sum(
        result["open"]
        for result in results
    )

    print("\n" + "=" * 75)
    print("MARKET DATA VALIDATION SUMMARY")
    print("=" * 75)

    print(f"Total combinations : {len(results)}")
    print(f"Successful         : {successful}")
    print(f"Failed             : {failed}")

    print(f"Total candles      : {total_candles}")
    print(f"Closed candles     : {total_closed}")
    print(f"Open candles       : {total_open}")

    print("\nCOMBINATION RESULTS:")

    for result in results:

        print(
            f"{result['symbol']:<10} "
            f"{result['timeframe']:<5} "
            f"{result['total']:<6} "
            f"{result['status']}"
        )

    print("=" * 75)

    if failed == 0:

        print(
            "\nALL MARKET DATA VALIDATION PASSED!"
        )

        return True

    print(
        "\nMARKET DATA VALIDATION FAILED."
    )

    return False


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    success = main()

    if not success:
        raise SystemExit(1)
