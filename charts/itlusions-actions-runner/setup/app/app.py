"""Setup page for the Actions runner GitHub App.

Serves setup.html behind an OpenID Connect login (Keycloak). Only users with the
configured realm role may open it. All routes live under /setup.
"""
import base64
import json
import os

from authlib.integrations.flask_client import OAuth
from flask import Flask, abort, redirect, request, send_file, session, url_for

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


def create_app(config=None):
    cfg = {
        "SESSION_SECRET": os.environ.get("SESSION_SECRET", ""),
        "OIDC_ISSUER_URL": os.environ.get("OIDC_ISSUER_URL", ""),
        "OIDC_CLIENT_ID": os.environ.get("OIDC_CLIENT_ID", ""),
        "OIDC_CLIENT_SECRET": os.environ.get("OIDC_CLIENT_SECRET", ""),
        "PUBLIC_BASE_URL": os.environ.get("PUBLIC_BASE_URL", ""),
        "ALLOWED_ROLE": os.environ.get("ALLOWED_ROLE", ""),
        "SETUP_PAGE_PATH": os.environ.get("SETUP_PAGE_PATH", "setup.html"),
        "SESSION_COOKIE_SECURE": True,
    }
    if config:
        cfg.update(config)

    for key in ("SESSION_SECRET", "OIDC_ISSUER_URL", "OIDC_CLIENT_ID",
                "OIDC_CLIENT_SECRET", "PUBLIC_BASE_URL", "ALLOWED_ROLE"):
        if not cfg[key]:
            raise RuntimeError(f"missing required setting {key}")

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
        return cfg["PUBLIC_BASE_URL"].rstrip("/") + PREFIX + "/callback"

    def require_role(view):
        from functools import wraps

        @wraps(view)
        def wrapper(*args, **kwargs):
            user = session.get("user")
            if not user:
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
        session["user"] = {
            "name": (token.get("userinfo") or {}).get("preferred_username", ""),
            "claims": {"realm_access": claims.get("realm_access", {})},
        }
        return redirect(PREFIX + "/")

    @app.get(PREFIX + "/logout")
    def logout():
        session.clear()
        return redirect(PREFIX + "/login")

    @app.get(PREFIX + "/")
    @require_role
    def page():
        return send_file(cfg["SETUP_PAGE_PATH"], mimetype="text/html")

    @app.errorhandler(403)
    def forbidden(_):
        return ("Forbidden: your account does not have the required role.", 403)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
