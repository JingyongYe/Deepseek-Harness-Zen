#!/usr/bin/env python3
"""Host HTTP Reverse Proxy for OSWorld-V2 Self-Hosted Websites on Port 3001.

Dynamically discovers live container IPs on the `osworld_web` Docker bridge from
`/var/lib/osworld-web-docker/docker.sock` (with fallback to `/tmp/agenticos-osworld-web-docker/docker.sock`)
and routes `<app>.osworld.test:3000` (forwarded by `web_tcp_gateway.py` on port 3000
to `127.0.0.1:3001`) to each upstream frontend / backend service.
"""
from __future__ import annotations

import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
import sys
import threading
import time


DOCKER_SOCK_CANDIDATES = (
    "/var/lib/osworld-web-docker/docker.sock",
    "/tmp/agenticos-osworld-web-docker/docker.sock",
)

# Service mapping: app subdomain -> (default_service_suffix, default_port, optional_api_service_suffix, optional_api_port)
APP_SPECS: dict[str, tuple[str, int, str | None, int | None]] = {
    "awsconsole": ("awsconsole", 3000, None, None),
    "budgetwise": ("budgetwise_web_frontend", 80, "budgetwise_web_backend", 8000),
    "calendar": ("calendar_web", 3000, None, None),
    "careerlink": ("careerlink_web", 3000, None, None),
    "cloudcrm": ("cloudcrm_web_frontend", 80, "cloudcrm_web_backend", 8000),
    "dinogame": ("dinogame_web", 3000, None, None),
    "eventix": ("eventix_web_frontend", 80, "eventix_web_backend", 8000),
    "expenseflow": ("expenseflow_web_frontend", 80, "expenseflow_web_backend", 8000),
    "formcraft": ("formcraft_web_frontend", 80, "formcraft_web_backend", 8000),
    "glbviewer": ("glbviewer_web", 3000, None, None),
    "insurance-claim": ("insurance_claim_web_frontend", 80, "insurance_claim_web_backend", 8000),
    "interfacinglinux": ("interfacinglinux_web", 80, None, None),
    "mailhub": ("mailhub_web_frontend", 80, "mailhub_web_backend", 8000),
    "overleaf-collab": ("overleaf_collab_web", 3000, None, None),
    "overleaf": ("overleaf_web_app", 80, None, None),
    "reviewsphere": ("reviewsphere", 3000, None, None),
    "slidepuzzle": ("slidepuzzle_web", 3000, None, None),
    "streamview": ("streamview_web_frontend", 80, "streamview_web_backend", 8000),
    "studio.streamview": ("streamview_web_frontend", 80, "streamview_web_backend", 8000),
    "teamchat": ("teamchat_web_frontend", 80, "teamchat_web_backend", 8000),
    "travelhubpro": ("travelhub_pro_web", 3000, None, None),
    "trippza": ("trippza_web", 3000, None, None),
    "vaultbank": ("vaultbank_web_frontend", 80, "vaultbank_web_backend", 8000),
    "visaapplication": ("visaapplication_web", 3000, None, None),
    "wandb": ("wandb", 3000, None, None),
}

HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

_ROUTE_LOCK = threading.Lock()
_ROUTES: dict[str, dict[str, tuple[str, int]]] = {}
_LAST_REFRESH = 0.0


def _active_docker_sock() -> str | None:
    env_sock = os.environ.get("OSWORLD_WEB_DOCKER_SOCK")
    if env_sock and os.path.exists(env_sock):
        return env_sock
    for candidate in DOCKER_SOCK_CANDIDATES:
        if os.path.exists(candidate):
            return candidate
    return None


