-- CLUB66, migration 011: one event record for the public site, Event Studio and broadcast graphics
-- (Public Experience, Event Studio & C66 Console Audit addendum 03-05).
-- The Artist Sync `event` (with its two-lane programme_slot) is the event record in use; it is extended here
-- rather than adding another. The V2 schema's per-slot programme_event stays as specified and unused.
-- Drafts are private; only 'published' events, and only their public fields, reach the public API.
-- Idempotent.

ALTER TABLE event
  ADD COLUMN IF NOT EXISTS subtitle       text CHECK (subtitle IS NULL OR length(subtitle) <= 120),
  ADD COLUMN IF NOT EXISTS series         text CHECK (series IS NULL OR length(series) <= 80),
  ADD COLUMN IF NOT EXISTS edition        int  CHECK (edition IS NULL OR edition > 0),
  ADD COLUMN IF NOT EXISTS description    text CHECK (description IS NULL OR length(description) <= 2000),
  ADD COLUMN IF NOT EXISTS ends_at        timestamptz,
  ADD COLUMN IF NOT EXISTS public_slug    text,
  ADD COLUMN IF NOT EXISTS publish_state  text NOT NULL DEFAULT 'draft'
       CHECK (publish_state IN ('draft', 'approved', 'published', 'withdrawn')),
  ADD COLUMN IF NOT EXISTS approved_by    text,
  ADD COLUMN IF NOT EXISTS approved_at    timestamptz,
  ADD COLUMN IF NOT EXISTS published_at   timestamptz,
  ADD COLUMN IF NOT EXISTS revision       int NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS history        jsonb NOT NULL DEFAULT '[]',
  ADD COLUMN IF NOT EXISTS graphics_package_id uuid,
  ADD COLUMN IF NOT EXISTS graphics_revision   int;
UPDATE event SET public_slug = slug WHERE public_slug IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS event_public_slug ON event (public_slug);
ALTER TABLE event DROP CONSTRAINT IF EXISTS event_public_slug_shape;
ALTER TABLE event ADD CONSTRAINT event_public_slug_shape CHECK (public_slug ~ '^[a-z0-9][a-z0-9-]{1,60}$');
ALTER TABLE event DROP CONSTRAINT IF EXISTS event_ends_after_start;
ALTER TABLE event ADD CONSTRAINT event_ends_after_start CHECK (ends_at IS NULL OR ends_at > starts_at);
ALTER TABLE event DROP CONSTRAINT IF EXISTS event_published_was_approved;
ALTER TABLE event ADD CONSTRAINT event_published_was_approved CHECK (publish_state NOT IN ('approved', 'published') OR approved_at IS NOT NULL);

-- Graphics packages (Event Studio). A package is a set of approved values the engine draws with: text
-- (title, series line, sub-line), colour roles from a fixed palette, timing. Never HTML or script. Every
-- save is a new revision; events pin a revision, so an approved look never changes under a live show.
CREATE TABLE IF NOT EXISTS graphics_package (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name        text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  kind        text NOT NULL DEFAULT 'bespoke' CHECK (kind IN ('standard', 'bespoke')),
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS graphics_revision (
  package_id  uuid NOT NULL REFERENCES graphics_package(id),
  revision    int  NOT NULL CHECK (revision > 0),
  spec        jsonb NOT NULL,
  created_by  text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  approved_by text,
  approved_at timestamptz,
  PRIMARY KEY (package_id, revision)
);
ALTER TABLE event DROP CONSTRAINT IF EXISTS event_graphics_fk;
ALTER TABLE event ADD CONSTRAINT event_graphics_fk FOREIGN KEY (graphics_package_id, graphics_revision)
  REFERENCES graphics_revision (package_id, revision);

-- Public credits. A booked contributor's stage name appears in the published programme (they perform on a
-- public broadcast under it); links and profile text appear only with their own consent.
ALTER TABLE event_registration
  ADD COLUMN IF NOT EXISTS public_profile_ok boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS public_link       text CHECK (public_link IS NULL OR public_link ~ '^https://');
