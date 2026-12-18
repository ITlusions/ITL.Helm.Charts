# itlusions-base

Renders one Argo CD `Application` per zone cluster and layer (`core`, `apps`). Each Application
points at `clusters/<zone>/<cluster>/<layer>` in the GitOps repository set in `cascade.repoURL`.

- Clusters in a zone with `isolation: strict` sync by hand. Every other zone syncs automatically
  (prune and self-heal).
- The management cluster (`type: management`) uses the `in-cluster` destination.
- `zones` has no default. The installer passes the zone list in as values.

```bash
helm template base charts/itlusions-base -f charts/itlusions-base/examples/minimal.yaml
```

## Install

The chart is published as an OCI artifact:

```bash
helm install base oci://ghcr.io/itlusions/itlusions-base --version 0.1.1 -n argocd -f zones.yaml
```

`itl-mgmt-bootstrap` in `ITL.Pulumi.Iac` installs it this way and passes the zone list as values.
