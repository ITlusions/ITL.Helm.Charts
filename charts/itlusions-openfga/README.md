# itlusions-openfga

OpenFGA authorization server for relationship-based, per-object access control.

## What it deploys

- A CloudNativePG `Cluster` (PostgreSQL datastore), managed by the CNPG operator already running in the cluster.
- A `Deployment` running `openfga run` (HTTP API on 8080, metrics on 2112, playground disabled).
- A `Job` running `openfga migrate` before the server starts, named by release revision so each upgrade runs it again.
- `Service`, `ServiceAccount` and a `PodDisruptionBudget`.

The OpenFGA image is pinned by tag and digest, and so is the PostgreSQL image. The database connection string comes from the `<cluster>-app` secret that CNPG creates, key `uri`. The chart never handles the database password.

## Prerequisites

- The CNPG operator in the cluster (already present).
- A Keycloak client or audience whose tokens the calling services present. Set `authn.oidcAudience` to match the `aud` claim.

## Install

```
helm upgrade --install openfga ./charts/itlusions-openfga -f examples/minimal.yaml
```

The chart fails to render when `authn.oidcAudience` is empty, because OpenFGA would otherwise start without a valid audience check.

To use an existing database instead of CNPG, set `database.cnpg.enabled: false` and provide a secret named by `datastore.uriSecretRef` with the key `uri`.

## Authorization model

The model (types and relations) is not part of this chart. It is written and stored through the OpenFGA API by the owning service, so model changes go through that service's release process.

## Values

| Key | Default | Description |
| --- | --- | --- |
| `image.tag` / `image.digest` | `v1.23.1` / pinned | OpenFGA image tag and manifest digest. |
| `replicaCount` | `2` | OpenFGA replicas. |
| `database.cnpg.enabled` | `true` | Create a CNPG cluster for the datastore. |
| `database.cnpg.name` | `""` (`<release>-db`) | CNPG cluster name. The app secret is `<name>-app`. |
| `database.cnpg.instances` | `2` | PostgreSQL instances. |
| `database.cnpg.imageName` | PostgreSQL 18.6, pinned | CNPG PostgreSQL image, pinned by digest. |
| `database.cnpg.storage.size` / `storageClass` | `5Gi` / `ha-dbs-lh` | Volume settings. |
| `datastore.uriSecretRef` | `openfga-datastore` / `uri` | Used only when CNPG is disabled. |
| `authn.oidcIssuer` | itlusions realm | OIDC issuer used to validate tokens. |
| `authn.oidcAudience` | `"openlane-openfga"` | Expected token audience. Matches the umbrella chart. |
| `service.type` | `ClusterIP` | Service type. |
| `podDisruptionBudget.minAvailable` | `1` | PDB minimum for the OpenFGA pods. |
