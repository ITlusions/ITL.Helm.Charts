# itlusions-hermes

Hermes Agent gateway for Kubernetes, with an optional dashboard (port 9119) in a separate pod.

## What it deploys

- Gateway `Deployment`: messaging and cron. Serves no web UI.
- Dashboard `Deployment` (optional): `hermes dashboard`, non-root, no capabilities. Runs on the same node as the gateway because they share the volume.
- `NetworkPolicy`: nothing connects to the gateway; only `networkPolicy.ingressFrom` reaches the dashboard.
- A `PersistentVolumeClaim` mounted at `/opt/data`, a `ServiceAccount` without token mount, and with the dashboard on a `Service` and optional `Ingress`.

The image is pinned by tag and digest (`nousresearch/hermes-agent:v1.1.1`).

## Values

| Value | Default | Meaning |
|---|---|---|
| `dashboard.enabled` | `false` | Run the web UI. |
| `dashboard.port` | `9119` | Dashboard port. |
| `dashboard.publicUrl` | `""` | Address users open. Empty: `https://<ingress.host>` when the ingress is on. |
| `auth.oidc.issuer`, `auth.oidc.clientId` | `""` | Keycloak sign-in: a public PKCE (S256) client. |
| `auth.existingSecret` | `""` | Sign-in secret, dashboard only. |
| `existingSecret` | `""` | API keys, both pods. |
| `networkPolicy.enabled` | `true` | Restrict incoming traffic. |
| `networkPolicy.ingressFrom` | `[]` | Peers allowed to reach the dashboard. Required with the ingress. |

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

## Security limits

- The split keeps the gateway unreachable and the dashboard unprivileged. It does not isolate data: both pods use the same volume, with the same keys, memory and sessions.
- Hermes is single-owner. Everyone who signs in acts as the same agent and gets its terminal. Restrict the Keycloak client to the owner.
- The gateway container starts as root (the image needs it) and drops to uid 10000.

## Caveats

- `hermes dashboard` is deprecated upstream in favour of the Webapp that the gateway serves itself. A later image may remove it.
- The dashboard cannot start, stop or restart the gateway, and may report it as not running, because they are separate pods.
- The first start downloads default plugins, so the gateway needs outbound internet access.
