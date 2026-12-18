#!/usr/bin/env bash
set -euo pipefail
[[ $(id -u) == 0 && $(hostname -s) == libraflow-dev ]]
if ! command -v prometheus-node-exporter >/dev/null; then
  systemctl mask prometheus-node-exporter.service
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends prometheus-node-exporter
fi
if systemctl is-active --quiet prometheus-node-exporter.service; then
  echo "Existing Node Exporter is active. Verify its loopback binding first." >&2
  exit 1
fi
cat >/etc/systemd/system/libraflow-monitoring-node-exporter.service <<'EOF'
[Unit]
Description=LibraFlow DEV Node Exporter on loopback
After=network-online.target

[Service]
ExecStart=/usr/bin/prometheus-node-exporter --web.listen-address=127.0.0.1:9100
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
MemoryMax=80M
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now libraflow-monitoring-node-exporter.service
systemctl is-active libraflow-monitoring-node-exporter.service
