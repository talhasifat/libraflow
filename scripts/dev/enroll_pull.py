"""One-time DEV enrollment. Only the remote root file receives the secret."""
import json
import os
from pathlib import Path
import subprocess
import sys

NAME = "trainee-30260-libraflow-dev-ecr-pull"
ACCOUNT = "072262450408"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY"
REMOTE = """set -eu
test "$(hostname -s)" = libraflow-dev
ip -4 -o addr | grep -q '192.168.56.57/'
test "$(sudo -n cat /sys/class/dmi/id/product_uuid)" = 846da7e6-98cd-8642-b735-f547ec9acb34
sudo -n test ! -L /etc/libraflow/dev-ecr
sudo -n test ! -e /etc/libraflow/dev-ecr/credentials
"""
INSTALL = """sudo -n /bin/bash -c 'set -euo pipefail
umask 077
dir=/etc/libraflow/dev-ecr
install -d -m0700 -o root -g root "$dir"
file=$(mktemp "$dir/.enroll.XXXXXXXX")
trap "unlink $file" EXIT
cat > "$file"
test -s "$file"
sync -f "$file"
ln -T "$file" "$dir/credentials"
sync -f "$dir"
'"""


def aws(*args):
    raw = subprocess.check_output(["aws", *args, "--region", "us-east-2", "--no-cli-pager",
                                   "--output", "json"], stderr=subprocess.DEVNULL)
    return json.loads(raw) if raw else None


def enroll(ssh):
    # Never accept an arbitrary remote shell or a user-supplied IAM target.
    user = aws("iam", "get-user", "--user-name", NAME)["User"]
    if (user["Arn"] != f"arn:aws:iam::{ACCOUNT}:user/{NAME}" or
            user["PermissionsBoundary"]["PermissionsBoundaryArn"] != BOUNDARY or
            {t["Key"]: t["Value"] for t in user["Tags"]}.get("Owner") != "trainee-30260"):
        raise ValueError("user")
    policy = "trainee-30260-libraflow-dev-ecr-read"
    expected = Path(__file__).resolve().parents[2] / "jenkins/dev-ecr-pull-policy.json"
    if (aws("iam", "get-user-policy", "--user-name", NAME, "--policy-name", policy)["PolicyDocument"]
            != json.loads(expected.read_bytes())):
        raise ValueError("policy")
    for command, key, expected_value in [
        ("list-access-keys", "AccessKeyMetadata", []), ("list-groups-for-user", "Groups", []),
        ("list-attached-user-policies", "AttachedPolicies", []), ("list-user-policies", "PolicyNames", [policy])
    ]:
        if aws("iam", command, "--user-name", NAME)[key] != expected_value:
            raise ValueError("unexpected access")
    subprocess.run(ssh + [REMOTE], stdin=subprocess.DEVNULL, check=True, timeout=25)
    key = aws("iam", "create-access-key", "--user-name", NAME)["AccessKey"]
    try:
        data = ("[default]\naws_access_key_id = " + key["AccessKeyId"] +
                "\naws_secret_access_key = " + key["SecretAccessKey"] + "\n").encode()
        subprocess.run(ssh + [REMOTE + INSTALL], input=data, check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except BaseException:
        aws("iam", "update-access-key", "--user-name", NAME, "--access-key-id",
            key["AccessKeyId"], "--status", "Inactive")
        raise


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Supply the operational Vagrant private key path and verified known_hosts path")
    os.environ.update(AWS_MAX_ATTEMPTS="1", AWS_PAGER="", AWS_CLI_AUTO_PROMPT="off")
    try:
        enroll(["ssh", "-T", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o",
                "StrictHostKeyChecking=yes", "-o", "HostKeyAlgorithms=ssh-ed25519",
                "-o", "UserKnownHostsFile=" + sys.argv[2], "-i", sys.argv[1],
                "-p", "2222", "vagrant@127.0.0.1"])
    except Exception:
        sys.exit("Enrollment stopped. Check IAM key status and protected destination before retrying.")
    print("Dedicated DEV enrollment completed. Verify the caller from the node before activation.")
