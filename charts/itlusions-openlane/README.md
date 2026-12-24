# itlusions-openlane

Openlane (theopenlane/core) compliance platform: the system of record for the ISO 27001 control register, evidence, reviews and approvals.

## What it deploys

- A CloudNativePG `Cluster` with two databases: `openlane` (primary) and `jobs` (job queue).
- An Openlane `Deployment` running `/bin/core serve`. Database migrations run at startup (`db.runmigrations`).
- A Redis `Deployment` and `Service` for cache and rate limiting, without persistence.
- `Service`, `ServiceAccount`, `PodDisruptionBudget`, and an optional `HTTPRoute`.

The core image is pinned by tag and digest, and so are the PostgreSQL and Redis images.

## Secrets

The chart creates no secrets itself. Everything is read from secrets that exist before the release:

| Secret | Key | Created by | Used for |
| --- | --- | --- | --- |
| `<release>-db-app` (CNPG) | `username`, `password` | CNPG | Database user. The URIs are built from these with `$(PGUSER)` and `$(PGPASSWORD)`. |
| `authz.clientSecretRef.name` | `authz.clientSecretRef.key` | the umbrella chart | OpenFGA client credential. |

The CNPG password is alphanumeric, so the URIs need no URL encoding.

## Prerequisites

- The CNPG operator (present in the cluster).
- OpenFGA reachable at `authz.hostUrl`, for example the `itlusions-openfga` chart.
- The OpenFGA client (`authz.credentials.clientId`) registered in Keycloak with a service account, and an audience that OpenFGA accepts.

## Install

Use the umbrella chart `itlusions-openlane-stack`, which provides the secrets and the Keycloak client. The client id, audience and secret name default to `openlane-openfga`, matching the umbrella chart. Installing this chart on its own still requires `authz.clientSecretRef.name` to point at a secret that exists in the release namespace; the pod does not start without it.

## Open items before production

- Environment variable names come from the upstream `.env.example` and compose file. `CORE_AUTHZ_CREDENTIALS_CLIENTID`, `_AUDIENCE` and `_ISSUER` follow the same pattern as the others, but have not been checked against the running binary.
- The upstream config file (`/config/.config.yaml`, used by the compose file) is not used here. Everything is passed as env vars. Confirm that `serve` accepts that.
- The health probe is a TCP check. The upstream health route has not been confirmed.
- `replicaCount` is 1 until concurrent startup migrations are verified.
- Object storage (S3-compatible) is not configured. Evidence attachments need it.
- Openlane's store and model bootstrap in OpenFGA (`createNewModel`) is not verified. It determines whether the stack works without a manual step.
