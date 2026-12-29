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

## S3 access with Keycloak (optional, off by default)

Users trade a Keycloak access token for temporary S3 keys (`AssumeRoleWithWebIdentity`).

| Realm role | Access |
|------------|--------|
| `itl-seaweedfs-s3-admin` | `s3:*` |
| `itl-seaweedfs-s3-developer` | list, read, write and delete objects |
| `itl-seaweedfs-s3-viewer` | list and read |

1. Copy `examples/iam.sample.json` outside git, set `sts.signingKey` to the output of `openssl rand -base64 32`,
   and create the Secret: `kubectl -n seaweedfs create secret generic seaweedfs-s3-iam --from-file=iam.json`.
2. Add `-f charts/itlusions-seaweedfs/values-sts.yaml` to the install command.
3. After changing the Secret, restart the S3 deployment. A broken `iam.json` only logs an error at startup,
   so check the S3 logs.

S3 has no public ingress. Use `kubectl -n seaweedfs port-forward svc/seaweedfs-s3 8333:8333`.
Get the token with the public client `seaweedfs-s3` (authorization code with PKCE,
redirect `http://127.0.0.1:8250/callback`), then:

```bash
aws sts assume-role-with-web-identity --endpoint-url http://127.0.0.1:8333 \
  --role-arn arn:aws:iam::role/seaweedfs-s3-viewer --role-session-name me \
  --web-identity-token "$ACCESS_TOKEN"
```

- [Architecture](docs/01-architecture/README.md)
- [Operations](docs/02-operations/README.md)
- [Loki](docs/03-loki/README.md)
