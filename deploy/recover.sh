#!/usr/bin/env bash
# Explicit invocation or optional boot unit; never retries the failed candidate.
set -euo pipefail
source_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
root="$(cd -- "${CITYREPORT_DEPLOY_ROOT:-$source_root}" && pwd)"
env_file="${1:-$root/.env.production}"
umask 077
exec 9>"$root/.deploy.lock"
if ! flock --nonblock 9; then echo 'Deployment/recovery already owns the server lock.' >&2; exit 1; fi
state=(python3 "$source_root/deploy/state.py" --root "$root")
info=''
if info="$("${state[@]}" recovery-info)"; then
  mapfile -t fields <<< "$info"
else
  code=$?
  if (( code == 3 )); then echo 'No interrupted deployment requires recovery.'; exit 0; fi
  echo 'Interrupted release cannot be recovered automatically; inspect the ledger and RECOVERY.md.' >&2
  "${state[@]}" finish rollback-blocked || true
  exit 1
fi
selected="${fields[0]}"; previous="${fields[1]}"; bundle="${fields[2]}"
trap 'result=$?; if (( result != 0 )); then "${state[@]}" finish rollback-failed || true; fi' EXIT
compose=(docker compose --project-name cityreport-production --env-file "$env_file" --file "$root/.release-manifests/$previous.yaml")
candidate=(docker compose --project-name cityreport-production --env-file "$env_file" --file "$bundle/compose.production.yaml")
export IMAGE_TAG="$previous"
if [[ ! -f "$env_file" || ! -f "$root/.release-manifests/$previous.yaml" ]]; then
  "${state[@]}" finish rollback-blocked; echo 'Previous manifest/environment is missing; manual recovery required.' >&2; exit 1
fi
"${compose[@]}" stop --timeout 30 backend
if ! "${compose[@]}" run --rm --no-deps --pull never -T --entrypoint python backend -B dev.py db-status >/dev/null; then
  "${state[@]}" finish rollback-blocked; echo 'Previous schema reader is incompatible; writers remain stopped.' >&2; exit 1
fi
if "${compose[@]}" up --detach --no-deps --no-build --pull never --wait --wait-timeout 180 frontend backend &&
   IMAGE_TAG="$selected" "${candidate[@]}" run --rm --no-deps --pull never -T --entrypoint python backend -B release_ops.py public-health; then
  printf '%s\n' "$previous" > "$root/.deployed-image-tag.new"
  mv "$root/.deployed-image-tag.new" "$root/.deployed-image-tag"
  "${state[@]}" finish interrupted-recovered
  printf '%s interrupted-recovered %s from %s\n' "$(date -u +%FT%TZ)" "$previous" "$selected" >> "$root/.deploy-audit.log"
  echo 'Interrupted deployment recovered to its compatible previous release. Candidate SHA remains quarantined.'
else
  "${state[@]}" finish rollback-failed
  echo 'Interrupted deployment recovery failed; preserve every volume and backup for operator review.' >&2
  exit 1
fi
