# ITL.Helm.Charts

Helm charts by ITlusions for Kubernetes platform services.

## Charts

| Chart | Description |
|-------|-------------|
| [itlusions-argocd](charts/itlusions-argocd) | Argo CD with OIDC through Keycloak and claim-based RBAC |
| [itlusions-actions-runner](charts/itlusions-actions-runner) | Self-hosted GitHub Actions runners (ARC) with a GitHub App setup page |
| [itlusions-base](charts/itlusions-base) | One Argo CD Application per zone cluster and layer, from the management cluster |
| [itlusions-cert-ca](charts/itlusions-cert-ca) | Internal CA and purpose-specific intermediates for cert-manager |
| [itlusions-cert-manager](charts/itlusions-cert-manager) | Wrapper for cert-manager |
| [itlusions-certmanager-ca](charts/itlusions-certmanager-ca) | Three-tier internal CA (offline root, online subordinate, intermediates) through cert-manager |
| [itlusions-headscale](charts/itlusions-headscale) | Headscale control server, a Tailscale-compatible mesh VPN, with Keycloak login |
| [itlusions-headscale-ui](charts/itlusions-headscale-ui) | Headplane web UI for Headscale |
| [itlusions-hellowrld](charts/itlusions-hellowrld) | Minimal hello world chart |
| [itlusions-keycloak](charts/itlusions-keycloak) | Keycloak cluster and database |
| [itlusions-keycloak-operator](charts/itlusions-keycloak-operator) | Keycloak Operator with its CRDs and RBAC |
| [itlusions-matrix-synapse](charts/itlusions-matrix-synapse) | Matrix homeserver (Synapse) with Element Web, Sydent and PostgreSQL |
| [itlusions-metallb](charts/itlusions-metallb) | Wrapper for the MetalLB load balancer |
| [itlusions-trust-manager](charts/itlusions-trust-manager) | trust-manager, the companion to cert-manager |

## Installation

Released charts are published as OCI artifacts to GitHub Container Registry:

```
helm install <release> oci://ghcr.io/itlusions/<chart> --version <version> -n <namespace>
```

Each release has a git tag `chart/<name>/v<version>`. A chart without such a tag has not been published yet; install it from a clone:

```
helm dependency update charts/<chart>
helm install <release> charts/<chart> -n <namespace> -f <values>.yaml
```

Check the chart's README and `values.yaml` for required values.

## Layout

- `charts/`: the Helm charts
- `clusters/`: per-cluster manifests
- `security/`: the minimum security level per chart, see [docs/security-levels.md](docs/security-levels.md)

## Contributing

1. Branch from `develop` and open a pull request against `develop`.
2. Bump the chart `version` in `Chart.yaml` when you change a chart, and commit `Chart.lock` when dependencies change.
3. Run the same checks as CI:

```
helm lint --strict charts/<chart>
helm template test charts/<chart>
```

Changes reach `main` from `develop`. After CI succeeds on `main`, the changed charts are published.
