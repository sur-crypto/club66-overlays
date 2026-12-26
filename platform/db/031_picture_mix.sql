-- Mixing a guest's live picture in the Visual Booth (CLUB66-REV-SMART-VJ-2026-V1, PB-3: composite eligibility needs an
-- explicit, fail-closed modification/compositing permission, not playback eligibility alone). The artist's or VJ's own
-- choice, on their Live page: CLUB66 may blend their picture with other visuals, key it and apply effects, and
-- everything in it is theirs or cleared for that. NULL: not given, so never mixed. Withdrawing sets it back to NULL;
-- the engine drops the picture from any booth scene at the next report.
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS picture_mix_ok_at timestamptz;

-- The permission belongs to the set it was given for (independent review, 25 Dec; desktop review, 26 Dec): a change
-- of format (to audio-only and back, say), or a signup leaving its confirmed booking (waitlisted, released to review,
-- withdrawn or declined), clears it on every path that updates the row, so it never comes back without the guest
-- saying yes again.
CREATE OR REPLACE FUNCTION picture_mix_reset() RETURNS trigger AS $$
BEGIN
  IF NEW.format IS DISTINCT FROM OLD.format
     OR (NEW.status IS DISTINCT FROM OLD.status AND (OLD.status = 'confirmed' OR NEW.status IN ('withdrawn', 'declined'))) THEN
    NEW.picture_mix_ok_at := NULL;
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS picture_mix_reset ON event_registration;
CREATE TRIGGER picture_mix_reset BEFORE UPDATE ON event_registration FOR EACH ROW EXECUTE FUNCTION picture_mix_reset();
