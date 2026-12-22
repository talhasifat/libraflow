"""Render instance-specific monitoring configuration without embedding AWS credentials."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from alerting import provisions, smtp_config, smtp_settings

SERVICES = ("frontend", "user-service", "book-service", "loan-service", "notification-service")
RUNTIME = Path(".runtime")


def base(name, default):
    value = os.environ.get(name, default).rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme != "http" or not parsed.hostname or parsed.username or parsed.path or parsed.query or parsed.fragment:
        raise SystemExit(f"{name} must be an HTTP origin without credentials")
    return value


def write(path, value):
    temp = path.with_suffix(".next")
    temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temp.chmod(0o644)
    temp.replace(path)


def thresholds(color, *limits):
    steps = [dict(color=color, value=None)]
    steps.extend(dict(color=color, value=value) for value, color in limits)
    return dict(mode="absolute", steps=steps)


STATUS = [
    dict(type="value", options={
        "0": dict(text="Down", color="red"),
        "1": dict(text="Ready", color="green"),
    }),
    dict(type="special", options=dict(match="null", result=dict(text="No sample", color="gray"))),
]
TEAL = "#14594F"
NAVY = "#244575"
MAROON = "#842C43"
AMBER = "#70491B"
ENVIRONMENT = '${environment:regex}'
SERVICE = '${service:regex}'
DEV_LOG_SOURCE_UID = "libraflow-dev-loan-loki"
HEALTH = f'{{job="libraflow-health",environment=~"dev|prod",environment=~"{ENVIRONMENT}",service=~"{SERVICE}"}}'
SUCCESS = f"probe_success{HEALTH}"
READINESS = f"({SUCCESS} and (up{HEALTH} == 1)) or (0 * (up{HEALTH} == 0))"
WINDOW = "[$__range]"
AVAILABILITY = f"100 * avg_over_time({SUCCESS}{WINDOW})"
P95 = f"1000 * quantile_over_time(0.95, probe_duration_seconds{HEALTH}[15m])"
FAILED = f"count_over_time({SUCCESS}{WINDOW}) - sum_over_time({SUCCESS}{WINDOW})"
SERIES = "{{environment}} / {{service}}"


def panel(number, title, position, kind, targets=(), datasource="prometheus",
          description="", defaults=None, options=None):
    x, y, width, height = position
    return dict(id=number, title=title, type=kind, description=description,
                datasource=dict(type=datasource, uid=datasource),
                gridPos=dict(x=x, y=y, w=width, h=height),
                fieldConfig=dict(defaults=defaults or {}, overrides=[]),
                options=options or {}, targets=list(targets))


def query(expression, ref="A", legend=SERIES, instant=False, format="time_series"):
    return dict(refId=ref, expr=expression, legendFormat=legend,
                instant=instant, range=not instant, format=format)


def stat(number, title, expression, unit, colors, description, decimals=0):
    return panel(number, title, (6 * (number - 1), 0, 6, 4), "stat",
                 [query(expression, legend=title, instant=True)],
                 description=description,
                 defaults=dict(unit=unit, decimals=decimals, thresholds=colors, noValue="No sample"),
                 options=dict(colorMode="background_solid", graphMode="none",
                              textMode="value", justifyMode="center", wideLayout=False,
                              reduceOptions=dict(calcs=["lastNotNull"], values=False)))


def trend(number, title, position, targets, unit, description="", limit=None, datasource="prometheus"):
    defaults = dict(unit=unit, min=0, color=dict(mode="palette-classic-by-name"),
                    custom=dict(lineWidth=2, fillOpacity=12, showPoints="never",
                                spanNulls=False, axisBorderShow=False))
    if limit is not None:
        defaults["thresholds"] = thresholds("transparent", (limit, "orange"))
        defaults["custom"]["thresholdsStyle"] = dict(mode="dashed")
    return panel(number, title, position, "timeseries", targets, datasource,
                 description=description, defaults=defaults,
                 options=dict(legend=dict(showLegend=True, displayMode="list", placement="bottom"),
                              tooltip=dict(mode="multi", sort="desc")))


def selector(name, label, choices):
    options = [dict(text="All", value="$__all", selected=True)]
    options.extend(dict(text=text, value=value, selected=False) for text, value in choices)
    return resource("CustomVariable", name=name, label=label, hide="dontHide", multi=False, includeAll=True,
                    skipUrlSync=False, allowCustomValue=False,
                    query=",".join(f"{text} : {value}" for text, value in choices),
                    current=options[0], options=options)


def service_table():
    measures = {
        "A": (READINESS, "Readiness", {"mappings": STATUS, "custom.cellOptions": dict(type="color-text")}),
        "B": (AVAILABILITY, "Availability", dict(unit="percent", decimals=2)),
        "C": (P95, "p95 latency", dict(unit="ms", decimals=0)),
        "D": (FAILED, "Failed probes", dict(unit="short", decimals=0)),
    }
    names = {"environment": "Environment", "service": "Service"}
    names.update({f"Value #{ref}": name for ref, (_, name, _) in measures.items()})
    table = panel(7, "Service breakdown", (0, 14, 24, 12), "table",
                  [query(f"max by (environment, service) ({expression})", ref, legend="",
                         instant=True, format="table") for ref, (expression, _, _) in measures.items()],
                  description="Availability and failed probes use the selected time range. Latency is the rolling 15-minute p95. Select a service to filter the dashboard.",
                  defaults=dict(noValue="No sample"),
                  options=dict(showHeader=True, cellHeight="sm",
                               sortBy=[dict(displayName="Environment", desc=False),
                                       dict(displayName="Service", desc=False)]))
    table["transformations"] = [
        dict(id="merge", options={}),
        dict(id="organize", options=dict(excludeByName={"Time": True},
                                        indexByName={name: index for index, name in enumerate(names)},
                                        renameByName=names)),
    ]
    overrides = table["fieldConfig"]["overrides"]
    for _, name, properties in measures.values():
        overrides.append(dict(matcher=dict(id="byName", options=name),
                              properties=[dict(id=key, value=value) for key, value in properties.items()]))
    overrides.append(dict(matcher=dict(id="byName", options="Service"),
                          properties=[dict(id="links", value=[dict(
                              title="Filter to this service",
                              url="/d/libraflow-mh05/libraflow-dev-and-prod?${__url_time_range}&var-environment=${__data.fields[\"Environment\"]}&var-service=${__value.raw}",
                              targetBlank=False)])]))
    return table


def host_trend(number, title, position, targets, unit, description):
    chart = trend(number, title, position, targets, unit, description)
    chart["options"]["legend"].update(displayMode="table", calcs=["lastNotNull", "max"])
    if unit == "percent":
        chart["fieldConfig"]["defaults"].update(max=100, decimals=1)
    chart["fieldConfig"]["overrides"] = [
        dict(matcher=dict(id="byRegexp", options=pattern), properties=[dict(
            id="color", value=dict(mode="fixed", fixedColor=color))])
        for pattern, color in (("/^dev\\b/", "#5794F2"), ("/^prod\\b/", "#FF9830"))
    ]
    return chart


def diagnostic_rows():
    application = f'environment="dev",environment=~"{ENVIRONMENT}",service=~"{SERVICE}"'
    node = f'job=~"libraflow-dev-metrics|libraflow-prod-host",service="node",environment=~"{ENVIRONMENT}"'
    request_rate = 'libraflow_http_requests_total'
    errors = (f'sum by (service) (rate({request_rate}{{{application},status=~"5.."}}[5m]))'
              f' or 0 * sum by (service) (rate({request_rate}{{{application}}}[5m]))')
    api_latency = ('1000 * histogram_quantile(0.95, sum by (le, service) '
                   f'(rate(libraflow_http_duration_seconds_bucket{{{application}}}[5m])))')
    cpu = f'100 * (1 - avg by (environment) (rate(node_cpu_seconds_total{{{node},mode="idle"}}[5m])))'
    ram = (f'100 * (1 - sum by (environment) (node_memory_MemAvailable_bytes{{{node}}})'
           f' / sum by (environment) (node_memory_MemTotal_bytes{{{node}}}))')
    root = f'{node},mountpoint="/"'
    disk = (f'100 * (1 - sum by (environment) (node_filesystem_avail_bytes{{{root}}})'
            f' / sum by (environment) (node_filesystem_size_bytes{{{root}}}))')
    network = f'{node},device=~"(en|eth).+"'
    traffic = [query(f'sum by (environment) (rate(node_network_{direction}_bytes_total{{{network}}}[5m]))',
                     ref, legend=f'{{{{environment}}}} {label}')
               for direction, ref, label in (("receive", "A", "RX"), ("transmit", "B", "TX"))]
    network_chart = host_trend(15, "Network traffic", (12, 36, 12, 9), traffic,
                               "Bps", "Receive and transmit throughput across host Ethernet interfaces, averaged over five minutes.")
    network_chart["options"]["legend"].update(displayMode="list", calcs=[])
    network_chart["fieldConfig"]["overrides"].append(dict(
        matcher=dict(id="byRegexp", options="/ TX$/"),
        properties=[dict(id="custom.lineStyle", value=dict(fill="dash", dash=[6, 4]))],
    ))
    host = [
        host_trend(14, "CPU usage", (0, 27, 12, 9), [query(cpu, legend="{{environment}}")],
                   "percent", "Non-idle CPU time averaged across cores over five minutes."),
        host_trend(16, "RAM usage", (12, 27, 12, 9), [query(ram, legend="{{environment}}")],
                   "percent", "Percentage of RAM the operating system cannot make immediately available."),
        host_trend(17, "Root disk usage", (0, 36, 12, 9), [query(disk, legend="{{environment}}")],
                   "percent", "Percentage of root filesystem capacity unavailable to unprivileged processes."),
        network_chart,
    ]
    dev = [
        trend(9, "API server errors", (0, 46, 12, 8), [query(errors, legend="{{service}}")], "reqps"),
        trend(10, "API request latency p95", (12, 46, 12, 8), [query(api_latency, legend="{{service}}")], "ms"),
    ]
    return host, dev


def resource(kind, **spec):
    return dict(kind=kind, spec=spec)


def dashboard_panel(panel):
    queries = []
    for target in panel["targets"]:
        query = dict(kind="DataQuery", group=panel["datasource"]["type"], version="v0",
                     datasource=dict(name=panel["datasource"]["uid"]),
                     spec={key: value for key, value in target.items() if key != "refId"})
        queries.append(resource("PanelQuery", refId=target["refId"], hidden=False, query=query))
    transformations = [dict(kind=item["id"], spec=item) for item in panel.get("transformations", [])]
    return resource("Panel", id=panel["id"], title=panel["title"], description=panel["description"], links=[],
                    data=resource("QueryGroup", queries=queries, queryOptions={}, transformations=transformations),
                    vizConfig=dict(kind="VizConfig", group=panel["type"], version="12.3.0",
                                   spec=dict(fieldConfig=panel["fieldConfig"], options=panel["options"])))


def dashboard_row(panels, **settings):
    offset = panels[0]["gridPos"]["y"]
    items = []
    for panel in panels:
        pos = panel["gridPos"]
        items.append(resource("GridLayoutItem", x=pos["x"], y=pos["y"] - offset, width=pos["w"], height=pos["h"],
                              element=dict(kind="ElementReference", name=f"panel-{panel['id']}")))
    return resource("RowsLayoutRow", layout=resource("GridLayout", items=items), **settings)


def environment_visibility(environment):
    return resource("ConditionalRenderingGroup", visibility="show", condition="and", items=[
        resource("ConditionalRenderingVariable", variable="environment", operator="equals", value=environment),
    ])


def dashboard():
    panels = [
        stat(1, "Ready services", f"sum({READINESS})", "short", thresholds(TEAL),
             "Services that responded successfully to their latest readiness probe."),
        stat(2, "Failed checks now", f"count({READINESS}) - sum({READINESS})", "short",
             thresholds(NAVY, (1, MAROON)), "Services whose latest probe or scrape failed."),
        stat(3, "Observed availability",
             f"100 * sum(sum_over_time({SUCCESS}{WINDOW})) / sum(count_over_time({SUCCESS}{WINDOW}))",
             "percent", thresholds(AMBER, (99, TEAL)),
             "Successful readiness probes as a share of recorded probes in the selected time range. The proposed target is 99%.", 2),
        stat(4, "Slowest probe p95", f"max({P95})", "ms", thresholds(NAVY, (500, AMBER)),
             "The highest service-level p95 over the last 15 minutes. The proposed target is below 500 ms."),
        panel(5, "Readiness over time", (0, 4, 13, 10), "state-timeline",
              [query(READINESS)],
              description="Hover over a band to see the service, state and time. Gaps mean no samples were recorded.",
              defaults=dict(mappings=STATUS, color=dict(mode="fixed", fixedColor="gray"), noValue="No sample",
                            thresholds=thresholds("red", (1, "green")), custom=dict(spanNulls=False)),
              options=dict(mergeValues=True, showValue="auto", alignValue="left", rowHeight=0.74,
                           legend=dict(showLegend=True, displayMode="list", placement="bottom"),
                           tooltip=dict(mode="single"))),
        trend(6, "Probe latency p95", (13, 4, 11, 10), [query(P95)], "ms",
              "Rolling 15-minute p95 for each service. PROD timings include the private tunnel. The dashed line marks the proposed 500 ms target.", limit=500),
        service_table(),
    ]
    host, dev = diagnostic_rows()
    dev_log_query = (f'{{environment="dev",environment=~"{ENVIRONMENT}",'
                     f'namespace="libraflow-dev",service_name=~"{SERVICE}"}}')
    dev_logs = panel(19, "DEV application logs", (0, 0, 24, 13), "logs",
                     [dict(refId="A", expr=dev_log_query, queryType="range", editorMode="code", maxLines=250)],
                     datasource="loki", options=dict(showTime=True, showLabels=True,
                                                      showLogDetails=True, wrapLogMessage=True))
    dev_logs["datasource"]["uid"] = DEV_LOG_SOURCE_UID
    prod_logs = panel(20, "PROD application logs", (0, 0, 24, 4), "text",
                      options=dict(mode="markdown", content="Grafana needs an approved CloudWatch reader profile to display PROD logs."))
    variables = [
        selector("environment", "Environment", [("DEV", "dev"), ("PROD", "prod")]),
        selector("service", "Service", [("Frontend", "frontend"), ("User", "user-service"),
                                       ("Book", "book-service"), ("Loan", "loan-service"),
                                       ("Notification", "notification-service")]),
    ]
    dev_visibility = environment_visibility("dev")
    rows = [dashboard_row(panels, hideHeader=True),
            dashboard_row([dev_logs], hideHeader=True, conditionalRendering=dev_visibility),
            dashboard_row([prod_logs], hideHeader=True, conditionalRendering=environment_visibility("prod")),
            dashboard_row(host, title="Host resources"),
            dashboard_row(dev, title="DEV diagnostics", collapse=True, conditionalRendering=dev_visibility)]
    elements = panels + host + dev + [dev_logs, prod_logs]
    spec = resource("Dashboard", elements={f"panel-{item['id']}": dashboard_panel(item) for item in elements},
                    layout=resource("RowsLayout", rows=rows),
                    title="LibraFlow DEV and PROD", cursorSync="Crosshair",
                    description="Service readiness, availability, latency and host metrics for DEV and PROD.",
                    timeSettings={"from": "now-1h", "to": "now", "autoRefresh": "30s", "timezone": "browser",
                                  "autoRefreshIntervals": ["5s", "10s", "30s", "1m", "5m", "15m", "30m", "1h", "2h", "1d"],
                                  "hideTimepicker": False, "fiscalYearStartMonth": 0},
                    variables=variables,
                    annotations=[], links=[], tags=[], preload=False, editable=True)
    return dict(apiVersion="dashboard.grafana.app/v2beta1", metadata=dict(name="libraflow-mh05"), **spec)


def main():
    dev = base("DEV_MONITOR_ORIGIN", "http://192.168.56.57:19106")
    prod = base("PROD_MONITOR_ORIGIN", "http://host.docker.internal:19107")
    targets = [dict(targets=[f"{url}/health/{name}"], labels=dict(environment=env, service=name))
               for env, url in (("dev", dev), ("prod", prod)) for name in SERVICES]
    targets.append(dict(targets=["http://notification:9080/canary"], labels=dict(environment="demo", service="canary")))
    metrics = [dict(targets=[urlsplit(dev).netloc], labels=dict(environment="dev", service=name, path=f"/metrics/{name}"))
               for name in (*SERVICES[1:], "node")]
    write(RUNTIME / "targets/health.json", targets)
    write(RUNTIME / "targets/metrics.json", metrics)
    write(RUNTIME / "targets/prod-host.json", [dict(targets=[urlsplit(prod).netloc],
                                                 labels=dict(environment="prod", service="node"))])
    write(RUNTIME / "libraflow-dashboard.json", dashboard())
    notifier = os.environ.get("MONITOR_WEBHOOK_URL", "http://notification:9080/grafana")
    if any(c in notifier for c in "\r\n"):
        raise SystemExit("MONITOR_WEBHOOK_URL must be one line")
    smtp, email_enabled = smtp_settings(RUNTIME)
    port = os.environ.get("GRAFANA_PORT", "3000")
    dashboard_url = os.environ.get(
        "MONITOR_DASHBOARD_URL",
        f"http://127.0.0.1:{port}/d/libraflow-mh05/libraflow-dev-and-prod",
    )
    write(RUNTIME / "alerting/libraflow.json", provisions(smtp, dashboard_url, email_enabled))
    smtp_env, grafana_config = smtp_config(smtp, email_enabled)
    config_path = RUNTIME / "grafana.ini"
    config_path.write_text(grafana_config, encoding="utf-8")
    config_path.chmod(0o644)
    (RUNTIME / "grafana.env").write_text(
        f"MONITOR_WEBHOOK_URL='{notifier}'\nMONITOR_AWS_REGION=us-east-2\n{smtp_env}",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
