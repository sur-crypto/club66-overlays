# Read a secret without putting it in argv, logs or the environment of other processes.
# Source this file, then: value="$(club66_secret NAME)"
#
# On Google Cloud it reads Secret Manager through the VM's service account (metadata server),
# so it needs no gcloud install. Set CLUB66_SECRETS_DIR to read NAME from a file instead
# (local testing, or a non-GCP host such as the Mac Pro).

club66_secret() {
  local name="$1"
  if [ -n "${CLUB66_SECRETS_DIR:-}" ]; then
    tr -d '\n' < "${CLUB66_SECRETS_DIR}/${name}"
    return
  fi
  local md="http://metadata.google.internal/computeMetadata/v1"
  local token project
  token="$(curl -sf -H 'Metadata-Flavor: Google' "$md/instance/service-accounts/default/token" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
  project="$(curl -sf -H 'Metadata-Flavor: Google' "$md/project/project-id")"
  curl -sf -H "Authorization: Bearer ${token}" \
    "https://secretmanager.googleapis.com/v1/projects/${project}/secrets/${name}/versions/latest:access" \
    | python3 -c 'import base64,json,sys; sys.stdout.write(base64.b64decode(json.load(sys.stdin)["payload"]["data"]).decode())'
}
