#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin
cd -- "$(dirname -- "$0")"
instance=${1:?Provide the assigned PROD instance ID}
[[ $(id -u) == 0 && $instance =~ ^i-[0-9a-f]{17}$ && $(cat /var/lib/cloud/data/instance-id) == "$instance" ]]
command -v aws >/dev/null
systemctl is-active --quiet libraflow-monitoring-gateway.service
systemd-analyze calendar '*-*-* *:*:10' >/dev/null

# Check the live paths before changing systemd or emitting any metrics.
observation=$(python3 -IB readiness.py "$instance" --observe-only)
printf '%s\n' "$observation"
python3 -c '
import json, sys
r = json.load(sys.stdin)
k = r["kubernetes"]
if not (k["api_ready"] and r["ingress"]["success"] and all(s["success"] for s in r["services"].values())
        and all(w["ready"] for w in (k["deployments"] | k["stores"]).values())):
    sys.exit("Investigate unhealthy PROD observations before enabling the collector")
' <<< "$observation"

install -d -m 0750 /etc/libraflow-monitoring
install -d -m 0755 /usr/local/lib/libraflow-monitoring
install -m 0644 readiness.py /usr/local/lib/libraflow-monitoring/readiness.py
printf 'INSTANCE_ID=%s\n' "$instance" > /etc/libraflow-monitoring/readiness.env
chmod 0600 /etc/libraflow-monitoring/readiness.env
install -m 0644 libraflow-readiness.{service,timer} /etc/systemd/system/
systemd-analyze verify /etc/systemd/system/libraflow-readiness.{service,timer}
systemctl daemon-reload
systemctl start libraflow-readiness.service
systemctl enable --now libraflow-readiness.timer
systemctl is-active --quiet libraflow-readiness.timer
