# Controlled PROD Notification Service test

This procedure requires the owner's explicit approval. Run during staffed service hours, with at least fifteen minutes before the next scheduled backup, data export or shutdown. Verify Jenkins has no running or queued PROD promotion, the protected PROD deployment lock is free, the backup service is inactive, no exporter Job is active, and all existing PROD workloads and alarms are healthy. Verify `libraflow-notification-service` still has one configured and one available replica. Require a fresh preflight just before scaling. Record a timestamped ALARM and OK history for the Notification readiness alarm.

Disconnect only the workstation monitoring forward on port 19107. Verify the local listener is absent. Use the separate authorized administration session. During the test Notification readiness and notification consumption are unavailable. Any concurrent borrowers may see delayed notification delivery. Keep RabbitMQ and its queues running. Watch the other four HTTP probes, deployment status and RabbitMQ queue counts. If any unrelated service fails, a job begins, or the administrative connection is lost, restore immediately using the prearmed safeguard and existing administration access.

In the authorized PROD shell, set the variables and arm a seven-minute recovery timer before scaling. Verify that the timer is active. Use the scale subresource so recovery leaves the Helm revision and image intact. Capture UTC timestamps from the node and convert them to Dhaka for the evidence.

```bash
ns=libraflow-prod
deployment=libraflow-notification-service
unit=libraflow-cp3-notification-restore-$(date +%s)
sudo systemd-run --unit="$unit" --on-active=7min --timer-property=AccuracySec=1s \
  /usr/local/bin/k3s kubectl --request-timeout=10s -n "$ns" scale "deployment/$deployment" --current-replicas=0 --replicas=1
sudo systemctl is-active --quiet "$unit.timer" &&
  sudo /usr/local/bin/k3s kubectl --request-timeout=10s -n "$ns" scale "deployment/$deployment" --current-replicas=1 --replicas=0
```

Check the gateway produces a real failure. Poll the single AWS alarm with `aws cloudwatch describe-alarms --alarm-names trainee-30260-libraflow-alarm-prod-readiness-notification-service --query 'MetricAlarms[0].StateValue' --output text --region us-east-2 --profile libraflow`. Verify the scalar output is `OK` before scaling and restore as soon as it becomes `ALARM`. Use an absolute five-minute deadline and keep the recovery command ready. The December 21 polling wrapper captured ALARM but failed to select the nested PowerShell result, so recovery followed the timeout. The seven-minute host timer is the independent recovery safeguard if the operator loses the session. Keep the timer active until recovery is confirmed. Avoid overlapping automation and normal releases during the test window.

```bash
sudo /usr/local/bin/k3s kubectl --request-timeout=10s -n "$ns" \
  scale "deployment/$deployment" --current-replicas=0 --replicas=1
sudo /usr/local/bin/k3s kubectl -n "$ns" rollout status "deployment/$deployment" --timeout=90s
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:19106/health/notification-service
sudo systemctl stop "$unit.timer"
```

If the safeguard already restored the replica, check current replica count and continue with rollout verification. Record actual failed probe and ALARM times, scale restoration and first successful HTTP response times, subsequent CloudWatch OK, final all-service health and the owner's Gmail ALARM and OK timestamps. Keep every observed failure in the SLI records.
