import asyncio
import logging

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from telegram import Bot

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID


# ============================================================
# CONFIGURATION
# ============================================================

MAX_SIGNAL_AGE_MINUTES = 5
MAX_TELEGRAM_MESSAGE_LENGTH = 3900  # safe margin below Telegram's limit

UTC = timezone.utc
WIB = timezone(timedelta(hours=7), name="WIB")

logger = logging.getLogger(__name__)


# ============================================================
# TELEGRAM NOTIFIER
# ============================================================

class TelegramNotifier:

    def __init__(self):
        self.token = TELEGRAM_BOT_TOKEN
        self.chat_id = TELEGRAM_CHAT_ID
        self.enabled = bool(self.token and self.chat_id)

        if not self.enabled:
            logger.warning(
                "TELEGRAM NOTIFIER DISABLED | "
                "Token atau Chat ID belum dikonfigurasi."
            )

    # ========================================================
    # 1. DATETIME HELPERS
    # ========================================================

    @staticmethod
    def parse_datetime(value):
        if value is None:
            return None

        try:
            if isinstance(value, str):
                value = datetime.fromisoformat(
                    value.replace("Z", "+00:00")
                )

            if not isinstance(value, datetime):
                return None

            if value.tzinfo is None:
                value = value.replace(tzinfo=UTC)

            return value.astimezone(UTC)

        except (ValueError, TypeError):
            logger.exception("INVALID CANDLE DATETIME")
            return None

    @staticmethod
    def format_datetime(value):
        parsed = TelegramNotifier.parse_datetime(value)
        if parsed is None:
            return "-"
        return parsed.astimezone(WIB).strftime("%d-%m-%Y %H:%M:%S WIB")

    @staticmethod
    def is_signal_fresh(candle_close_time):
        parsed_time = TelegramNotifier.parse_datetime(candle_close_time)
        if parsed_time is None:
            logger.warning("SIGNAL SUPPRESSED | Invalid candle close time.")
            return False

        signal_age = datetime.now(UTC) - parsed_time
        if signal_age < timedelta(minutes=-1):
            logger.warning("SIGNAL SUPPRESSED | Candle close time is in the future.")
            return False

        if signal_age > timedelta(minutes=MAX_SIGNAL_AGE_MINUTES):
            logger.info(
                "STALE SIGNAL SUPPRESSED | Age: %.2f minutes | Maximum: %s minutes",
                signal_age.total_seconds() / 60,
                MAX_SIGNAL_AGE_MINUTES,
            )
            return False

        return True

    # ========================================================
    # 2. FORMAT HELPERS
    # ========================================================

    @staticmethod
    def format_number(value, decimals=8):
        if value is None:
            return "-"
        try:
            number = Decimal(str(value))
            formatted = f"{number:,.{decimals}f}"
            if "." in formatted:
                formatted = formatted.rstrip("0").rstrip(".")
            return formatted
        except (InvalidOperation, ValueError, TypeError):
            return str(value)

    @staticmethod
    def format_score(value):
        try:
            return f"{int(value):+d}/5"
        except (ValueError, TypeError):
            return "-"

    @staticmethod
    def _to_float(value):
        try:
            if value is None:
                return None
            number = float(value)
            return number if number == number and abs(number) != float("inf") else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _score_contribution(component):
        if not isinstance(component, dict):
            return "Skor indikator: -"

        try:
            score = int(component.get("score"))
        except (TypeError, ValueError):
            return "Skor indikator: -"

        return f"Skor {score:+d}"

    @staticmethod
    def _component_reason(component):
        """Pakai penjelasan teks dari scoring engine bila tersedia."""
        if not isinstance(component, dict):
            return None

        for key in ("explanation", "reason", "description", "interpretation", "message"):
            value = component.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    # ========================================================
    # 3. HUMAN-READABLE INDICATOR INTERPRETATIONS
    # ========================================================

    @classmethod
    def describe_ema(cls, close_price, indicators):
        close = cls._to_float(close_price)
        ema20 = cls._to_float(indicators.get("ema_20"))
        ema50 = cls._to_float(indicators.get("ema_50"))
        if None in (close, ema20, ema50):
            return "Tidak cukup data untuk membaca posisi harga terhadap EMA."

        if close > ema20 > ema50:
            return "Bullish: harga > EMA20 > EMA50 (tren naik selaras)."
        if close < ema20 < ema50:
            return "Bearish: harga < EMA20 < EMA50 (tren turun selaras)."
        if close > ema20:
            return "Harga > EMA20, tetapi susunan EMA belum sepenuhnya bullish; perlu konfirmasi."
        if close < ema20:
            return "Harga < EMA20, tetapi susunan EMA belum sepenuhnya bearish; perlu konfirmasi."
        return "Harga dekat EMA20; arah jangka pendek belum tegas."

    @classmethod
    def describe_rsi(cls, indicators):
        rsi = cls._to_float(indicators.get("rsi_14"))
        if rsi is None:
            return "Nilai RSI belum tersedia."

        if rsi <= 30:
            return "RSI ≤30: oversold/jenuh jual; tekanan jual kuat, tetapi rawan pantulan. Bukan SELL otomatis."
        if rsi < 45:
            return "RSI >30–45: momentum lemah; seller lebih dominan."
        if rsi <= 55:
            return "RSI 45–55: netral; belum ada dominasi yang jelas."
        if rsi < 70:
            return "RSI >55–<70: momentum bullish; buyer lebih dominan."
        return "RSI ≥70: overbought/jenuh beli; buyer kuat, risiko koreksi meningkat."

    @classmethod
    def describe_macd(cls, indicators):
        histogram = cls._to_float(indicators.get("macd_histogram"))
        if histogram is None:
            return "Nilai MACD Histogram belum tersedia."
        if histogram > 0:
            return "Histogram positif: momentum bullish (MACD di atas signal)."
        if histogram < 0:
            return "Histogram negatif: momentum bearish (MACD di bawah signal)."
        return "Histogram ≈0: momentum belum punya arah kuat."

    @classmethod
    def describe_bollinger(cls, close_price, indicators):
        close = cls._to_float(close_price)
        upper = cls._to_float(indicators.get("bb_upper"))
        middle = cls._to_float(indicators.get("bb_middle"))
        lower = cls._to_float(indicators.get("bb_lower"))
        if None in (close, upper, middle, lower):
            return "Tidak cukup data untuk membaca posisi harga pada Bollinger Bands."

        if close >= upper:
            return "Harga ≥ Upper: tekanan beli kuat; harga bisa terlalu jauh dari rata-rata."
        if close <= lower:
            return "Harga ≤ Lower: tekanan jual kuat; waspadai potensi pantulan."
        if close > middle:
            return "Harga di atas Middle: kecenderungan bullish."
        if close < middle:
            return "Harga di bawah Middle: kecenderungan bearish."
        return "Harga sekitar Middle: kondisi relatif seimbang."

    @classmethod
    def describe_adx(cls, indicators):
        adx = cls._to_float(indicators.get("adx_14"))
        plus_di = cls._to_float(indicators.get("plus_di"))
        minus_di = cls._to_float(indicators.get("minus_di"))
        if None in (adx, plus_di, minus_di):
            return "Tidak cukup data untuk membaca kekuatan tren ADX/DMI."

        if adx < 20:
            strength = "tren lemah"
        elif adx < 25:
            strength = "tren mulai terbentuk"
        elif adx < 50:
            strength = "tren kuat"
        else:
            strength = "tren sangat kuat"

        if plus_di > minus_di:
            direction = "+DI > -DI: arah bullish dominan."
        elif minus_di > plus_di:
            direction = "-DI > +DI: arah bearish dominan."
        else:
            direction = "+DI dan -DI seimbang; arah belum jelas."

        return f"ADX menunjukkan {strength}; {direction}"

    @classmethod
    def _indicator_explanation(cls, indicator_name, close_price, indicators):
        # Tampilkan alasan tekstual dari scoring module bila ia menyediakannya.
        # Jika tidak, gunakan interpretasi nilai teknikal yang mudah dibaca.
        return {
            "ema": cls.describe_ema(close_price, indicators),
            "rsi": cls.describe_rsi(indicators),
            "macd": cls.describe_macd(indicators),
            "bollinger": cls.describe_bollinger(close_price, indicators),
            "adx": cls.describe_adx(indicators),
        }[indicator_name]

    # ========================================================
    # 4. FORMAT FIVE INDICATOR GROUPS PER TIMEFRAME
    # ========================================================

    @classmethod
    def format_indicator_section(
        cls,
        timeframe,
        indicators,
        close_price,
        score,
        components=None,
    ):
        divider = "━━━━━━━━━━━━━━━━━━"
        timeframe_header = [
            divider,
            f"⏱ TIMEFRAME {timeframe}",
            f"Total: {cls.format_score(score)} | Close: {cls.format_number(close_price)}",
            divider,
        ]

        if not indicators:
            return "\n".join(
                timeframe_header + ["Data indikator tidak tersedia."]
            )

        components = components or {}

        def score_for(name):
            return cls._score_contribution(components.get(name, {}))

        def explanation_for(name, fallback):
            component = components.get(name, {})
            return cls._component_reason(component) or fallback

        # Setiap kelompok indikator menjadi satu blok kecil. Baris kosong
        # memisahkan nilai indikator dari kelompok berikutnya agar mudah dibaca.
        indicator_blocks = [
            "\n".join([
                (
                    f"1) EMA20/50: {cls.format_number(indicators.get('ema_20'))} / "
                    f"{cls.format_number(indicators.get('ema_50'))} | {score_for('ema')}"
                ),
                f"   ↳ {explanation_for('ema', cls.describe_ema(close_price, indicators))}",
            ]),
            "\n".join([
                f"2) RSI14: {cls.format_number(indicators.get('rsi_14'), 2)} | {score_for('rsi')}",
                f"   ↳ {explanation_for('rsi', cls.describe_rsi(indicators))}",
            ]),
            "\n".join([
                f"3) MACD Hist: {cls.format_number(indicators.get('macd_histogram'))} | {score_for('macd')}",
                f"   ↳ {explanation_for('macd', cls.describe_macd(indicators))}",
            ]),
            "\n".join([
                (
                    f"4) BB U/M/L: {cls.format_number(indicators.get('bb_upper'))} / "
                    f"{cls.format_number(indicators.get('bb_middle'))} / "
                    f"{cls.format_number(indicators.get('bb_lower'))} | {score_for('bollinger')}"
                ),
                f"   ↳ {explanation_for('bollinger', cls.describe_bollinger(close_price, indicators))}",
            ]),
            "\n".join([
                (
                    f"5) ADX {cls.format_number(indicators.get('adx_14'), 2)} | "
                    f"+DI {cls.format_number(indicators.get('plus_di'), 2)} / "
                    f"-DI {cls.format_number(indicators.get('minus_di'), 2)} | {score_for('adx')}"
                ),
                f"   ↳ {explanation_for('adx', cls.describe_adx(indicators))}",
            ]),
        ]

        return "\n".join(
            timeframe_header + ["\n\n".join(indicator_blocks)]
        )

    # ========================================================
    # 5. FORMAT ONE ASSET BLOCK
    # ========================================================

    @classmethod
    def format_asset_block(cls, signal_data, periodic=False):
        current_signal = signal_data.get("current_signal", "HOLD")
        status_icon = {
            "BUY": "🟢 BUY",
            "SELL": "🔴 SELL",
            "HOLD": "⚪ HOLD",
        }.get(current_signal, "⚪ HOLD")

        symbol = signal_data.get("symbol", "-")
        price = signal_data.get("close_price_5m")
        if price is None:
            price = signal_data.get("price")

        components_by_timeframe = {
            "5m": signal_data.get("components_5m"),
            "15m": signal_data.get("components_15m"),
            "1h": signal_data.get("components_1h"),
        }

        sections = []
        for timeframe in ("5m", "15m", "1h"):
            sections.append(
                cls.format_indicator_section(
                    timeframe=timeframe,
                    indicators=signal_data.get(f"indicators_{timeframe}"),
                    close_price=signal_data.get(f"close_price_{timeframe}"),
                    score=signal_data.get(f"score_{timeframe}"),
                    components=components_by_timeframe.get(timeframe),
                )
            )

        reason = signal_data.get("reason") or "-"
        warnings = signal_data.get("data_freshness_warnings") or []
        context = signal_data.get("context_1h") or {}
        setup = signal_data.get("setup_15m") or {}
        trigger = signal_data.get("trigger_5m") or {}

        def stage_label(stage):
            direction = stage.get("direction", "NEUTRAL") if isinstance(stage, dict) else "NEUTRAL"
            score = stage.get("score") if isinstance(stage, dict) else None
            return f"{direction} | Skor {cls.format_score(score)}"

        context_evidence = context.get("evidence") or []
        stage_lines = [
            "🔎 TAHAP KONFIRMASI REVERSAL",
            (
                "1H Context: "
                f"Tren sebelumnya {context.get('prior_trend', 'UNKNOWN')} | "
                f"Potensi {context.get('potential_reversal') or '-'}"
            ),
            f"   ↳ {context.get('reason', '-')}",
        ]
        for evidence in context_evidence[:3]:
            stage_lines.append(f"   • {evidence}")
        stage_lines.extend([
            f"15M Setup: {stage_label(setup)} | {'VALID' if setup.get('valid_bullish') or setup.get('valid_bearish') else 'BELUM VALID'}",
            f"   ↳ {setup.get('reason', '-')}",
            f"5M Trigger: {stage_label(trigger)} | {'VALID' if trigger.get('valid_bullish') or trigger.get('valid_bearish') else 'BELUM VALID'}",
            f"   ↳ {trigger.get('reason', '-')}",
        ])

        indicator_report = "\n\n".join(sections)
        indicator_report += "\n\n━━━━━━━━━━━━━━━━━━"

        lines = [
            f"{symbol} | {status_icon}",
            f"Harga penutupan 5m: {cls.format_number(price)}",
            (
                "Skor bukti reversal: "
                f"5m {cls.format_score(signal_data.get('score_5m'))} | "
                f"15m {cls.format_score(signal_data.get('score_15m'))} | "
                f"1h {cls.format_score(signal_data.get('score_1h'))} (informasi konteks)"
            ),
            "",
            "\n".join(stage_lines),
            "",
            indicator_report,
            "",
            f"Keputusan: {reason}",
        ]

        if warnings:
            lines.extend([
                "Peringatan kesegaran data:",
                *[f"- {warning}" for warning in warnings],
                "Status dipaksa HOLD sampai data konfirmasi diperbarui.",
            ])

        return "\n".join(lines)

    # ========================================================
    # 6. BUILD PERIODIC REPORT AND SIGNAL MESSAGE
    # ========================================================

    @classmethod
    def format_market_report_messages(cls, report_items, report_close_time=None):
        if not report_items:
            return []

        if report_close_time is None:
            report_close_time = report_items[0].get("candle_close_time")

        report_time = cls.format_datetime(report_close_time)
        base_header = (
            "📊 MARKET UPDATE | PEMANTAUAN 5 MENIT\n"
            f"Penutupan candle 5m: {report_time}\n"
            f"Pasangan dianalisis: {len(report_items)}\n"
            "Strategi: Multi-Timeframe Reversal Confirmation v3.0\n"
            "Indikator: EMA, RSI, MACD, Bollinger Bands, ADX/DMI\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
        )

        separator = "\n\n━━━━━━━━━━━━━━━━━━\n\n"
        blocks = [cls.format_asset_block(item, periodic=True) for item in report_items]

        # Label bagian ditambahkan setelah pembagian. Sisihkan ruangnya sejak awal
        # agar panjang pesan akhir tetap berada di bawah batas internal Telegram.
        label_reserve = 0
        chunks = []

        # Ulangi packing jika jumlah bagian mengubah panjang label (misalnya
        # dari Bagian 9/9 menjadi Bagian 10/10).
        for _ in range(10):
            body_budget = MAX_TELEGRAM_MESSAGE_LENGTH - len(base_header) - label_reserve
            if body_budget <= 0:
                raise ValueError("Header laporan terlalu panjang untuk dikirim ke Telegram.")

            chunks = []
            current = ""

            for block in blocks:
                candidate = block if not current else current + separator + block
                if len(candidate) <= body_budget:
                    current = candidate
                    continue

                if current:
                    chunks.append(current)
                    current = ""

                # Satu blok aset normalnya muat utuh. Jika suatu saat terlalu
                # panjang, pecah pada batas baris agar tidak menggagalkan seluruh laporan.
                if len(block) <= body_budget:
                    current = block
                    continue

                part = ""
                for line in block.splitlines():
                    if len(line) > body_budget:
                        if part:
                            chunks.append(part)
                            part = ""

                        # Pengaman untuk satu baris yang sangat panjang: pecah pada
                        # batas karakter, utamakan batas spasi bila tersedia.
                        remaining = line
                        while len(remaining) > body_budget:
                            split_at = remaining.rfind(" ", 0, body_budget + 1)
                            if split_at <= 0:
                                split_at = body_budget
                            chunks.append(remaining[:split_at])
                            remaining = remaining[split_at:].lstrip()
                        part = remaining
                        continue

                    proposed = line if not part else part + "\n" + line
                    if len(proposed) <= body_budget:
                        part = proposed
                    else:
                        if part:
                            chunks.append(part)
                        part = line

                if part:
                    chunks.append(part)

            if current:
                chunks.append(current)

            total = len(chunks)
            required_reserve = len(f"Bagian {total}/{total}\n") if total > 1 else 0
            if required_reserve <= label_reserve:
                break
            label_reserve = required_reserve
        else:
            raise ValueError("Gagal membagi laporan ke dalam batas panjang pesan Telegram.")

        messages = []
        total = len(chunks)
        for index, chunk in enumerate(chunks, start=1):
            part_label = f"Bagian {index}/{total}\n" if total > 1 else ""
            message = base_header + part_label + chunk
            if len(message) > MAX_TELEGRAM_MESSAGE_LENGTH:
                raise ValueError(
                    f"Pesan laporan terlalu panjang ({len(message)} karakter)."
                )
            messages.append(message)

        return messages

    @classmethod
    def format_signal_message(cls, signal_data):
        current_signal = signal_data.get("current_signal")
        title = {
            "BUY": "🟢 SINYAL BUY",
            "SELL": "🔴 SINYAL SELL",
        }.get(current_signal, "⚪ SINYAL HOLD")

        previous_signal = signal_data.get("previous_signal") or "BELUM ADA"
        candle_close_time = cls.format_datetime(signal_data.get("candle_close_time"))
        block = cls.format_asset_block(signal_data)

        return (
            f"{title}\n"
            f"Pair: {signal_data.get('symbol', '-')}\n"
            f"Exchange: Binance Spot\n"
            f"Perubahan: {previous_signal} → {current_signal}\n"
            f"Waktu candle 5m: {candle_close_time}\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"{block}\n\n"
            f"Strategi: v{signal_data.get('strategy_version', '3.0')}\n"
            "Catatan: analisis teknikal bersifat probabilistik, bukan jaminan keuntungan."
        )

    # ========================================================
    # 7. SEND TEXT / REPORT / SIGNAL
    # ========================================================

    async def send_text(self, message):
        if not self.enabled:
            logger.warning("TELEGRAM MESSAGE SKIPPED | Notifier belum dikonfigurasi.")
            return False

        try:
            async with Bot(token=self.token) as bot:
                await bot.send_message(chat_id=self.chat_id, text=message)
            logger.info("TELEGRAM MESSAGE SENT")
            return True
        except Exception:
            logger.exception("TELEGRAM MESSAGE FAILED")
            return False

    async def send_market_report(self, report_items, report_close_time=None):
        if not self.enabled:
            logger.warning("MARKET REPORT SKIPPED | Notifier belum dikonfigurasi.")
            return False

        if not report_items:
            logger.warning("MARKET REPORT SKIPPED | Tidak ada data laporan.")
            return False

        if not self.is_signal_fresh(report_close_time or report_items[0].get("candle_close_time")):
            logger.warning("MARKET REPORT SKIPPED | Data laporan sudah kedaluwarsa.")
            return False

        messages = self.format_market_report_messages(
            report_items,
            report_close_time=report_close_time,
        )

        if not messages:
            return False

        try:
            async with Bot(token=self.token) as bot:
                for message in messages:
                    await bot.send_message(chat_id=self.chat_id, text=message)

            logger.info(
                "PERIODIC MARKET REPORT SENT | Symbols: %s | Messages: %s",
                len(report_items),
                len(messages),
            )
            return True
        except Exception:
            logger.exception("PERIODIC MARKET REPORT FAILED")
            return False

    async def send_signal(self, signal_data):
        current_signal = signal_data.get("current_signal")
        if current_signal not in ("BUY", "SELL"):
            return False

        if not self.is_signal_fresh(signal_data.get("candle_close_time")):
            logger.info(
                "NOTIFICATION EXPIRED | %s | %s",
                signal_data.get("symbol"),
                current_signal,
            )
            return False

        return await self.send_text(self.format_signal_message(signal_data))

    # ========================================================
    # 8. SYNCHRONOUS WRAPPERS
    # ========================================================

    def send_signal_sync(self, signal_data):
        return asyncio.run(self.send_signal(signal_data))

    def send_text_sync(self, message):
        return asyncio.run(self.send_text(message))
