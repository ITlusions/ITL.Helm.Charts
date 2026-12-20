"""Local, cluster-free tests for files/scripts/reconcile_identities.py.

Run with: python -m pytest scripts/test_reconcile_identities.py
(or just: python scripts/test_reconcile_identities.py)

Mocks urllib.request.urlopen so these exercise the real parsing/decision
logic against realistic Keycloak Admin REST responses, without touching a
cluster or any credential. This is exactly the kind of bug these tests
would have caught before it ever reached a live Job: the previous
kcadm.sh + grep/sed implementation had no equivalent, cluster-free way to
test its JSON scraping at all.
"""
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

MODULE_PATH = Path(__file__).resolve().parent.parent / "files" / "scripts" / "reconcile_identities.py"
spec = importlib.util.spec_from_file_location("reconcile_identities", MODULE_PATH)
reconcile_identities = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reconcile_identities)


def fake_response(status=200, body=None, location=None):
    payload = json.dumps(body).encode() if body is not None else b""
    response = mock.MagicMock()
    response.status = status
    response.read.return_value = payload
    response.headers = {"Location": location} if location else {}
    response.__enter__.return_value = response
    return response


def http_error(status, body=""):
    return urllib.error.HTTPError(url="http://x", code=status, msg="", hdrs=None, fp=io.BytesIO(body.encode()))


class GenPasswordTests(unittest.TestCase):
    def test_length_and_charset(self):
        pw = reconcile_identities.gen_password(32)
        self.assertEqual(len(pw), 32)
        self.assertTrue(all(c.isalnum() for c in pw))

    def test_not_deterministic(self):
        self.assertNotEqual(reconcile_identities.gen_password(), reconcile_identities.gen_password())


class IdFromLocationTests(unittest.TestCase):
    def test_extracts_trailing_id(self):
        self.assertEqual(
            reconcile_identities.id_from_location("https://kc/admin/realms/master/users/abc-123"),
            "abc-123",
        )

    def test_handles_trailing_slash(self):
        self.assertEqual(
            reconcile_identities.id_from_location("https://kc/admin/realms/master/users/abc-123/"),
            "abc-123",
        )

    def test_none_input(self):
        self.assertIsNone(reconcile_identities.id_from_location(None))


class SharedFileTests(unittest.TestCase):
    def test_read_missing_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(reconcile_identities, "SHARED", tmp):
                self.assertIsNone(reconcile_identities.read_shared("nope"))

    def test_write_then_read_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(reconcile_identities, "SHARED", tmp):
                reconcile_identities.write_shared("out-x", "hello")
                self.assertEqual(reconcile_identities.read_shared("out-x"), "hello")


class ClientSecretExtractionTests(unittest.TestCase):
    """Reproduces the exact bug tonight's bash/kcadm implementation had:
    a single-object JSON response's "value" field must come back exactly,
    with no truncation, no stray characters, regardless of response shape."""

    def test_extracts_exact_secret_value_from_regenerate_response(self):
        kc = reconcile_identities.KeycloakClient("https://kc.example.com")
        kc.token = "tok"
        secret_value = "s3cr3t-value-without-surprises"
        with mock.patch("urllib.request.urlopen", return_value=fake_response(200, {"type": "secret", "value": secret_value})):
            status, body, _ = kc.post("/realms/master/clients/abc/client-secret")
        self.assertEqual(status, 200)
        self.assertEqual(body["value"], secret_value)
        # No embedded whitespace/newlines of any kind - a real JSON string
        # value never carries one unless it was actually part of the secret.
        self.assertNotIn("\n", body["value"])
        self.assertNotIn("\r", body["value"])


class VerifyClientCredentialsTests(unittest.TestCase):
    def test_returns_true_on_200(self):
        with mock.patch("urllib.request.urlopen", return_value=fake_response(200, {"access_token": "x"})):
            self.assertTrue(
                reconcile_identities.verify_client_credentials("https://kc.example.com", "my-client", "my-secret")
            )

    def test_returns_false_on_invalid_client_401(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(401, '{"error":"invalid_client"}')):
            self.assertFalse(
                reconcile_identities.verify_client_credentials("https://kc.example.com", "my-client", "wrong-secret")
            )


