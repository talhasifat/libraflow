"""Durable state tests use synthetic evidence in temporary directories only."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import release_files as files
import release_recovery as recovery
from unittest.mock import patch

import release_manifest as rm
import release_state as rs
from test_release_manifest import DEPLOYMENT, NEXT, REV, fixture


class ReleaseState(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.reports = root / "reports"
        self.reports.mkdir()
        self.store = rs.Store(root / "state")
        proof = fixture()
        self.seed = rm.generate(proof, None)
        self.digest = rm.checksum(self.seed)
        self.enterContext(patch.object(rs, "ANCHOR", self.digest))
        self.enterContext(patch.object(rs, "ANCHOR_RECEIPT", rm.checksum(proof)))
        self.store.persist(self.seed, proof)
        rs.atomic(self.store.marker, (REV + "\n").encode())
        rs.save(self.store.pointer, dict(revision=REV, manifest=self.digest))
        self.enterContext(patch.object(rs, "chart_identity", return_value=DEPLOYMENT))
        self.paths = ["services/book-service/app.js"]
        self.diff = self.enterContext(patch.object(rs.affected, "changed_paths",
            side_effect=lambda base, head: [] if base == head else self.paths))
        self.proof = fixture(["book-service"], NEXT, REV, 13, False)

    def capture(self):
        plan = self.proof["selection"]
        if not plan["build"]:
            self.paths = ["helm/libraflow/values-dev.yaml"]
        for svc in plan["test"]:
            if svc != "frontend":
                (self.reports / f"{svc}.xml").write_text("<testsuite><testcase/></testsuite>")
        for row in self.proof["rows"]:
            (self.reports / (row["service"] + ".iid")).write_text(row["digest"])
        for name in self.proof["security"]["checks"]:
            (self.reports / name).write_bytes(b"")
        (self.reports / "trivy-version.json").write_bytes(rm.canonical(self.proof["security"]["trivy"]))
        (self.reports / "selection.json").write_bytes(rm.canonical(plan))
        (self.reports / "test.list").write_text("".join(s + "\n" for s in plan["test"]))
        (self.reports / "build.list").write_text("".join(s + "\n" for s in plan["build"]))
        proof = self.proof
        def local(service, revision, reports):
            row, = [r for r in proof["rows"] if r["service"] == service]
            return row["digest"], row["digest"], row["configDigest"]

        def remote(repo, tag):
            return next(i for i in proof["images"].values()
                        if i["repositoryName"] == repo and i["imageId"]["imageTag"] == tag)

        def describe(*args):
            return dict(repositories=[dict(repositoryUri=f"{rm.REGISTRY}/{args[-1]}",
                                           imageTagMutability="IMMUTABLE")])

        with patch("publish.local_identity", local), patch("publish.lookup", remote), \
                patch("publish.aws", describe), patch("publish.subprocess.run") as writes:
            self.store.begin(self.reports, 13, plan, NEXT)
            writes.assert_not_called()

    def test_publication_before_generation_then_final_success(self):
        self.capture()
        self.assertEqual(self.store.current()[1], self.seed)
        c = self.store.prepare(13, self.reports)
        self.assertEqual(self.store.marker.read_text().strip(), REV)
        self.assertEqual((self.reports / "release-manifest.json").read_bytes(), rm.canonical(c))
        self.store.finish(NEXT, c, reports=self.reports)
        self.assertEqual(self.store.check()["revision"], NEXT)
        self.assertEqual(self.store.current()[1], c)

    def test_generation_failure_and_recovery_without_workspace_or_republish(self):
        self.capture()
        with patch.object(self.store, "persist", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.store.prepare(13, self.reports)
        with self.assertRaisesRegex(ValueError, "pending"):
            self.store.check()
        self.assertEqual(self.store.marker.read_text().strip(), REV)
        self.reports.rename(self.reports.parent / "discarded")
        with patch("publish.main") as publish, patch.object(sys, "argv", [
                "release_state.py", "recover", "--state", str(self.store.marker.parent), "--build", "13"]):
            rs.main()
            publish.assert_not_called()
        self.assertEqual(self.store.current()[1]["candidateRevision"], REV)
        self.assertFalse(self.store.intent.exists())
        self.assertTrue((self.store.pending / "13.json").exists())

    def test_interrupted_between_pointer_and_marker_reconciles(self):
        self.capture()
        c = self.store.prepare(13, self.reports)
        write = rs.atomic
        def interrupted(path, data):
            if path == self.store.marker:
                raise OSError("loss of power")
            write(path, data)
        with patch.object(rs, "atomic", interrupted), self.assertRaises(OSError):
            self.store.finish(NEXT, c, reports=self.reports)
        self.assertTrue(self.store.intent.exists())
        self.assertEqual(self.store.marker.read_text().strip(), REV)
        self.assertEqual(rs.checked(self.store.pointer)["revision"], NEXT)
        with self.assertRaisesRegex(ValueError, "Interrupted"):
            self.store.check()
        self.assertEqual(self.store.marker.read_text().strip(), REV)
        self.store.reconcile()
        self.assertEqual(self.store.check()["revision"], NEXT)
        self.assertEqual(self.store.marker.read_text().strip(), NEXT)
        self.assertFalse(self.store.intent.exists())
        self.assertEqual(self.store.current()[1], c)

    def test_mismatch_without_journal_blocks(self):
        rs.atomic(self.store.marker, NEXT.encode())
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.store.current()

    def test_untrusted_seed_even_with_recomputed_checksum(self):
        fake = fixture(revision=NEXT)
        manifest = rm.generate(fake, None)
        self.store.persist(manifest, fake)
        rs.save(self.store.pointer, dict(revision=REV, manifest=rm.checksum(manifest)))
        with self.assertRaisesRegex(ValueError, "Untrusted"):
            self.store.current()

    def test_seed_requires_original_evidence(self):
        directory = self.reports
        for name in rm.PINS:
            (directory / name).write_text("{}")
        with self.assertRaisesRegex(ValueError, "Build 12 evidence changed"):
            rm.bootstrap(directory)

    def test_tampered_inherited_proof_and_checksum(self):
        self.capture()
        c = self.store.prepare(13, self.reports)
        self.store.finish(NEXT, c, reports=self.reports)
        path = self.store.history(self.digest) / "verification.json"
        path.write_bytes(rm.canonical(self.proof))
        with self.assertRaisesRegex(ValueError, "evidence"):
            self.store.current()

    def test_persisted_ledger_and_checksum_must_match(self):
        folder = self.store.history(self.digest)
        for name in ("release.jsonl", "release-manifest.sha256", "selection.json"):
            path = folder / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Corrupt"):
                self.store.check()
            path.write_bytes(original)

    def test_stop_after_both_pointers_before_journal_removal(self):
        self.capture()
        candidate = self.store.prepare(13, self.reports)
        unlink = Path.unlink
        def stop(path, **kw):
            if path == self.store.intent:
                raise OSError("interrupted final cleanup")
            unlink(path, **kw)
        with patch.object(Path, "unlink", stop), self.assertRaises(OSError):
            self.store.finish(NEXT, candidate, reports=self.reports)
        self.assertEqual(self.store.marker.read_text().strip(), NEXT)
        self.assertTrue(self.store.intent.exists())
        self.store.reconcile()
        self.assertEqual(self.store.check()["manifest"], rm.checksum(candidate))
        self.assertFalse(self.store.intent.exists())

    def test_stale_and_tampered_pending_cannot_advance(self):
        self.capture()
        path = self.store.pending / "13.json"
        modified = rs.read(path)
        modified["value"]["receipt"]["build"] = 14
        path.write_bytes(rm.canonical(modified))
        with self.assertRaisesRegex(ValueError, "Damaged"):
            self.store.prepare(13, self.reports)
        rs.save(path, modified["value"])
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.store.prepare(13, self.reports)
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_incomplete_rows_and_conflicting_ledger_rejected(self):
        self.capture()
        (self.reports / "release.jsonl").write_text("{}\n")
        with self.assertRaisesRegex(ValueError, "archived publication"):
            self.store.prepare(13, self.reports)
        path = self.store.pending / "13.json"
        attempt = rs.checked(path)
        attempt["receipt"]["rows"] = []
        rs.save(path, attempt)
        with self.assertRaisesRegex(ValueError, "missing"):
            self.store.prepare(13, self.reports)
        self.assertEqual(self.store.current()[1], self.seed)

    def test_helm_only_never_calls_publisher(self):
        self.proof = fixture([], NEXT, REV, 13)
        with patch("publish.main") as publisher:
            self.capture()
            c = self.store.prepare(13, self.reports)
            publisher.assert_not_called()
        self.store.finish(NEXT, c, reports=self.reports)
        self.assertEqual(self.store.current()[1]["components"], self.seed["components"])

    def test_docs_only_advances_ci_cursor_without_release(self):
        self.paths = ["docs/design.md", "README.md"]
        self.store.finish(NEXT)
        self.assertEqual(self.store.check(), dict(revision=NEXT, manifest=self.digest))

    def test_deferred_and_verification_only_cannot_mutate_publication_history(self):
        plan = dict(self.proof["selection"], deferred=True)
        self.assertFalse(rs.eligible(True, plan))
        self.assertFalse(rs.eligible(False, self.proof["selection"]))
        env = dict(PUBLISH="true", JOB_NAME=rm.JOB, REGISTRY=rm.REGISTRY, REVISION=NEXT, BUILD_NUMBER="13")
        with patch.dict(os.environ, env), patch.object(rs, "read", return_value=plan):
            for action in ("publish", "generate", "finish"):
                with patch.object(sys, "argv", ["release_state.py", action, "--state", str(self.store.marker.parent)]):
                    rs.main()
                    with patch.dict(os.environ, PUBLISH="false"), self.assertRaises(ValueError):
                        rs.main()
        self.assertEqual(self.store.check()["revision"], REV)
        self.assertFalse(self.store.pending.exists())

    def test_newer_application_or_helm_cursor_cannot_reuse_seed(self):
        rs.save(self.store.pointer, dict(revision=NEXT, manifest=self.digest))
        rs.atomic(self.store.marker, (NEXT + "\n").encode())
        for path in ("services/book-service/app.js", "helm/libraflow/values-prod.yaml", "Jenkinsfile"):
            self.paths = [path]
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "skips"):
                self.store.check()

    def test_unavailable_or_divergent_history_fails_closed(self):
        self.paths = None
        with self.assertRaisesRegex(ValueError, "divergent"):
            self.store.finish(NEXT)
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_stale_receipt_base_cannot_replay(self):
        self.capture()
        candidate = self.store.prepare(13, self.reports)
        self.store.finish(NEXT, candidate, reports=self.reports)
        folder = self.store.history(rm.checksum(candidate))
        proof = rs.read(folder / "verification.json")
        proof["selection"]["base"] = "f"*40
        for name in ("selection.json", "verification.json"):
            (folder / name).write_bytes(rm.canonical(proof["selection"] if name.startswith("selection") else proof))
        with self.assertRaises(ValueError):
            self.store.check()

    def test_missing_pending_leaves_detectable_orphan(self):
        self.capture()
        self.store.prepare(13, self.reports)
        (self.store.pending / "13.json").unlink()
        with self.assertRaisesRegex(ValueError, "Orphaned"):
            self.store.check()
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_readonly_check_never_replays_even_after_durable_intent(self):
        self.capture()
        candidate = self.store.prepare(13, self.reports)
        with patch.object(self.store, "reconcile", side_effect=OSError), self.assertRaises(OSError):
            self.store.finish(NEXT, candidate, reports=self.reports)
        path = self.store.marker.parent
        before = {p: p.read_bytes() for p in path.rglob("*") if p.is_file()}
        with patch.object(sys, "argv", ["release_state.py", "check", "--state", str(path)]), \
                self.assertRaisesRegex(ValueError, "Interrupted"):
            rs.main()
        self.assertEqual(before, {p: p.read_bytes() for p in path.rglob("*") if p.is_file()})
        with patch.object(sys, "argv", ["release_state.py", "preflight", "--state", str(path)]), \
                patch.dict(os.environ, PUBLISH="true", JOB_NAME=rm.JOB, REGISTRY=rm.REGISTRY):
            rs.main()
        self.assertEqual(self.store.check()["revision"], NEXT)

    def test_seed_refuses_unexpected_existing_store(self):
        with patch.object(rs, "SEED", REV), patch.object(rs, "bootstrap") as bootstrap, \
                self.assertRaisesRegex(ValueError, "empty release store"):
            self.store.install_seed(self.reports)
        bootstrap.assert_not_called()

    def test_lost_pending_before_marker_replacement_blocks_reconciliation(self):
        self.capture()
        candidate = self.store.prepare(13, self.reports)
        with patch.object(self.store, "reconcile", side_effect=OSError), self.assertRaises(OSError):
            self.store.finish(NEXT, candidate, reports=self.reports)
        (self.store.pending / "13.json").unlink()
        with self.assertRaisesRegex(ValueError, "Missing pending"):
            self.store.reconcile()
        self.assertTrue(self.store.intent.exists())
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_authorization_cannot_reuse_unrelated_review(self):
        self.archive()
        for change in (dict(proofSha256="0"*64), dict(receiptSha256="0"*64),
                       dict(approvedAt="2100-01-01T00:00:00Z")):
            with patch.object(recovery, "approval_for", return_value={**self.decision, **change}), \
                    self.assertRaises(ValueError):
                self.store.accept_recovery(13)
        self.assertFalse(self.store.intent.exists())

    def test_corrupt_pending_during_reconciliation_preserved(self):
        self.capture()
        candidate = self.store.prepare(13, self.reports)
        with patch.object(self.store, "reconcile", side_effect=OSError), self.assertRaises(OSError):
            self.store.finish(NEXT, candidate, reports=self.reports)
        pending = self.store.pending / "13.json"
        pending.write_text("broken")
        with self.assertRaises(ValueError):
            self.store.reconcile()
        self.assertEqual(pending.read_text(), "broken")
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_workspace_pair_checked_exactly_before_finalization(self):
        self.capture()
        candidate = self.store.prepare(13, self.reports)
        for name in ("release-manifest.sha256", "release-manifest.json"):
            path = self.reports / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.subTest(file=name), self.assertRaisesRegex(ValueError, "Workspace"):
                self.store.finish(NEXT, candidate, reports=self.reports)
            path.write_bytes(original)
        self.assertFalse(self.store.intent.exists())

    def archive(self):
        self.capture()
        candidate, attempt = self.store.reconstruct(13)
        recovery.record_failure(self.reports, 13, NEXT)
        builds = self.reports.parent / "builds"
        self.enterContext(patch.object(recovery, "BUILDS", builds))
        self.archive_dir = builds / "13/archive/reports"
        shutil.copytree(self.reports, self.archive_dir)
        (builds / "13/build.xml").write_text("<flow-build><result>FAILURE</result></flow-build>")
        self.decision = dict(job=rm.JOB, build=13, revision=NEXT, result="FAILURE",
                             failedStage=recovery.STAGE, tests="PASSED", strictTrivy="PASSED",
                             publication="VERIFIED", manifestSha256=rm.checksum(candidate),
                             receiptSha256=rm.checksum(attempt["receipt"]),
                             proofSha256=rm.checksum(rs.read(self.reports / "publication-proof.json")),
                             decision="ACCEPT_MANIFEST_RECOVERY", approver="fixture", ticket="test-123",
                             approvedAt="2020-01-01T00:00:00+00:00")
        self.reports.rename(self.reports.parent / "unavailable")
        return candidate

    def test_acceptance_needs_protected_authorization(self):
        self.archive()
        with patch.object(recovery, "APPROVALS", self.archive_dir), self.assertRaises((OSError, ValueError)):
            self.store.accept_recovery(13)
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_recovery_rejects_mismatched_build_revision_gate_or_approval(self):
        self.archive()
        for name, bad in (("build", 99), ("job", "other"), ("revision", REV), ("result", "ABORTED"),
                          ("tests", "UNKNOWN"), ("strictTrivy", "UNKNOWN"), ("publication", "UNKNOWN"),
                          ("failedStage", "Publish immutable candidates"), ("manifestSha256", self.digest),
                          ("decision", "PENDING"), ("approver", ""), ("ticket", "")):
            with self.subTest(field=name), patch.object(recovery, "approval_for",
                    return_value={**self.decision, name: bad}), self.assertRaises(ValueError):
                self.store.accept_recovery(13)
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_missing_failure_or_incomplete_archive_fails_closed(self):
        self.archive()
        for name in ("manifest-failure.json", "publication-proof.json", "book-service-scan.txt",
                     "book-service.xml", "release.jsonl", "selection.json", "book-service.iid"):
            path = self.archive_dir / name
            backup = path.read_bytes()
            path.unlink()
            with self.subTest(name=name), patch.object(recovery, "approval_for", return_value=self.decision), \
                    self.assertRaises((OSError, ValueError)):
                self.store.accept_recovery(13)
            path.write_bytes(backup)
        self.assertEqual(self.store.marker.read_text().strip(), REV)

    def test_failure_point_and_security_and_junit_are_verified(self):
        self.archive()
        for name, bad in (("manifest-failure.json", "{}"), ("book-service-scan.txt", "finding"),
                          ("book-service.xml", "<testsuite><testcase><failure/></testcase></testsuite>"),
                          ("book-service.iid", "changed"), ("release.jsonl", "{}"),
                          ("../../build.xml", "<flow-build><result>ABORTED</result></flow-build>")):
            path = self.archive_dir / name
            backup = path.read_bytes()
            path.write_text(bad)
            with self.subTest(name=name), patch.object(recovery, "approval_for", return_value=self.decision), \
                    self.assertRaises(ValueError):
                self.store.accept_recovery(13)
            path.write_bytes(backup)
        self.assertFalse(self.store.intent.exists())

    def test_verified_exception_creates_bound_audit_without_republishing(self):
        expected = self.archive()
        with patch.object(recovery, "approval_for", return_value=self.decision), patch("publish.main") as publisher:
            self.assertEqual(self.store.accept_recovery(13), expected)
            publisher.assert_not_called()
        self.assertEqual(rs.checked(self.store.audits / "13.json")["authorization"], self.decision)
        self.assertEqual(self.store.check()["revision"], NEXT)
        with self.assertRaises(OSError):
            self.store.accept_recovery(13)

    def test_lock_excludes_second_process(self):
        state = self.store.marker.parent
        script = ("from pathlib import Path; import sys; from release_files import locked\n"
                  "try:\n with locked(Path(sys.argv[1])): pass\n"
                  "except BlockingIOError: sys.exit(17)")
        with files.locked(state):
            child = subprocess.run([sys.executable, "-B", "-c", script, str(state)],
                                   cwd=Path(__file__).resolve().parent)
            self.assertEqual(child.returncode, 17)
        with files.locked(state, readonly=True):
            self.store.check()

    def test_bad_mode_owner_and_symlink_refused(self):
        state = self.store.marker.parent
        pointer = self.store.pointer
        pointer.chmod(0o666)
        with self.assertRaises(ValueError), files.locked(state):
            self.fail()
        pointer.chmod(0o600)
        with self.assertRaises(ValueError):
            files.inspect_path(pointer, owner=os.geteuid()+1)
        alias = self.reports.parent / "other"
        alias.symlink_to(state)
        with self.assertRaises(ValueError), files.locked(alias):
            self.fail()
        pointer.unlink()
        pointer.symlink_to(self.store.marker)
        with self.assertRaises(ValueError), files.locked(state):
            self.fail()

    def test_unexpected_objects_hard_links_and_unsafe_parents_refused(self):
        state = self.store.marker.parent
        extra = self.store.root / "other"
        extra.write_bytes(b"test")
        with self.assertRaises(ValueError), files.locked(state):
            self.fail()
        extra.unlink()
        self.store.pending.mkdir(mode=0o700)
        obj = self.store.pending / "99.json"
        os.mkfifo(obj, 0o600)
        with self.assertRaises(ValueError), files.locked(state):
            self.fail()
        obj.unlink()
        os.link(self.store.pointer, obj)
        with self.assertRaises(ValueError), files.locked(state):
            self.fail()
        obj.unlink()
        state.chmod(0o777)
        with self.assertRaises(ValueError), files.locked(state):
            self.fail()
