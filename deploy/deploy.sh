#!/usr/bin/env bash
# Run on the Docker host. Pull and start one tested, commit-tagged release.
set -euo pipefail

source_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
root="$(cd -- "${CITYREPORT_DEPLOY_ROOT:-$source_root}" && pwd)"
tag="${1:-}"
env_file="${2:-$root/.env.production}"

if [[ ! "$tag" =~ ^sha-[0-9a-f]{40}$ ]]; then
  echo "Usage: bash deploy/deploy.sh sha-<full-commit-SHA> [environment-file]" >&2
  exit 2
fi
if [[ ! -f "$env_file" ]]; then
  echo "The deployment environment file is missing." >&2
  exit 2
fi
command -v docker >/dev/null
command -v flock >/dev/null
command -v python3 >/dev/null
umask 077
exec 9>"$root/.deploy.lock"
if ! flock --nonblock 9; then
  echo "Another deployment is already running on this server." >&2
  exit 1
fi
previous=''
if [[ -f "$root/.deployed-image-tag" ]]; then
  read -r previous < "$root/.deployed-image-tag"
  if [[ ! "$previous" =~ ^sha-[0-9a-f]{40}$ ]]; then echo 'Invalid previous release marker.' >&2; exit 1; fi
fi
state=(python3 "$source_root/deploy/state.py" --root "$root")
retry=()
if [[ "${CITYREPORT_DEPLOY_RETRY:-0}" == 1 ]]; then retry=(--retry); fi
"${state[@]}" begin --sha "$tag" --previous "$previous" --bundle "$source_root" "${retry[@]}"
restart_backend=''
replacement_started=0
finish_deployment() {
  local result=$?
  if [[ -n "$restart_backend" && "$replacement_started" == 0 ]]; then
    docker start "$restart_backend" >/dev/null || echo 'Previous backend restart failed; operator recovery is required.' >&2
  fi
  if (( result != 0 )); then "${state[@]}" finish failed || true; fi
}
trap finish_deployment EXIT
docker compose version >/dev/null
export IMAGE_TAG="$tag"
compose=(docker compose --project-name cityreport-production
  --env-file "$env_file" --file "$source_root/compose.production.yaml")
"${compose[@]}" config --quiet
"${compose[@]}" pull
"${state[@]}" stage pulled
images="$("${compose[@]}" config --images)"
mapfile -t release_images <<< "$images"
if [[ "${#release_images[@]}" != 3 ]]; then
  echo 'Expected exactly three release images.' >&2; exit 1
fi
for image in "${release_images[@]}"; do
  if [[ "$image" != *":$tag" ]]; then echo 'Release image tag mismatch.' >&2; exit 1; fi
  docker image inspect "$image" >/dev/null
done
"${compose[@]}" run --rm --no-deps -T --entrypoint python backend -B release_ops.py validate-url
audit="$root/.deploy-audit.log"
printf '%s start %s\n' "$(date -u +%FT%TZ)" "$tag" >> "$audit"

# Stop writers before taking a coordinated database/files backup.
"${state[@]}" stage backing-up
database_id="$("${compose[@]}" ps --all --quiet database)"
if [[ -n "$database_id" ]]; then
  if [[ "$(docker inspect --format '{{.State.Running}}' "$database_id")" != true ]]; then
    echo "The existing database is stopped. Start it and make a verified backup before deploying." >&2
    exit 1
  fi
  backend_id="$("${compose[@]}" ps --all --quiet backend)"
  if [[ -n "$backend_id" && "$(docker inspect --format '{{.State.Running}}' "$backend_id")" == true ]]; then
    restart_backend="$backend_id"
    "${compose[@]}" stop --timeout 30 backend
  fi
  "${compose[@]}" run --rm --no-deps -T --entrypoint python backend -B attachment_store.py preflight --offline >/dev/null
  umask 077
  mkdir -p "$root/backups"
  backup="$root/backups/postgres-$(date -u +%Y%m%dT%H%M%SZ)-$RANDOM.dump"
  if ! "${compose[@]}" exec -T database pg_dump -U cityreport -d cityreport -Fc > "$backup"; then
    echo "Database backup failed. Deployment was stopped before replacing containers." >&2
    exit 1
  fi
  if [[ ! -s "$backup" ]] || ! "${compose[@]}" exec -T database pg_restore --list < "$backup" >/dev/null; then
    echo "Database backup validation failed. Deployment was stopped before replacing containers." >&2
    exit 1
  fi
  manifest="${backup%.dump}.attachments.json"
  files="${backup%.dump}.attachments.tar"
  "${compose[@]}" run --rm --no-deps -T --entrypoint python backend -B attachment_store.py manifest --offline > "$manifest"
  "${compose[@]}" run --rm --no-deps -T --entrypoint tar backend -C /var/lib/cityreport/attachments -cf - . > "$files"
  if [[ ! -s "$manifest" || ! -s "$files" ]] || ! "${compose[@]}" run --rm --no-deps -T --user 0:0 \
      --volume "$manifest:/backup/manifest.json:ro" --entrypoint python backend -B attachment_store.py \
      verify-archive --offline --manifest /backup/manifest.json < "$files"; then
    echo "Attachment backup validation failed. Deployment was stopped before replacing containers." >&2
    exit 1
  fi
  printf 'verified\n' > "${backup%.dump}.verified"
