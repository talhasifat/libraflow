#!/usr/bin/env bash
set -euo pipefail
umask 022

readonly k3s_version='v1.35.10+k3s1'
readonly helm_version='v3.22.1'
readonly ecr_provider_version='v1.31.0'
readonly ecr_provider_sha256='93cb405e50ac98fe1bd18757a1900794c14111705bd996f19728791aca9b5590'
readonly plugin_dir=/usr/local/libexec/libraflow

exec 9>/run/libraflow-bootstrap.lock
flock 9

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

download() {
  curl --fail --silent --show-error --location --retry 5 --connect-timeout 15 \
    --max-time 240 --proto '=https' --proto-redir '=https' --output "$2" "$1"
}

verify_sha256() {
  local digest
  read -r digest _ < "$2" || [[ -n $digest ]]
  printf '%s  %s\n' "$digest" "$1" | sha256sum --check --strict
}

if systemctl cat amazon-ssm-agent.service >/dev/null 2>&1; then
  systemctl enable --now amazon-ssm-agent.service
else
  if ! snap list amazon-ssm-agent >/dev/null 2>&1; then
    snap install amazon-ssm-agent --classic
  fi
  snap start --enable amazon-ssm-agent
fi

provider_name=ecr-credential-provider-linux-amd64
provider_url="https://artifacts.k8s.io/binaries/cloud-provider-aws/${ecr_provider_version}/linux/amd64/${provider_name}"
install -d -m 0755 "$plugin_dir"
download "$provider_url" "$work/$provider_name"
printf '%s  %s\n' "$ecr_provider_sha256" "$work/$provider_name" | sha256sum --check --strict
install -m 0755 "$work/$provider_name" "$plugin_dir/ecr-credential-provider"

if ! command -v helm >/dev/null || [[ $(helm version --template='{{.Version}}') != "$helm_version" ]]; then
  archive="helm-${helm_version}-linux-amd64.tar.gz"
  download "https://get.helm.sh/$archive" "$work/$archive"
  download "https://get.helm.sh/$archive.sha256sum" "$work/helm.sha256"
  verify_sha256 "$work/$archive" "$work/helm.sha256"
  tar -xzf "$work/$archive" -C "$work" linux-amd64/helm
  install -m 0755 "$work/linux-amd64/helm" /usr/local/bin/helm
fi

if ! command -v k3s >/dev/null || [[ $(k3s --version | sed -n '1p') != "k3s version $k3s_version "* ]]; then
  download "https://raw.githubusercontent.com/k3s-io/k3s/${k3s_version//+/%2B}/install.sh" "$work/install-k3s.sh"
  INSTALL_K3S_VERSION="$k3s_version" INSTALL_K3S_EXEC=server sh "$work/install-k3s.sh"
fi

systemctl enable --now k3s.service
timeout 300 bash -c 'until k3s kubectl get --raw=/readyz >/dev/null 2>&1; do sleep 5; done'
k3s kubectl wait --for=condition=Ready nodes --all --timeout=180s
k3s kubectl apply -f /etc/libraflow/platform.yaml
install -d -m 0755 /var/lib/libraflow
touch /var/lib/libraflow/bootstrap-ready
