-- CLUB66 Artist Sync, migration 003.
-- Brief 02A: artists choose a contribution type, never a platform; the system decides distribution.
-- Addendum (Visual Programming V1) 04 and 06: genre/style tags, visual preference, VJ nomination.
-- Idempotent: safe to run again.

-- Participation formats become contribution types (renamed in place, so existing rows carry over).
DO $$
DECLARE pair text[];
BEGIN
  FOREACH pair SLICE 1 IN ARRAY ARRAY[
      ['live_video', 'live_av_set'], ['live_audio', 'live_audio_set'],
      ['recorded_audio', 'prerecorded_mix'], ['recorded_video', 'cleared_av_performance']] LOOP
    IF EXISTS (SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
               WHERE t.typname = 'participation_format' AND e.enumlabel = pair[1]) THEN
      EXECUTE format('ALTER TYPE participation_format RENAME VALUE %L TO %L', pair[1], pair[2]);
    END IF;
  END LOOP;
END $$;
ALTER TYPE participation_format ADD VALUE IF NOT EXISTS 'original_productions';

DO $$ BEGIN
  CREATE TYPE visual_preference AS ENUM ('club66', 'own_visuals', 'own_vj');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

ALTER TABLE event_registration
  ADD COLUMN IF NOT EXISTS genres  text[] NOT NULL DEFAULT '{}',      -- artist's own words; never a booking filter
  ADD COLUMN IF NOT EXISTS visuals visual_preference NOT NULL DEFAULT 'club66',
  ADD COLUMN IF NOT EXISTS vj_name  text CHECK (vj_name IS NULL OR length(vj_name) <= 80),
  ADD COLUMN IF NOT EXISTS vj_email text CHECK (vj_email IS NULL OR length(vj_email) <= 254);
-- A nominated VJ is only a nomination: no account, invitation or ingest access follows from it.
ALTER TABLE event_registration DROP CONSTRAINT IF EXISTS event_registration_genres_max;
ALTER TABLE event_registration ADD CONSTRAINT event_registration_genres_max CHECK (cardinality(genres) <= 8);
