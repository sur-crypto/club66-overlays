ALTER TABLE upload DROP COLUMN IF EXISTS start_offset_s;
ALTER TABLE upload DROP COLUMN IF EXISTS made_for_upload_id;
ALTER TABLE event_registration DROP COLUMN IF EXISTS reference_ok_at;
