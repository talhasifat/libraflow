"""Create and verify LibraFlow's initial PROD application credentials in SSM."""

import argparse
import json
import logging
import re
import secrets
import sys
import time
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


ACCOUNT = "072262450408"
REGION = "us-east-2"
PREFIX = "/trainee-30260/libraflow/prod/kubernetes/libraflow-"
DESCRIPTION = "LibraFlow PROD Kubernetes credentials initialized from repository code"
KEY_ID = "alias/aws/ssm"
SHARED_TAGS = Path(__file__).resolve().parents[1] / "infra/terraform/aws/project-tags.json"

POSTGRES = "postgres-secret"
MONGODB = "mongodb-secret"
RABBITMQ = "rabbitmq-secret"
USER = "user-service-secret"
JWT = "jwt-public"
BOOK = "book-service-secret"
LOAN = "loan-service-secret"
NOTIFICATION = "notification-service-secret"
ROLES = (POSTGRES, MONGODB, RABBITMQ, USER, JWT, BOOK, LOAN, NOTIFICATION)
PATHS = [PREFIX + role for role in ROLES]


class InitializationError(Exception):
    """An error safe to report without printing credentials."""


def make_values(existing):
    # Write the store credentials first, then the signing key and shared token.
    # On retry those records supply all inputs needed by downstream services.
    postgres = {
        key: existing[POSTGRES][key] if POSTGRES in existing else secrets.token_hex(24)
        for key in ("POSTGRES_PASSWORD", "LIBRA_USERS_DB_PASSWORD", "LIBRA_LOANS_DB_PASSWORD")
    }
    mongo = {
        key: existing[MONGODB][key] if MONGODB in existing else secrets.token_hex(24)
        for key in (
            "MONGO_INITDB_ROOT_PASSWORD",
            "LIBRA_BOOKS_DB_PASSWORD",
            "LIBRA_NOTIFICATIONS_DB_PASSWORD",
        )
    }
    rabbit = (
        existing[RABBITMQ]["RABBITMQ_DEFAULT_PASS"] if RABBITMQ in existing else secrets.token_hex(24)
    )
    if USER in existing:
        private_pem = existing[USER]["private.pem"]
        private_key = serialization.load_pem_private_key(private_pem.encode("ascii"), password=None)
        internal = existing[USER]["INTERNAL_SERVICE_TOKEN"]
    else:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_pem = private_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode("ascii")
        internal = secrets.token_hex(32)

    if not isinstance(private_key, rsa.RSAPrivateKey) or private_key.key_size < 2048:
        raise InitializationError("The JWT signing key is not a supported RSA key.")
    passwords = [*postgres.values(), *mongo.values(), rabbit]
    if not all(re.fullmatch(r"[0-9a-f]{48}", value) for value in passwords):
        raise InitializationError("An existing store credential does not match the initializer format.")
    if len(set(passwords)) != len(passwords) or not re.fullmatch(r"[0-9a-f]{64}", internal):
        raise InitializationError("The stored passwords or internal token failed validation.")

    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("ascii")
    users = postgres["LIBRA_USERS_DB_PASSWORD"]
    loans = postgres["LIBRA_LOANS_DB_PASSWORD"]
    books = mongo["LIBRA_BOOKS_DB_PASSWORD"]
    notifications = mongo["LIBRA_NOTIFICATIONS_DB_PASSWORD"]
    broker = f"amqp://libraflow:{rabbit}@libraflow-rabbitmq:5672/%2F"
    return {
        POSTGRES: postgres,
        MONGODB: mongo,
        RABBITMQ: {"RABBITMQ_DEFAULT_PASS": rabbit},
        USER: {
            "DATABASE_URL": f"postgresql://libra_users:{users}@libraflow-postgres:5432/users_db"
            "?connection_limit=5&connect_timeout=3&pool_timeout=3",
            "INTERNAL_SERVICE_TOKEN": internal,
            "private.pem": private_pem,
        },
        JWT: {"public.pem": public_pem},
        BOOK: {
            "MONGODB_URI": f"mongodb://libra_books:{books}@libraflow-mongodb:27017/books_db?authSource=books_db",
            "INTERNAL_SERVICE_TOKEN": internal,
        },
        LOAN: {
            "DATABASE_URL": f"postgresql+psycopg://libra_loans:{loans}@libraflow-postgres:5432/loans_db",
            "RABBITMQ_URL": broker,
            "INTERNAL_SERVICE_TOKEN": internal,
        },
        NOTIFICATION: {
            "MONGODB_URI": f"mongodb://libra_notifications:{notifications}@libraflow-mongodb:27017/"
            "notifications_db?authSource=notifications_db",
            "RABBITMQ_URL": broker,
        },
    }


def read_metadata(ssm):
    pages = ssm.get_paginator("describe_parameters").paginate(
        ParameterFilters=[{"Key": "Name", "Option": "BeginsWith", "Values": [PREFIX.removesuffix("libraflow-")]}]
    )
    return {item["Name"]: item for page in pages for item in page["Parameters"]}


