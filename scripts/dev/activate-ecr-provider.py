#!/usr/bin/python3 -I
"""Controlled first activation on the single operational DEV node. Run from a protected staging directory."""
import base64
import http.cookiejar
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.error

NS = "libraflow-dev"
DROP = Path("/etc/rancher/k3s/config.yaml.d/90-libraflow-ecr.yaml")
HERE = Path(__file__).resolve().parent


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def call(*args, timeout=30):
    return subprocess.check_output(args, timeout=timeout, stderr=subprocess.DEVNULL)


def k(*args):
    return json.loads(call("/usr/local/bin/k3s", "kubectl", "-n", NS, "get", *args, "-o", "json"))


def storage():
    node = k("node", NS)
    conditions = {c["type"]: c["status"] for c in node["status"]["conditions"]}
    verify(conditions["Ready"] == "True" and conditions["DiskPressure"] == "False" and
           not node["spec"].get("taints") and shutil.disk_usage("/").free >= 8 * 2**30, "Node not ready")
    claims = {}
    for item in k("pvc")["items"]:
        pv = k("pv", item["spec"]["volumeName"])
        path = Path((pv["spec"].get("hostPath") or pv["spec"]["local"])["path"])
        verify(item["status"]["phase"] == pv["status"]["phase"] == "Bound" and
               path.is_relative_to("/var/lib/rancher/k3s/storage") and
               pv["spec"]["claimRef"]["uid"] == item["metadata"]["uid"] and any(path.iterdir()),
               "PVC or backing path mismatch")
        claims[item["metadata"]["name"]] = (item["metadata"]["uid"], pv["metadata"]["uid"],
                                             str(path), path.stat().st_ino)
    stores = k("sts")["items"]
    verify(set(claims) == {"libraflow-" + n + "-data" for n in ("postgres", "mongodb", "rabbitmq")}
           and len(stores) == 3 and all(s["status"].get("readyReplicas") == s["spec"]["replicas"] == 1
                                       for s in stores), "Persistent services unavailable")
    return claims


class LocalOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def maintenance():
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly(),
                                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    password = Path("/etc/libraflow/jenkins-secrets/CI_ADMIN_PASSWORD").read_text().strip()
    basic = base64.b64encode(("libraflow-ci-admin:" + password).encode()).decode()

    def request(path, post=False):
        headers = {"Authorization": "Basic " + basic}
        if post:
            crumb = request("crumbIssuer/api/json")
            headers[crumb["crumbRequestField"]] = crumb["crumb"]
        req = urllib.request.Request("http://192.168.56.57:8080/" + path,
                                     data=b"" if post else None, headers=headers)
        try:
            with client.open(req, timeout=10) as response:
                return None if post else json.load(response)
        except urllib.error.HTTPError as e:
            if not post or e.code not in (302, 303):
                raise

    return request


def active():
    ident = call("systemctl", "show", "-p", "InvocationID", "--value", "k3s").decode().strip()
    verify(len(ident) == 32, "K3s invocation unavailable")
    result = subprocess.run(["journalctl", "_SYSTEMD_INVOCATION_ID=" + ident, "--no-pager", "-o", "cat",
                             "--grep=Running kubelet", "-n", "1"], capture_output=True, timeout=15)
    log = result.stdout.decode()
    verify(result.returncode == 0 and "Running kubelet" in log, "Missing kubelet startup evidence")
    return all(flag in log for flag in ("--image-credential-provider-bin-dir=/usr/local/libexec/libraflow",
                                        "--image-credential-provider-config=/etc/rancher/k3s/ecr-credential-provider.yaml"))


def activate(backup):
    verify(os.geteuid() == 0 and socket.gethostname() == NS and
           "192.168.56.57/" in call("ip", "-o", "-4", "addr").decode(), "Unexpected DEV host")
    verify(backup.resolve().parent == Path("/var/backups") and backup.stat().st_uid == 0 and
           not backup.stat().st_mode & 0o077 and (backup / "state.db").is_file()
           and (backup / "token").is_file(), "Protected recovery copy required")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=backup, check=True)
    for name, live in [("config.yaml", "/etc/rancher/k3s/config.yaml"),
                       ("k3s.service", "/etc/systemd/system/k3s.service")]:
        verify((backup / name).read_bytes() == Path(live).read_bytes(), "K3s configuration drift")
    before = storage()
    j = maintenance()

    def idle(held):
        verify(j("api/json?tree=quietingDown")["quietingDown"] is held and
               not j("queue/api/json?tree=items[id]")["items"] and
               j("computer/api/json?tree=busyExecutors")["busyExecutors"] == 0, "Jenkins not idle")

    idle(False)
    verify(not os.path.lexists(DROP) and not active(), "Existing provider configuration. Inspect before activation.")
    print("Recovery checks passed. Three stores ready, three bound nonempty volumes, Jenkins idle.", flush=True)
    j("quietDown?block=false&reason=LibraFlow-CD03-660739", True)
    try:
        idle(True)
        print("Scheduling hold verified", flush=True)
        subprocess.run(["bash", HERE / "install-ecr-provider.sh"], check=True, timeout=300)
        idle(True)
        verify(storage() == before, "Storage drift before activation")
        print("Restarting K3s once to activate the provider", flush=True)
        subprocess.run(["systemctl", "restart", "k3s"], check=True, timeout=180)
        deadline = time.monotonic() + 180
        while True:
            try:
                state = storage()
                break
            except (subprocess.SubprocessError, RuntimeError, KeyError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(4)
        verify(state == before, "Storage identity drift")
        print("K3s Ready. PVC identities, paths, inodes and StatefulSets verified.", flush=True)
        verify(active(), "Confirm provider flags in current kubelet startup record")
        print("Both kubelet credential-provider startup flags verified", flush=True)
    finally:
        j("cancelQuietDown", True)
        verify(not j("api/json?tree=quietingDown")["quietingDown"], "Scheduling restoration failed")
        print("Jenkins scheduling restored", flush=True)


if __name__ == "__main__":
    activate(Path(sys.argv[1]))
