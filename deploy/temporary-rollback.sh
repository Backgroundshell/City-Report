#!/usr/bin/env bash
set -euo pipefail
root=/home/ubuntu/cityreport
tag=sha-a0f4d508e941c6dbac9843341b11c3225f152797
cd "$root"
exec 9>.deploy.lock
flock -w 20 9
[[ $(cat .deployed-image-tag) == "$tag" ]]
for service in backend frontend database; do
    id="cityreport-production-$service-1"
    [[ $(docker inspect --format '{{.State.Health.Status}}' "$id") == healthy ]]
    if [[ $service != database ]]; then
        [[ $(docker inspect --format '{{.Config.Image}}' "$id") == *":$tag" ]]
    fi
done
# This path was allocated by the immediately preceding rollback workflow.
scratch=/tmp/tmp.iOHnYjXBYG
if [[ -d "$scratch/source" && ! -L "$scratch" && ! -L "$scratch/source" ]]; then
    rm -rf -- "$scratch/source"
    rmdir -- "$scratch"
fi
docker exec -i cityreport-production-backend-1 python -B - <<'PY'
import http.cookiejar
import json
import os
import urllib.error
import urllib.request
import app
base = "https://cityreport.duckdns.org"
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
def request(path, data=None):
    req = urllib.request.Request(base + path, data=None if data is None else json.dumps(data).encode(),
        headers={"Content-Type": "application/json", "Origin": base} if data is not None else {})
    with client.open(req, timeout=12) as res:
        return res.status, json.load(res)
for email, key in (("jan@cityreport.local", "CITYREPORT_RESIDENT_PASSWORD"),
                   ("anna@cityreport.local", "CITYREPORT_ADMIN_PASSWORD")):
    password = os.environ.get(key)
    rows = app.rows("SELECT password_hash FROM users WHERE email = ?", (email,))
    if password and rows and rows[0]["password_hash"] and app.verify_password(password, rows[0]["password_hash"]):
        break
else:
    raise SystemExit("Configured seed credentials no longer match existing accounts. Positive login requires an existing test credential.")
status, _ = request("/api/login", {"email": email, "password": password})
assert status == 200 and any(cookie.secure for cookie in jar)
try:
    status, data = request("/api/overview")
    assert status == 200 and data["user"]["email"] == email
finally:
    assert request("/api/logout", {})[0] == 200
try:
    request("/api/overview")
except urllib.error.HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError("Session remained active after logout")
print("Verified public HTTPS sign-in, secure session, database-backed overview and logout.")
PY

