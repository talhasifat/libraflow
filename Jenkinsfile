pipeline {
    agent { label 'built-in' }
    options {
        disableConcurrentBuilds()
        skipDefaultCheckout()
        timeout(time: 100, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '15', artifactNumToKeepStr: '8'))
    }
    environment {
        AWS_DEFAULT_REGION = 'us-east-2'
        AWS_EC2_METADATA_DISABLED = 'true'
        REGISTRY = '072262450408.dkr.ecr.us-east-2.amazonaws.com'
    }
    stages {
        stage('Checkout and select') {
            steps {
                deleteDir()
                script {
                    def checkoutInfo = checkout scm
                    env.REVISION = checkoutInfo.GIT_COMMIT
                    env.PUBLISH = fileExists('/etc/libraflow/ci/publish-ecr') ? 'true' : 'false'
                }
                sh '''#!/bin/bash
set -euo pipefail
test "$(hostname -s)" = libraflow-dev
test "$(git rev-parse HEAD)" = "$REVISION"
mkdir reports
state="$HOME/.local/state/libraflow-main-ci"
mkdir -p "$state"
base=""
if [[ -s "$state/$PUBLISH" ]]; then read -r base < "$state/$PUBLISH"; fi
python3 jenkins/affected.py "$REVISION" --base "$base" > reports/selection.json
cat reports/selection.json
python3 - <<'PY'
import json
from pathlib import Path
plan=json.loads(Path("reports/selection.json").read_text())
for key in ["build","test"]:
    Path("reports/"+key+".list").write_text("".join(s+"\\n" for s in plan[key]))
for key in ["helm","terraform"]:
    if plan[key]: Path("reports/"+key+".required").touch()
PY
'''
            }
        }
        stage('Tests and configuration') {
            steps {
                sh '''#!/bin/bash
set -euo pipefail
python3 -B -m unittest discover -s jenkins -p test_affected.py
while read -r svc; do bash jenkins/test-service.sh "$svc"; done < reports/test.list
if [[ -f reports/helm.required ]]; then
  chart=helm/libraflow
  helm lint "$chart" -f "$chart/values-dev.yaml"
  helm template libraflow "$chart" -n libraflow-dev -f "$chart/values-dev.yaml" >/dev/null
  opts=(-f "$chart/values-prod.yaml" --set-string "appImages.registry=$REGISTRY" --set-string storage.className=libraflow-local-retain)
  for app in frontend user-service book-service loan-service notification-service; do
    opts+=(--set-string "applications.$app.image.digest=sha256:$(printf '%064d' 0)")
  done
  helm lint "$chart" "${opts[@]}"
  helm template libraflow "$chart" -n libraflow-prod "${opts[@]}" >/dev/null
fi
if [[ -f reports/terraform.required ]]; then
  ci_terraform() { docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/repo" -w "/repo/$root" hashicorp/terraform:1.16.5 "$@"; }
  for root in infra/terraform/aws{,/bootstrap,/prod}; do
    ci_terraform fmt -check
    ci_terraform init -backend=false -lockfile=readonly -input=false
    ci_terraform validate
  done
fi
'''
            }
        }
        stage('Build candidates') {
            steps {
                sh '''#!/bin/bash
set -euo pipefail
if [[ -s reports/build.list ]] && ! docker buildx inspect libraflow-ci >/dev/null 2>&1; then
  docker buildx create --name libraflow-ci --driver docker-container --driver-opt memory=1500m --buildkitd-config jenkins/buildkitd.toml
fi
while read -r svc; do
  ctx="services/$svc"; [[ $svc != frontend ]] || ctx=frontend
  docker buildx build --builder libraflow-ci --load --provenance=false --platform linux/amd64 \
    --label "org.opencontainers.image.revision=$REVISION" \
    --label org.opencontainers.image.source=https://github.com/talhasifat/libraflow \
    -t "libraflow-ci/$svc:$REVISION" "$ctx"
  docker image inspect --format '{{.Id}}' "libraflow-ci/$svc:$REVISION" > "reports/$svc.iid"
done < reports/build.list
'''
            }
        }
        stage('Trivy security gate') {
            steps {
                sh '''#!/bin/bash
set -euo pipefail
# Scan the tracked source only. Never archive raw secret matches or source excerpts.
src=$(mktemp -d)
trap 'rm -rf -- "$src"' EXIT
git archive HEAD | tar -x -C "$src"
trivy image --download-db-only
trivy version --format json > reports/trivy-version.json
python3 - <<'PY'
import datetime as dt,json
from pathlib import Path
data=json.loads(Path("reports/trivy-version.json").read_text())
stamp=dt.datetime.fromisoformat(data["VulnerabilityDB"]["UpdatedAt"].replace("Z","+00:00"))
age=dt.datetime.now(dt.timezone.utc)-stamp
if not dt.timedelta(0)<=age<=dt.timedelta(hours=48):raise SystemExit("Trivy DB outside 48-hour freshness window")
PY
fmt='{{range .}}{{range .Vulnerabilities}}{{println .VulnerabilityID .Severity}}{{end}}{{range .Secrets}}{{println .RuleID .Severity}}{{end}}{{range .Misconfigurations}}{{println .ID .Severity}}{{end}}{{end}}'
finding_exit=1
# Temporary report-only findings for runs with publishing disabled.
if [[ "$PUBLISH" == false ]]; then finding_exit=0; fi
args=(--ignorefile /dev/null --format template --template "$fmt")
trivy fs --exit-code 1 --scanners secret "${args[@]}" --output reports/source-secrets.txt "$src"
trivy fs --exit-code "$finding_exit" --scanners vuln,misconfig --severity HIGH,CRITICAL "${args[@]}" --output reports/source-security.txt "$src"
while read -r svc; do
  trivy image --image-src docker --exit-code 1 --scanners secret --severity HIGH,CRITICAL "${args[@]}" --output "reports/$svc-secrets.txt" "libraflow-ci/$svc:$REVISION"
  trivy image --image-src docker --exit-code "$finding_exit" --scanners vuln --severity HIGH,CRITICAL "${args[@]}" \
    --output "reports/$svc-scan.txt" "libraflow-ci/$svc:$REVISION"
done < reports/build.list
'''
            }
        }
        stage('Publish immutable candidates') {
            when { expression { env.PUBLISH == 'true' } }
            steps {
                sh '''#!/bin/bash
set -euo pipefail
[[ -s reports/build.list ]] || exit 0
export AWS_PROFILE=libraflow-ci AWS_CONFIG_FILE=/etc/libraflow/ci/aws-config DOCKER_CONFIG
export AWS_SHARED_CREDENTIALS_FILE="${CREDENTIALS_DIRECTORY:?}/ECR_AWS_CREDENTIALS"
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
test -r "$AWS_CONFIG_FILE" && test -r "$AWS_SHARED_CREDENTIALS_FILE"
DOCKER_CONFIG=$(mktemp -d)
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
test "$(aws sts get-caller-identity --query Arn --output text)" = "arn:aws:iam::${REGISTRY%%.*}:user/trainee-30260-libraflow-ci"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
while read -r svc; do
  repo="trainee-30260-libraflow-ecr-$svc"; tag="git-$REVISION"
  if [[ $svc == loan-export ]]; then repo=trainee-30260-libraflow-ecr-loan-service; tag="exporter-$tag"; fi
  test "$(aws ecr describe-repositories --repository-names "$repo" --query 'repositories[0].imageTagMutability' --output text)" = IMMUTABLE
  ref="$REGISTRY/$repo:$tag"
  lookup() { aws ecr batch-get-image --repository-name "$repo" --image-ids "imageTag=$tag" --output json; }
  lookup > reports/lookup.tmp
  result=$(python3 -c 'import json,sys; a=json.load(sys.stdin); print("found" if a["images"] else a["failures"][0]["failureCode"])' < reports/lookup.tmp)
  case "$result" in
    ImageNotFound) docker tag "libraflow-ci/$svc:$REVISION" "$ref"; docker push "$ref";;
    found) echo "Checking immutable candidate for exact config identity";;
    *) echo "Unexpected registry lookup result: $result" >&2; exit 1;;
  esac
  lookup > reports/lookup.tmp
  python3 - "$svc" "$ref" <<'PY'
import json,os,re,sys
from pathlib import Path
svc,tag=sys.argv[1:]
images=json.loads(Path("reports/lookup.tmp").read_text())["images"]
assert len(images)==1
image=images[0]
digest=image["imageId"]["imageDigest"]
assert re.fullmatch(r"sha256:[0-9a-f]{64}",digest)
assert json.loads(image["imageManifest"])["config"]["digest"]==Path(f"reports/{svc}.iid").read_text().strip()
with Path("reports/release.jsonl").open("a") as f:
    print(json.dumps(dict(commit=os.environ["REVISION"],service=svc,tag=tag,digest=digest)),file=f)
PY
  rm -f reports/lookup.tmp
done < reports/build.list
'''
            }
        }
    }
    post {
        always {
            junit testResults: 'reports/*.xml', allowEmptyResults: true
            archiveArtifacts artifacts: 'reports/**', excludes: 'reports/*.tmp', allowEmptyArchive: true
        }
        cleanup {
            sh '''#!/bin/bash
set -euo pipefail
if [[ -f reports/build.list ]]; then
  while read -r svc; do
    repo="$svc"; tag="git-$REVISION"
    if [[ $svc == loan-export ]]; then repo=loan-service; tag="exporter-$tag"; fi
    for image in "libraflow-ci/$svc:$REVISION" "$REGISTRY/trainee-30260-libraflow-ecr-$repo:$tag"; do
      if docker image inspect "$image" >/dev/null 2>&1; then docker image rm "$image" >/dev/null; fi
    done
  done < reports/build.list
fi
'''
            script {
                if (currentBuild.currentResult == 'SUCCESS') {
                    sh '''set -eu
state="$HOME/.local/state/libraflow-main-ci"
printf '%s\\n' "$REVISION" > "$state/$PUBLISH.next"
mv "$state/$PUBLISH.next" "$state/$PUBLISH"
'''
                }
            }
            deleteDir()
        }
    }
}
