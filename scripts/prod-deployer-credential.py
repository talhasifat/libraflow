"""Produce a public CSR or assemble the signed, protected LibraFlow kubeconfig."""

import base64
import json
import os
import ssl
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


IDENTITIES = {
    "application": ("libraflow-prod-deployer-bjit", "libraflow-prod-private"),
    "exporter": ("libraflow-prod-loan-exporter-bjit", "libraflow-prod-exporter"),
}
NAMESPACE = "libraflow-prod"
LIFETIME_SECONDS = 4 * 60 * 60


def encode(data):
    return base64.b64encode(data).decode("ascii")


def subject(user):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, user)])


def request(user, key_path):
    key = ec.generate_private_key(ec.SECP256R1())
    csr = x509.CertificateSigningRequestBuilder().subject_name(subject(user)).sign(key, hashes.SHA256())
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ))
    print(json.dumps({
        "kind": "CertificateSigningRequest",
        "apiVersion": "certificates.k8s.io/v1",
        "metadata": {"name": f"{user}-{uuid4().hex[:12]}"},
        "spec": {
            "request": encode(csr.public_bytes(serialization.Encoding.PEM)),
            "signerName": "kubernetes.io/kube-apiserver-client",
            "usages": ["digital signature", "client auth"],
            "expirationSeconds": LIFETIME_SECONDS,
        },
    }, separators=(",", ":")))


def complete(user, context, key_path, bundle_path, staging, destination):
    bundle = json.loads(bundle_path.read_text(encoding="utf-8-sig"))
    trust = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    trust.load_verify_locations(cadata=base64.b64decode(bundle["ca"], validate=True).decode("ascii"))
    cert = x509.load_pem_x509_certificates(base64.b64decode(bundle["certificate"], validate=True))[0]
    key_bytes = key_path.read_bytes()
    key = serialization.load_pem_private_key(key_bytes, password=None)
    now = datetime.now(UTC)
    if (
        not trust.cert_store_stats()["x509_ca"]
        or cert.subject != subject(user)
        or cert.public_key() != key.public_key()
        or not cert.not_valid_before_utc <= now < cert.not_valid_after_utc
        or cert.not_valid_after_utc > now + timedelta(seconds=LIFETIME_SECONDS + 120)
        or ExtendedKeyUsageOID.CLIENT_AUTH not in cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    ):
        raise ValueError("Unexpected certificate or CA")

    config = {
        "kind": "Config",
        "apiVersion": "v1",
        "clusters": [{"name": NAMESPACE, "cluster": {
            "server": "https://127.0.0.1:16443",
            "tls-server-name": "127.0.0.1",
            "certificate-authority-data": bundle["ca"],
        }}],
        "users": [{"name": user, "user": {
            "client-certificate-data": bundle["certificate"],
            "client-key-data": encode(key_bytes),
        }}],
        "contexts": [{"name": context, "context": {
            "cluster": NAMESPACE, "user": user, "namespace": NAMESPACE,
        }}],
        "current-context": context,
    }
    staging.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    os.replace(staging, destination)
    print(f"Kubeconfig {destination}")
    print(f"Context {context}")
    print(f"Certificate expires {cert.not_valid_after_utc.isoformat()}")


if __name__ == "__main__":
    try:
        action, access, *paths = sys.argv[1:]
        user, context = IDENTITIES[access.lower()]
        if action == "request":
            request(user, Path(paths[0]))
        elif action == "complete":
            complete(user, context, *(Path(path) for path in paths))
        else:
            raise ValueError("Unknown deployment credential action")
    except Exception:
        sys.exit("Could not process the deployment credential. Check the public certificate, CA and local key.")
