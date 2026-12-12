-- Lineup poster template (Director, 12 Dec): the names staff arranged in tiers, one per line, blank line between tiers.
ALTER TABLE event ADD COLUMN IF NOT EXISTS poster_lineup text;
