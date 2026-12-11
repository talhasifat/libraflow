import json
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256

from .source import Export, ExportError, Manifest, parse_date


@dataclass(frozen=True)
class Run:
    export: Export
    run_id: int | None
    complete: bool


@contextmanager
def open_checkpoint(directory, first_date, destination):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "export.lock").open("a+b") as lock:
        try:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ExportError("Another exporter is using this checkpoint. Retry after it finishes.") from None

        with closing(sqlite3.connect(directory / "checkpoint.sqlite3", autocommit=False)) as db:
            yield Checkpoint(db, first_date, destination)


class Checkpoint:
    def __init__(self, db, first_date, destination):
        self.db = db
        self.db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS runs (
            day TEXT PRIMARY KEY, manifest TEXT NOT NULL, payload BLOB NOT NULL,
            run_id INTEGER, complete INTEGER NOT NULL DEFAULT 0
        )""")
        existing = dict(self.db.execute("SELECT key, value FROM settings"))
        if not existing:
            self.db.executemany("INSERT INTO settings VALUES (?, ?)", [
                ("first_date", first_date.isoformat()), ("next_date", first_date.isoformat()), ("destination", destination),
            ])
            self.db.commit()
        elif existing["first_date"] != first_date.isoformat() or existing["destination"] != destination:
            raise ExportError("Checkpoint first date or destination does not match this configuration.")

    @property
    def next_date(self):
        return parse_date(self.db.execute("SELECT value FROM settings WHERE key = 'next_date'").fetchone()[0])

    def get(self, day):
        row = self.db.execute("SELECT manifest, payload, run_id, complete FROM runs WHERE day = ?",
                              (day.isoformat(),)).fetchone()
        if row is None:
            return None
        manifest, payload, run_id, complete = row
        data = Manifest(**json.loads(manifest))
        if data.date != day.isoformat() or len(payload) != data.size or sha256(payload).hexdigest() != data.sha256:
            raise ExportError(f"The staged bytes for {day} failed checkpoint verification.")
        return Run(Export(data, payload), run_id, bool(complete))

    def stage(self, export):
        data = export.manifest
        self.db.execute("INSERT INTO runs(day, manifest, payload) VALUES (?, ?, ?)",
                        (data.date, json.dumps(data.as_dict()), export.payload))
        self.db.commit()

    def set_run_id(self, day, run_id):
        self.db.execute("UPDATE runs SET run_id = ? WHERE day = ?", (run_id, day.isoformat()))
        self.db.commit()

    def finish(self, day):
        if self.next_date != day:
            raise ExportError("The requested date is not the next checkpoint date.")
        result = self.db.execute("UPDATE runs SET complete = 1 WHERE day = ? AND run_id IS NOT NULL AND complete = 0",
                                 (day.isoformat(),))
        if result.rowcount != 1:
            raise ExportError("The checkpoint date has no submitted run to complete.")
        self.db.execute("UPDATE settings SET value = ? WHERE key = 'next_date'", ((day + timedelta(days=1)).isoformat(),))
        self.db.commit()

    def status(self):
        pending = self.get(self.next_date)
        return {
            "next_date": self.next_date.isoformat(),
            "complete_dates": self.db.execute("SELECT count(*) FROM runs WHERE complete = 1").fetchone()[0],
            "pending": None if pending is None else {**pending.export.manifest.as_dict(), "run_id": pending.run_id},
        }
