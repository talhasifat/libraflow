import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row


DHAKA = ZoneInfo("Asia/Dhaka")
MAX_BYTES = 8 * 1024 * 1024

SELECT_LOANS = """
    SELECT id::text AS loan_id, book_id, book_title, status,
           borrowed_at, due_at, returned_at, created_at, updated_at
    FROM public.loans
    WHERE updated_at >= %(start)s AND updated_at < %(end)s
    ORDER BY updated_at, id
"""

COUNT_EVENTS = """
    SELECT count(*) FILTER (WHERE borrowed_at >= %(start)s AND borrowed_at < %(end)s) AS borrows,
           count(*) FILTER (WHERE returned_at >= %(start)s AND returned_at < %(end)s) AS returns
    FROM public.loans
    WHERE (borrowed_at >= %(start)s AND borrowed_at < %(end)s)
       OR (returned_at >= %(start)s AND returned_at < %(end)s)
"""


class ExportError(Exception):
    """A message safe to emit in a job log."""


@dataclass(frozen=True)
class Manifest:
    date: str
    start_utc: str
    end_utc: str
    records: int
    borrows: int
    returns: int
    size: int
    sha256: str

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Export:
    manifest: Manifest
    payload: bytes


def document(day):
    return f"loans/date={day}/loans-daily.jsonl"


def window(day):
    following_day = day + timedelta(days=1)
    return tuple(datetime.combine(d, time.min, DHAKA).astimezone(UTC) for d in (day, following_day))


def last_closed_date():
    return datetime.now(DHAKA).date() - timedelta(days=1)


def parse_date(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("expected YYYY-MM-DD")
    return day


def timestamp(value):
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def extract(dsn, day):
    if day > last_closed_date():
        raise ExportError("Only closed Asia/Dhaka dates can be extracted.")
    start, end = window(day)
    params = {"start": start, "end": end}
    payload = bytearray()
    count = 0
    try:
        with psycopg.connect(
            dsn, row_factory=dict_row, connect_timeout=5,
            options="-c statement_timeout=30000 -c lock_timeout=3000 -c idle_in_transaction_session_timeout=60000",
        ) as db:
            db.read_only = True
            db.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            totals = db.execute(COUNT_EVENTS, params).fetchone()
            with db.cursor(name="libraflow_loan_export") as rows:
                rows.itersize = 128
                rows.execute(SELECT_LOANS, params)
                for row in rows:
                    line = json.dumps({
                        key: timestamp(value) if isinstance(value, datetime) else value
                        for key, value in row.items()
                    }, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    if len(payload) + len(line) + 1 > MAX_BYTES:
                        raise ExportError(f"{day} exceeds the {MAX_BYTES} byte daily export limit.")
                    payload.extend(line)
                    payload.append(10)
                    count += 1
    except psycopg.Error as error:
        raise ExportError(f"PostgreSQL extraction failed for {day} ({error.sqlstate or type(error).__name__}).") from None

    data = bytes(payload)
    return Export(Manifest(day.isoformat(), timestamp(start), timestamp(end), count, totals["borrows"],
                           totals["returns"], len(data), sha256(data).hexdigest()), data)
