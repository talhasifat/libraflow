"""Run a signed, approved image-only release through private SSM forwards."""
import base64
import os
from pathlib import Path
import re
import subprocess
import sys
import signal
import tempfile

import prod_tunnel as tunnel

import prod_approval as gate
import prod_node as node
import release_manifest as rm
from publish import require
from release_files import atomic, locked

REPORT = Path("reports/prod-deployment.json")


def authorized(handle, expected):
    attempt, request_hash = handle.split(".", 1)
    folder = gate.rollback.attempt(attempt)
    request = gate.rollback.private(folder / "prod-request.json")
    receipt = gate.rollback.private(folder / "prod-approval.json")
    require(receipt["decision"] == "APPROVED" and receipt["approver"] == gate.APPROVER
            and receipt["requestSha256"] == request_hash == rm.checksum(request)
            and rm.checksum(receipt) == expected and gate.REPORT.read_bytes() == rm.canonical(receipt)
            and request["attempt"] == attempt and not os.path.lexists(folder / "prod-dispatch.json"),
            "Approval missing, modified or consumed")
    manifest, proof = gate.verified()
    require(all(request[k] == v for k, v in gate.binding(manifest, proof).items()), "Approval superseded")
    require(all(receipt[k] == v for k, v in request.items()), "Decision and request disagree")
    require(gate.dd.tree_id(gate.dd.CHART).hex() == manifest["chart"]["gitTree"], "Local chart drift")
    payload = dict(instance=node.INSTANCE, manifest=manifest, approval=receipt, issuedAt=gate.now().isoformat())
    node.validate(payload, gate.now())
    return folder, payload


def sign(payload, key):
    raw = node.canonical(dict(protocol=node.GUARD_PROTOCOL, payload=payload))
    signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)], input=raw,
                               env=tunnel.BASE, capture_output=True, check=True, timeout=10).stdout
    require(len(raw) <= 12000 and len(signature) == 384, "Invalid signature input")
    return node.canonical(dict(envelope=base64.b64encode(raw).decode(), signature=base64.b64encode(signature).decode()))


def send(proc, message):
    proc.stdin.write(node.canonical(message))
    proc.stdin.flush()


def upgrade(port, step, payload, renew):
    name = step["component"]
    digest = payload["approval"]["digests"][name]
    require(gate.dd.tree_id(gate.dd.CHART).hex() == payload["manifest"]["chart"]["gitTree"], "Chart drift")
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="libraflow-prod-") as tmp:
        api = node.ScopedKube(tmp, f"https://127.0.0.1:{port}", tunnel.CA, renew)
        api.check_identity()
        last, = rm.parse(api.run("helm", "history", "libraflow", "--max", "1", "-o", "json"))
        require(last["status"] == "deployed" and int(last["revision"]) == step["revision"], "Revision drift")
        values = rm.parse(api.run("helm", "get", "values", "libraflow", "-o", "json"))
        values["applications"][name]["image"]["digest"] = digest
        data = node.canonical(values)
        require(node.sha(data) == step["valuesSha256"], "Unapproved Helm values")
        node.shutdown_budget(payload["power"], gate.now(), minutes=15)
        try:
            # Record a terminal Helm revision before waiting for readiness.
            api.run("helm", "upgrade", "libraflow", str(gate.dd.CHART), "--reset-values", "-f", "-", "--no-hooks",
                    "--history-max", "20", timeout=90, data=data)
        except subprocess.CalledProcessError as exc:
            # The guard only rolls back a verified terminal release.
            raise node.UpgradeFailed(name) from exc
        try:
            api.run("kubectl", "rollout", "status", "deployment/libraflow-"+name, "--timeout=5m", timeout=360)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            # The Helm writer finished. A timeout in this read-only watch is safe to report.
            raise node.UpgradeFailed(name) from exc


def same_attempt(result, approval):
    require(result["instance"] == node.INSTANCE and result["build"] == approval["build"]
            and result["approvalSha256"] == rm.checksum(approval) and result["manifest"] == approval["manifest"],
            "Invalid deployment proof")


