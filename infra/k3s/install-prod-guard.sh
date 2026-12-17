#!/usr/bin/env bash
# Run on the pinned node in a root-only staging directory with the reviewed files.
set -euo pipefail
umask 077
[[ $(id -u) == 0 && $(cat /var/lib/cloud/data/instance-id) == i-0f1a37f32f9de0575 ]]
[[ ${1:-} == rollback || $(stat -c '%u:%a' .) == 0:700 ]]
ns=libraflow-prod
user=libraflow-guard
base=/usr/local/lib/libraflow/prod-guard
sudo_file=/etc/sudoers.d/libraflow-guard
k() { k3s kubectl -n "$ns" "$@"; }
if [[ ${1:-} == rollback ]]; then
  [[ $PWD == "$base" && -f created ]]
  [[ ! -e /var/lib/libraflow/deployments/pending.json ]]
  [[ ! -f .ssh/authorized_keys ]] || mv .ssh/authorized_keys .ssh/revoked
  while read -r name uid; do
    current=$(k get "$name" --ignore-not-found -o jsonpath='{.metadata.uid}')
    [[ -z $current ]] && continue
    [[ $uid == "$current" ]] || exit 1
    k delete "$name" --wait=true
  done < <(tac created)
  [[ $(getent passwd "$user" | cut -d: -f6) == "$base" ]]
  [[ $(id -u "$user") == "$(cat guard.uid)" ]]
  ! pgrep -u "$user" >/dev/null || exit 1
  cmp "$sudo_file" guard.sudoers
  rm -- "$sudo_file"
  userdel "$user"
  cd /
  mv -T --no-clobber "$base" "$base.disabled-$(date -u +%Y%m%dT%H%M%SZ)"
  exit 0
fi
[[ ${1:-} == install && ! -e $base && ! -L $base && ! -e $sudo_file && ! -L $sudo_file ]]
if id "$user" >/dev/null 2>&1 || getent group "$user" >/dev/null; then exit 1; fi
/usr/sbin/sshd -t
policy=libraflow-prod-jenkins
objects=("serviceaccount/jenkins-deployer" "validatingadmissionpolicy/$policy" "validatingadmissionpolicybinding/$policy" "role/libraflow-helm" "rolebinding/libraflow-helm")
[[ -z $(k get "${objects[@]}" --ignore-not-found -o name) ]]
k create --dry-run=server --validate=strict -f prod-jenkins-rbac.yaml -o name
cat > guard-shell <<'SHELL'
#!/bin/sh
set -eu
[ "$#" = 2 ] && [ "$1" = -c ] && [ "$2" = guard-only ] && [ "${SSH_ORIGINAL_COMMAND:-}" = guard ] || exit 126
exec /usr/bin/sudo -n -- /usr/bin/python3 -IB /usr/local/lib/libraflow/prod-guard/prod_node.py
SHELL
cat > guard.sudoers <<'SUDO'
Defaults:libraflow-guard !use_pty,!log_input,!log_output
libraflow-guard ALL=(root) NOPASSWD: NOSETENV: /usr/bin/python3 -IB /usr/local/lib/libraflow/prod-guard/prod_node.py
SUDO
visudo -cf guard.sudoers
install -d -m 0755 "$base" "$base/.ssh"
install -m 0755 guard-shell "$base/guard-shell"
install -m 0600 guard.sudoers prod_node.py backup prod-jenkins-rbac.yaml access.sh "$base/"
cp -r chart "$base/"
useradd --system --no-create-home --user-group --home-dir "$base" --shell "$base/guard-shell" "$user"
id -u "$user" > "$base/guard.uid"
[[ $(passwd -S "$user" | awk '{print $2}') == L ]]
install -m 0440 guard.sudoers "$sudo_file"
visudo -cf "$sudo_file"
sudo -nu "$user" sudo -n -l /usr/bin/python3 -IB "$base/prod_node.py"
if sudo -nu "$user" sudo -n -l /bin/sh >/dev/null 2>&1; then exit 1; fi
echo restricted-sudo-ok
touch "$base/created"
for i in "${!objects[@]}"; do
  name=${objects[$i]}
  if [[ $i == 4 ]]; then
    k wait --for=jsonpath='{.status.observedGeneration}'=1 "validatingadmissionpolicy/$policy" --timeout=40s
    k get "validatingadmissionpolicy/$policy" -o json | python3 -c 'import json,sys;s=json.load(sys.stdin)["status"]; print("Policy check",s);sys.exit(bool(s.get("typeChecking",{}).get("expressionWarnings")))'
  fi
  uid=$(python3 -c 'import sys,yaml,json; print(json.dumps(list(yaml.safe_load_all(open("prod-jenkins-rbac.yaml")))[int(sys.argv[1])]))' "$i" | k create --validate=strict -f - -o jsonpath='{.metadata.uid}')
  [[ -n $uid ]]
  echo "$name $uid" >> "$base/created"
  echo "created $name"
done
echo ACCESS_READY
