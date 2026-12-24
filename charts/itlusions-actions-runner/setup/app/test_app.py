"""Tests for the setup page app. Run with pytest from setup/app/."""
import base64
import json
import pathlib

import pytest

import app as appmod

HTML = "<html><body>setup</body></html>"


@pytest.fixture
def page(tmp_path, monkeypatch):
    p = tmp_path / "setup.html"
    p.write_text(HTML, encoding="utf-8")
    cfg = {
        "SESSION_SECRET": "test-secret-value-0123456789",
        "OIDC_ISSUER_URL": "https://sso.example.org/realms/example",
        "OIDC_CLIENT_ID": "itl-runner-setup",
        "OIDC_CLIENT_SECRET": "test-client-secret",
        "PUBLIC_BASE_URL": "https://runners.example.org",
        "ALLOWED_ROLE": "itl-runner-admin",
        "SETUP_PAGE_PATH": str(p),
        "SESSION_COOKIE_SECURE": False,  # test client is plain http
    }
    flask_app = appmod.create_app(cfg)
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
    assert b"setup" in r.data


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


def test_missing_setting_refuses_to_start(tmp_path):
    with pytest.raises(RuntimeError, match="OIDC_CLIENT_SECRET"):
        appmod.create_app({
            "SESSION_SECRET": "x",
            "OIDC_ISSUER_URL": "https://sso.example.org/realms/example",
            "OIDC_CLIENT_ID": "c",
            "OIDC_CLIENT_SECRET": "",
            "PUBLIC_BASE_URL": "https://runners.example.org",
            "ALLOWED_ROLE": "itl-runner-admin",
        })
