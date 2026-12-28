# itlusions-logging

Collects pod logs with Grafana Alloy, stores them in Loki and makes them searchable in Grafana.

## Install

```bash
helm dependency build charts/itlusions-logging
helm upgrade --install logging charts/itlusions-logging -n <namespace> --create-namespace
```

## Values

| Key | Default | Description |
|---|---|---|
| `loki.loki.limits_config.retention_period` | `336h` | How long logs are kept |
| `loki.singleBinary.persistence.size` | `20Gi` | Log volume size |
| `loki.singleBinary.persistence.storageClass` | cluster default | StorageClass of the log volume |
| `grafana.admin.existingSecret` | generated | Secret with `admin-user` and `admin-password` |
| `grafana.persistence.size` | `5Gi` | Grafana data volume size |
| `loki.enabled`, `alloy.enabled`, `grafana.enabled` | `true` | Toggle each component |

## Keycloak login (ITlusions)

1. Apply the realm config of `itlusions-keycloak`. It creates the `grafana` client, its roles and the groups `/grafana/admin`, `/grafana/developer` and `/grafana/viewer`.
2. Create the Secrets `grafana-admin` and `grafana-oidc` in the release namespace.
3. Install with `-f charts/itlusions-logging/values-itlusions.yaml`.
4. Add users to one of the groups. Users without a group cannot log in.

## Limits

- Loki runs as a single replica on a filesystem volume. It is not highly available; use object storage to scale out.
- Loki has no authentication and must not be exposed outside the cluster.
- Alloy reads logs through the Kubernetes API, which adds API server load on large clusters.
- Without `grafana.admin.existingSecret`, GitOps tools that render without cluster access generate a new password on every sync.
