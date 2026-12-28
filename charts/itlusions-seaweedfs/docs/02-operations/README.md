# Operations

`kubectl port-forward` and `kubectl exec` bypass NetworkPolicy and SSO. Limit them with RBAC.

```bash
# Cluster state
kubectl -n seaweedfs exec seaweedfs-master-0 -- sh -c 'echo "volume.list" | weed shell'
```

PostgreSQL backups are not configured in this chart. Set them up before storing data that matters.
Back up PostgreSQL and the volume data together: metadata without data (or the reverse) is not restorable.
