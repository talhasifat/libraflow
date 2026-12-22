#!/usr/bin/env python3
"""Collect genuine PROD health observations and publish one CloudWatch batch."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import shutil
import subprocess
import time


SERVICES = ("frontend", "user-service", "book-service", "loan-service", "notification-service")
STORES = ("postgres", "mongodb", "rabbitmq")
KUBECTL = ("/usr/local/bin/k3s", "kubectl", "--kubeconfig=/etc/rancher/k3s/k3s.yaml", "--request-timeout=4s")
NAMESPACE = "LibraFlow/Host"
MAX_BODY = 1024 * 1024


def http_probe(port, path, content_ok):
    started = time.monotonic()
    connection = HTTPConnection("127.0.0.1", port, timeout=4)
    status = None
    try:
        connection.request("GET", path, headers={"Accept-Encoding": "identity"})
        response = connection.getresponse()
        status = response.status
        body = response.read(MAX_BODY + 1)
        success = status == 200 and len(body) <= MAX_BODY and content_ok(body)
    except (OSError, HTTPException):
        success = False
    finally:
        connection.close()
    return {"success": success, "http_status": status, "latency_ms": round((time.monotonic() - started) * 1000, 3)}


def service_probe(service):
    return http_probe(19106, f"/health/{service}", lambda body: body == b"libraflow-ready\n")


def frontend_html(body):
    return b"<title>LibraFlow" in body and b"<script" in body


def kubectl(*args):
    return subprocess.run([
        *KUBECTL, "--cache-dir=/run/libraflow-readiness/kube-cache", *args,
    ], check=True, capture_output=True, text=True, timeout=7).stdout


def workload_availability(items, kind, components):
    workloads = {item["metadata"]["name"]: item for item in items if item["kind"] == kind}
    result = {}
    for component in components:
        item = workloads.get(f"libraflow-{component}", {})
        spec = item.get("spec", {})
        status = item.get("status", {})
        desired = spec.get("replicas", 0)
        available_key = "availableReplicas" if kind == "Deployment" else "readyReplicas"
        available = status.get(available_key, 0)
        observed = bool(item) and status.get("observedGeneration", 0) >= item["metadata"]["generation"]
        result[component] = {"desired": desired, "available": available, "ready": observed and desired > 0 and available >= desired}
    return result


def kubernetes_health():
    try:
        if kubectl("get", "--raw=/readyz").strip() != "ok":
            raise ValueError("K3s readiness check did not return ok")
        items = json.loads(kubectl("-n", "libraflow-prod", "get", "deployments,statefulsets", "-o", "json"))["items"]
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        return {"api_ready": False, "deployments": {}, "stores": {}}
    return {
        "api_ready": True,
        "deployments": workload_availability(items, "Deployment", SERVICES),
        "stores": workload_availability(items, "StatefulSet", STORES),
    }


def observe():
    timestamp = datetime.now(timezone.utc).replace(second=0, microsecond=0).isoformat()
    with ThreadPoolExecutor(max_workers=7) as pool:
        cluster = pool.submit(kubernetes_health)
        ingress = pool.submit(http_probe, 80, "/", frontend_html)
        services = dict(zip(SERVICES, pool.map(service_probe, SERVICES), strict=True))
    return {"timestamp": timestamp, "services": services, "kubernetes": cluster.result(), "ingress": ingress.result()}


def metric_data(observation, instance):
    data = []

    def add(name, value, unit="Count", **dimensions):
        data.append({
            "MetricName": name,
            "Timestamp": observation["timestamp"],
            "Dimensions": [{"Name": key, "Value": val} for key, val in {"InstanceId": instance, **dimensions}.items()],
            "Value": value,
            "Unit": unit,
        })

    for service, result in observation["services"].items():
        add("ReadinessSuccess", int(result["success"]), Service=service)
        if result["success"]:
            add("ReadinessLatency", result["latency_ms"], "Milliseconds", Service=service)
    cluster = observation["kubernetes"]
    add("K3sReady", int(cluster["api_ready"]))
    if cluster["api_ready"]:
        for store, result in cluster["stores"].items():
            add("StoreReady", int(result["ready"]), Component=store)
        add("WorkloadsReady", int(all(result["ready"] for result in (cluster["deployments"] | cluster["stores"]).values())))
    add("IngressHealthy", int(observation["ingress"]["success"]))
    add("ReadinessHeartbeat", 1)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance_id", help="The assigned PROD EC2 instance ID")
    parser.add_argument("--observe-only", action="store_true", help="Print a health observation without publishing metrics")
    args = parser.parse_args()
    if Path("/var/lib/cloud/data/instance-id").read_text().strip() != args.instance_id:
        raise SystemExit("PROD instance ID mismatch")
    observation = observe()
    print(json.dumps(observation, separators=(",", ":")), flush=True)
    if not args.observe_only:
        aws = shutil.which("aws")
        if not aws:
            raise SystemExit("AWS CLI is required on the PROD node")
        subprocess.run([
            aws, "cloudwatch", "put-metric-data", "--region", "us-east-2", "--no-cli-pager",
            "--cli-connect-timeout", "4", "--cli-read-timeout", "5", "--namespace", NAMESPACE,
            "--metric-data", json.dumps(metric_data(observation, args.instance_id), separators=(",", ":")),
        ], check=True, timeout=22)


if __name__ == "__main__":
    main()
