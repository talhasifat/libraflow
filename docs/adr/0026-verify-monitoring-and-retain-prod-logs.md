# ADR 0026 | Private dashboards and retained logs

**Version 1.0 | 23 December 2026 | Implemented**

**Context.** Operators need service and host diagnosis without exposing the monitoring stack.

**Options considered.** ADR 011 recorded self-hosted monitoring and CloudWatch. The implemented split retains both paths.

**Decision.** Keep a private workstation stack for interactive monitoring and filtered CloudWatch logs on PROD.

**Reasons.** Use local dashboard capacity while retaining PROD diagnostics outside the VM.

**Consequences.** Forwarding depends on the workstation. The 30-day target below was a proposal. [0027](0027-prod-readiness-cloudwatch.md) supersedes it for acceptance.

## Historical observations

- Date: 2026-12-17
- Status: Implemented with open verification items
- Redmine: #660737 and #660744

Use the existing workstation Grafana, Prometheus and Blackbox Exporter stack for service readiness, observed availability, and probe latency. Keep DEV traffic on the private gateway and PROD monitoring behind the existing AWS-managed Session Manager port forward. Keep Grafana and Prometheus bound to workstation loopback.

On December 18, we added an enabled systemd Node Exporter unit on PROD at `127.0.0.1:9100`. The code-managed host installer uses the Ubuntu package. The fixed `/metrics/node` gateway route carries the four needed collectors through the existing session. The workstation Prometheus scrapes every 30 seconds. The Grafana Environment filter now drives the same CPU, available-memory-based RAM usage, root disk and network charts for both hosts. This uses the assigned EC2 instance and the existing SSM permissions. Node Exporter starts on boot. Reopening the workstation tunnel after a scheduled EC2 stop remains an operator step. Boot verification with the new unit awaits the next scheduled start. [PROD host-metrics evidence](../../evidence/660737/prod-node-exporter-2026-12-18.md)

Use the existing Grafana rule and private webhook. The controlled canary proved separate firing and recovery deliveries. Confirm the team recipient and service hours with the lead. The checkpoint baseline was 340/340 successful PROD readiness probes and 339/340 in DEV across 17 minutes. PROD probe p95 was 285–396 ms per service at the end of the observation. The proposed target is at least 99% availability and p95 below 500 ms per PROD service across a 30-day window during agreed hours. The private tunnel contributes to measured latency, and office-facing business requests need their own measurement. [Dashboard and alert evidence](../../evidence/660737/git-sync.md)

Use Terraform for the owner-scoped seven-day PROD CloudWatch log groups and publishing permissions. Use Fluent Bit on the existing PROD node for separate application and K3s log groups. Forward only allowlisted metadata. Keep CloudWatch Agent publishing PROD RAM and root filesystem metrics. AWS/EC2 CPU and CloudWatch RAM continue feeding the CloudWatch alarms and SNS email notifications. DEV engineers use the existing Kubernetes and host log commands. The DEV journal has a seven-day retention cap. DEV container logs rotate by size and do not establish a seven-day history, and DEV K3s Secret encryption at rest is disabled. Optional CloudWatch log queries from Grafana require an authorized read-only profile. [Collector evidence](../../evidence/660737/git-sync.md) · [Runbook](../../monitoring/README.md)
