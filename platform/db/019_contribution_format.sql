-- CLUB66, migration 019: each music/visual slot records how the contribution is delivered (Venue addendum 06),
-- independently of the input it uses and of the rights categories. Recorded slots are ordinary scheduled
-- programming, not fallback. Idempotent.
ALTER TABLE programme_slot ADD COLUMN IF NOT EXISTS contribution text
  CHECK (contribution IS NULL OR contribution IN ('local_live', 'remote_live', 'exclusive_recorded', 'archive_recorded'));
