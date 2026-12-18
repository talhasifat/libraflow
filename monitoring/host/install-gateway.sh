#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ $(id -u) == 0 ]]
mode=${1:?dev or prod}
case "$mode" in
  dev) [[ $(hostname -s) == libraflow-dev ]]; listen=${2:-192.168.56.57}; allow=${3:-192.168.56.1/32} ;;
  prod) [[ $(cat /var/lib/cloud/data/instance-id) == "${2:?authorized instance id}" ]]; listen=127.0.0.1; allow=127.0.0.1/32 ;;
  *) exit 2 ;;
esac
install -d -m 0750 /etc/libraflow-monitoring
install -d -m 0755 /usr/local/lib/libraflow-monitoring
install -m 0644 gateway.py /usr/local/lib/libraflow-monitoring/gateway.py
/usr/local/bin/k3s kubectl -n "libraflow-$mode" get svc -o json | python3 -c '
import json,sys
from pathlib import Path
mode,listen,allow=sys.argv[1:]
services={s["metadata"]["name"].removeprefix("libraflow-"): [s["spec"]["clusterIP"],next(p["port"] for p in s["spec"]["ports"] if p["name"]=="http")] for s in json.load(sys.stdin)["items"] if any(p.get("name")=="http" for p in s["spec"]["ports"])}
sys.path.insert(0,"/usr/local/lib/libraflow-monitoring")
from gateway import configure
config=dict(mode=mode,listen=listen,allow=allow,services=services)
configure(config)
temp=Path("/etc/libraflow-monitoring/gateway.next")
temp.write_text(json.dumps(config))
temp.chmod(0o644)
temp.replace("/etc/libraflow-monitoring/gateway.json")
' "$mode" "$listen" "$allow"
install -m 0644 libraflow-monitoring-gateway.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable libraflow-monitoring-gateway.service
systemctl restart libraflow-monitoring-gateway.service
systemctl is-active libraflow-monitoring-gateway.service
