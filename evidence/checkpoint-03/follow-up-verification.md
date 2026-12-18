# Remaining verification · 18 December 2026

## #660730 · Clean DEV rebuild

Keep the operational VM and its volumes in place. Use a separate hostname, host-only address and storage on an isolated DEV VM. Pin the reviewed Vagrant commit, box, Helm values and ECR digests for all five services. Start a timestamped provisioning and HTTP sampler log before `vagrant up`. Record each retry, Helm migration and revision, first successful catalog request, all eight workloads Ready, and the final synthetic workflow result. Attach the time bounds and full state checks. The December 14 restart showed first HTTP 200 at approximately 3m20s and all eight components Ready by 3m59s. Those results remain restart evidence.

## #660743 · In-flight loan and retry across rollback

Use an isolated DEV rehearsal, with the existing signed approval, smoke and rollback gates intact. Prepare a synthetic member and a test book with a single available copy. Record counts through the normal application API. Start timed readiness and catalog sampling, then start one borrow request with a recorded idempotency key while the approved candidate is rolling back. If the client loses the response, retry the same request with the same key. Verify the same loan ID, one active loan, once-only inventory change and a successful return. Record request timestamps against the rollout and restore events, all errors, p95 latency and a bounded sample gap. End after cleanup of the synthetic workflow. This test is pending.

## #660744 · Service level and boot follow-up

Ask the lead to record agreed PROD service hours and the intended notification recipient. Apply the target to a 30-day window during those agreed hours. Compute successful readiness checks divided by all recorded checks per service and report monitored-path p95 separately. Mark planned time windows and identify gaps due to SSM, workstation or missing scrapes. Use the next scheduled December 21 07:45 Dhaka boot to verify automatic gateway and exporter start, reopen the workstation SSM tunnel and check five readiness probes and four exporter collectors. Keep office-facing transaction latency separate from private probe latency.
