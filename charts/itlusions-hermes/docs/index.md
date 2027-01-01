# itlusions-hermes documentation

Hermes Agent on Kubernetes: a gateway with an optional web UI in the same pod. Image `v1.1.2`.

| Page | Content |
|---|---|
| [1.1 Architecture](1-architecture/1.1-architecture.md) | Pod, volume, ports, network, trust boundary |
| [2.1 Install](2-configuration/2.1-install.md) | Requirements and install steps |
| [2.2 Values reference](2-configuration/2.2-values-reference.md) | All chart values |
| [2.3 Keycloak sign-in](2-configuration/2.3-keycloak-sign-in.md) | OIDC sign-in and the proposed client |
| [2.4 Claude without an API key](2-configuration/2.4-claude-without-api-key.md) | Workload Identity Federation with SPIFFE |
| [2.5 Profile, plugins and Claude Code](2-configuration/2.5-profile-and-claude-code.md) | Set up an agent profile; sign-ins |
| [2.6 Docker sandboxes](2-configuration/2.6-docker-sandboxes.md) | A different image for each profile; what it costs in security |
| [3.1 Security controls](3-security/3.1-security-controls.md) | What the chart and CI enforce |
| [3.2 SPIFFE identity](3-security/3.2-spiffe-identity.md) | Workload identity and how to use it |
| [3.3 AI workload gaps](3-security/3.3-ai-workload-gaps.md) | What is not protected yet |
| [3.4 AI controls: implementation](3-security/3.4-ai-controls-implementation.md) | How each AI control is or will be implemented |
| [4.1 Operations](4-operations/4.1-operations.md) | Restart, upgrade, data, troubleshooting |
| [4.2 Auditing](4-operations/4.2-auditing.md) | What is recorded and where |

## Test status

Tested on kind with chart 0.2.0:

- Web UI reachable from an allowed namespace and not from another.
- Without a sign-in provider the pod is not ready and has no endpoints.

Tested on kind with chart 0.4.0 (profile, plugins, Claude Code):

- Install from an empty cluster: profile from a private git server with a token, both provider plugins, Claude Code.
- A restart and a `helm upgrade` keep edited files, `.env` values, a disabled plugin and stand-in sign-in files.
- Uninstall and reinstall give the same profile files, plugin commits and Claude Code version.
- Failed downloads leave the agent running, with warnings in the `bootstrap` log.

Tested with the image in Docker: password sign-in, the redirect to the OIDC provider, `/api/status`.

Tested on kind with chart 0.1.x, not repeated: read-only root filesystem, SPIFFE token readable by uid 10000
with the expected `sub` and `aud`.

Tested on a Talos cluster with Longhorn and SPIRE, chart 0.1.x:

- Chat with Claude through Workload Identity Federation, without an API key.

Not tested:

- Keycloak login.
- Ingress and TLS.
- Upgrade from 0.1.x.
- Chat with a model provider using an API key.
- Chat in the web UI, also together with Workload Identity Federation.
- Token renewal over a long-running pod.
- Messaging platforms.
