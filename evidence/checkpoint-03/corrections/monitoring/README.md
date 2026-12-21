# Checkpoint 3 corrections 3.1 and 3.2 · December 21, 2026

## AWS-independent monitoring

PROD `i-0f1a37f32f9de0575` started on schedule at 07:45:14 Dhaka. The first successful readiness publication completed at 09:05:53 Dhaka. The collector timer ran every minute. The approved scoped Terraform apply created 15 one-minute alarms and updated the existing SNS topic policy to allow their exact ARNs. The plan changed no other resource. The existing confirmed Gmail subscription and CPU/RAM alarms remained active. All 17 alarms reached OK before the test. The implementation used the existing loopback gateway, role, private Kubernetes API and office ingress. The user-visible workstation monitoring tunnel was disconnected. [AWS readback](alarms-live.json) · [Runbook](../../../../monitoring/README.md#aws-independent-prod-monitoring)

The five application HTTP checks, three store readiness checks, K3s, required workload replicas, ingress HTTP and collector heartbeat come from the node. The EC2 system check, instance check and combined status stream come from AWS. CloudWatch gates the 15 alarms to the enabled Asia/Dhaka calendar, using a five-minute boot allowance and three breaches out of five one-minute periods. The SNS topic sends ALARM and OK actions. The normal operating window is 07:45–00:00 on enabled dates, including December 21–24 and 28–29. The Saturday December 19 shutdown and Monday December 21 start were verified in CloudTrail.

The deployed heartbeat expression returned eight breaches for the actual pre-install gap during service hours, five healthy results after installation, and zero breaches during the verified weekend. The AWS EC2 availability expression returned zero breaches across the verified weekend and one isolated breach in the scheduled Monday startup sample. The node was kept running for verification. The timer is enabled and has repeated successful runs. A readback after the next scheduled boot is still due. [Read-only gap checks](gap-and-calendar-verification.json)

## Controlled failure and recovery

The owner approved scaling only Notification Service. Jenkins build 26 had completed, the existing deployment and backup locks were held, the backup was inactive, no exporter Job was active, and Helm revision 20 was deployed. The AWS alarms operated with no workstation listener on monitoring port 19107. Notification consumption paused during the test. Customer delivery delay and RabbitMQ queue depth were outside the recorded measurements. The other four app probes and ingress were healthy in each collector round through the test.

| Event | Dhaka time on December 21 |
| --- | --- |
| Seven-minute automatic restore timer armed | 09:15:58 |
| Notification replica scaled to zero | 09:15:59 |
| First verified Notification HTTP 503 | 09:16:00 |
| Workload-replicas alarm entered ALARM | 09:19:09.305 |
| Notification readiness alarm entered ALARM | 09:19:47.013 |
| AWS recorded successful SNS invocation for Notification ALARM | 09:19:47.044 |
| Scale restoration to one replica accepted | 09:21:21 |
| First recovered Notification HTTP 200 and all five apps healthy | 09:21:37 |
| Workload-replicas alarm returned to OK | 09:25:09.306 |
| Notification readiness alarm returned to OK | 09:25:47.011 |
| AWS recorded successful SNS invocation for Notification OK | 09:25:47.042 |

CloudWatch used the real failed samples at 09:16, 09:17 and 09:18 to enter ALARM. The test operator's PowerShell wrapper recorded ALARM but failed to select the nested response. The timeout restored the workload 5 minutes 22 seconds after scale-down, within the armed seven-minute recovery window. Post-restore checks confirmed the original replica count, the same Helm revision and all three stores Ready. All 17 alarms were OK at 09:25:53. The owner confirmed both Notification emails arrived in Gmail. Gmail receipt timestamps were unavailable. The recovery safeguard was disabled after health returned. The failure procedure now documents polling the single alarm as a scalar. [Failure procedure](failure-plan.md) · [CloudWatch alarm and SNS history](failure-readiness-notification-service-history.json) · [Final alarm states](post-test-alarms.json)

## Service-level measurement

The rolling targets are at least 99% readiness availability and successful-probe p95 below 500 ms per PROD app. Use the verified 07:45–00:00 Dhaka service window. The denominator is all expected slots, with missing slots and observed failures reported separately. The startup allowance affects paging only. P95 uses successful probes with recorded latency. AWS and the historic Prometheus tunnel are separate measurement paths.

Prometheus retained no complete working day for the dates checked. December 18 had 2,268–2,269 observed slots of 3,900 per app, 1,460–1,461 successes, 807–809 failures and 1,631–1,632 missing. Its conservative readiness SLI was 37.44–37.46% and p95 316.7–381.1 ms. December 17 had 855–856 of 3,900 observed slots and December 15 returned no samples. These results include the availability of the workstation and tunnel path. Missing observations and recorded failures stay in the denominator. [Historical query summary](prometheus-history-summary.json)

The December 21 CloudWatch window is **07:45–09:23 Dhaka**, with 98 expected slots per service. The first 80 minutes lack CloudWatch app observations because collection began at 09:05. All 18 instrumented minutes remain in the result, including the six real Notification failures. [Timestamped CloudWatch observations](cloudwatch-2026-12-21-partial.json)

| Service | Observed | Success | Failed | Missing | Availability | p95 ready |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frontend | 18 | 18 | 0 | 80 | 18.37% | 32.875 ms |
| User | 18 | 18 | 0 | 80 | 18.37% | 32.289 ms |
| Book | 18 | 18 | 0 | 80 | 18.37% | 29.432 ms |
| Loan | 18 | 18 | 0 | 80 | 18.37% | 33.084 ms |
| Notification | 18 | 12 | 6 | 80 | 12.24% | 31.385 ms |

The remaining December 21 window is **09:23–00:00 Dhaka**. The calendar closes after the noon correction deadline. December 22 is the next scheduled opportunity for a complete independent day.

## Additional cost

Fifteen standard-resolution alarm metrics and seventeen custom metric series are approximately USD 6.60 per full month at list rates. At roughly 21 working days, minute-batch requests add approximately USD 0.20 without the applicable free tier. The existing SNS topic and email subscription were reused. [AWS CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
