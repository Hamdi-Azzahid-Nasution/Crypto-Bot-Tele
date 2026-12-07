
import asyncio
import json
import logging
import time

from datetime import datetime, timezone
from telegram_bot.notifier import TelegramNotifier

from websockets.asyncio.client import connect
from services.indicator_service import process_pending_closed_candles
from services.signal_service import (
    process_pending_signal_events,
    get_periodic_market_report,
)

from config import BINANCE_WS_BASE_URL
from collector.binance_rest import BinanceRESTClient
from database.repository import CryptoRepository


# ============================================================
# CONFIGURATION
# ============================================================

TIMEFRAMES = ["5m", "15m", "1h"]

TARGET_EXCHANGE = "BINANCE"

MAX_CONNECTION_AGE = 23 * 60 * 60 + 50 * 60

INITIAL_RECONNECT_DELAY = 5
MAX_RECONNECT_DELAY = 60

# Laporan dikirim setelah semua koin selesai menutup candle 5m.
MARKET_REPORT_INITIAL_DELAY_SECONDS = 3
MARKET_REPORT_RETRY_COUNT = 5
MARKET_REPORT_RETRY_INTERVAL_SECONDS = 2


# ============================================================
# LOGGING CONFIGURATION
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

logger = logging.getLogger("BinanceWebSocket")


# ============================================================
# BINANCE WEBSOCKET COLLECTOR
# ============================================================

