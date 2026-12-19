#!/usr/bin/env python3
"""Authenticates to Keycloak's master realm as whichever root of trust actually
works, then ensures a fixed set of master-realm admin identities exist and are
live-verified, not merely assumed from a Secret's existence. Talks to the
Keycloak Admin REST API directly over HTTPS (urllib, standard library only) -
no kcadm.sh, no shelling out, no text-based JSON scraping - specifically
because that scraping approach (kcadm's `--fields`/`--format csv` combined
with grep/sed) turned out to behave unreliably for single-object responses,
and was the source of a real, hard-to-diagnose client-secret corruption bug.

Reads /shared/{admin,init}-{user,pass} and /shared/{admin-service,kccli}-secret-current
(written by read_bootstrap_creds.py), and writes /shared/out-* files for
write_identity_secrets.py to turn into Kubernetes Secrets - same file contract
the previous bash implementation used, so the surrounding Job steps didn't
need to change.
"""
import json
import logging
import os
import secrets
import string
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", stream=sys.stdout)
log = logging.getLogger("reconcile-identities")

SHARED = "/shared"


def read_shared(name):
    path = os.path.join(SHARED, name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write_shared(name, value):
    with open(os.path.join(SHARED, name), "w", encoding="utf-8") as handle:
        handle.write(value)


def gen_password(length=32):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class KeycloakAuthError(Exception):
    pass


class KeycloakClient:
    """Thin wrapper over the parts of the Admin REST API this script needs."""

    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.token = None

    def login_password(self, username, password):
        self.token = self._fetch_token(
            {
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": username,
                "password": password,
            }
        )

    def login_client_credentials(self, client_id, client_secret):
        self.token = self._fetch_token(
            {
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            }
        )

    def _fetch_token(self, form):
        url = f"{self.base_url}/realms/master/protocol/openid-connect/token"
        data = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in form.items()).encode()
        request = urllib.request.Request(url, data=data, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.load(response)["access_token"]
        except urllib.error.HTTPError as exc:
            raise KeycloakAuthError(f"{exc.code} {exc.reason}: {exc.read().decode(errors='replace')}") from exc

    def _request(self, method, path, body=None):
        url = f"{self.base_url}/admin{path}"
        headers = {"Authorization": f"Bearer {self.token}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        log.debug("%s %s", method, path)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                location = response.headers.get("Location")
                raw = response.read()
                body_json = json.loads(raw) if raw else None
                return response.status, body_json, location
        except urllib.error.HTTPError as exc:
            log.debug("%s %s -> HTTP %s", method, path, exc.code)
            return exc.code, None, None

    def get(self, path):
        status, body, _ = self._request("GET", path)
        return body if status == 200 else None

    def post(self, path, body=None):
        return self._request("POST", path, body)

    def put(self, path, body=None):
        return self._request("PUT", path, body)


def id_from_location(location):
    return location.rstrip("/").rsplit("/", 1)[-1] if location else None


ADMIN_SERVICE_CLIENT_ID = "itl-keycloak-admin-service"


def authenticate(kc):
    """Authenticates against the Admin REST API with the admin-service client
    (client credentials). No human admin password is used once that client exists.

    Returns "admin-service", "initial-admin" (fresh install only), or None."""
    service_secret = read_shared("admin-service-secret-current")
    if service_secret:
        try:
            kc.login_client_credentials(ADMIN_SERVICE_CLIENT_ID, service_secret)
            log.info("authenticated via client credentials (%s)", ADMIN_SERVICE_CLIENT_ID)
            return "admin-service"
        except KeycloakAuthError as exc:
            log.error("admin-service client login failed (%s)", exc)
            return None
    log.info("no admin-service client secret yet - fresh install, trying the one-time initial-admin")

    init_user, init_pass = read_shared("init-user"), read_shared("init-pass")
    if init_user:
        try:
            kc.login_password(init_user, init_pass)
            log.info("authenticated as the one-time initial-admin bootstrap user (%s)", init_user)
            return "initial-admin"
        except KeycloakAuthError as exc:
            log.warning("initial-admin login also failed (%s)", exc)
    else:
        log.info("no initial-admin credentials found either")

    return None


def ensure_standard_admin(kc, username, authed_as):
    log.info("checking standard-admin user %s", username)
    users = kc.get(f"/realms/master/users?username={username}&exact=true") or []
    if not users:
        log.info("standard-admin user %s does not exist yet - creating it", username)
        new_password = gen_password()
        status, _, location = kc.post("/realms/master/users", {"username": username, "enabled": True})
        user_id = id_from_location(location)
        log.info("created user %s (id %s), setting password and role", username, user_id)
        status, _, _ = kc.put(f"/realms/master/users/{user_id}/reset-password", {"type": "password", "value": new_password, "temporary": False})
        if status not in (200, 204):
            raise SystemExit(f"initial password set for {username} failed (HTTP {status}) - secret left unchanged")
        assign_realm_role(kc, user_id, "admin")
        write_shared("out-standard-admin-user", username)
        write_shared("out-standard-admin-pass", new_password)
        log.info("standard-admin user %s created and ready", username)
        return

    if authed_as != "standard-admin":
        log.warning("standard-admin user %s exists but its stored password didn't work - resetting", username)
        user_id = users[0]["id"]
        new_password = gen_password()
        status, _, _ = kc.put(f"/realms/master/users/{user_id}/reset-password", {"type": "password", "value": new_password, "temporary": False})
        if status not in (200, 204):
            # Never publish a password Keycloak did not accept: the secret would then
            # disagree with Keycloak, and every later run would reset it again.
            raise SystemExit(f"password reset for {username} failed (HTTP {status}) - secret left unchanged")
        write_shared("out-standard-admin-user", username)
        write_shared("out-standard-admin-pass", new_password)
        log.info("standard-admin user %s password reset", username)
    else:
        log.info("standard-admin user %s already exists and its stored password works - nothing to do", username)
    # Checked every run: the admin realm role is what lets this user manage master, and a
    # password reset alone does not restore it if it was lost.
    assign_realm_role(kc, users[0]["id"], "admin")


def ensure_breakglass(kc, username):
    log.info("checking break-glass user %s", username)
    users = kc.get(f"/realms/master/users?username={username}&exact=true") or []
    if users:
        log.info("break-glass user %s already exists - leaving its enabled state/password untouched", username)
        return
    log.info("break-glass user %s does not exist yet - creating it disabled", username)
    new_password = gen_password()
    status, _, location = kc.post("/realms/master/users", {"username": username, "enabled": False})
    user_id = id_from_location(location)
    kc.put(f"/realms/master/users/{user_id}/reset-password", {"type": "password", "value": new_password, "temporary": False})
    assign_realm_role(kc, user_id, "admin")
    write_shared("out-breakglass-user", username)
    write_shared("out-breakglass-pass", new_password)
    log.info("break-glass user %s created (disabled) and ready", username)


def assign_realm_role(kc, user_id, role_name):
    role = kc.get(f"/realms/master/roles/{role_name}")
    if role:
        kc.post(f"/realms/master/users/{user_id}/role-mappings/realm", [role])
        log.info("assigned realm role %s to user %s", role_name, user_id)
    else:
        log.warning("realm role %s not found in master - role assignment skipped", role_name)


# Keycloak's auto-generated "<realm>-realm" fine-grained-permissions client
# (here: "itlusions-realm") has no single composite "realm-admin" role - that
# was always a wrong assumption baked into this chart from the start, not
# something introduced tonight. Full admin over that one realm (without a
# global master superadmin) means every one of its granular roles.
REALM_MANAGEMENT_ROLES = [
    "manage-realm", "manage-clients", "manage-users", "manage-identity-providers",
    "manage-authorization", "manage-events", "manage-organizations",
    "view-realm", "view-clients", "view-users", "view-identity-providers",
    "view-authorization", "view-events", "view-organizations",
    "query-realms", "query-clients", "query-users", "query-groups", "query-organizations",
    "create-client", "impersonation",
]


def ensure_client_roles(kc, user_id, client_name, role_names):
    """Idempotent: checked and (re-)applied on every run, for both a newly
    created and a pre-existing service account - a missed or since-removed
    assignment leaves a client with a perfectly valid secret but a token
    with no real permissions, which surfaces later as a confusing
    401/403 on an unrelated admin call, not as an auth failure here."""
    # Filter on the full list: the clientId query parameter does not return Keycloak's built-in
    # clients (realm-management, broker, ...), which made create-realm silently unassignable.
    clients = [c for c in (kc.get("/realms/master/clients?max=500") or []) if c.get("clientId") == client_name]
    if not clients:
        log.warning("client %r not found - skipping role check, see README", client_name)
        return
    client_uuid = clients[0]["id"]

    existing = kc.get(f"/realms/master/users/{user_id}/role-mappings/clients/{client_uuid}") or []
    have = {r.get("name") for r in existing}
    missing_names = [name for name in role_names if name not in have]
    if not missing_names:
        log.info("service account user %s already has all %d required roles on %s", user_id, len(role_names), client_name)
        return

    to_add = []
    for role_name in missing_names:
        role = kc.get(f"/realms/master/clients/{client_uuid}/roles/{role_name}")
        if role:
            to_add.append(role)
        else:
            log.warning("role %r not found on client %r - skipping", role_name, client_name)
    if not to_add:
        return

    status, _, _ = kc.post(f"/realms/master/users/{user_id}/role-mappings/clients/{client_uuid}", to_add)
    if status not in (200, 204):
        log.warning("role assignment for %s failed (HTTP %s) - retry by hand, see README", client_name, status)
    else:
        log.info("assigned %d missing role(s) on %s to service account user %s: %s", len(to_add), client_name, user_id, ", ".join(r["name"] for r in to_add))


def ensure_default_client_scope(kc, client_uuid, scope_name):
    """Idempotent: attaches a realm-level client scope (by name) as a default
    scope on a client, if it isn't already. PUT is itself idempotent in
    Keycloak's API, but checking first keeps this quiet/no-op on a run where
    nothing changed, consistent with every other ensure_* function here."""
    current = kc.get(f"/realms/master/clients/{client_uuid}/default-client-scopes") or []
    if any(s.get("name") == scope_name for s in current):
        log.info("client %s already has default client scope %s", client_uuid, scope_name)
        return

    scopes = kc.get("/realms/master/client-scopes") or []
    matching = next((s for s in scopes if s.get("name") == scope_name), None)
    if not matching:
        log.warning("client scope %r does not exist in this realm - skipping, see README", scope_name)
        return

    status, _, _ = kc.put(f"/realms/master/clients/{client_uuid}/default-client-scopes/{matching['id']}")
    if status not in (200, 204):
        log.warning("attaching client scope %s failed (HTTP %s) - retry by hand, see README", scope_name, status)
    else:
        log.info("attached default client scope %s to client %s", scope_name, client_uuid)


ADMIN_API_SCOPE = "kc-admin-api"
ADMIN_API_AUDIENCE = "master-realm"


def ensure_admin_api_scope(kc):
    """Idempotent: creates the kc-admin-api client scope in master when it is missing, with an
    audience mapper that puts the master-realm audience into the token. Without that audience
    Keycloak 26.8 rejects Admin REST calls even for a service account holding the right roles."""
    scopes = kc.get("/realms/master/client-scopes") or []
    scope = next((s for s in scopes if s.get("name") == ADMIN_API_SCOPE), None)
    if scope is None:
        status, _, location = kc.post(
            "/realms/master/client-scopes",
            {
                "name": ADMIN_API_SCOPE,
                "protocol": "openid-connect",
                "attributes": {"include.in.token.scope": "false", "display.on.consent.screen": "false"},
            },
        )
        if status not in (200, 201, 204):
            log.warning("creating client scope %s failed (HTTP %s) - see README", ADMIN_API_SCOPE, status)
            return
        scope_id = id_from_location(location)
        log.info("created client scope %s (id %s)", ADMIN_API_SCOPE, scope_id)
    else:
        scope_id = scope["id"]

    mappers = kc.get(f"/realms/master/client-scopes/{scope_id}/protocol-mappers/models") or []
    if any(m.get("name") == "admin-api-audience" for m in mappers):
        log.info("client scope %s already has its audience mapper", ADMIN_API_SCOPE)
        return
    status, _, _ = kc.post(
        f"/realms/master/client-scopes/{scope_id}/protocol-mappers/models",
        {
            "name": "admin-api-audience",
            "protocol": "openid-connect",
            "protocolMapper": "oidc-audience-mapper",
            "consentRequired": False,
            "config": {
                "included.client.audience": ADMIN_API_AUDIENCE,
                "id.token.claim": "false",
                "access.token.claim": "true",
            },
        },
    )
    if status not in (200, 201, 204):
        log.warning("adding the audience mapper to %s failed (HTTP %s) - see README", ADMIN_API_SCOPE, status)
    else:
        log.info("added audience mapper for %s to client scope %s", ADMIN_API_AUDIENCE, ADMIN_API_SCOPE)


def ensure_service_account_client(kc, client_id, out_prefix, stored_secret_file, master_realm_roles=()):
    log.info("checking service-account client %s", client_id)
    clients = kc.get(f"/realms/master/clients?clientId={client_id}") or []
    if not clients:
        log.info("service-account client %s does not exist yet - creating it", client_id)
        status, _, location = kc.post(
            "/realms/master/clients",
            {
                "clientId": client_id,
                "enabled": True,
                "publicClient": False,
                "serviceAccountsEnabled": True,
                "standardFlowEnabled": False,
            },
        )
        client_uuid = id_from_location(location)
        log.info("created client %s (id %s)", client_id, client_uuid)
    else:
        client_uuid = clients[0]["id"]

    # Checked every run, for both a brand-new and a pre-existing client - a
    # client created before this role-assignment existed (or whose assignment
    # silently failed, as happened here once) would otherwise keep a working
    # secret but a token with no actual admin rights on itlusions-realm,
    # which fails later with a confusing 401/403 unrelated to the secret.
    sa_user = kc.get(f"/realms/master/clients/{client_uuid}/service-account-user")
    if sa_user:
        ensure_client_roles(kc, sa_user["id"], "itlusions-realm", REALM_MANAGEMENT_ROLES)
        # keycloak-config-cli creates the realm itself, so the service account needs
        # create-realm before that realm exists. It is a realm role in master (not a client
        # role), so it is assigned as a realm role.
        for role_name in master_realm_roles:
            assign_realm_role(kc, sa_user["id"], role_name)
    else:
        log.warning("could not look up the service-account user for %s - role check skipped", client_id)

    # Keycloak 26.8+ requires the token itself to carry the built-in
    # "kc-admin-api" client scope (it adds the Admin REST API's own audience
    # to the token) for ANY admin REST call to succeed - on upgrade this is
    # auto-assigned only to admin-cli/security-admin-console, never to a
    # custom client. Without it every admin call 401s even with fully correct
    # realm-management roles, which is exactly the failure this chart hit.
    ensure_default_client_scope(kc, client_uuid, "kc-admin-api")

    if clients:
        stored_secret = read_shared(stored_secret_file)
        still_works = False
        if stored_secret:
            log.info("client %s already exists - verifying its stored secret against Keycloak live", client_id)
            still_works = verify_client_credentials(kc.base_url, client_id, stored_secret)
        else:
            log.info("client %s already exists but no current secret was handed to us - will regenerate", client_id)
        if still_works:
            log.info("client %s's stored secret still works - nothing to do", client_id)
            return
        log.warning("client %s's stored secret no longer works - regenerating", client_id)

    status, body, _ = kc.post(f"/realms/master/clients/{client_uuid}/client-secret")
    if status != 200 or not body:
        log.error("could not regenerate secret for %s (HTTP %s)", client_id, status)
        return
    write_shared(f"out-{out_prefix}-id", client_id)
    write_shared(f"out-{out_prefix}-secret", body["value"])
    log.info("client %s secret (re)generated and queued for writing", client_id)


def verify_client_credentials(base_url, client_id, client_secret):
    """A real token request - the only way to actually know a client secret
    still works, since logging in a local kcadm config file would not."""
    url = f"{base_url}/realms/master/protocol/openid-connect/token"
    data = "&".join(
        f"{k}={urllib.parse.quote(v)}"
        for k, v in {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }.items()
    ).encode()
    request = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15):
            return True
    except urllib.error.HTTPError as exc:
        log.info("live verification for %s failed: HTTP %s", client_id, exc.code)
        return False


def wait_for_keycloak(base_url, attempts=60, delay=5):
    """The post-install hook runs as soon as the Keycloak resources exist, not when
    the server is serving. Poll the master realm's OpenID configuration until it answers."""
    url = f"{base_url.rstrip('/')}/realms/master/.well-known/openid-configuration"
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=10):
                log.info("keycloak is serving (attempt %d)", attempt)
                return True
        except (urllib.error.URLError, OSError) as exc:
            log.info("keycloak not ready yet (attempt %d): %s", attempt, exc)
            time.sleep(delay)
    return False


