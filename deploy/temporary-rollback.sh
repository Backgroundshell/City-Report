#!/usr/bin/env bash
set -euo pipefail
umask 077
payload=$1
root=/home/ubuntu/cityreport
tag=sha-a0f4d508e941c6dbac9843341b11c3225f152797
cd "$root"
test ! -L "$root" && test -f .env.production
exec 9>.deploy.lock
flock -w 25 9
mapfile -t state < <(python3 - <<'PY'
import json
from pathlib import Path
p = Path(".deploy-state.json")
s = json.loads(p.read_text()) if p.is_file() else {}
for key in ("outcome", "stage", "previous"):
    print(s.get(key) or "-")
PY
)
test "${#state[@]}" -eq 3
printf 'Deployment ledger outcome %s, stage %s\n' "${state[0]}" "${state[1]}"
if [[ ${state[0]} == running ]]; then
    case "${state[1]}" in selected|pulled|backing-up|backed-up) ;; *) echo 'Interrupted release may have started migrations.'; exit 1 ;; esac
fi
project=cityreport-production
container() {
    docker ps -aq --filter "label=com.docker.compose.project=$project" --filter "label=com.docker.compose.service=$1"
}
database=$(container database)
old_backend=$(container backend)
old_frontend=$(container frontend)
for id in "$database" "$old_backend" "$old_frontend"; do [[ $id =~ ^[0-9a-f]{12,64}$ ]]; done
docker start "$database" >/dev/null
sql() { docker exec -i "$database" psql -XAt -v ON_ERROR_STOP=1 -U cityreport -d cityreport "$@"; }
for attempt in {1..15}; do
    if docker exec "$database" pg_isready -q -U cityreport -d cityreport; then break; fi
    sleep 2
done
read -r previous < .deployed-image-tag
[[ $previous =~ ^sha-[0-9a-f]{40}$ ]]
if [[ ${state[0]} == running && ${state[2]} != "$previous" ]]; then echo 'Interrupted state disagrees with active release marker.'; exit 1; fi
for id in "$old_backend" "$old_frontend"; do
    [[ $(docker inspect --format '{{.Config.Image}}' "$id") == *":$previous" ]]
done
if [[ $(sql -c "select to_regclass('public.schema_migrations') is null") != t ]]; then
    echo 'A migration ledger exists. The legacy application requires additional compatibility validation.'
    exit 1
fi
# Restore the known previous writer after an interrupted pre-replacement backup.
docker start "$old_backend" "$old_frontend" >/dev/null
if [[ ${state[0]} == running ]]; then
    python3 "$payload/state.py" --root "$root" finish interrupted-recovered
fi
mkdir -m 700 "$payload/source"
tar -xf "$payload/source.tar" -C "$payload/source"
source=$payload/source
export IMAGE_TAG=$tag
compose=(docker compose --project-name "$project" --env-file "$root/.env.production" -f "$source/compose.production.yaml")
mapfile -t images < <("${compose[@]}" config --images)
test "${#images[@]}" -eq 3
for service in backend frontend; do
    image=''
    for candidate in "${images[@]}"; do
        if [[ $candidate == *"-$service:$tag" ]]; then image=$candidate; fi
    done
    test -n "$image"
    if ! docker image inspect "$image" >/dev/null 2>&1 && ! timeout 50 docker pull "$image"; then
        docker build --label "org.opencontainers.image.revision=${tag#sha-}" -f "$source/Dockerfile.$service" -t "$image" "$source"
    fi
done
# Read access through the exact backend image and the live PostgreSQL driver.
"${compose[@]}" run --rm --no-deps --pull never -T -e 'PGOPTIONS=-c default_transaction_read_only=on' --entrypoint python backend -B - <<'PY'
import app
from contextlib import closing
required = {"users": {"password_hash"}, "city_messages": {"department"},
            "reports": {"description_source", "priority", "priority_source", "priority_reason", "priority_version"}}
with closing(app.db()) as connection:
    for table, columns in required.items():
        assert columns <= {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}, table
    assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
    assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] >= 0
    assert connection.execute("SELECT COUNT(*) FROM priority_proposals").fetchone()[0] >= 0
app.overview({"id": 0, "role": "Administrator"})
print("Exact backend successfully read the live schema in read-only transactions.")
PY
mkdir -p -m 700 backups .release-manifests
backup=$(mktemp "$root/backups/temporary-rollback-XXXXXXXX.dump")
if ! timeout 90 docker exec "$database" pg_dump -U cityreport -d cityreport -Fc > "$backup" ||
   ! test -s "$backup" || ! docker exec -i "$database" pg_restore --list < "$backup" > /dev/null; then
    echo 'Database backup did not verify; existing release is running.'
    exit 1
fi
# Keep the existing PostgreSQL container and attachment volume outside the replacement.
restore_manifest="$root/.release-manifests/$previous.yaml"
test -f "$restore_manifest" || cp "$source/compose.production.yaml" "$restore_manifest"
rollback() {
    result=$?
    if (( result != 0 )); then
        IMAGE_TAG="$previous" docker compose --project-name "$project" --env-file "$root/.env.production" -f "$restore_manifest" up -d --no-deps --no-build --pull never --wait --wait-timeout 90 backend frontend || true
    fi
}
trap rollback EXIT
"${compose[@]}" up -d --no-deps --no-build --pull never --wait --wait-timeout 120 backend frontend
test "$(container database)" = "$database"
docker exec "$database" pg_isready -q -U cityreport -d cityreport
base=https://cityreport.duckdns.org
curl -fsS --retry 8 --retry-all-errors --retry-delay 2 --max-time 8 "$base/health" -o /dev/null
curl -fsS --max-time 10 "$base/login" -o /dev/null
code=$(curl -sS --max-time 10 -o /dev/null -w '%{http_code}' "$base/api/overview")
test "$code" = 401
cp "$source/compose.production.yaml" ".release-manifests/$tag.yaml"
printf '%s\n' "$tag" > .deployed-image-tag.rollback
mv .deployed-image-tag.rollback .deployed-image-tag
trap - EXIT
printf '%s temporary-rollback-healthy %s from %s\n' "$(date -u +%FT%TZ)" "$tag" "$previous" >> .deploy-audit.log
"${compose[@]}" ps

