# itlusions-matrix-synapse

Matrix homeserver for ITlusions. Imported from `ITlusions/ITL.Matrix.Synapse`, where it was named `synapse-tenant`.

## What it deploys

- Synapse, with its data volume
- A CloudNativePG PostgreSQL cluster
- Element Web
- Sydent identity server
- A landing page on the homeserver root
- The `.well-known/matrix` files on the apex domain

## Requirements

- The CloudNativePG operator
- cert-manager and an ingress controller. The defaults use the `itl-traefik` class and the `letsencrypt-issuer` cluster issuer
- [Matrix Authentication Service](https://github.com/ITlusions/ITL.MatrixAuthService) with the `mas-synapse-shared-secret` Secret in the release namespace, unless `matrixAuthService.enabled` is `false`

## Install

The default values are those of the ITlusions deployment. Set your own host names and server name in a values file. A server name cannot be changed after the database has users.

```
helm upgrade --install matrix-synapse charts/itlusions-matrix-synapse -n matrix --create-namespace -f <values>.yaml
```

Run the same command a second time after a first install. The templates read the database password from a Secret that does not exist yet on the first run.

## Known limits

- The templates use `lookup`. Tools that render with `helm template`, such as Argo CD, get empty lookups and new random secrets on every render.
- `homeserver.yaml`, including its secrets, is rendered into a ConfigMap.
