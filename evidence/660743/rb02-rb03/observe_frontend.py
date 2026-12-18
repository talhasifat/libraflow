"""Read-only Checkpoint 3 observer. Runs independently of the production guard."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import signal
import sys
from threading import Event
import time


APPS = ("frontend", "user-service", "book-service", "loan-service", "notification-service")
OLD_TITLE = "LibraFlow | Your Library"
NEW_TITLE = "LibraFlow | Library Catalog and Loans"
CD10 = Path(__file__).resolve().parents[2] / "660739/prod-rollback/prod_rollback_drill.py"
GUARD = Path("/usr/local/lib/libraflow/prod-guard")


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.title = ""
        self.assets = set()
        self.in_title = False
        self.feed(body.decode())

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "script" and fields.get("src"):
            self.assets.add(fields["src"])
        elif tag == "link" and fields.get("rel") in ("stylesheet", "modulepreload", "preload"):
            self.assets.add(fields.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def asset_get(endpoint):
    address, port, host, path = endpoint
    start = time.monotonic()
    conn = http.client.HTTPConnection(address, port, timeout=1.8)
    try:
        conn.request("GET", path, headers={"Host": host, "Accept-Encoding": "identity"})
        response = conn.getresponse()
        body = response.read(4 * 1024 * 1024 + 1)
        media = response.getheader("Content-Type", "").split(";")[0]
        return response.status, round(1000 * (time.monotonic() - start), 1), body, media
    except (OSError, http.client.HTTPException):
        return 0, round(1000 * (time.monotonic() - start), 1), b"", ""
    finally:
        conn.close()


def check_sample(kind, endpoint, shared, inventory, page_hashes):
    if kind.startswith("asset:"):
        status, ms, body, media = asset_get(endpoint)
        expected = inventory[kind.removeprefix("asset:")]
        ok = len(body) == expected["bytes"] and sha(body) == expected["sha256"] and media == expected["media"]
        return dict(status=status, ms=ms, ok=status == 200 and ok)
    status, ms, body = shared["request"](endpoint, read=True)
    ok = status == 200
    view = {}
    if ok and kind in ("ingress", "frontend"):
        try:
            page = Page(body)
            view["page"] = {OLD_TITLE: "baseline", NEW_TITLE: "candidate"}.get(page.title, "unexpected")
            ok = (sha(body) == page_hashes.get(view["page"])
                  and page.assets == set(inventory) - {"/library.jpg"})
        except (UnicodeError, ValueError):
            ok = False
    elif ok and kind == "catalog":
        try:
            catalog = json.loads(body)
            items = catalog["data"]
            ok = catalog["success"] is True and isinstance(items, list) and len(items) == 1
            ok = ok and type(items[0]["available_copies"]) is int and 0 <= items[0]["available_copies"] <= items[0]["total_copies"]
        except (ValueError, TypeError, KeyError):
            ok = False
    elif ok:
        try:
            health = json.loads(body)
            checks = health["checks"]
            ok = health["service"] == kind and health["status"] == "ready" and checks["database"] == "up"
            if kind in ("loan-service", "notification-service"):
                rabbitmq = checks["rabbitmq"]
                view["rabbitmq"] = rabbitmq if rabbitmq in ("up", "down", "degraded") else "unexpected"
                allowed = ("up", "degraded") if kind == "loan-service" else ("up",)
                ok = ok and rabbitmq in allowed
        except (ValueError, TypeError, KeyError):
            ok = False
    return dict(status=status, ms=ms, ok=ok, **view)


def traffic(g, shared, inventory, page_hashes, seconds):
    if not inventory or any(not re.fullmatch(r"/(?:assets/[\w.-]+|library\.jpg)", path) for path in inventory):
        raise ValueError("Unexpected asset inventory")
    current = g["release_objects"]()
    probes = shared["endpoints"](g, current)
    ingress = probes["ingress"]
    probes.update({"asset:"+path: (*ingress[:3], path) for path in inventory})
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    deadline = time.monotonic() + seconds
    with ThreadPoolExecutor(max_workers=len(probes)) as pool:
        while not stop.is_set() and time.monotonic() < deadline:
            start = time.monotonic()
            at = now()
            results = {k: pool.submit(check_sample, k, v, shared, inventory, page_hashes) for k, v in probes.items()}
            print(json.dumps(dict(at=at, endpoints={k: v.result() for k, v in results.items()})), flush=True)
            stop.wait(max(0, min(2 - (time.monotonic() - start), deadline - time.monotonic())))


def inventory_snapshot(g):
    pods = g["get"]("pods")["items"]
    releases = json.loads(g["helm"]("history", "libraflow", "--max", "1", "-o", "json"))
    workloads = {}
    for name in APPS:
        obj = g["get"]("deployment", "libraflow-"+name)
        replicas = {}
        for pod in pods:
            if pod["metadata"].get("labels", {}).get("app.kubernetes.io/component") != name:
                continue
            state = pod["status"]
            if state["phase"] in ("Failed", "Succeeded"):
                continue
            containers = state.get("containerStatuses", []) + state.get("initContainerStatuses", [])
            replicas[sha(pod["metadata"]["uid"].encode())] = dict(phase=state["phase"],
                terminating=bool(pod["metadata"].get("deletionTimestamp")), containers={c["name"]: dict(
                runtime=c["imageID"].split("@")[-1], ready=c["ready"], restarts=c["restartCount"]) for c in containers})
        workload = obj["metadata"]
        apps = obj["spec"]["template"]["spec"]["containers"]
        workloads[name] = dict(deployment=sha(workload["uid"].encode()), generation=workload["generation"],
            observedGeneration=obj["status"].get("observedGeneration"), ready=obj["status"].get("readyReplicas", 0),
            desiredDigests={c["name"]: c["image"].split("@")[-1] for c in apps}, replicas=replicas)
    slices = g["get"]("endpointslices", "-l", "kubernetes.io/service-name=libraflow-frontend")["items"]
    endpoints = {sha(e["targetRef"]["uid"].encode()): e["conditions"] for s in slices for e in s["endpoints"]
                 if e.get("targetRef", {}).get("kind") == "Pod" and e["targetRef"].get("uid")}
    return dict(at=now(), helm={k: releases[0][k] for k in ("revision", "status")}, workloads=workloads,
                frontendEndpoints=endpoints, protectedSha256=sha(g["canonical"](g["protected"]())))


def compare(before, after):
    differences = [name for name in APPS if name != "frontend" and
                   before["workloads"][name] != after["workloads"][name]]
    return dict(unrelatedWorkloadDrift=differences,
                protectedMatch=before["protectedSha256"] == after["protectedSha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("traffic", "snapshot", "compare"))
    parser.add_argument("inputs", type=Path, nargs="*")
    parser.add_argument("--seconds", type=int, default=600)
    args = parser.parse_args()
    if args.mode == "compare" and len(args.inputs) == 2:
        outcome = compare(*(json.loads(p.read_bytes()) for p in args.inputs))
        print(json.dumps(outcome))
        return int(bool(outcome["unrelatedWorkloadDrift"]) or not outcome["protectedMatch"])
    if args.mode == "traffic" and len(args.inputs) == 1 and 1 <= args.seconds <= 3600:
        proof = json.loads(args.inputs[0].read_bytes())
        page_hashes = proof["htmlSha256ByVariant"]
        if set(page_hashes) != {"baseline", "candidate"} or any(
                not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in page_hashes.values()):
            raise ValueError("Unexpected HTML hash inventory")
        shared = runpy.run_path(str(CD10))
        os.chdir(GUARD)
        g = runpy.run_path("prod_node.py")
        traffic(g, shared, proof["assets"], page_hashes, args.seconds)
        return 0
    if args.mode == "snapshot" and not args.inputs:
        os.chdir(GUARD)
        print(json.dumps(inventory_snapshot(runpy.run_path("prod_node.py"))))
        return 0
    parser.error("Use traffic ASSET_INVENTORY, snapshot, or compare BEFORE AFTER")


if __name__ == "__main__":
    sys.exit(main())
