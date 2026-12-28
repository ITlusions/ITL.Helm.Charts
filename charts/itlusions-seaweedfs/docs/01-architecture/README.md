# Architecture

- 3 masters, 3 volume servers, replication `001` (two copies on different volume servers; anti-affinity puts
  those on different nodes), 2 filers, 2 S3 gateways. 4 workers are enough.
- Filer metadata is in PostgreSQL (`postgres2`). The filers are then stateless and share one consistent store.
  The default `leveldb2` is local to each pod, so it is not a highly available store. PostgreSQL has
  replication, failover and backup tooling.
- PVCs use the cluster default StorageClass (Longhorn). Longhorn replicas come on top of SeaweedFS
  replication; lower the Longhorn replica count if capacity matters.
- The only Ingress is oauth2-proxy in front of the admin UI. Access needs client role `admin` of client `seaweedfs`, granted by
  realm role `itl-seaweedfs-admin` (group `/seaweedfs/admin`). S3 static keys are outside Keycloak RBAC.
  The admin UI has no password of its own; its NetworkPolicy admits only oauth2-proxy.
- Master, volume, filer and S3 accept traffic only from this release. S3 port 8333 also accepts the namespaces in
  `networkPolicy.s3ClientNamespaces`. S3 has no Ingress.
- A single admin replica: the UI is not highly available; storage does not depend on it.
- gRPC between components uses mTLS (cert-manager, namespaced CA). HTTP stays unencrypted; volume and filer HTTP
  reads and writes require a JWT. The S3 port is plain HTTP.
- Encryption at rest: the filer encrypts each chunk (`seaweedfs.filer.encryptVolumeData`). The keys are stored
  with the metadata in PostgreSQL, so this protects volume disks, not against access to the database.
  Data written before enabling it stays unencrypted. Master and admin data are not covered.
