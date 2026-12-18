"""Private Grafana webhook inbox and failure canary."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/canary":
            self.send_error(404)
            return
        failed = Path("/run/canary/down").exists()
        self.send_response(503 if failed else 200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"libraflow-unavailable\n" if failed else b"libraflow-ready\n")

    def do_POST(self):
        if self.path != "/grafana":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ValueError("Invalid payload size")
            data = json.loads(self.rfile.read(length))
            alerts = [
                {key: alert.get("labels", {}).get(key) for key in ("alertname", "environment", "service")}
                for alert in data["alerts"]
            ]
            if data["status"] not in ("firing", "resolved") or not alerts:
                raise ValueError("Invalid event")
        except (ValueError, TypeError, KeyError):
            self.send_error(400)
            return
        row = json.dumps(dict(receivedAt=datetime.now(timezone.utc).isoformat(), status=data["status"], alerts=alerts))
        with Path("/data/alerts.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(row + "\n")
        print(row, flush=True)
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    ThreadingHTTPServer(("", 9080), Handler).serve_forever()
