# LibraFlow monitoring runbook

## Fresh installation from Git

Use one checkout of the reviewed revision. The dashboard source is `configure.py`. From `monitoring/` run `python3 -B check-dashboard.py` offline. After deliberate generator changes run it with `--export` and review both files. The 15-panel JSON under `grafana/dashboards/` is the portable export. Startup renders a new runtime copy and publishes through the Grafana API. No existing Grafana database or cached JSON is needed.

1. Prepare the K3s nodes, Docker Compose v2 on DEV and Docker Desktop with WSL integration on the workstation. Install the private gateways from `host/install-gateway.sh` with the matching `dev` or `prod` mode. PROD also needs the assigned instance ID. Follow the collector and alert instructions below. Restrict the DEV gateway to the workstation and keep the PROD gateway on loopback behind Session Manager.
2. On clean `libraflow-dev` stage the complete tracked monitoring tree in a permanent directory. From its parent run `sudo bash monitoring/dev/install.sh --install-dev-logs`. It uses the shared PROD parser and Lua filter, container and pod logs, a persistent cursor and seven-day Loki retention. Do not run alongside existing collectors. A migration needs separate review of existing storage and offsets.
3. From the workstation directory with the DEV Vagrantfile run `vagrant ssh -- -N -o ExitOnForwardFailure=yes -L 127.0.0.1:19108:127.0.0.1:19108` and keep the private session open. After startup check `curl -fsS http://127.0.0.1:19108/ready`. The Grafana container uses Docker Desktop's `host.docker.internal:19108` via the provisioned `libraflow-dev-loan-loki` datasource. Other Docker hosts require equivalent private forwarding reachable from the container. Never expose Loki on public interfaces.
4. Start the separate PROD SSM forward described below. Supply approved read credentials and SMTP settings privately. From `monitoring/` in WSL run `MONITOR_DOCKER=docker.exe bash start.sh`. This calls `setup.sh` first. Check all three datasource connections, both environments' targets, the 15 panels including DEV logs and PROD CloudWatch logs, and all three provisioned Grafana rules. A successful offline export alone does not verify live connectivity.

**Calendar warning, December 22.** The independent CP3 definition still counts 975 minutes per service per measured day. The new 18:30 stops and later 09:00 starts can cause missing samples and missing-data alarms during the existing evaluation window. Keep these slots in the denominator and distinguish scheduled downtime when investigating. Any change to measurement or alarm policy requires separate approval.

## Independent PROD readiness in CloudWatch

`libraflow-readiness.timer` runs the existing node's collector at second 10 each minute. Enabled systemd units start after boot without a tunnel. The collector checks the five private readiness routes, K3s `/readyz`, available replicas for the five app Deployments, and ready replicas for PostgreSQL, MongoDB and RabbitMQ StatefulSets. It also verifies the LibraFlow HTML on the local PROD HTTP ingress. The database and broker checks combine the configured Kubernetes readiness with the dependency checks used by the application readiness endpoints. Its AWS CLI publishes one batch to `LibraFlow/Host` using the existing instance role. The unit needs the local K3s kubeconfig to read workload status. Only the health summary and HTTP timing enter its journal.

Set `prod_readiness_instance_id` in the protected PROD inputs or keep passing the approved `-var-file=readiness.tfvars` alongside the other inputs and schedule. Use the assigned, tagged node. The initial rollout plan must contain only the 15 alarms and the policy update on the existing SNS topic. The alarm evaluation uses 3 of 5 one-minute periods. It pages from 07:50 through 23:59 Dhaka on enabled start dates with a matching scheduled stop. CloudWatch evaluates the calendar independently using UTC. A planned close may move an open alarm to OK because the window ended. Verify the associated real observations when interpreting an OK email. Extend the calendar under the approved handover before relying on alerts beyond December 29.

| Alarm suffix | Signal |
| --- | --- |
| `ec2-system`, `ec2-instance` | AWS-published EC2 status-check failures |
| `ec2-unavailable` | AWS combined status-check failure or missing EC2 status samples |
| `collector-heartbeat` | Missing successful batch during alerting hours |
| `k3s-api`, `workload-replicas` | Kubernetes API failure or missing available replicas |
| `readiness-<app>`, `readiness-<store>` | Failed actual HTTP readiness or unhealthy store readiness |
| `ingress-http` | Local PROD ingress HTTP or content validation failure |

