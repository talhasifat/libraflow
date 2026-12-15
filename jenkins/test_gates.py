import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from affected import plan, select

ROOT = Path(__file__).resolve().parents[1]


class Scope(unittest.TestCase):
    def test_application(self):
        result = select(['frontend/src/App.jsx'])
        self.assertEqual(result['build'], ['frontend'])
        self.assertFalse(result['terraform'])

    def test_infrastructure(self):
        for path in ['infra/terraform/aws/prod/main.tf', 'jenkins/ecr-publisher-policy.json']:
            result = select([path])
            self.assertTrue(result['terraform'])
            self.assertEqual(result['build'], [])

    def test_mixed(self):
        result = select(['services/book-service/package-lock.json', 'infra/terraform/aws/main.tf'])
        self.assertTrue(result['terraform'])
        self.assertEqual(result['build'], ['book-service'])

    def test_independent_history(self):
        with patch('affected.changes', side_effect=lambda base, head: dict(base=base, **select([], not base))):
            result = plan('', 'new', 'reviewed')
            self.assertEqual(len(result['build']), 6)
            self.assertFalse(result['terraform'])
            self.assertTrue(plan('old', 'retry', 'retry', 'old')['terraform'])
            self.assertFalse(plan('old', 'retry', 'retry', 'retry')['terraform'])

    def test_shared_test_dependencies(self):
        result = select(['services/loan-service/requirements-dev.txt'])
        self.assertIn('loan-export', result['test'])
        self.assertNotIn('loan-export', result['build'])

    def test_publication_guard(self):
        pipeline = (ROOT / 'Jenkinsfile').read_text()
        publish = pipeline.index("stage('Publish immutable candidates')")
        for step in ['security.sh source', 'infrastructure.sh', 'security.sh tests', 'security.sh applications']:
            self.assertLess(pipeline.index(step), publish)
        self.assertIn("env.PUBLISH == 'true' && currentBuild.currentResult == 'SUCCESS'", pipeline[publish:])
        self.assertIn("catchError(buildResult: 'FAILURE'", pipeline[:publish])


class GateCommands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = dict(os.environ, PATH=f'{self.root}:{os.environ["PATH"]}', HOME=temp.name,
                        PUBLISH='true', REVISION='fixture')
        self.state = self.root / '.local/state/libraflow-main-ci'
        self.state.mkdir(parents=True)
        for name in ['reports', 'jenkins', 'frontend', 'infra/terraform/aws', 'services/loan-service']:
            (self.root / name).mkdir(parents=True)
        for name in ['frontend/source.js', 'infra/terraform/aws/main.tf', 'services/loan-service/requirements.txt',
                     'services/loan-service/requirements-dev.txt', 'other.txt']:
            (self.root / name).touch()
        for command in [['init', '-q'], ['add', '-A']]:
            subprocess.run(['git', *command], cwd=self.root, check=True, env=self.env)
        for name in ['test', 'build']:
            (self.root / f'reports/{name}.list').write_text('frontend\nloan-export\n')
        (self.root / 'jenkins/test-service.sh').write_text('exit 7\n')
        self.tool('docker', 'echo "$*" >> docker.log')
        self.tool('trivy', '''
echo "$*" >> calls
if [[ $1 == version ]]; then
  printf '{"VulnerabilityDB":{"UpdatedAt":"%s"}}' "$(date -u +%FT%TZ)"
fi
if [[ $1 == config ]]; then touch reports/terraform-findings.txt; fi
if [[ $* == *"$FAIL_MATCH"* ]]; then exit "$FAIL_CODE"; fi
''')

    def tool(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/bash\n' + body + '\n')
        path.chmod(0o700)

    def gate(self, mode, match='never-match', code=42, publish='true'):
        command = ['infrastructure.sh'] if mode == 'infra' else ['security.sh', mode]
        command[0] = str(ROOT / 'jenkins' / command[0])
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

    def test_infra_findings_and_success(self):
        self.assertEqual(self.gate('infra', 'config '), 42)
        self.assertFalse((self.state / 'infra-passed').exists())
        self.assertEqual((self.state / 'infra-reviewed').read_text().strip(), 'fixture')
        log = (self.root / 'docker.log').read_text()
        for step in ['fmt -check', 'init -backend=false', 'validate']:
            self.assertIn(step, log)
        self.assertEqual(self.gate('infra'), 0)
        self.assertEqual((self.state / 'infra-passed').read_text().strip(), 'fixture')

    def test_clean_application(self):
        self.assertEqual(self.gate('applications'), 0)
