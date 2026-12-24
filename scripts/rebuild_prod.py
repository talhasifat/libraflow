"""Operator-assisted LibraFlow recovery on a freshly enrolled replacement only."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
NS = 'libraflow-prod'
CTX = 'libraflow-prod-private'
CLASS = 'libraflow-local-retain'
CHART = ROOT / 'helm/libraflow'
APPS = ('frontend', 'user-service', 'book-service', 'loan-service', 'notification-service')
STORES = ('postgres', 'mongodb', 'rabbitmq')
CLAIM = 'libraflow-loan-export-state'
BINDINGS = ('jenkins/prod_node.py', 'infra/k3s/install-prod-guard.sh',
            'infra/k3s/install-prod-backup.sh', 'scripts/prod-backup.py',
            'monitoring/prod/readiness-sli.py')
PLAN = """Offline recovery plan | no AWS or Kubernetes requests
1. Provision separately. Fence old writers and approve replacement bindings.
2. Verify Terraform, EC2, private K3s, empty namespace, backup and chart.
3. Sync eight existing secrets. Install stores and four new claims with Helm.
4. Restore databases, broker topology and exporter checkpoint. Pause for review.
5. With explicit confirmation start five apps. Keep ingress closed and export suspended.
6. Separately verify monitoring, backups, protected Jenkins baseline and cutover."""


class Stop(Exception):
    pass


def check(ok, reason):
    if not ok:
        raise Stop(reason)


def run(*cmd, data=b''):
    env = dict(os.environ, HELM_DRIVER='configmap', AWS_PROFILE='libraflow',
               AWS_REGION='us-east-2', AWS_IGNORE_CONFIGURED_ENDPOINT_URLS='true')
    result = subprocess.run(cmd, input=data, capture_output=True, env=env, timeout=1320)
    check(result.returncode == 0, f'{Path(cmd[0]).name} {cmd[1]} failed, private output suppressed')
    return result.stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def aws(*args):
    return json.loads(run('aws', '--profile', 'libraflow', '--region', 'us-east-2',
                          '--no-cli-pager', '--output', 'json', *args))


def approved(config, confirmation):
    target = config['instance']
    check(re.fullmatch(r'i-[0-9a-f]{17}', target) and target == confirmation, 'Wrong target confirmation')
    # The original production host is never a valid recovery target.
    check(sha(target.encode()) != 'e13c1101db17bada8f86bbf46f017e5d7a05030baef473ca3a44d526d9a48b0b',
          'Refusing the original PROD host')
    for path in BINDINGS:
        check((ROOT / path).is_file(), f'Replacement enrollment inputs missing at {path}')
        ids = set(re.findall(r'\bi-[0-9a-f]{17}\b', (ROOT / path).read_text(encoding='utf8')))
        check(ids == {target}, f'Replacement enrollment required in {path}. Stop for security review.')
    for key in ('archive_sha256', 'ca_sha256'):
        check(re.fullmatch('[a-f0-9]{64}', config[key]), 'Invalid digest')
    check(re.fullmatch(r'libraflow-prod-\d{8}T\d{6}Z-[a-f0-9]{8}\.tar', config['archive'])
          and config['version_id'] not in ('', 'null'), 'Expected a versioned PROD backup')
    check(set(config['digests']) == {*STORES, *APPS, 'loan-export'}
          and all(re.fullmatch('sha256:[a-f0-9]{64}', d) for d in config['digests'].values()),
          'Supply nine approved image digests')
    check(set(config['mongo_counts']) == {'books', 'notifications'}
          and all(type(v) is int and v >= 0 for v in config['mongo_counts'].values()),
          'Expected verified MongoDB counts for this archive')


def backup(c, account, folder):
    print('Checking the exact S3 version and all eight artifacts...')
    args = ('--bucket', 'trainee-30260-libraflow-s3-backup', '--key', 'prod/libraflow/' + c['archive'],
            '--version-id', c['version_id'], '--expected-bucket-owner', account, '--checksum-mode', 'ENABLED')
    path = folder / 'sealed.tar'
    checksum = base64.b64encode(bytes.fromhex(c['archive_sha256'])).decode()
    for method in ('head-object', 'get-object'):
        meta = aws('s3api', method, *args, *([str(path)] if method == 'get-object' else []))
        check(meta['VersionId'] == c['version_id'] and 0 < meta['ContentLength'] <= 512 * 1024 * 1024
              and meta['ServerSideEncryption'] == 'AES256'
              and meta['ChecksumSHA256'] == checksum,
              'Invalid backup receipt')
    import isolated_restore as restore
    data, record, _ = restore.verify(path, c['archive_sha256'])
    path.unlink()  # Only the temporary downloaded copy
    point = record['exporter_checkpoint']
    check(point['pending_runs'] == 0, 'Reconcile pending exports before recovery')
    source = json.loads(data['recovery.json'])
    check(source['aws']['account'] == account and source['aws']['region'] == 'us-east-2'
          and source['aws']['instance'] != c['instance'] and source['namespace'] == NS
          and source['helm']['status'] == 'deployed' and source['helm']['name'] == 'libraflow',
          'Wrong backup origin or attempted in-place restore')
    images = {w['name']: w['images'] for w in source['workload_specs']}
    registry = account + '.dkr.ecr.us-east-2.amazonaws.com/'
    for name in (*APPS, 'loan-export'):
        repo = 'loan-service' if name == 'loan-export' else name
        expected = registry + 'trainee-30260-libraflow-ecr-' + repo + '@' + c['digests'][name]
        check(images['libraflow-' + name][name] == expected, 'Backup and approved release differ')
    definitions = json.loads(data['rabbitmq-definitions.json'])
    check(set(definitions) == {'vhosts', 'permissions', 'topic_permissions', 'queues',
                               'exchanges', 'bindings', 'policies'} and not definitions['policies']
          and definitions['queues'] and all(p['user'] == 'libraflow' for p in
          definitions['permissions'] + definitions['topic_permissions']), 'Review broker accounts and topology')
    print('Verified backup UTC', source['captured_utc'], '| checkpoint next date', point['next_date'])
    return data, point['first_date'], images['libraflow-loan-export']['loan-export']


def prepare_charts(folder, c, account, ip, first_date, *, snapshot=None):
    """Install one release in two phases. No ownership takeover or tracked edits."""
    check(run('helm', 'version', '--short').startswith(b'v3.22.1+'), 'Expected Helm v3.22.1')
    full = folder / 'full'
    stage = folder / 'stores'
    # Copy tracked chart files only. Never package ignored local overlays.
    if snapshot is None:
        tree = ROOT
        files = run('git', '-C', ROOT, 'ls-files', '-z', '--', 'helm/libraflow').decode().split(chr(0))
    else:
        tree, files = snapshot
    for name in filter(None, files):
        source = tree / name
        dest = full / source.relative_to(tree / 'helm/libraflow')
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, dest)
    shutil.copytree(full, stage, ignore=shutil.ignore_patterns('applications.yaml', 'ingress.yaml', 'loan-export.yaml'))
    (stage / 'templates/checkpoint.yaml').write_text(f"""apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: {CLAIM}
  annotations:
    helm.sh/resource-policy: keep
