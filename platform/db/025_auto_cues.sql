-- Cues from the running order (Director, 20 Dec: "can't a lot of this be system automated rather than person").
-- On by default per show; Show night switches it. cue_by says who sent the artist's current cue: 'system' or a
-- staff email, so the system never talks over a person.
ALTER TABLE event ADD COLUMN IF NOT EXISTS auto_cues boolean NOT NULL DEFAULT true;
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS cue_by text;
