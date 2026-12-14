# Task 660735 CI verification, 14 December 2026

Operational DEV was libraflow-dev, 192.168.56.57. Main source snapshot 58e82ecd682aa7ee24dd5fc2645c1199271720c2. Work is on feature/660735-jenkins-ci.

| Check | Observed result |
|---|---|
| JCasC and Job DSL | Native Jenkins 2.580.3 loaded the pinned configuration after repeated bootstrap. Authenticated verification found one executor, CSRF protection and the disabled libraflow-main-ci job. The live validator accepted the current Jenkinsfile. |
| Selection | Five tests passed, including changes spanning commits, renames and exporter separation. |
| Isolated DEV runner | Frontend built. User 3, Book 4, Loan 5, Notification 5 and Exporter 25 passed. The original exporter invocation failed before pytest because its extracted image reference included a trailing carriage return. The runner now strips it. |
| Configuration checks | DEV and PROD Helm lint and rendering passed on the workstation. All three Terraform roots passed formatting and validation with backends disabled. Bootstrap and PROD used the local provider mirror with existing lock files. |
| Candidate | Frontend built locally from the main snapshot. Its local image ID is recorded in [DEV results](dev-verification.json). |
| Security gates | Trivy 0.76.2, vulnerability DB updated Dec 14 at 07:10 UTC. The frontend gate returned 1 with seven HIGH package findings across three CVEs. [Package versions and fixes](frontend-image-findings.txt). The source vulnerability/configuration gate returned 1 with 32 findings. A separate HIGH/CRITICAL source secret scan returned zero findings. A synthetic private-key fixture returned rule private-key HIGH and exit 1. |
| Private main checkout and ECR | Pending. Jenkins has no provisioned GitHub read token or AWS publisher profile. Five immutable ECR repositories were verified read-only. The local CI files require review and publication to protected main before enabling polling. |

The runner results came from direct execution on DEV. End-to-end Jenkins execution, the pipeline-specific BuildKit build and immutable registry digest readback still need verification. Remediate or obtain approval for applicable scanner findings before publication. Recheck current upstream runtime image and dependency fixes before changing pins. Keep production delivery for the later release task.

## Proposed Redmine progress note

Implemented native Jenkins Configuration as Code, affected-service CI, isolated tests, Trivy gates and immutable ECR publication logic. The current Jenkinsfile passed live validation. Five selector tests and 42 application/exporter tests passed, and the frontend built. Both environment charts and three Terraform roots validated. The frontend and repository scans blocked publication. Protected-main integration, scoped credentials and registry digest evidence remain outstanding.

## Remediated candidate, December 14

Frontend build, user, loan, notification and exporter checks passed. The Book Service compatibility test failed after the dependency upgrade. The frontend image still returned a nonzero security scan. Source rescan retained five Terraform configuration findings and cleared the reported dependency findings. Verification-only vulnerability and configuration findings are temporarily report-only. Publishing remains gated. The read-only GitHub deploy key was registered and tested against main. The integrated Jenkins build is pending.
