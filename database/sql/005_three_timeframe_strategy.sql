-- Migration: enable 5m + 15m + 1h strategy v2.0
-- Run this once against the project's PostgreSQL database.
-- Back up the database before applying schema changes.

BEGIN;

-- Keep the old 15m/1h score columns for historical compatibility.
ALTER TABLE signal_states
    ADD COLUMN IF NOT EXISTS score_5m SMALLINT;

ALTER TABLE signal_events
    ADD COLUMN IF NOT EXISTS score_5m SMALLINT;

-- Replace legacy timeframe CHECK constraints that only allow 15m and 1h.
-- The block only targets CHECK constraints on candles/indicator_snapshots
-- whose definitions reference timeframe, 15m and 1h, but not 5m.
DO $$
DECLARE
    item RECORD;
BEGIN
    FOR item IN
        SELECT
            conname,
            conrelid::regclass AS table_name,
            pg_get_constraintdef(oid) AS definition
        FROM pg_constraint
        WHERE contype = 'c'
          AND conrelid IN (
              'candles'::regclass,
              'indicator_snapshots'::regclass
          )
    LOOP
        IF item.definition ILIKE '%timeframe%'
           AND item.definition ILIKE '%15m%'
           AND item.definition ILIKE '%1h%'
           AND item.definition NOT ILIKE '%5m%' THEN

            EXECUTE format(
                'ALTER TABLE %s DROP CONSTRAINT %I',
                item.table_name,
                item.conname
            );
        END IF;
    END LOOP;
END
$$;

-- Ensure all three supported timeframes are accepted.
ALTER TABLE candles
    DROP CONSTRAINT IF EXISTS candles_timeframe_3tf_check;

ALTER TABLE candles
    ADD CONSTRAINT candles_timeframe_3tf_check
    CHECK (timeframe IN ('5m', '15m', '1h'));

ALTER TABLE indicator_snapshots
    DROP CONSTRAINT IF EXISTS indicator_snapshots_timeframe_3tf_check;

ALTER TABLE indicator_snapshots
    ADD CONSTRAINT indicator_snapshots_timeframe_3tf_check
    CHECK (timeframe IN ('5m', '15m', '1h'));

-- Validate the new score columns when populated.
ALTER TABLE signal_states
    DROP CONSTRAINT IF EXISTS signal_states_score_5m_check;

ALTER TABLE signal_states
    ADD CONSTRAINT signal_states_score_5m_check
    CHECK (score_5m IS NULL OR score_5m BETWEEN -5 AND 5);

ALTER TABLE signal_events
    DROP CONSTRAINT IF EXISTS signal_events_score_5m_check;

ALTER TABLE signal_events
    ADD CONSTRAINT signal_events_score_5m_check
    CHECK (score_5m IS NULL OR score_5m BETWEEN -5 AND 5);

COMMIT;
