"""Local Messages API proxy that signs requests with a federated Anthropic token.

Hermes talks to this proxy as an ordinary API endpoint. The proxy exchanges the pod's SPIFFE
JWT-SVID for a short-lived Anthropic access token and forwards the request. It listens on
loopback only, so only containers in this pod can use it.
"""

import http.server
import os
import re
import sys
import threading
import time

import httpx
from anthropic import WorkloadIdentityCredentials

UPSTREAM = "https://api.anthropic.com"
OAUTH_BETA = "oauth-2025-04-20"
# Headers that belong to one connection, or carry the client's placeholder credential.
DROP_REQUEST = {"host", "authorization", "x-api-key", "content-length", "connection",
                "accept-encoding", "transfer-encoding", "keep-alive", "expect"}
DROP_RESPONSE = {"content-length", "connection", "transfer-encoding", "keep-alive"}
# Everything a chat client needs. Matched against the whole path, so dot segments never pass.
ALLOWED = (
    ("POST", re.compile(r"/v1/messages")),
    ("POST", re.compile(r"/v1/messages/count_tokens")),
    ("GET", re.compile(r"/v1/models")),
    ("GET", re.compile(r"/v1/models/[A-Za-z0-9][A-Za-z0-9._-]*")),
)


def read_identity_token():
    with open(os.environ["SPIFFE_JWT_SVID_FILE"], encoding="utf-8") as handle:
        return handle.read().strip()


class TokenSource:
    """Caches the access token until shortly before it expires."""

    def __init__(self):
        self._credentials = WorkloadIdentityCredentials(
            identity_token_provider=read_identity_token,
            federation_rule_id=os.environ["ANTHROPIC_FEDERATION_RULE_ID"],
            organization_id=os.environ["ANTHROPIC_ORGANIZATION_ID"],
            service_account_id=os.environ["ANTHROPIC_SERVICE_ACCOUNT_ID"],
            workspace_id=os.environ.get("ANTHROPIC_WORKSPACE_ID") or None,
        )
        self._credentials.bind_base_url(UPSTREAM)
        self._lock = threading.Lock()
        self._cached = None

    def get(self, rejected=None):
        with self._lock:
            cached = self._cached
            if (cached is None or cached.token == rejected
                    or (cached.expires_at and time.time() > cached.expires_at - 120)):
                cached = self._cached = self._credentials()
            return cached.token


class Proxy(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    tokens = None
    client = None

    def _forward(self):
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length) if length else None
        path = self.path.split("?", 1)[0]
        if not any(self.command == method and pattern.fullmatch(path) for method, pattern in ALLOWED):
            return self._error(404, "this request is not proxied")
        headers = {k.lower(): v for k, v in self.headers.items() if k.lower() not in DROP_REQUEST}
        betas = [b for b in headers.get("anthropic-beta", "").split(",") if b]
        headers.setdefault("anthropic-version", "2023-06-01")  # Hermes omits it on model discovery
        # Replies are relayed as raw bytes, and Hermes cannot decode brotli (model discovery failed on it).
        headers["accept-encoding"] = "identity"
        headers["anthropic-beta"] = ",".join(dict.fromkeys(betas + [OAUTH_BETA]))
        started = False
        try:
            access = self.tokens.get()
            for attempt in (1, 2):
                headers["authorization"] = f"Bearer {access}"
                with self.client.stream(self.command, UPSTREAM + self.path,
                                        headers=headers, content=body) as response:
                    if response.status_code == 401 and attempt == 1:
                        access = self.tokens.get(rejected=access)
                        continue
                    started = True
                    self._relay(response)
                    return
        except Exception as exc:  # report every failure to the caller, never the token
            print(f"proxy error: {type(exc).__name__}: {str(exc)[:500]}", file=sys.stderr, flush=True)
            if started:
                self.close_connection = True
            else:
                self._error(502, f"proxy could not reach Anthropic: {type(exc).__name__}")

    def _relay(self, response):
        self.send_response(response.status_code)
        for key, value in response.headers.items():
            if key.lower() not in DROP_RESPONSE:
                self.send_header(key, value)
        self.send_header("transfer-encoding", "chunked")
        self.end_headers()
        # Raw bytes, so a content-encoding header from upstream stays true.
        for chunk in response.iter_raw():
            if chunk:
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
        self.wfile.write(b"0\r\n\r\n")

    def _error(self, status, message):
        body = ('{"type":"error","error":{"type":"api_error","message":"%s"}}' % message).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _forward

    def log_message(self, fmt, *args):
        print(fmt % args, file=sys.stderr, flush=True)


class Server(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # Clients dropping an idle connection is normal; anything else is still reported.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def main():
    Proxy.tokens = TokenSource()
    Proxy.client = httpx.Client(timeout=httpx.Timeout(900.0, connect=10.0))
    port = int(os.environ["PROXY_PORT"])
    Server(("127.0.0.1", port), Proxy).serve_forever()


if __name__ == "__main__":
    main()
