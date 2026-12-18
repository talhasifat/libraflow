#!/usr/bin/env bash
set -euo pipefail
[[ $(id -u) == 0 && $(hostname -s) == libraflow-dev ]]

config=/etc/systemd/journald.conf.d/70-libraflow-retention.conf
install -d -m 0755 /etc/systemd/journald.conf.d
settings=$'[Journal]\nMaxRetentionSec=7day'
if [[ ! -f $config || $(cat "$config") != "$settings" ]]; then
  printf '%s\n' "$settings" | install -m 0644 /dev/stdin "$config"
  systemctl restart systemd-journald.service
fi
systemctl is-active systemd-journald.service
systemd-analyze cat-config systemd/journald.conf | grep '^MaxRetentionSec=' | tail -n 1