elif [[ -f "$root/.deployed-image-tag" || "${CITYREPORT_REQUIRE_EXISTING:-0}" == 1 ]]; then
  echo "A previous release is recorded but its database container is missing. Verify the existing volume and make a backup before deploying." >&2
  exit 1
fi
"${state[@]}" stage backed-up

replacement_started=1
"${state[@]}" stage replacing
if ! "${compose[@]}" up --detach --no-build --pull never --wait --wait-timeout 180 ||
   ! "${compose[@]}" run --rm --no-deps -T --entrypoint python backend -B release_ops.py public-health; then
  echo 'Release readiness failed. Checking whether application rollback is safe.' >&2
  printf '%s failed %s\n' "$(date -u +%FT%TZ)" "$tag" >> "$audit"
  # Freeze every writer before checking the previous reader against the live ledger.
  "${compose[@]}" stop --timeout 30 backend || true
  previous_manifest="$root/.release-manifests/$previous.yaml"
  rollback=(docker compose --project-name cityreport-production --env-file "$env_file"
    --file "$previous_manifest")
  previous_images=''
  if [[ -n "$previous" && -f "$previous_manifest" ]]; then
    previous_images="$(IMAGE_TAG="$previous" "${rollback[@]}" config --images)" || previous_images=''
  fi
  previous_available=1
  mapfile -t old_images <<< "$previous_images"
  if [[ "${#old_images[@]}" != 3 ]]; then previous_available=0; fi
  for image in "${old_images[@]}"; do
    if [[ "$image" != *":$previous" ]] || ! docker image inspect "$image" >/dev/null; then previous_available=0; fi
  done
  if [[ -z "$previous" || ! -f "$previous_manifest" ]] ||
     [[ "$previous_available" != 1 ]] ||
     ! IMAGE_TAG="$previous" "${rollback[@]}" run --rm --no-deps -T --entrypoint python backend -B dev.py db-status >/dev/null; then
    echo 'Automatic rollback is unsafe or unavailable. Writers remain stopped. Preserve all volumes and backups; follow RECOVERY.md using a compatible release.' >&2
    printf '%s rollback-blocked %s\n' "$(date -u +%FT%TZ)" "$tag" >> "$audit"
    "${state[@]}" finish rollback-blocked
    exit 1
  fi
  if IMAGE_TAG="$previous" "${rollback[@]}" up --detach --no-deps --no-build --pull never --wait --wait-timeout 180 frontend backend &&
     "${compose[@]}" run --rm --no-deps -T --entrypoint python backend -B release_ops.py public-health; then
    echo "Previous compatible application release restored: $previous. The attempted deployment failed." >&2
    printf '%s rollback-healthy %s\n' "$(date -u +%FT%TZ)" "$previous" >> "$audit"
    "${state[@]}" finish rolled-back
  else
    echo 'Rollback readiness failed. Operator recovery is required; preserve every volume and backup.' >&2
    printf '%s rollback-failed %s\n' "$(date -u +%FT%TZ)" "$previous" >> "$audit"
    "${state[@]}" finish rollback-failed
  fi
  exit 1
fi
"${state[@]}" stage public-health
umask 077
mkdir -p "$root/.release-manifests"
cp "$source_root/compose.production.yaml" "$root/.release-manifests/$tag.yaml.new"
mv "$root/.release-manifests/$tag.yaml.new" "$root/.release-manifests/$tag.yaml"
cp "$source_root/compose.production.yaml" "$root/.deployed-compose.yaml.new"
mv "$root/.deployed-compose.yaml.new" "$root/.deployed-compose.yaml"
printf '%s\n' "$images" > "$root/.deployed-images"
printf '%s\n' "$tag" > "$root/.deployed-image-tag.new"
mv "$root/.deployed-image-tag.new" "$root/.deployed-image-tag"
printf '%s healthy %s\n' "$(date -u +%FT%TZ)" "$tag" >> "$audit"
"${state[@]}" finish succeeded
trap - EXIT
"${state[@]}" prune || echo 'Retention maintenance requires operator review.' >&2
echo "Deployment is healthy."
"${compose[@]}" ps
