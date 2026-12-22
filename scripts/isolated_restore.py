"""Validate a sealed local backup, optionally restore into disposable offline containers."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_hex
import argparse
import gzip
import json
import os
import sqlite3
import subprocess
import tarfile
import time


DOCKER = ['docker', '--context', 'default']
MAX_ARCHIVE = 512 * 1024 * 1024

ARTIFACTS = {
    'postgres-roles.sql', 'postgres-users_db.dump', 'postgres-loans_db.dump',
    'mongo-books_db.archive.gz', 'mongo-notifications_db.archive.gz',
    'rabbitmq-definitions.json', 'exporter-checkpoint.sqlite3', 'recovery.json',
}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def docker(*args, payload=None, env=None, label='Docker action'):
    result = subprocess.run([*DOCKER, *args], input=payload, capture_output=True, env=env, timeout=90)
    if result.returncode:
        raise RuntimeError(f'{label} returned {result.returncode}; sensitive tool output suppressed')
    return result.stdout


def isolated(image, name, paths, keys, ready, operation):
    started = time.monotonic()
    flags = [part for path in paths for part in ('--tmpfs', path)]
    env_flags = [part for key in keys for part in ('-e', key)]
    docker('run', '-d', '--pull', 'never', '--network', 'none', '--hostname', 'localhost', '--name', name, '--label', 'libraflow.purpose=isolated-restore',
           *flags, *env_flags, image, env={**os.environ, **keys}, label=f'Start {image}')
    try:
        mode = docker('inspect', '--format', '{{.HostConfig.NetworkMode}}', name, label='Verify offline container')
        assert mode.strip() == b'none', 'Container networking is not isolated'
        for _ in range(45):
            probe = subprocess.run([*DOCKER, 'exec', name, *ready], capture_output=True, timeout=12)
            if probe.returncode == 0:
                ready_at = time.monotonic()
                result, private = operation(name)
                return ({**result, 'image': image, 'network': 'none',
                         'startup_seconds': round(ready_at - started, 3),
                         'ready_and_verified_seconds': round(time.monotonic() - started, 3)}, private)
            time.sleep(1)
        raise RuntimeError(f'{image} did not reach readiness')
    finally:
        docker('rm', '-f', '-v', name, label=f'Remove isolated {image} container')


def pg_json(name, db, sql):
    output = docker('exec', name, 'psql', '-XqwAt', '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-d', db,
                    '-c', sql, label=f'Read isolated {db}')
    return json.loads(output)


def dump_counts(sql):
    counts = {}
    current = None
    for line in sql.splitlines():
        if current is not None:
            if line == b'\\.':
                current = None
            else:
                counts[current] += 1
        elif line.startswith(b'COPY public.'):
            current = line.split(b' ', 2)[1].split(b'.', 1)[1].decode('ascii')
            assert current not in counts, 'Duplicate archive COPY section'
            counts[current] = 0
    assert current is None, 'Truncated archive COPY section'
    return counts


def postgres(name, data):
    results, private = {}, {}
    for db in ['users_db', 'loans_db']:
        dump = data[f'postgres-{db}.dump']
        toc = docker('exec', '-i', name, 'pg_restore', '--list', payload=dump, label=f'{db} pg_restore --list')
        assert b'TABLE DATA' in toc
        docker('exec', name, 'createdb', '-U', 'postgres', db, label=f'Create isolated {db}')
        started = time.monotonic()
        docker('exec', '-i', name, 'pg_restore', '--exit-on-error', '--no-owner', '--no-privileges', '-U', 'postgres',
               '-d', db, payload=dump, label=f'Restore {db}')
        seconds = round(time.monotonic() - started, 3)
        expected = dump_counts(docker('exec', '-i', name, 'pg_restore', '--data-only', '--file=-',
                                      payload=dump, label=f'Count {db} archive data in memory'))
        tables = ('users', '_prisma_migrations') if db == 'users_db' else ('loans', 'outbox_events', 'alembic_version')
        assert set(expected) == set(tables), 'Unexpected PostgreSQL archive table inventory'
        actual = pg_json(name, db, 'SELECT json_build_object('
                         + ','.join(f"'{table}',(SELECT count(*) FROM {table})" for table in tables) + ')')
        assert actual == expected, 'Restored PostgreSQL row counts differ from archive'
        results[db] = {'archive_rows': expected, 'restored_rows': actual, 'restore_seconds': seconds}
    user_sql = """SELECT json_build_object(
      'users',(SELECT json_agg(u) FROM (SELECT id,role,is_active,created_at,updated_at FROM users) u),
      'migrations',(SELECT json_agg(migration_name ORDER BY migration_name)
                    FROM _prisma_migrations WHERE finished_at IS NOT NULL AND rolled_back_at IS NULL),
      'duplicate_email_groups',(SELECT count(*) FROM (SELECT email FROM users GROUP BY email HAVING count(*)>1) e)
    )"""
    loan_sql = """SELECT json_build_object(
      'loans',(SELECT json_agg(l) FROM (SELECT id,user_id,book_id,status,borrowed_at,due_at,returned_at,created_at,updated_at FROM loans) l),
      'outbox_events',(SELECT json_agg(o) FROM (SELECT id,event_type,aggregate_id,created_at,published_at FROM outbox_events) o),
      'migrations',(SELECT json_agg(version_num) FROM alembic_version),
      'duplicate_idempotency_groups',(SELECT count(*) FROM
          (SELECT user_id,idempotency_key FROM loans GROUP BY user_id,idempotency_key HAVING count(*)>1) d),
      'duplicate_open_loan_groups',(SELECT count(*) FROM
          (SELECT user_id,book_id FROM loans WHERE status IN ('PENDING','ACTIVE','RETURN_PENDING')
           GROUP BY user_id,book_id HAVING count(*)>1) d)
    )"""
    private.update(pg_json(name, 'users_db', user_sql))
    results['users_db']['migration_versions'] = private.pop('migrations')
    assert results['users_db']['migration_versions'] == ['20260101000000_initial'], 'Unexpected Users schema version'
    private.update(pg_json(name, 'loans_db', loan_sql))
    results['loans_db']['migration_versions'] = private.pop('migrations')
    assert results['loans_db']['migration_versions'] == ['20260101_initial'], 'Unexpected Loans schema version'
    for name in ('users', 'loans', 'outbox_events'):
        assert isinstance(private[name], list) and private[name], 'Expected persistent PostgreSQL business rows'
    return results, private


def mongo(name, data):
    results, private = {}, {}
    for db, collection, projection in (
        ('books_db', 'books', '{total_copies:1,available_copies:1,reservations:1,created_at:1,updated_at:1}'),
        ('notifications_db', 'notifications', '{event_id:1,loan_id:1,user_id:1,type:1,created_at:1,read_at:1}'),
    ):
        started = time.monotonic()
        docker('exec', '-i', name, 'mongorestore', '--host', '127.0.0.1', '--archive', '--gzip', '--stopOnError',
               '--nsInclude', f'{db}.*', payload=data[f'mongo-{db}.archive.gz'], label=f'Restore isolated {db}')
        seconds = round(time.monotonic() - started, 3)
        js = (f'const d=db.getSiblingDB("{db}"); const c=d.getCollection("{collection}"); '
              f'const rows=c.find({{}},{projection}).toArray().map(x=>({{...x,_id:x._id.toString()}})); '
              'const indexes=c.getIndexes().map(x=>({key:x.key,unique:!!x.unique})); '
              'print(JSON.stringify({collections:d.getCollectionNames(),documents:c.countDocuments(),indexes,rows}));')
        counts = docker('exec', name, 'mongosh', '--quiet', '--eval', js, label=f'Read isolated {db} counts')
        summary = json.loads(counts.decode().strip().splitlines()[-1])
        private[collection] = summary.pop('rows')
        assert summary['collections'] == [collection] and summary['documents'] == len(private[collection]) > 0
        field = 'isbn' if collection == 'books' else 'event_id'
        assert any(x['key'] == {field: 1} and x['unique'] for x in summary['indexes']), 'Missing unique MongoDB business index'
        results[db] = {**summary, 'restore_seconds': seconds}
    return results, private


def rabbit(name, definitions):
    assert set(definitions) == {'vhosts', 'permissions', 'topic_permissions', 'queues', 'exchanges', 'bindings', 'policies'}
    assert not definitions['policies']
    assert set(row['user'] for row in [*definitions['permissions'], *definitions['topic_permissions']]) <= {'libraflow', 'guest'}
    started = time.monotonic()
    docker('exec', '-i', name, 'sh', '-c',
           'umask 077; p=$(mktemp); trap \'rm -f -- "$p"\' EXIT; cat > "$p"; rabbitmqctl --quiet import_definitions "$p"',
           payload=json.dumps(definitions).encode(), label='Import isolated RabbitMQ definitions')
    seconds = round(time.monotonic() - started, 3)
    values = docker('exec', name, 'rabbitmqctl', '--quiet', 'list_queues', 'name', 'durable', 'messages',
                    '--formatter', 'json', label='Verify isolated RabbitMQ queue inventory')
    observed = json.loads(values)
    assert {item['name']: item['durable'] for item in observed} == {item['name']: item['durable'] for item in definitions['queues']}
    assert all(item['messages'] == 0 for item in observed)
    actual = docker('exec', name, 'sh', '-c',
                    'umask 077; p=$(mktemp); trap \'rm -f -- "$p"\' EXIT; rabbitmqctl --quiet export_definitions "$p" >&2 && cat "$p"',
                    label='Verify isolated RabbitMQ topology')
    actual = json.loads(actual)
    for kind in ('permissions', 'queues', 'exchanges', 'bindings'):
        assert all(item in actual[kind] for item in definitions[kind]), f'RabbitMQ {kind} differ from archive'
    return ({'queues': [i['name'] for i in observed], 'messages': 0,
             'exchanges_restored': len(definitions['exchanges']), 'bindings_restored': len(definitions['bindings']),
             'permissions_restored': len(definitions['permissions']), 'restore_seconds': seconds}, {})


def date(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')) if value else None


def consistency(private, source, cutoff):
    users = {row['id']: row for row in private['users']}
    books = {row['_id']: row for row in private['books']}
    loans = {row['id']: row for row in private['loans']}
    events = {row['id']: row for row in private['outbox_events']}
    notifications = {row['event_id']: row for row in private['notifications']}
    loan_fields = {'loan.created':'BOOK_BORROWED','loan.returned':'BOOK_RETURNED','loan.overdue':'BOOK_OVERDUE'}
    reservations = [(b['_id'], r) for b in books.values() for r in b.get('reservations', [])]
    live_reservations = {(book, row['loan_id']) for book, row in reservations
                         if not row.get('rejected') and not row['released_at']}
    open_states = {'PENDING', 'ACTIVE', 'RETURN_PENDING'}
    open_required = {(loan['book_id'], loan['id']) for loan in loans.values() if loan['status'] == 'ACTIVE'}
    open_possible = {(loan['book_id'], loan['id']) for loan in loans.values() if loan['status'] in open_states}
    checks = {
        'loan_owner_missing_or_not_member': sum(row['user_id'] not in users
            or users[row['user_id']]['role'] != 'MEMBER' for row in loans.values()),
        'non_failed_loan_book_missing': sum(row['status'] != 'FAILED' and row['book_id'] not in books for row in loans.values()),
        'loan_timestamp_inconsistencies': sum(
            (not row['borrowed_at'] or not row['due_at'] or date(row['due_at']) < date(row['borrowed_at'])
             or (row['status'] == 'RETURNED' and (not row['returned_at']
                 or date(row['returned_at']) < date(row['borrowed_at']))))
            for row in loans.values() if row['status'] in {'ACTIVE','RETURN_PENDING','RETURNED'}),
        'active_loan_reservation_missing': len(open_required - live_reservations),
        'live_reservation_without_open_loan': len(live_reservations - open_possible),
        'reservation_wrong_book_or_unknown_loan': sum(r['loan_id'] not in loans or loans[r['loan_id']]['book_id'] != b
                                                       for b, r in reservations),
        'duplicate_reservation_keys': len(reservations) - len({(b, r['loan_id']) for b, r in reservations}),
        'inventory_count_mismatches': sum(
            not 0 <= b['available_copies'] <= b['total_copies']
            or b['total_copies'] - b['available_copies'] != sum(
                not r.get('rejected') and not r['released_at'] for r in b.get('reservations', [])) for b in books.values()),
        'outbox_missing_loan': sum(row['aggregate_id'] not in loans for row in events.values()),
        'notification_wrong_owner_or_unknown_event': sum(
            row['user_id'] not in users or row['loan_id'] not in loans
            or loans[row['loan_id']]['user_id'] != row['user_id'] or event_id not in events
            or events[event_id]['aggregate_id'] != row['loan_id']
            or loan_fields.get(events[event_id]['event_type']) != row['type']
            for event_id, row in notifications.items()),
        'published_outbox_without_notification': sum(bool(e['published_at']) and event_id not in notifications
                                                      for event_id, e in events.items()),
        'duplicate_notification_events': len(private['notifications']) - len(notifications),
        'duplicate_loan_idempotency_groups': private['duplicate_idempotency_groups'],
        'duplicate_open_loan_groups': private['duplicate_open_loan_groups'],
        'duplicate_email_groups': private['duplicate_email_groups'],
    }
    fields = {'users': ('updated_at',), 'loans': ('updated_at',), 'outbox_events': ('published_at',),
              'books': ('updated_at',), 'notifications': ('read_at',)}
    if source is None:
        return {'checks_failures': checks, 'source_comparison': 'not measured'}
    comparisons = {}
    for table, other in fields.items():
        rows = private[table]
        created = max(date(row['created_at']) for row in rows)
        changed = max(date(row[field]) for row in rows for field in ('created_at', *other) if row.get(field))
        reference = source['data_collections'][table]
        comparisons[table] = {
            'restored_rows': len(rows), 'source_rows': reference['total'],
            'row_count_delta': reference['total'] - len(rows),
            'latest_recovered_create_utc': created.isoformat(), 'latest_recovered_change_utc': changed.isoformat(),
            'latest_create_matches_source': created == date(reference['latest_created']),
            'latest_change_matches_source': changed == date(reference['latest_change']),
            'source_created_since_capture': reference['created_since_capture'],
            'source_changed_since_capture': reference['changed_since_capture'],
        }
    return {
        'checks_failures': checks,
        'loan_status_counts': dict(Counter(row['status'] for row in loans.values())),
        'published_events': sum(bool(row['published_at']) for row in events.values()),
        'inventory_total_copies': sum(b['total_copies'] for b in books.values()),
        'inventory_available_copies': sum(b['available_copies'] for b in books.values()),
        'live_reservations': len(live_reservations),
        'source_comparison': comparisons,
        'recovery_point_age_at_reference_seconds': round((date(source['reference_start_utc']) - date(cutoff)).total_seconds(), 3),
        'no_loss_detected_in_measured_scope': all(row['row_count_delta'] == 0 and row['latest_create_matches_source']
            and row['latest_change_matches_source'] and row['source_changed_since_capture'] == 0 for row in comparisons.values()),
    }



def verify(archive_path, expected_digest, source=None):
    if not __debug__:
        raise RuntimeError('Run with Python assertions enabled')
    if not archive_path.is_file() or archive_path.stat().st_size > MAX_ARCHIVE:
        raise ValueError('Expected a local archive up to 512 MiB')
    with archive_path.open('rb') as stream:
        payload = stream.read(MAX_ARCHIVE + 1)
    if len(payload) > MAX_ARCHIVE or sha256(payload).hexdigest() != expected_digest:
        raise ValueError('Archive SHA-256 mismatch')
    record = {'archive_bytes': len(payload), 'archive_sha256': expected_digest}
    with tarfile.open(fileobj=BytesIO(payload), mode='r:') as archive:
        expected = ARTIFACTS | {'manifest.json'}
        assert set(archive.getnames()) == expected and len(archive.getmembers()) == len(expected)
        assert all(member.isfile() and 0 < member.size <= len(payload) for member in archive.getmembers())
        assert sum(m.size for m in archive.getmembers()) <= len(payload)
        manifest = json.load(archive.extractfile('manifest.json'))
        assert manifest['format'] == 1 and {i['name'] for i in manifest['artifacts']} == ARTIFACTS
        assert len(manifest['artifacts']) == len(ARTIFACTS)
        data = {member['name']: archive.extractfile(member['name']).read() for member in manifest['artifacts']}
    for member in manifest['artifacts']:
        contents = data[member['name']]
        assert len(contents) == member['bytes'] and sha256(contents).hexdigest() == member['sha256']
        if member['name'].endswith('.gz'):
            with gzip.GzipFile(fileobj=BytesIO(contents)) as stream:
                assert stream.read(4) == bytes.fromhex('6de29981')
    recovery = json.loads(data['recovery.json'])
    cutoff = source['capture_lower_bound_utc'] if source is not None else recovery['captured_utc']
    assert date(cutoff) <= date(recovery['captured_utc']) <= date(manifest['created_utc'])
    record.update(artifacts=manifest['artifacts'], capture_lower_bound_utc=cutoff,
                  recovery_metadata_timestamp_utc=recovery['captured_utc'], archive_sealed_utc=manifest['created_utc'],
                  backup_helm_revision=int(recovery['helm']['revision']))
    roles = data['postgres-roles.sql']
    for role in (b'libra_users', b'libra_loans', b'libra_loan_export'):
        assert b'CREATE ROLE ' + role + b';' in roles
    assert b" PASSWORD '" not in roles.upper()
    with closing(sqlite3.connect(':memory:')) as checkpoint:
        checkpoint.deserialize(data['exporter-checkpoint.sqlite3'])
        assert checkpoint.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        settings = dict(checkpoint.execute('SELECT key, value FROM settings'))
        record['exporter_checkpoint'] = {'integrity_check': 'ok', 'first_date': settings['first_date'],
                                         'next_date': settings['next_date'],
                                         'pending_runs': checkpoint.execute('SELECT count(*) FROM runs WHERE complete = 0').fetchone()[0]}

    return data, record, cutoff


def restore(data, record, source, cutoff):
    endpoint = json.loads(docker('context', 'inspect', DOCKER[-1]))[0]['Endpoints']['docker']['Host']
    if not endpoint.startswith(('unix:///', 'npipe:////./pipe/')):
        raise ValueError('Refusing a remote Docker endpoint')
    prefix = 'libraflow-660752-restore-' + token_hex(12)
    record['container_prefix'] = prefix
    restore_started = time.monotonic()
    private = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {
            'postgres': pool.submit(isolated, 'postgres:17-alpine', prefix + '-pg', ['/var/lib/postgresql/data'],
                                    {'POSTGRES_PASSWORD': token_hex(24)}, ['pg_isready', '-q', '-h', '127.0.0.1', '-U', 'postgres'],
                                    lambda name: postgres(name, data)),
            'mongodb': pool.submit(isolated, 'mongo:8.0', prefix + '-mongo', ['/data/db', '/data/configdb'], {},
                                   ['mongosh', '--quiet', '--eval', 'db.adminCommand({ping:1}).ok'], lambda name: mongo(name, data)),
            'rabbitmq': pool.submit(isolated, 'rabbitmq:4.2-alpine', prefix + '-rabbit', [],
                                    {'RABBITMQ_DEFAULT_USER': 'libraflow', 'RABBITMQ_DEFAULT_PASS': token_hex(24),
                                     'RABBITMQ_NODENAME': 'rabbit@localhost',
                                     'RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS': '+S 2:2 +A 2', 'RABBITMQ_CTL_ERL_ARGS': '+S 1:1 +A 1'},
                                    ['sh', '-c', "netstat -ln | grep -q ':5672 '"],
                                    lambda name: rabbit(name, json.loads(data['rabbitmq-definitions.json']))),
        }
        for name, task in jobs.items():
            try:
                facts, in_memory = task.result()
                record[name] = {'status': 'PASS', **facts}
                private.update(in_memory)
            except (AssertionError, RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
                record[name] = {'status': 'FAIL', 'error': str(error) if isinstance(error, RuntimeError) else type(error).__name__}
    record['startup_restore_store_validation_cleanup_seconds'] = round(time.monotonic() - restore_started, 3)
    remaining = docker('ps', '-a', '--filter', f'name={prefix}', '--format', '{{.Names}}', label='Verify fixture cleanup')
    assert not remaining.strip()
    record['cleanup'] = 'No probe containers remain.'
    if all(record[name]['status'] == 'PASS' for name in jobs):
        result = consistency(private, source, cutoff)
        record['consistency'] = result
        record['status'] = 'PASS' if (not any(result['checks_failures'].values()) and
                                      result.get('no_loss_detected_in_measured_scope', True)) else 'REVIEW'
    else:
        record['status'] = 'FAIL'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--sha256', required=True, help='Digest from the trusted backup receipt')
    parser.add_argument('--baseline', type=Path, help='Optional private source baseline JSON')
    parser.add_argument('--context', choices=('default', 'desktop-linux'), default='default')
    parser.add_argument('--restore-isolated', action='store_true', help='Run the disposable database drill')
    args = parser.parse_args()
    source = json.loads(args.baseline.read_text(encoding='utf-8')) if args.baseline else None
    data, record, cutoff = verify(args.archive, args.sha256, source)
    if not args.restore_isolated:
        print('Archive verified. No restore requested.')
        return 0
    DOCKER[-1] = args.context
    record['started_utc'] = timestamp()
    restore(data, record, source, cutoff)
    record['finished_utc'] = timestamp()
    print(json.dumps(record, indent=2))
    return int(record['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
