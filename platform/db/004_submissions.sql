-- CLUB66 Artist Sync, migration 004: recorded submissions, artwork and tracklists (brief 05, 08A).
-- One row per uploaded file (table `upload`; `submission` is the V2 invitation response); a new upload supersedes the previous one of the same kind.
-- Technical and rights approval are separate (brief 05); an approved revision is what airs.
-- Idempotent: safe to run again.

DO $$ BEGIN
  CREATE TYPE upload_kind AS ENUM ('recording', 'artwork');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
  CREATE TYPE upload_status AS ENUM ('uploading', 'received', 'failed', 'superseded');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
-- Review uses the V2 `approval` type (pending, approved, rejected).

CREATE TABLE IF NOT EXISTS upload (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  registration_id    uuid NOT NULL REFERENCES event_registration(id),
  kind               upload_kind NOT NULL,
  version            int NOT NULL CHECK (version > 0),
  object_name        text NOT NULL UNIQUE,
  filename           text NOT NULL CHECK (length(filename) BETWEEN 1 AND 200),
  content_type       text NOT NULL,
  size_bytes         bigint NOT NULL CHECK (size_bytes > 0),
  md5                text,
  crc32c             text,
  status             upload_status NOT NULL DEFAULT 'uploading',
  technical_status   approval NOT NULL DEFAULT 'pending',
  rights_status      approval NOT NULL DEFAULT 'pending',
  -- The artist's own declaration; staff rights approval is separate and required.
  rights_live        boolean NOT NULL DEFAULT false,   -- may be played during this show
  rights_archive     boolean NOT NULL DEFAULT false,   -- may be kept in CLUB66's private archive
  rights_publish     boolean NOT NULL DEFAULT false,   -- may be published after the show (e.g. Mixcloud)
  rights_declared_at timestamptz,
  review_note        text,
  reviewed_by        text,
  reviewed_at        timestamptz,
  created_at         timestamptz NOT NULL DEFAULT now(),
  completed_at       timestamptz,
  UNIQUE (registration_id, kind, version),
  CHECK (status = 'uploading' OR completed_at IS NOT NULL OR status = 'failed'),
  CHECK (kind <> 'recording' OR rights_live)           -- no recording without the on-air declaration
);
CREATE INDEX IF NOT EXISTS upload_by_registration ON upload (registration_id, kind, version DESC);

ALTER TABLE event_registration
  ADD COLUMN IF NOT EXISTS tracklist_text text CHECK (tracklist_text IS NULL OR length(tracklist_text) <= 20000),
  ADD COLUMN IF NOT EXISTS tracklist jsonb,                 -- [{"at": "00:00", "artist": ..., "title": ..., "label": ...}]
  ADD COLUMN IF NOT EXISTS tracklist_updated_at timestamptz;
