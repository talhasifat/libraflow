"""Two fixed loopback forwards. Only the AWS CLI receives the protected AWS file."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import datetime as dt
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import ssl
import subprocess
import time

from zoneinfo import ZoneInfo

from prod_node import INSTANCE, STOP_PREFIX, now, sha, shutdown_budget
from publish import require
from release_files import ancestors, inspect_path

CONFIG = Path("/etc/libraflow/ci/prod")
CA = CONFIG / "server-ca.crt"
HOSTS = CONFIG / "known_hosts"
CA_SHA = "1485fac44bf56ea596ca58798efa63a66eb1c16c2f7c4aeabc3b34e3867147ca"
BASE = dict(PATH="/usr/local/bin:/usr/bin:/bin", HOME="/nonexistent")
AWS = ["aws", "--region", "us-east-2", "--no-cli-pager"]


def preflight():
    for path in (CA, HOSTS, CONFIG/"authorized-arn"):
        ancestors(path, 0)
        inspect_path(path, owner=0)
    require(sha(CA.read_bytes()) == CA_SHA, "Unexpected PROD CA")
    expected = (CONFIG/"authorized-arn").read_text().strip()
    require(re.fullmatch(r"arn:aws:iam::072262450408:user/[\w+=,.@/-]+", expected)
            and not expected.split("/")[-1].startswith("trainee-30260-libraflow-"), "Bad operator pin")
    env = dict(BASE, AWS_SHARED_CREDENTIALS_FILE=os.environ["PROD_AWS_FILE"],
               AWS_CONFIG_FILE="/dev/null", AWS_EC2_METADATA_DISABLED="true", AWS_MAX_ATTEMPTS="1")
    caller = subprocess.run(AWS + ["sts", "get-caller-identity", "--query", "Arn", "--output", "text"],
                            env=env, capture_output=True, check=True, timeout=20)
    require(caller.stdout.decode().strip() == expected, "Wrong AWS principal")
    return env


# These five Scheduler resources kept their original midnight keys when
# their stop times moved earlier. Only these exact Dhaka timestamps qualify.
EARLY_STOPS = {
    "20261223": "2026-12-22T18:30:00",
    "20261224": "2026-12-23T18:30:00",
    "20261225": "2026-12-24T18:30:00",
    "20261229": "2026-12-28T18:30:00",
    "20261230": "2026-12-29T18:30:00",
}


def power_readback(env):
    """Read the assigned instance and its enabled one-time shutdowns."""
    def aws(service, command, *args):
        result = subprocess.run(AWS + [service, command, *args, "--output", "json"],
                                env=env, capture_output=True, check=True, timeout=20)
        return json.loads(result.stdout)

    rows = aws("ec2", "describe-instance-status", "--instance-ids", INSTANCE)["InstanceStatuses"]
    require(len(rows) == 1 and rows[0]["InstanceId"] == INSTANCE and
            rows[0]["InstanceState"]["Name"] == "running" and rows[0]["SystemStatus"]["Status"] == "ok" and
            rows[0]["InstanceStatus"]["Status"] == "ok", "PROD EC2 is not running and healthy")
    zone = ZoneInfo("Asia/Dhaka")
    minimum_date = (now().astimezone(zone).date() - dt.timedelta(days=1)).strftime("%Y%m%d")
    schedules = aws("scheduler", "list-schedules", "--group-name", "default",
                    "--name-prefix", STOP_PREFIX, "--state", "ENABLED")["Schedules"]
    require(0 < len(schedules) <= 64, "No bounded set of enabled PROD stop schedules")
    names = []
    for row in schedules:
        name = row["Name"]
        require(re.fullmatch(re.escape(STOP_PREFIX) + r"[0-9]{8}", name) and
                row["GroupName"] == "default" and row["State"] == "ENABLED", "Unexpected PROD stop schedule")
        if name[len(STOP_PREFIX):] >= minimum_date:
            names.append(name)
    with ThreadPoolExecutor(max_workers=6) as pool:
        details = list(pool.map(lambda name: aws("scheduler", "get-schedule", "--name", name,
                                                "--group-name", "default"), names))
    observed = now()
    future = []
    for name, row in zip(names, details):
        target = row["Target"]
        expression = re.fullmatch(r"at\((\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\)", row["ScheduleExpression"])
        require(row["Name"] == name and row["GroupName"] == "default" and row["State"] == "ENABLED" and
                row["ScheduleExpressionTimezone"] == "Asia/Dhaka" and row["FlexibleTimeWindow"]["Mode"] == "OFF" and
                target["Arn"] == "arn:aws:scheduler:::aws-sdk:ec2:stopInstances" and
                target["RoleArn"] == "arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-scheduler" and
                json.loads(target["Input"]) == {"InstanceIds": [INSTANCE]} and expression, "Unsafe PROD shutdown target")
        at = dt.datetime.fromisoformat(expression[1]).replace(tzinfo=zone).astimezone(dt.timezone.utc)
        key = name[len(STOP_PREFIX):]
        if key in EARLY_STOPS:
            require(expression[1] == EARLY_STOPS[key], "Unexpected rescheduled shutdown time")
        else:
            require(at.astimezone(zone).strftime("%Y%m%d") == key, "Shutdown name differs from date")
        retry = target.get("RetryPolicy", {}).get("MaximumEventAgeInSeconds", 86400)
        require(type(retry) is int and 0 <= retry <= 86400, "Invalid shutdown retry age")
        require(not at <= observed <= at + dt.timedelta(seconds=retry), "A scheduled PROD shutdown may still be retried")
        if at > observed:
            future.append((at, name))
    require(future, "No future enabled PROD shutdown schedule")
    stop, name = min(future)
    proof = dict(observedAt=observed.isoformat(), stopAt=stop.isoformat(), schedule=name)
    shutdown_budget(proof, observed, minutes=45, fresh=True)
    return proof


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)


@contextmanager
def forward(remote, env):
    require(remote in (22, 6443), "Unexpected port")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = AWS + ["ssm", "start-session", "--target", INSTANCE, "--document-name",
                     "AWS-StartPortForwardingSession", "--parameters",
                     f"portNumber={remote},localPortNumber={port}"]
    with subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, start_new_session=True) as proc:
        session = None
        try:
            limit = time.monotonic() + 25
            output = b""
            while True:
                waiting = limit - time.monotonic()
                require(waiting > 0 and select.select([proc.stdout], [], [], waiting)[0], "SSM not ready")
                chunk = os.read(proc.stdout.fileno(), 4096)
                require(chunk and len(output) < 16384, "SSM startup failed")
                output += chunk
                session = re.search(rb"SessionId:\s*([\w.@+=,-]+)\s", output)
                if session and f"Port {port} opened".encode() in output:
                    break
            require(proc.poll() is None, "SSM exited")
            yield port
        finally:
            try:
                if session:
                    subprocess.run(AWS + ["ssm", "terminate-session", "--session-id", session[1].decode()],
                                   env=env, capture_output=True, check=True, timeout=12)
            finally:
                stop(proc)


def check_tls(port):
    context = ssl.create_default_context(cafile=str(CA))
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        with context.wrap_socket(sock, server_hostname="127.0.0.1"):
            pass


@contextmanager
def guard(port):
    # No remote command, interactive shell, agent, forwarding or trust-on-first-use.
    ssh = ["ssh", "-F", "/dev/null", "-T", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
           "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlias=" + INSTANCE,
           "-o", "UserKnownHostsFile=" + str(HOSTS), "-o", "GlobalKnownHostsFile=/dev/null",
           "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
           "-i", os.environ["PROD_GUARD_KEY"], "-p", str(port), "libraflow-guard@127.0.0.1", "guard"]
    with subprocess.Popen(ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env=BASE, start_new_session=True) as proc:
        try:
            yield proc
        finally:
            stop(proc)
