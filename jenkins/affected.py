"""Compute test and build targets from tracked paths on both sides of a rename."""
import argparse
import json
import subprocess

APPS = ("frontend", "user-service", "book-service", "loan-service", "notification-service")
TARGETS = (*APPS, "loan-export")
CONTEXT = {name: ("frontend" if name == "frontend" else "services/" + name) for name in TARGETS}


def select(paths, full=False):
    builds = set(TARGETS if full else ())
    tests = set(builds)
    helm = full
    for path in paths:
        if path.startswith(("docs/", "evidence/", "infra/terraform/")) or path == "jenkins/ecr-publisher-policy.json":
            continue
        if path.lower().endswith((".md", ".tf", ".tfvars", ".tf.json", ".tfvars.json", ".tftest.hcl", ".terraform.lock.hcl")):
            continue
        target = next((k for k, v in CONTEXT.items() if path.startswith(v + "/")), None)
        if target:
            tests.add(target)
            if not path.startswith(CONTEXT[target] + "/tests/"):
                builds.add(target)
            if path.startswith("services/loan-service/migrations/"):
                tests.add("loan-export")
            if path in ("services/loan-service/requirements-dev.txt", "services/loan-service/requirements.txt"):
                tests.add("loan-export")
        elif path.startswith("helm/"):
            helm = True
            tests.add("loan-export")
        elif path.startswith(("infra/databricks/", "infra/k3s/loan-export", "scripts/run-loan-export")):
            tests.add("loan-export")
        else:
            # CI, shared configuration and unknown paths need the conservative gate.
            builds.update(TARGETS)
            tests.update(TARGETS)
            helm = True
    return dict(build=sorted(builds), test=sorted(tests), helm=helm)


def changed_paths(base, head):
    if not base or subprocess.run(
        ["git", "merge-base", "--is-ancestor", base, head], stderr=subprocess.DEVNULL
    ).returncode != 0:
        return None
    return subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"]
    ).decode("utf-8", "surrogateescape").split("\0")[:-1]


def plan(base, head, previous=""):
    paths = changed_paths(base, head)
    selected = select(paths or [], full=paths is None)
    deferred = False
    if selected["test"] and previous != head and (not previous or previous != base):
        recent = changed_paths(previous or head + "^", head)
        if recent and not select(recent)["test"]:
            selected = select([])
            deferred = True
    return dict(base=base if paths is not None else None, head=head, deferred=deferred, **selected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("head")
    parser.add_argument("--base", default="")
    parser.add_argument("--previous", default="")
    args = parser.parse_args()
    print(json.dumps(plan(args.base, args.head, args.previous), indent=2))
