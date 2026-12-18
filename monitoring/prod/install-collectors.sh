#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ $(id -u) == 0 && $(cat /var/lib/cloud/data/instance-id) == "${1:?approved instance id}" ]]
[[ -x /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl ]]
[[ -x /opt/fluent-bit/bin/fluent-bit ]]
[[ -d /var/log/containers ]]
install -d -m 0750 /etc/libraflow-monitoring /var/lib/libraflow-fluent-bit
install -m 0644 cloudwatch-agent.json parsers.conf log-fields.lua /etc/libraflow-monitoring/
python3 -B render-fluent-bit.py >/etc/libraflow-monitoring/fluent-bit.conf
/opt/fluent-bit/bin/fluent-bit --dry-run -c /etc/libraflow-monitoring/fluent-bit.conf
install -m 0644 libraflow-monitoring-logs.service /etc/systemd/system/
systemctl daemon-reload
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:/etc/libraflow-monitoring/cloudwatch-agent.json
systemctl enable libraflow-monitoring-logs.service
systemctl restart libraflow-monitoring-logs.service
systemctl is-active amazon-cloudwatch-agent.service libraflow-monitoring-logs.service
