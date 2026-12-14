#!/usr/bin/env bash
# Run on the Docker host. Pull and start one tested, commit-tagged release.
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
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
docker compose version >/dev/null
export IMAGE_TAG="$tag"
compose=(docker compose --project-name cityreport-production
  --env-file "$env_file" --file "$root/compose.production.yaml")
"${compose[@]}" config --quiet
"${compose[@]}" pull

# Back up an existing database before restarting the application.
database_id="$("${compose[@]}" ps --all --quiet database)"
if [[ -n "$database_id" ]]; then
  if [[ "$(docker inspect --format '{{.State.Running}}' "$database_id")" != true ]]; then
    echo "The existing database is stopped. Start it and make a verified backup before deploying." >&2
    exit 1
  fi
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
elif [[ -f "$root/.deployed-image-tag" ]]; then
  echo "A previous release is recorded but its database container is missing. Verify the existing volume and make a backup before deploying." >&2
  exit 1
fi

"${compose[@]}" up --detach --no-build --pull never --wait --wait-timeout 180
umask 077
printf '%s\n' "$tag" > "$root/.deployed-image-tag"
echo "Deployment is healthy."
"${compose[@]}" ps
