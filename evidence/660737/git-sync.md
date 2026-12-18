# Service and host monitoring | #660737

The live workstation stack uses Prometheus, Blackbox Exporter and Grafana with private targets, plus a controlled notification receiver. The generated dashboard has DEV, PROD and All filters. Both hosts expose scoped metrics through their existing gateways. Git tracks the dashboard and alert generators. Generated targets, Grafana settings, SMTP credentials, browser profiles and runtime storage stay local.

AWS listed all six assigned CloudWatch groups with seven-day retention during the audit. Earlier measured health was 340/340 successful PROD probes and 339/340 DEV probes over 17 minutes. DEV K3s application logs rotate by size. The seven-day DEV host journal policy and PROD collector configuration are included. The Grafana canary delivered firing and recovery email. DEV restart and PROD scheduled boot verification with the fixed gateway remain open.

[Monitoring runbook](../../monitoring/README.md) · [Decision record](../../docs/adr/0026-verify-monitoring-and-retain-prod-logs.md) · [Alert rules](https://redmine.bjitgroup.com/attachments/229767) · [Gmail delivery](https://redmine.bjitgroup.com/attachments/229768) · [PROD host metrics](https://redmine.bjitgroup.com/attachments/229769)
