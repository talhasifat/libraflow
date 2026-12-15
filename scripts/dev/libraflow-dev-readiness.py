#!/usr/bin/python3 -I
"""Root-owned, no arguments. Read the one DEV node and five fixed ECR paths only."""
import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
from pathlib import Path

REGISTRY = "072262450408.dkr.ecr.us-east-2.amazonaws.com"
USER = "arn:aws:iam::072262450408:user/trainee-30260-libraflow-dev-ecr-pull"
SERVICES = {"frontend", "book-service", "loan-service", "user-service", "notification-service"}
SECRET = Path("/etc/libraflow/dev-ecr/credentials")
PLUGIN = Path("/usr/local/libexec/libraflow/ecr-credential-provider")
CONFIG = Path("/etc/rancher/k3s/ecr-credential-provider.yaml")
DROP = Path("/etc/rancher/k3s/config.yaml.d/90-libraflow-ecr.yaml")
ENV = dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME="/root", AWS_REGION="us-east-2",
           AWS_CONFIG_FILE="/dev/null", AWS_SHARED_CREDENTIALS_FILE=str(SECRET),
           AWS_EC2_METADATA_DISABLED="true", AWS_PAGER="", AWS_MAX_ATTEMPTS="2")
API = "credentialprovider.kubelet.k8s.io/v1"


def require(ok):
    if not ok:
        raise ValueError("readiness denied")


def command(args, data=b""):
    return json.loads(subprocess.run(args, input=data, capture_output=True, check=True,
                                     env=ENV, timeout=25).stdout)


def aws(service, *args):
    return command(["/usr/local/bin/aws", service, *args, "--output", "json", "--no-cli-pager"])


def validate_request(images):
    require(isinstance(images, dict) and images.keys() == SERVICES)
    for entry in images.values():
        require(entry.keys() == {"revision", "manifest", "config"} and
                re.fullmatch("[a-f0-9]{40}", entry["revision"]) and
                all(re.fullmatch("sha256:[a-f0-9]{64}", entry[k]) for k in ("manifest", "config"))
                and entry["manifest"] != entry["config"])


def check_node(node, usage):
    conditions = {c["type"]: c["status"] for c in node["status"]["conditions"]}
    require(node["metadata"]["name"] == "libraflow-dev" and conditions.get("Ready") == "True" and
            conditions.get("DiskPressure") == "False" and not node["spec"].get("unschedulable") and
            not any(t["effect"] in ("NoSchedule", "NoExecute") for t in node["spec"].get("taints", [])))
    require(usage.free >= 8 * 2**30 and usage.used * 100 < 80 * (usage.used + usage.free))


def provider(image):
    request = dict(apiVersion=API, kind="CredentialProviderRequest", image=image)
    response = command([str(PLUGIN)], json.dumps(request).encode())
    require(response["kind"] == "CredentialProviderResponse" and response["apiVersion"] == API and
            response["cacheKeyType"] == "Registry" and response["cacheDuration"] not in ("", "0s", None))
    auth = response["auth"][REGISTRY]
    require(auth["username"] == "AWS" and len(auth["password"]) > 20)
    return "Basic " + base64.b64encode(("AWS:" + auth["password"]).encode()).decode()


def probe(service, entry, authorization):
    repo = "trainee-30260-libraflow-ecr-" + service
    args = ["--registry-id", "072262450408", "--repository-name", repo]
    digest = entry["manifest"]
    tag = "git-" + entry["revision"]
    result = aws("ecr", "batch-get-image", *args, "--image-ids", "imageTag=" + tag)
    require(not result["failures"])
    image, = result["images"]
    raw = image["imageManifest"].encode()
    require(image["repositoryName"] == repo and image["imageId"]["imageTag"] == tag and
            "sha256:" + hashlib.sha256(raw).hexdigest() == digest == image["imageId"]["imageDigest"])
    obj = json.loads(raw)
    require(obj["config"]["digest"] == entry["config"])
    layers = [part["digest"] for part in obj["layers"]]
    require(layers and all(re.fullmatch("sha256:[a-f0-9]{64}", layer) for layer in layers))
    available = aws("ecr", "batch-check-layer-availability", *args, "--layer-digests", *layers)
    require(not available["failures"] and
            {v["layerDigest"] for v in available["layers"] if v["layerAvailability"] == "AVAILABLE"} == set(layers))
    require(aws("ecr", "get-download-url-for-layer", *args, "--layer-digest", layers[0],
                "--query", "layerDigest") == layers[0])
    conn = http.client.HTTPSConnection(REGISTRY, timeout=12)
    try:
        conn.request("HEAD", "/v2/" + repo + "/manifests/" + digest,
                     headers={"Authorization": authorization, "Accept": obj["mediaType"]})
        res = conn.getresponse()
        require(res.status == 200 and res.getheader("Docker-Content-Digest") == digest)
    finally:
        conn.close()


def protected(path, mode):
    s = path.lstat()
    require(s.st_uid == s.st_gid == 0 and stat.S_IMODE(s.st_mode) == mode and
            (stat.S_ISDIR(s.st_mode) if mode == 0o700 else stat.S_ISREG(s.st_mode) and s.st_nlink == 1))
    for parent in path.parents:
        info = parent.lstat()
        require(info.st_uid == 0 and stat.S_ISDIR(info.st_mode) and not info.st_mode & 0o022)


def main():
    require(len(sys.argv) == 1 and os.geteuid() == 0 and socket.gethostname() == "libraflow-dev")
    images = json.loads(sys.stdin.buffer.read(8193))
    validate_request(images)
    for path, mode in [(SECRET.parent, 0o700), (SECRET, 0o600), (PLUGIN, 0o755),
                       (CONFIG, 0o600), (DROP, 0o600)]:
        protected(path, mode)
    require(hashlib.sha256(PLUGIN.read_bytes()).hexdigest() ==
            "93cb405e50ac98fe1bd18757a1900794c14111705bd996f19728791aca9b5590")
    require(hashlib.sha256(CONFIG.read_bytes()).hexdigest() == "2611c3e96ef26f220157a1f78e3ec78a41e7ce3a46c93a98fab941090ca6a9b6")
    require(hashlib.sha256(DROP.read_bytes()).hexdigest() == "d648be1e9dfc639ffd03dcc0345005c432bee18e2135f99e474ea35373e9bbd4")
    pid = int(subprocess.check_output(["/usr/bin/systemctl", "show", "k3s", "-p", "MainPID",
                                       "--value"], env=ENV, timeout=5))
    require(pid > 1 and Path(f"/proc/{pid}").stat().st_ctime_ns >= max(
        CONFIG.stat().st_mtime_ns, DROP.stat().st_mtime_ns, PLUGIN.stat().st_mtime_ns))
    node = command(["/usr/local/bin/k3s", "kubectl", "--kubeconfig=/etc/rancher/k3s/k3s.yaml",
                    "get", "node", "libraflow-dev", "-o", "json"])
    check_node(node, shutil.disk_usage("/var/lib/rancher/k3s"))
    require(aws("sts", "get-caller-identity")["Arn"] == USER)
    token = provider(REGISTRY + "/trainee-30260-libraflow-ecr-frontend@" + images["frontend"]["manifest"])
    for name in sorted(images):
        probe(name, images[name], token)
    print("DEV node and five ECR digests ready")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("DEV node or registry readiness failed")
