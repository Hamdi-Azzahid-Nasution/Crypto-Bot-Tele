
-- ============================================================
-- CRYPTO SIGNAL BOT
-- Migration: 003_create_indexes
-- Description: Create performance indexes
-- ============================================================

BEGIN;


-- ============================================================
-- 1. CANDLES
-- Mencari candle yang sudah final tetapi belum diproses
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_candles_pending_processing
ON candles (close_time ASC, symbol_id, timeframe)
WHERE is_closed = TRUE
  AND processed_at IS NULL;


-- Mengambil candle terbaru yang sudah ditutup
CREATE INDEX IF NOT EXISTS idx_candles_closed_recent
ON candles (close_time DESC)
WHERE is_closed = TRUE;


-- ============================================================
-- 2. SIGNAL EVENTS
-- Mengambil riwayat sinyal berdasarkan cryptocurrency
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_signal_events_symbol_created
ON signal_events (symbol_id, created_at DESC);


-- Mengambil seluruh sinyal terbaru
CREATE INDEX IF NOT EXISTS idx_signal_events_recent
ON signal_events (created_at DESC);


-- ============================================================
-- 3. NOTIFICATION LOGS
-- Mencari notifikasi yang masih menunggu pengiriman
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_notification_logs_pending
ON notification_logs (created_at ASC)
WHERE delivery_status = 'PENDING';


-- Mengambil riwayat notifikasi berdasarkan pengguna
CREATE INDEX IF NOT EXISTS idx_notification_logs_recipient
ON notification_logs (recipient_id, created_at DESC);


-- Mengambil notifikasi berdasarkan signal event
CREATE INDEX IF NOT EXISTS idx_notification_logs_signal_event
ON notification_logs (signal_event_id)
WHERE signal_event_id IS NOT NULL;


-- ============================================================
-- REGISTER MIGRATION
-- ============================================================

INSERT INTO schema_migrations (version)
VALUES ('003_create_indexes')
ON CONFLICT (version) DO NOTHING;


COMMIT;