def dispatcher(client_uuid="client-uuid-1", sa_user_id="sa-user-1", role_already_assigned=False, secret_verifies=True, kc_admin_api_already_attached=False):
    """A URL-pattern-based fake urlopen for ensure_service_account_client's
    full call graph: client lookup, service-account-user lookup, the
    idempotent role check/assignment, the kc-admin-api scope check/attach,
    secret verification, and regeneration."""

    def side_effect(request, timeout=15):
        url = request.full_url
        method = request.get_method()

        if url.endswith("/protocol/openid-connect/token"):
            if secret_verifies:
                return fake_response(200, {"access_token": "x"})
            raise http_error(401, '{"error":"invalid_client"}')
        if "/clients?clientId=" in url and "itlusions-realm" not in url:
            return fake_response(200, [{"id": client_uuid}])
        if url.endswith("/clients?clientId=itlusions-realm"):
            return fake_response(200, [{"id": "itlusions-realm-client-uuid"}])
        if url.endswith("/clients?max=500"):
            return fake_response(200, [{"id": "itlusions-realm-client-uuid", "clientId": "itlusions-realm"}])
        if url.endswith("/service-account-user"):
            return fake_response(200, {"id": sa_user_id})
        if url.endswith("/role-mappings/clients/itlusions-realm-client-uuid") and method == "GET":
            existing = [{"name": name} for name in reconcile_identities.REALM_MANAGEMENT_ROLES] if role_already_assigned else []
            return fake_response(200, existing)
        if "/clients/itlusions-realm-client-uuid/roles/" in url:
            role_name = url.rsplit("/", 1)[-1]
            return fake_response(200, {"name": role_name, "id": f"role-id-{role_name}"})
        if "role-mappings/clients/itlusions-realm-client-uuid" in url and method == "POST":
            return fake_response(204)
        if url.endswith("/default-client-scopes") and method == "GET":
            existing = [{"name": "kc-admin-api"}] if kc_admin_api_already_attached else []
            return fake_response(200, existing)
        if url.endswith("/client-scopes") and method == "GET":
            return fake_response(200, [{"name": "kc-admin-api", "id": "kc-admin-api-scope-id"}])
        if "/default-client-scopes/" in url and method == "PUT":
            return fake_response(204)
        if "client-secret" in url and method == "POST":
            return fake_response(200, {"type": "secret", "value": "brand-new-secret"})
        raise AssertionError(f"unexpected request in test: {method} {url}")

    return side_effect


