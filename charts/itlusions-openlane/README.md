# itlusions-openlane

Openlane (theopenlane/core) compliance platform: the system of record for the ISO 27001 control register, evidence, reviews and approvals.

## What it deploys

- A CloudNativePG `Cluster` with two databases: `openlane` (primary) and `jobs` (job queue).
- An Openlane `Deployment` running `/bin/core serve`. Database migrations run at startup (`db.runmigrations`).
- A Redis `Deployment` and `Service` for cache and rate limiting, without persistence.
- `Service`, `ServiceAccount`, `PodDisruptionBudget`, and an optional `HTTPRoute`.

The core image is pinned by tag and digest, and so are the PostgreSQL and Redis images.

## Secrets

The primary database connection string comes from the CNPG-generated secret `<cluster>-app` (key `uri`). The chart never handles that password.

Create `existingSecret` (default name: whatever you set in `existingSecret`) with these keys. It is intended to be delivered by External Secrets from Bitwarden:

| Key | Used for |
| --- | --- |
| `jobqueue-uri` | Connection string to the `jobs` database (`CORE_JOBQUEUE_CONNECTIONURI`). |
| `authz-client-secret` | OpenFGA client credential (`CORE_AUTHZ_CREDENTIALS_CLIENTSECRET`). |

The upstream config has more secret fields (OAuth providers, support access, and so on). Add them as env vars once they are needed.

## Prerequisites

- The CNPG operator (present in the cluster).
- OpenFGA reachable at `authz.hostUrl`, for example the `itlusions-openfga` chart. The OpenFGA client credential must be issued for Openlane.
- A Keycloak client if Openlane logs users in through OIDC. Not wired in this version.

## Install

```
helm upgrade --install openlane ./charts/itlusions-openlane -f examples/minimal.yaml
```

The chart fails to render when `existingSecret` is empty, or when Redis is disabled without `redis.externalAddress`.

## Open items before production

- Environment variable names come from the upstream `.env.example` and compose file. The `CORE_AUTHZ_CREATENEWMODEL` and `CORE_SESSIONS_DOMAIN` names follow the same pattern but have not been checked against the running binary.
- The upstream config file (`/config/.config.yaml`, used by the compose file) is not used here. Everything is passed as env vars. Confirm that `serve` accepts that.
- The health probe is a TCP check. The upstream health route has not been confirmed.
- `replicaCount` is 1 until concurrent startup migrations are verified.
- Object storage (S3-compatible) is not configured. Evidence attachments need it.
