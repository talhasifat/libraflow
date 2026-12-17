"""Operator-only CD-08 verification on the assigned node. No live Helm writes."""
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

BASE = Path("/usr/local/lib/libraflow/prod-guard")
spec = importlib.util.spec_from_file_location("guard", Path(__file__).with_name("prod_node.py"))
node = importlib.util.module_from_spec(spec)
spec.loader.exec_module(node)
ca = "/var/lib/rancher/k3s/server/tls/server-ca.crt"
require = node.require
account = "system:serviceaccount:libraflow-prod:jenkins-deployer"


def snapshot():
    rev = node.revision()
    require(rev == 6, "Unexpected release")
    values = json.loads(node.helm("get", "values", "libraflow", "-o", "json"))
    digests = {n: values["applications"][n]["image"]["digest"] for n in node.APPS}
    node.runtime(digests)
    node.capacity()
    node.migrations()
    state = node.protected()
    state["workloads"] = sorted((x["metadata"]["uid"], x["metadata"]["generation"])
                                for x in node.get("deployments,statefulsets")["items"])
    state["pods"] = sorted(x["metadata"]["uid"] for x in node.get("pods")["items"])
    state["helm"] = node.sha(node.helm("get", "manifest", "libraflow"))
    state["values"] = node.sha(node.canonical(values))
    print("revision", rev, "workloads", len(state["workloads"]), "claims", len(state["volumes"]),
          "runtime, migrations, exporter, provider, broker and health passed", node.sha(node.canonical(state)), flush=True)
    return node.sha(node.canonical(state))


def issue():
    status = json.loads(node.kube("create", "token", node.DEPLOYER, "--duration=10m", "-o", "json"))["status"]
    until = dt.datetime.fromisoformat(status["expirationTimestamp"].replace("Z", "+00:00"))
    require(540 < (until-node.now()).total_seconds() < 620, "Unexpected credential lifetime")
    print("Token issued", node.now().isoformat(), "expires", until.isoformat(), flush=True)
    return status["token"], until


