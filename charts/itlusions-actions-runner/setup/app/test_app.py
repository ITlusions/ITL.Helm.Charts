"""Tests for the setup page app. Run with pytest from setup/app/."""
import base64
import html
import json
import re
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from joserfc import jwt
from joserfc.jwk import RSAKey

import app as appmod

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption()).decode()


class FakeStore:
    def __init__(self, data=None):
        self.data = dict(data or {})
        self.patches = []

    def read(self):
        return dict(self.data)

    def patch(self, values):
        self.patches.append(values)
        for k, v in values.items():
            if v is None:
                self.data.pop(k, None)
            else:
                self.data[k] = v


class FakeGitHub:
    def __init__(self):
        self.installations = []
        self.owner = "Example-Org"
        self.calls = []

    def __call__(self, method, path, token=None):
        self.calls.append((method, path))
        if path.startswith("/app-manifests/"):
            return {"id": 42, "pem": KEY, "slug": "example-app", "owner": {"login": self.owner}}
        claims = jwt.decode(token, RSAKey.import_key(KEY), algorithms=["RS256"]).claims
        assert claims["iss"] == "42"
        assert claims["iat"] < time.time() < claims["exp"] <= claims["iat"] + 600
        return self.installations


CONFIG = {
    "SESSION_SECRET": "test-secret-value-0123456789",
    "OIDC_ISSUER_URL": "https://sso.example.org/realms/example",
    "OIDC_CLIENT_ID": "itl-runner-setup",
    "OIDC_CLIENT_SECRET": "test-client-secret",
    "PUBLIC_BASE_URL": "https://runners.example.org",
    "ALLOWED_ROLE": "itl-runner-admin",
    "GITHUB_CONFIG_URL": "https://github.com/example-org",
    "APP_NAME": "example-org-arc-runners",
    "SESSION_COOKIE_SECURE": False,  # test client is plain http
}


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(appmod.github_setup, "_call", fake)
    return fake


@pytest.fixture
def page(store, github):
    flask_app = appmod.create_app(CONFIG, store=store)
    flask_app.config["TESTING"] = True
    return flask_app


def keycloak_token(name, roles):
    """Token response as Keycloak sends it: roles only inside the access token."""
    body = base64.urlsafe_b64encode(
        json.dumps({"realm_access": {"roles": roles}}).encode()
    ).decode().rstrip("=")
    return {"access_token": f"header.{body}.signature",
            "userinfo": {"preferred_username": name}}


def set_user(client, roles):
    with client.session_transaction() as s:
        s["user"] = {"name": "alice", "claims": {"realm_access": {"roles": roles}}}


def test_health_is_public(page):
    r = page.test_client().get("/setup/healthz")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok"}


def test_page_redirects_anonymous_to_login(page):
    r = page.test_client().get("/setup/")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/setup/login")


def test_page_forbidden_without_role(page):
    c = page.test_client()
    set_user(c, ["some-other-role"])
    r = c.get("/setup/")
    assert r.status_code == 403


def test_page_served_with_role(page):
    c = page.test_client()
    set_user(c, ["itl-runner-admin"])
    r = c.get("/setup/")
    assert r.status_code == 200
    assert b"Set up the runners" in r.data


def test_login_redirects_to_issuer(page, monkeypatch):
    # Serve a fake discovery document so no network call is made.
    client = page.extensions["authlib.integrations.flask_client"].keycloak
    fake_meta = {
        "authorization_endpoint": "https://sso.example.org/realms/example/protocol/openid-connect/auth",
        "token_endpoint": "https://sso.example.org/realms/example/protocol/openid-connect/token",
        "jwks_uri": "https://sso.example.org/realms/example/protocol/openid-connect/certs",
        "issuer": "https://sso.example.org/realms/example",
    }
    monkeypatch.setattr(client, "load_server_metadata", lambda: fake_meta)
    monkeypatch.setattr(client, "server_metadata", fake_meta, raising=False)
    r = page.test_client().get("/setup/login")
    assert r.status_code == 302
    loc = r.headers["Location"]
    assert loc.startswith("https://sso.example.org/realms/example/protocol/openid-connect/auth")
    assert "client_id=itl-runner-setup" in loc
    assert "redirect_uri=https%3A%2F%2Frunners.example.org%2Fsetup%2Fcallback" in loc


def test_callback_rejects_missing_role(page, monkeypatch):
    # Replace the token exchange so no network call is made.
    client = page.extensions["authlib.integrations.flask_client"].keycloak
    monkeypatch.setattr(client, "authorize_access_token", lambda *a, **kw: keycloak_token("bob", ["viewer"]))
    r = page.test_client().get("/setup/callback")
    assert r.status_code == 403


