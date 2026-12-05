-- CLUB66 Artist Sync, migration 008: emergency commands from the portal to the engine (spec 07).
-- An independent route to Stop / Safe / Dump that needs neither Master Control nor an SSH tunnel.
-- The engine collects pending commands with its telemetry and confirms each. Idempotent.
CREATE TABLE IF NOT EXISTS emergency_command (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  op          text NOT NULL CHECK (op IN ('stop_all_output', 'safe', 'dump')),
  actor       text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  acked_at    timestamptz,
  accepted    boolean,
  reason      text
);
CREATE INDEX IF NOT EXISTS emergency_pending ON emergency_command (created_at) WHERE acked_at IS NULL;
