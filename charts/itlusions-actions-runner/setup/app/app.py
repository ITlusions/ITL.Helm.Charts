"""Setup page for the Actions runner GitHub App.

Sets up the runner GitHub App behind an OpenID Connect login (Keycloak). Only users with the
configured realm role may open it. All routes live under /setup.
"""
import base64
import json
import os
import re
import secrets

import requests
from authlib.integrations.flask_client import OAuth
from flask import Flask, abort, redirect, render_template_string, request, session

import github_setup
from pages import PAGE

PREFIX = "/setup"


def has_role(claims, role):
    """True when the token's realm_access.roles contains role."""
    roles = (claims or {}).get("realm_access", {}).get("roles", [])
    return role in roles


def access_token_claims(token):
    """Payload of the access token.

    Keycloak puts realm_access in the access token only, not in the ID token or
    userinfo. The token comes straight from the token endpoint over TLS with
    client authentication, so its signature is not checked again here.
    """
    try:
        payload = token["access_token"].split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (KeyError, IndexError, ValueError):
        return {}


def org_from_url(url):
    """Organization name from an organization URL; repository URLs are not supported."""
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/?", url)
    if not m:
        raise RuntimeError("GITHUB_CONFIG_URL must be an organization URL")
    return m.group(1)


def create_app(config=None, store=None):
    cfg = {
        "SESSION_SECRET": os.environ.get("SESSION_SECRET", ""),
        "OIDC_ISSUER_URL": os.environ.get("OIDC_ISSUER_URL", ""),
        "OIDC_CLIENT_ID": os.environ.get("OIDC_CLIENT_ID", ""),
        "OIDC_CLIENT_SECRET": os.environ.get("OIDC_CLIENT_SECRET", ""),
        "PUBLIC_BASE_URL": os.environ.get("PUBLIC_BASE_URL", ""),
        "ALLOWED_ROLE": os.environ.get("ALLOWED_ROLE", ""),
        "GITHUB_CONFIG_URL": os.environ.get("GITHUB_CONFIG_URL", ""),
        "SECRET_NAME": os.environ.get("SECRET_NAME", ""),
        "SECRET_NAMESPACE": os.environ.get("SECRET_NAMESPACE", ""),
        "APP_NAME": os.environ.get("APP_NAME", ""),
        "SESSION_COOKIE_SECURE": True,
    }
    if config:
        cfg.update(config)

    for key in ("SESSION_SECRET", "OIDC_ISSUER_URL", "OIDC_CLIENT_ID",
                "OIDC_CLIENT_SECRET", "PUBLIC_BASE_URL", "ALLOWED_ROLE",
                "GITHUB_CONFIG_URL", "APP_NAME"):
        if not cfg[key]:
            raise RuntimeError(f"missing required setting {key}")

    org = org_from_url(cfg["GITHUB_CONFIG_URL"])
    if store is None:
        if not (cfg["SECRET_NAME"] and cfg["SECRET_NAMESPACE"]):
            raise RuntimeError("missing required setting SECRET_NAME or SECRET_NAMESPACE")
        store = github_setup.SecretStore(
            cfg["SECRET_NAMESPACE"], cfg["SECRET_NAME"],
            os.environ["KUBERNETES_SERVICE_HOST"], os.environ.get("KUBERNETES_SERVICE_PORT", "443"))
    base_url = cfg["PUBLIC_BASE_URL"].rstrip("/") + PREFIX

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=cfg["SESSION_SECRET"],
        SESSION_COOKIE_SECURE=cfg["SESSION_COOKIE_SECURE"],
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PREFERRED_URL_SCHEME="https",
    )

    oauth = OAuth(app)
    oauth.register(
        name="keycloak",
        client_id=cfg["OIDC_CLIENT_ID"],
        client_secret=cfg["OIDC_CLIENT_SECRET"],
        server_metadata_url=cfg["OIDC_ISSUER_URL"].rstrip("/") + "/.well-known/openid-configuration",
        client_kwargs={"scope": "openid profile email"},
    )

    def redirect_uri():
        return base_url + "/callback"

    def require_role(view):
        from functools import wraps

        @wraps(view)
        def wrapper(*args, **kwargs):
            user = session.get("user")
            if not user:
                # Come back here after login, e.g. with the code GitHub just sent.
                session["next"] = request.full_path.rstrip("?")
                return redirect(PREFIX + "/login")
            if not has_role(user.get("claims"), cfg["ALLOWED_ROLE"]):
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    @app.get(PREFIX + "/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get(PREFIX + "/login")
    def login():
        return oauth.keycloak.authorize_redirect(redirect_uri())

    @app.get(PREFIX + "/callback")
    def callback():
        token = oauth.keycloak.authorize_access_token()
        claims = access_token_claims(token)
        if not has_role(claims, cfg["ALLOWED_ROLE"]):
            abort(403)
        target = session.pop("next", "")
        session["user"] = {
            "name": (token.get("userinfo") or {}).get("preferred_username", ""),
            "claims": {"realm_access": claims.get("realm_access", {})},
        }
        return redirect(target if target.startswith(PREFIX + "/") else PREFIX + "/")

    @app.get(PREFIX + "/logout")
    def logout():
        session.clear()
        return redirect(PREFIX + "/login")

    def render(state, data=None, error="", code=200):
        csrf = manifest = install_url = ""
        if state == "empty":
            csrf = session["csrf"] = session.get("csrf") or secrets.token_urlsafe(24)
            manifest = json.dumps({
                "name": cfg["APP_NAME"][:34],
                "url": cfg["GITHUB_CONFIG_URL"],
                "redirect_url": base_url + "/app-created",
                "setup_url": base_url + "/installed",
                "public": False,
                "default_permissions": {"organization_self_hosted_runners": "write"},
            })
        elif state == "created":
            install_url = f"https://github.com/apps/{data['pending_app_slug']}/installations/new"
        return render_template_string(PAGE, org=org, state=state, error=error, csrf=csrf,
                                      manifest=manifest, install_url=install_url), code

    @app.get(PREFIX + "/")
    @require_role
    def page():
        data = store.read()
        state = github_setup.status(data)
        if state == "created" and github_setup.finish_installation(store, data, org):
            state = "configured"
        return render(state, data)

    @app.get(PREFIX + "/app-created")
    @require_role
    def app_created():
        csrf = session.get("csrf", "")
        if not csrf or not secrets.compare_digest(csrf, request.args.get("state", "")):
            abort(400)
        code = request.args.get("code", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", code):
            abort(400)
        # Never replace credentials that are already there.
        if github_setup.status(store.read()) != "empty":
            return redirect(PREFIX + "/")
        github_setup.convert_manifest(store, code, org)
        session.pop("csrf")
        data = store.read()
        return redirect(f"https://github.com/apps/{data['pending_app_slug']}/installations/new")

    @app.get(PREFIX + "/installed")
    @require_role
    def installed():
        # The installation_id in the URL is not trusted; page() asks GitHub.
        return redirect(PREFIX + "/")

    @app.errorhandler(requests.RequestException)
    @app.errorhandler(ValueError)
    def failed(error):
        app.logger.error("setup step failed: %s", error)
        return render("error", error=f"The setup step failed: {error}", code=502)

    @app.errorhandler(403)
    def forbidden(_):
        return ("Forbidden: your account does not have the required role.", 403)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
