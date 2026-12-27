# itlusions-traefik

Wrapper around the upstream [Traefik chart](https://github.com/traefik/traefik-helm-chart) 43.4.0 (Traefik v3.8.3).
It adds an optional cert-manager `Certificate`, IP allowlist `Middleware` and OWASP CRS web application firewall.

## Install

`values.yaml` holds the ITlusions public instance. `values-internal.yaml` is layered on top for the internal one.

```sh
helm dependency update charts/itlusions-traefik

# public
helm upgrade --install itl-traefik charts/itlusions-traefik \
  --namespace traefik --create-namespace --reset-values

# internal
helm upgrade --install traefik-internal charts/itlusions-traefik \
  --namespace traefik-internal --create-namespace --reset-values \
  --values charts/itlusions-traefik/values-internal.yaml
```

Keep `--reset-values` when upgrading a release from `ITL.Traefik`, otherwise Helm reuses the old values.

The upstream chart uses the release name in Service and container names. A release name with dots needs
`traefik.fullnameOverride`, and a name longer than 52 characters is rejected. The WAF objects use a sanitised name
(`my.rel` gives `my-rel-waf`, `1abc` gives `r-1abc-waf`); `helm get notes` shows it.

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
| `acl.enabled` | `true` | Create the `<release>-acl` allowlist middleware |
| `acl.sourceRange` | LAN and VPN ranges | Allowed IPv4 or IPv6 ranges (required when enabled) |

Unknown keys outside `traefik` are rejected.

A Gateway listener references the certificate by name, so `certificate.secretName` and
`traefik.gateway.listeners.<name>.certificateRefs` must match.

The allowlist applies only where a route references it, for example an `HTTPRoute` in the release namespace or an
`Ingress` annotation. The chart does not attach it to anything.

Set `traefik.gateway.listeners.<name>.namespacePolicy` as a map (`from: All`). A plain string renders an invalid Gateway.

## Several instances in one cluster

The values files here do not filter routes by class, so each instance also serves the other's `IngressRoute`
objects, as the releases from `ITL.Traefik` do. To isolate the instances, give each its own value for:

| Setting | Restricts |
|---|---|
| `traefik.gatewayClass.name` | `Gateway` and `HTTPRoute` (`GatewayClass` is cluster-wide) |
| `traefik.ingressClass.name` and `traefik.providers.kubernetesIngress.ingressClass` | `Ingress` |
| `traefik.providers.kubernetesCRD.ingressClass` | `IngressRoute`, `IngressRouteTCP`, `IngressRouteUDP` |

Routes then need a class (`spec.ingressClassName` on `Ingress`, the annotation `kubernetes.io/ingress.class` on
`IngressRoute`); routes without one are ignored.

With `providers.kubernetesCRD.ingressClass` set, the upstream dashboard `IngressRoute` needs the annotation
`kubernetes.io/ingress.class` in `traefik.ingressRoute.dashboard.annotations`.

`providers.<name>.namespaces` or `labelSelector` are alternatives when classes do not fit.

## Web application firewall

`examples/waf.yaml` turns on [OWASP CRS](https://coreruleset.org/) on ModSecurity, called by the
[traefik-modsecurity-plugin](https://github.com/madebymode/traefik-modsecurity-plugin).
Set both `waf.enabled` and `traefik.experimental.plugins.modsecurity`.

**Nothing is protected until a route references the middleware**, and nothing is blocked in `DetectionOnly`.

### Attaching it

- `Ingress`: annotation `traefik.ingress.kubernetes.io/router.middlewares: <namespace>-<release>-waf@kubernetescrd`.
- `HTTPRoute` (`ExtensionRef` filter) and `IngressRoute`: they reference a `Middleware` in **their own namespace**.
  List those namespaces in `waf.middlewareNamespaces`; each gets a `<release>-waf` middleware that points at the same
  WAF. `ExtensionRef` cannot point at another namespace.
- Entry point: `traefik.ports.<name>.http.middlewares` covers every route on that entry point only. Attaching it to
  `websecure` does not cover plain HTTP: redirect `web` to `websecure` (`traefik.ports.web.http.redirections`) or attach it to
  `web` too. Do this only when every application passes the WAF.

### Availability

- It fails closed: when the WAF is unreachable or slower than `waf.timeoutMillis`, requests get HTTP 502. Use two or
  more `waf.replicas` in production.
- Traefik downloads the plugin at startup and needs outbound access to `plugins.traefik.io`.
  `abortOnPluginFailure` is on, so a pod that cannot load the plugin does not start, instead of answering 404 on every
  WAF route. During a rolling update the old pod keeps serving. A pod that starts while the download fails takes all
  its routes down with it, so run several replicas.
- `examples/waf.yaml` pins the SHA-256 of the plugin archive. Change `hash` together with `version`.

### Request bodies

Bodies are buffered in memory by Traefik and by the WAF. Larger than `waf.maxBodySize` gives HTTP 413. Inspection
time grows with the size of bodies that are not file uploads (several seconds near 10 MiB). More than 1000 arguments,
for example a large JSON array, gives HTTP 400; raise `MODSEC_ARGUMENTS_LIMIT` through `waf.extraEnv`.

### Traffic the default rules block

Synthetic requests with `ruleEngine: On` were rejected for these: Git over HTTP and Git LFS, container registries,
Matrix media uploads, gRPC, and WebDAV methods. They are rejected for their content types, paths or methods, so a
higher `waf.maxBodySize` does not help, and large layers or repositories would be held in memory. Leave the WAF off
those routes.

### Logging

The WAF writes a JSON audit log to stdout for rejected or flagged requests. By default (`auditLogParts: AZ`) it has
the client address, method, URI and status, and no headers, bodies or rule matches. **The URI includes the query
string**, so tokens sent there are logged; set `MODSEC_AUDIT_ENGINE` to `Off` through `waf.extraEnv` to turn the audit
log off. The nginx access and error logs of the WAF are disabled because they contain request lines and headers.

### Tuning false positives

1. Start with `ruleEngine: DetectionOnly`.
2. Set `waf.auditLogParts: AHZ` to see the rule IDs. **This also logs the matched values**, which can be passwords,
   cookies or tokens. Restrict who reads the logs and set it back to `AZ` afterwards.
3. Exclude the rules that misfire, then set `On`.

`waf.ruleExclusions` takes ModSecurity directives. Use rule IDs from 1 to 99999 for your own rules.

```yaml
waf:
  ruleExclusions:
    # Loaded before the CRS rules: conditional exclusions.
    beforeCrs: |
      SecRule REQUEST_URI "@beginsWith /example/" "id:1000,phase:1,pass,nolog,ctl:ruleRemoveById=920420"
    # Loaded after the CRS rules: global removals.
    afterCrs: |
      SecRuleRemoveById 920350
```

`waf.extraEnv` sets any [image variable](https://github.com/coreruleset/modsecurity-crs-docker); an entry replaces the
variable of the same name that the chart sets.

### WAF values

| Key | Default | Description |
|---|---|---|
| `waf.enabled` | `false` | Deploy the WAF and its middleware |
| `waf.ruleEngine` | `On` | `On`, `DetectionOnly` or `Off` |
| `waf.paranoia` | `1` | CRS paranoia level, 1 to 4 |
| `waf.allowedMethods` | `GET HEAD POST OPTIONS PUT PATCH DELETE` | HTTP methods the WAF accepts |
| `waf.anomalyInbound` | `5` | Anomaly score at which a request is blocked |
| `waf.maxBodySize` | `10485760` | Largest request body in bytes |
| `waf.timeoutMillis` | `10000` | Time Traefik waits for the WAF before answering 502 |
| `waf.auditLogParts` | `AZ` | ModSecurity audit log parts |
| `waf.extraEnv` | `[]` | Extra environment variables for ModSecurity |
| `waf.ruleExclusions.beforeCrs` / `afterCrs` | `""` | Directives loaded before and after the CRS rules |
| `waf.middlewareNamespaces` | `[]` | Extra namespaces that get the middleware (they must exist) |
| `waf.replicas` | `1` | WAF pods |
| `waf.image.repository` / `tag` | pinned by digest | A new `tag` needs a new or no `@sha256:` suffix |

Responses are not inspected: the WAF only sees the request.
