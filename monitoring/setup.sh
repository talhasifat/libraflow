#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
umask 077
mkdir -p .runtime/{targets,dashboard,canary,aws,alerting,smtp}
chmod 0755 .runtime/{targets,dashboard,alerting}
if [[ ! -s .runtime/grafana-admin-password ]]; then
  python3 -c 'import secrets; print(secrets.token_urlsafe(30))' > .runtime/grafana-admin-password
  chmod 0444 .runtime/grafana-admin-password
fi
python3 -B configure.py
"${MONITOR_DOCKER:-docker}" compose config --quiet
