"""Load renewable loan-export role sessions from the trusted host broker."""

import os
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import boto3
import botocore.session
import httpx
from botocore.credentials import CredentialProvider, DeferredRefreshableCredentials

from .source import ExportError


class HostBrokerProvider(CredentialProvider):
    METHOD = "libraflow-host-broker"

    def __init__(self, endpoint, token_file, ca_file):
        self.endpoint = endpoint
        self.token_file = Path(token_file)
        self.ca_file = ca_file
        url = urlsplit(endpoint)
        if (url.scheme != "https" or not url.hostname or url.path != "/credentials"
                or url.username is not None or url.query or url.fragment):
            raise ExportError("Use the approved HTTPS host credential broker endpoint.")

    def load(self):
        return DeferredRefreshableCredentials(refresh_using=self.refresh, method=self.METHOD)

    def refresh(self):
        try:
            ca = ssl.create_default_context(cafile=self.ca_file)
            token = self.token_file.read_text(encoding="ascii").strip()
            # The kubelet rotates this token. Read the projection on every refresh.
            with httpx.Client(verify=ca, timeout=30, trust_env=False, follow_redirects=False) as client:
                response = client.get(self.endpoint, headers={"Authorization": f"Bearer {token}"})
                response.raise_for_status()
                payload = response.json()
            fields = ("AccessKeyId", "SecretAccessKey", "SessionToken", "Expiration")
            if any(not isinstance(payload.get(field), str) or not payload[field] for field in fields):
                raise ValueError("Invalid lease")
            expiry = datetime.fromisoformat(payload["Expiration"])
            if expiry.tzinfo is None or expiry <= datetime.now(UTC) + timedelta(seconds=30):
                raise ValueError("Expired lease")
            return {"access_key": payload["AccessKeyId"], "secret_key": payload["SecretAccessKey"],
                    "token": payload["SessionToken"], "expiry_time": payload["Expiration"]}
        except (httpx.HTTPError, OSError, ValueError, TypeError, AttributeError, KeyError):
            # Do not propagate exceptions that could include authorization or response data.
            raise ExportError("Could not refresh the scoped exporter AWS session.") from None


def aws_session(region):
    endpoint = os.environ.get("EXPORT_CREDENTIAL_BROKER_URL")
    if not endpoint:
        return boto3.Session(region_name=region)
    token_file = os.environ.get("EXPORT_CREDENTIAL_TOKEN_FILE")
    ca_file = os.environ.get("EXPORT_CREDENTIAL_CA_FILE")
    if not token_file or not ca_file:
        raise ExportError("Configure the broker service-account token and pinned TLS certificate.")
    session = botocore.session.Session()
    session.get_component("credential_provider").insert_before("env", HostBrokerProvider(endpoint, token_file, ca_file))
    return boto3.Session(botocore_session=session, region_name=region)
