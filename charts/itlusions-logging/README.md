# itlusions-logging

Collects pod logs with Grafana Alloy, stores them in Loki and makes them searchable in Grafana. Alloy masks common credential formats before storage (best-effort).

Full documentation: [docs/](docs/index.md).

## Before installing

Loki runs three replicas on S3 compatible object storage. It needs three schedulable nodes, a bucket and this Secret:

```bash
kubectl -n <namespace> create secret generic loki-object-storage \
  --from-literal=S3_BUCKET=<bucket> --from-literal=S3_ENDPOINT=<endpoint> --from-literal=S3_REGION=<region> \
  --from-literal=S3_ACCESS_KEY_ID=<key-id> --from-literal=S3_SECRET_ACCESS_KEY=<key>
```

Without object storage, install with `-f charts/itlusions-logging/examples/single.yaml` (one replica on a volume). Choose at the first install: switching storage later hides the old logs.

## Install

```bash
helm dependency build charts/itlusions-logging
helm upgrade --install logging charts/itlusions-logging -n <namespace> --create-namespace
```

## Values

| Key | Default | Description |
|---|---|---|
| `loki.loki.limits_config.retention_period` | `336h` | How long logs are kept |
| `loki.singleBinary.replicas` | `3` | Loki replicas |
| `loki.singleBinary.extraEnvFrom` | Secret `loki-object-storage` | Object storage settings |
| `loki.singleBinary.persistence.size` | `20Gi` | Volume per replica (write-ahead log and index) |
| `loki.singleBinary.persistence.storageClass` | cluster default | StorageClass of that volume |
| `networkPolicy.enabled` | `true` | Restrict who can reach Loki |
| `networkPolicy.extraClients` | `[]` | Extra NetworkPolicy peers |
| `grafana.admin.existingSecret` | generated | Secret with `admin-user` and `admin-password` |
| `grafana.persistence.size` | `5Gi` | Grafana data volume size |
| `loki.enabled`, `alloy.enabled`, `grafana.enabled` | `true` | Toggle each component |

## Keycloak login (ITlusions)

1. Apply the realm config of `itlusions-keycloak`. It creates the `grafana` client, its roles and the groups `/grafana/admin`, `/grafana/developer` and `/grafana/viewer`.
2. Create the Secrets `grafana-admin` and `grafana-oidc` in the release namespace.
3. Install with `-f charts/itlusions-logging/values-itlusions.yaml`.
4. Add users to one of the groups. Users without a group cannot log in.

## Limits

- Losing two of the three Loki pods stops log storage.
- Loki has no authentication. The NetworkPolicy only works if the network plugin enforces it.
- Masking is best-effort and misses some formats ([known gaps](docs/2-security/2.1-security.md#masking-is-best-effort)); applications must not log secrets.
- Any pod labelled `app.kubernetes.io/name=grafana` in the release namespace, and every peer in `networkPolicy.extraClients`, can reach Loki.
- Anyone who can query the datasource can read the logs of all namespaces.
- Resource and ingestion limits are starting values.
- Alloy reads logs through the Kubernetes API, which adds API server load on large clusters.
- Without `grafana.admin.existingSecret`, GitOps tools that render without cluster access generate a new password on every sync.
