# itlusions-headscale

Headscale control server for the ITL tailnet, with Keycloak OIDC login and an in-cluster subnet router. The admin UI is [itlusions-headscale-ui](../itlusions-headscale-ui/README.md).

Imported from [ITL.Headscale](https://github.com/ITlusions/ITL.Headscale), which has the background docs under `docs/`.

Operations, client setup and troubleshooting: [docs/operations.md](docs/operations.md).

## Install

```bash
helm upgrade --install headscale charts/itlusions-headscale --namespace itl-headscale
```

The release name and namespace above are the ones in use on the ITL Talos cluster.

## Required secrets

- `subnet-router-authkey` (key `authkey`): a Headscale reusable, non-ephemeral preauth key, created by hand; both gateways use it.
- `headscale-oidc-secret` (key `client-secret`): the OIDC client secret. The chart references it and does not generate it.

## Test

```bash
helm lint charts/itlusions-headscale
helm template headscale charts/itlusions-headscale
```
