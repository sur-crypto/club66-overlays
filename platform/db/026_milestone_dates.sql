-- Milestone dates that follow the show's own deadlines (re-score after round 2, 20 Dec). "Line-up confirmed" and
-- "Recorded sets received and checked" were dated 14 and 7 days before every show, while new shows close signups 9
-- days out and want files 4 days out: both were late by design, which teaches people to ignore "late". They now
-- follow the show's signup and recordings deadlines, unless a person set the date by hand.
ALTER TABLE staff_task ADD COLUMN IF NOT EXISTS due_by_hand boolean NOT NULL DEFAULT false;
