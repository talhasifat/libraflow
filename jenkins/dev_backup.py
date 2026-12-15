"""DEV migration admission and private recovery copies. Never archive these files in Jenkins."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

from dev_access import DEV, KUBE
from publish import require
from release_files import atomic, sync_dir
from release_manifest import canonical

PRISMA = "18f600b4b1b2c3a421ca88a4159f7c11e161dcc146cbbc2d35116e95d455ecc0"
MIGRATIONS = {"user-service": ("prisma/migrations", "0afc0ea940f01442f1fd8ae7c69276eda0c4a680"),
              "loan-service": ("migrations", "5a16b4f5895b6a1c019649ac069c39b433a51fc6")}
TABLES = {
    "users": {"users": "id:uuid full_name:varchar email:varchar password_hash:text role:Role "
                       "is_active:bool created_at:timestamptz updated_at:timestamptz"},
    "loans": {"loans": "id:uuid user_id:uuid book_id:varchar book_title:varchar status:varchar "
                       "borrowed_at:timestamptz due_at:timestamptz returned_at:timestamptz "
                       "idempotency_key:varchar error_code:varchar correlation_id:uuid "
                       "created_at:timestamptz updated_at:timestamptz",
              "outbox_events": "id:uuid event_type:varchar aggregate_id:uuid payload:jsonb "
                               "created_at:timestamptz published_at:timestamptz attempts:int4 "
                               "last_error:varchar next_attempt_at:timestamptz"},
}
INDEXES = {
    "users": "_prisma_migrations_pkey users_email_key users_pkey users_role_created_at_idx",
    "loans": "alembic_version_pkc ix_loan_book ix_loan_created ix_loan_status_due ix_loan_status_updated "
             "ix_loan_user_created ix_outbox_pending loans_pkey outbox_events_pkey uq_loan_open_member_book "
             "uq_loan_user_key uq_outbox_aggregate_type",
}


def migration_sources(candidate):
    # The isolated seed is pinned to the original reviewed source. Check inherited image revisions too.
    for name, (directory, expected) in MIGRATIONS.items():
        revision = candidate["components"][name]["sourceRevision"]
        ref = f"{revision}:services/{name}/{directory}"
        actual = subprocess.check_output(["git", "rev-parse", "--verify", ref], text=True).strip()
        require(actual == expected, "Migration tree changed. Review schema and recovery before delivery.")


def client():
    # Reuse the existing logical dump and validation routines without invoking the PROD CLI or upload path.
    spec = importlib.util.spec_from_file_location("logical_backup", Path("scripts/prod-backup.py").resolve())
    backup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(backup)
    backup.NAMESPACE = DEV
    backup.KUBECONFIG = str(KUBE)
    return backup


def sql(backup, db, query):
    require(db in TABLES, "Unexpected application database")
    shell = ('export PGPASSWORD="$LIBRA_' + db.upper() + '_DB_PASSWORD"; '
             'export PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=10000"; '
             'exec psql -X -w -v ON_ERROR_STOP=1 -h libraflow-postgres -U libra_' + db +
             ' -d ' + db + '_db -Atc "$1"')
    return backup.run("Read-only schema check", backup.db_command(
        "postgres", "sh", "-ec", shell, "check", query)).decode().splitlines()


def check_history(db, history):
    expected = ([f"20260101000000_initial|{PRISMA}|t|t|1"] if db == "users" else ["20260101_initial"])
    require(history == expected, "Unreviewed, failed or incomplete database migration")


def schemas(backup):
    result = {}
    pg = backup.get("secret", "libraflow-postgres-secret")["data"]
    for db, name in (("users", "user-service"), ("loans", "loan-service")):
        secret = backup.get("secret", f"libraflow-{name}-secret")["data"]
        url = urlsplit(base64.b64decode(secret["DATABASE_URL"]).decode())
        require(url.hostname == "libraflow-postgres" and url.port == 5432 and
                url.path == "/" + db + "_db" and url.username == "libra_" + db and
                unquote(url.password).encode() == base64.b64decode(pg["LIBRA_" + db.upper() + "_DB_PASSWORD"]),
                "Application database reference mismatch")
        query = ("SELECT migration_name,checksum,finished_at IS NOT NULL,rolled_back_at IS NULL,"
                 "applied_steps_count FROM _prisma_migrations" if db == "users" else
                 "SELECT version_num FROM alembic_version")
        history = sql(backup, db, query)
        check_history(db, history)
        columns = sql(backup, db, """SELECT table_name,string_agg(column_name||':'||udt_name,' '
            ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema='public'
            AND table_name NOT IN ('_prisma_migrations','alembic_version') GROUP BY table_name""")
        require(dict(row.split("|", 1) for row in columns) == TABLES[db], "Schema mismatch")
        indexes = sql(backup, db, "SELECT indexname FROM pg_indexes WHERE schemaname='public'")
        require(sorted(indexes) == sorted(INDEXES[db].split()), "Index mismatch")
        result[db] = dict(version=history[0].split("|")[0], schema="matched", indexes=len(indexes),
                          connectivity="read-only", pending=0)
    return result


def queue_counts(backup):
    command = backup.db_command("rabbitmq", "env", "RABBITMQ_CTL_ERL_ARGS=+S 1:1 +A 1",
                                "rabbitmqctl", "-q", "list_queues", "messages",
                                "messages_unacknowledged", "--formatter=json")
    queues = json.loads(backup.run("Read queue depths", command))
    require(queues and all(q["messages"] == q["messages_unacknowledged"] == 0 for q in queues),
            "Broker contains messages. Protect queued data before delivery.")
    return len(queues)


def recovery(backup, directory):
    directory.mkdir(mode=0o700)
    prefix = ("env", "PGOPTIONS=-c default_transaction_read_only=on")
    roles = directory / "postgres-roles.sql"
    backup.dump(roles, backup.db_command("postgres", *prefix, "pg_dumpall", "-U", "postgres", "-w",
                                         "--roles-only", "--no-role-passwords", "--no-comments"))
    text = roles.read_text()
    require(all(f"CREATE ROLE libra_{db};" in text for db in TABLES) and
            not re.search(r"\bPASSWORD\s+'", text, re.I), "Unexpected role backup")
    for db in TABLES:
        path = directory / f"postgres-{db}_db.dump"
        backup.dump(path, backup.db_command("postgres", *prefix, "pg_dump", "-w", "-U", "postgres",
                                             "--format=custom", "--compress=1", "--lock-wait-timeout=5s",
                                             "--dbname", db + "_db"))
        with path.open("rb") as src:
            toc = backup.run("Archive contents", backup.db_command(
                "postgres", "pg_restore", "--list", input_archive=True), stdin=src)
        history = "_prisma_migrations" if db == "users" else "alembic_version"
        for table in [*TABLES[db], history]:
            require(f"TABLE DATA public {table} ".encode() in toc, "Incomplete backup")
        with path.open("rb") as src:
            backup.run("Decode complete PostgreSQL archive", backup.db_command(
                "postgres", "pg_restore", "--file=/dev/null", input_archive=True), stdin=src)
    backup.mongo(directory)
    backup.rabbitmq(directory)
    queues = queue_counts(backup)
    files = {}
    for path in sorted(directory.iterdir()):
        with path.open("rb") as f:
            os.fsync(f.fileno())
        require(path.stat().st_size > 0 and path.stat().st_mode & 0o077 == 0, "Invalid recovery file")
        files[path.name] = backup.digest(path)
    require(len(files) == 6, "Incomplete recovery set")
    atomic(directory / "checksums.json", canonical(files))
    sync_dir(directory.parent)
    for name, entry in json.loads((directory / "checksums.json").read_bytes()).items():
        require(backup.digest(directory / name) == entry, "Recovery copy changed")
    return dict(files=files, queues=queues, messages=0, checksums="verified",
                postgres="TOC and complete archive decode", mongo="archive magic, gzip CRC and length",
                rabbitmq="definitions only, no pending messages")
