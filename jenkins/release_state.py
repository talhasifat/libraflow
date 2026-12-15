"""Publishing-mode ledger. Serialize the main job and approved maintenance operations."""
import argparse
import os
import re
from pathlib import Path

import affected
import publish
import release_recovery as recovery
from release_files import atomic, locked, remove_record
from publish import require
from release_manifest import (JOB, REGISTRY, SEED, artifacts, bootstrap, canonical, chart_identity,
                              checksum, generate, parse, report_names, validate_plan)

# Pinned after validating the five original evidence files and six exact ECR responses.
ANCHOR = "6ae192e8dc5bf255433af842d6a7c268a79509c19f96fbc8c8e152a9716f21a5"
ANCHOR_RECEIPT = "f2692177f6fc99cb5f9ba45a0681857c512b8f30a085e43e9a07295e17bef531"


def read(path):
    return parse(path.read_bytes())


def save(path, value):
    atomic(path, canonical({"value": value, "sha256": checksum(value)}))


def checked(path):
    blob = read(path)
    require(checksum(blob["value"]) == blob["sha256"], f"Damaged release record {path.name}")
    return blob["value"]


def eligible(publishing, plan):
    return publishing and not plan["deferred"] and bool(plan["build"] or plan["helm"])


def interval(base, head):
    require(all(isinstance(s, str) and re.fullmatch("[0-9a-f]{40}", s) for s in (base, head)),
            "Invalid Git interval")
    paths = affected.changed_paths(base, head)
    require(paths is not None, "Missing or divergent Git history")
    return affected.select(paths)


def unchanged(base, cursor):
    delta = interval(base, cursor)
    require(not delta["build"] and not delta["helm"], "Cursor skips application or Helm changes")


def exact_plan(base, selection):
    validate_plan(selection)
    require(selection == dict(base=base, head=selection["head"], deferred=False,
                              **interval(base, selection["head"])), "Git selection mismatch")


def check_pair(reports, candidate):
    for name, expected in artifacts(candidate).items():
        require(recovery.file_bytes(reports / name) == expected, "Workspace manifest or checksum mismatch")