def verify(token, checks=False, expired=False):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp, tempfile.TemporaryFile(dir=tmp) as cfg:
        cluster = {"server":"https://127.0.0.1:6443", "certificate-authority":ca, "tls-server-name":"127.0.0.1"}
        cfg.write(node.canonical({"apiVersion":"v1", "kind":"Config", "clusters":[{"name":"prod","cluster":cluster}],
            "users":[{"name":"ci","user":{"token":token}}], "contexts":[{"name":"prod","context":{
            "cluster":"prod","user":"ci","namespace":node.NS}}], "current-context":"prod"}))
        cfg.flush()
        env = dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME=tmp, KUBECONFIG=f"/proc/self/fd/{cfg.fileno()}",
                   HELM_DRIVER="configmap")

        def tool(toolname, *args, deny=None):
            r = subprocess.run([toolname, "-n", node.NS, *args], capture_output=True, timeout=35, env=env,
                               pass_fds=(cfg.fileno(),))
            if deny:
                require(r.returncode != 0 and any(x in r.stderr.lower() for x in deny), "Unexpected denial outcome")
                return
            if r.returncode:
                print("tool failure", toolname, args[:2], "exit", r.returncode, flush=True)
                raise ValueError("restricted tool check failed")
            return r.stdout

        if expired:
            tool("kubectl", "get", "deployments", "-o", "name",
                 deny=(b"unauthorized", b"provide credentials", b"logged in"))
            print("Expired token rejected", node.now().isoformat(), flush=True)
            return
        who = json.loads(tool("kubectl", "auth", "whoami", "-o", "json"))["status"]["userInfo"]["username"]
        require(who == account, "Unexpected identity")
        last, = json.loads(tool("helm", "history", "libraflow", "--max", "1", "-o", "json"))
        require(int(last["revision"]) == 6 and last["status"] == "deployed", "Helm drift")
        manifest = tool("helm", "get", "manifest", "libraflow")
        require(len(node.objects(manifest)) == 43, "Helm inventory")
        values = json.loads(tool("helm", "get", "values", "libraflow", "-o", "json"))
        require(values["environment"] == "prod", "Wrong environment")
        print("Scoped identity and Helm history/values/43 objects verified", node.now().isoformat(), flush=True)
        if not checks:
            return
        # Read existing history and calculate both operations against the same revision.
        # No hooks or real resource writes are permitted in this verifier.
        require(tool("helm", "version", "--template", "{{.Version}}").strip() == b"v3.22.1", "Unknown Helm")
        preview = json.loads(tool("helm", "upgrade", "libraflow", str(BASE/"chart"), "--dry-run=server",
                                  "--no-hooks", "--reuse-values", "-o", "json"))
        require(node.objects(preview["manifest"]) == node.objects(manifest), "Unexpected render changes")
        tool("helm", "rollback", "libraflow", "6", "--dry-run", "--no-hooks")
        print("Helm upgrade and same-revision rollback previews passed, hooks disabled", flush=True)
        for volume in ({"name":"new","emptyDir":{}},
                       {"name":"new","projected":{"sources":[{"serviceAccountToken":{"path":"token"}}]}},
                       {"name":"new","hostPath":{"path":"/nonexistent-probe"}}):
            data = json.dumps(dict(spec=dict(template=dict(spec=dict(volumes=[volume])))))
            tool("kubectl", "patch", "deployment/libraflow-user-service", "--dry-run=server",
                 "--type=strategic", "-p", data, "-o", "name", deny=(b"libraflow-prod-jenkins",))
        print("Added volume, projected token and host path denied in dry runs", flush=True)
        for name in node.APPS:
            current = node.image(name, values["applications"][name]["image"]["digest"])
            def patch(ref, deny=None):
                pod = dict(containers=[dict(name=name, image=ref)])
                if name in ("user-service", "loan-service"):
                    pod["initContainers"] = [dict(name="migrate", image=ref)]
                data = json.dumps(dict(spec=dict(template=dict(spec=pod))))
                tool("kubectl", "patch", "deployment/libraflow-"+name, "--dry-run=server",
                     "--type=strategic", "-p", data, "-o", "name", deny=deny)
            patch(current)
            patch("example.invalid/rejected:latest", deny=(b"libraflow-prod-jenkins",))
        print("Admission dry runs: five current image patches accepted, five foreign tags denied", flush=True)
        for name, deny in [("sh.helm.release.v1.libraflow.v999999", None),
                           ("libraflow-unrelated-probe", (b"libraflow-prod-jenkins",))]:
            tool("kubectl", "create", "configmap", name, "--dry-run=server", "-o", "name", deny=deny)
        print("Helm record creation admitted, unrelated ConfigMap denied (server dry run)", flush=True)
        for verb, resource in [("get","secrets"),("create","pods/exec"),("create","serviceaccounts/token"),
                               ("patch","cronjobs.batch"),("patch","statefulsets.apps"),
                               ("delete","persistentvolumeclaims"),("create","rolebindings.rbac.authorization.k8s.io"),
                               ("patch","deployments.apps/unrelated")]:
            parts = resource.split("/")
            rest = [parts[0],"--subresource="+parts[1]] if verb == "create" and len(parts)==2 else [resource]
            r = subprocess.run(["kubectl","-n",node.NS,"auth","can-i",verb,*rest],capture_output=True,env=env,
                               timeout=15,pass_fds=(cfg.fileno(),))
            require(r.returncode==1 and r.stdout.strip()==b"no", "RBAC denial missing")
        print("Eight prohibited RBAC actions denied", flush=True)
        for verb in ("create","update","delete"):
            require(tool("kubectl","auth","can-i",verb,"configmaps").strip()==b"yes", "Missing Helm storage verb")
        print("Helm ConfigMap RBAC checks passed", flush=True)


def main():
    os.umask(0o077)
    require(os.geteuid()==0 and Path("/var/lib/cloud/data/instance-id").read_text().strip()==node.INSTANCE,
            "Wrong node")
    if sys.argv[1:] == ["before"]:
        Path("before.sha").write_text(snapshot())
    elif sys.argv[1:] == ["after"]:
        require(snapshot()==Path("before.sha").read_text(), "Protected state changed")
        print("Protected snapshot unchanged")
    elif sys.argv[1:] == ["preview"]:
        verify(issue()[0], True)
        require(node.revision() == 6, "Revision drift")
    elif sys.argv[1:] == ["renew"]:
        start = time.monotonic()
        first, end = issue()
        verify(first, True)
        time.sleep(max(0, (end-node.now()).total_seconds()-120))
        second, later = issue()
        require(second != first and later > end, "No renewal")
        verify(second)
        time.sleep(max(0, (end-node.now()).total_seconds()+70))
        verify(first, expired=True)
        verify(second, True)
        print("Renewed access passed after", round(time.monotonic()-start), "seconds", flush=True)
    else:
        raise ValueError("Unknown mode")


if __name__ == "__main__":
    main()
