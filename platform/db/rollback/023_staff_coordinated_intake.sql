-- Gated rollback for old portal e4073fe. Run only on reviewed scratch restore
-- first, then on stopped portal under explicit authorization. NEVER delete data.
BEGIN;
LOCK TABLE event_registration IN ACCESS EXCLUSIVE MODE;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM event_registration WHERE email IS NULL
      OR (staff_coordinated AND verified_at IS NULL)
      OR (status <> 'pending_verification' AND verified_at IS NULL)) THEN
    RAISE EXCEPTION 'Rollback blocked: unresolved staff-coordinated registration(s); retain database and reconcile before reverting.';
  END IF;
END $$;
ALTER TABLE event_registration ALTER COLUMN email SET NOT NULL;
ALTER TABLE event_registration DROP CONSTRAINT IF EXISTS registration_verified_or_staff;
ALTER TABLE event_registration ADD CONSTRAINT registration_verified_or_staff
  CHECK (status = 'pending_verification' OR verified_at IS NOT NULL);
-- Keep staff_coordinated, audit/activity, existing rows, IDs, files, slots and all indexes.
-- Reapplying 023 is safe; remove only its migration-ledger entry, if present.
DO $$
BEGIN
  IF to_regclass('public.schema_migrations') IS NOT NULL THEN
    DELETE FROM schema_migrations WHERE name='023_staff_coordinated_intake.sql';
  END IF;
END $$;
COMMIT;
