"""Fixed private routes to readiness, host metrics and DEV application metrics."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address, ip_network
import json
from pathlib import Path
import sys

APPLICATIONS = ("frontend", "user-service", "book-service", "loan-service", "notification-service")
MAX_BODY = 1024 * 1024


def configure(document):
    mode = document["mode"]
    subnet = ip_network("10.43.0.0/16")
    if mode == "prod":
        if document["listen"] != "127.0.0.1" or document["allow"] != "127.0.0.1/32":
            raise ValueError("PROD must use loopback")
    elif mode != "dev" or not ip_address(document["listen"]).is_private or not ip_network(document["allow"]).is_private:
        raise ValueError("DEV must use private networking")
    routes = {}
    for name, port in zip(APPLICATIONS, (8080, 3001, 3002, 3003, 3004)):
        service = document["services"][name]
        if ip_address(service[0]) not in subnet or service[1] != port:
            raise ValueError(f"Unexpected ClusterIP or port for {name}")
        routes[f"/health/{name}"] = (*service, "/" if name == "frontend" else "/health/ready", name)
        if name != "frontend" and mode == "dev":
            routes[f"/metrics/{name}"] = (*service, "/metrics", "")
    routes["/metrics/node"] = ("127.0.0.1", 9100, "/metrics", "")
    return routes


def probe(route):
    address, port, path, name = route
    c = http.client.HTTPConnection(address, port, timeout=3)
    try:
        c.request("GET", path, headers={"Accept-Encoding": "identity"})
        r = c.getresponse()
        body = r.read(MAX_BODY + 1)
        if r.status != 200 or len(body) > MAX_BODY:
            raise ValueError("Unhealthy upstream")
        if not name:
            return r.getheader("Content-Type", "text/plain"), body
        if name == "frontend":
            if b"<title>LibraFlow" not in body or b"<script" not in body:
                raise ValueError("Unexpected Frontend response")
        else:
            info = json.loads(body)
            if info.get("service") != name or info.get("status") != "ready":
                raise ValueError("Unexpected service readiness response")
        return "text/plain", b"libraflow-ready\n"
    finally:
        c.close()


def handler(routes, allowed):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if ip_address(self.client_address[0]) not in allowed:
                self.send_error(403)
                return
            if self.path not in routes:
                self.send_error(404)
                return
            try:
                media, body = probe(routes[self.path])
            except (OSError, ValueError, AttributeError, http.client.HTTPException):
                self.send_error(503)
                return
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, code="-", size="-"):
            if str(code) != "200":
                super().log_request(code, size)

    return Handler


if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_bytes())
    ThreadingHTTPServer((cfg["listen"], 19106), handler(configure(cfg), ip_network(cfg["allow"]))).serve_forever()
