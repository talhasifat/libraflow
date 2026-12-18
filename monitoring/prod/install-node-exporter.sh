#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ $(id -u) == 0 && $(cat /var/lib/cloud/data/instance-id) == "${1:?approved instance id}" ]]
source /etc/os-release
[[ $ID == ubuntu && $VERSION_CODENAME == noble && $(dpkg --print-architecture) == amd64 ]]

if systemctl is-active --quiet prometheus-node-exporter.service; then
  echo 'An unmanaged Node Exporter is active. Check its listener before continuing.' >&2
  exit 1
fi
# Prevent the package service from opening its default wildcard listener.
systemctl mask prometheus-node-exporter.service
if ! dpkg-query -W -f='${Status}\n' prometheus-node-exporter 2>/dev/null | grep -qx 'install ok installed'; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends prometheus-node-exporter
fi

unit=libraflow-monitoring-node-exporter.service
systemd-analyze verify "$PWD/$unit"
install -m 0644 "$unit" /etc/systemd/system/
systemctl daemon-reload
systemctl enable "$unit"
systemctl reset-failed "$unit"
systemctl restart "$unit"
curl --fail --silent --show-error --retry 3 --retry-connrefused --max-time 5 \
  http://127.0.0.1:9100/metrics -o /dev/null
systemctl is-active "$unit"
