# Task #660735 — December 15, 2026 (Asia/Dhaka)

## Current application-only revision

Story #660734 submission — `Simplify Jenkins pipeline to application-only CI`, refs #660735. Pre-push GitHub tips were `2ffa789` on the Story and `9110361` on main. The verified implementation is unchanged since the 16-test run. [Compare the Story with main](https://github.com/talhasifat/libraflow/compare/main...feature/story-660734-automate-checked-service-builds-and-start-business-data-validation-14-dec).

Local follow-up to `2ffa789` on December 15. Operational DEV validated the Jenkinsfile with the native controller and passed Bash syntax checking. The revised suite passed 16 tests in 2.236 seconds. Disposable Git history covered Terraform-only changes with empty and stale baselines, retained pending changes, and subsequent application selection. Stubbed gates exercised dependency, Dockerfile, final image, scanner, secret and test failures. A real offline Trivy probe used embedded checks after a cache miss and reported `DS-0002 HIGH FAIL` for a synthetic root-user Dockerfile. No live job or publication was run.

Jenkins now skips infrastructure execution entirely. Only tracked-source secret scanning includes Terraform files. The remaining sections document the superseded two-gate design and its earlier checks.

## Historical verification

Local candidate in the Story #660734 worktree. Remote `main` at `9b27d28` includes IMDSv2. Remote Story tip `116a0fe` and main both lack local `7909055`. Its three Dockerfile changes remain local. No integrated run or publication of this candidate has occurred.

## Operational DEV verification

On `libraflow-dev` (192.168.56.57), isolated CI files passed `bash -n` for both helpers and `sudo python3 jenkins/verify-native.py Jenkinsfile` returned `Jenkinsfile successfully validated.` The existing main job was buildable with one executor.

`python3 -B -m unittest discover -s jenkins -p 'test_*.py' -v` returned **17 passed in 2.016 seconds**. Five existing selector tests and twelve gate tests ran. The fixtures use disposable Git indexes and stub Terraform, Docker, service tests and Trivy. The Jenkins publication condition is checked statically.

| Case | Observed result |
| --- | --- |
| Frontend only | Only frontend selected, Terraform skipped |
| Infrastructure only | Terraform and policy selected infrastructure checks, zero images |
| Mixed | Book and infrastructure selected. Failed infrastructure status prevents publication |
| Tests, vulnerabilities, errors | Test exit 7 propagated. Image and dependency findings blocked publishing. Scanner exit 2 blocked verification |
| Secrets | Source and image findings blocked verification even with publication off |
| Candidate coverage | Both fixture images scanned after a finding. Exporter shared dependencies included. Book excluded |
| Infrastructure state | Rejected scan recorded review only. Clean run advanced pass marker. Failed revision selects retry |

Trivy 0.76.2 accepted the source, dependency and configuration commands on synthetic files. The offline config probe used embedded checks after a missing policy cache warning. Application builds, real image scans and live Terraform validation were outside this isolated test.

## ECR access

Jenkins systemd credentials authenticated as `trainee-30260-libraflow-ci`. ECR authorization succeeded with token output discarded. For each `trainee-30260-libraflow-ecr-` repository below, the synthetic missing tag and zero layer digest verified read authorization only.

| Repository suffix | DescribeRepositories | BatchGetImage | BatchCheckLayerAvailability |
| --- | --- | --- | --- |
| frontend | IMMUTABLE | ImageNotFound | UNAVAILABLE |
| book-service | IMMUTABLE | ImageNotFound | UNAVAILABLE |
| user-service | IMMUTABLE | ImageNotFound | UNAVAILABLE |
| loan-service | IMMUTABLE | ImageNotFound | UNAVAILABLE |
| notification-service | IMMUTABLE | ImageNotFound | UNAVAILABLE |

Live inline grants matched the [publisher policy](../../jenkins/ecr-publisher-policy.json). Boundary v7 permits the corresponding ECR actions for the principal Owner prefix `trainee-30260`. The caller lacked `iam:SimulatePrincipalPolicy`. `InitiateLayerUpload`, `UploadLayerPart`, `CompleteLayerUpload` and `PutImage` are allowed by both reviewed documents. Effective writes and actual registry digest verification require a separately authorized publication. Verify all six release records against ECR, including the exporter tag in Loan Service.

## Pre-push baseline review

The remote snapshot above predates the approved two-commit push. Reviewed the selector, Jenkins publication condition and marker writes against the existing 17 passing tests. No implementation changed after validation.

With an empty or stale publishing marker, the application path still selects unpublished candidates. After a completed mixed review with findings, `infra-reviewed` advances while `infra-passed` and the publishing marker stay put. The same rejected SHA retries infrastructure. A later app-only SHA compares Terraform against the reviewed SHA and skips that gate. A scanner or initialization error aborts before recording review and requires a successful retry. This is a code and fixture check, pending live execution.

## Pending decisions

The first merge includes the infrastructure checker and therefore selects both paths. Infrastructure findings block that mixed run. A failed review never authorizes infrastructure changes. Review AWS-0132 and AWS-0104 separately from the eleven Debian CVE requests. Reconfirm fix availability and exact candidate identities before any approval. Node and frontend findings need their own disposition. No waivers are enabled.
