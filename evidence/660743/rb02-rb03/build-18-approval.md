# Task #660743 | Build #18 through manual PROD approval

[Build #18](http://192.168.56.57:8080/job/libraflow-main-ci/18/) started by SCM polling for merged PR #26 at `dcf4bda2b5000aaf1c1be4b6dbac0840abd20126`. Only Frontend was built and published. The other five manifest components were inherited. All 188 Jenkins unit tests passed. All five strict Trivy reports were empty.

DEV Helm revision 10 passed rollout and health verification. The mandatory business smoke run passed all 15 checks, including member login. The running DEV Frontend and ECR tag both matched manifest digest `sha256:8052f90a51ac75f913e6201c24cdffd9fc05368ff477a2151e138064235c326b`. A live ingress GET and the ready Frontend endpoint both served **LibraFlow | Library Management System**, HTML SHA-256 `243e55ecdb6da18d43cfb5868f1cd679bf6f62cc78583b7cbfd40140ad0d964b`. CSS, JavaScript and the cover image matched the verified inventory.

The complete release manifest checksum was `3caf212de80aaa31a3feb3a87b7eddff348d256a69fa6a8b6bc327f0c8b1f00a`. The manual Jenkins receipt records approval by `libraflow-ci-admin` at 2026-12-17T08:43:54.897476+00:00, bound to this manifest. The PROD stage started at 2026-12-17T08:44:34.881000+00:00. The assistant did not submit the approval.

The two-second PROD observer began at 2026-12-17T08:46:05.603813+00:00, 130.7 seconds after approval. The first three rounds were all positive across ingress, the Frontend Service, catalog, three assets and the other four services. The initial ingress page matched the previous PROD version. No pre-approval samples were collected. The observer was left running for subsequent rollout observation. This evidence ends at the approval handoff and does not claim a completed PROD rollout.

At the last observer readback, all 360 checks from 36 rounds passed. The final ingress sample at 08:47:15.609602 UTC matched the candidate HTML hash. The operator SSM session then closed while the detached observer kept running.
