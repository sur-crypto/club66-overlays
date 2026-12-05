-- CLUB66 Artist Sync, migration 010: guest VJs as contributors in their own right
-- (Visual Programming addendum 06; Independent Visual Programme & VJ Scheduling addendum 03, 04).
-- A VJ signs up with a visual contribution type; the music questions do not apply to them.
-- A musician's nomination still grants nothing: staff may invite the nominee, and the link back
-- is made only when that person signs up with the nominated email and verifies it.
-- Idempotent.
ALTER TYPE participation_format ADD VALUE IF NOT EXISTS 'vj_live';         -- live VJ feed, picture only
ALTER TYPE participation_format ADD VALUE IF NOT EXISTS 'vj_recorded';     -- recorded visual performance
ALTER TYPE participation_format ADD VALUE IF NOT EXISTS 'vj_collection';   -- loops for the CLUB66 library

ALTER TABLE event_registration
  ADD COLUMN IF NOT EXISTS reel_link text CHECK (reel_link IS NULL OR length(reel_link) <= 200),
  ADD COLUMN IF NOT EXISTS visual_tools text CHECK (visual_tools IS NULL OR length(visual_tools) <= 200),
  ADD COLUMN IF NOT EXISTS visual_rights_ok_at timestamptz,               -- VJ confirmed they may use all imagery
  ADD COLUMN IF NOT EXISTS nominated_by uuid REFERENCES event_registration(id),
  ADD COLUMN IF NOT EXISTS vj_invited_at timestamptz;                    -- on the nominating musician's row
