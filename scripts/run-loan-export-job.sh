#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || ! $1 =~ ^(extract|run|verify|catch-up|status)$ ]]; then
  echo 'Usage from the approved SSM administrator shell: sudo bash run-loan-export-job.sh {extract|run|verify|catch-up|status} [exporter arguments]' >&2
  exit 1
fi

kube=(kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n libraflow-prod)
name="libraflow-loan-export-$(python3 -c 'from uuid import uuid4; print(uuid4().hex[:10])')"
"${kube[@]}" create job "$name" --from=cronjob/libraflow-loan-export --dry-run=client -o json |
  python3 -c '
import json
import sys

job = json.load(sys.stdin)
pod = job["spec"]["template"]["spec"]
container, = pod["containers"]
if pod.get("serviceAccountName") != "libraflow-loan-export" or container["name"] != "loan-export":
    sys.exit("The CronJob is missing the approved exporter service account or container.")
container["args"] = sys.argv[1:]
json.dump(job, sys.stdout)
' "$@" | "${kube[@]}" create -f -

wait_result=0
"${kube[@]}" wait "job/$name" --for=condition=complete --timeout=1560s || wait_result=$?
"${kube[@]}" logs "job/$name" --all-pods=true --prefix=false
if [[ $wait_result -ne 0 ]]; then
  echo "Job $name did not complete. Inspect its status and checkpoint before retrying." >&2
  exit "$wait_result"
fi
