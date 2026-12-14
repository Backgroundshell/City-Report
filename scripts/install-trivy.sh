#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  echo 'Usage: bash scripts/install-trivy.sh OUTPUT_DIRECTORY (Linux x86_64)' >&2
  exit 2
fi
version=0.77.0
checksum=c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6
mkdir -p "$1"
temporary=$(mktemp -d "$1/.trivy-install.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT
archive="$temporary/trivy.tar.gz"
curl --fail --location --silent --show-error --retry 3 --connect-timeout 20 --max-time 180 --proto '=https' \
  "https://github.com/aquasecurity/trivy/releases/download/v${version}/trivy_${version}_Linux-64bit.tar.gz" \
  --output "$archive"
printf '%s  %s\n' "$checksum" "$archive" | sha256sum --check
tar -xzf "$archive" -C "$temporary" trivy
install -m 755 "$temporary/trivy" "$1/trivy"
