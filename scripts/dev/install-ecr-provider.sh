#!/bin/bash
# Prepare only. Restart and rollback are managed by the maintenance operator.
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/sbin:/usr/bin:/bin
[[ $EUID = 0 && $(hostname -s) = libraflow-dev && $(uname -m) = x86_64 ]]
ip -4 -o addr | grep -q '192.168.56.57/'
src=$(cd "$(dirname "$0")" && pwd)
exec 9>/run/lock/libraflow-dev-provider.lock
flock -n 9
key=/etc/libraflow/dev-ecr/credentials
[[ $(stat -c '%u:%g:%a:%h' "$key") = 0:0:600:1 && -f $key && ! -L $key ]]
[[ $(stat -c '%u:%g:%a' "$(dirname "$key")") = 0:0:700 ]]
caller=$(env -i PATH="$PATH" HOME=/root AWS_REGION=us-east-2 AWS_CONFIG_FILE=/dev/null \
  AWS_SHARED_CREDENTIALS_FILE="$key" AWS_EC2_METADATA_DISABLED=true \
  aws sts get-caller-identity --query Arn --output text)
[[ $caller = arn:aws:iam::072262450408:user/trainee-30260-libraflow-dev-ecr-pull ]]
work=$(mktemp -d /run/libraflow-provider.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
binary=/usr/local/libexec/libraflow/ecr-credential-provider
config=/etc/rancher/k3s/ecr-credential-provider.yaml
drop=/etc/rancher/k3s/config.yaml.d/90-libraflow-ecr.yaml
helper=/usr/local/sbin/libraflow-dev-readiness
rule=/etc/sudoers.d/92-libraflow-dev-readiness
hash=93cb405e50ac98fe1bd18757a1900794c14111705bd996f19728791aca9b5590
if [[ -f $binary && ! -L $binary ]]; then
  cp "$binary" "$work/plugin"
else
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --max-time 120 --retry 2 -o "$work/plugin" \
    https://artifacts.k8s.io/binaries/cloud-provider-aws/v1.31.0/linux/amd64/ecr-credential-provider-linux-amd64
fi
printf '%s  %s\n' "$hash" "$work/plugin" | sha256sum --check --strict
for item in ecr-credential-provider.yaml 90-libraflow-ecr.yaml libraflow-dev-readiness.py; do
  tr -d '\r' < "$src/$item" > "$work/$item"
done
printf '%s  %s\n' '2611c3e96ef26f220157a1f78e3ec78a41e7ce3a46c93a98fab941090ca6a9b6' "$work/ecr-credential-provider.yaml" \
  'd648be1e9dfc639ffd03dcc0345005c432bee18e2135f99e474ea35373e9bbd4' "$work/90-libraflow-ecr.yaml" | sha256sum --check --strict
printf '%s\n' 'jenkins ALL=(root) NOPASSWD: /usr/local/sbin/libraflow-dev-readiness ""' > "$work/rule"
visudo -cf "$work/rule"
python3 -I -m py_compile "$work/libraflow-dev-readiness.py"
# Never replace an unrelated file or relax permissions on existing paths.
for dir in /usr/local/libexec /usr/local/libexec/libraflow /etc/rancher/k3s/config.yaml.d; do
  [[ ! -L $dir ]]
  if [[ ! -e $dir ]]; then install -d -m 0755 "$dir"; fi
  [[ -d $dir && $(stat -c '%u' "$dir") = 0 && -z $(find "$dir" -maxdepth 0 -perm /022 -print) ]]
done
place() {
  local item=$1 dst=$2 mode=$3
  [[ ! -L $dst ]]
  if [[ -e $dst ]]; then
    [[ -f $dst && $(stat -c '%u:%g:%a:%h' "$dst") = "0:0:$mode:1" ]]
    cmp -s "$work/$item" "$dst" || { echo "Existing file differs: $dst" >&2; exit 1; }
  elif [[ $phase = install ]]; then
    install -o root -g root -m "$mode" "$work/$item" "$dst"
  fi
}
for phase in check install; do
  place plugin "$binary" 755
  place ecr-credential-provider.yaml "$config" 600
  place libraflow-dev-readiness.py "$helper" 755
  place rule "$rule" 440
  place 90-libraflow-ecr.yaml "$drop" 600
done
visudo -c >/dev/null
echo 'Verified DEV provider files. Activation requires a controlled K3s restart on first installation.'