On alert, check the AWS status and scheduled actions first. On the authorized PROD shell, read `systemctl status libraflow-readiness.timer`, `journalctl -u libraflow-readiness.service --since '-15 min'` and the readiness gateway and K3s status. Check replica counts and the failed service's logs. A collector heartbeat alarm with EC2 checks passing directs investigation to the timer, gateway, AWS metric publishing and network. When the API is unavailable the collector reports the API failure and omits unobservable workload and store statuses.

The initial installation uses `sudo bash install-readiness.sh <assigned-instance-id>` from the verified bundle staged through the approved Session Manager shell. After deployment, verify the timer is enabled, read at least two timer-triggered rounds, check the service and ingress health, and verify CloudWatch/SNS actions. At the next scheduled start repeat those checks using the actual EC2 boot time. See the [readiness decision](../docs/adr/0027-prod-readiness-cloudwatch.md).

Export one verified operating date with `python monitoring/prod/readiness-sli.py cloudwatch 2026-12-21 --evidence day.json`. Set an offset-qualified `--as-of` for an explicit cutoff and allow time for CloudWatch ingestion before taking the final snapshot. The export records observed availability (successes over observed slots), measurement coverage (observed over scheduled slots), and conservative successful-slot availability (successes over scheduled slots). Use the last measure for the availability SLO and retain the full 07:45–00:00 window, including startup. For historical Prometheus runs use the `prometheus` source with its configured 15-second interval.

A failure drill requires independent approval, a tested node-side recovery timer and a working administrative path. Keep drills outside the active CP3 measurement.

## Workstation setup

Run from `monitoring/` on a workstation with Python 3, Docker Compose and access to the private DEV gateway. On Windows with WSL2 and the existing Docker Desktop context, use `MONITOR_DOCKER=docker.exe bash start.sh`. On Linux use `bash start.sh`. `bash setup.sh` renders and validates configuration without starting services. `bash stop.sh` removes the Compose containers and preserves the Prometheus, Grafana and webhook volumes.

When moving an existing Grafana volume to another checkout, preserve its private local credential in the new checkout's `.runtime/` directory. To test a second copy on the same workstation, give it a different Compose project name and loopback ports.

Grafana is at `http://127.0.0.1:3000/d/libraflow-mh05/libraflow-dev-and-prod`. Prometheus is at `http://127.0.0.1:9090`. Sign in with the local Grafana credential under `.runtime/`. Protect that directory and keep it out of Git and evidence. The private webhook inbox stores alert names, service labels, state and receipt timestamps. `docker compose exec -T notification cat /data/alerts.jsonl` reads the receipts.

Use **Environment** to switch between DEV, PROD and All in both the service overview and **Host resources**. The host charts show CPU, RAM, root disk and Ethernet throughput. Hover to compare values at the same time, click a legend to isolate a series, or drag across a chart to zoom into a time window. Solid lines show received traffic and dashed lines show transmitted traffic. Use **Service** or select a service in the breakdown table to focus the application views. In **DEV** or **All**, expand **DEV diagnostics** for DEV API errors and request latency.

For Grafana CloudWatch queries set `MONITOR_AWS_DIR` to a private directory with only the approved read-only AWS `config` and `credentials` files. Set `MONITOR_AWS_PROFILE` to the matching profile. Compose mounts the directory read-only. The default is `.runtime/aws` and profile `default`. Grant the Grafana process read access and renew temporary credentials through the authorized process. The CLI profile for the SSM tunnel is separate.

Set `DEV_MONITOR_ORIGIN` and `PROD_MONITOR_ORIGIN` when the authorized gateway addresses differ from the defaults.

## Grafana email alerts

