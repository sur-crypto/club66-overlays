-- 022: event-specific manual standby planning, independent of automatic playout.
BEGIN;
CREATE TABLE IF NOT EXISTS event_continuity (
 event_id uuid PRIMARY KEY REFERENCES event(id) ON DELETE CASCADE,
 revision integer NOT NULL DEFAULT 1 CHECK (revision>0),
 mode text NOT NULL DEFAULT 'manual' CHECK (mode='manual'),
 station_notes text NOT NULL DEFAULT '' CHECK (length(station_notes)<=1000),
 updated_by text NOT NULL,
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS event_standby (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 event_id uuid NOT NULL REFERENCES event(id) ON DELETE CASCADE,
 upload_id uuid NOT NULL REFERENCES upload(id) ON DELETE CASCADE,
 source_id text NOT NULL CHECK (source_id ~ '^file:[A-Za-z0-9_.-]{1,100}$'),
 priority int NOT NULL CHECK(priority BETWEEN 1 AND 99),
 destination_scope text NOT NULL CHECK(length(destination_scope) BETWEEN 2 AND 500),
 owner_email text NOT NULL,
 restrictions text NOT NULL DEFAULT '' CHECK(length(restrictions)<=500),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(event_id,upload_id),
 UNIQUE(event_id,priority)
);
COMMIT;
