# Dashboard and alert delivery | #660744

This branch depends on #660737. The base branch provides the dashboard, readiness metrics and CloudWatch Agent that supplies the memory signal. The applied Terraform defines only the assigned PROD CPU and memory alarms plus their SNS delivery path. The read-only audit confirmed both alarms were OK at an 80% threshold and five-minute period. The historical canary recorded both ALARM and OK email deliveries. The CloudWatch reader policy is a candidate for the optional Grafana Logs Insights integration. Reviewer approval and enrollment are still pending. No reader credential is included.

The 30-day SLO window and agreed service hours still require lead confirmation. [Alarm runbook](../../docs/prod-host-alarms.md) · [Alarm state test](prod-host-alarms/alarm-test.json) · [SNS email evidence](https://redmine.bjitgroup.com/attachments/229774) · [Scoped repeat plan](prod-host-alarms/terraform-repeat-plan.txt)
