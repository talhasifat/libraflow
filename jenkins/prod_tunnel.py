"""Two fixed loopback forwards. Only the AWS CLI receives the protected AWS file."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import select
import signal
import socket
import ssl
import subprocess
import time

from prod_node import INSTANCE, sha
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
