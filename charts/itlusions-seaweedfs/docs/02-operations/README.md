# Operations

## Sign in and sign out

Keycloak login is handled by oauth2-proxy (Traefik is required for the logout redirect). Logout ends the proxy and
Keycloak sessions. The admin UI shows the user as `unknown`: the open-source edition cannot read the identity.

`kubectl port-forward` and `kubectl exec` bypass NetworkPolicy and SSO. Limit them with RBAC.

```bash
# Cluster state
kubectl -n seaweedfs exec seaweedfs-master-0 -- sh -c 'echo "volume.list" | weed shell'
```

PostgreSQL backups are not configured in this chart. Set them up before storing data that matters.
Back up PostgreSQL and the volume data together: metadata without data (or the reverse) is not restorable.

## Keys and certificates

The encryption keys live in the filer PostgreSQL, which has **no backups**. Losing it loses the data.

The JWT keys are in Secret `<release>-security-config`. `helm upgrade` reads them back with `lookup` and keeps them.
Tools that render with `helm template` (Argo CD, client-side dry runs) cannot look up, so every render produces
new keys. Pods mount `security.toml` with `subPath` and only pick up new keys on restart, so a partly restarted
cluster would reject its own requests. With Argo CD, ignore the Secret's data and keep it on sync:

```yaml
spec:
  ignoreDifferences:
    - kind: Secret
      name: seaweedfs-security-config
      jsonPointers: [/data]
  syncPolicy:
    syncOptions: [RespectIgnoreDifferences=true]
```

The certificates are issued and renewed by cert-manager. Reload of renewed certificates by running pods is not
tested here.
