-- CLUB66, migration 009: independent music and visual timelines (VJ scheduling addendum 02, 05).
-- One show (event) has two sibling lanes on the same UTC clock. A visual slot may span several music
-- slots, part of one, or the whole evening; links between lanes are optional (slot_link).
-- Within a lane slots never overlap; editing one lane never changes the other. Idempotent.

CREATE TABLE IF NOT EXISTS programme_slot (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id         uuid NOT NULL REFERENCES event(id),
  lane             text NOT NULL CHECK (lane IN ('music', 'visual')),
  starts_at        timestamptz NOT NULL,
  ends_at          timestamptz NOT NULL CHECK (ends_at > starts_at),
  -- What the engine takes at the boundary: an engine source id (live/artist-a, file:set1, station:loop)
  -- or, on the visual lane, visual:auto | visual:collection:<id> | visual:clip:<id> | a live VJ input.
  source           text NOT NULL CHECK (length(source) BETWEEN 1 AND 120),
  registration_id  uuid REFERENCES event_registration(id),     -- the contributor, if any (CLUB66 Auto has none)
  title            text CHECK (title IS NULL OR length(title) <= 120),
  status           text NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'cancelled')),
  revision         int NOT NULL DEFAULT 1,
  actual_start     timestamptz,
  actual_end       timestamptz,
  history          jsonb NOT NULL DEFAULT '[]',               -- who changed what, when and why
  updated_by       text NOT NULL,
  updated_at       timestamptz NOT NULL DEFAULT now(),
  EXCLUDE USING gist (event_id WITH =, lane WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status = 'planned')
);
CREATE INDEX IF NOT EXISTS programme_slot_by_event ON programme_slot (event_id, lane, starts_at);

CREATE TABLE IF NOT EXISTS slot_link (            -- optional music <-> visual associations (collaborations)
  music_slot  uuid NOT NULL REFERENCES programme_slot(id),
  visual_slot uuid NOT NULL REFERENCES programme_slot(id),
  PRIMARY KEY (music_slot, visual_slot)
);
