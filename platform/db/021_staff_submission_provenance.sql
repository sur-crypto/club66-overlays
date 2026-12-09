-- Staff-assisted intake preserves the actual rights evidence, not a fabricated artist declaration.
BEGIN;
ALTER TABLE upload ADD COLUMN IF NOT EXISTS staff_uploaded_by text,
  ADD COLUMN IF NOT EXISTS permission_evidence text,
  ADD COLUMN IF NOT EXISTS asset_provenance text,
  ADD COLUMN IF NOT EXISTS destination_scope text;
COMMIT;
