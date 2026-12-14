"""Validate the native controller after bootstrap (run as root on operational DEV)."""
import base64
import http.cookiejar
import json
import socket
import sys
import urllib.parse
import urllib.request
from pathlib import Path


def main():
    if socket.gethostname() != "libraflow-dev":
        sys.exit("Expected operational DEV hostname")
    base = "http://192.168.56.57:8080"
    password = Path("/etc/libraflow/jenkins-secrets/CI_ADMIN_PASSWORD").read_text().strip()
    basic = base64.b64encode(("libraflow-ci-admin:" + password).encode()).decode()
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    headers = {"Authorization": "Basic " + basic}
    def request(path, data=None):
        req = urllib.request.Request(base + path, data=data, headers=headers)
        with client.open(req, timeout=40) as response:
            return response.read()
    info = json.loads(request("/api/json?tree=useSecurity,numExecutors"))
    assert info["useSecurity"] and info["numExecutors"] == 1
    crumb = json.loads(request("/crumbIssuer/api/json"))
    headers[crumb["crumbRequestField"]] = crumb["crumb"]
    job = json.loads(request("/job/libraflow-main-ci/api/json?tree=name,buildable"))
    print("Native Jenkins authenticated; CSRF enabled; one executor;", job)
    source = Path(sys.argv[1]).read_text()
    body = urllib.parse.urlencode({"jenkinsfile":source}).encode()
    result = request("/pipeline-model-converter/validate", body).decode()
    if "Jenkinsfile successfully validated." not in result:
        sys.exit(result[:1800])
    print(result.strip())


if __name__ == "__main__":
    main()
