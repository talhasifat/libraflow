#!/usr/bin/env bash
set -euo pipefail
umask 077

[[ $EUID -eq 0 && $# -eq 1 && -f $1 ]] || {
  echo 'Usage from the approved node administrator shell: sudo bash approve-prod-loan-exporter-csr.sh request.json' >&2
  exit 1
}

kube=(kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml --request-timeout=30s)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
name=$(python3 - "$1" "$work" <<'PY'
import base64
import json
import re
import sys
from pathlib import Path

source, work = map(Path, sys.argv[1:])
request = json.loads(source.read_text(encoding="utf-8-sig"))
name = request["metadata"]["name"]
spec = request["spec"]
if (
    request.keys() != {"apiVersion", "kind", "metadata", "spec"}
    or request["apiVersion"] != "certificates.k8s.io/v1"
    or request["kind"] != "CertificateSigningRequest"
    or request["metadata"].keys() != {"name"}
    or not re.fullmatch(r"libraflow-prod-loan-exporter-bjit-[a-f0-9]{12}", name)
    or spec.keys() != {"request", "signerName", "usages", "expirationSeconds"}
    or spec["signerName"] != "kubernetes.io/kube-apiserver-client"
    or spec["usages"] != ["digital signature", "client auth"]
    or spec["expirationSeconds"] != 14400
):
    sys.exit("Unexpected exporter CSR name, signer, usages or lifetime.")
(work / "request.pem").write_bytes(base64.b64decode(spec["request"], validate=True))
(work / "request.json").write_text(json.dumps(request), encoding="utf-8")
print(name)
PY
)
openssl req -in "$work/request.pem" -verify -noout >&2
if [[ $(openssl req -in "$work/request.pem" -noout -subject -nameopt RFC2253) != 'subject=CN=libraflow-prod-loan-exporter-bjit' ]]; then
  echo 'Unexpected exporter CSR subject.' >&2
  exit 1
fi
"${kube[@]}" create -f "$work/request.json" >&2
"${kube[@]}" certificate approve "$name" >&2
"${kube[@]}" wait --for=jsonpath='{.status.certificate}' --timeout=30s "csr/$name" >&2
certificate=$("${kube[@]}" get "csr/$name" -o jsonpath='{.status.certificate}')
ca=$(base64 -w0 /var/lib/rancher/k3s/server/tls/server-ca.crt)
[[ -n $certificate && -n $ca ]]
printf '{"certificate":"%s","ca":"%s"}\n' "$certificate" "$ca"
