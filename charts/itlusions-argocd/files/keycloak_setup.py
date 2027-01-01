"""Checks the Keycloak objects that Argo CD login depends on, and optionally creates them.

Two modes, chosen with MODE:

- check (default): read only. Verifies the clients, the client-role mapper, the client scope,
  attachments, fullScopeAllowed, role scope mappings and realm roles with their composites. Exits
  1 and lists everything wrong. Use this when the objects are defined in the realm config in
  ITL.Helm.Charts.
- ensure: creates whatever is missing and removes role mappings that widen a client, then
  verifies. Idempotent.

Requires a master-realm client with view-clients, manage-clients and manage-realm in REALM.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

KEYCLOAK_URL = os.environ["KEYCLOAK_URL"].rstrip("/")
REALM = os.environ["KEYCLOAK_REALM"]
ADMIN_CLIENT_ID = os.environ["ADMIN_CLIENT_ID"]
ADMIN_CLIENT_SECRET = os.environ["ADMIN_CLIENT_SECRET"]
MODE = os.environ.get("MODE", "check")
CLIENT_IDS = [c for c in os.environ["CLIENT_IDS"].split(",") if c]
CLIENT_ROLE_OWNER = os.environ["CLIENT_ROLE_OWNER"]
CLIENT_ROLES = [r for r in os.environ["CLIENT_ROLES"].split(",") if r]
ARGOCD_CLIENT_SECRET = os.environ.get("ARGOCD_CLIENT_SECRET", "")
ARGOCD_HOSTNAME = os.environ["ARGOCD_HOSTNAME"]
CLI_CLIENT_ID = os.environ["CLI_CLIENT_ID"]
CLI_REDIRECT_URI = os.environ["CLI_REDIRECT_URI"]
# itlc clients: "client:role" pairs, each public and allowed only its own argocd client role.
ITLC_CLIENTS = dict(pair.split(":", 1) for pair in os.environ.get("ITLC_CLIENTS", "").split(",") if pair)
ITLC_REDIRECT_URIS = [uri for uri in os.environ.get("ITLC_REDIRECT_URIS", "").split(",") if uri]
SCOPE_NAME = os.environ["SCOPE_NAME"]
CLAIM_NAME = os.environ["CLAIM_NAME"]
REALM_ROLE_MAP = [pair.split(":", 1) for pair in os.environ["REALM_ROLE_MAP"].split(",") if pair]
DO_CLIENT_SCOPE = os.environ["DO_CLIENT_SCOPE"].lower() == "true"
DO_REALM_ROLES = os.environ["DO_REALM_ROLES"].lower() == "true"
WAIT_SECONDS = 300
MAPPER_NAME = f"{SCOPE_NAME}-client-roles"
MAPPER_CONFIG = {
    "claim.name": CLAIM_NAME,
    "jsonType.label": "String",
    "multivalued": "true",
    "usermodel.clientRoleMapping.clientId": CLIENT_ROLE_OWNER,
    "id.token.claim": "true",
    "access.token.claim": "true",
    "userinfo.token.claim": "false",
}
# Argo CD accepts only tokens whose audience includes its own client id, so the itlc tokens
# (issued to argocd-read, -write and -admin) need argocd added to aud.
AUDIENCE_MAPPER_NAME = f"{SCOPE_NAME}-audience"
AUDIENCE_MAPPER_CONFIG = {
    "included.client.audience": CLIENT_ROLE_OWNER,
    "id.token.claim": "false",
    "access.token.claim": "true",
}
ENSURE = MODE == "ensure"
missing = []


def http(method, url, token=None, body=None, form=False):
    data, headers = None, {}
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {url} -> HTTP {e.code}: {e.read().decode(errors='replace')}") from None


def get_admin_token():
    _, body = http(
        "POST", f"{KEYCLOAK_URL}/realms/master/protocol/openid-connect/token",
        body={"grant_type": "client_credentials", "client_id": ADMIN_CLIENT_ID, "client_secret": ADMIN_CLIENT_SECRET},
        form=True,
    )
    return body["access_token"]


def admin(method, path, token, body=None):
    return http(method, f"{KEYCLOAK_URL}/admin/realms/{REALM}{path}", token=token, body=body)


def find_client_uuid(token, client_id):
    _, clients = admin("GET", f"/clients?clientId={urllib.parse.quote(client_id)}", token)
    return clients[0]["id"] if clients else None


def wait_for_client(token, client_id):
    deadline = time.time() + WAIT_SECONDS
    while True:
        uuid = find_client_uuid(token, client_id)
        if uuid:
            return uuid
        if time.time() > deadline:
            raise RuntimeError(f"client {client_id!r} not found in realm {REALM!r} after {WAIT_SECONDS}s")
        print(f"Waiting for client {client_id!r} to be created")
        time.sleep(10)


def desired_clients():
    """Settings for the Argo CD clients: the web UI, the CLI, and the itlc clients."""
    web = {
        "clientId": "argocd", "name": "Argo CD web UI", "enabled": True, "protocol": "openid-connect",
        "publicClient": False, "clientAuthenticatorType": "client-secret", "secret": ARGOCD_CLIENT_SECRET,
        "standardFlowEnabled": True, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": False, "fullScopeAllowed": False,
        "redirectUris": [f"https://{ARGOCD_HOSTNAME}/auth/callback"],
        "webOrigins": [f"https://{ARGOCD_HOSTNAME}"],
    }
    cli = {
        "clientId": "argocd-cli", "name": "Argo CD CLI", "enabled": True, "protocol": "openid-connect",
        "publicClient": True, "standardFlowEnabled": True, "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False, "fullScopeAllowed": False,
        "redirectUris": [CLI_REDIRECT_URI],
    }
    desired = {"argocd": web, "argocd-cli": cli}
    for name in ITLC_CLIENTS:
        desired[name] = {
            "clientId": name, "name": f"Argo CD {name.split('-', 1)[1]} (itlc)", "enabled": True,
            "protocol": "openid-connect", "publicClient": True, "standardFlowEnabled": True,
            "implicitFlowEnabled": False, "directAccessGrantsEnabled": False,
            "serviceAccountsEnabled": False, "fullScopeAllowed": False,
            "redirectUris": ITLC_REDIRECT_URIS,
        }
    return desired


def ensure_clients(token):
    """Creates the Argo CD clients when missing, and sets fullScopeAllowed off on existing ones."""
    for client_id, rep in desired_clients().items():
        if client_id not in CLIENT_IDS:
            continue
        uuid = find_client_uuid(token, client_id)
        if uuid is None:
            if not ENSURE:
                missing.append(f"client {client_id!r}")
                continue
            if client_id == CLIENT_ROLE_OWNER and not ARGOCD_CLIENT_SECRET:
                raise RuntimeError("ARGOCD_CLIENT_SECRET is empty; cannot create the argocd client")
            admin("POST", "/clients", token, body=rep)
            uuid = find_client_uuid(token, client_id)
            print(f"Created client {client_id!r}")
        if client_id == CLIENT_ROLE_OWNER and ARGOCD_CLIENT_SECRET:
            _, stored = admin("GET", f"/clients/{uuid}/client-secret", token)
            if stored.get("value") != ARGOCD_CLIENT_SECRET:
                if not ENSURE:
                    missing.append(f"client secret of {client_id!r} differs from argocd-oidc-secret")
                else:
                    _, current = admin("GET", f"/clients/{uuid}", token)
                    current["secret"] = ARGOCD_CLIENT_SECRET
                    admin("PUT", f"/clients/{uuid}", token, body=current)
                    _, after = admin("GET", f"/clients/{uuid}/client-secret", token)
                    if after.get("value") != ARGOCD_CLIENT_SECRET:
                        # Fail the deploy: a silent mismatch only shows up later as "Invalid client credentials" at login.
                        raise RuntimeError(f"client secret of {client_id!r} still differs from argocd-oidc-secret after the update")
                    print(f"Set the client secret of {client_id!r} to the argocd-oidc-secret value (verified)")
        if ENSURE:
            _, current = admin("GET", f"/clients/{uuid}", token)
            if current.get("fullScopeAllowed"):
                current["fullScopeAllowed"] = False
                admin("PUT", f"/clients/{uuid}", token, body=current)
                print(f"Disabled full scope on client {client_id!r}")
        if client_id == CLIENT_ROLE_OWNER:
            _, roles = admin("GET", f"/clients/{uuid}/roles", token)
            have = {r["name"] for r in roles}
            for role in CLIENT_ROLES:
                if role not in have:
                    if not ENSURE:
                        missing.append(f"client role {role!r} on {client_id!r}")
                    else:
                        admin("POST", f"/clients/{uuid}/roles", token, body={"name": role})
                        print(f"Created client role {role!r} on {client_id!r}")


def ensure_client_scope_mappings(token):
    """Sets the argocd client roles each public client may carry (fullScopeAllowed is off).

    An itlc client gets only its own role, the CLI client gets all of them.
    """
    owner_uuid = find_client_uuid(token, CLIENT_ROLE_OWNER)
    if owner_uuid is None:
        missing.append(f"client {CLIENT_ROLE_OWNER!r} (needed for the client scope mappings)")
        return
    _, owner_roles = admin("GET", f"/clients/{owner_uuid}/roles", token)
    wanted_by_client = {CLI_CLIENT_ID: set(CLIENT_ROLES)}
    wanted_by_client.update({client_id: {role} for client_id, role in ITLC_CLIENTS.items()})
    for client_id, wanted in wanted_by_client.items():
        uuid = find_client_uuid(token, client_id)
        if uuid is None:
            missing.append(f"client {client_id!r}")
            continue
        _, mapped = admin("GET", f"/clients/{uuid}/scope-mappings/clients/{owner_uuid}", token)
        mapped = mapped or []
        mapped_names = {r["name"] for r in mapped}
        if mapped_names == wanted:
            continue
        if not ENSURE:
            missing.append(f"{client_id!r} scope mapping to exactly {sorted(wanted)} on {CLIENT_ROLE_OWNER!r}")
            continue
        extra = [r for r in mapped if r["name"] not in wanted]
        if extra:
            admin("DELETE", f"/clients/{uuid}/scope-mappings/clients/{owner_uuid}", token, body=extra)
        absent = wanted - mapped_names
        unknown = absent - {r["name"] for r in owner_roles}
        if unknown:
            raise RuntimeError(f"client roles {sorted(unknown)} do not exist on {CLIENT_ROLE_OWNER!r}")
        if absent:
            reps = [r for r in owner_roles if r["name"] in absent]
            admin("POST", f"/clients/{uuid}/scope-mappings/clients/{owner_uuid}", token, body=reps)
        print(f"Set scope mapping of {client_id!r} to {sorted(wanted)}")


def find_scope(token):
    _, scopes = admin("GET", "/client-scopes", token)
    return next((s for s in scopes if s["name"] == SCOPE_NAME), None)


def ensure_client_scope(token):
    scope = find_scope(token)
    if scope is None:
        if not ENSURE:
            missing.append(f"client scope {SCOPE_NAME!r}")
            return
        admin("POST", "/client-scopes", token, body={"name": SCOPE_NAME, "protocol": "openid-connect"})
        scope = find_scope(token)
        print(f"Created client scope {SCOPE_NAME!r}")
    scope_id = scope["id"]

    _, mappers = admin("GET", f"/client-scopes/{scope_id}/protocol-mappers/models", token)
    existing = next((m for m in mappers if m["name"] == MAPPER_NAME), None)
    # Keycloak returns extra config keys on existing mappers, so compare only the keys set here.
    matches = existing is not None and all(
        str(existing["config"].get(key, "")).lower() == str(value).lower() for key, value in MAPPER_CONFIG.items()
    )
    if not matches:
        if not ENSURE:
            missing.append(f"client-role mapper {MAPPER_NAME!r} writing claim {CLAIM_NAME!r}")
        else:
            payload = {"name": MAPPER_NAME, "protocol": "openid-connect",
                       "protocolMapper": "oidc-usermodel-client-role-mapper", "config": MAPPER_CONFIG}
            if existing is None:
                admin("POST", f"/client-scopes/{scope_id}/protocol-mappers/models", token, body=payload)
            else:
                payload["id"] = existing["id"]
                admin("PUT", f"/client-scopes/{scope_id}/protocol-mappers/models/{existing['id']}", token, body=payload)
            print(f"Wrote client-role mapper for claim {CLAIM_NAME!r}")

    # Any audience mapper with these settings will do: the realm config may name it differently.
    aud_matches = any(
        m["protocolMapper"] == "oidc-audience-mapper" and all(
            str(m["config"].get(key, "")).lower() == str(value).lower()
            for key, value in AUDIENCE_MAPPER_CONFIG.items()
        )
        for m in mappers
    )
    if not aud_matches:
        aud_existing = next((m for m in mappers if m["name"] == AUDIENCE_MAPPER_NAME), None)
        if not ENSURE:
            missing.append(f"audience mapper {AUDIENCE_MAPPER_NAME!r} adding {CLIENT_ROLE_OWNER!r} to aud")
        else:
            payload = {"name": AUDIENCE_MAPPER_NAME, "protocol": "openid-connect",
                       "protocolMapper": "oidc-audience-mapper", "config": AUDIENCE_MAPPER_CONFIG}
            if aud_existing is None:
                admin("POST", f"/client-scopes/{scope_id}/protocol-mappers/models", token, body=payload)
            else:
                payload["id"] = aud_existing["id"]
                admin("PUT", f"/client-scopes/{scope_id}/protocol-mappers/models/{aud_existing['id']}", token, body=payload)
            print(f"Wrote audience mapper {AUDIENCE_MAPPER_NAME!r}")

    # A role mapped on the scope reaches every client that has the scope, which would undo the
    # per-client restriction.
    owner_uuid = find_client_uuid(token, CLIENT_ROLE_OWNER)
    if owner_uuid is None:
        missing.append(f"client {CLIENT_ROLE_OWNER!r} (needed for the scope mapping check)")
    else:
        _, mapped = admin("GET", f"/client-scopes/{scope_id}/scope-mappings/clients/{owner_uuid}", token)
        if mapped:
            names = sorted(r["name"] for r in mapped)
            if not ENSURE:
                missing.append(f"no {CLIENT_ROLE_OWNER!r} roles mapped on scope {SCOPE_NAME!r} (remove {names})")
            else:
                admin("DELETE", f"/client-scopes/{scope_id}/scope-mappings/clients/{owner_uuid}", token, body=mapped)
                print(f"Removed client roles {names} from scope {SCOPE_NAME!r}")

    for client_id in CLIENT_IDS:
        uuid = wait_for_client(token, client_id) if ENSURE else find_client_uuid(token, client_id)
        if uuid is None:
            missing.append(f"client {client_id!r}")
            continue
        _, client = admin("GET", f"/clients/{uuid}", token)
        if client.get("fullScopeAllowed"):
            missing.append(f"fullScopeAllowed=false on client {client_id!r}")
        _, defaults = admin("GET", f"/clients/{uuid}/default-client-scopes", token)
        if not any(s["id"] == scope_id for s in defaults):
            if not ENSURE:
                missing.append(f"{SCOPE_NAME!r} attached to client {client_id!r}")
            else:
                admin("PUT", f"/clients/{uuid}/default-client-scopes/{scope_id}", token)
                print(f"Attached {SCOPE_NAME!r} to client {client_id!r}")


def realm_role_exists(token, name):
    _, roles = admin("GET", "/roles", token)
    return any(r["name"] == name for r in roles)


def ensure_realm_roles(token):
    owner_uuid = find_client_uuid(token, CLIENT_ROLE_OWNER)
    if owner_uuid is None:
        missing.append(f"client {CLIENT_ROLE_OWNER!r} (needed for its roles)")
        return
    for realm_role, client_role in REALM_ROLE_MAP:
        if not realm_role_exists(token, realm_role):
            if not ENSURE:
                missing.append(f"realm role {realm_role!r}")
                continue
            admin("POST", "/roles", token, body={"name": realm_role})
            print(f"Created realm role {realm_role!r}")
        _, realm = admin("GET", f"/roles/{urllib.parse.quote(realm_role)}", token)
        _, client_role_rep = admin("GET", f"/clients/{owner_uuid}/roles/{urllib.parse.quote(client_role)}", token)
        _, composites = admin("GET", f"/roles-by-id/{realm['id']}/composites", token)
        if not any(c["id"] == client_role_rep["id"] for c in composites):
            if not ENSURE:
                missing.append(f"{client_role!r} as composite of realm role {realm_role!r}")
            else:
                admin("POST", f"/roles-by-id/{realm['id']}/composites", token, body=[client_role_rep])
                print(f"Added {client_role!r} as composite of {realm_role!r}")


def main():
    print(f"Keycloak setup in {MODE} mode")
    token = get_admin_token()
    ensure_clients(token)
    if DO_CLIENT_SCOPE:
        ensure_client_scope(token)
        ensure_client_scope_mappings(token)
    else:
        print("Client scope step disabled")
    if DO_REALM_ROLES:
        ensure_realm_roles(token)
    else:
        print("Realm role step disabled")
    if missing:
        print("MISSING or wrong in Keycloak (define them in the realm config in ITL.Helm.Charts, or set mode to ensure):", file=sys.stderr)
        for item in missing:
            print(f"  - {item}", file=sys.stderr)
        sys.exit(1)
    print("Keycloak setup verified")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
