# itlusions-hermes

Hermes Agent gateway for Kubernetes, with the optional browser Webapp it serves (port 9120).

## What it deploys

- A `Deployment` running `hermes gateway run`. Single replica, `Recreate` strategy.
- An init container that writes the `webapp.*` settings to `config.yaml`. Other settings in that file are left alone.
- A `PersistentVolumeClaim` mounted at `/opt/data` (config, sessions, memory, skills).
- A `ServiceAccount` without token mount. With the Webapp on: a `Service` (ClusterIP, port 9120) and an optional `Ingress`.

The image is pinned by tag and digest (`nousresearch/hermes-agent:v1.1.1`).

## Values

| Value | Default | Meaning |
|---|---|---|
| `webapp.enabled` | `false` | Serve the Webapp. Off means gateway only (messaging, cron). |
| `webapp.port` | `9120` | Port the gateway listens on. |
| `webapp.publicUrl` | `""` | Address users open. Empty: `https://<ingress.host>` when the ingress is on. |
| `auth.oidc.issuer`, `auth.oidc.clientId` | `""` | Keycloak sign-in: a public PKCE (S256) client. |
| `auth.existingSecret` | `""` | Secret with environment variables (API keys, password sign-in). |

## Sign-in

The Webapp does not serve without a sign-in provider, so set one together with `webapp.enabled=true`:

- Keycloak: see `examples/keycloak.yaml`. Redirect URI: `https://<ingress.host>/auth/callback`.
- Username and password: see `examples/password.yaml`.

Changing the secret does not restart the pod. Run `kubectl rollout restart` after it.

## Install

```
helm upgrade --install hermes ./charts/itlusions-hermes -f <values.yaml>
```

Without an ingress: `kubectl port-forward svc/<release>-itlusions-hermes 9120:9120`.

## Caveats

- Hermes is single-owner. Everyone who signs in acts as the same agent, with its memory and terminal. Restrict the Keycloak client to the owner.
- The image starts as root and drops to uid 10000, so `runAsNonRoot` is not set on the main container and a few capabilities are added.
- With the Webapp off there is no health probe.
- The first start downloads default plugins, so the pod needs outbound internet access.
