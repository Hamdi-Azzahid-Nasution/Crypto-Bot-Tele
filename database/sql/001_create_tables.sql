
-- ============================================================
-- CRYPTO SIGNAL BOT
-- Migration: 001_create_tables
-- Database: PostgreSQL
-- Description: Create all core application tables
-- ============================================================

BEGIN;


-- ============================================================
-- 0. SCHEMA MIGRATION TRACKER
-- Mencatat script SQL yang sudah diterapkan
-- ============================================================

CREATE TABLE schema_migrations (
    version VARCHAR(100) PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ============================================================
-- 1. SYMBOLS
-- Menyimpan daftar cryptocurrency yang dipantau
-- ============================================================

CREATE TABLE symbols (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    exchange VARCHAR(20) NOT NULL DEFAULT 'BINANCE',
    symbol VARCHAR(30) NOT NULL,
    base_asset VARCHAR(20) NOT NULL,
    quote_asset VARCHAR(20) NOT NULL DEFAULT 'USDT',

    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_symbols_exchange_symbol
        UNIQUE (exchange, symbol),

    CONSTRAINT chk_symbols_symbol
        CHECK (symbol <> '')
);


-- ============================================================
-- 2. CANDLES
-- Menyimpan data candlestick OHLCV
-- Timeframe: 15m dan 1h
-- ============================================================

CREATE TABLE candles (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    symbol_id BIGINT NOT NULL
        REFERENCES symbols(id) ON DELETE RESTRICT,

    timeframe VARCHAR(4) NOT NULL,

    open_time TIMESTAMPTZ NOT NULL,
    close_time TIMESTAMPTZ NOT NULL,

    open_price NUMERIC(30,12) NOT NULL,
    high_price NUMERIC(30,12) NOT NULL,
    low_price NUMERIC(30,12) NOT NULL,
    close_price NUMERIC(30,12) NOT NULL,

    base_volume NUMERIC(36,16) NOT NULL DEFAULT 0,
    quote_volume NUMERIC(36,16) NOT NULL DEFAULT 0,

    trade_count BIGINT NOT NULL DEFAULT 0,

    is_closed BOOLEAN NOT NULL DEFAULT FALSE,
    processed_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_candles_symbol_timeframe_open
        UNIQUE (symbol_id, timeframe, open_time),

    CONSTRAINT chk_candles_timeframe
        CHECK (timeframe IN ('15m', '1h')),

    CONSTRAINT chk_candles_price_positive
        CHECK (
            open_price > 0
            AND high_price > 0
            AND low_price > 0
            AND close_price > 0
        ),

    CONSTRAINT chk_candles_high_low
        CHECK (
            high_price >= low_price
            AND high_price >= GREATEST(open_price, close_price)
            AND low_price <= LEAST(open_price, close_price)
        ),

    CONSTRAINT chk_candles_volume
        CHECK (base_volume >= 0 AND quote_volume >= 0),

    CONSTRAINT chk_candles_trade_count
        CHECK (trade_count >= 0),

    CONSTRAINT chk_candles_time
        CHECK (close_time >= open_time)
);


-- ============================================================
-- 3. INDICATOR SNAPSHOTS
-- Menyimpan hasil perhitungan lima indikator teknikal
-- ============================================================

CREATE TABLE indicator_snapshots (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    symbol_id BIGINT NOT NULL
        REFERENCES symbols(id) ON DELETE RESTRICT,

    timeframe VARCHAR(4) NOT NULL,
    candle_open_time TIMESTAMPTZ NOT NULL,

    -- Exponential Moving Average
    ema_20 NUMERIC(30,12),
    ema_50 NUMERIC(30,12),

    -- Relative Strength Index
    rsi_14 NUMERIC(12,6),

    -- Moving Average Convergence Divergence
    macd_line NUMERIC(30,12),
    macd_signal NUMERIC(30,12),
    macd_histogram NUMERIC(30,12),

    -- Bollinger Bands
    bb_upper NUMERIC(30,12),
    bb_middle NUMERIC(30,12),
    bb_lower NUMERIC(30,12),

    -- Average Directional Index
    adx_14 NUMERIC(12,6),
    plus_di NUMERIC(12,6),
    minus_di NUMERIC(12,6),

    -- Skor indikator dalam satu timeframe
    score SMALLINT NOT NULL DEFAULT 0,

    indicator_version VARCHAR(20) NOT NULL DEFAULT '1.0',

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_indicator_snapshot
        UNIQUE (
            symbol_id,
            timeframe,
            candle_open_time,
            indicator_version
        ),

    CONSTRAINT chk_indicator_timeframe
        CHECK (timeframe IN ('15m', '1h')),

    CONSTRAINT chk_indicator_score
        CHECK (score BETWEEN -5 AND 5)
);


-- ============================================================
-- 4. SIGNAL STATES
-- Menyimpan kondisi sinyal terbaru setiap cryptocurrency
-- ============================================================

CREATE TABLE signal_states (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    symbol_id BIGINT NOT NULL UNIQUE
        REFERENCES symbols(id) ON DELETE RESTRICT,

    signal VARCHAR(10) NOT NULL,

    score_15m SMALLINT NOT NULL,
    score_1h SMALLINT NOT NULL,

    last_price NUMERIC(30,12),

    last_candle_open_time TIMESTAMPTZ,
    last_candle_close_time TIMESTAMPTZ,

    strategy_version VARCHAR(20) NOT NULL DEFAULT '1.0',

    reasons JSONB NOT NULL DEFAULT '{}'::JSONB,

    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_signal_states_signal
        CHECK (signal IN ('BUY', 'SELL', 'HOLD')),

    CONSTRAINT chk_signal_states_score_15m
        CHECK (score_15m BETWEEN -5 AND 5),

    CONSTRAINT chk_signal_states_score_1h
        CHECK (score_1h BETWEEN -5 AND 5)
);


-- ============================================================
-- 5. SIGNAL EVENTS
-- Menyimpan riwayat hasil analisis setiap candle 15m
-- ============================================================

CREATE TABLE signal_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    symbol_id BIGINT NOT NULL
        REFERENCES symbols(id) ON DELETE RESTRICT,

    previous_signal VARCHAR(10),
    current_signal VARCHAR(10) NOT NULL,

    score_15m SMALLINT NOT NULL,
    score_1h SMALLINT NOT NULL,

    price NUMERIC(30,12),

    candle_open_time TIMESTAMPTZ NOT NULL,

    strategy_version VARCHAR(20) NOT NULL DEFAULT '1.0',

    reasons JSONB NOT NULL DEFAULT '{}'::JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_signal_events_candle
        UNIQUE (symbol_id, candle_open_time, strategy_version),

    CONSTRAINT chk_signal_events_previous
        CHECK (
            previous_signal IS NULL
            OR previous_signal IN ('BUY', 'SELL', 'HOLD')
        ),

    CONSTRAINT chk_signal_events_current
        CHECK (current_signal IN ('BUY', 'SELL', 'HOLD')),

    CONSTRAINT chk_signal_events_score_15m
        CHECK (score_15m BETWEEN -5 AND 5),

    CONSTRAINT chk_signal_events_score_1h
        CHECK (score_1h BETWEEN -5 AND 5)
);


