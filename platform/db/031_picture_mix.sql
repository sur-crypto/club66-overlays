-- Mixing a guest's live picture in the Visual Booth (CLUB66-REV-SMART-VJ-2026-V1, PB-3: composite eligibility needs an
-- explicit, fail-closed modification/compositing permission, not playback eligibility alone). The artist's or VJ's own
-- choice, on their Live page: CLUB66 may blend their picture with other visuals, key it and apply effects, and
-- everything in it is theirs or cleared for that. NULL: not given, so never mixed. Withdrawing sets it back to NULL;
-- the engine drops the picture from any booth scene at the next report.
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS picture_mix_ok_at timestamptz;
