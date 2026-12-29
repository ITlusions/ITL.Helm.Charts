# itlusions-headscale-ui

Headplane, the admin web UI for [itlusions-headscale](../itlusions-headscale/README.md).

Imported from [ITL.Headscale.UI](https://github.com/ITlusions/ITL.Headscale.UI), which has the background docs under `docs/`.

## Install

```bash
helm upgrade --install headplane charts/itlusions-headscale-ui --namespace itl-headscale-ui
```

The release name and namespace above are the ones in use on the ITL Talos cluster.

## Required secrets

Create these by hand; the chart references them and does not generate them.

- `headplane-headscale-api-key` (key `api-key`)
- `headplane-cookie-secret` (key `cookie-secret`)
- `headplane-oidc-secret` (key `client-secret`)

## Test

```bash
helm lint charts/itlusions-headscale-ui
helm template headplane charts/itlusions-headscale-ui
```
