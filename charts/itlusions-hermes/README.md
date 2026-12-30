# itlusions-hermes

Hermes Agent gateway for Kubernetes, with an optional web UI (port 9119) served by the same pod.

Full documentation: [docs/index.md](docs/index.md).

## What it deploys

- Gateway `Deployment`: messaging, cron and, with `webapp.enabled`, the web UI.
- `NetworkPolicy`: nothing connects in; with the web UI on, only `networkPolicy.ingressFrom` reaches it.
- A `PersistentVolumeClaim` mounted at `/opt/data` and a `ServiceAccount` without token mount. With the web UI on, a `Service` and an optional `Ingress`.

The image is pinned by tag and digest (`nousresearch/hermes-agent:v1.1.2`).

## Trust boundary

With `webapp.enabled` the web UI runs **inside the gateway process**. It shares that pod's memory, volume,
keys and, with federation, the loopback token proxy. **Whoever gets past the sign-in controls the agent**,
and a flaw in the web UI is a flaw in the agent. Behind an internet-facing ingress, only the sign-in stands
between the internet and the agent. There is no separate, lower-privileged web pod.

- Keep `webapp.enabled` off unless you need it, and prefer a private address.
- Restrict sign-in to the owner; see [2.3](docs/2-configuration/2.3-keycloak-sign-in.md).
- `networkPolicy.ingressFrom` should name only your ingress controller.

## Values

| Value | Default | Meaning |
|---|---|---|
| `webapp.enabled` | `false` | The gateway serves the web UI. Needs a sign-in and an address. |
| `webapp.port` | `9119` | Container port. |
| `webapp.publicUrl` | `""` | Address users open. Empty: `https://<ingress.host>` when the ingress is on. |
| `webapp.trustedProxies` | `[]` | IPs or CIDRs of your reverse proxy. |
| `auth.oidc.issuer`, `auth.oidc.clientId` | `""` | Keycloak sign-in: a public PKCE (S256) client. |
| `auth.existingSecret` | `""` | Sign-in secret, used with `webapp.enabled`. |
| `existingSecret` | `""` | API keys and other environment variables. |
| `anthropicFederation.enabled` | `false` | Call Claude with the SPIFFE identity, without an API key. See [2.4](docs/2-configuration/2.4-claude-without-api-key.md). |
| `anthropicFederation.federationRuleId`, `.organizationId`, `.serviceAccountId`, `.workspaceId` | `""` | IDs from the Claude Console. |
| `anthropicFederation.model` | `claude-sonnet-5-6` | Model Hermes uses. |
| `profile.enabled` | `false` | Agent profile from a git repository, with plugins. See [2.5](docs/2-configuration/2.5-profile-and-claude-code.md). |
| `tools.claudeCode.enabled` | `false` | Install Claude Code on the data volume, at `tools.claudeCode.version`. |
| `networkPolicy.enabled` | `true` | Restrict incoming traffic. |
| `networkPolicy.ingressFrom` | `[]` | Peers allowed to reach the web UI. Required with the ingress. |

All values: [2.2](docs/2-configuration/2.2-values-reference.md).

## Sign-in

The web UI is not served without a sign-in provider, and the pod then stays unready:

- Keycloak: see `examples/keycloak.yaml`. Redirect URI: `https://<ingress.host>/auth/callback`.
- Username and password: see `examples/password.yaml`.

Changing a secret does not restart the pod. Run `kubectl rollout restart` after it.

## Install

```
helm upgrade --install hermes ./charts/itlusions-hermes -f <values.yaml>
```

Without an ingress: `kubectl port-forward svc/<release>-itlusions-hermes 9119:9119`.

## Upgrade from 0.1.x

0.2.0 removes the separate dashboard. `dashboard.enabled=true` fails the render, so old values cannot drop
the web UI without a word.

| 0.1.x | 0.2.0 |
|---|---|
| `dashboard.enabled` | `webapp.enabled` |
| `dashboard.port` | `webapp.port` |
| `dashboard.publicUrl` | `webapp.publicUrl` |
| `dashboard.resources` | none; the web UI uses `resources` of the gateway |
| Service `<fullname>-dashboard` | Service `<fullname>` |

- Set `webapp.trustedProxies`, or the session cookie has no `Secure` flag.
- `auth.*`, `ingress.*`, `service.*` and `networkPolicy.ingressFrom` keep their names.
- The default memory limit (1Gi) now covers the web UI too. Memory use with it on was not measured.
- Upgrade with `--reset-values` and your own values file; `--reuse-values` does not pick up the new defaults.
- Anything that used the old Service or Deployment name (port-forwards, routes, monitoring) needs the new one.

The upgrade from a 0.1.x release was not tested.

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

- The web UI shares the agent's pod and process; see [Trust boundary](#trust-boundary).
- Hermes is single-owner. Everyone who signs in acts as the same agent and gets its terminal.
- `/api/status` answers without sign-in, also through the ingress: version, sign-in providers and component health.
- The gateway container starts as root (the image needs it) and drops to uid 10000.

## Caveats

- One replica with `Recreate`: every restart or upgrade stops messaging and the web UI for a while.
- Readiness also checks the web UI. When it fails, the pod leaves the Service; there is no liveness probe.
- The first start downloads default plugins, so the gateway needs outbound internet access.
