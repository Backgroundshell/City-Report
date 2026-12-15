#!/usr/bin/env bash
set -euo pipefail
cp -a /snapshot/. /workspace/
cd /workspace
export DATABASE_URL= CITYREPORT_FRONTEND= GEMINI_API_KEY=
mkdir -p /artifacts/stages
exec > >(tee /artifacts/pipeline.log) 2>&1
stage() {
  local name="$1"; shift
  printf '\nSTAGE %s\n' "$name"
  "$@" 2>&1 | tee "/artifacts/stages/${name}.log"
}
stage environment bash -c 'cat /etc/os-release; python --version; node --version; docker version --format "{{.Server.Version}}"'
stage source-safeguards python scripts/check_source_tree.py
stage source-hook-syntax bash -n .githooks/pre-commit
stage python-dependencies python -m pip install -r requirements.txt
stage audit-install python -m pip install pip-audit==2.10.1
stage dependency-audit python -m pip_audit -r requirements.txt
stage python-tests python -m unittest discover -s tests -v
stage javascript bash -c "find static -name '*.js' -not -path 'static/vendor/*' -print0 | xargs -0 -n 1 node --check"
stage deployment-syntax bash -c 'for script in deploy/*.sh; do bash -n "$script"; done'
stage browser-install python -m pip install playwright==1.60.0
stage chromium-install python -m playwright install --with-deps chromium
export CITYREPORT_BROWSER_ARTIFACTS=/artifacts/browser-ci
stage browser-ci python tests/browser_checks.py
stage diagnostic-self-test python docker/ci/probe_diagnostics.py
for ((index=1; index<=BROWSER_RUNS; index++)); do
  export CITYREPORT_BROWSER_ARTIFACTS="/artifacts/browser-${index}"
  stage "browser-${index}" python tests/browser_checks.py
done
stage workflows actionlint .github/workflows/ci.yml .github/workflows/cd.yml
export COMPOSE_PROJECT_NAME=cityreport-ci COMPOSE_FILE=compose.yaml:compose.ci.yaml GEMINI_API_KEY=
cleanup() { docker compose logs --no-color --timestamps > /artifacts/docker-compose.log 2>&1; docker compose down --volumes --remove-orphans; }
trap cleanup EXIT
stage compose docker compose config --quiet
stage context python docker/verify_context.py
stage production-compose env IMAGE_TAG="sha-${VALIDATION_SHA}" POSTGRES_PASSWORD=ci-validation-database \
  CITYREPORT_ADMIN_PASSWORD='CI-validation-admin-123!' CITYREPORT_RESIDENT_PASSWORD='CI-validation-resident-123!' \
  docker compose -f compose.production.yaml config --quiet
stage images docker compose build --no-cache --pull
stage startup docker compose up --wait --wait-timeout 180
stage integration bash -c 'docker compose exec -T backend python - < docker/verify.py'
stage restore python docker/verify_restore.py
stage scanner-install bash scripts/install-trivy.sh /tmp/cityreport-tools
stage image-security python scripts/scan_images.py --trivy /tmp/cityreport-tools/trivy \
  --cache-dir /tmp/cityreport-trivy-cache --output-dir /artifacts/image-security \
  --image backend=cityreport-ci-backend:latest --image frontend=cityreport-ci-frontend:latest \
  --image database=cityreport-ci-database:latest
stage image-export docker image save --output /artifacts/docker-images.tar \
  cityreport-ci-frontend:latest cityreport-ci-backend:latest cityreport-ci-database:latest
stage release-policy python docker/ci/verify_release.py /artifacts/docker-images.tar "$VALIDATION_SHA"
cleanup
trap - EXIT
stage image-remove docker image rm cityreport-ci-frontend:latest cityreport-ci-backend:latest cityreport-ci-database:latest
stage image-import docker image load --input /artifacts/docker-images.tar
stage imported-images python docker/ci/verify_release.py /artifacts/docker-images.tar "$VALIDATION_SHA" --inspect
python -m pip freeze > /artifacts/installed-requirements.txt
printf 'PASS\n' > /artifacts/result.txt
