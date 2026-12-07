
from collector.binance_rest import BinanceRESTClient


def main():

    print("=" * 55)
    print("BINANCE REST API CONNECTION TEST")
    print("=" * 55)

    try:

        with BinanceRESTClient() as binance:

            # ========================================
            # 1. TEST CONNECTION
            # ========================================

            print("\n1. Testing Binance connection...")

            connected = binance.ping()

            print("Connection:", connected)

            # ========================================
            # 2. GET SERVER TIME
            # ========================================

            print("\n2. Getting Binance server time...")

            server_time = binance.get_server_time()

            print("Server timestamp:", server_time)

            # ========================================
            # 3. CHECK SYMBOL
            # ========================================

            symbol = "BTCUSDT"

            print(f"\n3. Checking {symbol}...")

            info = binance.get_symbol_info(symbol)

            print("Symbol:", info["symbol"])
            print("Status:", info["status"])
            print("Base Asset:", info["base_asset"])
            print("Quote Asset:", info["quote_asset"])
            print("Spot Allowed:", info["is_spot_allowed"])

            if (
                info["status"] != "TRADING"
                or not info["is_spot_allowed"]
            ):
                raise RuntimeError(
                    f"{symbol} tidak tersedia untuk Spot Trading."
                )

            # ========================================
            # 4. GET CANDLES
            # ========================================

            print("\n4. Fetching BTCUSDT 15m candles...")

            candles = binance.get_klines(
                symbol="BTCUSDT",
                interval="15m",
                limit=5,
                server_time_ms=server_time
            )

            # ========================================
            # 5. DISPLAY RESULTS
            # ========================================

            print("\n5. Latest candle data")

            for candle in candles:

                print("-" * 55)

                print("Symbol:", candle["symbol"])

                print("Timeframe:", candle["timeframe"])

                print("Open Time:", candle["open_time"])

                print("Close Time:", candle["close_time"])

                print("Open:", candle["open_price"])

                print("High:", candle["high_price"])

                print("Low:", candle["low_price"])

                print("Close:", candle["close_price"])

                print("Volume:", candle["base_volume"])

                print("Quote Volume:", candle["quote_volume"])

                print("Trade Count:", candle["trade_count"])

                print("Is Closed:", candle["is_closed"])

        print("\nBINANCE REST API TEST SUCCESSFUL")

    except Exception as error:

        print("\nBINANCE REST API TEST FAILED")
        print("Error:", error)


if __name__ == "__main__":
    main()
