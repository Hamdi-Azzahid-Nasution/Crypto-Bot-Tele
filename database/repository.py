
from datetime import datetime
from decimal import Decimal

from psycopg.types.json import Jsonb

from database.connection import get_connection


MIN_HISTORY_CANDLES = 60


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def to_decimal(value):
    """
    Mengubah nilai numerik menjadi Decimal
    agar sesuai dengan tipe NUMERIC PostgreSQL.
    """

    if value is None:
        return None

    return Decimal(str(value))


def validate_timeframe(timeframe: str):
    """
    Memastikan timeframe sesuai konfigurasi database.
    """

    if timeframe not in ("5m", "15m", "1h"):
        raise ValueError(
            "Timeframe harus 5m, 15m, atau 1h."
        )


def validate_datetime(value: datetime, field_name: str):
    """
    Memastikan datetime memiliki timezone.
    """

    if not isinstance(value, datetime):
        raise TypeError(
            f"{field_name} harus berupa datetime."
        )

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            f"{field_name} harus menggunakan timezone-aware datetime."
        )


def validate_signal(signal: str):
    """
    Memastikan nilai sinyal valid.
    """

    if signal not in ("BUY", "SELL", "HOLD"):
        raise ValueError(
            "Signal harus BUY, SELL, atau HOLD."
        )


def validate_score(score: int, field_name: str = "score"):
    """
    Memastikan skor berada dalam rentang -5 sampai +5.
    """

    if not isinstance(score, int) or isinstance(score, bool):
        raise TypeError(
            f"{field_name} harus berupa integer."
        )

    if not -5 <= score <= 5:
        raise ValueError(
            f"{field_name} harus berada antara -5 dan +5."
        )


# ============================================================
# CRYPTO REPOSITORY
# ============================================================