spec:
  storageClassName: {CLASS}
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi
""", encoding='utf8')
    values = {'storage': {'className': CLASS},
              'appImages': {'registry': account + '.dkr.ecr.us-east-2.amazonaws.com'},
              'loanExport': {'enabled': True, 'suspend': True, 'firstDate': first_date,
                             'imageDigest': c['digests']['loan-export'], 'nodePrivateIp': ip,
                             'roleArn': f'arn:aws:iam::{account}:role/trainee-30260-libraflow-role-loan-export'}}
    for group, names in [('applications', APPS), ('stores', STORES)]:
        values[group] = {name: {'image': {'digest': c['digests'][name]}} for name in names}
    overlay = folder / 'recovery.json'
    overlay.write_text(json.dumps(values), encoding='utf8')
    flags = ['-n', NS, '-f', full / 'values-prod.yaml', '-f', full / 'values-loan-export-prod.yaml',
             '-f', overlay, '--set', 'ingress.enabled=false,ingress.officeHttpEnabled=false,ingress.httpProbeEnabled=false']
    renders = []
    for chart in (stage, full):
        run('helm', 'lint', chart, '--strict', *flags)
        rendering = run('helm', 'template', 'libraflow', chart, *flags)
        kinds = re.findall(rb'^kind: (\S+)', rendering, re.M)
        check(kinds.count(b'StatefulSet') == 3 and kinds.count(b'PersistentVolumeClaim') == 4
              and set(kinds) <= {b'ConfigMap', b'Service', b'StatefulSet', b'PersistentVolumeClaim',
                                 b'NetworkPolicy', b'Deployment', b'CronJob', b'ServiceAccount'}
              and kinds.count(b'Deployment') == (5 if chart == full else 0)
              and kinds.count(b'CronJob') == int(chart == full)
              and (chart == stage or b'suspend: true' in rendering), 'Unexpected chart structure')
        pins = re.findall(rb'^\s*image: ".*?@(sha256:[0-9a-f]{64})"', rendering, re.M)
        check(len(pins) == len(re.findall(rb'^\s*image:', rendering, re.M))
              and set(p.decode() for p in pins) == {c['digests'][n] for n in
                  (STORES if chart == stage else c['digests'])}, 'Unexpected image pins')
        renders.append(rendering)
    return stage, full, flags, renders


class Target:
    def __init__(self, c, config):
        self.c = c
        self.config = config.resolve(strict=True)
        self.config_hash = sha(self.config.read_bytes())

    def k(self, *args, data=b''):
        check(sha(self.config.read_bytes()) == self.config_hash, 'Kubeconfig changed')
        return run('kubectl', '--kubeconfig', self.config, '--context', CTX, '-n', NS, *args, data=data)

    def get(self, *args):
        return json.loads(self.k('get', *args, '-o', 'json'))

    def inventory_empty(self):
        resources = 'pods,pvc,deploy,sts,ds,rs,job,cronjob,svc,ingress,networkpolicy,secret'
        check(not self.k('get', resources, '-o', 'name').strip(), 'Namespace is occupied. Do not retry in place.')
        check(set(self.k('get', 'cm', '-o', 'name').splitlines()) <= {b'configmap/kube-root-ca.crt'},
              'ConfigMaps or Helm history already present')
        check(not any(p['spec'].get('storageClassName') == CLASS or
                      p['spec'].get('claimRef', {}).get('namespace') == NS
                      for p in self.get('pv')['items']), 'Retained volumes require separate review')

    def identity(self):
        c = self.c
        conf = json.loads(self.k('config', 'view', '--minify', '--raw', '-o', 'json'))
        cluster = conf['clusters'][0]['cluster']
        check(cluster['server'] == 'https://127.0.0.1:16443' and not cluster.get('insecure-skip-tls-verify')
              and not cluster.get('proxy-url')
              and sha(base64.b64decode(cluster['certificate-authority-data'])) == c['ca_sha256'],
              'Expected the independently verified K3s CA and private SSM forward')
        nodes = self.get('nodes')['items']
        check(len(nodes) == 1 and nodes[0]['metadata']['uid'] == c['node_uid']
              and any(a['type'] == 'InternalIP' and a['address'] == self.ip for a in nodes[0]['status']['addresses'])
              and any(t['type'] == 'Ready' and t['status'] == 'True' for t in nodes[0]['status']['conditions']),
              'Wrong or unhealthy K3s node')
        ns = self.get('namespace', NS)
        check(ns['metadata']['uid'] == c['namespace_uid'] and ns['status']['phase'] == 'Active',
              'Wrong namespace identity')
        check(not self.k('get', 'ingress,jobs', '-o', 'name').strip(), 'Ingress or active jobs detected')

    def preflight(self):
        print('Checking approved target, AWS account, Terraform output and empty K3s storage...')
        account = aws('sts', 'get-caller-identity')['Account']
        check(f'ACCOUNT = "{account}"' in (ROOT / 'scripts/prod-backup.py').read_text(encoding='utf8'),
              'Unexpected AWS account')
        node = json.loads(run('terraform', f'-chdir={ROOT / "infra/terraform/aws/prod"}', 'output', '-json', 'prod_node'))
        check(node['instance_id'] == self.c['instance'] and node['storage_class'] == CLASS and node['namespace'] == NS
              and node['ecr_registry'] == account + '.dkr.ecr.us-east-2.amazonaws.com', 'Wrong Terraform state')
        self.ip = node['private_ip']
        target = ['--instance-ids', self.c['instance']]
        instance = aws('ec2', 'describe-instances', *target)['Reservations'][0]['Instances'][0]
        status = aws('ec2', 'describe-instance-status', *target)['InstanceStatuses'][0]
        check(instance['PrivateIpAddress'] == self.ip and instance['State']['Name'] == 'running'
              and all(status[key]['Status'] == 'ok' for key in ('InstanceStatus', 'SystemStatus')),
              'EC2 identity or health failed')
        disk = aws('ec2', 'describe-volumes', '--volume-ids', node['root_volume_id'])['Volumes'][0]
        check(disk['Encrypted'] and any(a['InstanceId'] == self.c['instance'] and a['State'] == 'attached'
              for a in disk['Attachments']), 'Unexpected root disk')
        self.identity()
        storage = self.get('storageclass', CLASS)
        check(storage['reclaimPolicy'] == 'Retain' and storage['provisioner'] == 'rancher.io/local-path'
              and storage['volumeBindingMode'] == 'WaitForFirstConsumer', 'Wrong storage policy')
        policy = 'libraflow-loan-export-identity'
        check(self.get('validatingadmissionpolicy', policy)['spec']['failurePolicy'] == 'Fail'
              and 'Deny' in self.get('validatingadmissionpolicybinding', policy)['spec']['validationActions'],
              'Missing exporter admission controls')
        self.inventory_empty()
        return account

    def helm(self, action, chart, flags):
        self.identity()
        # WaitForFirstConsumer keeps the checkpoint PVC Pending until checkpoint().
        # Wait for the three StatefulSets explicitly during the first installation.
        wait = ['--wait'] if action == 'upgrade' else []
        run('helm', action, 'libraflow', chart, *flags, '--kubeconfig', self.config,
            '--kube-context', CTX, *wait, '--timeout', '20m')
        for store in STORES:
            self.k('rollout', 'status', 'statefulset/libraflow-' + store, '--timeout=20m')

    def claims(self, pending=False):
        claims = self.get('pvc')['items']
        expected = {CLAIM, *('libraflow-' + n + '-data' for n in STORES)}
        check(len(claims) == 4 and {p['metadata']['name'] for p in claims} == expected, 'Unexpected claim set')
        result = {}
        for p in claims:
            m = p['metadata']
            check(m['annotations']['meta.helm.sh/release-name'] == 'libraflow'
                  and m['annotations']['meta.helm.sh/release-namespace'] == NS
                  and m['annotations']['helm.sh/resource-policy'] == 'keep'
                  and p['spec']['storageClassName'] == CLASS, 'Unexpected claim ownership')
            if pending and m['name'] == CLAIM:
                check(p['status']['phase'] == 'Pending', 'Checkpoint claim was already used')
            else:
                check(p['status']['phase'] == 'Bound', 'Unbound claim')
                pv = self.get('pv', p['spec']['volumeName'])
                check(pv['spec']['claimRef']['uid'] == m['uid'] and pv['spec']['persistentVolumeReclaimPolicy'] == 'Retain',
                      'Volume binding mismatch')
            result[m['name']] = m['uid']
        return result

    def execute(self, store, *args, data=b''):
        return self.k('exec', '-i', f'libraflow-{store}-0', '-c', store, '--', *args, data=data)

    def databases(self, data):
        print('Restoring PostgreSQL and comparing COPY counts...')
        def sql(db, query):
            return self.execute('postgres', 'psql', '-XqwAt', '-v', 'ON_ERROR_STOP=1',
                                '-U', 'postgres', '-d', db, '-c', query).strip()

        tables = {'users_db': ('users', '_prisma_migrations'),
                  'loans_db': ('loans', 'outbox_events', 'alembic_version')}
        for db in tables:
            check(sql(db, "SELECT count(*) FROM pg_tables WHERE schemaname='public'") == b'0',
                  'Existing PostgreSQL tables')
        import isolated_restore as restore
        sql('loans_db', 'CREATE ROLE libra_loan_export NOLOGIN NOINHERIT; '
                        'ALTER ROLE libra_loan_export SET default_transaction_read_only = on')
        for db, names in tables.items():
            dump = data[f'postgres-{db}.dump']
            self.execute('postgres', 'pg_restore', '--list', data=dump)
            expected = restore.dump_counts(self.execute('postgres', 'pg_restore', '--data-only', '--file=-', data=dump))
            check(set(expected) == set(names), 'Unexpected PostgreSQL tables')
            self.execute('postgres', 'pg_restore', '--single-transaction', '--exit-on-error', '-w',
                         '-U', 'postgres', '-d', db, data=dump)
            for name in names:
                check(int(sql(db, f'SELECT count(*) FROM {name}')) == expected[name], 'PostgreSQL counts differ')
        print('Restoring MongoDB and checking counts and unique indexes...')
        for db, collection, index in [('books_db', 'books', 'isbn'), ('notifications_db', 'notifications', 'event_id')]:
            auth = """const a=db.getSiblingDB('admin').auth(process.env.MONGO_INITDB_ROOT_USERNAME,
                      process.env.MONGO_INITDB_ROOT_PASSWORD); if (a!==1 && !a.ok) quit(2);""" + f"const d=db.getSiblingDB('{db}');"
            self.execute('mongodb', 'mongosh', '--quiet', '--eval', auth + 'if(d.getCollectionNames().length) quit(3)')
            self.execute('mongodb', 'sh', '-c', MONGO, 'restore', db, data=data[f'mongo-{db}.archive.gz'])
            count = self.c['mongo_counts'][collection]
            query = f"""const c=d.getCollection('{collection}');
                if (d.getCollectionNames().length!==1 || c.countDocuments()!=={count} ||
                    !c.getIndexes().some(i=>i.unique && i.key.{index}===1)) quit(4)"""
            self.execute('mongodb', 'mongosh', '--quiet', '--eval', auth + query)
        print('Restoring RabbitMQ topology. Queue message bodies are outside this backup.')
        payload = data['rabbitmq-definitions.json']
        expected = json.loads(payload)
        actual = json.loads(self.execute('rabbitmq', 'sh', '-c', BROKER, data=payload))
        check(all(item in actual[key] for key in ('permissions', 'topic_permissions')
                  for item in expected[key]), 'Broker permissions differ')
        for key in ('queues', 'exchanges', 'bindings'):
            check(sorted(json.dumps(x, sort_keys=True) for x in expected[key]) ==
                  sorted(json.dumps(x, sort_keys=True) for x in actual[key]), 'Broker topology mismatch')

    def checkpoint(self, image, payload):
        print('Restoring checkpoint to the new claim with exporter disabled...')
        label = {'recovery': 'checkpoint'}
        meta = {'name': 'checkpoint-restore', 'labels': label}
        policy = {'apiVersion': 'networking.k8s.io/v1', 'kind': 'NetworkPolicy', 'metadata': meta,
                  'spec': {'podSelector': {'matchLabels': label}, 'policyTypes': ['Ingress', 'Egress']}}
        pod = {'apiVersion': 'v1', 'kind': 'Pod', 'metadata': meta, 'spec': {
            'restartPolicy': 'Never', 'activeDeadlineSeconds': 600, 'automountServiceAccountToken': False,
            'securityContext': {'runAsNonRoot': True, 'runAsUser': 10001, 'runAsGroup': 10001,
                                'fsGroup': 10001, 'seccompProfile': {'type': 'RuntimeDefault'}},
            'volumes': [{'name': 'state', 'persistentVolumeClaim': {'claimName': CLAIM}}],
            'containers': [{'name': 'restore', 'image': image, 'command': ['python', '-B', '-c',
                            "import os,time\nwhile not os.path.exists('/tmp/done'): time.sleep(1)"],
                            'securityContext': {'allowPrivilegeEscalation': False, 'capabilities': {'drop': ['ALL']}},
                            'resources': {'requests': {'cpu': '20m', 'memory': '32Mi'},
                                          'limits': {'cpu': '250m', 'memory': '256Mi'}},
                            'volumeMounts': [{'name': 'state', 'mountPath': '/data'}]}]}}
        for obj in (policy, pod):
            body = json.dumps(obj).encode()
            self.k('create', '--dry-run=server', '-f', '-', data=body)
            self.k('create', '-f', '-', data=body)
        self.k('wait', '--for=condition=Ready', 'pod/checkpoint-restore', '--timeout=240s')
        self.claims()
        self.k('exec', '-i', 'checkpoint-restore', '--', 'python', '-B', '-c', COPY, sha(payload), data=payload)
        self.k('wait', '--for=jsonpath={.status.phase}=Succeeded', 'pod/checkpoint-restore', '--timeout=60s')

    def quiet(self):
        self.identity()
        check(not self.k('get', 'deploy,rs,ds,cronjob', '-o', 'name').strip(), 'Unexpected writers')
        pods = {p['metadata']['name'] for p in self.get('pods')['items'] if p['status']['phase'] != 'Succeeded'}
        check(pods == {f'libraflow-{s}-0' for s in STORES}, 'Unexpected active pods')

    def recover(self, folder, write):
        account = self.preflight()
        data, first, image = backup(self.c, account, folder)
        stage, full, flags, renders = prepare_charts(folder, self.c, account, self.ip, first)
        if not write:
            print('Read-only checks passed. Server admission, restore and cutover remain untested.')
            return
        for rendering in renders:
            self.k('apply', '--dry-run=server', '-f', '-', data=rendering)
        self.identity()
        self.inventory_empty()
        print('Syncing the eight existing PROD credentials...')
        receipt = run('powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
                      '-File', ROOT / 'scripts/sync-prod-kubernetes-secrets.ps1',
                      '-Kubeconfig', self.config, '-KubeContext', CTX)
        check(b'Synced 8 existing Secret references' in receipt and
              len(self.k('get', 'secret', '-o', 'name').splitlines()) == 8, 'Secret sync incomplete')
        print('Installing isolated stores through Helm...')
        self.helm('install', stage, flags)
        self.quiet()
        original = self.claims(pending=True)
        self.databases(data)
        self.quiet()
        check(original == self.claims(pending=True), 'Claims changed before checkpoint restore')
        self.checkpoint(image, data['exporter-checkpoint.sqlite3'])
        self.quiet()
        check(original == self.claims(), 'Claims changed')
        print('STOP for reconciliation. Check grants, migrations, outbox, checkpoint and signed release.')
        answer = input('With separate approval for migrations and consumers, type START plus a space and instance ID: ')
        check(answer == 'START ' + self.c['instance'], 'Application start withheld')
        self.quiet()
        check(original == self.claims(), 'Claims changed before upgrade')
        # Helm will start migrations and background consumers here.
        self.helm('upgrade', full, flags)
        self.identity()
        check(self.get('cronjob', 'libraflow-loan-export')['spec']['suspend'] is True
              and original == self.claims(), 'Exporter or claim verification failed')
        for name in APPS:
            app = 'libraflow-' + name
            self.k('rollout', 'status', 'deployment/' + app, '--timeout=180s')
            dep = self.get('deployment', app)
            containers = dep['spec']['template']['spec']['containers']
            check(dep['status']['readyReplicas'] == dep['status']['updatedReplicas'] == dep['spec']['replicas'] > 0
                  and len(containers) == 1 and containers[0]['image'].endswith('@' + self.c['digests'][name])
                  and any(s.get('addresses') for s in self.get('endpoints', app).get('subsets', [])),
                  'Deployment or service readiness mismatch')
            print(name, 'ready with approved digest and service endpoints')
        print('Internal restore checks passed. Traffic, export, backups, monitoring and Jenkins require separate review.')


MONGO = r"""set -eu
umask 077
p=$(mktemp /dev/shm/libraflow-restore.XXXXXX)
trap 'rm -f -- "$p"' EXIT
mongosh --quiet --nodb --eval 'print(JSON.stringify({password:process.env.MONGO_INITDB_ROOT_PASSWORD}))' </dev/null > "$p"
mongorestore --config "$p" --host 127.0.0.1 --username "$MONGO_INITDB_ROOT_USERNAME" \
  --authenticationDatabase admin --archive --gzip --stopOnError --nsInclude "$1.*"
