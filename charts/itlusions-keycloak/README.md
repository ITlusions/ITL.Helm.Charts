# Keycloak Multi-Tenant Helm Chart

This Helm chart deploys a production-ready, multi-tenant [Keycloak](https://www.keycloak.org/) cluster on Kubernetes. It is designed to provide secure, scalable, and highly available identity and access management for multiple tenants (realms) using a single Keycloak deployment.

## Features

- **Multi-Tenant Support:** Manage multiple realms (tenants) within a single Keycloak instance.
- **External PostgreSQL Integration:** Connects Keycloak to an external PostgreSQL database for reliable data storage.
- **Automated TLS with cert-manager:** Integrates with cert-manager and Let’s Encrypt to automatically provision and renew TLS certificates for secure HTTPS access.
- **Flexible Hostname/DNS Configuration:** Supports custom hostnames and multiple DNS names for SSO endpoints (e.g., `auth.example.com`, `login.example.com`).
- **Ingress Integration:** Easily expose Keycloak via your preferred ingress controller (e.g., Traefik, NGINX) with configurable ingress class.
- **Secure Secret Management:** Database credentials and admin credentials are stored securely in Kubernetes Secrets, generated and managed by the chart.
- **Customizable:** All Keycloak, database, and ingress settings are configurable via `values.yaml`.

## Prerequisites

- Kubernetes 1.20+
- Helm 3.0+
- [cert-manager](https://cert-manager.io/) (for automated TLS)
- An external PostgreSQL database (or managed Postgres service)
- An ingress controller (e.g., Traefik, NGINX)

## Installation

To install the chart, use the following command:

```bash
helm install <release-name> .
```

Replace `<release-name>` with your desired release name.

## Configuration

Configure tenants and Keycloak settings in your `values.yaml`. Example:

```yaml
keycloak:
  name: mytenant
  instances: 2
  db:
    vendor: postgres
    host: mytenant-postgres
    usernameSecret:
      name: keycloak-db-secret
      key: username
    passwordSecret:
      name: keycloak-db-secret
      key: password
  http:
    tlsSecret: mytenant-tls
  hostname:
    hostname: auth.example.com
  proxy:
    headers: xforwarded
  externalAccess:
    enabled: true

certificate:
  additionalDnsNames:
    - login.example.com
    - sso.example.com
```

You can override these values by specifying them in a `values.yaml` file or directly in the command line using `--set`.

## Accessing Keycloak

After deployment, retrieve the initial admin credentials:

```bash
kubectl get secret <release-name>-<tenant-name>-initial-admin -o jsonpath="{.data.username}" | base64 --decode
kubectl get secret <release-name>-<tenant-name>-initial-admin -o jsonpath="{.data.password}" | base64 --decode
```

Access the Keycloak admin console at:  
`https://<your-configured-hostname>/admin/`

## Uninstalling the Chart

To uninstall the chart, use the following command:

```bash
helm uninstall <release-name>
```

## Keycloak config automation (`keycloakConfig`)

Added 2026-10-23 to unblock the Operator's `KeycloakOIDCClient` CRD (used by `ITL.Headscale`/`ITL.Headscale.UI` and others) - that CRD needs the `client-admin-api:v2` feature enabled (`keycloak.features.enabled`, set by default in this chart's `values.yaml`) and a persistent admin service-account credential to call Keycloak's own admin REST API with.

A `post-install,post-upgrade` Helm hook Job (`templates/keycloak-config-job.yaml`, gated by `keycloakConfig.enabled`) manages four master-realm identities and applies realm-wide config, idempotently **and self-healingly** - every run re-authenticates and verifies each identity it manages still actually works against live Keycloak, not just that its Secret exists, so one deleted or reset directly in the console gets fixed on the next `helm upgrade` instead of leaving a stale, silently-broken Secret behind:

- **`<standardAdmin.secretName>`** (default `<crName>-standard-admin`) - a persistent, human-loginable master-realm admin user (`keycloakConfig.standardAdmin.username`, default `itl-admin`). Unlike the one-time initial-admin bootstrap user below, this one never self-disables - it's the durable root of trust the Job re-authenticates as on every run, and the account a human should actually keep using to log into the console day to day.
- **`<breakglass.secretName>`** (default `<crName>-breakglass`) - an emergency-only master-realm admin (`keycloakConfig.breakglass.username`, default `itl-breakglass`), created **disabled**. Enable it by hand (console or `kcadm.sh`) only if the standard admin account is itself unavailable, then disable it again afterwards - the Job creates it once and never touches its enabled state or password again.
- **`<crName>-admin`** - the general-automation service-account client (`itl-keycloak-admin-service`), scoped to `realm-admin` on `itlusions-realm` specifically, **not** a global master superadmin. This is what the Operator's `client-admin-api:v2` controller and the `apply-realm-config` step authenticate with.
- **`<kccli.secretName>`** (default `<crName>-kccli`) - a second, dedicated service-account client (`itl-keycloak-kccli`) for the `itlc` CLI's own admin operations, kept separate from the general automation client above so the two have their own identity and audit trail. Same narrow scope.

Steps, in order:

1. **`read-bootstrap-creds`** (kubectl image) - reads whatever of the above already exist (plus the one-time `<crName>-initial-admin`), for step 2 to try.
2. **`reconcile-identities`** (official Keycloak image, `kcadm.sh`) - authenticates as the standard-admin user if its stored password works; falls back to the one-time initial-admin bootstrap credentials otherwise (only possible on a fresh install, or if the standard-admin user hasn't been created yet - see [Keycloak's bootstrap-admin docs](https://www.keycloak.org/operator/advanced-configuration)); exits with a clear error if neither works. Then ensures all four identities above exist and their stored secrets/passwords actually authenticate, (re)creating or resetting whatever doesn't.
3. **`write-identity-secrets`** (kubectl image) - applies (create-or-update) whichever Secrets step 2 produced.
4. **`apply-realm-config`** ([`keycloak-config-cli`](https://github.com/adorsys/keycloak-config-cli)) - applies `files/realm-config/itlusions-shared.yaml` idempotently: the `vpn-users`/`platform-admins`/`auditors` groups from [`ITL.K8s`'s persona doc](https://github.com/ITlusions/ITL.K8s/blob/main/docs/3-authentication/3.4-personas-and-roles.md), a `headplane-role` client scope, and (added 2026-10-30 for `ITL.Identity.Spire` Phase 2) the `spire-trust` identity provider plus the `svid-toggle-demo-workload-exchange` client that exchanges a SPIRE JWT-SVID for a Keycloak access token via RFC 7523 JWT Authorization Grant - see [`ITL.Identity.Spire/docs/1-operations/1.4-keycloak-token-exchange.md`](https://github.com/ITlusions/ITL.Identity.Spire/blob/main/docs/1-operations/1.4-keycloak-token-exchange.md) for why that grant type, not `token-exchange`, is the real mechanism on this Keycloak version, and for the one credential-handling step still pending a human to finish live verification.

The file also defines the `hermes` client, the role `hermes.access`, the group `/hermes/access` and a login flow for that client only. See the [config Job guide](docs/2-chart/2.4-config-job.md#hermes-dashboard-client).

**Deliberately out of scope**: per-app OIDC clients (headscale, headplane, itl-website, ...). Those stay owned by each app's own chart via its own `KeycloakOIDCClient` CR - this Job never gets RBAC into any namespace but its own.

### Recovering admin access

The one-time `<crName>-initial-admin` (`temp-admin`) bootstrap user self-disables in Keycloak permanently once any other master-realm admin exists - by design, so it can never be reused as a standing credential. That means it is **not** a recovery path once the standard-admin user has been created even once; it only helps on a genuinely fresh install.

If the standard-admin user's own stored password is ever lost or invalidated (e.g. someone changed it by hand in the console) **and** initial-admin is already gone, there is deliberately no fully-automated recovery - that would mean embedding some *other* standing admin credential, defeating the point. Recover with the one manual step below, then the Job's self-healing takes back over on the next `helm upgrade`:

1. Log into the Keycloak console with any working master-realm admin login (the break-glass account above, if it's been kept for this).
2. Reset the `keycloakConfig.standardAdmin.username` user's password (Users → that user → Credentials → Set password).
3. Store it yourself as `<standardAdmin.secretName>` (default `<crName>-standard-admin`), keys `username`/`password` - never hand the raw password to anything else, including an AI assistant, to do this step for you:
   ```
   kubectl -n <namespace> create secret generic <crName>-standard-admin \
     --from-literal=username=<standardAdmin.username> \
     --from-literal=password='<the new password>' \
     --dry-run=client -o yaml | kubectl apply -f -
   ```
4. Run `helm upgrade` - the Job verifies the new password, and self-heals the automation/kccli clients and break-glass user from there if they also need it.

If you find other, older temporary bootstrap clients in the `master` realm's client list (Keycloak flags these with a warning: "Temporary admin service account. Ensure it is replaced with a permanent admin service account as soon as possible.") left over from before this Job existed, they are safe to delete by hand once `<crName>-admin` and `<kccli.secretName>` are confirmed working - this Job never creates or depends on them.

### Known gap: `headplane-role` isn't attached to the `headplane` client automatically

See the comment block in `files/realm-config/itlusions-shared.yaml` - realm-wide default client scopes can silently replace the realm's existing defaults, so this chart deliberately doesn't force it. Attaching `headplane-role` to the `headplane` client is a manual `kcadm.sh` step, documented there. Separately, the claim this mapper produces (the group's bare name, e.g. `platform-admins`) doesn't match Headplane's expected role vocabulary (`admin`, `auditor`, etc.) - also unresolved, also documented there.

## Notes

- For advanced configuration, see the chart's `templates/` and `values.yaml`.
- This chart is suitable for production and development environments.
- For more details on Keycloak multi-tenancy, see the [Keycloak documentation](https://www.keycloak.org/documentation).

---
<br>


**Niels Weistra** at **n.weistra@itlusions.com**.

[![LinkedIn](https://img.shields.io/badge/LinkedIn-blue?logo=linkedin&logoColor=white)](https://nl.linkedin.com/in/nielswei)