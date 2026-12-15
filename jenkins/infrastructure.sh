#!/usr/bin/env bash
set -euo pipefail
state="$HOME/.local/state/libraflow-main-ci"
record() {
  printf '%s\n' "$REVISION" > "$state/$1.next"
  mv "$state/$1.next" "$state/$1"
}
ci_terraform() {
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/repo" -w "/repo/$root" hashicorp/terraform:1.16.5 "$@"
}
format='{{range .}}{{$target := .Target}}{{range .Misconfigurations}}{{println $target .ID .Severity .Status}}{{end}}{{end}}'
result=0
trivy config --ignorefile /dev/null --exit-code 42 --severity HIGH,CRITICAL --format template --template "$format" \
  --output reports/terraform-findings.txt infra/terraform || result=$?
if [[ $result != 0 && $result != 42 ]]; then exit "$result"; fi
cat reports/terraform-findings.txt
git ls-files 'infra/terraform/*.tf' | sed 's|/[^/]*$||' | sort -u > reports/terraform-roots.txt
test -s reports/terraform-roots.txt
while read -r root; do
  echo "Checking $root"
  ci_terraform fmt -check || result=1
  ci_terraform init -backend=false -lockfile=readonly -input=false
  ci_terraform validate || result=1
done < reports/terraform-roots.txt
if [[ $result == 0 ]]; then record infra-passed; fi
record infra-reviewed
exit "$result"