def expected_tags(shared_tags, role):
    return {**shared_tags, "Name": f"trainee-30260-libraflow-ssm-{role}"}


def read_values(ssm, metadata, shared_tags):
    if not metadata:
        return {}

    existing_paths = PATHS[:len(metadata)]
    if set(metadata) != set(existing_paths):
        raise InitializationError("The PROD path contains unexpected parameters or an incomplete write sequence.")

    for path in existing_paths:
        item = metadata[path]
        if (
            item["Type"] != "SecureString" or item["Version"] != 1 or item["Tier"] != "Standard"
            or item.get("KeyId") != KEY_ID or item.get("Description") != DESCRIPTION
        ):
            raise InitializationError(f"Unexpected parameter metadata for {path}.")
        tags = ssm.list_tags_for_resource(ResourceType="Parameter", ResourceId=path)["TagList"]
        actual = {tag["Key"]: tag["Value"] for tag in tags}
        if expected_tags(shared_tags, path.removeprefix(PREFIX)).items() - actual.items():
            raise InitializationError(f"Required tags could not be verified for {path}.")

    parameters = ssm.get_parameters(Names=existing_paths, WithDecryption=True)["Parameters"]
    if {item["Name"] for item in parameters} != set(existing_paths):
        raise InitializationError("One or more expected SecureStrings could not be read.")
    values = {}
    for item in parameters:
        if item["Type"] != "SecureString" or item["Version"] != 1:
            raise InitializationError(f"An unexpected type or version was returned for {item['Name']}.")
        values[item["Name"].removeprefix(PREFIX)] = json.loads(item["Value"])
    return values


def initialize(ssm, shared_tags, verify_only):
    metadata = read_metadata(ssm)
    existing = read_values(ssm, metadata, shared_tags)
    if verify_only and set(metadata) != set(PATHS):
        raise InitializationError(f"The PROD path contains {len(metadata)} of 8 expected parameters.")
    values = make_values(existing)
    if any(values[role] != value for role, value in existing.items()):
        raise InitializationError("Stored JSON keys, connection URLs, token or JWT key pair differ from the expected set.")

    created = 0
    payloads = {role: json.dumps(values[role], separators=(",", ":")) for role in ROLES}
    if any(len(payload.encode("utf-8")) > 4096 for payload in payloads.values()):
        raise InitializationError("A payload exceeds the Standard SecureString size limit.")

    for role in ROLES:
        if role in existing:
            continue
        path = PREFIX + role
        result = ssm.put_parameter(
            Name=path, Description=DESCRIPTION, Value=payloads[role], Type="SecureString",
            Tier="Standard", KeyId=KEY_ID, Overwrite=False,
            Tags=[{"Key": key, "Value": value} for key, value in expected_tags(shared_tags, role).items()],
        )
        if result["Version"] != 1 or result["Tier"] != "Standard":
            raise InitializationError(f"Unexpected creation metadata for {path}.")
        created += 1
        print(f"Created {path} (SecureString, version 1)", flush=True)

    if created:
        for delay in (0, 1, 2, 4, 8):
            time.sleep(delay)
            try:
                verified_metadata = read_metadata(ssm)
                if set(verified_metadata) == set(PATHS):
                    verified = read_values(ssm, verified_metadata, shared_tags)
                    break
            except InitializationError:
                if delay == 8:
                    raise
        else:
            raise InitializationError("All eight parameters were not visible in metadata after the write.")
    else:
        verified = existing

    if verified != values:
        raise InitializationError("Decrypted verification did not match the intended values.")
    print(f"Created {created}, preserved {len(existing)}, verified {len(verified)} SecureStrings.")
    print("Verified Standard tier, version 1, KMS key alias, all five BJIT tags and credential consistency.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="libraflow")
    parser.add_argument("--verify-only", action="store_true", help="Verify the eight stored parameters without writes.")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        session = boto3.Session(profile_name=args.profile, region_name=REGION)
        config = Config(ignore_configured_endpoint_urls=True)
        caller = session.client("sts", config=config, verify=True).get_caller_identity()
        if caller["Account"] != ACCOUNT:
            raise InitializationError("Use the authorized LibraFlow production AWS account.")
        shared_tags = json.loads(SHARED_TAGS.read_text(encoding="utf-8"))
        initialize(session.client("ssm", config=config, verify=True), shared_tags, args.verify_only)
    except InitializationError as error:
        print(error, file=sys.stderr)
        return 1
    except ClientError as error:
        # AWS error messages and SDK tracebacks may contain request data.
        code = error.response["Error"]["Code"]
        request_id = error.response["ResponseMetadata"].get("RequestId", "unavailable")
        print(f"AWS {error.operation_name} failed with {code} (request ID {request_id}).", file=sys.stderr)
        return 1
    except Exception:
        print("Credential initialization could not complete. Check the AWS profile and stored parameter metadata.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
