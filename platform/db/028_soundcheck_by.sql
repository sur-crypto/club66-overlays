-- Who passed a soundcheck by hand (round-15 independent review, round 16: a pass by hand read exactly like one the engine
-- measured, on Show night, Today and in the artist's green room, and recorded no one). NULL: the engine passed it, or it
-- has not passed. A staff member's address: passed by hand, without a signal measured.
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS soundcheck_by text;