Run `configure-smtp.ps1` from the active monitoring checkout using PowerShell. Pass the approved sender and recipient as `-Sender` and `-Recipient`. For Gmail, the default is `smtp.gmail.com:587` with mandatory STARTTLS. Use a Google app password at the masked prompt. The script stores the password under the ignored `.runtime/smtp/` directory with access limited to the Windows user and SYSTEM. Grafana mounts the directory read-only and reads the password from a file. [Google app passwords](https://support.google.com/accounts/answer/185833) · [Grafana SMTP](https://grafana.com/docs/grafana/latest/setup-grafana/configure-grafana/#smtp)

Run the existing setup to render the rules, email templates and notification routes. Recreate Grafana for SMTP changes to take effect. These commands run from the currently active checkout.

```bash
MONITOR_DOCKER=docker.exe bash setup.sh
docker.exe compose up -d --no-deps --wait grafana
```

The service rules monitor all five DEV and five PROD services at a 20-second evaluation interval. Availability and latency are measured through the existing private readiness probes, which include the PROD tunnel hop.

| Alert | Firing condition | Severity |
| --- | --- | --- |
| Service unavailable | Failed readiness probe or failed scrape for 30 seconds | Critical |
| High probe latency | 15-minute probe p95 above 500 ms for 5 minutes | Warning |
| Low observed availability | One-hour readiness success below 99% for 5 minutes, with at least 180 recorded probes | Warning |

Grafana groups email by environment and severity. It waits 30 seconds to batch new alerts, waits at least five minutes before sending updates to a group, and repeats unchanged firing groups every four hours. The message lists each service and includes severity, state, UTC timestamp, reason and dashboard link. Resolution messages are enabled. `MONITOR_DASHBOARD_URL` can set an approved reachable dashboard URL. The default is the Grafana workstation loopback address. [Grouping and timers](https://grafana.com/docs/grafana/latest/alerting/fundamentals/notifications/group-alert-notifications/)

For a controlled test, create `.runtime/canary/down` in the active checkout. Wait for the **demo / canary** firing email, then remove that file and wait for the resolved email. The canary route uses a five-second group wait and 15-second update interval. Always remove the file at the end. Match the two emails to the persisted webhook receipts and confirm that the canary returns to Normal. This test changes only the existing synthetic canary.

## Install or verify PROD Node Exporter

Use the existing authorized Session Manager shell on the assigned instance. Stage `monitoring/prod/install-node-exporter.sh`, `monitoring/prod/libraflow-monitoring-node-exporter.service` and the `monitoring/host` gateway files with their relative paths. Run these commands from the staging directory. The installation uses the Ubuntu package and masks its wildcard-listening service before install. The LibraFlow unit starts on boot and binds to `127.0.0.1:9100`.

```bash
sudo bash monitoring/prod/install-node-exporter.sh <assigned-instance-id>
sudo bash monitoring/host/install-gateway.sh prod <assigned-instance-id>
systemctl is-enabled libraflow-monitoring-node-exporter
systemctl is-active libraflow-monitoring-node-exporter
ss -ltn 'sport = :9100'
curl -fsS http://127.0.0.1:19106/metrics/node -o /dev/null
```

On the workstation, run `MONITOR_DOCKER=docker.exe bash start.sh` from the active checkout in WSL. The script updates the stack and publishes the generated dashboard through Grafana’s local API. For a dashboard-only update, run `MONITOR_DOCKER=docker.exe bash setup.sh` and then `python3 -B publish-dashboard.py`. Keep the existing Prometheus and Grafana volumes mounted to preserve history. The gateway exposes one fixed metrics path through the same SSM tunnel as PROD readiness. [Session Manager port forwarding](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html)

Run `up{job="libraflow-prod-host"}` in Prometheus and expect `1`. Confirm `node_scrape_collector_success{job="libraflow-prod-host"}` returns `1` for `cpu`, `meminfo`, `filesystem`, and `netdev`. PROD scrapes every 30 seconds. CPU and throughput need at least two successful scrapes after a fresh connection to show a rate. In Grafana, select **PROD** in **Host resources** and confirm four charts have data, including both network directions. Select **All** to compare the hosts. [Verification and screenshots](../evidence/660737/prod-node-exporter-2026-12-18.md)

## Verify DEV after a VM restart

Use the existing host-only SSH connection to the DEV VM. Check that K3s and the monitoring gateway have started and that the NAT interface has an IPv4 lease and default route. The NAT interface on this VM is `eth0`.

```bash
systemctl is-active k3s libraflow-monitoring-gateway
ip -4 -br address show dev eth0
ip -4 route show default
```

If the address or default route is missing, reconfigure and renew only the NAT interface from the host-only connection. Check the address and route again before testing the gateway.

```bash
sudo networkctl reconfigure eth0
sudo networkctl renew eth0
ip -4 -br address show dev eth0
ip -4 route show default
```

From the workstation, run `curl -fsS http://192.168.56.57:19106/health/frontend`. In Prometheus, check that `probe_success{job="libraflow-health",environment="dev"}` returns five values of `1` on two consecutive scrapes. In Grafana, select **DEV** and confirm five ready services and zero failed checks now.

## Reconnect the PROD tunnel after EC2 starts

1. Confirm the assigned EC2 instance is running and registered in Systems Manager. Use its instance ID, which stays the same when its public address changes. The PROD gateway runs on the instance at `127.0.0.1:19106`.
2. If an old tunnel still owns workstation port `19107`, stop that session in its terminal. Leave the Kubernetes and Jenkins tunnels alone. Start a new monitoring forward from `monitoring/` and keep the terminal running.

   ```bash
   export AWS_REGION=us-east-2 AWS_PROFILE=libraflow
   export PROD_INSTANCE_ID=<assigned-instance-id>
   bash prod/tunnel.sh
   ```

   Set `MONITOR_AWS_CLI=aws.exe` before running the script in WSL when the authorized AWS CLI and Session Manager plugin are installed on Windows. `PROD_MONITOR_LOCAL_PORT` defaults to `19107`. Use an alternate port only for a separate test or set `PROD_MONITOR_ORIGIN` for a different operating port.

3. From the workstation, check `curl -fsS http://127.0.0.1:19107/health/frontend` and `curl -fsS http://127.0.0.1:19107/metrics/node -o /dev/null`. In Prometheus, check that `probe_success{job="libraflow-health",environment="prod"}` gives five values of `1` on two consecutive 15-second scrapes and that `up{job="libraflow-prod-host"}` gives `1`. In Grafana, select **PROD** and confirm five ready services and current host metrics. The availability chart includes failed probes within the selected time range.
4. If an open tunnel cannot reach the destination, use an authorized Session Manager shell to check `systemctl is-enabled libraflow-monitoring-gateway`, `systemctl is-active libraflow-monitoring-gateway` and `sudo journalctl -b -u libraflow-monitoring-gateway --no-pager -n 30`. Test `curl -fsS http://127.0.0.1:19106/health/frontend` on the host. If the journal shows a permission error reading `gateway.json`, verify the deployed unit matches [the current unit](host/libraflow-monitoring-gateway.service). It must load the configuration through systemd so the service can read it while `/etc/libraflow-monitoring` stays restricted.

## Verify the collectors

Terraform manages the six PROD log groups and publishing policy in `infra/terraform/aws/prod`. Keep `monitoring_enabled=true` in the active PROD inputs. Review the saved plan before applying it. The December 17 deployment used targeted addresses `aws_cloudwatch_log_group.monitoring` and `aws_iam_role_policy.monitoring` because the full plan contained unrelated changes.

Stage the files under `monitoring/prod` on the assigned instance through Session Manager. Run `sudo bash install-packages.sh <assigned-instance-id>` to verify and install CloudWatch Agent and Fluent Bit on the existing Ubuntu 24.04 amd64 node. Run `sudo bash install-collectors.sh <assigned-instance-id>` to validate the configs and start the scoped systemd services. Check both units and use the authorized AWS CLI to read the five application groups, the `host` group, and the `LibraFlow/Host` metrics. The agent publishes RAM and root filesystem utilization every five minutes.

For DEV, use `kubectl -n libraflow-dev logs deployment/libraflow-<service> --tail=60` for each of the five services and `journalctl -u k3s` for the host. `host/install-dev-journal-retention.sh` applies the seven-day journal setting on `libraflow-dev`. Keep raw log contents and credentials out of evidence.
