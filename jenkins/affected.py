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
    helm = terraform = full
    for path in paths:
        if path.startswith(("docs/", "evidence/")) or path.lower().endswith(".md"):
            continue
        target = next((k for k, v in CONTEXT.items() if path.startswith(v + "/")), None)
        if target:
            tests.add(target)
            if not path.startswith(CONTEXT[target] + "/tests/"):
                builds.add(target)
            if path.startswith("services/loan-service/migrations/"):
                tests.add("loan-export")
        elif path.startswith("helm/"):
            helm = True
            tests.add("loan-export")
        elif path.startswith("infra/terraform/"):
            terraform = True
        elif path.startswith(("infra/databricks/", "infra/k3s/loan-export", "scripts/run-loan-export")):
            tests.add("loan-export")
        else:
            # CI, shared configuration and unknown paths need the conservative gate.
            builds.update(TARGETS)
            tests.update(TARGETS)
            helm = terraform = True
    return dict(build=sorted(builds), test=sorted(tests), helm=helm, terraform=terraform)


def plan(base, head):
    full = not base or subprocess.run(
        ["git", "merge-base", "--is-ancestor", base, head], stderr=subprocess.DEVNULL
    ).returncode != 0
    paths = [] if full else subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"]
    ).decode("utf-8", "surrogateescape").split("\0")[:-1]
    return dict(base=base if not full else None, head=head, **select(paths, full))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("head")
    parser.add_argument("--base", default="")
    args = parser.parse_args()
    print(json.dumps(plan(args.base, args.head), indent=2))
