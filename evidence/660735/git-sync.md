# Affected-service CI and publishing | #660735

The affected-service selector, tests, strict Trivy checks and immutable ECR publishing are already on `main` through [PR #20](https://github.com/talhasifat/libraflow/pull/20) and its predecessors. This branch adds the Terraform source for the dedicated, boundary-constrained IAM publisher. The user and verified boundary already exist, and the policy uses the checked-in Jenkins policy. Any later Terraform apply must first reconcile existing resources with its approved backend state. This synchronization does not change the live identity or create access keys.

[Jenkins Build #12](http://192.168.56.57:8080/job/libraflow-main-ci/12/) · [Jenkins Build #16](http://192.168.56.57:8080/job/libraflow-main-ci/16/) · [Negative gate fixtures](https://redmine.bjitgroup.com/attachments/229784)
