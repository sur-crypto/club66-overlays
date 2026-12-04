-- CLUB66 Broadcast System — control-plane schema (spec §10 data objects)
-- PostgreSQL 16. All instants are timestamptz stored in UTC.
-- Secrets (stream keys, destination keys) are NOT stored here: only references
-- into the secret manager (spec §10).

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ---------------------------------------------------------------- people
CREATE TYPE role AS ENUM ('director', 'artist_relations', 'operator', 'artist');

CREATE TABLE app_user (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email         text NOT NULL UNIQUE,
  display_name  text NOT NULL,
  roles         role[] NOT NULL,
  can_emergency boolean NOT NULL DEFAULT false,   -- explicit on-air/emergency authority
  disabled_at   timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TYPE artist_stage AS ENUM (
  'discovered', 'contacted', 'interested', 'confirmed',
  'assets_received', 'approved', 'scheduled', 'broadcast_completed'
);

CREATE TABLE artist (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  display_name  text NOT NULL,
  location      text,
  timezone      text,                     -- IANA zone for display, e.g. Europe/Berlin
  biography     text,
  photo_asset   uuid,
  links         jsonb NOT NULL DEFAULT '{}',
  genre         text,
  contact       jsonb NOT NULL DEFAULT '{}',
  stage         artist_stage NOT NULL DEFAULT 'discovered',
  owner_id      uuid REFERENCES app_user(id),
  next_action   text,
  next_action_due date,
  notes         text,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE invitation (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  artist_id     uuid NOT NULL REFERENCES artist(id),
  event_id      uuid,                     -- FK added below
  token_hash    bytea NOT NULL UNIQUE,    -- store hash only; raw token is emailed once
  expires_at    timestamptz NOT NULL,
  used_at       timestamptz,
  revoked_at    timestamptz,
  created_by    uuid NOT NULL REFERENCES app_user(id),
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TYPE contribution AS ENUM ('live', 'recorded', 'audio_only');

CREATE TABLE submission (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  invitation_id      uuid NOT NULL REFERENCES invitation(id),
  preferred_date     date,
  duration_minutes   int CHECK (duration_minutes > 0),
  contribution       contribution NOT NULL,
  permissions        jsonb NOT NULL DEFAULT '{}',   -- artist-declared; rights_grant is authoritative
  technical_notes    text,
  submitted_at       timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- media
CREATE TYPE asset_kind AS ENUM ('performance', 'visual', 'station_id', 'graphic', 'slate', 'soundtrack');
CREATE TYPE approval AS ENUM ('pending', 'approved', 'rejected');

CREATE TABLE media_asset (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind              asset_kind NOT NULL,
  title             text NOT NULL,
  storage_key       text NOT NULL,          -- private object storage key (original)
  mezzanine_key     text,                   -- transcoded approved format
  preview_key       text,
  thumbnail_key     text,
  probe             jsonb,                  -- ffprobe: codec, dims, fps, duration, audio
  duration_ms       bigint,
  has_audio         boolean,
  audio_muted       boolean NOT NULL DEFAULT true,  -- external footage muted by default (§08)
  provenance_url    text,                   -- discovery reference only; NOT permission
  attribution       text,
  technical_status  approval NOT NULL DEFAULT 'pending',
  rights_status     approval NOT NULL DEFAULT 'pending',
  rights_expires_at timestamptz,
  cached_locally    boolean NOT NULL DEFAULT false, -- continuity must be cached before air
  submission_id     uuid REFERENCES submission(id),
  created_at        timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE artist ADD CONSTRAINT artist_photo_fk FOREIGN KEY (photo_asset) REFERENCES media_asset(id);

CREATE TABLE visual_playlist (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name        text NOT NULL,
  loop        boolean NOT NULL DEFAULT true,
  shuffle     boolean NOT NULL DEFAULT false
);

CREATE TABLE visual_playlist_item (
  playlist_id uuid NOT NULL REFERENCES visual_playlist(id) ON DELETE CASCADE,
  position    int NOT NULL,
  asset_id    uuid NOT NULL REFERENCES media_asset(id),
  in_ms       bigint NOT NULL DEFAULT 0,
  out_ms      bigint,
  PRIMARY KEY (playlist_id, position)
);

-- ---------------------------------------------------------------- programme
CREATE TYPE event_state AS ENUM (
  'draft', 'submitted', 'approved', 'scheduled', 'ready',
  'on_air', 'completed', 'failed', 'cancelled'
);
CREATE TYPE source_kind AS ENUM ('live', 'recorded', 'audio_only', 'continuity');
CREATE TYPE programme_class AS ENUM ('dj', 'originals', 'cleared', 'station');
CREATE TYPE visual_mode AS ENUM ('original', 'visual_override', 'hybrid', 'intermission');
CREATE TYPE programme_format AS ENUM ('sessions', 'residents', 'transmissions', 'live', 'originals', 'station');

CREATE TABLE programme_event (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  title              text NOT NULL,
  format             programme_format NOT NULL,
  programme_class    programme_class NOT NULL,
  artist_id          uuid REFERENCES artist(id),
  starts_at          timestamptz NOT NULL,
  ends_at            timestamptz NOT NULL,
  source_kind        source_kind NOT NULL,
  media_asset_id     uuid REFERENCES media_asset(id),   -- recorded / audio-only
  visual_mode        visual_mode NOT NULL DEFAULT 'original',
  visual_playlist_id uuid REFERENCES visual_playlist(id),
  fallback_asset_id  uuid NOT NULL REFERENCES media_asset(id),
  state              event_state NOT NULL DEFAULT 'draft',
  operator_id        uuid REFERENCES app_user(id),
  technical_approved boolean NOT NULL DEFAULT false,
  schedule_revision  bigint NOT NULL DEFAULT 1,
  CHECK (ends_at > starts_at),
  CHECK (state NOT IN ('scheduled','ready','on_air') OR technical_approved),
  CHECK (source_kind <> 'recorded' OR media_asset_id IS NOT NULL),
  CHECK (visual_mode <> 'visual_override' OR visual_playlist_id IS NOT NULL)
);

-- One programme channel: committed slots may not overlap.
ALTER TABLE programme_event ADD CONSTRAINT programme_no_overlap
  EXCLUDE USING gist (tstzrange(starts_at, ends_at) WITH &&)
  WHERE (state IN ('scheduled', 'ready', 'on_air'));

ALTER TABLE invitation ADD CONSTRAINT invitation_event_fk FOREIGN KEY (event_id) REFERENCES programme_event(id);

-- Scoped, expiring ingest credential per artist + event (§06). Key lives in secret manager.
CREATE TABLE input_session (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id        uuid NOT NULL REFERENCES programme_event(id),
  artist_id       uuid NOT NULL REFERENCES artist(id),
  ingest_path     text NOT NULL UNIQUE,     -- MediaMTX path, e.g. live/<random>
  protocol        text NOT NULL CHECK (protocol IN ('rtmps', 'rtmp', 'srt')),
  secret_ref      text NOT NULL,            -- secret manager reference
  valid_from      timestamptz NOT NULL,
  valid_until     timestamptz NOT NULL,
  revoked_at      timestamptz,
  preview_approved_by uuid REFERENCES app_user(id),
  preview_approved_at timestamptz,
  CHECK (valid_until > valid_from)
);

-- ---------------------------------------------------------------- destinations & rights
CREATE TABLE destination (
  id            text PRIMARY KEY,           -- 'twitch', 'mixcloud', 'custom:<name>'
  kind          text NOT NULL CHECK (kind IN ('twitch', 'mixcloud', 'custom_rtmp')),
  enabled       boolean NOT NULL DEFAULT false,
  secret_ref    text,                       -- stream key in secret manager
  output_profile jsonb NOT NULL DEFAULT '{}',
  policy        jsonb NOT NULL DEFAULT '{}', -- allowed class/source pairs, sponsored_ok, archive_ok
  archive_enabled boolean NOT NULL DEFAULT false
);

CREATE TYPE rights_use AS ENUM (
  'live', 'recording', 'visuals', 'archive', 'clip',
  'sponsored_placement', 'independent_distribution'
);
CREATE TYPE rights_decision AS ENUM ('approved', 'blocked', 'pending');

CREATE TABLE rights_grant (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_id        uuid REFERENCES programme_event(id),
  asset_id        uuid REFERENCES media_asset(id),
  destination_id  text NOT NULL REFERENCES destination(id),
  use             rights_use NOT NULL,
  status          rights_decision NOT NULL DEFAULT 'pending',
  basis           text NOT NULL,
  rights_holder   text NOT NULL,
  evidence_uri    text,
  territory       text NOT NULL DEFAULT 'worldwide',
  valid_from      timestamptz NOT NULL,
  valid_until     timestamptz,
  approval_owner  uuid REFERENCES app_user(id),
  approved_at     timestamptz,
  CHECK ((event_id IS NULL) <> (asset_id IS NULL)),
  CHECK (status <> 'approved' OR (approval_owner IS NOT NULL AND evidence_uri IS NOT NULL))
);

-- ---------------------------------------------------------------- sponsorship
CREATE TABLE sponsor (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name        text NOT NULL,
  category    text NOT NULL,
  contact     jsonb NOT NULL DEFAULT '{}'
);

CREATE TYPE partner_tier AS ENUM ('presenting', 'programme', 'equipment', 'cultural', 'founding');

CREATE TABLE campaign (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  sponsor_id       uuid NOT NULL REFERENCES sponsor(id),
  tier             partner_tier NOT NULL,
  owner_id         uuid NOT NULL REFERENCES app_user(id),
  fee_cents        bigint,
  contract_ref     text,
  starts_on        date NOT NULL,
  ends_on          date NOT NULL,
  exclusive_category boolean NOT NULL DEFAULT false,
  approved_assets  uuid[] NOT NULL DEFAULT '{}',
  disclosure_copy  text NOT NULL,
  status           approval NOT NULL DEFAULT 'pending',
  make_good_terms  text,
  CHECK (ends_on >= starts_on)
);

CREATE TYPE placement_type AS ENUM ('logo_overlay', 'signage', 'callout', 'station_id');

CREATE TABLE placement (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  campaign_id     uuid NOT NULL REFERENCES campaign(id),
  event_id        uuid REFERENCES programme_event(id),
  destination_id  text NOT NULL REFERENCES destination(id),
  type            placement_type NOT NULL,
  asset_id        uuid REFERENCES media_asset(id),
  target_seconds  int,
  artist_consent  boolean NOT NULL DEFAULT false
);

CREATE TABLE disclosure (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  campaign_id   uuid NOT NULL REFERENCES campaign(id),
  channel       text NOT NULL,          -- on_stream, twitch_tool, website, social
  copy          text NOT NULL,
  interval_minutes int                  -- periodic live disclosure
);

-- Measured delivery only; never estimated reach (§11B, AT-13).
CREATE TABLE delivery_log (
  id              bigserial PRIMARY KEY,
  placement_id    uuid NOT NULL REFERENCES placement(id),
  destination_id  text NOT NULL REFERENCES destination(id),
  event_id        uuid REFERENCES programme_event(id),
  on_at           timestamptz NOT NULL,
  off_at          timestamptz,
  disclosure_shown boolean NOT NULL,
  ended_by        text                  -- schedule, operator, emergency, rights_conflict
);

-- ---------------------------------------------------------------- engine, commands, incidents
-- Mirror of the engine's confirmed state, written from engine acknowledgements.
CREATE TABLE engine_state (
  id              smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  version         bigint NOT NULL,
  state           jsonb NOT NULL,
  heartbeat_at    timestamptz NOT NULL
);

CREATE TABLE command (
  idempotency_key text PRIMARY KEY,
  op              text NOT NULL,
  origin          text NOT NULL CHECK (origin IN ('operator', 'scheduler', 'emergency_console', 'supervisor')),
  actor           text NOT NULL,
  source          text,
  value           text,
  reason          text,
  issued_at       timestamptz NOT NULL DEFAULT now(),
  accepted        boolean,
  ack_reason      text,
  engine_version  bigint,
  acked_at        timestamptz
);

CREATE TABLE incident (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  kind            text NOT NULL,        -- input_loss, output_loss, frozen, silence, encoder_crash, ...
  severity        text NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
  event_id        uuid REFERENCES programme_event(id),
  source          text,
  opened_at       timestamptz NOT NULL DEFAULT now(),
  acknowledged_by uuid REFERENCES app_user(id),
  acknowledged_at timestamptz,
  resolved_at     timestamptz,
  detail          jsonb NOT NULL DEFAULT '{}'
);

-- Append-only audit trail: every transition, command, incident, acknowledgement (§09).
CREATE TABLE audit_log (
  id          bigserial PRIMARY KEY,
  at          timestamptz NOT NULL DEFAULT now(),
  actor       text NOT NULL,
  action      text NOT NULL,
  entity      text NOT NULL,
  entity_id   text,
  event_id    uuid,
  source      text,
  previous    jsonb,
  next        jsonb,
  reason      text
);

CREATE FUNCTION audit_log_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only';
END $$;

CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION audit_log_immutable();

-- Public, read-only programme metadata for club66.tv (§03).
CREATE VIEW public_programme AS
SELECT e.id, e.title, e.format, e.starts_at, e.ends_at, e.state,
       a.display_name AS artist, a.location AS artist_location
FROM programme_event e
LEFT JOIN artist a ON a.id = e.artist_id
WHERE e.state IN ('scheduled', 'ready', 'on_air', 'completed');

COMMIT;
