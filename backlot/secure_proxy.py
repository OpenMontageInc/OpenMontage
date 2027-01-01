"""Loopback-only OpenAI-compatible proxy that keeps provider keys out of agent env."""
from __future__ import annotations

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import requests


class ProviderProxy:
    def __init__(self, api_key: str, upstream_base: str, client_token: str):
        self.api_key = api_key
        self.upstream_base = upstream_base.rstrip("/")
        self.client_token = client_token
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            # Send a framed response that every OpenAI-compatible client can
            # parse.  The proxy buffers the upstream body and supplies an
            # explicit Content-Length, so HTTP/1.0 avoids clients treating
            # provider bytes as an implicit chunked stream.
            protocol_version = "HTTP/1.0"

            def log_message(self, *_args):
                return

            def _forward(self):
                supplied = self.headers.get("Authorization", "")
                if not secrets.compare_digest(supplied, f"Bearer {proxy.client_token}"):
                    self.send_error(401)
                    return
                parsed = urlsplit(self.path)
                if parsed.path not in {"/v1/chat/completions", "/v1/responses", "/v1/models"}:
                    self.send_error(404)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if length > 20 * 1024 * 1024:
                    self.send_error(413)
                    return
                body = self.rfile.read(length) if length else None
                headers = {"Authorization": f"Bearer {proxy.api_key}", "Accept": self.headers.get("Accept", "application/json")}
                if self.headers.get("Content-Type"):
                    headers["Content-Type"] = self.headers["Content-Type"]
                try:
                    upstream = requests.request(self.command, f"{proxy.upstream_base}{parsed.path.removeprefix('/v1')}", params=parsed.query,
                                                data=body, headers=headers, stream=True, timeout=(10, 900))
                    payload = upstream.content
                    self.send_response(upstream.status_code)
                    self.send_header("Content-Type", upstream.headers.get("Content-Type", "application/json"))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(payload)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(payload)
                except Exception:
                    try:
                        payload = json.dumps({"error": {"message": "Provider proxy request failed"}}).encode()
                        self.send_response(502)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(payload)))
                        self.send_header("Connection", "close")
                        self.end_headers()
                        self.wfile.write(payload)
                    except Exception:
                        pass

            do_GET = _forward
            do_POST = _forward

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.api_key = ""
        self.client_token = ""
