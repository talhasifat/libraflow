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
        if path.startswith(("docs/", "evidence/")):
            continue
        if path.lower().endswith(".md") and not path.startswith("infra/terraform/"):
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
        elif path.startswith("infra/terraform/") or path in ("jenkins/infrastructure.sh", "jenkins/ecr-publisher-policy.json"):
            terraform = True
        elif path.startswith(("infra/databricks/", "infra/k3s/loan-export", "scripts/run-loan-export")):
            tests.add("loan-export")
        else:
            # CI, shared configuration and unknown paths need the conservative gate.
            builds.update(TARGETS)
            tests.update(TARGETS)
            helm = True
    return dict(build=sorted(builds), test=sorted(tests), helm=helm, terraform=terraform)


def changes(base, head):
    full = not base or subprocess.run(
        ["git", "merge-base", "--is-ancestor", base, head], stderr=subprocess.DEVNULL
    ).returncode != 0
    paths = [] if full else subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"]
    ).decode("utf-8", "surrogateescape").split("\0")[:-1]
    return dict(base=base if not full else None, head=head, **select(paths, full))


def plan(base, head, infra_base=None, last_pass=""):
    result = changes(base, head)
    if infra_base is not None:
        infra = changes(infra_base, head) if infra_base != base else result
        result["infra_base"] = infra["base"]
        result["terraform"] = infra["terraform"] or (infra_base == head and last_pass != head)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("head")
    parser.add_argument("--base", default="")
    parser.add_argument("--infra-base")
    parser.add_argument("--last-pass", default="")
    args = parser.parse_args()
    print(json.dumps(plan(args.base, args.head, args.infra_base, args.last_pass), indent=2))