-- ============================================================
-- 6. TELEGRAM RECIPIENTS
-- Menyimpan pengguna yang berlangganan notifikasi
-- ============================================================

CREATE TABLE telegram_recipients (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    telegram_user_id BIGINT NOT NULL UNIQUE,
    chat_id BIGINT NOT NULL,

    username VARCHAR(255),

    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    signal_alerts_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    hourly_summary_enabled BOOLEAN NOT NULL DEFAULT TRUE,

    timezone VARCHAR(50) NOT NULL DEFAULT 'Asia/Jakarta',

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ============================================================
-- 7. NOTIFICATION LOGS
-- Menyimpan riwayat pengiriman notifikasi Telegram
-- ============================================================

CREATE TABLE notification_logs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    recipient_id BIGINT
        REFERENCES telegram_recipients(id) ON DELETE SET NULL,

    signal_event_id BIGINT
        REFERENCES signal_events(id) ON DELETE SET NULL,

    message_type VARCHAR(30) NOT NULL,
    delivery_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',

    deduplication_key VARCHAR(200) UNIQUE,

    telegram_message_id BIGINT,

    message_text TEXT,
    error_message TEXT,

    attempt_count INTEGER NOT NULL DEFAULT 0,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMPTZ,

    CONSTRAINT chk_notification_message_type
        CHECK (
            message_type IN (
                'SIGNAL_CHANGE',
                'HOURLY_SUMMARY',
                'SYSTEM_ALERT'
            )
        ),

    CONSTRAINT chk_notification_delivery_status
        CHECK (
            delivery_status IN (
                'PENDING',
                'SENT',
                'FAILED'
            )
        ),

    CONSTRAINT chk_notification_attempt_count
        CHECK (attempt_count >= 0)
);


-- ============================================================
-- 8. SERVICE HEALTH
-- Memantau kondisi setiap service aplikasi
-- ============================================================

CREATE TABLE service_health (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    service_name VARCHAR(100) NOT NULL UNIQUE,

    status VARCHAR(20) NOT NULL DEFAULT 'STOPPED',

    last_heartbeat TIMESTAMPTZ,

    details JSONB NOT NULL DEFAULT '{}'::JSONB,

    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_service_health_status
        CHECK (
            status IN (
                'RUNNING',
                'DEGRADED',
                'STOPPED',
                'ERROR'
            )
        )
);


-- ============================================================
-- REGISTER MIGRATION
-- Menandai bahwa migration 001 telah diterapkan
-- ============================================================

INSERT INTO schema_migrations (version)
VALUES ('001_create_tables');


COMMIT;