def test_callback_accepts_role_and_sets_session(page, monkeypatch):
    client = page.extensions["authlib.integrations.flask_client"].keycloak
    monkeypatch.setattr(client, "authorize_access_token", lambda *a, **kw: keycloak_token("alice", ["itl-runner-admin"]))
    c = page.test_client()
    r = c.get("/setup/callback")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/setup/")
    assert c.get("/setup/").status_code == 200


def test_logout_clears_session(page):
    c = page.test_client()
    set_user(c, ["itl-runner-admin"])
    r = c.get("/setup/logout")
    assert r.status_code == 302
    assert c.get("/setup/").status_code == 302


def test_missing_setting_refuses_to_start():
    with pytest.raises(RuntimeError, match="OIDC_CLIENT_SECRET"):
        appmod.create_app({
            "SESSION_SECRET": "x",
            "OIDC_ISSUER_URL": "https://sso.example.org/realms/example",
            "OIDC_CLIENT_ID": "c",
            "OIDC_CLIENT_SECRET": "",
            "PUBLIC_BASE_URL": "https://runners.example.org",
            "ALLOWED_ROLE": "itl-runner-admin",
        })


def admin(page):
    c = page.test_client()
    set_user(c, ["itl-runner-admin"])
    return c


def start(c):
    """Load the page and return (state, manifest) from the form GitHub receives."""
    body = c.get("/setup/").get_data(as_text=True)
    state = re.search(r'apps/new\?state=([^"]+)"', body).group(1)
    manifest = json.loads(html.unescape(re.search(r'name="manifest" value="([^"]+)"', body).group(1)))
    return state, manifest


def test_manifest_points_back_to_the_page(page):
    _, manifest = start(admin(page))
    assert manifest["redirect_url"] == "https://runners.example.org/setup/app-created"
    assert manifest["setup_url"] == "https://runners.example.org/setup/installed"
    assert manifest["default_permissions"] == {"organization_self_hosted_runners": "write"}


def test_full_roundtrip(page, store, github):
    c = admin(page)
    state, _ = start(c)
    r = c.get(f"/setup/app-created?code=abc123&state={state}")
    assert r.headers["Location"] == "https://github.com/apps/example-app/installations/new"
    assert "github_app_id" not in store.data  # ARC sees nothing until all three exist
    github.installations = [{"id": 7, "account": {"login": "Example-Org"}}]
    r = c.get("/setup/installed?installation_id=999&setup_action=install")
    assert r.headers["Location"].endswith("/setup/")
    assert b"Setup is complete" in c.get("/setup/").data
    assert store.data == {"github_app_id": "42", "github_app_installation_id": "7",
                          "github_app_private_key": KEY}


def test_not_installed_yet_offers_install(page, store, github):
    store.data = {"pending_app_id": "42", "pending_private_key": KEY, "pending_app_slug": "example-app"}
    github.installations = [{"id": 7, "account": {"login": "someone-else"}}]
    r = admin(page).get("/setup/")
    assert b"installations/new" in r.data
    assert "github_app_id" not in store.data


def test_wrong_state_is_rejected(page, store, github):
    c = admin(page)
    start(c)
    assert c.get("/setup/app-created?code=abc&state=forged").status_code == 400
    assert not store.patches and not github.calls


def test_code_cannot_alter_the_api_path(page, github):
    c = admin(page)
    state, _ = start(c)
    assert c.get(f"/setup/app-created?code=../x&state={state}").status_code == 400
    assert not github.calls


def test_app_under_other_owner_is_not_stored(page, store, github):
    github.owner = "someone-else"
    c = admin(page)
    state, _ = start(c)
    assert c.get(f"/setup/app-created?code=abc&state={state}").status_code == 502
    assert not store.patches


def test_existing_credentials_are_never_replaced(page, store, github):
    c = admin(page)
    state, _ = start(c)
    store.data = {"github_token": "x"}
    c.get(f"/setup/app-created?code=abc&state={state}")
    assert not store.patches and not github.calls


@pytest.mark.parametrize("path", ["/setup/app-created?code=a&state=b", "/setup/installed"])
def test_github_returns_require_login(page, path, github):
    assert page.test_client().get(path).headers["Location"].endswith("/setup/login")
    assert not github.calls


def test_login_returns_to_the_interrupted_step(page, monkeypatch):
    client = page.extensions["authlib.integrations.flask_client"].keycloak
    monkeypatch.setattr(client, "authorize_access_token", lambda *a, **kw: keycloak_token("alice", ["itl-runner-admin"]))
    c = page.test_client()
    c.get("/setup/app-created?code=a&state=b")
    assert c.get("/setup/callback").headers["Location"] == "/setup/app-created?code=a&state=b"


def test_repository_url_is_refused():
    with pytest.raises(RuntimeError, match="organization URL"):
        appmod.create_app({**CONFIG, "GITHUB_CONFIG_URL": "https://github.com/org/repo"}, store=FakeStore())