def proof(result, approval, report):
    same_attempt(result, approval)
    require(result["status"] == "success" and result["step"] == "complete"
            and result["digests"] == approval["digests"] and result["health"] == list(node.APPS)
            and re.fullmatch("[0-9a-f]{64}", result["knownGoodSha256"])
            and set(result["previousDigests"]) == set(node.APPS)
            and all(re.fullmatch("sha256:[a-f0-9]{64}", d) for d in result["previousDigests"].values()),
            "Invalid deployment proof")
    changed = [n for n in node.APPS if result["previousDigests"][n] != approval["digests"][n]]
    require(result["completed"] == changed == report["completed"] and type(result["previousRevision"]) is int
            and result["revision"] == result["previousRevision"] + len(changed), "Invalid rollout receipt")
    if changed:
        require(re.fullmatch("[0-9a-f]{64}", result["backup"]["sha256"]), "Missing backup proof")
        report["backupSha256"] = result["backup"]["sha256"]
    report.update({k: result[k] for k in ("previousRevision", "previousDigests", "revision", "digests",
                                          "health", "knownGoodSha256")})


def failure(result, approval, report):
    same_attempt(result, approval)
    status = result["status"]
    if status == "recovered":
        require(result["step"] == "rollback-verified" and result["rollbackTarget"] == result["previousRevision"]
                and result["recoveredDigests"] == result["previousDigests"]
                and set(result["recoveredDigests"]) == set(node.APPS)
                and all(re.fullmatch(r"sha256:[0-9a-f]{64}", d) for d in result["recoveredDigests"].values())
                and type(result["recoveryRevision"]) is int
                and result["recoveryRevision"] >= result["rollbackTarget"]
                and len(result["availabilitySamples"]) == 3
                and re.fullmatch("[0-9a-f]{64}", result["knownGoodSha256"]),
                "Invalid recovery proof")
        report.update({k: result[k] for k in ("rollbackTarget", "rollbackApplied", "recoveryRevision",
                                              "recoveredDigests", "availabilitySamples", "knownGoodSha256")})
    else:
        require(status in ("blocked", "recovery-blocked", "rollback-failed"), "Unexpected guard status")
    report.update(status=status, step=result["step"])
    raise ValueError("PROD release failed")


def exchange(proc, port, payload, report):
    packet = sign(payload, Path(os.environ["PROD_SIGNING_KEY"]))
    node.validate(payload, gate.now())
    proc.stdin.write(packet)
    proc.stdin.flush()
    remaining = list(node.APPS)
    failed = False
    while True:
        message = node.receive(proc.stdout, 700)
        if "status" in message:
            exit_code = proc.wait(timeout=15)
            if message["status"] != "success":
                failure(message, payload["approval"], report)
            require(exit_code == 0 and not failed, "Guard failed")
            proof(message, payload["approval"], report)
            return
        name = message["component"]
        require(not failed and name in remaining, "Duplicate or out-of-order upgrade")
        remaining = remaining[remaining.index(name)+1:]
        report.update(step="upgrade", component=name)

        def renew():
            send(proc, {"renew": name})
            reply = node.receive(proc.stdout, 40)
            require(reply.get("credential") == name, "Unexpected credential response")
            return reply

        try:
            upgrade(port, message, payload, renew)
        except node.UpgradeFailed:
            failed = True
            report["step"] = "wait-for-recovery"
            send(proc, {"failed": name})
        else:
            report["completed"].append(name)
            send(proc, {"completed": name})


def deliver(payload, report, env):
    with tunnel.forward(6443, env) as api, tunnel.forward(22, env) as ssh:
        tunnel.check_tls(api)
        with tunnel.guard(ssh) as proc:
            exchange(proc, api, payload, report)


def main():
    os.umask(0o077)
    report = dict(status="blocked", step="approval", instance=node.INSTANCE, completed=[])
    folder = None
    try:
        with locked(gate.dd.DELIVERY):
            attempt, payload = authorized(os.environ["PROD_REQUEST"], os.environ["PROD_RECEIPT"])
            approval = payload["approval"]
            report.update(step="authorization", manifest=approval["manifest"], build=approval["build"],
                          approvalSha256=rm.checksum(approval))
            env = tunnel.preflight()
            report["step"] = "operational-preflight"
            payload["power"] = tunnel.power_readback(env)
            payload["issuedAt"] = gate.now().isoformat()
            node.validate(payload, gate.now())
            report.update(step="tunnel", shutdown=payload["power"])
            atomic(attempt / "prod-dispatch.json", rm.canonical(report))
            folder = attempt
            deliver(payload, report, env)
            report.update(status="success", step="complete")
    finally:
        if folder is not None:
            atomic(folder / "prod-result.json", rm.canonical(report))
        atomic(REPORT, rm.canonical(report))
        print("PROD", report["status"], report["step"])


if __name__ == "__main__":
    def interrupted(*_):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise InterruptedError("Jenkins cancelled delivery")

    signal.signal(signal.SIGTERM, interrupted)
    try:
        main()
    except Exception as exc:
        print("Promotion stopped:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
