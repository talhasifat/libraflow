"""Check first-parent merges on GitHub main before enqueuing libraflow-main-ci."""
import base64
import http.cookiejar
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request

REMOTE = "git@github.com:talhasifat/libraflow.git"
MAIN = "refs/heads/main"
JOB = "/job/libraflow-main-ci"
SERVICES = {"book-service", "loan-service", "notification-service", "user-service"}
RUNTIME = {"Dockerfile", ".dockerignore", "package.json", "package-lock.json",
           "requirements.txt", "alembic.ini", "index.html", "vite.config.js",
           "nginx.conf.template"}


def application(path):
    parts = path.split("/")
    if parts[0] == "frontend":
        parts = parts[1:]
    elif len(parts) >= 3 and parts[0] == "services" and parts[1] in SERVICES:
        parts = parts[2:]
    else:
        return False
    if len(parts) == 1:
        return parts[0] in RUNTIME
    if not parts or parts[0] not in {"app", "src", "public", "migrations", "prisma"}:
        return False
    return not (set(parts[:-1]) & {"test", "tests", "__tests__", "docs"} or
                re.search(r"(^test_|_test\.py$|\.(test|spec)\.|\.md$)", parts[-1], re.I))


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf8", "surrogateescape").strip("\r\n")


def changed(base, head):
    paths = git("diff", "--no-renames", "--name-only", "-z", base, head, "--", "frontend", "services")
    return {p for p in paths.split("\0") if p and application(p)}


def eligible(base, head):
    """Coalesce merges between polls. Exclude direct commits and reverted changes."""
    if base == head:
        return False
    commits = git("rev-list", "--first-parent", "--parents", base + ".." + head).splitlines()
    if not commits or commits[-1].split()[1:2] != [base]:
        raise ValueError("main history diverged; review before resetting the polling baseline")
    net = changed(base, head)
    for line in commits:
        commit, parent, *others = line.split()
        if len(others) == 1 and net.intersection(changed(parent, commit)):
            return True
    return False


def enqueue():
    """Only contact the local Jenkins controller, with CSRF protection and no redirects."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    password = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "CI_ADMIN_PASSWORD").read_bytes().strip()
    headers = {"Authorization": "Basic " + base64.b64encode(b"libraflow-ci-admin:" + password).decode()}

    def request(path, data=None):
        req = urllib.request.Request("http://192.168.56.57:8080" + path, data=data, headers=headers)
        return client.open(req, timeout=25)

    with request(JOB + "/api/json?tree=buildable,inQueue,lastBuild[building]") as response:
        job = json.load(response)
    if not job["buildable"] or job["inQueue"] or (job.get("lastBuild") or {}).get("building"):
        return False
    with request("/crumbIssuer/api/json") as response:
        crumb = json.load(response)
    headers[crumb["crumbRequestField"]] = crumb["crumb"]
    with request(JOB + "/build?delay=0sec", b"") as response:
        if response.status != 201:
            raise RuntimeError("Jenkins did not confirm queue admission")
    return True


def process(head, submit, cursor=Path("last-main")):
    base = cursor.read_text().strip() if cursor.exists() else None
    if base == head:
        return "unchanged"
    decision = "initial baseline" if base is None else "skipped"
    if base and eligible(base, head):
        if not submit():
            return "deferred"
        decision = "queued"
    tmp = cursor.with_suffix(".next")
    tmp.write_text(head + "\n")
    tmp.replace(cursor)
    return decision


def main():
    if sys.argv[1:] not in ([], ["--check"]):
        raise SystemExit("usage: poll_main.py [--check]")
    key = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "GITHUB_DEPLOY_KEY"
    os.environ["GIT_SSH_COMMAND"] = (
        f"ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -i {key} "
        "-o StrictHostKeyChecking=yes -o UserKnownHostsFile=/etc/libraflow/ci/github-known-hosts"
    )
    if not Path("main.git").exists():
        git("init", "--bare", "--quiet", "main.git")
    os.chdir("main.git")
    git("fetch", "--quiet", "--no-tags", REMOTE, MAIN + ":refs/remotes/origin/main")
    head = git("rev-parse", "FETCH_HEAD")
    if sys.argv[1:] == ["--check"]:
        print(head, "eligible" if eligible(git("rev-parse", head + "^1"), head) else "skipped")
        return
    print(head, process(head, enqueue))


if __name__ == "__main__":
    main()
