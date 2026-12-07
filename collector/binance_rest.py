
from datetime import datetime, timezone

import httpx

from config import BINANCE_REST_BASE_URL


class BinanceRESTClient:
    """
    Client untuk mengakses Binance Spot Public REST API.

    Digunakan untuk mengambil:
    - Server time
    - Informasi cryptocurrency
    - Historical candlestick OHLCV

    Tidak membutuhkan API Key.
    """

    ALLOWED_INTERVALS = ("5m","15m", "1h")

    def __init__(
        self,
        base_url=None,
        timeout=10.0
    ):
        self.base_url = (
            base_url or BINANCE_REST_BASE_URL
        ).rstrip("/")

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers={
                "Accept": "application/json"
            }
        )

    # ========================================================
    # CONTEXT MANAGER
    # ========================================================

    def close(self):
        """Menutup HTTP client."""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    # ========================================================
    # 1. TEST CONNECTION
    # ========================================================

    def ping(self):
        """
        Mengecek konektivitas Binance.
        """

        response = self.client.get(
            "/api/v3/ping"
        )

        response.raise_for_status()

        return response.status_code == 200

    # ========================================================
    # 2. GET SERVER TIME
    # ========================================================

    def get_server_time(self):
        """
        Mengambil waktu server Binance dalam milidetik.
        """

        response = self.client.get(
            "/api/v3/time"
        )

        response.raise_for_status()

        data = response.json()

        return data["serverTime"]

    # ========================================================
    # 3. GET SYMBOL INFORMATION
    # ========================================================

    def get_symbol_info(self, symbol):
        """
        Memeriksa informasi pasangan cryptocurrency.
        """

        response = self.client.get(
            "/api/v3/exchangeInfo",
            params={
                "symbol": symbol.upper()
            }
        )

        response.raise_for_status()

        data = response.json()

        symbols = data.get("symbols", [])

        if not symbols:
            raise ValueError(
                f"Symbol {symbol} tidak ditemukan di Binance."
            )

        info = symbols[0]

        return {
            "symbol": info["symbol"],
            "status": info["status"],
            "base_asset": info["baseAsset"],
            "quote_asset": info["quoteAsset"],
            "is_spot_allowed": info.get(
                "isSpotTradingAllowed",
                False
            )
        }

    # ========================================================
    # 4. GET KLINES
    # ========================================================

    def get_klines(
        self,
        symbol,
        interval,
        limit=200,
        server_time_ms=None
    ):
        """
        Mengambil data candlestick Binance.

        Parameter:
        - symbol: BTCUSDT, ETHUSDT, dan sebagainya.
        - interval: 15m atau 1h.
        - limit: Jumlah candle yang diminta.

        Mengembalikan list dictionary OHLCV.
        """

        symbol = symbol.upper()

        if interval not in self.ALLOWED_INTERVALS:
            raise ValueError(
                "Interval hanya boleh 5m, 15m atau 1h."
            )

        if not 1 <= limit <= 1000:
            raise ValueError(
                "Limit harus antara 1 sampai 1000."
            )

        # Mengambil data candlestick
        response = self.client.get(
            "/api/v3/klines",
            params={
                "symbol": symbol,
                "interval": interval,
                "limit": limit
            }
        )

        response.raise_for_status()

        raw_klines = response.json()

        if not isinstance(raw_klines, list):
            raise ValueError(
                "Respons Binance bukan berupa list candlestick."
            )

        # Mengambil waktu server setelah menerima respons
        if server_time_ms is None:
            server_time_ms = self.get_server_time()

        candles = []

        for item in raw_klines:

            if len(item) < 9:
                raise ValueError(
                    "Format candlestick Binance tidak lengkap."
                )

            open_time_ms = int(item[0])
            close_time_ms = int(item[6])

            open_time = datetime.fromtimestamp(
                open_time_ms / 1000,
                tz=timezone.utc
            )

            close_time = datetime.fromtimestamp(
                close_time_ms / 1000,
                tz=timezone.utc
            )

            candles.append({

                "symbol": symbol,

                "timeframe": interval,

                "open_time": open_time,

                "close_time": close_time,

                "open_price": item[1],

                "high_price": item[2],

                "low_price": item[3],

                "close_price": item[4],

                "base_volume": item[5],

                "quote_volume": item[7],

                "trade_count": int(item[8]),

                "is_closed": (
                    close_time_ms < server_time_ms
                )

            })

        return candles
