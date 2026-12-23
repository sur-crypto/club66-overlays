#!/usr/bin/env bash
# Apply database migrations in order, each once. Run as root on the portal server.
set -euo pipefail
DB=club66; APPUSER=club66sync; DIR="${CLUB66_DB_DIR:-/opt/club66/platform/db}"
psql_su() { sudo -u postgres psql -v ON_ERROR_STOP=1 -q -d "$DB" "$@"; }
sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$APPUSER'" | grep -q 1 || sudo -u postgres createuser "$APPUSER"
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB'" | grep -q 1 || sudo -u postgres createdb "$DB"   # owned by postgres: the app user gets data access only
psql_su -c "CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
for f in schema.sql 002_artist_sync.sql 003_contributions_visuals.sql 004_submissions.sql 005_upload_checks.sql 006_live_connections.sql 007_publishing.sql 008_emergency.sql 009_programme_slots.sql 010_guest_vjs.sql 011_event_studio.sql 012_subscribers.sql 013_partner_marks.sql 014_visual_review.sql 015_staff_ops.sql 016_registration_calendar.sql 017_visual_discovery.sql 018_event_flyer.sql 019_contribution_format.sql 021_staff_submission_provenance.sql 022_event_continuity.sql 023_staff_coordinated_intake.sql 024_event_poster.sql 025_auto_cues.sql 026_milestone_dates.sql 027_event_pending.sql 028_soundcheck_by.sql 029_vj_monitor_right.sql 030_vj_reference.sql; do
  if [ -z "$(psql_su -tAc "SELECT 1 FROM schema_migrations WHERE name='$f'")" ]; then
    echo "applying $f"
    psql_su -f "$DIR/$f"
    psql_su -c "INSERT INTO schema_migrations (name) VALUES ('$f')"
  fi
done
# The app user owns nothing (database and schema stay with postgres): it can read and write data only.
psql_su -c "GRANT USAGE ON SCHEMA public TO $APPUSER; GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO $APPUSER; GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO $APPUSER"
echo "migrations up to date"
