# itlusions-argocd

Wrapper chart for Argo CD on the ITlusions cluster. It installs the upstream `argo-cd` chart (pinned to 10.19.1) and adds the ITlusions configuration: Keycloak OIDC through the `itlusions` realm, claim-based RBAC, and the Keycloak clients.

The access model is described in `ITL.K8s/docs/3-authentication/3.8-claim-based-access.md`.

## What the chart creates

- Argo CD (through the `argo-cd` dependency), with `configs.cm.oidc.config` pointing at `https://sts.itlusions.com/realms/itlusions`.
- RBAC in `configs.rbac`: the `argocd_roles` claim is matched to `admin`, `developer` and `viewer`, which map to the Argo CD roles `role:admin`, `role:developer` and `role:readonly`.
- The Keycloak clients `argocd` and `argocd-cli` are defined in the realm config in `ITL.Helm.Charts` (`charts/itlusions-keycloak/files/realm-config/itlusions-shared.yaml`), not in this chart. The chart's setup Job checks that they exist.
- A Traefik `IngressRoute` for `argocd.itlusions.nl`, plus `argocd.itlusions.com` redirected to the `.nl` host by the `redirect-to-nl` Middleware.
- A cert-manager `Certificate` for both hostnames, issued by `letsencrypt-issuer`.

## Token roles per client

`fullScopeAllowed` is off on all Argo CD clients, so a token carries only the `argocd` client roles that the user holds and the client may pass:

| Client | Roles it can carry |
| --- | --- |
| `argocd` (web UI) | `admin`, `developer`, `viewer` (its own roles) |
| `argocd-cli` | `admin`, `developer`, `viewer` |
| `argocd-read` | `viewer` |
| `argocd-write` | `developer` |
| `argocd-admin` | `admin` |

The `argocd-roles` client scope maps no roles, because a mapping there applies to every client that has the scope. `viewer` maps to `role:readonly`, which also allows restarting Deployments.

## What the chart does not create

- The Keycloak clients, realm roles, composites and the `argocd-roles` client scope. These are defined in the realm config in `ITL.Helm.Charts` (`charts/itlusions-keycloak/files/realm-config/itlusions-shared.yaml`).
- The client secret. Create the Secret `argocd-oidc-secret` (key `clientSecret`) in both the `itl-keycloak` and `argocd` namespaces before installing.

## Install

The upstream chart expects the release name `argocd`, so the Argo CD services are named `argocd-server`:

```sh
helm upgrade --install argocd ./charts/itlusions-argocd -n argocd --create-namespace
```

## Status

- Lint and template rendering pass locally.
- Not verified against the live cluster. The `KeycloakOIDCClient` shape matches `itlusions-headscale`, but the `argocd-cli` client has no `auth` block, which assumes a public client.
- The RBAC `policy.csv` keeps the role definitions from the old `ITL.ArgoCD` chart. The GitHub team mappings and `role:org-admin` are dropped, because nothing in this chart maps to them. Not reviewed yet.
- `policy.default` is empty, so a user without an `argocd_roles` value gets no access. The old chart defaulted to `role:readonly`. This is a deliberate change.
- Not ported from `ITL.ArgoCD`: GitHub/Dex login, local users, and the `argocd-keycloak-client-secret` Secret. The setup Job replaces the old Keycloak setup job, and checks rather than creates by default.
