import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from affected import select

ROOT = Path(__file__).resolve().parents[1]


class Scope(unittest.TestCase):
    def test_application(self):
        result = select(['frontend/src/App.jsx'])
        self.assertEqual(result['build'], ['frontend'])

    def test_ignored_paths(self):
        for path in ['infra/terraform/aws/prod/main.tf', 'jenkins/ecr-publisher-policy.json',
                     'infra/terraform/aws/.terraform.lock.hcl', 'main.tfvars']:
            self.assertEqual(select([path]), dict(build=[], test=[], helm=False))

    def test_only_application_targets(self):
        result = select(['services/book-service/package-lock.json', 'infra/terraform/aws/main.tf'])
        self.assertEqual(result, dict(build=['book-service'], test=['book-service'], helm=False))

    def test_shared_test_dependencies(self):
        result = select(['services/loan-service/requirements-dev.txt'])
        self.assertIn('loan-export', result['test'])
        self.assertNotIn('loan-export', result['build'])

    def test_publication_guard(self):
        pipeline = (ROOT / 'Jenkinsfile').read_text()
        publish = pipeline.index("stage('Publish immutable candidates')")
        for step in ['security.sh source', 'security.sh tests', 'security.sh applications']:
            self.assertLess(pipeline.index(step), publish)
        self.assertIn("env.PUBLISH == 'true' && currentBuild.currentResult == 'SUCCESS'", pipeline[publish:])
        self.assertNotIn('terraform', pipeline.lower())
        self.assertIn("!fileExists('reports/deferred')", pipeline)

    def test_release_order_scope_and_test_discovery(self):
        pipeline = (ROOT / 'Jenkinsfile').read_text()
        steps = ['release_state.py preflight', 'jenkins/affected.py', 'security.sh applications',
                 "stage('Publish immutable candidates')", "stage('Generate complete release manifest')",
                 'release_state.py generate', 'release_state.py manifest-failed',
                 'archiveArtifacts', 'release_state.py finish', 'dev_access.py --eligible',
                 "stage('DEV access preflight')", "sh 'python3 -B jenkins/dev_access.py'",
                 "stage('Deploy and verify DEV')", "sh 'python3 -B jenkins/dev_deploy.py'",
                 "stage('DEV business smoke')", "sh 'python3 -B jenkins/dev_smoke.py'",
                 'catch (deliveryFailure)', "currentBuild.result = 'FAILURE'", "stage('Recover verified DEV release')",
                 "sh 'python3 -B jenkins/dev_rollback.py'", 'throw deliveryFailure',
                 'reports/dev-deployment/*.json,reports/dev-smoke.json,reports/dev-rollback.json']
        positions = [pipeline.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("accept-recovery", pipeline)
        self.assertIn("discover -s jenkins -p 'test_*.py'", pipeline)
        from affected import TARGETS
        for path in ['Jenkinsfile', 'jenkins/release_manifest.py', 'jenkins/release_state.py',
                     'jenkins/release-manifest.schema.json', 'jenkins/test_release_manifest.py',
                     'jenkins/release_files.py', 'jenkins/release_recovery.py',
                     'jenkins/dev_access.py', 'jenkins/dev_backup.py', 'jenkins/dev_deploy.py',
                     'scripts/dev/install-ecr-provider.sh', 'jenkins/dev_smoke.py', 'scripts/check-workflow.mjs',
                     'jenkins/dev_rollback.py', 'jenkins/dev_rollback_drill.py']:
            self.assertEqual(select([path])['build'], sorted(TARGETS))
        self.assertIn("access == 'eligible'", pipeline)
        self.assertNotIn('helm upgrade', pipeline)
        self.assertNotIn('helm install', pipeline)
        self.assertEqual(select(['docs/release-manifest.md'])['build'], [])


class GateCommands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = dict(os.environ, PATH=f'{self.root}:{os.environ["PATH"]}', HOME=temp.name,
                        PUBLISH='true', REVISION='fixture')
        for name in ['reports', 'jenkins', 'frontend', 'services/loan-export', 'services/loan-service']:
            (self.root / name).mkdir(parents=True)
        for name in ['frontend/source.js', 'frontend/Dockerfile', 'services/loan-export/Dockerfile', 'services/loan-service/requirements.txt',
                     'services/loan-service/requirements-dev.txt', 'other.txt']:
            (self.root / name).write_text('FROM scratch\n')
        for command in [['init', '-q'], ['add', '-A']]:
            subprocess.run(['git', *command], cwd=self.root, check=True, env=self.env)
        for name in ['test', 'build']:
            (self.root / f'reports/{name}.list').write_text('frontend\nloan-export\n')
        (self.root / 'jenkins/test-service.sh').write_text('exit 7\n')
        self.tool('trivy', '''
echo "$*" >> calls
if [[ $1 == version ]]; then
  printf '{"VulnerabilityDB":{"UpdatedAt":"%s"}}' "$(date -u +%FT%TZ)"
fi
if [[ $* == *"$FAIL_MATCH"* ]]; then exit "$FAIL_CODE"; fi
''')

    def tool(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/bash\n' + body + '\n')
        path.chmod(0o700)

    def gate(self, mode, match='never-match', code=42, publish='true'):
        command = [str(ROOT / 'jenkins/security.sh'), mode]
        env = dict(self.env, FAIL_MATCH=match, FAIL_CODE=str(code), PUBLISH=publish)
        return subprocess.run(['bash', *command], cwd=self.root, env=env).returncode

    def test_application_failure(self):
        self.assertEqual(self.gate('tests'), 7)

    def test_block_and_scan_every_image(self):
        self.assertEqual(self.gate('applications', 'frontend:fixture --scanners vuln'), 1)
        calls = (self.root / 'calls').read_text()
        self.assertIn('/frontend --scanners vuln', calls)
        self.assertIn('/exporter-shared --scanners vuln', calls)
        self.assertIn('loan-export:fixture --scanners vuln', calls)
        self.assertNotIn('/infra/terraform', calls)
        self.assertNotIn('book-service', calls)

    def test_dependency_and_scanner_failures(self):
        self.assertEqual(self.gate('applications', '/frontend --scanners vuln'), 1)
        self.assertEqual(self.gate('applications', '--scanners vuln', 2, 'false'), 2)
        self.assertEqual(self.gate('source', '--scanners secret', 2), 2)

    def test_secrets_always_block(self):
        self.assertEqual(self.gate('source', '--scanners secret', publish='false'), 42)
        self.assertEqual(self.gate('applications', '--scanners secret', publish='false'), 1)

    def test_dockerfile_gate(self):
        self.assertEqual(self.gate('applications', '/frontend/Dockerfile --scanners misconfig'), 1)
        self.assertIn('--misconfig-scanners dockerfile', (self.root / 'calls').read_text())

    def test_clean_application(self):
        self.assertEqual(self.gate('applications'), 0)
