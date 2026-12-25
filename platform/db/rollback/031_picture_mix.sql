DROP TRIGGER IF EXISTS picture_mix_reset ON event_registration;
DROP FUNCTION IF EXISTS picture_mix_reset();
ALTER TABLE event_registration DROP COLUMN IF EXISTS picture_mix_ok_at;
