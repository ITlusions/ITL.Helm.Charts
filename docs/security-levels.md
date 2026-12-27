# Chart security levels

Each chart has a security level: `basic`, `standard`, `high` or `ai-act`, ascending. The `Security <chart>`
job fails when a chart does not meet its level. The controls, the rules for scanner opt-outs and exclusions,
and the known gaps are described in
[Helm chart security levels](https://github.com/ITlusions/ITL.Github/blob/main/docs/helm-security-levels.md).

The checks come from `ITlusions/ITL.Github`; this repository only holds the levels.

## Raising a level

- For all charts or one chart, as an administrator: edit [`security/security-profiles.yaml`](../security/security-profiles.yaml).

  ```yaml
  default: basic
  minimum:
    itlusions-hellowrld: standard
  ```

- For your own chart: add an annotation to `Chart.yaml`.

  ```yaml
  annotations:
    security-profile: standard
  ```

The higher of the two applies. Run the check locally before you raise a level:

```bash
pip install "helm-pipeline-cli @ git+https://github.com/ITlusions/ITL.Github.git@main#subdirectory=cli/helm-pipeline-cli"
security-scan level <chart>
security-scan chart <chart>   # needs helm, trivy and kubescape on PATH
```

`ai-act` requires a real risk classification and approval. Do not add those values to a chart without them.

## Protection

`security/security-profiles.yaml` and `charts/*/.ciconfig` are listed in `.github/CODEOWNERS`. That only
takes effect when branch protection requires code owner review and the owning teams have write access.
