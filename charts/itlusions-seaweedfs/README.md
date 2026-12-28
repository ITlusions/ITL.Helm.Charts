# itlusions-seaweedfs

S3 storage (upstream SeaweedFS 4.59.0) with an SSO-protected admin UI.

## Prerequisites

Create these in the release namespace. None of them belong in git.

| Secret | Keys |
|--------|------|
| `seaweedfs-filer-db` | `username` (must be `seaweedfs`), `password`; type `kubernetes.io/basic-auth` |
| `seaweedfs-s3-config` | `seaweedfs_s3_config` (S3 identities JSON) |
| `seaweedfs-oauth2-proxy` | `client-secret`, `cookie-secret` (32 bytes) |

- The CloudNativePG operator. The chart creates a 3-instance Cluster `seaweedfs-postgres` (database `seaweedfs`,
  TLS, plaintext refused). With `postgres.enabled=false`, provide PostgreSQL at `seaweedfs-postgres-rw:5432` yourself.
  The filer creates its `filemeta` table at startup.
- **PostgreSQL backups are not configured.** The encryption keys of the stored data live only in this database.
  If it is lost, the data on the volume servers cannot be decrypted.
  The Cluster is kept on `helm uninstall`.
- Keycloak client `seaweedfs` with client role `admin`, granted by realm role `itl-seaweedfs-admin` (chart `itlusions-keycloak`), with redirect URI
  `https://s3-admin.itlusions.com/oauth2/callback`. The token must carry the `seaweedfs_roles` claim and `aud: seaweedfs`.
- cert-manager, for the internal mTLS certificates.
- A CNI that enforces NetworkPolicy. Without it the UIs are open to every pod in the cluster.

## Install

```bash
helm dependency build charts/itlusions-seaweedfs
helm upgrade --install seaweedfs charts/itlusions-seaweedfs -n seaweedfs --create-namespace \
  -f charts/itlusions-seaweedfs/values-itlusions.yaml
```

- [Architecture](docs/01-architecture/README.md)
- [Operations](docs/02-operations/README.md)
- [Loki](docs/03-loki/README.md)