class CryptoRepository:

    # ========================================================
    # 1. SYMBOLS
    # ========================================================

    def list_symbols(self, active_only=True):
        """
        Mengambil daftar cryptocurrency.
        """

        query = """
            SELECT *
            FROM symbols
        """

        if active_only:
            query += " WHERE is_active = TRUE"

        query += " ORDER BY id ASC"

        with get_connection() as conn:

            result = conn.execute(query)

            return result.fetchall()


    def get_symbol(self, symbol, exchange="BINANCE"):
        """
        Mengambil satu cryptocurrency berdasarkan pair.
        """

        query = """
            SELECT *
            FROM symbols
            WHERE symbol = %s
              AND exchange = %s
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol.upper(), exchange.upper())
            )

            return result.fetchone()


    def upsert_symbol(
        self,
        exchange,
        symbol,
        base_asset,
        quote_asset="USDT",
        is_active=True
    ):
        """
        Memasukkan cryptocurrency baru.
        Jika sudah ada, memperbarui datanya.
        """

        query = """
            INSERT INTO symbols (
                exchange,
                symbol,
                base_asset,
                quote_asset,
                is_active
            )
            VALUES (%s, %s, %s, %s, %s)

            ON CONFLICT (exchange, symbol)
            DO UPDATE SET
                base_asset = EXCLUDED.base_asset,
                quote_asset = EXCLUDED.quote_asset,
                is_active = EXCLUDED.is_active,
                updated_at = CURRENT_TIMESTAMP

            RETURNING *
        """

        params = (
            exchange.upper(),
            symbol.upper(),
            base_asset.upper(),
            quote_asset.upper(),
            is_active
        )

        with get_connection() as conn:

            result = conn.execute(query, params)

            return result.fetchone()


    def update_symbol_status(
        self,
        symbol,
        is_active,
        exchange="BINANCE"
    ):
        """
        Mengaktifkan atau menonaktifkan cryptocurrency.
        """

        query = """
            UPDATE symbols
            SET
                is_active = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE symbol = %s
              AND exchange = %s
            RETURNING *
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (is_active, symbol.upper(), exchange.upper())
            )

            return result.fetchone()


    def delete_symbol(self, symbol, exchange="BINANCE"):
        """
        Menghapus cryptocurrency jika tidak memiliki
        data historis yang merujuk kepadanya.

        Untuk koin produksi, lebih baik menggunakan
        update_symbol_status(False).
        """

        query = """
            DELETE FROM symbols
            WHERE symbol = %s
              AND exchange = %s
            RETURNING id
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol.upper(), exchange.upper())
            )

            return result.fetchone() is not None


    # ========================================================
    # 2. CANDLES
    # ========================================================

    def upsert_candle(
        self,
        symbol_id,
        timeframe,
        open_time,
        close_time,
        open_price,
        high_price,
        low_price,
        close_price,
        base_volume=0,
        quote_volume=0,
        trade_count=0,
        is_closed=False
    ):
        """
        Menyimpan satu candlestick.

        Jika candle sudah tersedia, data diperbarui.
        Jika data candle berubah, processed_at direset.
        """

        validate_timeframe(timeframe)

        validate_datetime(open_time, "open_time")
        validate_datetime(close_time, "close_time")

        query = """
            INSERT INTO candles (
                symbol_id,
                timeframe,
                open_time,
                close_time,
                open_price,
                high_price,
                low_price,
                close_price,
                base_volume,
                quote_volume,
                trade_count,
                is_closed
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s
            )

            ON CONFLICT (
                symbol_id,
                timeframe,
                open_time
            )
            DO UPDATE SET

                close_time = EXCLUDED.close_time,
                open_price = EXCLUDED.open_price,
                high_price = EXCLUDED.high_price,
                low_price = EXCLUDED.low_price,
                close_price = EXCLUDED.close_price,

                base_volume = EXCLUDED.base_volume,
                quote_volume = EXCLUDED.quote_volume,
                trade_count = EXCLUDED.trade_count,

                is_closed = EXCLUDED.is_closed,

                processed_at = CASE
                    WHEN ROW(
                        candles.close_time,
                        candles.open_price,
                        candles.high_price,
                        candles.low_price,
                        candles.close_price,
                        candles.base_volume,
                        candles.quote_volume,
                        candles.trade_count,
                        candles.is_closed
                    ) IS DISTINCT FROM ROW(
                        EXCLUDED.close_time,
                        EXCLUDED.open_price,
                        EXCLUDED.high_price,
                        EXCLUDED.low_price,
                        EXCLUDED.close_price,
                        EXCLUDED.base_volume,
                        EXCLUDED.quote_volume,
                        EXCLUDED.trade_count,
                        EXCLUDED.is_closed
                    )
                    THEN NULL
                    ELSE candles.processed_at
                END

            RETURNING *
        """

        params = (
            symbol_id,
            timeframe,
            open_time,
            close_time,
            to_decimal(open_price),
            to_decimal(high_price),
            to_decimal(low_price),
            to_decimal(close_price),
            to_decimal(base_volume),
            to_decimal(quote_volume),
            int(trade_count),
            bool(is_closed)
        )

        with get_connection() as conn:

            result = conn.execute(
                query,
                params
            )

            return result.fetchone()


    def upsert_candles(self, symbol_id, candles):
        """
        Menyimpan banyak candlestick sekaligus.

        Menggunakan executemany agar lebih efisien.
        Jika candle sudah tersedia, data diperbarui.
        """

        if not candles:
            return 0

        query = """
            INSERT INTO candles (
                symbol_id,
                timeframe,
                open_time,
                close_time,
                open_price,
                high_price,
                low_price,
                close_price,
                base_volume,
                quote_volume,
                trade_count,
                is_closed
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s
            )

            ON CONFLICT (
                symbol_id,
                timeframe,
                open_time
            )
            DO UPDATE SET

                close_time = EXCLUDED.close_time,
                open_price = EXCLUDED.open_price,
                high_price = EXCLUDED.high_price,
                low_price = EXCLUDED.low_price,
                close_price = EXCLUDED.close_price,

                base_volume = EXCLUDED.base_volume,
                quote_volume = EXCLUDED.quote_volume,
                trade_count = EXCLUDED.trade_count,

                is_closed = EXCLUDED.is_closed,

                processed_at = CASE
                    WHEN ROW(
                        candles.close_time,
                        candles.open_price,
                        candles.high_price,
                        candles.low_price,
                        candles.close_price,
                        candles.base_volume,
                        candles.quote_volume,
                        candles.trade_count,
                        candles.is_closed
                    ) IS DISTINCT FROM ROW(
                        EXCLUDED.close_time,
                        EXCLUDED.open_price,
                        EXCLUDED.high_price,
                        EXCLUDED.low_price,
                        EXCLUDED.close_price,
                        EXCLUDED.base_volume,
                        EXCLUDED.quote_volume,
                        EXCLUDED.trade_count,
                        EXCLUDED.is_closed
                    )
                    THEN NULL
                    ELSE candles.processed_at
                END
        """

        params = []
        seen_keys = set()

        for candle in candles:

            validate_timeframe(candle["timeframe"])

            validate_datetime(
                candle["open_time"],
                "open_time"
            )

            validate_datetime(
                candle["close_time"],
                "close_time"
            )

            # Mencegah key duplikat dalam satu batch
            candle_key = (
                candle["timeframe"],
                candle["open_time"]
            )

            if candle_key in seen_keys:
                raise ValueError(
                    f"Candle duplikat ditemukan: {candle_key}"
                )

            seen_keys.add(candle_key)

            params.append((
                symbol_id,
                candle["timeframe"],
                candle["open_time"],
                candle["close_time"],
                to_decimal(candle["open_price"]),
                to_decimal(candle["high_price"]),
                to_decimal(candle["low_price"]),
                to_decimal(candle["close_price"]),
                to_decimal(candle["base_volume"]),
                to_decimal(candle["quote_volume"]),
                int(candle["trade_count"]),
                bool(candle["is_closed"])
            ))

        with get_connection() as conn:

            with conn.cursor() as cursor:

                cursor.executemany(
                    query,
                    params
                )

        return len(params)


    def get_candles(
        self,
        symbol_id,
        timeframe,
        limit=200,
        closed_only=True
    ):
        """
        Mengambil candle terbaru berdasarkan symbol
        dan timeframe.

        Hasil dikembalikan berdasarkan waktu ASC
        sehingga siap digunakan untuk perhitungan indikator.
        """

        validate_timeframe(timeframe)

        if not 1 <= limit <= 5000:
            raise ValueError(
                "Limit harus berada antara 1 dan 5000."
            )

        query = """
            SELECT *
            FROM (
                SELECT *
                FROM candles
                WHERE symbol_id = %s
                  AND timeframe = %s
                  AND (%s = FALSE OR is_closed = TRUE)
                ORDER BY open_time DESC
                LIMIT %s
            ) AS recent_candles
            ORDER BY open_time ASC
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol_id, timeframe, closed_only, limit)
            )

            return result.fetchall()


    def get_pending_closed_candles(
        self,
        symbol_id,
        timeframe,
        limit=500,
        min_history=MIN_HISTORY_CANDLES
    ):
        """
        Mengambil candle tertutup yang belum diproses,
        tetapi hanya setelah checkpoint terakhir dan setelah
        tersedia minimal min_history candle tertutup.

        Warm-up:
        - Candle sebelum jumlah minimum hanya menjadi data historis.
        - Candle ke-60 menjadi candle pertama yang dihitung indikatornya.
        - Candle warm-up tidak perlu diberi processed_at karena akan
          terlewati oleh checkpoint setelah candle pertama diproses.

        Candle historis sebelum checkpoint tidak diproses ulang.
        """

        validate_timeframe(timeframe)

        if not 1 <= limit <= 5000:
            raise ValueError(
                "Limit harus antara 1 dan 5000."
            )

        if (
            isinstance(min_history, bool)
            or not isinstance(min_history, int)
            or not 2 <= min_history <= 5000
        ):
            raise ValueError(
                "min_history harus berupa integer antara 2 dan 5000."
            )

        query = """
            SELECT c.*
            FROM candles AS c

            WHERE c.symbol_id = %s
              AND c.timeframe = %s
              AND c.is_closed = TRUE
              AND c.processed_at IS NULL

              -- Jangan memproses candle sebelum checkpoint terakhir.
              AND c.open_time > COALESCE(
                  (
                      SELECT MAX(p.open_time)
                      FROM candles AS p
                      WHERE p.symbol_id = c.symbol_id
                        AND p.timeframe = c.timeframe
                        AND p.is_closed = TRUE
                        AND p.processed_at IS NOT NULL
                  ),
                  '-infinity'::timestamptz
              )

              -- Warm-up: candle target harus sudah memiliki
              -- minimal min_history candle tertutup termasuk dirinya.
              AND (
                  SELECT COUNT(*)
                  FROM candles AS history
                  WHERE history.symbol_id = c.symbol_id
                    AND history.timeframe = c.timeframe
                    AND history.is_closed = TRUE
                    AND history.open_time <= c.open_time
              ) >= %s

            ORDER BY c.open_time ASC
            LIMIT %s
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol_id, timeframe, min_history, limit)
            )

            return result.fetchall()

    def get_candles_until(

        self,
        symbol_id,
        timeframe,
        until_open_time,
        limit=200
    ):
        """
        Mengambil candle tertutup sampai open_time tertentu.

        Digunakan untuk menghitung indikator pada
        candle historis tertentu tanpa menggunakan
        data candle masa depan.
        """

        validate_timeframe(timeframe)

        validate_datetime(
            until_open_time,
            "until_open_time"
        )

        if not 60 <= limit <= 5000:
            raise ValueError(
                "Limit minimal 60 dan maksimal 5000."
            )

        query = """
            SELECT *
            FROM (
                SELECT *
                FROM candles

                WHERE symbol_id = %s
                  AND timeframe = %s
                  AND is_closed = TRUE
                  AND open_time <= %s

                ORDER BY open_time DESC
                LIMIT %s

            ) AS historical_candles

            ORDER BY open_time ASC
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (
                    symbol_id,
                    timeframe,
                    until_open_time,
                    limit
                )
            )

            return result.fetchall()

    def mark_candle_processed(
        self,
        symbol_id,
        timeframe,
        open_time
    ):
        """
        Menandai candle sebagai sudah diproses.
        Hanya berlaku untuk candle yang sudah ditutup.
        """

        validate_timeframe(timeframe)

        validate_datetime(
            open_time,
            "open_time"
        )

        query = """
            UPDATE candles
            SET processed_at = CURRENT_TIMESTAMP
            WHERE symbol_id = %s
              AND timeframe = %s
              AND open_time = %s
              AND is_closed = TRUE
            RETURNING id
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol_id, timeframe, open_time)
            )

            return result.fetchone() is not None


    # ========================================================
    # 3. INDICATOR SNAPSHOTS
    # ========================================================

    
    def upsert_indicator_snapshot(
        self,
        symbol_id,
        timeframe,
        candle_open_time,
        indicators,
        score=None,
        indicator_version="1.0"
    ):
        """
        Menyimpan hasil perhitungan indikator teknikal.

        Score boleh None sebelum Scoring Engine tersedia.

        Jika snapshot sudah ada:
        - Nilai indikator diperbarui.
        - Score lama dipertahankan jika score baru None.
        - Score diperbarui jika menerima nilai integer.
        """

        validate_timeframe(timeframe)

        validate_datetime(
            candle_open_time,
            "candle_open_time"
        )

        if score is not None:
            validate_score(score)

        fields = [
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

        # Memastikan seluruh indikator tersedia
        missing_fields = [
            field
            for field in fields
            if field not in indicators
            or indicators[field] is None
        ]

        if missing_fields:
            raise ValueError(
                f"Indikator belum lengkap: {missing_fields}"
            )

        values = [
            to_decimal(indicators[field])
            for field in fields
        ]

        query = """
            INSERT INTO indicator_snapshots (
                symbol_id,
                timeframe,
                candle_open_time,
                ema_20,
                ema_50,
                rsi_14,
                macd_line,
                macd_signal,
                macd_histogram,
                bb_upper,
                bb_middle,
                bb_lower,
                adx_14,
                plus_di,
                minus_di,
                score,
                indicator_version
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s
            )

            ON CONFLICT (
                symbol_id,
                timeframe,
                candle_open_time,
                indicator_version
            )
            DO UPDATE SET

                ema_20 = EXCLUDED.ema_20,
                ema_50 = EXCLUDED.ema_50,
                rsi_14 = EXCLUDED.rsi_14,

                macd_line = EXCLUDED.macd_line,
                macd_signal = EXCLUDED.macd_signal,
                macd_histogram = EXCLUDED.macd_histogram,

                bb_upper = EXCLUDED.bb_upper,
                bb_middle = EXCLUDED.bb_middle,
                bb_lower = EXCLUDED.bb_lower,

                adx_14 = EXCLUDED.adx_14,
                plus_di = EXCLUDED.plus_di,
                minus_di = EXCLUDED.minus_di,

                score = COALESCE(
                    EXCLUDED.score,
                    indicator_snapshots.score
                )

            RETURNING *
        """

        params = (
            symbol_id,
            timeframe,
            candle_open_time,
            *values,
            score,
            indicator_version
        )

        with get_connection() as conn:

            result = conn.execute(
                query,
                params
            )

            return result.fetchone()


    def update_indicator_score(
        self,
        symbol_id,
        timeframe,
        candle_open_time,
        score,
        indicator_version="1.0"
    ):
        """
        Memperbarui skor suatu indicator snapshot.
        """

        validate_timeframe(timeframe)

        validate_datetime(
            candle_open_time,
            "candle_open_time"
        )

        validate_score(score)

        query = """
            UPDATE indicator_snapshots
            SET score = %s
            WHERE symbol_id = %s
              AND timeframe = %s
              AND candle_open_time = %s
              AND indicator_version = %s
            RETURNING *
        """

        params = (
            score,
            symbol_id,
            timeframe,
            candle_open_time,
            indicator_version
        )

        with get_connection() as conn:

            result = conn.execute(
                query,
                params
            )

            return result.fetchone()

    # ========================================================
    # 3B. INDICATOR HISTORY FOR REVERSAL STRATEGY
    # ========================================================

    def get_indicator_history(
        self,
        symbol_id,
        timeframe,
        until_close_time,
        limit=6,
        indicator_version="1.0"
    ):
        """Ambil histori snapshot indikator + OHLC candle tertutup.

        Hanya mengambil candle yang sudah closed dan diproses, serta
        close_time <= until_close_time agar tidak memakai data masa depan.
        Hasil dikembalikan kronologis (ASC), dari terlama ke terbaru.
        """
        validate_timeframe(timeframe)
        validate_datetime(until_close_time, "until_close_time")

        if isinstance(limit, bool) or not isinstance(limit, int) or not 3 <= limit <= 100:
            raise ValueError("limit histori harus integer antara 3 dan 100.")

        query = """
            SELECT *
            FROM (
                SELECT
                    i.candle_open_time,
                    c.open_time AS candle_open_time_db,
                    c.close_time AS candle_close_time,
                    c.open_price,
                    c.high_price,
                    c.low_price,
                    c.close_price,
                    i.ema_20,
                    i.ema_50,
                    i.rsi_14,
                    i.macd_line,
                    i.macd_signal,
                    i.macd_histogram,
                    i.bb_upper,
                    i.bb_middle,
                    i.bb_lower,
                    i.adx_14,
                    i.plus_di,
                    i.minus_di,
                    i.indicator_version
                FROM indicator_snapshots AS i
                JOIN candles AS c
                  ON c.symbol_id = i.symbol_id
                 AND c.timeframe = i.timeframe
                 AND c.open_time = i.candle_open_time
                WHERE i.symbol_id = %s
                  AND i.timeframe = %s
                  AND i.indicator_version = %s
                  AND c.is_closed = TRUE
                  AND c.processed_at IS NOT NULL
                  AND c.close_time <= %s
                ORDER BY c.close_time DESC
                LIMIT %s
            ) AS recent_history
            ORDER BY candle_close_time ASC
        """

        with get_connection() as conn:
            result = conn.execute(
                query,
                (symbol_id, timeframe, indicator_version, until_close_time, limit)
            )
            return result.fetchall()


    # ========================================================
    # 4. SIGNAL STATES
    # ========================================================

    def upsert_signal_state(
        self,
        symbol_id,
        signal,
        score_15m,
        score_1h,
        last_price,
        last_candle_open_time,
        last_candle_close_time,
        reasons,
        strategy_version="1.0",
        score_5m=None
    ):
        """
        Menyimpan kondisi sinyal terbaru suatu cryptocurrency.

        score_5m bersifat nullable agar kompatibel dengan
        data dan pemanggil strategi v1.0.
        """

        validate_signal(signal)

        if score_5m is not None:
            validate_score(score_5m, "score_5m")

        validate_score(score_15m, "score_15m")
        validate_score(score_1h, "score_1h")

        validate_datetime(
            last_candle_open_time,
            "last_candle_open_time"
        )

        validate_datetime(
            last_candle_close_time,
            "last_candle_close_time"
        )

        query = """
            INSERT INTO signal_states (
                symbol_id,
                signal,
                score_5m,
                score_15m,
                score_1h,
                last_price,
                last_candle_open_time,
                last_candle_close_time,
                strategy_version,
                reasons
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )

            ON CONFLICT (symbol_id)
            DO UPDATE SET

                signal = EXCLUDED.signal,
                score_5m = EXCLUDED.score_5m,
                score_15m = EXCLUDED.score_15m,
                score_1h = EXCLUDED.score_1h,
                last_price = EXCLUDED.last_price,

                last_candle_open_time =
                    EXCLUDED.last_candle_open_time,

                last_candle_close_time =
                    EXCLUDED.last_candle_close_time,

                strategy_version = EXCLUDED.strategy_version,
                reasons = EXCLUDED.reasons,

                updated_at = CURRENT_TIMESTAMP

            RETURNING *
        """

        params = (
            symbol_id,
            signal,
            score_5m,
            score_15m,
            score_1h,
            to_decimal(last_price),
            last_candle_open_time,
            last_candle_close_time,
            strategy_version,
            Jsonb(reasons or {})
        )

        with get_connection() as conn:

            result = conn.execute(
                query,
                params
            )

            return result.fetchone()


    def get_signal_state(self, symbol_id):
        """
        Mengambil kondisi sinyal terakhir suatu cryptocurrency.
        """

        query = """
            SELECT
                s.*,
                sy.symbol
            FROM signal_states AS s
            JOIN symbols AS sy
                ON sy.id = s.symbol_id
            WHERE s.symbol_id = %s
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol_id,)
            )

            return result.fetchone()


    # ========================================================
    # 5. SIGNAL EVENTS
    # ========================================================

    def create_signal_event(
        self,
        symbol_id,
        previous_signal,
        current_signal,
        score_15m,
        score_1h,
        price,
        candle_open_time,
        reasons,
        strategy_version="1.0",
        score_5m=None
    ):
        """
        Mencatat hasil analisis untuk satu candle pemicu.

        score_5m bersifat nullable untuk kompatibilitas dengan v1.0.
        Jika event dengan identitas yang sama sudah ada,
        tidak membuat duplikasi.
        """

        if previous_signal is not None:
            validate_signal(previous_signal)

        validate_signal(current_signal)

        if score_5m is not None:
            validate_score(score_5m, "score_5m")

        validate_score(score_15m, "score_15m")
        validate_score(score_1h, "score_1h")

        validate_datetime(
            candle_open_time,
            "candle_open_time"
        )

        query = """
            INSERT INTO signal_events (
                symbol_id,
                previous_signal,
                current_signal,
                score_5m,
                score_15m,
                score_1h,
                price,
                candle_open_time,
                strategy_version,
                reasons
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )

            ON CONFLICT (
                symbol_id,
                candle_open_time,
                strategy_version
            )
            DO NOTHING

            RETURNING *
        """

        params = (
            symbol_id,
            previous_signal,
            current_signal,
            score_5m,
            score_15m,
            score_1h,
            to_decimal(price),
            candle_open_time,
            strategy_version,
            Jsonb(reasons or {})
        )

        with get_connection() as conn:

            result = conn.execute(
                query,
                params
            )

            return result.fetchone()


    
    def record_signal_decision(
        self,
        symbol_id,
        signal,
        score_15m,
        score_1h,
        price,
        candle_open_time,
        candle_close_time,
        reasons,
        strategy_version="1.0",
        score_5m=None
    ):
        """
        Menyimpan signal event dan signal state
        dalam satu transaksi PostgreSQL.

        Proteksi:
        - Advisory lock per symbol.
        - Mencegah event duplikat.
        - Mencegah state mundur ke candle lama.
        - Hanya memperbarui state jika event baru berhasil dibuat.
        """

        # ----------------------------------------------------
        # 1. VALIDATION
        # ----------------------------------------------------

        validate_signal(signal)

        if score_5m is not None:
            validate_score(score_5m, "score_5m")

        validate_score(score_15m, "score_15m")
        validate_score(score_1h, "score_1h")

        validate_datetime(
            candle_open_time,
            "candle_open_time"
        )

        validate_datetime(
            candle_close_time,
            "candle_close_time"
        )

        price = to_decimal(price)

        if (
            price is None
            or not price.is_finite()
            or price <= 0
        ):
            raise ValueError(
                "Price harus berupa angka positif dan finite."
            )

        if not isinstance(reasons, dict):
            raise TypeError(
                "Reasons harus berupa dictionary."
            )

        # ----------------------------------------------------
        # 2. EVENT INSERT QUERY
        # ----------------------------------------------------

        event_query = """
            INSERT INTO signal_events (
                symbol_id,
                previous_signal,
                current_signal,
                score_5m,
                score_15m,
                score_1h,
                price,
                candle_open_time,
                strategy_version,
                reasons
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )

            ON CONFLICT (
                symbol_id,
                candle_open_time,
                strategy_version
            )
            DO NOTHING

            RETURNING *
        """

        # ----------------------------------------------------
        # 3. SIGNAL STATE UPSERT QUERY
        # ----------------------------------------------------

        state_query = """
            INSERT INTO signal_states (
                symbol_id,
                signal,
                score_5m,
                score_15m,
                score_1h,
                last_price,
                last_candle_open_time,
                last_candle_close_time,
                strategy_version,
                reasons
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )

            ON CONFLICT (symbol_id)
            DO UPDATE SET

                signal = EXCLUDED.signal,

                score_5m = EXCLUDED.score_5m,

                score_15m = EXCLUDED.score_15m,

                score_1h = EXCLUDED.score_1h,

                last_price = EXCLUDED.last_price,

                last_candle_open_time =
                    EXCLUDED.last_candle_open_time,

                last_candle_close_time =
                    EXCLUDED.last_candle_close_time,

                strategy_version = EXCLUDED.strategy_version,

                reasons = EXCLUDED.reasons,

                updated_at = CURRENT_TIMESTAMP

            RETURNING *
        """

        # ----------------------------------------------------
        # 4. DATABASE TRANSACTION
        # ----------------------------------------------------

        with get_connection() as conn:

            # -----------------------------------------------
            # LOCK PER SYMBOL
            # -----------------------------------------------

            conn.execute(
                "SELECT pg_advisory_xact_lock(%s::bigint)",
                (int(symbol_id),)
            )

            # -----------------------------------------------
            # GET CURRENT STATE
            # -----------------------------------------------

            previous_state = conn.execute(
                """
                SELECT *
                FROM signal_states
                WHERE symbol_id = %s
                FOR UPDATE
                """,
                (symbol_id,)
            ).fetchone()

            previous_signal = None

            if previous_state is not None:

                state_open_time = (
                    previous_state["last_candle_open_time"]
                )

                # -------------------------------------------
                # PREVENT STATE ROLLBACK
                # -------------------------------------------

                if (
                    state_open_time is not None
                    and candle_open_time < state_open_time
                ):

                    return {
                        "previous_signal": previous_state["signal"],
                        "current_signal": signal,
                        "event": None,
                        "event_created": False,
                        "stale": True,
                        "state": previous_state
                    }

                # -------------------------------------------
                # PREVIOUS SIGNAL
                # -------------------------------------------

                if (
                    previous_state["strategy_version"]
                    == strategy_version
                ):

                    previous_signal = previous_state["signal"]

            # -----------------------------------------------
            # INSERT NEW EVENT
            # -----------------------------------------------

            event_params = (
                symbol_id,
                previous_signal,
                signal,
                score_5m,
                score_15m,
                score_1h,
                price,
                candle_open_time,
                strategy_version,
                Jsonb(reasons)
            )

            event = conn.execute(
                event_query,
                event_params
            ).fetchone()

            # -----------------------------------------------
            # DUPLICATE EVENT PROTECTION
            # -----------------------------------------------

            if event is None:

                return {
                    "previous_signal": previous_signal,
                    "current_signal": signal,
                    "event": None,
                    "event_created": False,
                    "stale": False,
                    "state": previous_state
                }

            # -----------------------------------------------
            # UPDATE SIGNAL STATE ONLY AFTER EVENT INSERT
            # -----------------------------------------------

            state_params = (
                symbol_id,
                signal,
                score_5m,
                score_15m,
                score_1h,
                price,
                candle_open_time,
                candle_close_time,
                strategy_version,
                Jsonb(reasons)
            )

            state = conn.execute(
                state_query,
                state_params
            ).fetchone()

            # -----------------------------------------------
            # RETURN SUCCESS
            # -----------------------------------------------

            return {
                "previous_signal": previous_signal,
                "current_signal": signal,
                "event": event,
                "event_created": True,
                "stale": False,
                "state": state
            }

    
    def get_signal_history(self, symbol_id, limit=50):
        """
        Mengambil riwayat sinyal suatu cryptocurrency.
        """

        if not 1 <= limit <= 1000:
            raise ValueError(
                "Limit harus antara 1 dan 1000."
            )

        query = """
            SELECT *
            FROM signal_events
            WHERE symbol_id = %s
            ORDER BY candle_open_time DESC
            LIMIT %s
        """

        with get_connection() as conn:

            result = conn.execute(
                query,
                (symbol_id, limit)
            )

            return result.fetchall()
