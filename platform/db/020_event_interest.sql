-- Event-scoped audience interest is independent of ongoing transmission notifications.
BEGIN;
CREATE TABLE IF NOT EXISTS subscriber_event_interest (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  subscriber_id uuid NOT NULL REFERENCES subscriber(id) ON DELETE CASCADE,
  event_id uuid NOT NULL REFERENCES event(id) ON DELETE CASCADE,
  preference text NOT NULL CHECK (preference IN ('reminder','recap')),
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed','unsubscribed')),
  all_updates boolean NOT NULL DEFAULT false,
  consent_evidence text NOT NULL,
  confirm_hash text,
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  confirmed_at timestamptz,
  UNIQUE (subscriber_id,event_id,preference),
  CHECK (status <> 'confirmed' OR confirmed_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS subscriber_event_interest_due ON subscriber_event_interest(event_id,preference,status);
ALTER TABLE subscriber_delivery DROP CONSTRAINT IF EXISTS subscriber_delivery_kind_check;
ALTER TABLE subscriber_delivery ADD CONSTRAINT subscriber_delivery_kind_check CHECK (kind IN ('day_before','starting','recap'));
COMMIT;
