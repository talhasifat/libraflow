#!/usr/bin/env bash
set -euo pipefail
[[ $(hostname -s) == libraflow-dev ]] || { echo 'Expected operational DEV host libraflow-dev.' >&2; exit 1; }
[[ $EUID == 0 ]] || { echo 'Run as root on the DEV Jenkins host.' >&2; exit 1; }
src=$(cd "$(dirname "$0")" && pwd)
[[ $(dpkg-query -W -f='${Version}' jenkins) == 2.580.3 ]]
home=/var/lib/jenkins
config=/etc/libraflow/ci
secrets=/etc/libraflow/jenkins-secrets
umask 077
install -d -m 0700 "$secrets"
if [[ ! -s $secrets/CI_ADMIN_PASSWORD ]]; then
  openssl rand -hex 32 > "$secrets/CI_ADMIN_PASSWORD"
fi
install -d -m 0755 "$config" "$config/casc" /etc/systemd/system/jenkins.service.d
install -d -o jenkins -g jenkins -m 0755 "$home/plugins"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
while read -r spec digest; do
  id=${spec%%:*}
  version=${spec#*:}
  dst="$home/plugins/$id.jpi"
  if [[ -f $dst ]] && echo "$digest  $dst" | sha256sum --check --status; then continue; fi
  curl --fail --silent --show-error --location --retry 2 -o "$stage/$id.jpi" \
    "https://updates.jenkins.io/download/plugins/$id/$version/$id.hpi"
  echo "$digest  $stage/$id.jpi" | sha256sum --check --status
done < "$src/plugins.txt"
for file in "$stage"/*.jpi; do
  [[ -e $file ]] || break
  install -m 0644 -o jenkins -g jenkins "$file" "$home/plugins/${file##*/}"
done
install -m 0644 "$src/casc/jenkins.yaml" "$config/casc/jenkins.yaml"
install -m 0644 "$src/jobs/libraflow.groovy" "$config/libraflow.groovy"
install -m 0644 "$src/poll_main.py" "$src/github-known-hosts" "$config/"
install -m 0644 "$src/libraflow-main-poll.service" "$src/libraflow-main-poll.timer" /etc/systemd/system/
drop="$stage/ci.conf"
cat > "$drop" <<'UNIT'
[Service]
Environment=CASC_JENKINS_CONFIG=/etc/libraflow/ci/casc
Environment=SECRETS=/run/credentials/jenkins.service
LoadCredential=CI_ADMIN_PASSWORD:/etc/libraflow/jenkins-secrets/CI_ADMIN_PASSWORD
UNIT
if [[ -e "$secrets/ECR_AWS_CREDENTIALS" ]]; then
  keyfile="$secrets/ECR_AWS_CREDENTIALS"
  [[ -f "$keyfile" && ! -L "$keyfile" && -s "$keyfile" ]]
  [[ $(stat -c '%u:%a' "$keyfile") == 0:600 ]]
  install -m 0644 "$src/ecr-aws-config" "$config/aws-config"
  echo 'LoadCredential=ECR_AWS_CREDENTIALS:/etc/libraflow/jenkins-secrets/ECR_AWS_CREDENTIALS' >> "$drop"
elif [[ -e "$config/publish-ecr" ]]; then
  echo 'Publishing is enabled but the dedicated CI AWS credential is missing.' >&2
  exit 1
fi
if [[ ! -e $secrets/GITHUB_DEPLOY_KEY ]]; then
  ssh-keygen -q -t ed25519 -N "" -C libraflow-dev-jenkins-read -f "$secrets/GITHUB_DEPLOY_KEY"
fi
install -d -o jenkins -g jenkins -m 0700 "$home/.ssh"
hostkey=$(cat "$src/github-known-hosts")
touch "$home/.ssh/known_hosts"
grep -qxF "$hostkey" "$home/.ssh/known_hosts" || printf '%s\n' "$hostkey" >> "$home/.ssh/known_hosts"
chown jenkins:jenkins "$home/.ssh/known_hosts"
chmod 0600 "$home/.ssh/known_hosts"
if [[ -s $secrets/GITHUB_DEPLOY_KEY ]]; then
  install -m 0644 "$src/github.yaml.example" "$config/casc/github.yaml"
  echo 'LoadCredential=GITHUB_DEPLOY_KEY:/etc/libraflow/jenkins-secrets/GITHUB_DEPLOY_KEY' >> "$drop"
elif [[ -e $config/casc/github.yaml || -e $config/poll-main ]]; then
  echo 'Configured GitHub credential is missing.' >&2; exit 1
fi
[[ ! -e $config/poll-main ]] || echo 'Environment=LIBRAFLOW_POLL_MAIN=true' >> "$drop"
install -m 0644 "$drop" /etc/systemd/system/jenkins.service.d/ci.conf
systemctl daemon-reload
systemctl restart jenkins
systemctl is-active --quiet jenkins
test -s "$home/jobs/libraflow-main-ci/config.xml"
if [[ -e $config/poll-main ]]; then
  systemctl start libraflow-main-poll.service
  systemctl enable --now libraflow-main-poll.timer
else
  systemctl disable --now libraflow-main-poll.timer
fi
echo 'Native Jenkins active and pipeline job present.'
