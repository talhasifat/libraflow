import json
import runpy
import ssl
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from loan_export.credentials import HostBrokerProvider, aws_session
from loan_export.source import ExportError


HOST = runpy.run_path(str(Path(__file__).resolve().parents[3] / "infra/k3s/loan-export-broker.py"))


def fixture_credentials(key):
    return {"AccessKeyId": key, "SecretAccessKey": "fake", "SessionToken": "fixture",
            "Expiration": (datetime.now(UTC) + timedelta(minutes=30)).isoformat()}


def test_exact_pod_bound_token_review():
    user = {"username": HOST["SUBJECT"], "extra": {
        "authentication.kubernetes.io/pod-name": ["libraflow-loan-export-fixture"],
        "authentication.kubernetes.io/pod-uid": ["local-uid"],
    }}
    status = {"authenticated": True, "audiences": [HOST["AUDIENCE"]], "user": user}
    assert HOST["token_authorized"]({"status": status})
    for change in ({"authenticated": False}, {"audiences": ["sts.amazonaws.com"]},
                   {"user": {**user, "username": "system:serviceaccount:other:libraflow-loan-export"}},
                   {"user": {**user, "extra": {}}}):
        assert not HOST["token_authorized"]({"status": {**status, **change}})


def test_host_role_is_renewed_without_inheriting_ambient_keys(monkeypatch):
    broker = object.__new__(HOST["Broker"])
    broker.aws_cli = "/usr/local/bin/aws"
    broker.cached = None
    calls = []

    def assume(command, **options):
        calls.append(command)
        assert command[command.index("--role-arn") + 1] == HOST["ROLE"]
        assert command[command.index("--duration-seconds") + 1] == "1800"
        assert options["env"]["AWS_EC2_METADATA_V1_DISABLED"] == "true"
        assert "AWS_ACCESS_KEY_ID" not in options["env"] and options["capture_output"]
        return SimpleNamespace(stdout=json.dumps({"AssumedRoleUser": {"Arn": HOST["ROLE_SESSION"]},
                                                 "Credentials": fixture_credentials(f"fixture-{len(calls)}")}))

    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "ambient-fixture")
    monkeypatch.setattr(HOST["subprocess"], "run", assume)
    assert broker.session()["AccessKeyId"] == broker.session()["AccessKeyId"] == "fixture-1"
    broker.cached["Expiration"] = (datetime.now(UTC) + timedelta(minutes=19)).isoformat()
    assert broker.session()["AccessKeyId"] == "fixture-2"
    assert len(calls) == 2


@pytest.fixture
def broker_tls(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fixture")])
    now = datetime.now(UTC)
    certificate = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
                   .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=1))
                   .not_valid_after(now + timedelta(days=1))
                   .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]), False)
                   .sign(key, hashes.SHA256()))
    cert_file = tmp_path / "public.pem"
    key_file = tmp_path / "fixture-only.key"
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert_file, key_file)
    accepted = {"first.token.fixture": "initial-session", "second.token.fixture": "refreshed-session"}
    reviewed = []

    def authorize(token):
        reviewed.append(token)
        return token in accepted

    fake = SimpleNamespace(authorize=authorize, session=lambda: fixture_credentials(accepted[reviewed[-1]]))
    with HOST["BrokerServer"](("127.0.0.1", 0), fake, tls) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"https://127.0.0.1:{server.server_port}/credentials", cert_file, reviewed
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_sdk_renews_session_using_rotated_token(broker_tls, tmp_path, monkeypatch):
    endpoint, ca, reviewed = broker_tls
    token = tmp_path / "token"
    token.write_text("first.token.fixture", encoding="ascii")
    for key, value in {
        "EXPORT_CREDENTIAL_BROKER_URL": endpoint, "EXPORT_CREDENTIAL_CA_FILE": str(ca),
        "EXPORT_CREDENTIAL_TOKEN_FILE": str(token), "AWS_ACCESS_KEY_ID": "ambient-fixture",
        "AWS_SECRET_ACCESS_KEY": "ambient-fixture", "AWS_EC2_METADATA_DISABLED": "true",
    }.items():
        monkeypatch.setenv(key, value)
    credentials = aws_session("us-east-2").get_credentials()
    assert credentials.method == HostBrokerProvider.METHOD
    assert credentials.get_frozen_credentials().access_key == "initial-session"
    token.write_text("second.token.fixture", encoding="ascii")
    credentials._expiry_time = datetime.now(UTC) + timedelta(seconds=10)
    assert credentials.get_frozen_credentials().access_key == "refreshed-session"
    assert reviewed == ["first.token.fixture", "second.token.fixture"]


def test_broker_refuses_untrusted_tls_and_invalid_token(broker_tls, tmp_path):
    endpoint, ca, reviewed = broker_tls
    token_file = tmp_path / "token"
    token_file.write_text("invalid.token.fixture", encoding="ascii")
    with pytest.raises(ExportError, match="Could not refresh"):
        HostBrokerProvider(endpoint, token_file, None).refresh()
    assert reviewed == []
    with pytest.raises(ExportError, match="Could not refresh"):
        HostBrokerProvider(endpoint, token_file, str(ca)).refresh()
    assert reviewed == ["invalid.token.fixture"]
