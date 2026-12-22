import io
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from poll_main import application, eligible, enqueue, process


class TriggerTest(unittest.TestCase):
    @patch("poll_main.urllib.request.build_opener")
    def test_jenkins_submission(self, opener):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, CREDENTIALS_DIRECTORY=tmp):
            (Path(tmp) / "CI_ADMIN_PASSWORD").write_bytes(b"fixture")
            send = opener.return_value.open
            send.return_value = io.BytesIO(b'{"buildable":true,"inQueue":true}')
            self.assertFalse(enqueue())
            self.assertEqual(send.call_count, 1)
            accepted = io.BytesIO()
            accepted.status = 201
            send.side_effect = [io.BytesIO(b'{"buildable":true,"inQueue":false,"lastBuild":{"building":false}}'),
                                io.BytesIO(b'{"crumbRequestField":"Crumb","crumb":"fixture"}'), accepted]
            self.assertTrue(enqueue())
            request = send.call_args.args[0]
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.full_url, "http://192.168.56.57:8080/job/libraflow-main-ci/build?delay=0sec")
            self.assertEqual(request.get_header("Crumb"), "fixture")

    def test_files(self):
        for path in ("frontend/src/main.jsx", "frontend/public/library.jpg", "frontend/index.html",
                     "services/loan-service/migrations/env.py", "services/user-service/prisma/schema.prisma",
                     "services/book-service/package-lock.json", "services/notification-service/Dockerfile",
                     "services/loan-service/requirements.txt", "services/user-service/src/auth.js"):
            self.assertTrue(application(path), path)
        for path in ("services/loan-export/loan_export/source.py", "services/loan-service/tests/test_api.py",
                     "frontend/src/a.test.js", "services/notification-service/app/test_main.py",
                     "frontend/src/__tests__/index.js", "services/loan-service/requirements-dev.txt",
                     "services/user-service/README.md", "frontend/.env.example", "Jenkinsfile",
                     "jenkins/affected.py", "infra/databricks/foo.py", "helm/libraflow/values.yaml",
                     "evidence/note.md", "docs/info.md", "monitoring/dashboard.json", "services/new/src/app.js"):
            self.assertFalse(application(path), path)

    def test_real_history(self):
        with TemporaryDirectory() as tmp:
            cwd = os.getcwd()
            try:
                os.chdir(tmp)
                def git(*args):
                    return subprocess.check_output(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.org",
                                                    "-c", "commit.gpgsign=false", *args], text=True).strip()
                def change(path, data):
                    p = Path(path)
                    p.parent.mkdir(exist_ok=True, parents=True)
                    p.write_text(data)
                    git("add", path)
                    git("commit", "-qm", "change")
                def head():
                    return git("rev-parse", "HEAD")
                def merge(name):
                    git("checkout", "-q", "main")
                    git("merge", "-q", "--no-ff", "-m", "merge", name)
                    return head()
                git("init", "-q", "-b", "main")
                app = "frontend/src/main.jsx"
                change(app, "start")
                base = head()
                submit = Mock(return_value=True)
                self.assertEqual(process(base, submit), "initial baseline")
                change(app, "direct")
                self.assertEqual(process(head(), submit), "skipped")
                git("checkout", "-qb", "data")
                change("infra/databricks/job.py", "data")
                self.assertEqual(process(merge("data"), submit), "skipped")
                before = head()
                git("checkout", "-qb", "mixed")
                change(app, "new")
                change("docs/foo.md", "docs")
                self.assertEqual(process(git("rev-parse", "main"), submit), "unchanged")
                submit.assert_not_called()
                mixed = merge("mixed")
                self.assertTrue(eligible(before, mixed))
                git("checkout", "-qb", "docs")
                change("docs/foo.md", "new docs")
                tip = merge("docs")
                self.assertFalse(eligible(mixed, tip))
                self.assertTrue(eligible(before, tip))
                self.assertEqual(process(tip, lambda: False), "deferred")
                with self.assertRaises(OSError):
                    process(tip, Mock(side_effect=OSError))
                self.assertEqual(process(tip, submit), "queued")
                self.assertEqual(process(tip, submit), "unchanged")
                submit.assert_called_once()
                git("checkout", "-qb", "revert")
                change(app, "direct")
                self.assertFalse(eligible(before, merge("revert")))
                git("checkout", "-qb", "remove")
                git("rm", "-q", app)
                git("commit", "-qm", "delete app")
                self.assertTrue(eligible(tip, merge("remove")))
                with self.assertRaises(ValueError):
                    eligible(tip, base)
            finally:
                os.chdir(cwd)
