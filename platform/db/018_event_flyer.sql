-- CLUB66, migration 018: the event's flyer (artwork), replaceable from Event Studio. Stored re-encoded (JPEG, no
-- metadata) with a 1200x630 share image made from it; the version number goes in public URLs so a replaced flyer is
-- never served stale from a cache. Idempotent.
ALTER TABLE event ADD COLUMN IF NOT EXISTS flyer bytea;
ALTER TABLE event ADD COLUMN IF NOT EXISTS flyer_share bytea;
ALTER TABLE event ADD COLUMN IF NOT EXISTS flyer_version integer NOT NULL DEFAULT 0;
ALTER TABLE event ADD COLUMN IF NOT EXISTS flyer_w integer;
ALTER TABLE event ADD COLUMN IF NOT EXISTS flyer_h integer;
