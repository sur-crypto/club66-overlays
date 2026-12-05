-- CLUB66 Artist Sync, migration 007: destination publishing (brief 08A) and live-set permissions.
-- One delivery record per item per destination, whichever path published it (automated or operator).
-- Idempotent.

ALTER TABLE event_registration
  ADD COLUMN IF NOT EXISTS live_archive_ok boolean NOT NULL DEFAULT false,   -- CLUB66 may keep a recording of the live set
  ADD COLUMN IF NOT EXISTS live_publish_ok boolean NOT NULL DEFAULT false,   -- ... and publish it after the show
  ADD COLUMN IF NOT EXISTS live_permissions_at timestamptz;

CREATE TABLE IF NOT EXISTS delivery (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  registration_id  uuid NOT NULL REFERENCES event_registration(id),
  destination      text NOT NULL CHECK (destination IN ('mixcloud')),
  source_kind      text NOT NULL CHECK (source_kind IN ('upload', 'archive')),
  upload_id        uuid REFERENCES upload(id),
  archive_object   text,                       -- gs://bucket/object of an archived set
  artwork_upload_id uuid REFERENCES upload(id),
  title            text NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
  description      text CHECK (description IS NULL OR length(description) <= 1000),
  tags             jsonb NOT NULL DEFAULT '[]',
  sections         jsonb NOT NULL DEFAULT '[]', -- tracklist snapshot used for this delivery
  publish_at       timestamptz,                 -- NULL: as soon as released
  status           text NOT NULL DEFAULT 'draft'
                   CHECK (status IN ('draft', 'queued', 'scheduled', 'uploading', 'published', 'needs_operator', 'failed', 'withdrawn')),
  path             text CHECK (path IN ('automated', 'operator')),
  url              text,
  external_key     text,                        -- the destination's own id for the item
  attempts         int NOT NULL DEFAULT 0,
  next_attempt_at  timestamptz,
  error            text,
  log              jsonb NOT NULL DEFAULT '[]', -- every state change, who and why
  created_by       text NOT NULL,
  released_by      text,
  released_at      timestamptz,
  published_at     timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CHECK ((source_kind = 'upload') = (upload_id IS NOT NULL)),
  CHECK ((source_kind = 'archive') = (archive_object IS NOT NULL)),
  CHECK (status <> 'published' OR url IS NOT NULL)
);
-- One live delivery per item per destination: a retry or a second release can never publish twice.
CREATE UNIQUE INDEX IF NOT EXISTS delivery_once ON delivery (destination, coalesce(upload_id::text, archive_object))
  WHERE status <> 'withdrawn';
