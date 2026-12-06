-- CLUB66, migration 016: permanent registration calendar (Artist Sync spec 03, director's instruction of 5 Dec 2026).
-- Each event's registration is published, opened, closed or withdrawn on its own; /join lists only 'open' events
-- whose deadline has not passed. New editions start unpublished. registration_open is kept in step for the
-- existing per-event links. Idempotent.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'event' AND column_name = 'registration_state') THEN
    ALTER TABLE event ADD COLUMN registration_state text NOT NULL DEFAULT 'unpublished'
      CHECK (registration_state IN ('unpublished', 'open', 'closed', 'withdrawn'));
    -- Existing events keep today's behaviour: open ones stay open (December 18's link and workflow), others closed.
    UPDATE event SET registration_state = CASE WHEN registration_open THEN 'open' ELSE 'closed' END;
  END IF;
END $$;
ALTER TABLE event ALTER COLUMN registration_open SET DEFAULT false;
-- Formats offered for this event (NULL = every format).
ALTER TABLE event ADD COLUMN IF NOT EXISTS registration_formats text[];

-- People (artists) who asked to hear when future sessions open. Its own consent, its own list: never mixed with
-- the audience's transmission notifications, never used for anything else. Double opt-in; one-click unsubscribe.
CREATE TABLE IF NOT EXISTS invite_interest (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email           text NOT NULL CHECK (length(email) <= 254),
  status          text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'unsubscribed')),
  consent_evidence text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  confirmed_at    timestamptz,
  unsubscribed_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS invite_interest_email ON invite_interest (lower(email));
-- One invitation per person per event, ever.
CREATE TABLE IF NOT EXISTS invite_interest_sent (
  interest_id uuid NOT NULL REFERENCES invite_interest(id),
  event_id    uuid NOT NULL REFERENCES event(id) ON DELETE CASCADE,
  sent_by     text NOT NULL,
  at          timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (interest_id, event_id)
);
