-- Staff-coordinated intake: no invented email or identity verification.
BEGIN;
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS staff_coordinated boolean NOT NULL DEFAULT false;
ALTER TABLE event_registration ALTER COLUMN email DROP NOT NULL;
-- 002's original unnamed status/verified_at check, not the slot check.
DO $$
DECLARE old_name text;
BEGIN
  SELECT conname INTO old_name FROM pg_constraint
    WHERE conrelid='event_registration'::regclass AND contype='c'
      AND conname <> 'registration_verified_or_staff'
      AND pg_get_constraintdef(oid) LIKE '%pending_verification%'
      AND pg_get_constraintdef(oid) LIKE '%verified_at%';
  IF old_name IS NOT NULL THEN
    EXECUTE format('ALTER TABLE event_registration DROP CONSTRAINT %I',old_name);
  END IF;
END $$;
ALTER TABLE event_registration DROP CONSTRAINT IF EXISTS registration_verified_or_staff;
ALTER TABLE event_registration ADD CONSTRAINT registration_verified_or_staff
  CHECK (status='pending_verification' OR verified_at IS NOT NULL OR staff_coordinated);
ALTER TABLE event_registration DROP CONSTRAINT IF EXISTS registration_no_email_staff_only;
ALTER TABLE event_registration ADD CONSTRAINT registration_no_email_staff_only
  CHECK (email IS NOT NULL OR (staff_coordinated AND verified_at IS NULL AND artist_id IS NULL));
CREATE UNIQUE INDEX IF NOT EXISTS event_registration_no_email_name
  ON event_registration(event_id,lower(btrim(stage_name))) WHERE email IS NULL;
COMMIT;
