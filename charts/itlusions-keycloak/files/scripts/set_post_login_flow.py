#!/usr/bin/env python3
"""Sets the post login flow on every identity provider of a realm, so that a login through a provider
passes the same checks as a password login. Providers are managed outside this chart: only
postBrokerLoginFlowAlias is changed, and Keycloak keeps a client secret that is sent back masked.
A provider that already has another post login flow is left alone and fails the run.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def request(url, token=None, data=None, method=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if isinstance(data, dict):
        data, headers["Content-Type"] = json.dumps(data).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=30) as response:
            body = response.read()
    except urllib.error.HTTPError as error:
        sys.exit(f"{method or ('POST' if data else 'GET')} {url}: {error.code} {error.read().decode()[:300]}")
    return json.loads(body) if body else None


def main():
    base, realm, flow = os.environ["KC_URL"].rstrip("/"), os.environ["KC_REALM"], os.environ["POST_LOGIN_FLOW"]
    form = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": os.environ["KC_CLIENT_ID"],
        "client_secret": os.environ["KC_CLIENT_SECRET"],
    }).encode()

    def token():
        # One token per call: Keycloak can refuse a token that was used before a provider change.
        return request(f"{base}/realms/master/protocol/openid-connect/token", data=form)["access_token"]

    providers = f"{base}/admin/realms/{urllib.parse.quote(realm)}/identity-provider/instances"
    conflicts = []
    for alias in [item["alias"] for item in request(providers, token())]:
        url = f"{providers}/{urllib.parse.quote(alias)}"
        provider = request(url, token())
        current = provider.get("postBrokerLoginFlowAlias")
        if current == flow:
            print(f"{alias}: already set")
        elif current:
            conflicts.append(f"{alias} has post login flow '{current}'")
        else:
            provider["postBrokerLoginFlowAlias"] = flow
            request(url, token(), provider, "PUT")
            print(f"{alias}: set to '{flow}'")
    if conflicts:
        sys.exit("not protected by '" + flow + "': " + ", ".join(conflicts))


if __name__ == "__main__":
    main()
