# itlusions-hermes

Hermes Agent gateway with its web dashboard (port 9119), for Kubernetes.

## What it deploys

- A `Deployment` running `hermes gateway run` with `HERMES_DASHBOARD=1`, bound to `0.0.0.0`. Single replica, `Recreate` strategy.
- A `PersistentVolumeClaim` mounted at `/opt/data` (config, sessions, memory, skills).
- A `Service` (ClusterIP, port 9119), a `ServiceAccount` without token mount, and an optional `Ingress`.

The image is pinned by tag and digest (`nousresearch/hermes-agent:v2026.9.24`).

## Sign-in

The dashboard refuses to start on a non-loopback address without a sign-in provider. This chart binds to `0.0.0.0`, so the pod stays down until one is set:

- Keycloak: `auth.oidc.issuer` and `auth.oidc.clientId` (self-hosted OIDC, public PKCE S256 client).
- Token only: a secret named by `auth.existingSecret` with `HERMES_DASHBOARD_SESSION_TOKEN`.

Values for the Keycloak issuer and client come from the release. The chart has no defaults for them.

## Install

```
helm upgrade --install hermes ./charts/itlusions-hermes -f examples/keycloak.yaml
```

Without an ingress, reach the dashboard with `kubectl port-forward svc/<release>-itlusions-hermes 9119:9119`. Sign-in is still required.

## Caveats

- The standalone dashboard (`HERMES_DASHBOARD=1`) is deprecated upstream and slated for removal. The supported surface is the gateway Webapp on port 9120. This chart does not expose 9120 yet.
- Hermes is single-owner. Everyone who passes sign-in acts as the same agent, with its memory and terminal. Restrict the Keycloak client to the owner.
- `securityContext` does not set `runAsNonRoot` or `readOnlyRootFilesystem`, because the image's user and write paths are not verified yet.
