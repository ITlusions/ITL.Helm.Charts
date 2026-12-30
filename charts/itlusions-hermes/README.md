# itlusions-hermes

Hermes Agent gateway for Kubernetes, with an optional dashboard (port 9119) in a separate pod.

Full documentation: [docs/index.md](docs/index.md).

## What it deploys

- Gateway `Deployment`: messaging and cron. Serves no web UI.
- Dashboard `Deployment` (optional): `hermes dashboard`, non-root, no capabilities. Runs on the same node as the gateway because they share the volume.
- `NetworkPolicy`: nothing connects to the gateway; only `networkPolicy.ingressFrom` reaches the dashboard.
- A `PersistentVolumeClaim` mounted at `/opt/data`, a `ServiceAccount` without token mount, and with the dashboard on a `Service` and optional `Ingress`.

The image is pinned by tag and digest (`nousresearch/hermes-agent:v1.1.2`).

## Values

| Value | Default | Meaning |
|---|---|---|
| `dashboard.enabled` | `false` | Run the web UI. |
| `dashboard.port` | `9119` | Dashboard port. |
| `dashboard.publicUrl` | `""` | Address users open. Empty: `https://<ingress.host>` when the ingress is on. |
| `auth.oidc.issuer`, `auth.oidc.clientId` | `""` | Keycloak sign-in: a public PKCE (S256) client. |
| `auth.existingSecret` | `""` | Sign-in secret, dashboard only. |
| `existingSecret` | `""` | API keys, both pods. |
| `anthropicFederation.enabled` | `false` | Call Claude with the SPIFFE identity, without an API key. See [2.4](docs/2-configuration/2.4-claude-without-api-key.md). |
| `anthropicFederation.federationRuleId`, `.organizationId`, `.serviceAccountId`, `.workspaceId` | `""` | IDs from the Claude Console. |
| `anthropicFederation.model` | `claude-sonnet-5-6` | Model Hermes uses. |
| `networkPolicy.enabled` | `true` | Restrict incoming traffic. |
| `networkPolicy.ingressFrom` | `[]` | Peers allowed to reach the dashboard. Required with the ingress. |

## Webapp (served by the gateway)

`webapp.enabled` makes the gateway serve the newer web UI on port 9119. It is off by default, needs a sign-in (`auth`) and an address (`webapp.publicUrl` or the ingress host), and cannot be combined with `dashboard.enabled`. Set `webapp.trustedProxies` to your ingress controller's pod CIDR.

The UI then shares a pod with the agent, its data and its keys. The chart does not yet route to it: the Service, Ingress and NetworkPolicy still target the dashboard only, so with `networkPolicy.enabled` nothing can connect.

## Sign-in

The dashboard does not start without a sign-in provider:

- Keycloak: see `examples/keycloak.yaml`. Redirect URI: `https://<ingress.host>/auth/callback`.
- Username and password: see `examples/password.yaml`.

Changing a secret does not restart the pods. Run `kubectl rollout restart` after it.

## Install

```
helm upgrade --install hermes ./charts/itlusions-hermes -f <values.yaml>
```

Without an ingress: `kubectl port-forward svc/<release>-itlusions-hermes-dashboard 9119:9119`.

## Workload identity (SPIFFE)

With `spiffe.enabled=true` the gateway pod gets the identity
`spiffe://<trust-domain>/ns/<namespace>/sa/<serviceaccount>`, and a `spiffe-helper` sidecar keeps a
short-lived JWT-SVID in `/spiffe/jwt_svid.token` (`$SPIFFE_JWT_SVID_FILE`). See `examples/spiffe.yaml`.

Needs SPIRE with its CRDs and CSI driver, and Kubernetes 1.29 or newer (native sidecar).

Use the token in one of two ways:

1. **Directly.** A service that verifies SPIRE tokens checks signature, issuer, audience and the exact SPIFFE ID:

   ```
   curl -H "Authorization: Bearer $(cat $SPIFFE_JWT_SVID_FILE)" https://<service>
   ```

2. **Through Keycloak.** Exchange it for an access token with the JWT authorization grant
   (`spiffe.audience` = the realm URL). Keycloak only allows this for a confidential client, so a
   client secret is still needed:

   ```
   curl https://<keycloak-host>/realms/<realm>/protocol/openid-connect/token \
     -d grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer \
     -d assertion="$(cat $SPIFFE_JWT_SVID_FILE)" \
     -d client_id=<client-id> -d client_secret="$<SECRET_VARIABLE>"
   ```

Anything the agent's terminal can run can read this token. Grant the identity only what it needs, and
match the full SPIFFE ID, never only the trust domain: a cluster-wide default registration may give
other pods an identity in the same domain.

## Security limits

- The split keeps the gateway unreachable and the dashboard unprivileged. It does not isolate data: both pods use the same volume, with the same keys, memory and sessions.
- Hermes is single-owner. Everyone who signs in acts as the same agent and gets its terminal. Restrict the Keycloak client to the owner.
- The gateway container starts as root (the image needs it) and drops to uid 10000.

## Caveats

- `hermes dashboard` is deprecated upstream in favour of the Webapp that the gateway serves itself. A later image may remove it.
- The dashboard cannot start, stop or restart the gateway, and may report it as not running, because they are separate pods.
- The first start downloads default plugins, so the gateway needs outbound internet access.
