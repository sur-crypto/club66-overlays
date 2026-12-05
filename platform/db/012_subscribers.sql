-- CLUB66, migration 012: transmission notifications for the audience (experience addendum 07; EX-08).
-- One purpose only: telling people who asked when a transmission is about to start. Nobody is enrolled in
-- anything else from this list. Viewing never needs an account.
-- Idempotent.
CREATE TABLE IF NOT EXISTS subscriber (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email            text NOT NULL CHECK (length(email) <= 254),
  status           text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'unsubscribed')),
  purpose          text NOT NULL DEFAULT 'transmission_notifications' CHECK (purpose = 'transmission_notifications'),
  source           text NOT NULL,                 -- 'club66.tv live-notify (Netlify import)', 'club66.tv', ...
  consent_evidence text NOT NULL,                 -- what they agreed to, where and when, as recorded
  timezone         text,
  created_at       timestamptz NOT NULL DEFAULT now(),
  confirmed_at     timestamptz,
  unsubscribed_at  timestamptz,
  CHECK (status <> 'confirmed' OR confirmed_at IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS subscriber_email ON subscriber (lower(email));

-- One row per subscriber, event and kind: a reminder is never sent twice (deduplication and delivery log).
CREATE TABLE IF NOT EXISTS subscriber_delivery (
  subscriber_id uuid NOT NULL REFERENCES subscriber(id),
  event_id      uuid NOT NULL REFERENCES event(id),
  kind          text NOT NULL CHECK (kind IN ('day_before', 'starting')),
  status        text NOT NULL DEFAULT 'sending' CHECK (status IN ('sending', 'sent', 'failed')),
  provider_id   text,
  error         text,
  at            timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (subscriber_id, event_id, kind)
);

-- Imports are recorded with what was taken and what was held back, and why.
CREATE TABLE IF NOT EXISTS subscriber_import (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  form_name  text NOT NULL,
  imported   int NOT NULL,
  skipped    int NOT NULL,
  held_back  int NOT NULL,
  note       text,
  by_email   text NOT NULL,
  at         timestamptz NOT NULL DEFAULT now()
);
