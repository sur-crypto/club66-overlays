-- CLUB66, migration 015: staff operations (UX addendum 03 "role-aware workspaces ... ownership", team brief:
-- shared tracker with owner, next action, due date and status; T-minus milestones per show).
-- Roles shape what each person sees first; they never remove the safety surfaces (Emergency is for every staff member).
-- Idempotent.
CREATE TABLE IF NOT EXISTS staff_member (
  email      text PRIMARY KEY CHECK (email = lower(email) AND position('@' in email) > 1),
  name       text CHECK (char_length(name) <= 80),
  roles      text[] NOT NULL DEFAULT '{}'
             CHECK (roles <@ ARRAY['director', 'programming', 'broadcast', 'partnerships', 'visuals']::text[]),
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by text
);

-- Who is looking after a signup (task ownership on the signups list).
ALTER TABLE event_registration ADD COLUMN IF NOT EXISTS owner_email text;

CREATE TABLE IF NOT EXISTS staff_task (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id    uuid REFERENCES event(id) ON DELETE CASCADE,
  title       text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 160),
  next_action text CHECK (char_length(next_action) <= 300),
  owner_email text,
  role        text CHECK (role IN ('director', 'programming', 'broadcast', 'partnerships', 'visuals')),
  due_at      timestamptz,
  status      text NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'doing', 'blocked', 'done')),
  milestone   text,                         -- template key for T-minus milestones (one per event)
  t_minus     integer,                      -- days before the show (negative = after)
  created_by  text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_by  text,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (event_id, milestone)
);
CREATE INDEX IF NOT EXISTS staff_task_open ON staff_task (due_at) WHERE status <> 'done';

-- What changed, by whom (shown on the task and the signup).
CREATE TABLE IF NOT EXISTS staff_activity (
  id          bigserial PRIMARY KEY,
  at          timestamptz NOT NULL DEFAULT now(),
  actor       text NOT NULL,
  subject     text NOT NULL,              -- 'task:<id>' or 'registration:<id>'
  what        text NOT NULL CHECK (char_length(what) <= 300)
);
CREATE INDEX IF NOT EXISTS staff_activity_subject ON staff_activity (subject, at DESC);
