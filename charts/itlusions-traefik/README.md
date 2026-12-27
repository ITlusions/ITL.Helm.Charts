# itlusions-traefik

Wrapper around the upstream [Traefik chart](https://github.com/traefik/traefik-helm-chart) 43.4.0 (Traefik v3.8.3).
It adds an optional cert-manager `Certificate`, IP allowlist `Middleware` and OWASP CRS web application firewall.

## Install

```sh
helm dependency update charts/itlusions-traefik
helm upgrade --install <release> charts/itlusions-traefik \
  --namespace <namespace> --create-namespace \
  --values <values-file>
```

Start from [examples/internal.yaml](examples/internal.yaml) or [examples/public.yaml](examples/public.yaml).

## Prerequisites

- **Gateway API CRDs** for Gateway API routing. Neither this chart nor the upstream chart installs them.
  Install the version listed in the Traefik documentation for this release.
- **cert-manager** and an existing issuer when `certificate.enabled` is true.
- **Traefik CRDs** are installed by Helm on first install only. Helm does not update them on upgrade, so apply
  them yourself when you move to a newer chart version.

## Values

| Key | Default | Description |
|---|---|---|
| `traefik` | see `values.yaml` | Passed to the upstream chart |
| `certificate.enabled` | `false` | Create a cert-manager `Certificate` |
| `certificate.secretName` | `""` | Secret and certificate name (required when enabled) |
| `certificate.dnsNames` | `[]` | DNS names (required when enabled) |
| `certificate.issuerRef.name` | `""` | Existing issuer (required when enabled) |
| `certificate.issuerRef.kind` | `ClusterIssuer` | `Issuer` or `ClusterIssuer` |
| `acl.enabled` | `false` | Create the `<release>-acl` allowlist middleware |
| `acl.sourceRange` | `[]` | Allowed CIDR ranges (required when enabled) |

A Gateway listener references the certificate by name, so `certificate.secretName` and
`traefik.gateway.listeners.<name>.certificateRefs` must match.

The allowlist applies only where a route references it: an `HTTPRoute` or `Ingress` in the release namespace, for
example. The chart does not attach it to anything.

Set `traefik.gateway.listeners.<name>.namespacePolicy` as a map (`from: All`). A plain string renders an invalid Gateway.

## Several instances in one cluster

`GatewayClass` is cluster-wide. Give each instance its own `traefik.gatewayClass.name`.

## Web application firewall

`examples/waf.yaml` turns on [OWASP CRS](https://coreruleset.org/) on ModSecurity, called by the
[traefik-modsecurity-plugin](https://github.com/madebymode/traefik-modsecurity-plugin).

- Set both `waf.enabled` and `traefik.experimental.plugins.modsecurity`.
- Attach the middleware `<release>-waf` to each route that needs it. On an `Ingress`, use the annotation
  `traefik.ingress.kubernetes.io/router.middlewares: <namespace>-<release>-waf@kubernetescrd`.
- An `HTTPRoute` or `IngressRoute` can reference it only from the release namespace, unless you allow cross-namespace
  references.
- Attaching it to an entry point (`traefik.ports.websecure.http.middlewares`) covers every route. Do that only when
  every application behind it passes the WAF, see below.
- Traefik downloads the plugin at startup, so it needs outbound access to `plugins.traefik.io`.
- It fails closed: when the WAF is unreachable, requests get HTTP 502. Use two or more `waf.replicas` in production.
- `examples/waf.yaml` starts in `DetectionOnly`. Check the WAF logs for false positives, then set `On`.
- Request bodies are buffered. Routes with large uploads (Git, container registry) need a higher `waf.maxBodySize`
  or a route without the WAF.

| Key | Default | Description |
|---|---|---|
| `waf.enabled` | `false` | Deploy the WAF and its middleware |
| `waf.ruleEngine` | `On` | `On`, `DetectionOnly` or `Off` |
| `waf.paranoia` | `1` | CRS paranoia level, 1 to 4 |
| `waf.allowedMethods` | `GET HEAD POST OPTIONS PUT PATCH DELETE` | HTTP methods the WAF accepts |
| `waf.maxBodySize` | `10485760` | Largest request body in bytes |
| `waf.replicas` | `1` | WAF pods |

### Traffic the default rules block

Synthetic requests with `ruleEngine: On` were rejected for these, so do not attach the WAF to such routes without
tuning: Git over HTTP and Git LFS, container registries, Matrix media uploads, gRPC, and WebDAV methods.