class Store:
    def __init__(self, state):
        self.root = state / "releases"
        self.marker = state / "true"
        self.pointer = self.root / "current.json"
        self.intent = self.root / "transaction.json"
        self.pending = self.root / "pending"
        self.audits = self.root / "recoveries"

    def history(self, digest):
        require(re.fullmatch("[0-9a-f]{64}", digest), "Invalid release address")
        return self.root / "published" / digest

    @staticmethod
    def files(candidate, receipt):
        return {**artifacts(candidate), "verification.json": canonical(receipt),
                "selection.json": canonical(receipt["selection"]),
                "release.jsonl": b"".join(canonical(r) for r in receipt["rows"])}

    def persist(self, candidate, receipt):
        folder = self.history(checksum(candidate))
        for name, data in self.files(candidate, receipt).items():
            path = folder / name
            if path.exists():
                require(path.read_bytes() == data, "Conflicting published evidence")
            else:
                atomic(path, data)

    def trusted(self, digest, allowed_child=None):
        chain = []
        seen = set()
        while True:
            folder = self.history(digest)
            require(digest not in seen, "Release cycle")
            seen.add(digest)
            manifest = read(folder / "release-manifest.json")
            receipt = read(folder / "verification.json")
            files = self.files(manifest, receipt)
            require(checksum(manifest) == digest and
                    all((folder / name).read_bytes() == data for name, data in files.items()),
                    "Corrupt release manifest or evidence")
            chain.append((manifest, receipt))
            if digest == ANCHOR:
                require(checksum(receipt) == ANCHOR_RECEIPT, "Untrusted seed evidence")
                break
            digest = manifest["previousManifestSha256"]
            require(digest is not None, "Untrusted release root")
        extra = {p.name for p in folder.parent.iterdir()} - seen
        require(not extra or extra == {allowed_child}, "Orphaned prepared release. Inspect pending evidence.")
        previous = None
        for manifest, receipt in reversed(chain):
            if previous is not None:
                selection = receipt["selection"]
                unchanged(previous["candidateRevision"], selection["base"])
                exact_plan(selection["base"], selection)
                require(receipt["deployment"] == chart_identity(selection["head"]),
                        "Historical chart identity mismatch")
            require(canonical(generate(receipt, previous)) == canonical(manifest),
                    "Release evidence does not reproduce manifest")
            previous = manifest
        return previous

    def install_seed(self, source):
        require(not os.path.lexists(self.root) and self.marker.read_text().strip() == SEED,
                "Expected empty release store and Build 12 baseline")
        candidate, receipt = bootstrap(source)
        require(checksum(candidate) == ANCHOR and checksum(receipt) == ANCHOR_RECEIPT, "Seed mismatch")
        self.persist(candidate, receipt)
        self.trusted(ANCHOR)
        save(self.pointer, dict(revision=SEED, manifest=ANCHOR))

    def current(self, allowed_child=None):
        require(not self.intent.exists(), "Interrupted transaction. Reconcile under writer lock.")
        require(self.pointer.exists(), "Missing trusted manifest. Verify and seed Build 12 before publishing.")
        pointer = checked(self.pointer)
        require(self.marker.read_text().strip() == pointer["revision"], "Publishing marker mismatch")
        candidate = self.trusted(pointer["manifest"], allowed_child)
        unchanged(candidate["candidateRevision"], pointer["revision"])
        return pointer, candidate

    def check(self):
        pointer, _ = self.current()
        for path in self.pending.glob("*.json"):
            proof = checked(path)["receipt"]
            require(str(proof["build"]) == path.stem, "Pending identity mismatch")
            selected = proof["selection"]["build"]
            services = [row["service"] for row in proof["rows"]]
            require(services == selected[:len(services)] and sorted(proof["images"]) == services,
                    "Inconsistent partial publication")
            require(len(services) < len(selected), f"Verified build {path.stem} pending. Inspect before publishing.")
        return pointer

    def reconcile(self):
        if not self.intent.exists():
            return
        txn = checked(self.intent)
        old, new, build = txn["old"], txn["new"], txn["build"]
        current = checked(self.pointer)
        marker = self.marker.read_text().strip()
        require((current, marker) in [(old, old["revision"]), (new, old["revision"]), (new, new["revision"])],
                "Unrelated transaction or publishing marker")
        candidate = self.trusted(new["manifest"])
        unchanged(candidate["candidateRevision"], new["revision"])
        if build is not None:
            require(type(build) is int and candidate["previousManifestSha256"] == old["manifest"] and
                    candidate["candidateRevision"] == new["revision"] and
                    candidate["jenkins"]["build"] == build, "Invalid transition")
            receipt = read(self.history(new["manifest"]) / "verification.json")
            require(receipt["selection"]["base"] == old["revision"], "Unexpected transaction base")
            pending = self.pending / f"{build}.json"
            if pending.exists():
                require(checked(pending) == dict(parent=old, receipt=receipt, prepared=new["manifest"]), "Conflicting pending evidence")
            else:
                require(current == new and marker == new["revision"], "Missing pending evidence")
            if txn["recovery"] is not None:
                audit = checked(self.audits / f"{build}.json")
                require(checksum(audit) == txn["recovery"] and
                        audit["authorization"]["manifestSha256"] == new["manifest"], "Invalid recovery audit")
        else:
            require(old["manifest"] == new["manifest"] and txn["recovery"] is None, "Invalid cursor update")
            unchanged(old["revision"], new["revision"])
        save(self.pointer, new)
        atomic(self.marker, (new["revision"] + "\n").encode())
        if build is not None:
            remove_record(pending)
        remove_record(self.intent)

    def begin(self, reports, build, selection, revision):
        pointer = self.check()
        exact_plan(pointer["revision"], selection)
        require(eligible(True, selection) and selection["head"] == revision, "Untrusted selection")
        path = self.pending / f"{build}.json"
        require(not path.exists(), "Attempt already recorded")
        require((reports / "test.list").read_text().splitlines() == selection["test"],
                "Test selection mismatch")
        checks = {name: (reports / name).stat().st_size for name in report_names(selection)}
        require(not any(checks.values()), "Nonempty gate report")
        security = dict(checks=checks, trivy=read(reports / "trivy-version.json"),
                        selectionSha256=checksum(selection))
        receipt = dict(build=build, selection=selection, deployment=chart_identity(revision),
                       security=security, rows=[], images={})
        attempt = dict(parent=pointer, receipt=receipt)
        save(path, attempt)

        def verified(row, image):
            receipt["rows"].append(row)
            receipt["images"][row["service"]] = {key: image[key] for key in
                ("registryId", "repositoryName", "imageId", "imageManifest", "imageManifestMediaType")}
            save(path, attempt)

        if selection["build"]:
            publish.main(revision, REGISTRY, reports, verified)
        else:
            require(not (reports / "build.list").read_bytes(), "Unexpected Helm-only targets")
            atomic(reports / "release.jsonl", b"")
        atomic(reports / "publication-proof.json", canonical(recovery.gate_proof(reports, receipt)))

    def reconstruct(self, build):
        require(type(build) is int and build > 12, "Explicit post-anchor build required")
        attempt = checked(self.pending / f"{build}.json")
        pointer, previous = self.current(attempt.get("prepared"))
        receipt = attempt["receipt"]
        plan = receipt["selection"]
        require(attempt["parent"] == pointer and receipt["build"] == build, "Stale pending publication")
        exact_plan(pointer["revision"], plan)
        require(receipt["deployment"] == chart_identity(plan["head"]), "Pending Git evidence mismatch")
        candidate = generate(receipt, previous)
        require(attempt.get("prepared", checksum(candidate)) == checksum(candidate), "Prepared digest mismatch")
        return candidate, attempt

    def prepare(self, build, reports):
        candidate, attempt = self.reconstruct(build)
        receipt = attempt["receipt"]
        proof = recovery.gate_proof(reports, receipt)
        require(recovery.file_bytes(reports / "publication-proof.json") == canonical(proof),
                "Publication proof changed")
        self.stage(candidate, attempt)
        for name, data in artifacts(candidate).items():
            atomic(reports / name, data)
        return candidate

    def stage(self, candidate, attempt):
        receipt = attempt["receipt"]
        attempt["prepared"] = checksum(candidate)
        save(self.pending / f"{receipt['build']}.json", attempt)
        self.persist(candidate, receipt)

    def accept_recovery(self, build):
        candidate, attempt = self.reconstruct(build)
        audit = recovery.authorize(candidate, attempt["receipt"])
        self.stage(candidate, attempt)
        path = self.audits / f"{build}.json"
        if path.exists():
            require(checked(path) == audit, "Conflicting recovery decision")
        else:
            save(path, audit)
        self._commit(candidate["candidateRevision"], candidate, checksum(audit))
        return candidate

    def finish(self, revision, manifest=None, *, reports=None):
        if manifest is not None:
            require(reports is not None, "Normal acceptance requires the original workspace")
            check_pair(reports, manifest)
        self._commit(revision, manifest, None)

    def _commit(self, revision, manifest, audit):
        digest = checksum(manifest) if manifest is not None else None
        old, _ = self.current(digest)
        if manifest is None:
            unchanged(old["revision"], revision)
            self.check()
            new = dict(revision=revision, manifest=old["manifest"])
            build = None
        else:
            build = manifest["jenkins"]["build"]
            require(manifest["candidateRevision"] == revision and
                    manifest["previousManifestSha256"] == old["manifest"] and
                    self.trusted(digest) == manifest, "Stale or unverified candidate")
            receipt = read(self.history(digest) / "verification.json")
            require(receipt["selection"]["base"] == old["revision"] and
                    checked(self.pending / f"{build}.json") == dict(parent=old, receipt=receipt, prepared=digest),
                    "Publication attempt changed")
            new = dict(revision=revision, manifest=digest)
        save(self.intent, dict(old=old, new=new, build=build, recovery=audit))
        self.reconcile()


