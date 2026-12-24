# itlusions-openfga

OpenFGA authorization server for relationship-based, per-object access control.

## What it deploys

- `Deployment` running `openfga run` (HTTP API on 8080, metrics on 2112, playground disabled).
- `Job` running `openfga migrate` as a Helm pre-install/pre-upgrade hook, so the schema is migrated before the new pods start.
- `Service`, `ServiceAccount` and a `PodDisruptionBudget`.

The image is pinned by tag and digest in `values.yaml`.

## Prerequisites

- A PostgreSQL database for the OpenFGA datastore.
- A Secret in the release namespace with the connection string under the key `uri`:

  ```
  kubectl create secret generic openfga-datastore --from-literal=uri='postgres://...'
  ```

  The chart does not create this Secret, so the database credential never enters Helm values.
- A Keycloak client (or audience) whose tokens the calling services present. Set `authn.oidcAudience` to match the `aud` claim.

## Install

```
helm upgrade --install openfga ./charts/itlusions-openfga -f examples/minimal.yaml
```

The chart fails to render when `authn.oidcAudience` is empty, because OpenFGA would otherwise start without a valid audience check.

## Authorization model

The model (types and relations) is not part of this chart. It is written and stored through the OpenFGA API by the owning service, so model changes go through that service's release process.

## Values

| Key | Default | Description |
| --- | --- | --- |
| `image.tag` / `image.digest` | `v1.23.1` / pinned | Image tag and manifest digest. |
| `replicaCount` | `2` | Number of replicas. |
| `datastore.engine` | `postgres` | Datastore engine. |
| `datastore.uriSecretRef` | `openfga-datastore` / `uri` | Secret holding the connection string. |
| `authn.oidcIssuer` | itlusions realm | OIDC issuer used to validate tokens. |
| `authn.oidcAudience` | `""` (required) | Expected token audience. |
| `service.type` | `ClusterIP` | Service type. |
| `podDisruptionBudget.minAvailable` | `1` | PDB minimum. |
