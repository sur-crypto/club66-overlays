-- Edits to a published event wait for someone to publish them (round-11 independent reviews; Event Studio addendum 03:
-- "separate draft from approved/published state"). The public fields an editor changes on a published event are held
-- here; club66.tv, the public API, Today and Show night keep the published values until "Publish changes".
ALTER TABLE event ADD COLUMN IF NOT EXISTS pending jsonb;