def execute(args):
    store = Store(args.state)
    if args.action == "seed":
        require(args.source is not None, "Original Build 12 source required")
        store.install_seed(args.source)
        return
    if args.action == "recover":
        candidate, attempt = store.reconstruct(args.build)
        print("Preview only", checksum(candidate), "receipt", checksum(attempt["receipt"]))
        return
    if args.action == "accept-recovery":
        print("Accepted authorized recovery", checksum(store.accept_recovery(args.build)))
        return
    if args.action == "check":
        print("Checked", store.check())
        return
    require(os.environ["PUBLISH"] == "true" and os.environ["JOB_NAME"] == JOB and
            os.environ["REGISTRY"] == REGISTRY, "Unexpected publishing context")
    if args.action == "preflight":
        store.reconcile()
        store.check()
        return
    reports = Path("reports")
    plan = read(reports / "selection.json")
    revision = os.environ["REVISION"]
    build = int(os.environ["BUILD_NUMBER"])
    require(plan["head"] == revision and build > 12, "Incorrect build identity")
    if plan["deferred"]:
        return
    validate_plan(plan)
    if not eligible(True, plan):
        if args.action == "finish":
            store.finish(revision)
        return
    if args.action == "publish":
        store.begin(reports, build, plan, revision)
    elif args.action == "generate":
        print("Generated candidate", checksum(store.prepare(build, reports)))
    elif args.action == "manifest-failed":
        recovery.record_failure(reports, build, revision)
    else:
        candidate = read(reports / "release-manifest.json")
        require(candidate["jenkins"]["build"] == build, "Incorrect build reference")
        store.finish(revision, candidate, reports=reports)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["seed", "check", "preflight", "publish", "generate",
                                           "manifest-failed", "finish", "recover", "accept-recovery"])
    parser.add_argument("--state", type=Path, default=Path.home() / ".local/state/libraflow-main-ci")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--build", type=int)
    args = parser.parse_args()
    previous = os.umask(0o077)
    try:
        with locked(args.state, readonly=args.action in {"check", "recover"}):
            execute(args)
    finally:
        os.umask(previous)


if __name__ == "__main__":
    main()