def refresh_routes(force: bool = False) -> dict[str, dict[str, tuple[str, int]]]:
    global _ROUTES, _LAST_REFRESH
    now = time.monotonic()
    with _ROUTE_LOCK:
        if not force and _ROUTES and (now - _LAST_REFRESH) < 15.0:
            return _ROUTES
        sock = _active_docker_sock()
        if not sock:
            return _ROUTES
        try:
            raw = subprocess.check_output(
                ["docker", "-H", f"unix://{sock}", "network", "inspect", "osworld_web"],
                text=True,
                timeout=10,
            )
            net_list = json.loads(raw)
            containers = (net_list[0].get("Containers") or {}) if net_list else {}
        except Exception:
            return _ROUTES

        svc_ips: dict[str, str] = {}
        for info in containers.values():
            cname = str(info.get("Name") or "")
            ipv4 = str(info.get("IPv4Address") or "").split("/")[0].strip()
            if not cname or not ipv4:
                continue
            # Match `-<service>-1` suffix from compose container naming
            for _, (def_svc, _, api_svc, _) in APP_SPECS.items():
                for svc in (def_svc, api_svc):
                    if svc and (cname.endswith(f"-{svc}-1") or cname == svc):
                        svc_ips[svc] = ipv4

        built: dict[str, dict[str, tuple[str, int]]] = {}
        for app_key, (def_svc, def_port, api_svc, api_port) in APP_SPECS.items():
            if def_svc in svc_ips:
                entry: dict[str, tuple[str, int]] = {"default": (svc_ips[def_svc], def_port)}
                if api_svc and api_port and api_svc in svc_ips:
                    entry["api"] = (svc_ips[api_svc], api_port)
                built[app_key] = entry

        if built:
            _ROUTES = built
            _LAST_REFRESH = now
        return _ROUTES


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _resolve_upstream(self, app_key: str, path: str, force: bool = False) -> tuple[str, int] | None:
        routes = refresh_routes(force=force)
        route = routes.get(app_key)
        if not route and not force:
            routes = refresh_routes(force=True)
            route = routes.get(app_key)
        if not route:
            return None
        if (path.startswith("/api") or path.startswith("/mcp")) and "api" in route:
            return route["api"]
        return route["default"]

    def _handle(self):
        host_hdr = (self.headers.get("Host") or "").split(":")[0].lower()
        app_key = host_hdr.removesuffix(".osworld.test").removesuffix(".localhost")
        if app_key == "127.0.0.1" and self.path == "/__proxy_health__":
            routes = refresh_routes(force=True)
            payload = json.dumps({"ok": True, "route_count": len(routes), "apps": sorted(routes.keys())}).encode("utf-8")
            self.send_response(200, "OK")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)
            return

        upstream = self._resolve_upstream(app_key, self.path, force=False)
        if not upstream:
            self.send_error(502, f"Unknown OSWorld-web host: {host_hdr}")
            return

        content_len = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(content_len) if content_len > 0 else None

        fwd_headers = {}
        for k, v in self.headers.items():
            if k.lower() not in HOP_BY_HOP:
                fwd_headers[k] = v
        fwd_headers.setdefault("X-Forwarded-Proto", "http")
        fwd_headers.setdefault("X-Forwarded-For", self.client_address[0] if self.client_address else "127.0.0.1")

        last_exc: Exception | None = None
        for attempt in (0, 1):
            if attempt == 1:
                upstream = self._resolve_upstream(app_key, self.path, force=True)
                if not upstream:
                    break
            upstream_ip, upstream_port = upstream
            conn = http.client.HTTPConnection(upstream_ip, upstream_port, timeout=120)
            try:
                conn.request(self.command, self.path, body=body, headers=fwd_headers)
                resp = conn.getresponse()
                resp_body = resp.read()
                self.send_response(resp.status, resp.reason)
                for k, v in resp.getheaders():
                    if k.lower() not in HOP_BY_HOP and k.lower() != "content-length":
                        self.send_header(k, v)
                self.send_header("Content-Length", str(len(resp_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(resp_body)
                return
            except Exception as exc:
                last_exc = exc
            finally:
                conn.close()

        self.send_error(502, f"Upstream error for {host_hdr}: {last_exc}")

    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def do_PUT(self):
        self._handle()

    def do_DELETE(self):
        self._handle()

    def do_PATCH(self):
        self._handle()

    def do_OPTIONS(self):
        self._handle()

    def do_HEAD(self):
        self._handle()

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3001
    refresh_routes(force=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), ProxyHandler)
    server.serve_forever()
