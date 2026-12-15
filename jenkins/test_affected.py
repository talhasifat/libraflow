import subprocess
import tempfile
import unittest
from pathlib import Path

from affected import TARGETS, plan, select
from release_state import unchanged


class ChangedPaths(unittest.TestCase):
    def test_first_build(self):
        self.assertEqual(set(plan("", "HEAD", "HEAD")["build"]), set(TARGETS))

    def test_exporter_is_independent(self):
        result = select(["services/loan-export/Dockerfile"])
        self.assertEqual(result["build"], ["loan-export"])
        self.assertEqual(result["test"], ["loan-export"])

    def test_migration_triggers_exporter_test_only(self):
        result = select(["services/loan-service/migrations/env.py"])
        self.assertEqual(result["build"], ["loan-service"])
        self.assertEqual(result["test"], ["loan-export", "loan-service"])

    def test_shared_and_docs(self):
        self.assertFalse(select(["docs/design.md"])["test"])
        self.assertEqual(set(select(["jenkins/plugins.txt"])["build"]), set(TARGETS))
        result = select(["helm/libraflow/templates/apps.yaml", "infra/terraform/aws/prod/iam.tf"])
        self.assertTrue(result["helm"])
        self.assertEqual(result["build"], [])

    def test_commits_since_success_including_rename_and_delete(self):
        import os
        current = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                def git(*args):
                    return subprocess.check_output(["git", *args], text=True).strip()
                git("init", "-q")
                def commit():
                    git("add", "-A")
                    git("-c", "user.name=CI fixture", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
                old = Path("services/book-service/source.js")
                old.parent.mkdir(parents=True)
                old.write_text("fixture")
                commit()
                baseline = git("rev-parse", "HEAD")
                target = Path("frontend/source.js")
                target.parent.mkdir()
                old.rename(target)
                commit()
                p = Path("services/user-service/Dockerfile")
                p.parent.mkdir()
                p.write_text("FROM scratch")
                commit()
                self.assertEqual(plan(baseline, "HEAD")["build"], ["book-service","frontend","user-service"])
                previous = git("rev-parse", "HEAD")
                with self.assertRaisesRegex(ValueError, "skips"):
                    unchanged(baseline, previous)
                with self.assertRaisesRegex(ValueError, "divergent"):
                    unchanged(previous, baseline)
                with self.assertRaisesRegex(ValueError, "divergent"):
                    unchanged("0" * 40, previous)
                Path("main.tf").write_text("fixture")
                Path("README.md").write_text("documentation only")
                commit()
                no_images = git("rev-parse", "HEAD")
                unchanged(previous, no_images)
                for base in ["", baseline]:
                    result = plan(base, "HEAD", previous)
                    self.assertTrue(result["deferred"])
                    self.assertEqual(result["build"], [])
                self.assertFalse(plan("", "HEAD")["build"])
                target.write_text("updated")
                commit()
                self.assertEqual(plan(baseline, "HEAD")["build"], ["book-service", "frontend", "user-service"])
                app = git("rev-parse", "HEAD")
                values = Path("helm/libraflow/values-dev.yaml")
                values.parent.mkdir(parents=True)
                values.write_text("replicas: 1")
                commit()
                with self.assertRaisesRegex(ValueError, "skips"):
                    unchanged(app, git("rev-parse", "HEAD"))
            finally:
                os.chdir(current)
