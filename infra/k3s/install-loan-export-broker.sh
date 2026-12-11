#!/usr/bin/env bash
set -euo pipefail
umask 077

[[ $EUID -eq 0 && $# -eq 2 ]] || { echo 'Usage as root: install-loan-export-broker.sh private-node-ip /path/to/loan-export-broker.py' >&2; exit 1; }
node_ip=$1
source_file=$2
[[ $node_ip =~ ^10\.60\.1\.([1-9]|[1-9][0-9]|1[0-9][0-9]|2[0-4][0-9]|25[0-4])$ && -f $source_file ]] || {
  echo 'Supply the PROD private IP and the staged broker code.' >&2; exit 1;
}
ip -4 -o addr show scope global | awk '{split($4,a,"/"); print a[1]}' | grep -Fx "$node_ip" >/dev/null
aws_cli=$(command -v aws)
command -v openssl >/dev/null
command -v k3s >/dev/null
[[ -x /usr/bin/python3 ]] || { echo 'Install the supported host Python runtime.' >&2; exit 1; }
kubectl=(k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml --request-timeout=15s)
deny_message='The loan exporter identity is reserved for authorized LibraFlow jobs.'
if probe=$("${kubectl[@]}" -n libraflow-prod create --dry-run=server -f - 2>&1 <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: loan-export-isolation-probe
spec:
  serviceAccountName: libraflow-loan-export
  automountServiceAccountToken: false
  containers:
    - name: loan-export
      image: example.invalid/denied
EOF
); then
  echo 'The API admitted a direct exporter Pod. Refusing to enable the credential broker.' >&2
  exit 1
elif [[ $probe != *"$deny_message"* ]]; then
  echo 'Could not verify the exporter admission policy or ServiceAccount.' >&2
  exit 1
fi
"${kubectl[@]}" auth can-i create tokenreviews.authentication.k8s.io --as=libraflow-loan-export-broker >/dev/null

worker=libraflow-export-broker
directory=/etc/libraflow/loan-export-broker
if ! id "$worker" >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin "$worker"
fi
install -d -m 0750 -o root -g "$worker" "$directory"
install -d -m 0755 -o root -g root /usr/local/lib/libraflow
install -m 0755 -o root -g root "$source_file" /usr/local/lib/libraflow/loan-export-broker.py
install -m 0640 -o root -g "$worker" /var/lib/rancher/k3s/server/tls/server-ca.crt "$directory/kube-ca.crt"

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj /CN=libraflow-loan-export-broker \
  -keyout "$work/reviewer.key" -out "$work/reviewer.csr" >/dev/null 2>&1
csr="libraflow-loan-export-broker-$(date +%s)-$$"
"${kubectl[@]}" create -f - <<EOF
apiVersion: certificates.k8s.io/v1
kind: CertificateSigningRequest
metadata:
  name: $csr
spec:
  request: $(base64 -w0 "$work/reviewer.csr")
  signerName: kubernetes.io/kube-apiserver-client
  expirationSeconds: 2592000
  usages: [digital signature, client auth]
EOF
"${kubectl[@]}" certificate approve "$csr"
"${kubectl[@]}" wait --for=jsonpath='{.status.certificate}' "csr/$csr" --timeout=30s >/dev/null
"${kubectl[@]}" get "csr/$csr" -o jsonpath='{.status.certificate}' | base64 -d > "$work/reviewer.crt"
openssl x509 -in "$work/reviewer.crt" -checkend 86400 -noout >/dev/null

if [[ ! -s $directory/server.key || ! -s $directory/server.crt ]] ||
   ! openssl x509 -in "$directory/server.crt" -checkend 604800 -checkip "$node_ip" -noout >/dev/null 2>&1; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 \
    -subj /CN=libraflow-loan-export-broker -addext "subjectAltName=IP:$node_ip" \
    -keyout "$work/server.key" -out "$work/server.crt" >/dev/null 2>&1
  install -m 0640 -o root -g "$worker" "$work/server.key" "$directory/server.key"
  install -m 0640 -o root -g "$worker" "$work/server.crt" "$directory/server.crt"
fi
install -m 0640 -o root -g "$worker" "$work/reviewer.key" "$directory/reviewer.key"
install -m 0640 -o root -g "$worker" "$work/reviewer.crt" "$directory/reviewer.crt"
"${kubectl[@]}" -n libraflow-prod create configmap libraflow-loan-export-broker-tls \
  --from-file="tls.crt=$directory/server.crt" --dry-run=client -o yaml | "${kubectl[@]}" apply -f -

cat > "$work/libraflow-loan-export-broker.service" <<EOF
[Unit]
Description=LibraFlow temporary loan-export credential broker
Requires=k3s.service
After=k3s.service network-online.target

[Service]
User=$worker
Group=$worker
ExecStart=/usr/bin/python3 /usr/local/lib/libraflow/loan-export-broker.py --listen $node_ip --directory $directory --aws-cli "$aws_cli"
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
UMask=0077
LimitCORE=0

[Install]
WantedBy=multi-user.target
EOF
install -m 0644 -o root -g root "$work/libraflow-loan-export-broker.service" /etc/systemd/system/libraflow-loan-export-broker.service
systemctl daemon-reload
systemctl enable libraflow-loan-export-broker.service
systemctl restart libraflow-loan-export-broker.service
systemctl is-active libraflow-loan-export-broker.service
openssl x509 -in "$directory/reviewer.crt" -noout -enddate
openssl x509 -in "$directory/server.crt" -noout -enddate
