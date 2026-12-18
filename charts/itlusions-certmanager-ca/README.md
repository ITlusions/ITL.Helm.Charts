# ITL.CertManager.CA

A three-tier internal CA (offline root + online subordinate + purpose-specific intermediates) for
the ITL Talos cluster ([`ITlusions/ITL.K8s`](https://github.com/ITlusions/ITL.K8s)), issued through
[cert-manager](https://cert-manager.io/) (already installed separately - the `cert-manager`
namespace - this is **not** a wrapper chart around cert-manager itself, only the Issuer/Certificate
resources that use it).

**This chart never generates or stores a root (or subordinate) CA private key.** The root lives
entirely offline, outside this cluster and outside Helm; only its public certificate is ever
committed here (`values.yaml`'s `root.certificatePEM`). The one layer below it whose key does live
in-cluster - the subordinate - is imported from an offline signing ceremony as a plain Secret this
chart does not create. See [`docs/1-overview/1.6-offline-root.md`](docs/1-overview/1.6-offline-root.md).

**Status: deployed and verified live** on the `itl` cluster, with a confirmed end-to-end `psql`
connection to a CNPG database over `sslmode=verify-full` and no password at all. See
[`docs/1-overview/1.4-cnpg-compatibility.md`](docs/1-overview/1.4-cnpg-compatibility.md) for the
five real bugs found getting there.

## Why this exists

CNPG's client-certificate auth (`clientcert=verify-full`) matches on CN, not a SPIFFE SAN-URI -
making SPIRE-issued SVIDs an awkward fit for it (needed a `dnsNameTemplates` CN-override hack to
even work, documented in `ITL.Openproject.fork`'s own docs). Worse, CNPG generates its *own* client
CA the moment its `Cluster` resource is created if none is given, which creates a genuine
chicken-and-egg problem for anything wanting that CA to *also* trust something else afterwards -
confirmed live, fixing it needed a whole automated post-install Job
(`ITL.Identity.Spire/examples/svid-toggle-demo`) just to combine CNPG's auto-generated CA with
SPIRE's root after the fact, every single deploy.

This chart removes that problem at the root (no pun intended): give CNPG - and anything else that
wants classic CN-based mTLS - a **stable, cert-manager-issued CA from the start**, via
`clientCASecret` pointing at a cert-manager `Certificate`'s own secret. No auto-generation, no
"wait for it to exist, then patch it" dance, because the chart depending on it provides its own
`clientCASecret` from day one.

**This does not replace SPIRE.** SPIFFE/SPIRE remains the right tool for workload-to-workload
identity that's actually SPIFFE-native (anything that can read a SAN-URI, speak the Workload API,
or federate across trust domains). This chart is specifically for the other case: classic,
CN-matching mTLS that was never going to use SPIFFE's own identity model properly in the first
place.

## Architecture

An offline root signs exactly one online subordinate (`itl-subordinate-ca-issuer`), through a
manual ceremony this chart does not automate - see
[`docs/1-overview/1.6-offline-root.md`](docs/1-overview/1.6-offline-root.md). That subordinate, in
turn, signs **multiple** purpose-specific intermediates, one per trust boundary (`values.yaml`'s
`intermediates` list) - currently `itl-database-client-ca` (CNPG client-cert auth) and
`itl-workload-ca` (general workload-to-workload mTLS). See
[`docs/1-overview/1.1-architecture.md`](docs/1-overview/1.1-architecture.md) for the full Mermaid
diagram of the actual deployed chain.

Only each intermediate's own issuer (`itl-database-client-ca-issuer`,
`itl-workload-ca-issuer`) is meant to be referenced outside this chart. The subordinate issuer, and
the root entirely, are internal plumbing - a consumer going straight to the subordinate instead of
an intermediate defeats the entire point of having one (rotating it without re-trusting the root
everywhere).

## Using this from another chart

```yaml
apiVersion: cert-manager.io/v1
kind: Certificate
metadata:
  name: my-app-client-cert
spec:
  commonName: my-app          # whatever CN the consumer (e.g. CNPG's pg_hba) actually matches on
  secretName: my-app-client-cert
  issuerRef:
    name: itl-database-client-ca-issuer   # or itl-workload-ca-issuer - pick the matching trust boundary
    kind: ClusterIssuer
    group: cert-manager.io
```

For CNPG specifically, point `spec.certificates.clientCASecret` at `itl-database-client-ca` (this
chart's own `intermediates[0].secretName`) - no combining, no waiting, no post-install hook on the
PKI side. See [`docs/1-overview/1.2-usage.md`](docs/1-overview/1.2-usage.md) for the full worked
example, including the Secret-mounting steps (`fsGroup` + `defaultMode`) confirmed necessary on the
*consuming* pod's own side.

## Deploy

The subordinate's Secret (`itl-subordinate-ca` by default) must exist **before** this chart is
installed or upgraded - cert-manager's `ca`-type ClusterIssuer backed by it just stays NotReady
otherwise. See [`docs/1-overview/1.6-offline-root.md`](docs/1-overview/1.6-offline-root.md) for
the offline signing ceremony that produces it, and set `root.certificatePEM` in `values.yaml` to
the offline root's own public certificate (safe to commit - no key material).

```bash
cd itl.certmanager.ca
helm upgrade --install ca . -n cert-manager
```

No `--create-namespace` - this belongs in the same namespace as cert-manager itself, not a
namespace of its own.

## Verify

```bash
kubectl get clusterissuer
kubectl get certificate -n cert-manager
kubectl get secret itl-subordinate-ca itl-database-client-ca itl-workload-ca -n cert-manager
openssl x509 -in <(kubectl get secret itl-database-client-ca -n cert-manager -o jsonpath='{.data.tls\.crt}' | base64 -d) -noout -issuer -subject
```

Confirm there is no root Secret anywhere in the cluster - `kubectl get secret -A | grep -i root-ca`
should return nothing from this chart's own release.

## Related repositories

- [`ITL.Identity.Spire`](https://github.com/ITlusions/ITL.Identity.Spire): the SPIFFE/SPIRE
  workload-identity layer this chart is explicitly *not* replacing - see "Why this exists" above.
- [`ITL.Openproject.fork`](https://github.com/ITlusions/ITL.Openproject.fork): the app that first
  hit the CNPG-client-CA chicken-and-egg problem this chart removes.
- [`ITL.K8s`](https://github.com/ITlusions/ITL.K8s): the cluster documentation. This application
  is not listed in its index yet.
