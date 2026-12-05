-- CLUB66 Artist Sync, migration 006: per-artist live connections, soundcheck and cues (spec 04).
-- The artist's stream code is derived from a server secret and ingest_generation, never stored;
-- the engine only ever receives its SHA-256. A new generation withdraws the old code.
-- Idempotent.
ALTER TABLE event_registration
  ADD COLUMN IF NOT EXISTS ingest_input text CHECK (ingest_input IS NULL OR ingest_input LIKE 'live/%'),
  ADD COLUMN IF NOT EXISTS ingest_generation int NOT NULL DEFAULT 1 CHECK (ingest_generation > 0),
  ADD COLUMN IF NOT EXISTS test_until timestamptz,            -- connection test window opened by staff
  ADD COLUMN IF NOT EXISTS test_requested_at timestamptz,
  ADD COLUMN IF NOT EXISTS soundcheck text NOT NULL DEFAULT 'not_started' CHECK (soundcheck IN ('not_started', 'passed')),
  ADD COLUMN IF NOT EXISTS cue text,
  ADD COLUMN IF NOT EXISTS cue_at timestamptz,
  ADD COLUMN IF NOT EXISTS cue_ack_at timestamptz;
