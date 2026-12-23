-- Mode C, recorded collaboration (CLUB66-ADD-VJ-AUDIO-2026-V1 §04): where the musician grants permission, the VJ on
-- their set may listen privately to the specific approved mix revision, to prepare visuals, until the show ends; the
-- VJ's recorded visual names the mix revision it was made for and where in the mix it starts, so a mismatch after the
-- mix changes is caught. Private listening is not a download, archive or publishing grant (§06).
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS reference_ok_at timestamptz;   -- the musician's permission; NULL: not given
ALTER TABLE upload ADD COLUMN IF NOT EXISTS made_for_upload_id uuid REFERENCES upload(id);
ALTER TABLE upload ADD COLUMN IF NOT EXISTS start_offset_s numeric CHECK (start_offset_s IS NULL OR start_offset_s >= 0);
