
-- ============================================================
-- CRYPTO SIGNAL BOT
-- Migration: 002_seed_symbols
-- Description: Insert initial cryptocurrency symbols
-- ============================================================

BEGIN;

INSERT INTO symbols (
    exchange,
    symbol,
    base_asset,
    quote_asset,
    is_active
)
VALUES
    ('BINANCE', 'BTCUSDT', 'BTC', 'USDT', TRUE),
    ('BINANCE', 'ETHUSDT', 'ETH', 'USDT', TRUE),
    ('BINANCE', 'SOLUSDT', 'SOL', 'USDT', TRUE),
    ('BINANCE', 'XRPUSDT', 'XRP', 'USDT', TRUE),
    ('BINANCE', 'BNBUSDT', 'BNB', 'USDT', TRUE)

ON CONFLICT (exchange, symbol)
DO NOTHING;


-- Mencatat migration
INSERT INTO schema_migrations (version)
VALUES ('002_seed_symbols')
ON CONFLICT (version) DO NOTHING;

COMMIT;
