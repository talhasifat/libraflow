pipeline {
    agent { label 'built-in' }
    options {
        disableConcurrentBuilds()
        skipDefaultCheckout()
        // CI and DEV, bounded human review, then the serialized SSM rollout.
        timeout(time: 180, unit: 'MINUTES')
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
                    env.PREVIOUS_SCM = checkoutInfo.GIT_PREVIOUS_COMMIT ?: ''
                    env.PUBLISH = fileExists('/etc/libraflow/ci/publish-ecr') ? 'true' : 'false'
                }
                sh '''#!/bin/bash
set -euo pipefail
test "$(hostname -s)" = libraflow-dev
test "$(git rev-parse HEAD)" = "$REVISION"
mkdir reports
state="$HOME/.local/state/libraflow-main-ci"
mkdir -p "$state"
if [[ "$PUBLISH" == true ]]; then python3 -B jenkins/release_state.py preflight; fi
base=""
if [[ -s "$state/$PUBLISH" ]]; then read -r base < "$state/$PUBLISH"; fi
python3 jenkins/affected.py "$REVISION" --base "$base" --previous "$PREVIOUS_SCM" > reports/selection.json
cat reports/selection.json
python3 - <<'PY'
import json
from pathlib import Path
plan=json.loads(Path("reports/selection.json").read_text())
for key in ["build","test"]:
    Path("reports/"+key+".list").write_text("".join(s+"\\n" for s in plan[key]))
if plan["helm"]: Path("reports/helm.required").touch()
if plan["deferred"]: Path("reports/deferred").touch()
PY
'''
            }
        }
        stage('Tracked source secrets') {
            steps { sh 'bash jenkins/security.sh source' }
        }
        stage('Tests and configuration') {
            steps {
                sh '''#!/bin/bash
set -euo pipefail
python3 -B -m unittest discover -s jenkins -p 'test_*.py'
bash jenkins/security.sh tests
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
                sh 'bash jenkins/security.sh applications'
            }
        }
        stage('Publish immutable candidates') {
            when { expression { env.PUBLISH == 'true' && currentBuild.currentResult == 'SUCCESS' } }
            steps {
                sh '''#!/bin/bash
set -euo pipefail
if [[ ! -s reports/build.list ]]; then
  python3 -B jenkins/release_state.py publish
  exit 0
fi
export AWS_PROFILE=libraflow-ci AWS_CONFIG_FILE=/etc/libraflow/ci/aws-config DOCKER_CONFIG
export AWS_SHARED_CREDENTIALS_FILE="${CREDENTIALS_DIRECTORY:?}/ECR_AWS_CREDENTIALS"
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
test -r "$AWS_CONFIG_FILE" && test -r "$AWS_SHARED_CREDENTIALS_FILE"
umask 077
DOCKER_CONFIG=$(mktemp -d)
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
trap 'exit 1' HUP INT TERM
test "$(aws sts get-caller-identity --query Arn --output text)" = "arn:aws:iam::${REGISTRY%%.*}:user/trainee-30260-libraflow-ci"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
python3 -B jenkins/release_state.py publish
'''
            }
        }
        stage('Generate complete release manifest') {
            when {
                expression {
                    env.PUBLISH == 'true' && currentBuild.currentResult == 'SUCCESS' &&
                        !fileExists('reports/deferred') && fileExists('reports/release.jsonl')
                }
            }
            steps {
                sh 'python3 -B jenkins/release_state.py generate'
            }
            post {
                failure {
                    sh 'python3 -B jenkins/release_state.py manifest-failed'
                }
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
                if (currentBuild.currentResult == 'SUCCESS' && !fileExists('reports/deferred')) {
                    try {
                        sh '''set -eu
state="$HOME/.local/state/libraflow-main-ci"
if [ "$PUBLISH" = true ]; then
  python3 -B jenkins/release_state.py finish
  exit 0
fi
printf '%s\\n' "$REVISION" > "$state/$PUBLISH.next"
mv "$state/$PUBLISH.next" "$state/$PUBLISH"
'''
                        if (env.PUBLISH == 'true') {
                            def access = sh(script: 'python3 -B jenkins/dev_access.py --eligible', returnStdout: true).trim()
                            if (access == 'eligible') {
                                stage('DEV access preflight') {
                                    sh 'python3 -B jenkins/dev_access.py'
                                }
                                try {
                                    stage('Deploy and verify DEV') {
                                        sh 'python3 -B jenkins/dev_deploy.py'
                                    }
                                    stage('DEV business smoke') {
                                        sh 'python3 -B jenkins/dev_smoke.py'
                                    }
                                } catch (deliveryFailure) {
                                    currentBuild.result = 'FAILURE'
                                    stage('Recover verified DEV release') {
                                        sh 'python3 -B jenkins/dev_rollback.py'
                                    }
                                    throw deliveryFailure
                                } finally {
                                    archiveArtifacts artifacts: 'reports/dev-access.json,reports/dev-deployment/*.json,reports/dev-smoke.json,reports/dev-rollback.json', allowEmptyArchive: false
                                }
                                // Approval failure must never enter the DEV recovery handler.
                                def approved
                                stage('Manual PROD approval') {
                                    approved = prodApproval()
                                }
                                stage('Deploy, verify and recover PROD via SSM') {
                                    try {
                                        timeout(time: 75, unit: 'MINUTES') {
                                            withEnv(["PROD_REQUEST=${approved.request}", "PROD_RECEIPT=${approved.receipt}"]) {
                                                withCredentials([
                                                    file(credentialsId: 'libraflow-prod-aws', variable: 'PROD_AWS_FILE'),
                                                    file(credentialsId: 'libraflow-prod-guard', variable: 'PROD_GUARD_KEY'),
                                                    file(credentialsId: 'libraflow-prod-signing', variable: 'PROD_SIGNING_KEY')
                                                ]) {
                                                    sh 'python3 -B jenkins/prod_deploy.py'
                                                }
                                            }
                                        }
                                    } finally {
                                        archiveArtifacts artifacts: 'reports/prod-deployment.json', allowEmptyArchive: false
                                    }
                                }
                            } else if (access != 'skip') {
                                error('Invalid DEV eligibility result')
                            }
                        }
                    } finally {
                        deleteDir()
                    }
                } else {
                    deleteDir()
                }
            }
        }
    }
}

def prodApproval() {
    def review = sh(script: 'python3 -B jenkins/prod_approval.py prepare', returnStdout: true).trim().split('\n', 2)
    withEnv(["PROD_REQUEST=${review[0]}"]) {
        try {
            def response
            try {
                timeout(time: 15, unit: 'MINUTES') {
                    response = input(
                        message: review[1], ok: 'Record decision',
                        submitter: 'libraflow-ci-admin', submitterParameter: 'JENKINS_USER',
                        parameters: [choice(name: 'DECISION', choices: ['REJECT', 'APPROVE'],
                                            description: 'Five DEV-tested applications only. Loan Exporter excluded.')])
                }
            } catch (org.jenkinsci.plugins.workflow.steps.FlowInterruptedException stopped) {
                withEnv(['PROD_DECISION=INTERRUPTED', 'PROD_ACTOR=']) {
                    sh 'python3 -B jenkins/prod_approval.py decide'
                }
                throw stopped
            }
            withEnv(["PROD_ACTOR=${response.JENKINS_USER}", "PROD_DECISION=${response.DECISION}"]) {
                timeout(time: 5, unit: 'MINUTES') {
                    sh 'python3 -B jenkins/prod_approval.py decide'
                }
            }
            if (response.DECISION != 'APPROVE') {
                currentBuild.result = 'ABORTED'
                error 'PROD promotion declined. Verified publication and DEV remain intact.'
            }
            def checksum = sh(script: 'sha256sum reports/prod-approval.json', returnStdout: true).trim().split(' ')[0]
            return [request: review[0], receipt: checksum]
        } finally {
            archiveArtifacts artifacts: 'reports/prod-approval.json', allowEmptyArchive: false
        }
    }
}
