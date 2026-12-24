"""Create and install the runner GitHub App and store its credentials.

State lives in the runner credential Secret, so any worker can continue the flow:
empty -> pending_* keys (App created) -> github_app_* keys (App installed).
The github_app_* keys are written in one patch, because ARC must never read a
half-filled credential.
"""
import base64
import time

import requests
from joserfc import jwt
from joserfc.jwk import RSAKey

API = "https://api.github.com"
SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
TIMEOUT = 15


class SecretStore:
    """Get and patch one Secret through the Kubernetes API."""

    def __init__(self, namespace, name, host, port="443"):
        host = f"[{host}]" if ":" in host else host
        self.url = f"https://{host}:{port}/api/v1/namespaces/{namespace}/secrets/{name}"

    def _request(self, method, **kwargs):
        with open(f"{SA_DIR}/token", encoding="utf-8") as fh:  # the token rotates
            headers = {"Authorization": f"Bearer {fh.read().strip()}"}
        headers.update(kwargs.pop("headers", {}))
        r = requests.request(method, self.url, headers=headers, verify=f"{SA_DIR}/ca.crt",
                             timeout=TIMEOUT, **kwargs)
        r.raise_for_status()
        return r.json()

    def read(self):
        data = self._request("GET").get("data") or {}
        return {k: base64.b64decode(v).decode() for k, v in data.items()}

    def patch(self, values):
        """Set the given keys; a value of None removes the key."""
        data = {k: None if v is None else base64.b64encode(v.encode()).decode()
                for k, v in values.items()}
        self._request("PATCH", json={"data": data},
                      headers={"Content-Type": "application/merge-patch+json"})


def status(data):
    if data.get("github_token") or all(data.get(k) for k in (
            "github_app_id", "github_app_installation_id", "github_app_private_key")):
        return "configured"
    if data.get("pending_app_id") and data.get("pending_private_key"):
        return "created"
    return "empty"


def _call(method, path, token=None):
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.request(method, API + path, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def convert_manifest(store, code, org):
    """Exchange the one-time manifest code and keep the credentials as pending."""
    app = _call("POST", f"/app-manifests/{code}/conversions")
    if app["owner"]["login"].lower() != org.lower():
        raise ValueError(f"the App was not created under {org}")
    store.patch({"pending_app_id": str(app["id"]), "pending_private_key": app["pem"],
                 "pending_app_slug": app["slug"]})


def finish_installation(store, data, org):
    """Activate the credentials once the App is installed on org. Returns True if it is."""
    now = int(time.time())
    token = jwt.encode({"alg": "RS256"},
                       {"iat": now - 60, "exp": now + 540, "iss": data["pending_app_id"]},
                       RSAKey.import_key(data["pending_private_key"]))
    for inst in _call("GET", "/app/installations?per_page=100", token):
        if inst["account"]["login"].lower() == org.lower():
            store.patch({
                "github_app_id": data["pending_app_id"],
                "github_app_installation_id": str(inst["id"]),
                "github_app_private_key": data["pending_private_key"],
                "pending_app_id": None, "pending_private_key": None, "pending_app_slug": None,
            })
            return True
    return False
