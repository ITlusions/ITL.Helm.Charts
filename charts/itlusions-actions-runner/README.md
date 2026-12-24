# itlusions-actions-runner

Wrapper chart for GitHub Actions self-hosted runner scale sets on Kubernetes. It wraps the upstream `gha-runner-scale-set` chart (0.15.1). Runners scale based on the job queue.

All values are empty or placeholders. Nothing organization- or release-specific is hardcoded in the chart.

## Requirements

1. A Kubernetes cluster with the Actions Runner Controller (ARC) already installed, either from the upstream `gha-runner-scale-set-controller` chart or your own install. This chart does not install the controller.
2. Helm 3.8 or later (OCI support).
3. A GitHub credential, stored in a Secret. Use a GitHub App (recommended, see the setup page) or a token with `admin:org` (org runners) or `repo` (single repo). For a token, the Secret key is `github_token`:

```
kubectl -n <namespace> create secret generic <secret-name> \
  --from-literal=github_token=<TOKEN>
```

The token must not go in values.yaml or in git.

## Installation

```
helm dependency update charts/itlusions-actions-runner
helm upgrade --install <release> charts/itlusions-actions-runner \
  -n <namespace> \
  --set runners.githubConfigUrl=https://github.com/<org> \
  --set runners.githubConfigSecret=<secret-name>
```

Or use your own values file. See `examples/`.

Use `helm install` or `helm upgrade`, not `helm template`. The chart looks up the controller in the cluster, and `helm template` has no cluster.

## Tested

On a kind cluster (Kubernetes v1.35) with the official controller 0.15.1: the chart installs, the controller finds the install through discovery, and the AutoscalingRunnerSet is created with the release name. With an invalid token the scale set stays Pending and the controller logs a 401 from GitHub, which is expected. With a valid token the runner registers with GitHub.

## How the chart adapts

- Scale set name: defaults to the release name. Set `runners.runnerScaleSetName` to override it.
- Controller: upstream finds the installed controller through the label `app.kubernetes.io/part-of=gha-rs-controller`. This works with `helm install`, not `helm template`. Set `runners.controllerServiceAccount.name` and `.namespace` only if several controllers run or discovery fails.

## Setup page (behind Keycloak login)

`setupPage.enabled=true` serves `setup/setup.html` behind oauth2-proxy (v7.13.0, pinned by digest). Access requires the realm role `setupPage.keycloak.allowedRole` (default `itl-runner-admin`).

Requirements outside this chart:
- The realm role `itl-runner-admin` must exist in ITL.Keycloak.Tenants (`files/realm-config/itlusions-shared.yaml`). This chart does not create the role.
- The chart creates the KeycloakOIDCClient `setupPage.keycloak.clientId`. The Keycloak Operator must be running.
- A TLS certificate for `setupPage.hostname`, issued by cert-manager (`setupPage.ingress.clusterIssuer`).

Install with the setup page:

```
helm upgrade --install <release> charts/itlusions-actions-runner -n <namespace> \
  -f <values>.yaml \
  --set setupPage.enabled=true \
  --set setupPage.hostname=<host> \
  --set setupPage.tlsSecretName=<tls-secret> \
  --set setupPage.ingress.clusterIssuer=<issuer> \
  --set setupPage.keycloak.keycloakCRName=<keycloak-cr> \
  --set setupPage.keycloak.namespace=<keycloak-namespace> \
  --set setupPage.keycloak.realm=<realm> \
  --set setupPage.keycloak.issuerUrl=https://<sso-host>/realms/<realm>
```

The OIDC client secret and the cookie secret are generated on install and kept across upgrades through `lookup`. They are not stored in values.yaml.

Not tested: the login flow against a real Keycloak, and whether oauth2-proxy serves the `file://` upstream correctly at `/`.

## Using the runners in workflows

```
runs-on: [<label>, ...]
```

Use the labels from `runners.scaleSetLabels`, or the scale set name if no labels are set. Only let private repositories run on these runners. A pull request in a public repository could otherwise run code on the cluster.

## Values

| Name | Default | Description |
|------|---------|-------------|
| `runners.enabled` | `true` | Install the runner scale set. |
| `runners.githubConfigUrl` | `https://github.com/example-org` (placeholder) | Organization or repository URL. Override it per install. |
| `runners.githubConfigSecret` | `example-secret` (placeholder) | Name of the existing Secret with the GitHub credential. Override it per install. |
| `runners.runnerScaleSetName` | release name | Name of the scale set. |
| `runners.controllerServiceAccount` | placeholder name and namespace | Controller service account, so `helm template` renders without a cluster. Override it per install when several controllers run. |
| `runners.runnerGroup` | upstream default | GitHub runner group. |
| `runners.scaleSetLabels` | `[]` | Labels for `runs-on`. |
| `runners.minRunners` | `0` | Minimum number of runners. |
| `runners.maxRunners` | `5` | Maximum number of runners. |

Other upstream values (proxy, resourceMeta, containerMode, template) are available under `runners.*`. See the `gha-runner-scale-set` documentation.

## Limitations

- The upstream image is `ghcr.io/actions/actions-runner:latest`. Pin a version in `runners.template.spec.containers` for reproducible builds.
- Docker builds in jobs need a Docker daemon. This is not enabled by default. See `runners.containerMode`.
