# Loki

Create the bucket once:

```bash
kubectl -n seaweedfs exec seaweedfs-master-0 -- sh -c 'echo "s3.bucket.create -name loki" | weed shell'
```

Add a `loki` identity to the `seaweedfs_s3_config` Secret, limited to that bucket:

```json
{"identities": [{"name": "loki",
  "credentials": [{"accessKey": "<key>", "secretKey": "<secret>"}],
  "actions": ["Read:loki", "Write:loki", "List:loki", "Tagging:loki"]}]}
```

`itlusions-logging` reads them from the Secret `loki-object-storage` in its release namespace:

| Key | Value |
|-----|-------|
| `S3_ENDPOINT` | `http://seaweedfs-s3.seaweedfs.svc:8333` |
| `S3_REGION` | `us-east-1` |
| `S3_BUCKET` | `loki` |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | the keys of the `loki` identity |

SeaweedFS needs path-style requests: set `loki.loki.storage.s3.s3ForcePathStyle: true` in the logging release.

`seaweedfs.svc` in the endpoint is the SeaweedFS release namespace; change it if you installed elsewhere.

Allow Loki's namespace (the release namespace of `itlusions-logging`). The list is empty by default:

```bash
helm upgrade seaweedfs charts/itlusions-seaweedfs -n seaweedfs -f charts/itlusions-seaweedfs/values-itlusions.yaml \
  --set 'networkPolicy.s3ClientNamespaces={<loki-namespace>}'
```
