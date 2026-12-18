"""Build Grafana alert rules and delivery settings for the monitoring stack."""
import json
import re
from urllib.parse import urlsplit


SERVICE_HEALTH = '{job="libraflow-health",environment=~"dev|prod"}'
DOWN_SCOPE = '{job="libraflow-health",environment=~"dev|prod|demo"}'
LABELS = "instance,environment,service"
READINESS = (
    f"(probe_success{DOWN_SCOPE} and on({LABELS}) (up{DOWN_SCOPE} == 1))"
    f" or (0 * (up{DOWN_SCOPE} == 0))"
)
LATENCY = f"1000 * quantile_over_time(0.95, probe_duration_seconds{SERVICE_HEALTH}[15m])"
AVAILABILITY = (
    f"(100 * avg_over_time(probe_success{SERVICE_HEALTH}[1h]))"
    f" and on({LABELS}) (count_over_time(probe_success{SERVICE_HEALTH}[1h]) >= 180)"
)

WEBHOOK_CONTACT = "LibraFlow notifications"
EMAIL_CONTACT = "LibraFlow email"
EMAIL_TEMPLATE = r"""{{ define "libraflow.email.subject" -}}
[LibraFlow] [{{ .Status | toUpper }}] {{ index .GroupLabels "environment" | toUpper }} {{ index .GroupLabels "severity" | toUpper }} ({{ len .Alerts.Firing }} firing, {{ len .Alerts.Resolved }} resolved)
{{- end }}

{{ define "libraflow.email.message" -}}
{{ range .Alerts }}
Status: {{ .Status | toUpper }}
Environment: {{ index .Labels "environment" | toUpper }}
Service: {{ index .Labels "service" }}
Severity: {{ index .Labels "severity" }}
{{ if eq .Status "resolved" -}}
Timestamp (UTC): {{ .EndsAt.UTC.Format "2006-01-02T15:04:05Z" }}
Reason: {{ if eq (index .Annotations "grafana_state_reason") "MissingSeries" }}The alert series disappeared; recovery could not be verified.{{ else }}{{ index .Annotations "recovery" }}{{ end }}
{{ else -}}
Timestamp (UTC): {{ .StartsAt.UTC.Format "2006-01-02T15:04:05Z" }}
Reason: {{ index .Annotations "reason" }}
{{ end -}}
Dashboard: {{ index .Annotations "dashboard" }}{{ if ne (index .Labels "environment") "demo" }}?var-environment={{ index .Labels "environment" }}&var-service={{ index .Labels "service" }}{{ end }}
{{ end -}}
{{ end }}"""


def smtp_settings(runtime):
    config = runtime / "smtp/settings.json"
    password = runtime / "smtp/password"
    if not config.exists() and not password.exists():
        return None, False
    if not config.is_file():
        raise SystemExit("SMTP configuration requires .runtime/smtp/settings.json")
    try:
        settings = json.loads(config.read_text(encoding="utf-8"))
        host, user, sender, recipient = (settings[key] for key in ("host", "user", "sender", "recipient"))
        email = r"[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
        if not re.fullmatch(r"[A-Za-z0-9.-]+:(465|587)", host):
            raise ValueError("host")
        if not all(re.fullmatch(email, address) for address in (user, sender, recipient)):
            raise ValueError("email")
    except (OSError, KeyError, TypeError, ValueError):
        raise SystemExit("Invalid SMTP settings; use a hostname with port 465 or 587 and complete email addresses") from None
    return settings, password.is_file() and password.stat().st_size > 0


def smtp_config(settings, enabled):
    if not settings:
        return "GF_SMTP_ENABLED=false\n", "# SMTP disabled\n"
    host = settings["host"]
    tls = "NoStartTLS" if host.endswith(":465") else "MandatoryStartTLS"
    env = (
        f"GF_SMTP_ENABLED={str(enabled).lower()}\n"
        f"GF_SMTP_HOST={host}\nGF_SMTP_USER={settings['user']}\n"
        f"GF_SMTP_FROM_ADDRESS={settings['sender']}\n"
        "GF_SMTP_FROM_NAME=LibraFlow monitoring\nGF_SMTP_SKIP_VERIFY=false\n"
        f"GF_SMTP_STARTTLS_POLICY={tls}\n"
    )
    return env, "[smtp]\npassword = $__file{/run/libraflow-smtp/password}\n" if enabled else "# SMTP disabled\n"


