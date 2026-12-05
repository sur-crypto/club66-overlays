-- CLUB66, migration 013: partner marks, placements and commercial delivery (Partner Marks addendum 03-06).
-- Extends the V2 sponsorship tables (sponsor, campaign, placement, disclosure, delivery_log); no parallel CRM.
-- Everything defaults OFF: nothing shows on any surface until the campaign is approved by the director,
-- the placement is verified by production and switched on, inside its window, for that surface.
-- Idempotent.

ALTER TABLE sponsor
  ADD COLUMN IF NOT EXISTS accessible_name   text CHECK (accessible_name IS NULL OR length(accessible_name) <= 120),
  ADD COLUMN IF NOT EXISTS relationship      text CHECK (relationship IS NULL OR length(relationship) <= 200),  -- e.g. shared ownership, in-kind
  ADD COLUMN IF NOT EXISTS mark_svg          text,             -- validated vector mark (no script, no external references)
  ADD COLUMN IF NOT EXISTS mark_revision     int NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS mark_approved_revision int,         -- the approved revision; a new upload needs approval again
  ADD COLUMN IF NOT EXISTS mark_approved_by  text,
  ADD COLUMN IF NOT EXISTS created_at        timestamptz NOT NULL DEFAULT now();

ALTER TABLE campaign ALTER COLUMN owner_id DROP NOT NULL;
ALTER TABLE campaign
  ADD COLUMN IF NOT EXISTS owner_email   text,
  ADD COLUMN IF NOT EXISTS lifecycle     text NOT NULL DEFAULT 'draft'
       CHECK (lifecycle IN ('draft', 'pending', 'approved', 'paused', 'revoked', 'completed')),
  ADD COLUMN IF NOT EXISTS approved_by   text,
  ADD COLUMN IF NOT EXISTS approved_at   timestamptz,
  ADD COLUMN IF NOT EXISTS event_ref     uuid REFERENCES event(id),   -- one event, or NULL with a series scope
  ADD COLUMN IF NOT EXISTS series_scope  text,
  ADD COLUMN IF NOT EXISTS editorial_ack boolean NOT NULL DEFAULT false,  -- acknowledgement, not a contracted obligation
  ADD COLUMN IF NOT EXISTS history       jsonb NOT NULL DEFAULT '[]',
  ADD COLUMN IF NOT EXISTS created_at    timestamptz NOT NULL DEFAULT now();
ALTER TABLE campaign DROP CONSTRAINT IF EXISTS campaign_approved_needs_approver;
ALTER TABLE campaign ADD CONSTRAINT campaign_approved_needs_approver CHECK (lifecycle <> 'approved' OR approved_at IS NOT NULL);

ALTER TYPE placement_type ADD VALUE IF NOT EXISTS 'player_mark';    -- website: mark beside the player (a link)
ALTER TYPE placement_type ADD VALUE IF NOT EXISTS 'credit';         -- broadcast: non-clickable credit in the sponsor layer
ALTER TABLE placement ALTER COLUMN destination_id DROP NOT NULL;
ALTER TABLE placement
  ADD COLUMN IF NOT EXISTS surface         text CHECK (surface IN ('website', 'broadcast', 'native', 'archive')),
  ADD COLUMN IF NOT EXISTS url             text CHECK (url IS NULL OR url ~ '^https://[^\s<>"]+$'),
  ADD COLUMN IF NOT EXISTS accessible_name text,
  ADD COLUMN IF NOT EXISTS disclosure_text text NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS starts_at       timestamptz,
  ADD COLUMN IF NOT EXISTS ends_at         timestamptz,
  ADD COLUMN IF NOT EXISTS states          text[] NOT NULL DEFAULT '{upcoming,live}',   -- public station states it may show in
  ADD COLUMN IF NOT EXISTS destinations    text[] NOT NULL DEFAULT '{}',   -- broadcast: destinations expressly permitted
  ADD COLUMN IF NOT EXISTS priority        int NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS enabled         boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS verified_by     text,                -- production checked preview, disclosure and policy
  ADD COLUMN IF NOT EXISTS verified_at     timestamptz,
  ADD COLUMN IF NOT EXISTS suppressed_by   text,                -- latched pause: stays until someone resumes it
  ADD COLUMN IF NOT EXISTS suppressed_at   timestamptz,
  ADD COLUMN IF NOT EXISTS created_at      timestamptz NOT NULL DEFAULT now();
ALTER TABLE placement DROP CONSTRAINT IF EXISTS placement_window;
ALTER TABLE placement ADD CONSTRAINT placement_window CHECK (ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at);
ALTER TABLE placement DROP CONSTRAINT IF EXISTS placement_link_only_on_website;
ALTER TABLE placement ADD CONSTRAINT placement_link_only_on_website CHECK (url IS NULL OR surface IN ('website', 'native', 'archive'));

-- Broadcast delivery uses delivery_log (actual seconds on air per destination). Website delivery is aggregate
-- counts per day and kind, with no personal data: rendered (eligible view) and clicked, test traffic apart.
ALTER TABLE delivery_log ALTER COLUMN destination_id DROP NOT NULL;
ALTER TABLE delivery_log ADD COLUMN IF NOT EXISTS destination text;
CREATE TABLE IF NOT EXISTS placement_metric (
  placement_id uuid NOT NULL REFERENCES placement(id),
  day          date NOT NULL,
  kind         text NOT NULL CHECK (kind IN ('rendered', 'click')),
  test         boolean NOT NULL DEFAULT false,
  n            bigint NOT NULL DEFAULT 0,
  PRIMARY KEY (placement_id, day, kind, test)
);
