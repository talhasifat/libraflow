"""Apply the generated dashboard within the existing local Grafana instance."""
import base64
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


runtime = Path(".runtime")
password = (runtime / "grafana-admin-password").read_text(encoding="utf-8").strip()
authorization = "Basic " + base64.b64encode(f"admin:{password}".encode()).decode()
origin = f"http://127.0.0.1:{int(os.environ.get('GRAFANA_PORT', '3000'))}"


def request(path, method="GET", body=None, optional=False):
    data = None if body is None else json.dumps(body).encode()
    req = Request(origin + path, data=data, method=method, headers={
        "Authorization": authorization, "Content-Type": "application/json",
    })
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        if optional and error.code == 404:
            return None
        raise SystemExit(f"Grafana {method} {path} returned HTTP {error.code}") from error


def publish():
    dashboard = json.loads((runtime / "libraflow-dashboard.json").read_text(encoding="utf-8"))
    metadata = dashboard["metadata"]
    collection = f"/apis/{dashboard['apiVersion']}/namespaces/default/dashboards"
    path = f"{collection}/{metadata['name']}"
    current = request(path, optional=True)
    if current:
        if current.get("spec") == dashboard["spec"]:
            return
        metadata["resourceVersion"] = current["metadata"]["resourceVersion"]
        folder_uid = current["metadata"].get("annotations", {}).get("grafana.app/folder")
        if folder_uid:
            metadata["annotations"] = {"grafana.app/folder": folder_uid}
        request(path, "PUT", dashboard)
    else:
        folders = request("/api/search?type=dash-folder&query=LibraFlow")
        folder = next((item for item in folders if item["title"] == "LibraFlow"), None)
        if folder is None:
            folder = request("/api/folders", "POST", {"title": "LibraFlow"})
        metadata["annotations"] = {"grafana.app/folder": folder["uid"]}
        request(collection, "POST", dashboard)


legacy = runtime / "dashboard/libraflow.json"
reload_dashboards = "/api/admin/provisioning/dashboards/reload"
if legacy.is_file():
    backup = runtime / "libraflow-classic.json"
    request(reload_dashboards, "POST")
    legacy.replace(backup)
    try:
        request(reload_dashboards, "POST")
        publish()
    except BaseException:
        backup.replace(legacy)
        request(reload_dashboards, "POST")
        raise
else:
    publish()