class BinanceWebSocketCollector:

    
    def __init__(self):

        self.repository = CryptoRepository()

        self.base_url = BINANCE_WS_BASE_URL.rstrip("/")

        self.symbol_map = {}

        self.received_events = 0
        self.saved_events = 0
        self.closed_candles = 0

        # Telegram notification service
        self.telegram_notifier = TelegramNotifier()
        self.market_report_tasks = {}
        self.sent_market_reports = set()

    # ========================================================

    def load_symbols(self):

        all_symbols = self.repository.list_symbols(
            active_only=True
        )

        symbols = [
            item for item in all_symbols
            if item["exchange"].upper() == TARGET_EXCHANGE
        ]

        if not symbols:

            raise RuntimeError(
                "Tidak ada cryptocurrency aktif di Binance."
            )

        self.symbol_map = {
            item["symbol"]: item["id"]
            for item in symbols
        }

        return symbols

    # ========================================================
    # 2. BUILD COMBINED STREAM URL
    # ========================================================

    def build_stream_url(self):

        streams = []

        for symbol in self.symbol_map:

            for timeframe in TIMEFRAMES:

                stream_name = (
                    f"{symbol.lower()}@kline_{timeframe}"
                )

                streams.append(stream_name)

        stream_parameters = "/".join(streams)

        url = (
            f"{self.base_url}/stream"
            f"?streams={stream_parameters}"
        )

        return url

    # ========================================================
    # 3. SYNC RECENT HISTORY
    # ========================================================

    
    
    
    def sync_recent_history(self):
        """
        Sinkronisasi historical candle, indicator,
        dan signal setelah startup atau reconnect.
        """

        logger.info(
            "Starting recent historical data synchronization..."
        )

        total_saved = 0
        total_indicators = 0

        failures = []

        # ====================================================
        # 1. SYNC MARKET DATA AND INDICATORS
        # ====================================================

        with BinanceRESTClient() as binance:

            for symbol, symbol_id in self.symbol_map.items():

                for timeframe in TIMEFRAMES:

                    try:

                        candles = binance.get_klines(
                            symbol=symbol,
                            interval=timeframe,
                            limit=200
                        )

                        saved = self.repository.upsert_candles(
                            symbol_id=symbol_id,
                            candles=candles
                        )

                        total_saved += saved

                        logger.info(
                            "SYNC | %s | %s | %s candles",
                            symbol,
                            timeframe,
                            saved
                        )

                        processed = process_pending_closed_candles(
                            symbol_id=symbol_id,
                            symbol=symbol,
                            timeframe=timeframe
                        )

                        total_indicators += len(processed)

                        logger.info(
                            "SYNC INDICATORS | %s | %s | %s snapshots",
                            symbol,
                            timeframe,
                            len(processed)
                        )

                    except Exception as error:

                        failures.append(
                            f"{symbol}-{timeframe}: {error}"
                        )

                        logger.exception(
                            "HISTORY/INDICATOR SYNC FAILED | "
                            "%s | %s",
                            symbol,
                            timeframe
                        )

        # ====================================================
        # 2. PROCESS SIGNALS AFTER ALL SYNCHRONIZATION
        # ====================================================

        total_signals = 0

        try:

            signal_summary = process_pending_signal_events()

            total_signals = len(
                signal_summary["processed"]
            )

            for result in signal_summary["processed"]:

                logger.info(
                    "SYNC SIGNAL | %s | %s | "
                    "5m: %+d | 15m: %+d | 1h: %+d",
                    result["symbol"],
                    result["current_signal"],
                    result["score_5m"],
                    result["score_15m"],
                    result["score_1h"]
                )

                

                if result["notification_candidate"]:

                    logger.info(
                        "SIGNAL NOTIFICATION CANDIDATE | "
                        "%s | %s",
                        result["symbol"],
                        result["current_signal"]
                    )

                    sent = self.telegram_notifier.send_signal_sync(
                        result
                    )

                    if sent:

                        logger.info(
                            "TELEGRAM NOTIFICATION SENT | "
                            "%s | %s",
                            result["symbol"],
                            result["current_signal"]
                        )

                    else:

                        logger.warning(
                            "TELEGRAM NOTIFICATION NOT SENT | "
                            "%s | %s",
                            result["symbol"],
                            result["current_signal"]
                        )


            if signal_summary["failed"]:

                failures.append(
                    f"{len(signal_summary['failed'])} signal processing failures."
                )

        except Exception as error:

            failures.append(
                f"Signal synchronization: {error}"
            )

            logger.exception(
                "SIGNAL SYNCHRONIZATION FAILED"
            )

        # ====================================================
        # 3. SUMMARY
        # ====================================================

        logger.info(
            "HISTORY SYNCHRONIZATION SUMMARY | "
            "Upserted: %s | Indicators: %s | "
            "Signals: %s | Failures: %s",
            total_saved,
            total_indicators,
            total_signals,
            len(failures)
        )

        for failure in failures:

            logger.error(
                "SYNC FAILURE DETAIL | %s",
                failure
            )

        return len(failures) == 0



    # ========================================================
    # 4. PARSE WEBSOCKET MESSAGE
    # ========================================================

    def parse_message(self, message):
        """
        Membaca combined stream Binance.

        Menghasilkan:
        - server_shutdown
        - candle dictionary
        - None jika bukan Kline event
        """

        event = message.get("data", message)

        if event.get("e") == "serverShutdown":

            return "server_shutdown", None

        if event.get("e") != "kline":

            return None, None

        kline = event.get("k", {})

        symbol = event.get("s", kline.get("s"))

        timeframe = kline.get("i")

        if symbol not in self.symbol_map:

            logger.warning(
                "Unknown symbol received: %s",
                symbol
            )

            return None, None

        if timeframe not in TIMEFRAMES:

            return None, None

        open_time = datetime.fromtimestamp(
            int(kline["t"]) / 1000,
            tz=timezone.utc
        )

        close_time = datetime.fromtimestamp(
            int(kline["T"]) / 1000,
            tz=timezone.utc
        )

        candle = {

            "symbol": symbol,

            "timeframe": timeframe,

            "open_time": open_time,

            "close_time": close_time,

            "open_price": kline["o"],

            "high_price": kline["h"],

            "low_price": kline["l"],

            "close_price": kline["c"],

            "base_volume": kline["v"],

            "quote_volume": kline["q"],

            "trade_count": int(kline["n"]),

            "is_closed": bool(kline["x"])

        }

        return "kline", candle

    # ========================================================
    # 5A. PERIODIC MARKET REPORT SCHEDULER
    # ========================================================

    def schedule_periodic_market_report(self, candle_close_time):
        """Menjadwalkan satu laporan untuk satu interval candle 5m."""

        report_time = candle_close_time.astimezone(timezone.utc)
        report_key = report_time.isoformat()

        if report_key in self.sent_market_reports:
            return

        if report_key in self.market_report_tasks:
            return

        task = asyncio.create_task(
            self.send_periodic_market_report(report_time, report_key)
        )
        self.market_report_tasks[report_key] = task

    async def send_periodic_market_report(self, candle_close_time, report_key):
        """
        Memberi jeda singkat agar event candle 5m/15m/1h dari seluruh
        simbol sempat tersimpan. Jika belum lengkap, data dicoba ulang.
        """

        try:
            await asyncio.sleep(MARKET_REPORT_INITIAL_DELAY_SECONDS)

            for attempt in range(1, MARKET_REPORT_RETRY_COUNT + 1):
                summary = await asyncio.to_thread(
                    get_periodic_market_report,
                    candle_close_time=candle_close_time,
                )

                items = summary.get("items", [])
                failures = summary.get("failed", [])
                expected = len(self.symbol_map)

                if len(items) == expected and not failures:
                    sent = await self.telegram_notifier.send_market_report(
                        report_items=items,
                        report_close_time=candle_close_time,
                    )

                    if sent:
                        self.sent_market_reports.add(report_key)
                        # Batasi ukuran set agar tidak terus bertambah.
                        if len(self.sent_market_reports) > 2000:
                            self.sent_market_reports = set(
                                list(self.sent_market_reports)[-1000:]
                            )
                    return

                logger.info(
                    "MARKET REPORT WAITING | Close: %s | Ready: %s/%s | "
                    "Evaluation failures: %s | Attempt: %s/%s",
                    candle_close_time,
                    len(items),
                    expected,
                    len(failures),
                    attempt,
                    MARKET_REPORT_RETRY_COUNT,
                )

                if attempt < MARKET_REPORT_RETRY_COUNT:
                    await asyncio.sleep(MARKET_REPORT_RETRY_INTERVAL_SECONDS)

            logger.error(
                "MARKET REPORT SKIPPED | Tidak semua simbol memiliki snapshot "
                "lengkap pada candle close %s.",
                candle_close_time,
            )

        except Exception:
            logger.exception(
                "PERIODIC MARKET REPORT ERROR | Close: %s",
                candle_close_time,
            )
        finally:
            self.market_report_tasks.pop(report_key, None)


    # ========================================================
    # 5. SAVE CANDLE TO POSTGRESQL
    # ========================================================

    
    
    
    async def save_candle(self, candle):
        """
        Menyimpan candle dan menjalankan indikator serta
        signal decision secara otomatis ketika candle ditutup.
        """

        symbol_id = self.symbol_map[candle["symbol"]]

        # ====================================================
        # 1. SAVE CANDLE
        # ====================================================

        await asyncio.to_thread(
            self.repository.upsert_candle,
            symbol_id=symbol_id,
            timeframe=candle["timeframe"],
            open_time=candle["open_time"],
            close_time=candle["close_time"],
            open_price=candle["open_price"],
            high_price=candle["high_price"],
            low_price=candle["low_price"],
            close_price=candle["close_price"],
            base_volume=candle["base_volume"],
            quote_volume=candle["quote_volume"],
            trade_count=candle["trade_count"],
            is_closed=candle["is_closed"]
        )

        self.saved_events += 1

        if not candle["is_closed"]:
            return

        symbol = candle["symbol"]
        timeframe = candle["timeframe"]

        self.closed_candles += 1

        logger.info(
            "CANDLE CLOSED | %s | %s | Close: %s",
            symbol,
            timeframe,
            candle["close_price"]
        )

        try:

            # =================================================
            # 2. PROCESS INDICATORS
            # =================================================

            indicator_results = await asyncio.to_thread(
                process_pending_closed_candles,
                symbol_id=symbol_id,
                symbol=symbol,
                timeframe=timeframe
            )

            logger.info(
                "INDICATOR SUMMARY | %s | %s | "
                "Snapshots processed: %s",
                symbol,
                timeframe,
                len(indicator_results)
            )

            # =================================================
            # 3. PROCESS SIGNALS
            # =================================================

            signal_summary = await asyncio.to_thread(
                process_pending_signal_events
            )

            processed_signals = signal_summary["processed"]

            failed_signals = signal_summary["failed"]

            # =================================================
            # 4. DISPLAY RESULTS
            # =================================================

            for result in processed_signals:

                logger.info(
                    "AUTOMATIC SIGNAL | %s | "
                    "Previous: %s | Current: %s | "
                    "5m: %+d | 15m: %+d | 1h: %+d",
                    result["symbol"],
                    result["previous_signal"],
                    result["current_signal"],
                    result["score_5m"],
                    result["score_15m"],
                    result["score_1h"]
                )

                
                if result["notification_candidate"]:

                    logger.info(
                        "SIGNAL NOTIFICATION CANDIDATE | "
                        "%s | %s",
                        result["symbol"],
                        result["current_signal"]
                    )

                    sent = await self.telegram_notifier.send_signal(
                        result
                    )

                    if sent:

                        logger.info(
                            "TELEGRAM NOTIFICATION SENT | "
                            "%s | %s",
                            result["symbol"],
                            result["current_signal"]
                        )

                    else:

                        logger.warning(
                            "TELEGRAM NOTIFICATION NOT SENT | "
                            "%s | %s",
                            result["symbol"],
                            result["current_signal"]
                        )


            if failed_signals:

                logger.error(
                    "SIGNAL PROCESSING FAILURES: %s",
                    len(failed_signals)
                )

        except Exception:

            logger.exception(
                "AUTOMATIC PROCESSING FAILED | %s | %s",
                symbol,
                timeframe
            )

        finally:
            # Laporan berkala hanya dipicu oleh candle 5m yang sudah closed.
            # Penjadwalan dilakukan terlepas dari status BUY/SELL/HOLD.
            if timeframe == "5m":
                self.schedule_periodic_market_report(candle["close_time"])


    # ========================================================
    # 6. HANDLE WEBSOCKET MESSAGE
    # ========================================================

    async def handle_message(self, raw_message):

        try:

            message = json.loads(raw_message)

            event_type, candle = self.parse_message(
                message
            )

            if event_type == "server_shutdown":

                logger.warning(
                    "Binance server shutdown event received."
                )

                return False

            if event_type != "kline":

                return True

            await self.save_candle(candle)

            self.received_events += 1

            return True

        except json.JSONDecodeError:

            logger.exception(
                "Invalid WebSocket JSON message."
            )

            return True

        except Exception:

            logger.exception(
                "Failed to process WebSocket message."
            )

            return True

    # ========================================================
    # 7. CONNECT AND LISTEN
    # ========================================================

    async def listen(self, url):

        logger.info(
            "Connecting to Binance WebSocket..."
        )

        async with connect(
            url,

            # Keepalive
            ping_interval=20,
            ping_timeout=20,

            # Connection timeout
            open_timeout=10,
            close_timeout=10,

            # Buffer for combined streams
            max_queue=256

        ) as websocket:

            logger.info(
                "BINANCE WEBSOCKET CONNECTED"
            )

            logger.info(
                "Subscribed streams: %s",
                len(self.symbol_map) * len(TIMEFRAMES)
            )

            connection_started = time.monotonic()

            last_report = connection_started

            received_before = self.received_events
            saved_before = self.saved_events

            while True:

                # Proactive reconnect sebelum batas 24 jam
                connection_age = (
                    time.monotonic() - connection_started
                )

                if connection_age >= MAX_CONNECTION_AGE:

                    logger.warning(
                        "WebSocket connection nearing 24-hour limit."
                    )

                    break

                try:

                    raw_message = await asyncio.wait_for(
                        websocket.recv(),
                        timeout=30
                    )

                except asyncio.TimeoutError:

                    logger.warning(
                        "No market event received in the last 30 seconds."
                    )

                    continue

                should_continue = await self.handle_message(
                    raw_message
                )

                if not should_continue:

                    break

                # Heartbeat statistik setiap 10 detik
                now = time.monotonic()

                if now - last_report >= 10:

                    received_now = (
                        self.received_events - received_before
                    )

                    saved_now = (
                        self.saved_events - saved_before
                    )

                    logger.info(
                        "WEBSOCKET HEALTH | "
                        "Received: %s | Saved: %s | "
                        "Closed candles: %s",
                        received_now,
                        saved_now,
                        self.closed_candles
                    )

                    received_before = self.received_events
                    saved_before = self.saved_events

                    last_report = now

    # ========================================================
    # 8. RUN FOREVER WITH RECONNECT
    # ========================================================

    async def run_forever(self):

        symbols = self.load_symbols()

        url = self.build_stream_url()

        logger.info(
            "Active Binance symbols: %s",
            list(self.symbol_map.keys())
        )

        logger.info(
            "Timeframes: %s",
            TIMEFRAMES
        )

        logger.info(
            "Total streams: %s",
            len(symbols) * len(TIMEFRAMES)
        )

        reconnect_delay = INITIAL_RECONNECT_DELAY

        while True:

            try:

                # Sinkronisasi 200 candle terakhir
                # pada startup maupun reconnect.
                await asyncio.to_thread(
                    self.sync_recent_history
                )

                # Memulai WebSocket
                await self.listen(url)

                # Jika koneksi ditutup secara normal,
                # lakukan reconnect.
                reconnect_delay = INITIAL_RECONNECT_DELAY

            except asyncio.CancelledError:

                raise

            except Exception:

                logger.exception(
                    "WEBSOCKET CONNECTION ERROR"
                )

            logger.warning(
                "Reconnecting in %s seconds...",
                reconnect_delay
            )

            await asyncio.sleep(reconnect_delay)

            reconnect_delay = min(
                reconnect_delay * 2,
                MAX_RECONNECT_DELAY
            )


# ============================================================
# MAIN
# ============================================================

async def main():

    collector = BinanceWebSocketCollector()

    await collector.run_forever()


if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Binance WebSocket Collector stopped by user."
        )
