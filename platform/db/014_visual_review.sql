-- CLUB66, migration 014: review acquired visuals from the portal (Remote Visual Sources addendum 06).
-- Staff decisions wait here until the engine confirms it applied them; previews are small JPEG stills the
-- engine sends on request (never the clips: creator licences forbid making the files available online).
-- Idempotent.
CREATE TABLE IF NOT EXISTS visual_decision (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  asset_id     text NOT NULL CHECK (asset_id ~ '^[a-z0-9-]{1,90}$'),
  decision     text NOT NULL CHECK (decision IN ('approve', 'reject')),
  actor        text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  delivered_at timestamptz,
  applied      boolean
);
CREATE TABLE IF NOT EXISTS visual_preview (
  asset_id   text PRIMARY KEY CHECK (asset_id ~ '^[a-z0-9-]{1,90}$'),
  jpeg       bytea NOT NULL CHECK (octet_length(jpeg) <= 200000),
  updated_at timestamptz NOT NULL DEFAULT now()
);
