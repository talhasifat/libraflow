# Task #660743 | Frontend delivery and recovery evidence

## Build #18 — successful Frontend promotion

PR #26 changed only the document title. SCM polling triggered [Jenkins Build #18](http://192.168.56.57:8080/job/libraflow-main-ci/18/) for merged main revision `dcf4bda2b5000aaf1c1be4b6dbac0840abd20126`. Build #18 finished **SUCCESS** at 08:47:14 UTC on December 17, 2026. All 13 pipeline stages, 188 CI unit tests, the Frontend build check and five strict Trivy checks passed. All five Trivy reports were empty. Only Frontend was built and published. The complete manifest inherited the other five entries and had SHA-256 `3caf212de80aaa31a3feb3a87b7eddff348d256a69fa6a8b6bc327f0c8b1f00a`.

DEV revision 10 passed 15/15 business smoke checks. After manual approval by `libraflow-ci-admin`, Jenkins promoted Frontend from PROD revision 13 to 14. An independent PROD check matched all five DEV application image digests, found five healthy applications, three ready StatefulSets, four Bound PVCs, and verified that the protected state matched the prior release. Loan Exporter remained on its separate release. No release was pending. The protected known-good record points to revision 14, with SHA-256 `7b079610150167d01a5ed53e7b473b53fc56efc2ecfc55d24974d8d6d54e9dcb`. [Final Jenkins, digest and guard readback](rb02-rb03/build-18-final.json)

The ready DEV endpoint and PROD ingress served the candidate HTML. The public PROD URL returned HTTP 200 with **LibraFlow | Library Management System** in its HTML title, and the user's PROD screenshot showed the same title in the browser tab. The approved, published and running Frontend image used digest `sha256:8052f90a51ac75f913e6201c24cdffd9fc05368ff477a2151e138064235c326b`. The expected HTML hash was `243e55ecdb6da18d43cfb5868f1cd679bf6f62cc78583b7cbfd40140ad0d964b`. This visible title change is proof that the application change reached PROD through the stock pipeline. [Reviewed title change](https://github.com/talhasifat/libraflow/pull/26) · [Approval and observer handoff](rb02-rb03/build-18-approval.md)

## Build #18 traffic observation

The read-only observer recorded 6,370/6,370 HTTP 200 across 637 two-second rounds and ten node-local checks. All response content checks passed. Overall p95 was 27.9 ms, and the maximum gap between rounds was 2.001 s. Sampling ran 08:46:05–09:07:17 UTC. It began 130.7 s after approval while ingress still served the old title. Ingress first served the candidate at 08:46:27 UTC, before Jenkins finished. Samples covered the observed title transition and continued after the verified rollout. The sample scope excludes the pre-approval interval, external users and interruptions shorter than the sampling interval. The observer was stopped, its temporary staging removed and its operator SSM session closed. [Per-endpoint metrics and timestamps](rb02-rb03/build-18-final.json)

## Recovery evidence and deferred scope

| Evidence | Verified outcome |
| --- | --- |
| Build #17 | **Changed-image DEV recovery.** DEV deployed the changed Frontend at Helm revision 8, then failed business smoke before member login completed. The stock recovery handler restored revision 7 content as revision 9. All five prior digests matched and all 15 recovery smoke checks passed. Build #17 remained a failed delivery. |
| CD-10 | **Same-image PROD automatic recovery.** A deliberate verification failure at revision 12 triggered recovery to revision 11 content as revision 13. All 224 sampled requests returned HTTP 200, with p95 of 32 ms. All five digests and the four PVCs were preserved. |
| Build #18 | **Changed-image PROD delivery.** The normal promotion succeeded and preserved earlier evidence. Changed-image PROD rollback remains deferred. No subsequent release or rollback was initiated during evidence closeout. |

[Build #17 recovery](rb02-rb03/build-17-dev-recovery.json) · [CD-10 drill](../660739/git-sync.md)

## Known issue — HTTP browser borrowing

On the plain-HTTP PROD origin, clicking **Borrow book** can show `crypto.randomUUID is not a function`. The existing Frontend creates its idempotency key with that secure-context browser API before issuing the borrow request. The API-based Node smoke uses Node crypto, so its passing result does not cover this browser path. The defect predated the title change. The later fix was delivered in PR #27 and Jenkins Build #20 under Redmine #663645. [Frontend call site](https://github.com/talhasifat/libraflow/blob/dcf4bda2b5000aaf1c1be4b6dbac0840abd20126/frontend/src/pages/Catalog.jsx#L151) · [Browser API requirements](https://developer.mozilla.org/en-US/docs/Web/API/Crypto/randomUUID)

[Redmine completion draft for lead review](https://redmine.bjitgroup.com/issues/660743)
