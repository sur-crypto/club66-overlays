-- CLUB66 Artist Sync: event registration, verified passwordless accounts, notifications.
-- Applies on top of schema.sql (CLUB66-SPEC-SYNC-2026-V1 §03, §06, §09).
-- Registration is not booking; account access is not ingest access.

BEGIN;

-- One verified login per artist, by email (passwordless).
ALTER TABLE artist ADD COLUMN IF NOT EXISTS email text;
CREATE UNIQUE INDEX IF NOT EXISTS artist_email_key ON artist (lower(email));

-- A transmission artists can register for. Dates, deadlines and lengths are data, not code.
CREATE TABLE IF NOT EXISTS event (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug                text NOT NULL UNIQUE,            -- '2026-12-18' (used in /join/<slug>)
  title               text NOT NULL,                   -- 'TWO YEARS'
  starts_at           timestamptz NOT NULL,            -- UTC instant
  display_tz          text NOT NULL DEFAULT 'America/Los_Angeles',
  reply_by            timestamptz NOT NULL,
  recordings_due      timestamptz,
  default_set_minutes int NOT NULL DEFAULT 60 CHECK (default_set_minutes > 0),
  registration_open   boolean NOT NULL DEFAULT true,
  created_at          timestamptz NOT NULL DEFAULT now()
);

DO $$ BEGIN
  CREATE TYPE participation_format AS ENUM ('live_video', 'live_audio', 'recorded_audio', 'recorded_video');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
  CREATE TYPE registration_status AS ENUM (
    'pending_verification', 'registered', 'confirmed', 'waitlist', 'declined', 'withdrawn');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS event_registration (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id          uuid NOT NULL REFERENCES event(id),
  artist_id         uuid REFERENCES artist(id),          -- set once the email is verified
  email             text NOT NULL,
  stage_name        text NOT NULL CHECK (length(stage_name) BETWEEN 1 AND 80),
  city              text,
  timezone          text,                                -- IANA zone from the artist's browser
  social_link       text,
  format            participation_format NOT NULL,
  requested_minutes int NOT NULL CHECK (requested_minutes BETWEEN 15 AND 240),
  availability      text,
  notes             text,
  status            registration_status NOT NULL DEFAULT 'pending_verification',
  slot_starts_at    timestamptz,                         -- assigned by staff on confirmation
  staff_note        text,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  verified_at       timestamptz,
  CHECK (status = 'pending_verification' OR verified_at IS NOT NULL),
  CHECK (status <> 'confirmed' OR slot_starts_at IS NOT NULL)
);
-- One registration per person per event (deduplication).
CREATE UNIQUE INDEX IF NOT EXISTS event_registration_once ON event_registration (event_id, lower(email));

-- One-time links: email verification, artist login, staff login. Only the hash is stored.
CREATE TABLE IF NOT EXISTS email_token (
  token_hash      bytea PRIMARY KEY,
  purpose         text NOT NULL CHECK (purpose IN ('verify', 'artist_login', 'staff_login')),
  email           text NOT NULL,
  registration_id uuid REFERENCES event_registration(id),
  expires_at      timestamptz NOT NULL,
  used_at         timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS web_session (
  token_hash  bytea PRIMARY KEY,
  kind        text NOT NULL CHECK (kind IN ('artist', 'staff')),
  email       text NOT NULL,
  expires_at  timestamptz NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- Every email sent or attempted. dedupe_key makes retries safe: one receipt per registration, ever.
CREATE TABLE IF NOT EXISTS notification (
  id              bigserial PRIMARY KEY,
  dedupe_key      text NOT NULL UNIQUE,
  kind            text NOT NULL,
  to_email        text NOT NULL,
  registration_id uuid REFERENCES event_registration(id),
  status          text NOT NULL CHECK (status IN ('sent', 'failed', 'skipped')),
  provider_id     text,
  error           text,
  attempts        int NOT NULL DEFAULT 1,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);

-- The first transmission (CLUB66-SPEC-SYNC-2026-V1 §03). Times are UTC:
-- 7 PM PST Fri 18 Dec = 03:00Z Sat 19 Dec. reply_by / recordings_due are end of day Pacific.
INSERT INTO event (slug, title, starts_at, reply_by, recordings_due, default_set_minutes)
VALUES ('2026-12-18', 'TWO YEARS', '2026-12-19 03:00:00+00', '2026-12-10 07:59:59+00', '2026-12-15 07:59:59+00', 60)
ON CONFLICT (slug) DO NOTHING;

COMMIT;