def rule(uid, title, expression, direction, threshold, duration, severity,
         panel, reason, recovery, dashboard, no_data="KeepLast"):
    return {
        "uid": uid, "title": title, "condition": "C", "for": duration,
        "noDataState": no_data, "execErrState": no_data,
        "labels": {"severity": severity, "alert_scope": "libraflow"},
        "annotations": {
            "summary": reason,
            "reason": reason,
            "recovery": recovery,
            "dashboard": dashboard,
            "__dashboardUid__": "libraflow-mh05",
            "__panelId__": str(panel),
        },
        "data": [
            {
                "refId": "A", "datasourceUid": "prometheus",
                "relativeTimeRange": {"from": 3600, "to": 0},
                "model": {"refId": "A", "expr": expression, "instant": True, "range": False},
            },
            {
                "refId": "C", "datasourceUid": "__expr__",
                "relativeTimeRange": {"from": 0, "to": 0},
                "model": {
                    "refId": "C", "type": "threshold", "expression": "A",
                    "conditions": [{
                        "evaluator": {"type": direction, "params": [threshold]},
                        "operator": {"type": "and"}, "query": {"params": ["C"]},
                        "reducer": {"type": "last", "params": []}, "type": "query",
                    }],
                },
            },
        ],
    }


def webhook(uid):
    return dict(uid=uid, type="webhook", settings={"url": "$MONITOR_WEBHOOK_URL"},
                disableResolveMessage=False)


def provisions(smtp, dashboard, email_enabled):
    try:
        url = urlsplit(dashboard)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username
                or not url.path or url.query or url.fragment or any(c.isspace() for c in dashboard)):
            raise ValueError
    except ValueError:
        raise SystemExit("MONITOR_DASHBOARD_URL must be an HTTP(S) dashboard URL without credentials or a query string") from None
    contacts = [dict(orgId=1, name=WEBHOOK_CONTACT, receivers=[webhook("libraflow-webhook")])]
    routes = []
    if smtp:
        contacts.append(dict(orgId=1, name=EMAIL_CONTACT, receivers=[
            webhook("libraflow-email-webhook"),
            dict(uid="libraflow-email", type="email", disableResolveMessage=False, settings={
                "addresses": smtp["recipient"], "singleEmail": True,
                "subject": '{{ template "libraflow.email.subject" . }}',
                "message": '{{ template "libraflow.email.message" . }}',
            }),
        ]))
    if email_enabled:
        routes.append(dict(receiver=EMAIL_CONTACT, object_matchers=[
            ["alert_scope", "=", "libraflow"], ["environment", "=~", "dev|prod"],
        ]))
    routes.append(dict(receiver=EMAIL_CONTACT if email_enabled else WEBHOOK_CONTACT,
                       object_matchers=[
                           ["alert_scope", "=", "libraflow"], ["environment", "=", "demo"],
                           ["service", "=", "canary"],
                       ], group_wait="5s", group_interval="15s", repeat_interval="4h"))
    return {
        "apiVersion": 1,
        "contactPoints": contacts,
        "deleteContactPoints": [] if smtp else [
            {"orgId": 1, "uid": "libraflow-email"}, {"orgId": 1, "uid": "libraflow-email-webhook"},
        ],
        "templates": [dict(orgId=1, name="LibraFlow email", template=EMAIL_TEMPLATE)],
        "policies": [dict(orgId=1, receiver=WEBHOOK_CONTACT, group_by=["environment", "severity"],
                          group_wait="30s", group_interval="5m", repeat_interval="4h", routes=routes)],
        "groups": [dict(orgId=1, name="LibraFlow health", folder="LibraFlow", interval="20s", rules=[
            rule("libraflow-service-down", "LibraFlow service unavailable", READINESS, "lt", 1,
                 "30s", "critical", 5,
                 "Readiness probe failed or its scrape was unavailable for at least 30 seconds.",
                 "The readiness probe is succeeding again.", dashboard, "Alerting"),
            rule("libraflow-high-latency", "LibraFlow high probe latency", LATENCY, "gt", 500,
                 "5m", "warning", 6,
                 "Readiness-probe p95 remained above 500 ms for 5 minutes (15-minute rolling p95).",
                 "Readiness-probe p95 has returned to 500 ms or lower.", dashboard),
            rule("libraflow-low-availability", "LibraFlow low observed availability", AVAILABILITY, "lt", 99,
                 "5m", "warning", 7,
                 "Readiness success over the last hour remained below 99% for 5 minutes.",
                 "Observed one-hour readiness success has returned to at least 99%.", dashboard),
        ])],
    }
