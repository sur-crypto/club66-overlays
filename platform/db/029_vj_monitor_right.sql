-- The music monitor right (CLUB66-ADD-VJ-AUDIO-2026-V1 §06: explicit music-reference access rights on the grant
-- record; where absent or unknown, block that mode). Per VJ signup, set by staff: 'allowed' lets a confirmed live VJ
-- hear the programme music in their green room, inside their window; 'stopped' ends it at once (§03, explicit operator
-- action). NULL: not decided, so not allowed. Who and when, as with the soundcheck by hand.
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS monitor_right text CHECK (monitor_right IN ('allowed', 'stopped'));
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS monitor_right_by text;
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS monitor_right_at timestamptz;