def main():
    kc_url = os.environ["KC_URL"]
    bg_username = os.environ.get("BREAKGLASS_USERNAME")
    kccli_client_id = os.environ.get("KCCLI_CLIENT_ID")

    log.info("reconcile-identities starting against %s", kc_url)
    if not wait_for_keycloak(kc_url):
        log.error("keycloak did not start serving at %s in time", kc_url)
        sys.exit(1)

    kc = KeycloakClient(kc_url)
    authed_as = authenticate(kc)
    if not authed_as:
        log.error(
            "could not authenticate to the Admin API: the admin-service client secret is "
            "missing or rejected. Check the <crName>-admin secret matches the client in Keycloak."
        )
        sys.exit(1)

    if bg_username:
        ensure_breakglass(kc, bg_username)

    ensure_admin_api_scope(kc)
    # keycloak-config-cli authenticates with the admin-service client (the <name>-admin secret),
    # so that client needs create-realm too, before the realm exists.
    ensure_service_account_client(kc, "itl-keycloak-admin-service", "admin-service", "admin-service-secret-current", master_realm_roles=["create-realm"])
    if kccli_client_id:
        ensure_service_account_client(kc, kccli_client_id, "kccli", "kccli-secret-current", master_realm_roles=["create-realm"])

    log.info("reconcile-identities finished")


if __name__ == "__main__":
    main()
