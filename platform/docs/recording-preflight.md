# Staff-loaded recording: offline byte preflight (draft)

This is an operator evidence tool under the December 18 runbook, not a new
upload store, automatic standby policy, runtime gate or production approval.
It deliberately does not contact GCS, the portal, or the engine.

1. On the authorized portal side, obtain a fresh read-only snapshot of the
   current upload record and its event registration. Confirm current status,
   rights and technical approvals, staff provenance and written destination
   permission. Use the existing private storage access to obtain the exact
   approved version independently. The snapshot is sensitive and stays local.
   Example query for the authorized portal database operator (bind upload ID
   as a query parameter, do not embed user input):

       SELECT u.id, u.registration_id, r.event_id, r.status AS registration_status,
              u.kind, u.status, u.technical_status, u.rights_status, u.rights_live,
              u.version, u.size_bytes, u.md5, u.object_name, u.reviewed_at,
              u.reviewed_by, u.staff_uploaded_by, u.permission_evidence,
              u.asset_provenance, u.destination_scope
       FROM upload u JOIN event_registration r ON r.id = u.registration_id
       WHERE u.id = %s;

   Serialize one record to JSON with UUIDs/timestamps as strings. This version
   is intentionally restricted to staff-assisted uploads with explicit exact
   destination scope and receipt MD5. Missing metadata, legacy declarations
   or composite/free-text scopes require review; never invent evidence or
   broaden permission. MD5 is the existing storage receipt comparison, not a
   modern collision-resistant signature. SHA-256 compares independent copies.
2. On the Linux staging workstation, independently inspect the intended
   engine launch mapping and use its actual file path. Do not restart or
   change a running production engine for this check.
3. Run locally:

       python3 platform/tools/recording_preflight.py --snapshot approved.json \
         --approved-copy /private/review/set.wav --staged /private/staged/set.wav \
         --source file:artist-a --destination EXACT_APPROVED_SCOPE --event-id EVENT_UUID

   Save the resulting JSON as local rehearsal evidence. The tool refuses
   different bytes, mismatched receipt, non-current status in the supplied
   snapshot, missing approvals, and nonmatching destination. It checks
   two independent regular files and emits a SHA-256 digest and upload ID.
4. Verify the snapshot directly against the current portal state again
   immediately before the rehearsal and before use, including revocation,
   expiry, permitted destinations and supersession. Verify that the exact
   staged path/hash is still mapped to the actual engine source and preview
   that source using existing controls. Restrict changes to staged files and
   recheck if anything changes. The tool is point-in-time and cannot prove
   freshness, authentic provenance, active source mapping or playback.

No real artist media, credentials or permission records in CI. No new
storage, engine control or database writes. No release authorization.
