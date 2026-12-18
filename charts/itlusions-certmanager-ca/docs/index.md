# ITL.CertManager.CA documentation index

Documents are grouped into numbered folders. Each file is named `x.y-title.md`, where `x` is the
folder number. Start with **1. Overview**.

State on 2026-10-30: deployed and verified live on the `itl` cluster (Helm release `ca`,
`cert-manager` namespace). First real consumer is
[`ITL.Identity.Spire/examples/svid-toggle-demo`](https://github.com/ITlusions/ITL.Identity.Spire/tree/main/examples/svid-toggle-demo),
which replaced its own ad-hoc "combine CNPG's auto-generated CA with SPIRE's root after the fact"
Job with this chart.

## 1. Overview

- [1.1 Architecture](1-overview/1.1-architecture.md): the offline root + online subordinate +
  multiple intermediates chain (with a Mermaid diagram of the actual deployed structure), why it
  exists, what this chart deliberately does not replace.
- [1.2 Usage](1-overview/1.2-usage.md): the four steps a consuming chart follows, worked from the
  real `svid-toggle-demo` example - including the `fsGroup`/`defaultMode` step found necessary
  live.
- [1.3 Deployment](1-overview/1.3-deployment.md): deploy command, the kubectl-image version-skew
  gotcha found doing this live, verification commands.
- [1.4 CNPG compatibility](1-overview/1.4-cnpg-compatibility.md): the five real bugs found getting
  end-to-end mTLS to a CNPG database actually working - missing `ca.key`, the wrong `ca.crt`, the
  client chain needing the root too, CNPG's own ECDSA-only internal signing (confirmed by reading
  its source), and Secret file permissions. Confirmed resolved with a live `psql` connection using
  no password at all.
- [1.5 trust-manager](1-overview/1.5-trust-manager.md): an optional dependency (off by default) for
  fanning a *public* CA bundle out to many namespaces - a different tool for a different job than
  the sync-ca Job pattern above, which exists specifically for secrets that carry a private key.
  Installed live ad-hoc during an incident on 2026-11-01, formalized here afterwards; live
  migration to this chart's own management not yet done.
- [1.6 Offline root](1-overview/1.6-offline-root.md): the manual, offline ceremony that generates
  the root and signs the subordinate - this chart never generates or stores either key itself,
  only the subordinate's own key arrives, pre-signed, as an externally-created Secret.
