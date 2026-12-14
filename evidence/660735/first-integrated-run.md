# Verification-only main run

The DEV controller loaded the SSH pipeline definition. GitHub confirmed deploy key 173166142 has read_only=true. Strict SSH host verification using the matching protected source key returned main at 58e82ecd682aa7ee24dd5fc2645c1199271720c2. The systemd copy matched it byte-for-byte. This is a transport check. Jenkins SCM checkout in a real build remains pending.

1. Review the complete worktree diff. Obtain approval for Git publication. The Jenkinsfile and supporting files must exist at the selected protected-main revision.
2. On libraflow-dev confirm hostname, ensure /etc/libraflow/ci/publish-ecr is absent and record the expected main SHA. AWS credentials are unnecessary for this run.
3. With owner approval enable the poll-main switch and rerun bootstrap. Trigger Build Now once if polling has not scheduled a build. Check the console checkout SHA and selection.json. A fresh verification baseline selects all targets.
4. Archive JUnit, selection, scan findings and the final build result. Outstanding HIGH/CRITICAL findings should terminate the job before publication. A failed run must preserve the last successful baseline.
5. For future publishing use the proposed jenkins/ecr-publisher-policy.json with a separately approved bounded identity and renewable profile libraflow-ci. Verify account, permission boundary, repository scope and expiry. IAM changes and ECR writes require separate approval.

The two CMK findings apply to encrypted S3 buckets using service-managed encryption. Review project requirements and cost before proposing customer-managed keys. The launch template lacks explicit IMDS settings while the consuming instance requires tokens. Propose matching template metadata options, validating a plan before rollout. HTTPS egress allows all IPv4 destinations on port 443. Inventory required SSM, ECR, S3, package and external API destinations before restricting it. No configuration exception is active.