"""

BROKER = r"""set -eu
umask 077
p=$(mktemp)
trap 'rm -f -- "$p"' EXIT
cat > "$p"
rabbitmqctl --quiet import_definitions "$p" >&2
rabbitmqctl --quiet export_definitions -
"""

COPY = """import hashlib, os, pathlib, sqlite3, sys
os.umask(0o077)
d = pathlib.Path('/data/state')
d.mkdir(mode=0o700)
p = d / 'checkpoint.sqlite3'
raw = sys.stdin.buffer.read()
if hashlib.sha256(raw).hexdigest() != sys.argv[1]: sys.exit(2)
with p.open('xb') as f:
    f.write(raw)
    f.flush()
    os.fsync(f.fileno())
if hashlib.sha256(p.read_bytes()).hexdigest() != sys.argv[1]: sys.exit(3)
db = sqlite3.connect(p.as_uri() + '?mode=ro&immutable=1', uri=True)
if db.execute('pragma integrity_check').fetchall() != [('ok',)]: sys.exit(4)
if db.execute('select count(*) from runs where complete=0').fetchone()[0]: sys.exit(5)
if not dict(db.execute('select key,value from settings')).get('next_date'): sys.exit(6)
db.close()
pathlib.Path('/tmp/done').touch()
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, help='Private, reviewed JSON recovery plan')
    parser.add_argument('--kubeconfig', type=Path)
    parser.add_argument('--confirm-instance')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    if not any(vars(args).values()):
        print(PLAN)
        return
    check(sys.version_info >= (3, 11), 'Python 3.11 or newer is required')
    check(args.plan and args.kubeconfig and args.confirm_instance and __debug__,
          'Provide the plan, private kubeconfig and exact target. Optimized Python is unsupported.')
    config = json.loads(args.plan.read_text(encoding='utf-8-sig'))
    check((ROOT / 'scripts/isolated_restore.py').is_file() and CHART.is_dir(),
          'Use a complete reviewed checkout with the existing isolated restore verifier')
    check(re.fullmatch('[0-9a-f]{40}', config['reviewed_commit']) and
          run('git', '-C', ROOT, 'rev-parse', 'HEAD').decode().strip() == config['reviewed_commit']
          and not run('git', '-C', ROOT, 'status', '--porcelain', '--', 'helm/libraflow', 'jenkins',
                      'infra', 'scripts/isolated_restore.py', 'scripts/prod-backup.py',
                      'scripts/sync-prod-kubernetes-secrets.ps1', 'monitoring/prod').strip(), 'Use the clean, approved recovery commit')
    approved(config, args.confirm_instance)
    if args.execute:
        check(sys.stdin.isatty() and input('Confirm old writers fenced and recovery authorized. Type RESTORE and a space plus instance ID: ')
              == 'RESTORE ' + config['instance'], 'Recovery not confirmed')
    with tempfile.TemporaryDirectory(prefix='libraflow-private-') as tmp:
        Target(config, args.kubeconfig).recover(Path(tmp), args.execute)


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        print('STOP:', str(error) if isinstance(error, Stop) else type(error).__name__,
              '| Preserve partial state. Keep access closed. Review before any further action.', file=sys.stderr)
        sys.exit(1)
