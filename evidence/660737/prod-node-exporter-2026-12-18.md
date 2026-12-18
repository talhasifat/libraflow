# PROD Node Exporter verification · December 18, 2026

The existing Grafana dashboard displayed CPU, RAM, root disk, and Ethernet traffic for DEV, PROD and All. The browser rendered all four charts for each selection and switched from PROD to DEV using the Environment dropdown. The Grafana datasource query API returned the selected environment for each of the five series, including receive and transmit. The **All** selection returned both environments.

| Metric at 08:59 Dhaka | DEV | PROD |
| --- | ---: | ---: |
| CPU usage | 19.02% | 44.48% |
| RAM usage | 34.33% | 50.52% |
| Root disk usage | 56.76% | 30.08% |
| Ethernet received | 625 B/s | 3,601 B/s |
| Ethernet transmitted | 11,224 B/s | 4,170 B/s |

[All screenshot](grafana-host-resources-all.png) · [DEV screenshot](grafana-host-resources-dev.png) · [PROD screenshot](grafana-host-resources-prod.png)

## Live deployment and checks

- The authorized Session Manager shell ran the code-managed installer on the assigned Ubuntu 24.04 instance in `us-east-2`. Ubuntu installed `prometheus-node-exporter` `1.7.0-1ubuntu0.3`, using 14.1 MB of additional package disk space. The vendor unit was masked before installation. The enabled LibraFlow service listened on `127.0.0.1:9100`. The EC2 private interface refused port 9100, and the instance security group had no ingress for 9100 or 19106.
- The signed-in operator used the established gateway installer to add `/metrics/node` on `127.0.0.1:19106`. The same SSM session forwarded it to workstation port 19107. Prometheus reported `up=1` for both node targets. All four PROD collectors returned success. The exporter returned through the gateway after a controlled systemd service restart. K3s, CloudWatch Agent, and Fluent Bit kept their existing process start times.
- Between 08:56:10 and 08:57:10 Dhaka, the exporter cgroup used 14.97 ms of CPU time, or 0.025% of one core on average. End-of-window cgroup memory was 5.81 MiB and peak was 6.09 MiB. A 30-second scrape returned 159 samples in about 22.6 kB. Over the first four minutes, Prometheus saw about 0.58 seconds p95 scrape duration through SSM.
- All five DEV and five PROD readiness probes were healthy after the change. Grafana still had three active service rules and the Gmail contact point with recovery enabled. The six CloudWatch log groups still showed seven-day retention. Both CloudWatch alarms were OK, with ALARM and OK actions pointing to the same SNS topic and its confirmed email subscription.
- The local Prometheus container was refreshed with its existing volume, and Grafana reloaded dashboard provisioning. Prometheus still returned all 600 readiness samples for the ten services in the December 17 15:59–16:14 Dhaka window.

The next scheduled EC2 startup is December 21 at 07:45 Dhaka. At that startup, check automatic activation of the exporter and gateway, reopen the workstation tunnel, and confirm readiness and host scrapes. [Runbook](../../monitoring/README.md#install-or-verify-prod-node-exporter)
