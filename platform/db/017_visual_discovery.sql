-- CLUB66, migration 017: decisions on discovered visuals (Remote Visual Sources addendum: discovery is metadata only).
-- A discovered item is never playable. Shortlisting it means "ask the creator for a licence and a delivery"; it then
-- arrives, if ever, through the normal acquisition and review route. Idempotent.
CREATE TABLE IF NOT EXISTS visual_discovery_decision (
  key        text PRIMARY KEY CHECK (key ~ '^[a-z]+:[A-Za-z0-9_-]{4,40}$'),
  decision   text NOT NULL CHECK (decision IN ('shortlisted', 'dismissed')),
  title      text,
  actor      text NOT NULL,
  task_id    uuid,
  at         timestamptz NOT NULL DEFAULT now()
);
