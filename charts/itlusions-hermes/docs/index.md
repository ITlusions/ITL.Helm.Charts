# itlusions-hermes documentation

Hermes Agent on Kubernetes: a gateway, and an optional dashboard in a separate pod. Image `v1.1.1`.

| Page | Content |
|---|---|
| [1.1 Architecture](1-architecture/1.1-architecture.md) | Pods, volume, ports, network |
| [2.1 Install](2-configuration/2.1-install.md) | Requirements and install steps |
| [2.2 Values reference](2-configuration/2.2-values-reference.md) | All chart values |
| [2.3 Keycloak sign-in](2-configuration/2.3-keycloak-sign-in.md) | OIDC sign-in and the proposed client |
| [2.4 Claude without an API key](2-configuration/2.4-claude-without-api-key.md) | Workload Identity Federation with SPIFFE |
| [3.1 Security controls](3-security/3.1-security-controls.md) | What the chart and CI enforce |
| [3.2 SPIFFE identity](3-security/3.2-spiffe-identity.md) | Workload identity and how to use it |
| [3.3 AI workload gaps](3-security/3.3-ai-workload-gaps.md) | What is not protected yet |
| [3.4 AI controls: implementation](3-security/3.4-ai-controls-implementation.md) | How each AI control is or will be implemented |
| [4.1 Operations](4-operations/4.1-operations.md) | Restart, upgrade, data, troubleshooting |
| [4.2 Auditing](4-operations/4.2-auditing.md) | What is recorded and where |

## Test status

Tested on kind:

- Password sign-in.
- NetworkPolicy blocking of incoming traffic.
- Read-only root filesystem.
- SPIFFE token readable by uid 10000, with the expected `sub` and `aud`.

Tested on a Talos cluster with Longhorn and SPIRE:

- Chat with Claude through Workload Identity Federation, without an API key.

Not tested:

- Keycloak login.
- Ingress and TLS.
- Chat with a model provider using an API key.
- Dashboard together with Workload Identity Federation.
- Token renewal over a long-running pod.
- Messaging platforms.
