# PROD alarm coverage and SLI continuity · December 21

The live inventory contains exactly 17 enabled alarms for `i-0f1a37f32f9de0575`. All were OK at the audit. Each sends ALARM and OK to the existing SNS topic, which admits only these 17 alarm ARNs and has one confirmed email subscription. The audit verified the exact deployed namespace, metric, dimensions, statistic, threshold, evaluation periods, missing-data behavior, actions and required tags. [Live audit](alarm-coverage-audit.json)

| Alarm suffix | Signal and trigger |
| --- | --- |
| `high-cpu` | `AWS/EC2 CPUUtilization` average reaches 80% in one five-minute period. |
| `high-memory` | `LibraFlow/Host mem_used_percent` average reaches 80% in one five-minute period. |
| `ec2-system` | `AWS/EC2 StatusCheckFailed_System` is 1. |
| `ec2-instance` | `AWS/EC2 StatusCheckFailed_Instance` is 1. |
| `ec2-unavailable` | `AWS/EC2 StatusCheckFailed` is 1 or the AWS-managed combined stream is missing. |
| `collector-heartbeat` | `LibraFlow/Host ReadinessHeartbeat` is missing or 0. |
| `k3s-api` | `K3sReady` reports unavailable `/readyz` or a failed workload inventory read. |
| `workload-replicas` | `WorkloadsReady` reports a missing or unavailable required Deployment or StatefulSet replica. |
| `readiness-frontend` | `ReadinessSuccess` for `frontend` reports a failed gateway HTTP or expected HTML check. |
| `readiness-user-service` | `ReadinessSuccess` for `user-service` reports a failed gateway HTTP or readiness response check. |
| `readiness-book-service` | `ReadinessSuccess` for `book-service` reports a failed gateway HTTP or readiness response check. |
| `readiness-loan-service` | `ReadinessSuccess` for `loan-service` reports a failed gateway HTTP or readiness response check. |
| `readiness-notification-service` | `ReadinessSuccess` for `notification-service` reports a failed gateway HTTP or readiness response check. |
| `readiness-postgres` | `StoreReady` for `postgres` reports insufficient StatefulSet readiness. |
| `readiness-mongodb` | `StoreReady` for `mongodb` reports insufficient StatefulSet readiness. |
| `readiness-rabbitmq` | `StoreReady` for `rabbitmq` reports insufficient StatefulSet readiness. |
| `ingress-http` | `IngressHealthy` reports failed node-local ingress HTTP or expected Frontend HTML validation. |

The CPU and RAM alarms retain their original missing-data behavior and lack actions for insufficient data. The other 15 alarms require three breaches in five one-minute periods from 07:50 through 23:59 Dhaka on enabled operating dates. The EC2 unavailability alarm handles absent EC2 data; the heartbeat handles absent collector data. During a K3s API failure the collector reports the API failure and the individual store and workload state is unobserved.

## Calendar and outage checks

- During the actual December 19 scheduled stop, AWS produced zero raw EC2 and heartbeat samples. The exact deployed expressions each returned ten non-breaching periods.
- The in-hours EC2 calculation applied in a read-only replay to that same real missing interval returned ten breaches. This checks the failure calculation against the three-of-five threshold. The deployed calendar continued to suppress the actual weekend interval.
- The deployed heartbeat expression returned eight consecutive breaches for the real missing pre-installation gap during service hours and no breaches across eight recent successful publications. The Monday startup sample produced one brief EC2 breach, below the notification threshold.
- EventBridge shows December 22 at 07:45 Dhaka enabled. Collector and alarm automatic startup verification remains pending until the actual boot.

## Three separate SLI measures

- Observed availability is successful slots divided by observed slots.
- Measurement coverage is observed slots divided by scheduled slots.
- Conservative successful-slot availability is successful slots divided by scheduled slots. This is the availability SLO denominator.

The independent series ran continuously from installation through the 09:39 Dhaka cutoff. The 07:45–09:39 window had 114 expected slots, 34 observations and 80 opening slots before collection for each app. P95 uses successful probes with recorded latency. [Timestamped export](cloudwatch-2026-12-21-continuity.json)

| Service | Success / observed | Observed availability | Coverage | Conservative availability | P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frontend | 34/34 | 100.00% | 29.82% | 29.82% | 28.794 ms |
| User | 34/34 | 100.00% | 29.82% | 29.82% | 32.289 ms |
| Book | 34/34 | 100.00% | 29.82% | 29.82% | 28.226 ms |
| Loan | 34/34 | 100.00% | 29.82% | 29.82% | 35.327 ms |
| Notification | 28/34 | 82.35% | 29.82% | 24.56% | 35.429 ms |

The six failed Notification slots are from the approved failure test. The original failure, recovery and owner-confirmed Gmail delivery remain recorded separately. [Test evidence](failure-test.json) · [AWS alarm and SNS history](failure-readiness-notification-service-history.json)
