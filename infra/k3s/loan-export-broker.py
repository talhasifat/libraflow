#!/usr/bin/env python3
"""Serve short-lived exporter role sessions to authenticated exporter pods only."""

import argparse
import ipaddress
import json
import re
import ssl
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener


AUDIENCE = "libraflow-loan-export-credentials"
SUBJECT = "system:serviceaccount:libraflow-prod:libraflow-loan-export"
SESSION_NAME = "libraflow-loan-export-node"
ROLE = "arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-loan-export"
ROLE_SESSION = f"arn:aws:sts::072262450408:assumed-role/{ROLE.split('/')[-1]}/{SESSION_NAME}"


def token_authorized(review):
    status = review.get("status", {})
    user = status.get("user", {})
    extra = user.get("extra", {})
    names = extra.get("authentication.kubernetes.io/pod-name", [])
    uids = extra.get("authentication.kubernetes.io/pod-uid", [])
    return (status.get("authenticated") is True and status.get("audiences") == [AUDIENCE]
            and user.get("username") == SUBJECT and len(names) == 1
            and names[0].startswith("libraflow-loan-export-") and len(uids) == 1 and bool(uids[0]))


class Broker:
    def __init__(self, directory, aws_cli):
        self.aws_cli = aws_cli
        api = ssl.create_default_context(cafile=directory / "kube-ca.crt")
        api.load_cert_chain(directory / "reviewer.crt", directory / "reviewer.key")
        self.kube = build_opener(ProxyHandler({}), HTTPSHandler(context=api))
        self.cached = None

    def authorize(self, token):
        request = Request(
            "https://127.0.0.1:6443/apis/authentication.k8s.io/v1/tokenreviews",
            data=json.dumps({"apiVersion": "authentication.k8s.io/v1", "kind": "TokenReview",
                             "spec": {"token": token, "audiences": [AUDIENCE]}}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.kube.open(request, timeout=5) as response:
            return token_authorized(json.load(response))

    def session(self):
        now = datetime.now(timezone.utc)
        if self.cached and datetime.fromisoformat(self.cached["Expiration"]) > now + timedelta(minutes=20):
            return self.cached
        result = subprocess.run([
            self.aws_cli, "sts", "assume-role", "--role-arn", ROLE, "--role-session-name", SESSION_NAME,
            "--duration-seconds", "1800", "--no-cli-pager", "--output", "json",
        ], env={
            "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent",
            "AWS_REGION": "us-east-2", "AWS_DEFAULT_REGION": "us-east-2", "AWS_STS_REGIONAL_ENDPOINTS": "regional",
            "AWS_CONFIG_FILE": "/dev/null", "AWS_SHARED_CREDENTIALS_FILE": "/dev/null",
            "AWS_EC2_METADATA_V1_DISABLED": "true", "AWS_MAX_ATTEMPTS": "2",
        }, capture_output=True, check=True, timeout=18)
        response = json.loads(result.stdout)
        if response["AssumedRoleUser"]["Arn"] != ROLE_SESSION:
            raise ValueError("Unexpected STS session")
        credentials = response["Credentials"]
        fields = ("AccessKeyId", "SecretAccessKey", "SessionToken", "Expiration")
        self.cached = {field: credentials[field] for field in fields}
        return self.cached


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # No access logging of token headers, request paths or responses.
        pass

    def reply(self, status, body=b""):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.path != "/credentials":
            self.reply(404)
            return
        header = self.headers.get("Authorization", "")
        token = header.removeprefix("Bearer ")
        if not header.startswith("Bearer ") or len(token) > 8192 or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token, re.ASCII):
            self.reply(401)
            return
        try:
            if not self.server.broker.authorize(token):
                self.reply(403)
                return
            body = json.dumps(self.server.broker.session(), separators=(",", ":")).encode()
        except (URLError, OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError, AttributeError) as error:
            print(f"Credential request failed ({type(error).__name__}).", file=sys.stderr, flush=True)
            self.reply(503)
            return
        self.reply(200, body)


class BrokerServer(HTTPServer):
    def __init__(self, listen, broker, tls):
        self.broker = broker
        self.tls = tls
        super().__init__(listen, Handler)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        try:
            return self.tls.wrap_socket(connection, server_side=True), address
        except OSError:
            connection.close()
            raise

    def handle_error(self, *_):
        print("Credential broker connection failed.", file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--aws-cli", required=True)
    args = parser.parse_args()
    address = ipaddress.ip_address(args.listen)
    if address not in ipaddress.ip_network("10.60.1.0/24"):
        parser.error("Bind to the PROD node's private subnet only.")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(args.directory / "server.crt", args.directory / "server.key")
    with BrokerServer((str(address), 9443), Broker(args.directory, args.aws_cli), tls) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
