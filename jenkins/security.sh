#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:?} == tests ]]; then
  while read -r service; do
    bash jenkins/test-service.sh "$service"
  done < reports/test.list
  exit 0
fi

src=$(mktemp -d)
trap 'rm -rf -- "$src"' EXIT
git checkout-index --all --prefix="$src/"
secret_format='{{range .}}{{range .Secrets}}{{println .RuleID .Severity}}{{end}}{{end}}'
common=(--ignorefile /dev/null --format template)
if [[ $1 == source ]]; then
  trivy fs --scanners secret --exit-code 1 "${common[@]}" --template "$secret_format" --output reports/source-secrets.txt "$src"
  exit 0
fi
[[ $1 == applications ]]
[[ -s reports/test.list || -s reports/build.list ]] || exit 0
trivy image --download-db-only
trivy version --format json > reports/trivy-version.json
python3 - <<'PY'
import datetime as dt
import json
from pathlib import Path

data = json.loads(Path('reports/trivy-version.json').read_text())
stamp = dt.datetime.fromisoformat(data['VulnerabilityDB']['UpdatedAt'].replace('Z', '+00:00'))
age = dt.datetime.now(dt.timezone.utc) - stamp
if not dt.timedelta(0) <= age <= dt.timedelta(hours=48):
    raise SystemExit('Trivy DB outside 48-hour freshness window')
PY

blocked=0
vuln_format='{{range .}}{{range .Vulnerabilities}}{{println .VulnerabilityID .Severity .PkgName .InstalledVersion .FixedVersion}}{{end}}{{end}}'
scan() {
  local report=$1 scanner=$2 status
  shift 2
  local options=(--template "$secret_format")
  if [[ $scanner == vuln ]]; then
    options=(--template "$vuln_format" --severity HIGH,CRITICAL)
  fi
  if [[ $scanner == misconfig ]]; then
    options=(--template '{{range .}}{{range .Misconfigurations}}{{println .ID .Severity .Status}}{{end}}{{end}}' --severity HIGH,CRITICAL --misconfig-scanners dockerfile)
  fi
  trivy "$@" --scanners "$scanner" --exit-code 42 "${common[@]}" "${options[@]}" --output "reports/$report.txt" || {
    status=$?
    if [[ $status != 42 ]]; then exit "$status"; fi
    echo "Findings in reports/$report.txt"
    if [[ $scanner == secret || ${PUBLISH:?} != false ]]; then blocked=1; fi
  }
}

while read -r service; do
  context="services/$service"
  if [[ $service == frontend ]]; then context=frontend; fi
  scan "$service-dependencies" vuln fs "$src/$context"
  if [[ $service == loan-export ]] && ! grep -Fxq loan-service reports/test.list; then
    mkdir "$src/exporter-shared"
    cp "$src/services/loan-service/"requirements{,-dev}.txt "$src/exporter-shared/"
    scan exporter-shared vuln fs "$src/exporter-shared"
  fi
done < reports/test.list
while read -r service; do
  context="services/$service"
  if [[ $service == frontend ]]; then context=frontend; fi
  test -s "$src/$context/Dockerfile"
  scan "$service-dockerfile" misconfig fs "$src/$context/Dockerfile"
  image="libraflow-ci/$service:$REVISION"
  scan "$service-secrets" secret image --image-src docker "$image"
  scan "$service-scan" vuln image --image-src docker "$image"
done < reports/build.list
exit "$blocked"
