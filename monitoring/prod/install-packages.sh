#!/usr/bin/env bash
set -euo pipefail
[[ $(id -u) == 0 && $(cat /var/lib/cloud/data/instance-id) == "${1:?approved instance id}" ]]
source /etc/os-release
[[ $ID == ubuntu && $VERSION_CODENAME == noble && $(dpkg --print-architecture) == amd64 ]]

work=$(mktemp -d)
trap 'rm -f "$work"/{cw.asc,cw.gpg,fluent.asc,amazon-cloudwatch-agent.deb,amazon-cloudwatch-agent.deb.sig}; rmdir "$work"' EXIT
fetch() { curl -fsSL --retry 2 --max-time 120 "$1" -o "$2"; }
fingerprint() { gpg --batch --show-keys --with-colons "$1" | awk -F: '$1 == "fpr" && !printed++ {print $10}'; }

if [[ ! -x /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl ]]; then
  agent=https://amazoncloudwatch-agent-us-east-2.s3.us-east-2.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb
  fetch https://amazoncloudwatch-agent.s3.amazonaws.com/assets/amazon-cloudwatch-agent.gpg "$work/cw.asc"
  [[ $(fingerprint "$work/cw.asc") == 937616F3450B7D806CBD9725D58167303B789C72 ]]
  gpg --batch --dearmor --output "$work/cw.gpg" "$work/cw.asc"
  fetch "$agent" "$work/amazon-cloudwatch-agent.deb"
  fetch "$agent.sig" "$work/amazon-cloudwatch-agent.deb.sig"
  gpgv --keyring "$work/cw.gpg" "$work/amazon-cloudwatch-agent.deb.sig" "$work/amazon-cloudwatch-agent.deb"
  dpkg -i "$work/amazon-cloudwatch-agent.deb"
fi

if [[ ! -x /opt/fluent-bit/bin/fluent-bit ]]; then
  fetch https://packages.fluentbit.io/fluentbit.key "$work/fluent.asc"
  [[ $(fingerprint "$work/fluent.asc") == C3C0A28534B9293EAF51FABD9F9DDC083888C1CD ]]
  install -d -m 0755 /etc/apt/keyrings
  install -m 0644 "$work/fluent.asc" /etc/apt/keyrings/libraflow-fluent-bit.asc
  source_list=/etc/apt/sources.list.d/libraflow-fluent-bit.list
  printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/libraflow-fluent-bit.asc] https://packages.fluentbit.io/ubuntu/noble noble main' > "$source_list"
  apt-get update -o "Dir::Etc::sourcelist=$source_list" -o 'Dir::Etc::sourceparts=-' -o APT::Get::List-Cleanup=0
  systemctl mask fluent-bit.service
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends fluent-bit
fi
dpkg-query -W amazon-cloudwatch-agent fluent-bit