class EnsureServiceAccountClientTests(unittest.TestCase):
    def test_regenerates_when_stored_secret_fails_verification(self):
        kc = reconcile_identities.KeycloakClient("https://kc.example.com")
        kc.token = "tok"
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(reconcile_identities, "SHARED", tmp):
                reconcile_identities.write_shared("current-secret", "stale-secret")

                with mock.patch("urllib.request.urlopen", side_effect=dispatcher(secret_verifies=False)):
                    reconcile_identities.ensure_service_account_client(
                        kc, "my-service-client", "svc", "current-secret"
                    )

                self.assertEqual(reconcile_identities.read_shared("out-svc-id"), "my-service-client")
                self.assertEqual(reconcile_identities.read_shared("out-svc-secret"), "brand-new-secret")

    def test_skips_regeneration_when_stored_secret_still_works(self):
        kc = reconcile_identities.KeycloakClient("https://kc.example.com")
        kc.token = "tok"
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(reconcile_identities, "SHARED", tmp):
                reconcile_identities.write_shared("current-secret", "still-good-secret")

                with mock.patch("urllib.request.urlopen", side_effect=dispatcher(role_already_assigned=True, secret_verifies=True)):
                    reconcile_identities.ensure_service_account_client(
                        kc, "my-service-client", "svc", "current-secret"
                    )

                self.assertIsNone(reconcile_identities.read_shared("out-svc-id"))
                self.assertIsNone(reconcile_identities.read_shared("out-svc-secret"))

    def test_assigns_missing_role_even_when_secret_already_works(self):
        """The exact bug found live tonight: a client with a perfectly valid
        secret but a role assignment that silently never took, because the
        old implementation only ever checked/assigned it for a brand-new
        client. This must be (re-)checked on every run, for every client."""
        kc = reconcile_identities.KeycloakClient("https://kc.example.com")
        kc.token = "tok"
        assigned = []

        def side_effect(request, timeout=15):
            url = request.full_url
            method = request.get_method()
            if url.endswith("/protocol/openid-connect/token"):
                return fake_response(200, {"access_token": "x"})
            if "/clients?clientId=" in url and "itlusions-realm" not in url:
                return fake_response(200, [{"id": "client-uuid-1"}])
            if url.endswith("/clients?clientId=itlusions-realm"):
                return fake_response(200, [{"id": "itlusions-realm-client-uuid"}])
            if url.endswith("/clients?max=500"):
                return fake_response(200, [{"id": "itlusions-realm-client-uuid", "clientId": "itlusions-realm"}])
            if url.endswith("/service-account-user"):
                return fake_response(200, {"id": "sa-user-1"})
            if url.endswith("/role-mappings/clients/itlusions-realm-client-uuid") and method == "GET":
                return fake_response(200, [])  # no roles assigned yet - the bug
            if "/clients/itlusions-realm-client-uuid/roles/" in url:
                role_name = url.rsplit("/", 1)[-1]
                return fake_response(200, {"name": role_name, "id": f"role-id-{role_name}"})
            if "role-mappings/clients/itlusions-realm-client-uuid" in url and method == "POST":
                assigned.append(json.loads(request.data))
                return fake_response(204)
            if url.endswith("/default-client-scopes") and method == "GET":
                return fake_response(200, [{"name": "kc-admin-api"}])
            if "client-secret" in url and method == "POST":
                return fake_response(200, {"type": "secret", "value": "s"})
            raise AssertionError(f"unexpected request: {method} {url}")

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(reconcile_identities, "SHARED", tmp):
                reconcile_identities.write_shared("current-secret", "already-valid-secret")
                with mock.patch("urllib.request.urlopen", side_effect=side_effect):
                    reconcile_identities.ensure_service_account_client(
                        kc, "my-service-client", "svc", "current-secret"
                    )

        self.assertEqual(len(assigned), 1)
        assigned_names = {role["name"] for role in assigned[0]}
        self.assertEqual(assigned_names, set(reconcile_identities.REALM_MANAGEMENT_ROLES))


class EnsureDefaultClientScopeTests(unittest.TestCase):
    """Keycloak 26.8+ requires the "kc-admin-api" scope on the token for any
    admin REST call to succeed at all - missing it is the exact, hard-to-spot
    cause of a 401 on an otherwise fully correctly-scoped client, found live
    in this chart tonight."""

    def test_attaches_missing_scope(self):
        kc = reconcile_identities.KeycloakClient("https://kc.example.com")
        kc.token = "tok"
        attached = []

        def side_effect(request, timeout=15):
            url, method = request.full_url, request.get_method()
            if url.endswith("/default-client-scopes") and method == "GET":
                return fake_response(200, [])  # not attached yet
            if url.endswith("/client-scopes") and method == "GET":
                return fake_response(200, [{"name": "kc-admin-api", "id": "scope-id-1"}, {"name": "profile", "id": "scope-id-2"}])
            if url.endswith("/default-client-scopes/scope-id-1") and method == "PUT":
                attached.append(True)
                return fake_response(204)
            raise AssertionError(f"unexpected request: {method} {url}")

        with mock.patch("urllib.request.urlopen", side_effect=side_effect):
            reconcile_identities.ensure_default_client_scope(kc, "client-uuid-1", "kc-admin-api")

        self.assertEqual(attached, [True])

    def test_skips_when_already_attached(self):
        kc = reconcile_identities.KeycloakClient("https://kc.example.com")
        kc.token = "tok"

        def side_effect(request, timeout=15):
            url, method = request.full_url, request.get_method()
            if url.endswith("/default-client-scopes") and method == "GET":
                return fake_response(200, [{"name": "kc-admin-api"}])
            raise AssertionError(f"unexpected request: {method} {url} - should not need to look up or attach anything")

        with mock.patch("urllib.request.urlopen", side_effect=side_effect):
            reconcile_identities.ensure_default_client_scope(kc, "client-uuid-1", "kc-admin-api")


if __name__ == "__main__":
    unittest.main()
