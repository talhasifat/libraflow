#!/usr/bin/env python3
"""Export a single verified Dhaka operating date from CloudWatch or Prometheus."""

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import urlopen

from readiness import NAMESPACE, SERVICES


DHAKA = timezone(timedelta(hours=6), "Asia/Dhaka")


def cloudwatch(args, start, end):
    queries = []
    for index, service in enumerate(SERVICES):
        for field, metric, stat in (
            ("success", "ReadinessSuccess", "Minimum"), ("ms", "ReadinessLatency", "Maximum"),
        ):
            queries.append({
                "Id": f"{field}{index}",
                "MetricStat": {
                    "Metric": {"Namespace": NAMESPACE, "MetricName": metric, "Dimensions": [
                        {"Name": "InstanceId", "Value": args.instance_id}, {"Name": "Service", "Value": service},
                    ]},
                    "Period": 60, "Stat": stat,
                },
            })
    with TemporaryDirectory() as directory:
        path = Path(directory) / "queries.json"
        path.write_text(json.dumps(queries), encoding="ascii")
        result = subprocess.run([
            "aws", "--profile", args.profile, "--region", "us-east-2", "--no-cli-pager", "cloudwatch", "get-metric-data",
            "--start-time", start.astimezone(timezone.utc).isoformat(), "--end-time", end.astimezone(timezone.utc).isoformat(),
            "--metric-data-queries", f"file://{path}", "--scan-by", "TimestampAscending", "--output", "json",
        ], check=True, capture_output=True, text=True)
    series = {}
    for item in json.loads(result.stdout)["MetricDataResults"]:
        if item["StatusCode"] != "Complete":
            raise ValueError(f"CloudWatch query {item['Id']} returned {item['StatusCode']}")
        series[item["Id"]] = {
            datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp(): value
            for stamp, value in zip(item["Timestamps"], item["Values"], strict=True)
        }
    return {service: (series[f"success{i}"], series[f"ms{i}"]) for i, service in enumerate(SERVICES)}


def prometheus(args, start, end):
    series = {service: ({}, {}) for service in SERVICES}
    seconds = int((end - start).total_seconds())
    for index, metric in enumerate(("probe_success", "probe_duration_seconds")):
        query = f'{metric}{{job="libraflow-health",environment="prod"}}[{seconds}s]'
        params = urlencode({"query": query, "time": end.timestamp() - 0.001})
        with urlopen(f"{args.prometheus_url.rstrip('/')}/api/v1/query?{params}", timeout=12) as response:
            result = json.load(response)
        if result["status"] != "success" or result.get("warnings"):
            raise ValueError(f"Prometheus did not return a complete {metric} query")
        for item in result["data"]["result"]:
            service = item["metric"]["service"]
            if service in series:
                for stamp, value in item["values"]:
                    series[service][index][stamp] = float(value) * (1000 if index else 1)
    return series


def summarize(samples, start, end, cadence):
    expected = int((end - start).total_seconds()) // cadence
    summary, rows = {}, {}
    for service, (successes, latency) in samples.items():
        buckets = {}
        for stamp, value in sorted(successes.items()):
            if value not in (0, 1) or not start.timestamp() <= stamp < end.timestamp():
                continue
            number = int((stamp - start.timestamp()) // cadence)
            buckets.setdefault(number, []).append((stamp, int(value)))
        rows[service] = []
        successful_latencies = []
        passed = 0
        for slot in range(expected):
            observations = buckets.get(slot, [])
            state = min(value for _, value in observations) if observations else None
            durations = [latency[stamp] for stamp, value in observations if value and stamp in latency]
            duration = max(durations) if state and durations else None
            if state:
                passed += 1
            if duration is not None:
                successful_latencies.append(duration)
            rows[service].append({
                "slot": (start + timedelta(seconds=slot * cadence)).isoformat(), "success": state,
                "latency_ms": duration,
                "probe_timestamps": [datetime.fromtimestamp(stamp, timezone.utc).isoformat() for stamp, _ in observations],
            })
        ordered = sorted(successful_latencies)
        observed = len(buckets)
        conservative = round(100 * passed / expected, 4)
        summary[service] = {
            "expected": expected, "observed": observed, "success": passed,
            "failed": observed - passed, "missing": expected - observed,
            "observed_availability_percent": round(100 * passed / observed, 4) if observed else None,
            "measurement_coverage_percent": round(100 * observed / expected, 4),
            "conservative_availability_percent": conservative,
            "availability_percent": conservative,  # Compatibility with the original evidence exporter.
            "latency_observations": len(ordered), "p95_ms": round(ordered[math.ceil(.95 * len(ordered)) - 1], 3) if ordered else None,
        }
    return summary, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("cloudwatch", "prometheus"))
    parser.add_argument("operating_date", type=date.fromisoformat, help="Date must have a verified enabled start and following stop")
    parser.add_argument("--as-of", type=datetime.fromisoformat, help="Exclude the unfinished slot at this timezone-qualified time")
    parser.add_argument("--instance-id", default="i-0f1a37f32f9de0575")
    parser.add_argument("--profile", default="libraflow")
    parser.add_argument("--prometheus-url", default="http://127.0.0.1:9090")
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    as_of = args.as_of or datetime.now(timezone.utc)
    if as_of.utcoffset() is None:
        parser.error("--as-of requires a UTC offset")
    cadence = 60 if args.source == "cloudwatch" else 15
    start = datetime.combine(args.operating_date, time(7, 45), DHAKA)
    close = datetime.combine(args.operating_date + timedelta(days=1), time(0, 0), DHAKA)
    slots = int((min(as_of, close) - start).total_seconds()) // cadence
    if slots < 1:
        parser.error("The operating date has no completed slots at the requested cutoff")
    end = start + timedelta(seconds=slots * cadence)
    samples = (cloudwatch if args.source == "cloudwatch" else prometheus)(args, start, end)
    summary, rows = summarize(samples, start, end, cadence)
    report = {
        "source": args.source, "start_inclusive": start.isoformat(), "end_exclusive": end.isoformat(),
        "scheduled_end": close.isoformat(), "cadence_seconds": cadence, "services": summary,
    }
    args.evidence.write_text(json.dumps({**report, "observations": rows}, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
