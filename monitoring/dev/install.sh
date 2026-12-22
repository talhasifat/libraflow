#!/usr/bin/env bash
# First installation on a clean DEV guest only.
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ $EUID == 0 && $(hostname -s) == libraflow-dev && ${1:-} == --install-dev-logs ]] || exit 2
[[ -d /var/log/containers && -d /var/log/pods ]]
docker compose -f compose.yaml config --quiet
for container in libraflow-dev-loan-loki libraflow-dev-loan-fluent-bit; do
  if docker container inspect "$container" >/dev/null 2>&1; then
    echo "Existing collector detected. Plan a separate migration." >&2
    exit 1
  fi
done
if [[ -n $(ss -H -ltn 'sport = :19108') ]]; then
  echo "Port 19108 already in use." >&2
  exit 1
fi
install -d -m 0750 -o 10001 -g 10001 /var/lib/libraflow-dev-loan-loki
install -d -m 0750 /var/lib/libraflow-dev-loan-fluent-bit
docker compose -f compose.yaml up -d
