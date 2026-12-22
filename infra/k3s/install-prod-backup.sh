#!/usr/bin/env bash
set -euo pipefail

if [[ $(id -u) != 0 || $(cat /var/lib/cloud/data/instance-id) != i-0f1a37f32f9de0575 ]]; then
  echo 'Run as root on the assigned LibraFlow PROD instance.' >&2
  exit 1
fi

units=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
collector="$units/../../scripts/prod-backup.py"
service="$units/libraflow-backup.service"
timer="$units/libraflow-backup.timer"

systemd-analyze verify "$service" "$timer"
install -D -o root -g root -m 0700 "$collector" /usr/local/lib/libraflow/prod-backup.py
install -o root -g root -m 0644 "$service" "$timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable libraflow-backup.timer
systemctl restart libraflow-backup.timer
systemctl list-timers libraflow-backup.timer --all --no-pager
