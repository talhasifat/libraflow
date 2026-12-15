# LibraFlow main CI (#660735)

Operational DEV is the Vagrant VM **libraflow-dev**, 192.168.56.57, under `D:\Virtual Machines\Vagrant\LibraFlow`. The .83 VM is a separate rebuild rehearsal. CI uses the existing native Jenkins 2.580.3 systemd service with Java 21 and one executor. Docker access on this VM is host-privileged. Restrict main and changes to the Jenkinsfile, job DSL, bootstrap and dependency locks to trusted reviewers; never run fork/PR code here.

## Bootstrap and access

From an approved clean checkout on the DEV VM, run `sudo bash jenkins/bootstrap.sh`, then `sudo python3 jenkins/verify-native.py Jenkinsfile`. Bootstrap verifies each plugin archive against the pinned SHA-256 from the official core-specific update center, installs config, and restarts the existing service. The job is defined via Job DSL and polls main every five minutes when enabled. Existing Jenkins home, build history and local admin remain in place. Back up Jenkins home, protected source credentials and the CI success markers before disaster recovery. Keep security backups out of Git. On recovery rerun bootstrap and verification on the correct DEV hostname. Restore success markers only with matching job history; missing markers produce a full gate.

| Purpose | Credential and access | Supply, lifetime and consumer |
|---|---|---|
| Jenkins administration | Local user libraflow-ci-admin; existing admin retained | Bootstrap generates a root-only random password at /etc/libraflow/jenkins-secrets/CI_ADMIN_PASSWORD. systemd LoadCredential and JCasC inject it. Retrieve only in a private local session, rotate by replacing the protected file and rerunning bootstrap. Used for controller administration and verifier only. |
| Private GitHub checkout | SSH key ID libraflow-github-read | Bootstrap generates a dedicated Ed25519 key on DEV. Register its public half on this repository with read-only access. systemd supplies the private half to JCasC. Rotate by registering a replacement, verifying checkout, then revoking the old key. |
| ECR publish | `trainee-30260-libraflow-ci` via `libraflow-ci` | systemd loads the protected `ECR_AWS_CREDENTIALS` file. The publish stage selects the existing AWS config, checks the exact caller and uses a temporary Docker login. Rotate the underlying access key separately. |
| DEV Kubernetes | Existing /etc/libraflow/jenkins-kubeconfig.yaml; one-hour TokenRequest via scoped helper | Already provisioned. For later Helm and verification stages only. |
| PROD, human approver and smoke members | Deferred to the delivery task | Obtain the named approver and synthetic accounts when implementing deployment. Provision separate scoped SSM authorization and smoke credentials then. Today's Jenkins job cannot promote releases. |

On operational DEV, bootstrap pins the official GitHub Ed25519 host key and creates the protected deploy key. For a fresh installation register only the public file at /etc/libraflow/jenkins-secrets/GITHUB_DEPLOY_KEY.pub in the existing repository deploy-key settings. Leave write access unchecked. The December 14 key registration ID is 173166142.

After reviewed source is on protected main and the GitHub credential is ready, the owner can enable polling with `sudo touch /etc/libraflow/ci/poll-main` and repeat bootstrap. ECR writes additionally require explicit authorization, a verified restricted AWS issuer and root-owned `/etc/libraflow/ci/publish-ecr`. Grant GetAuthorizationToken on * and repository-scoped DescribeRepositories, BatchGetImage, BatchCheckLayerAvailability, InitiateLayerUpload, UploadLayerPart, CompleteLayerUpload and PutImage on the five verified repositories. Validate any extra pull action required by the provider, the mandatory role boundary and trust before provisioning. Avoid deletion grants. Do not enable either switch during bootstrap.

## Candidate lifecycle

The root Jenkinsfile checks out SCM and compares the verified Git revision to the last successfully gated commit. Baselines are separate for verification-only and publishing mode. First and divergent histories run the full gate. Renames count as deletion and addition. Docs produce no image; chart changes run Helm and exporter compatibility tests; a loan migration additionally tests the exporter. CI changes and unknown shared paths conservatively trigger full checks. The selector and the database runner are separate to test Git behavior and reliably dispose of per-run fixtures. All orchestration lives in the Jenkinsfile.

Tests run sequentially in the Dockerfile's base image; book and loan tests use disposable, unpublished MongoDB/PostgreSQL containers. Python exporter tests additionally consume the actual migration, Helm binary and broker code. Missing, skipped or failed mandatory tests block publication. Frontend runs its production build. JUnit, selections, Trivy version/DB timestamp, finding IDs, local image IDs and successful registry records are archived in Jenkins.

The tracked-source secret gate runs on every checkout. Affected test contexts receive dependency scans, including the exporter's shared Loan Service test requirements. All selected final images receive secret and vulnerability checks. Any secret or scanner failure blocks both modes. Verification reports HIGH/CRITICAL application vulnerabilities. Publication rejects them. The vulnerability DB must be at most 48 hours old. Reports omit secret matches. No vulnerability exception is active.

Jenkins scans each selected Dockerfile using Trivy Dockerfile checks. Terraform-only revisions run tracked-source secret checks and skip application builds. If an older candidate is pending, the job preserves its mode-specific baseline until an application run succeeds. Infrastructure management stays outside Jenkins.

The existing BuildKit builder targets a 2 GB cache and a 4 GB free-space floor. Review disk before large runs. Jenkins cleans local candidate tags. ECR uses `git-<full SHA>` and `exporter-git-<full SHA>` in the shared Loan repository.

Publishing checks the local candidate ID against its archived `.iid`, verifies its source and revision labels, and reads the single-platform manifest descriptor. Docker can report the manifest digest as its image ID. The verifier hashes the exact ECR manifest bytes, compares the result with the registry and local manifest digests, and checks the config digest against local config metadata when available. Each verified row in `reports/release.jsonl` records `digest` (manifest) and `configDigest` separately.

On retry, only an explicit `ImageNotFound` for the requested tag permits a push. A matching immutable tag is verified and reused. A different manifest, even for the same Git revision, stops the run. Leave the existing image intact and investigate the difference. An incomplete run cannot advance the publication baseline.

## Later release stages

Extend the successful release record with the complete five-image manifest, previous stable Helm revision, migration compatibility decision and smoke results. Serialize Helm operations, bind a time-limited named approval to that exact record, recheck baseline revision before promotion, and deploy recorded digests over scoped SSM only while PROD is available. Rejection or timeout leaves DEV in place. On failed deployment or smoke, roll back the affected environment and verify health and business behavior. Block further delivery and alert on failed recovery. Helm cannot undo data migrations. Those stages and their operator drills remain pending.
