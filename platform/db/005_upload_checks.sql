-- CLUB66 Artist Sync, migration 005: automatic technical checks on uploads (brief 05).
-- Advice for staff; sound and rights approval stay with people. Idempotent.
ALTER TABLE upload
  ADD COLUMN IF NOT EXISTS check_status text CHECK (check_status IN ('ok', 'warn', 'fail', 'error')),
  ADD COLUMN IF NOT EXISTS check_problems jsonb,
  ADD COLUMN IF NOT EXISTS check_facts jsonb,
  ADD COLUMN IF NOT EXISTS checked_at timestamptz;
CREATE INDEX IF NOT EXISTS upload_unchecked ON upload (completed_at) WHERE status = 'received' AND check_status IS NULL;
