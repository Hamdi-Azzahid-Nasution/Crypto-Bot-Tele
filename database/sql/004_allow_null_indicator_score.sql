BEGIN;

ALTER TABLE indicator_snapshots
ALTER COLUMN score DROP NOT NULL;

ALTER TABLE indicator_snapshots
ALTER COLUMN score DROP DEFAULT;

INSERT INTO schema_migrations (version)
VALUES ('004_allow_null_indicator_score')
ON CONFLICT (version) DO NOTHING;

COMMIT;