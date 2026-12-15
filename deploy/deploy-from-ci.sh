#!/usr/bin/env bash
# GitHub runner: transfer only tested deployment files, then update the existing stack.
set -euo pipefail

for setting in RELEASE_SHA AWS_HOST AWS_USER AWS_DEPLOY_PATH AWS_SSH_PRIVATE_KEY AWS_SSH_KNOWN_HOSTS; do
  if [[ -z "${!setting:-}" ]]; then
    echo "Missing deployment setting: $setting" >&2
    exit 2
  fi
done
port="${AWS_SSH_PORT:-22}"
if [[ ! "$RELEASE_SHA" =~ ^[0-9a-f]{40}$ || ! "$AWS_HOST" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ||
      ! "$AWS_USER" =~ ^[a-z_][a-z0-9_-]*$ || ! "$port" =~ ^[0-9]{1,5}$ ]]; then
  echo 'Invalid release SHA, SSH host, user or port.' >&2
  exit 2
fi
if (( 10#$port < 1 || 10#$port > 65535 )); then
  echo 'SSH port must be between 1 and 65535.' >&2
  exit 2
fi
if [[ ! "$AWS_DEPLOY_PATH" =~ ^/[a-zA-Z0-9_.-]+(/[a-zA-Z0-9_.-]+)*$ ||
      "/${AWS_DEPLOY_PATH#/}/" == *'/../'* || "/${AWS_DEPLOY_PATH#/}/" == *'/./'* ]]; then
  echo 'Deployment path must be an absolute directory without traversal or shell characters.' >&2
  exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
umask 077
temporary="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/cityreport-ssh.XXXXXX")"
trap 'rm -rf -- "$temporary"' EXIT
printf '%s\n' "${AWS_SSH_PRIVATE_KEY//$'\r'/}" > "$temporary/key"
printf '%s\n' "${AWS_SSH_KNOWN_HOSTS//$'\r'/}" > "$temporary/known_hosts"
ssh-keygen -y -P '' -f "$temporary/key" > /dev/null
lookup="$AWS_HOST"
if (( 10#$port != 22 )); then lookup="[$AWS_HOST]:$port"; fi
if ! ssh-keygen -F "$lookup" -f "$temporary/known_hosts" > /dev/null; then
  echo 'The pinned host-key secret has no entry for this SSH host and port.' >&2
  exit 2
fi
options=(-i "$temporary/key" -p "$port" -o BatchMode=yes -o IdentitiesOnly=yes
  -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$temporary/known_hosts"
  -o ConnectTimeout=15 -o ConnectionAttempts=1 -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
target="$AWS_USER@$AWS_HOST"
release="$AWS_DEPLOY_PATH/.releases/sha-$RELEASE_SHA"
tar -czf "$temporary/release.tar.gz" -C "$root" compose.production.yaml deploy/deploy.sh deploy/state.py deploy/recover.sh
# The server's existing secret file is checked before any directory is created.
ssh "${options[@]}" "$target" \
  "set -eu; test -d '$AWS_DEPLOY_PATH'; test -f '$AWS_DEPLOY_PATH/.env.production'; umask 077; mkdir -p '$release'; tar -xzf - -C '$release'" \
  < "$temporary/release.tar.gz"
ssh "${options[@]}" "$target" \
  "sudo -n env CITYREPORT_DEPLOY_ROOT='$AWS_DEPLOY_PATH' CITYREPORT_REQUIRE_EXISTING=1 bash '$release/deploy/deploy.sh' 'sha-$RELEASE_SHA' '$AWS_DEPLOY_PATH/.env.production'" \
  < /dev/null
echo "Deployed sha-$RELEASE_SHA to AWS; the database volume was preserved."
