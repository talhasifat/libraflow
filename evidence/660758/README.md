# Task #660758 · AWS cost and lifecycle checks

December 22, 2026 · Story #660755 · MH09 and MH10

**Verification passed. Budget risk requires lead review.** The tagged estimate is $6.39 of $10. Projected December cost is $12.02 before manual presentation runtime. A 20-workday month at the current footprint is about $21.21. The model includes 17 alarms and 19 recently active metric series. Billing lag, allowances and scope affect the actual bill. [Cost report and assumptions](../../docs/cost-report.md) · [Cost Explorer](aws-cost-explorer.json) · [Calculated results](cost-and-schedule-checks.json)

| Check | Observed result | Verdict |
|---|---|---|
| Cost attribution | Owner and Owner + Project service totals matched. All 22 daily rows were marked estimated, including the partial December 22 row. | PASS |
| Resource limits | One running t3a.medium, encrypted 30 GiB gp3, both status checks OK, zero scoped unused disks or snapshots, zero attached or tagged Elastic IPs and zero VPC NAT gateways or load balancers. [Inventory](resource-inventory.json) | PASS |
| Scheduler | 12 starts and 13 stops enabled, all targeting the assigned node in Asia/Dhaka. All 16 elapsed calls matched the scheduled minute and scheduler role. [Schedules](lifecycle-schedules.json) · [Events](cloudtrail-power-history.json) | PASS |
| Logs and monitoring | All six log groups retain seven days. All 17 alarms were OK with actions enabled. One confirmed email subscription. [Readback](retention-verification.json) · [Alarm inputs](monitoring-and-budget.json) | PASS |
| Registry | All five ECR repositories expire untagged images older than 14 days from push. 84 image records, 16 untagged, zero untagged past the cutoff. | PASS |
| S3 | Versioning enabled on raw, backup and state buckets with 15, 10 and 75 versions. The state bucket also has 57 delete markers. AWS returned no lifecycle configuration on all three. Backup expiry remains a proposal. [Bucket controls](retention-verification.json) | Reviewed |
| Operations | Five deployments and three stores ready, four claims Bound. Backup service successful, timer active and exporter enabled. [PROD readback](prod-readback.json) | PASS |
| Handover | Restart, shutdown, destruction dependencies and post-cleanup checks documented. [Checklist](final-cleanup-checklist.md) | Prepared |

## Holiday and weekend proof

CloudTrail records accepted API requests and initial transitions. Each subsequent startup below reported the prior state as stopped. Times are Dhaka local.

| Window | Stop call | Following start call | Evidence |
|---|---|---|---|
| First weekend | Dec 12 00:00:25 | Dec 14 07:45:17 | Observed |
| Victory Day | Dec 16 00:00:10 | Dec 17 07:45:25 | Observed |
| Second weekend | Dec 19 00:00:10 | Dec 21 07:45:14 | Observed |
| Weekday | Dec 22 00:00:32 | Dec 22 07:45:12 | Observed |
| Christmas and weekend | Dec 25 00:00 | Dec 28 07:45 | Scheduled, with no Dec 25–27 start |
| Final handover | Dec 30 00:00 | Manual restart required | Scheduled stop only |

The final working-day backup is scheduled for December 29 at 23:45. Check it before the midnight stop. The systemd timer has no December 30 entry. The application must remain available throughout the review. The operator owns the December 30 startup and the shutdown after sign-off.

The checks used existing read-only service calls and Session Manager inspection. The lifecycle schedule, CP3 monitoring and application services continued operating. Final removal requires handover authorization. The allocation review and S3 retention decisions remain with the lead.
