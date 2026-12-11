import argparse
import json
import logging
import os
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import httpx
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .checkpoint import open_checkpoint
from .credentials import aws_session
from .destinations import Databricks, RawBucket, databricks_http
from .source import DHAKA, ExportError, document, extract, last_closed_date, parse_date


HOLIDAYS = {date(2026, 12, 16), date(2026, 12, 25)}


def emit(event, **fields):
    print(json.dumps({"event": event, **fields}, sort_keys=True), flush=True)


def run_date(checkpoint, source, raw, databricks, day, timeout):
    if day > last_closed_date():
        raise ExportError("Only closed Asia/Dhaka dates can be exported.")
    run = checkpoint.get(day)
    if run and run.complete:
        emit("already_complete", **run.export.manifest.as_dict(), run_id=run.run_id)
        return
    if day != checkpoint.next_date:
        raise ExportError(f"{day} is outside the checkpoint sequence. Next date is {checkpoint.next_date}.")
    if run is None:
        checkpoint.stage(source(day))
        run = checkpoint.get(day)
    data = run.export.manifest
    emit("staged", **data.as_dict())

    raw.publish(run.export)
    emit("s3_verified", bucket=raw.bucket, key=document(data.date), sha256=data.sha256, records=data.records)
    databricks.publish(run.export)
    emit("databricks_verified", path=databricks.file_path(data.date), sha256=data.sha256, records=data.records)
    run_id = run.run_id
    if run_id is None:
        run_id = databricks.submit(run.export)
        checkpoint.set_run_id(day, run_id)
    emit("databricks_run", date=data.date, run_id=run_id)
    databricks.wait(run_id, run.export, timeout)
    checkpoint.finish(day)
    emit("complete", **data.as_dict(), run_id=run_id, next_date=checkpoint.next_date.isoformat())


def catch_up(checkpoint, source, raw, databricks, through, max_days, timeout):
    for _ in range(max_days):
        if checkpoint.next_date > through:
            break
        run_date(checkpoint, source, raw, databricks, checkpoint.next_date, timeout)
    emit("checkpoint", **checkpoint.status())


def configured(name):
    value = os.environ.get(name)
    if not value:
        raise ExportError(f"Set {name} for this operation.")
    return value


def main():
    parser = argparse.ArgumentParser(description="Export a closed Asia/Dhaka loan date.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("extract", "run", "verify"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--date", required=True, type=parse_date)
        if name == "extract":
            cmd.add_argument("--output", type=Path)
    batch = commands.add_parser("catch-up")
    batch.add_argument("--through", type=parse_date)
    batch.add_argument("--max-days", type=int, default=4, choices=range(1, 15))
    batch.add_argument("--scheduled", action="store_true")
    commands.add_parser("status")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    if args.command == "catch-up" and args.scheduled:
        today = datetime.now(DHAKA).date()
        if today.weekday() >= 5 or today in HOLIDAYS:
            emit("non_working_day", date=today.isoformat())
            return 0

    def source(day):
        return extract(configured("DATABASE_URL"), day)

    try:
        if args.command == "extract":
            result = source(args.date)
            if args.output:
                with args.output.open("xb") as file:
                    file.write(result.payload)
            emit("extracted", **result.manifest.as_dict())
            return 0
        first = parse_date(configured("EXPORT_FIRST_DATE"))
        bucket = configured("EXPORT_BUCKET")
        account = configured("EXPORT_ACCOUNT_ID")
        region = configured("AWS_REGION")
        job_id = int(configured("DATABRICKS_JOB_ID"))
        host = configured("DATABRICKS_HOST")
        volume = configured("DATABRICKS_VOLUME")
        task = configured("DATABRICKS_TASK_KEY")
        if not re.fullmatch(r"/Volumes/[\w-]+/[\w-]+/[\w-]+", volume) or job_id <= 0:
            raise ExportError("Use the assigned Unity Catalog volume root and Databricks job ID.")
        state_identity = json.dumps([account, region, bucket, host, volume, job_id, task], separators=(",", ":"))
        with open_checkpoint(Path(os.environ.get("EXPORT_STATE_DIR", "/state")), first, state_identity) as checkpoint:
            if args.command == "status":
                emit("checkpoint", **checkpoint.status())
                return 0
            through = (args.through or last_closed_date()) if args.command == "catch-up" else args.date
            if through > last_closed_date():
                raise ExportError("Only closed Asia/Dhaka dates can be processed.")
            if args.command == "catch-up" and checkpoint.next_date > through:
                emit("checkpoint", **checkpoint.status())
                return 0
            if args.command == "run" and through < checkpoint.next_date:
                run = checkpoint.get(through)
                if not run or not run.complete:
                    raise ExportError(f"{through} is outside the retained checkpoint dates.")
                emit("already_complete", **run.export.manifest.as_dict(), run_id=run.run_id)
                return 0
            if args.command == "run" and through > checkpoint.next_date:
                raise ExportError(f"{through} is ahead of checkpoint {checkpoint.next_date}. Use catch-up.")

            session = aws_session(region)
            aws_config = Config(connect_timeout=5, read_timeout=30, retries={"mode": "standard", "total_max_attempts": 3})
            token = session.client("ssm", config=aws_config).get_parameter(
                Name=configured("DATABRICKS_TOKEN_PARAMETER"), WithDecryption=True,
            )["Parameter"]
            if token["Type"] != "SecureString" or not token["Value"].strip():
                raise ExportError("The Databricks token parameter must be a nonempty SecureString.")
            raw = RawBucket(session.client("s3", config=aws_config), bucket, account)
            with databricks_http(host, token["Value"].strip()) as http:
                databricks = Databricks(http, volume, job_id, task)
                if args.command == "verify":
                    run = checkpoint.get(through)
                    if run is None:
                        raise ExportError(f"No staged export for {through}.")
                    emit("verified", **run.export.manifest.as_dict(), s3_sha256=raw.verify(run.export),
                         databricks_sha256=databricks.verify(run.export), s3_key=document(through),
                         databricks_path=databricks.file_path(through), complete=run.complete, run_id=run.run_id)
                elif args.command == "run":
                    run_date(checkpoint, source, raw, databricks, through, 240)
                else:
                    catch_up(checkpoint, source, raw, databricks, through, args.max_days, 240)
        return 0
    except ExportError as error:
        emit("failed", reason=str(error))
    except ClientError as error:
        emit("failed", reason=f"AWS {error.operation_name} returned {error.response['Error']['Code']}.")
    except (BotoCoreError, httpx.HTTPError, sqlite3.Error, OSError, ValueError, KeyError, TypeError) as error:
        # Transport and database exceptions may include credentials or private endpoints.
        emit("failed", reason=f"{type(error).__name__} while running {args.command}.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
