"""Offline only. Uses a real local Helm render and mock AWS/Kubernetes calls."""
import base64
from contextlib import redirect_stdout
import io
import gzip
import tarfile
import json
from pathlib import Path
import re
import sqlite3
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

import rebuild_prod as r


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.c = {'instance': 'i-' + 'a' * 17, 'archive_sha256': 'a' * 64,
                  'digests': {k: 'sha256:' + str(i) * 64
                              for i, k in enumerate((*r.APPS, *r.STORES, 'loan-export'))}}
        self.t = r.Target(self.c, Path(__file__))
        self.t.k = Mock()
        self.t.ip = '10.60.1.77'
        self.t.get = Mock()

    def test_plan_is_offline(self):
        with patch.object(sys, 'argv', ['script']), patch.object(r, 'run') as run, redirect_stdout(io.StringIO()):
            r.main()
            run.assert_not_called()

    def test_wrong_confirmation(self):
        with self.assertRaisesRegex(r.Stop, 'confirmation'):
            r.approved(self.c, 'no')

    def test_reject_unenrolled(self):
        with self.assertRaisesRegex(r.Stop, 'enrollment'):
            r.approved(self.c, self.c['instance'])

    def test_wrong_ca(self):
        self.c['ca_sha256'] = '0' * 64
        self.t.k.return_value = json.dumps({'clusters': [{'cluster': {
            'server': 'https://127.0.0.1:16443', 'certificate-authority-data': 'YWJj'}}]})
        with self.assertRaisesRegex(r.Stop, 'CA'):
            self.t.identity()

    def test_nonempty_target(self):
        self.t.k.return_value = b'statefulset/existing'
        with self.assertRaisesRegex(r.Stop, 'occupied'):
            self.t.inventory_empty()

    def test_retained_volume(self):
        self.t.k.return_value = b''
        self.t.get.return_value = {'items': [{'spec': {'storageClassName': r.CLASS}}]}
        with self.assertRaisesRegex(r.Stop, 'Retained'):
            self.t.inventory_empty()

    def test_wrong_checksum_stops_before_get(self):
        self.c.update(archive='fake.tar', version_id='sample')
        with patch.object(r, 'aws', return_value={'VersionId': 'sample', 'ContentLength': 100,
                   'ServerSideEncryption': 'AES256', 'ChecksumSHA256': base64.b64encode(bytes(32)).decode()}) as aws:
            with self.assertRaisesRegex(r.Stop, 'receipt'):
                r.backup(self.c, '123456789012', self.folder)
            self.assertEqual(aws.call_count, 1)

    @unittest.skipUnless((r.ROOT / 'scripts/isolated_restore.py').is_file(), 'Complete checkout required')
    def test_sealed_archive_with_real_verifier(self):
        import isolated_restore
        account = '123456789012'
        date = '2026-12-14T10:00:00Z'
        db = sqlite3.connect(':memory:')
        db.executescript("create table settings(key,value);create table runs(complete integer);"
                         "insert into settings values('first_date','2026-12-01'),('next_date','2026-12-15');")
        data = {k: b'fixture' for k in isolated_restore.ARTIFACTS}
        data['exporter-checkpoint.sqlite3'] = db.serialize()
        db.close()
        images = []
        for name in (*r.APPS, 'loan-export'):
            repo = 'loan-service' if name == 'loan-export' else name
            image = f"{account}.dkr.ecr.us-east-2.amazonaws.com/trainee-30260-libraflow-ecr-{repo}@{self.c['digests'][name]}"
            images.append({'name': 'libraflow-' + name, 'images': {name: image}})
        data['recovery.json'] = json.dumps({'captured_utc': date, 'namespace': r.NS, 'workload_specs': images,
            'aws': {'instance': 'previous', 'region': 'us-east-2', 'account': account},
            'helm': {'status': 'deployed', 'name': 'libraflow', 'revision': 1}}).encode()
        topology = {k: [] for k in ('policies', 'exchanges', 'bindings', 'permissions', 'topic_permissions', 'vhosts')}
        data['rabbitmq-definitions.json'] = json.dumps(dict(topology, queues=[{'name': 'demo'}])).encode()
        data['postgres-roles.sql'] = b'CREATE ROLE libra_users; CREATE ROLE libra_loans; CREATE ROLE libra_loan_export;'
        for key in data:
            if key.endswith('.gz'):
                data[key] = gzip.compress(bytes.fromhex('6de29981'))
        manifest = [{'name': k, 'bytes': len(v), 'sha256': r.sha(v)} for k, v in data.items()]
        data['manifest.json'] = json.dumps(dict(format=1, created_utc=date, artifacts=manifest)).encode()
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w:') as tar:
            for key, raw in data.items():
                member = tarfile.TarInfo(key)
                member.size = len(raw)
                tar.addfile(member, io.BytesIO(raw))
        archive = stream.getvalue()
        self.c.update(archive='test.tar', version_id='v', archive_sha256=r.sha(archive))
        def fake_aws(_, method, *args):
            if method == 'get-object':
                Path(args[-1]).write_bytes(archive)
            return dict(VersionId='v', ContentLength=len(archive), ServerSideEncryption='AES256',
                        ChecksumSHA256=base64.b64encode(bytes.fromhex(r.sha(archive))).decode())
        with patch.object(r, 'aws', fake_aws):
            files, first, _ = r.backup(self.c, account, self.folder)
        self.assertEqual(first, '2026-12-01')
        self.assertEqual(set(files), isolated_restore.ARTIFACTS)
        self.assertFalse((self.folder / 'sealed.tar').exists())

    def test_existing_pg_tables(self):
        self.t.execute = Mock(return_value=b'1')
        with self.assertRaisesRegex(r.Stop, 'Existing'):
            self.t.databases({})
        self.assertEqual(self.t.execute.call_count, 1)

    def test_first_consumer_can_bind_before_helm_wait(self):
        self.t.identity = Mock()
        with patch.object(r, 'run') as run:
            self.t.helm('install', 'stage', [])
            self.assertNotIn('--wait', run.call_args.args)
            self.assertEqual(self.t.k.call_count, 3)
            self.t.helm('upgrade', 'full', [])
            self.assertIn('--wait', run.call_args.args)

    @unittest.skipUnless(shutil.which('helm') and (r.CHART / 'templates/loan-export.yaml').exists(),
                         'Complete checkout and Helm required')
    def test_real_helm_render(self):
        *_, (stage, full) = r.prepare_charts(self.folder, self.c, '123456789012', self.t.ip, '2026-12-14')
        for body in [stage, full]:
            self.assertFalse(re.search(rb'^kind: (Ingress|Job|Secret)$', body, re.M))
            self.assertEqual(body.count(b'kind: PersistentVolumeClaim'), 4)
            self.assertEqual(body.count(b'kind: StatefulSet'), 3)
            self.assertIn(b'libraflow-loan-export-state', body)
        self.assertNotIn(b'kind: Deployment', stage)
        self.assertNotIn(b'kind: CronJob', stage)
        self.assertEqual(full.count(b'kind: Deployment'), 5)
        self.assertIn(b'suspend: true', full)

    def test_checkpoint_real_sqlite_and_refuse_overwrite(self):
        db = sqlite3.connect(':memory:')
        db.executescript("create table settings(key,value);insert into settings values('next_date','2026-12-15');"
                         "create table runs(complete integer);")
        payload = db.serialize()
        db.close()
        code = r.COPY.replace('/data/state', (self.folder / 'state').as_posix()).replace(
            '/tmp/done', (self.folder / 'done').as_posix())
        def copy():
            return subprocess.run([sys.executable, '-B', '-c', code, r.sha(payload)], input=payload,
                                  capture_output=True).returncode
        self.assertEqual(copy(), 0)
        self.assertTrue((self.folder / 'done').exists())
        self.assertNotEqual(copy(), 0)
        self.assertEqual((self.folder / 'state/checkpoint.sqlite3').read_bytes(), payload)

    def simulate(self, write=True, confirm=True, fail=False):
        events = []
        self.t.preflight = Mock(return_value='123456789012')
        self.t.identity = self.t.inventory_empty = self.t.quiet = Mock()
        self.t.helm = lambda action, *_: events.append(action)
        self.t.claims = Mock(return_value={'claim': 'uid'})
        self.t.k.return_value = b'secret\n' * 8
        def restore_db(data):
            events.append('restore')
            if fail:
                raise r.Stop('simulated failure')
        self.t.databases = restore_db
        self.t.checkpoint = lambda *_: events.append('checkpoint')
        def read(kind, name):
            if kind == 'cronjob':
                return {'spec': {'suspend': True}}
            if kind == 'endpoints':
                return {'subsets': [{'addresses': [1]}]}
            pin = self.c['digests'][name.removeprefix('libraflow-')]
            return {'spec': {'replicas': 1, 'template': {'spec': {'containers': [{'image': 'repo@' + pin}]}}},
                    'status': {'readyReplicas': 1, 'updatedReplicas': 1}}
        self.t.get.side_effect = read
        expected = 'START ' + self.c['instance'] if confirm else 'no'
        with patch.object(r, 'run', return_value=b'Synced 8 existing Secret references') as run, \
                patch.object(r, 'backup', return_value=({'exporter-checkpoint.sqlite3': b''}, '', 'image')), \
                patch.object(r, 'prepare_charts', return_value=('stage', 'full', [], [b'', b''])), \
                patch('builtins.input', return_value=expected), redirect_stdout(io.StringIO()):
            if not confirm or fail:
                with self.assertRaises(r.Stop):
                    self.t.recover(self.folder, write)
            else:
                self.t.recover(self.folder, write)
            if not write:
                run.assert_not_called()
                self.t.k.assert_not_called()
        return events

    def test_preflight_does_not_write(self):
        self.assertEqual(self.simulate(write=False), [])

    def test_restore_failure_blocks_apps(self):
        self.assertEqual(self.simulate(fail=True), ['install', 'restore'])

    def test_no_approval_blocks_apps(self):
        self.assertEqual(self.simulate(confirm=False), ['install', 'restore', 'checkpoint'])

    def test_two_phase_order(self):
        self.assertEqual(self.simulate(), ['install', 'restore', 'checkpoint', 'upgrade'])


if __name__ == '__main__':
    unittest.main()
