# itlusions-actions-runner

Wrapper chart voor GitHub Actions self-hosted runners op Kubernetes. Gebaseerd op de officiële Actions Runner Controller (`gha-runner-scale-set` 0.15.1). Runners schalen op basis van de jobwachtrij; bij geen jobs draait er minimaal `minRunners`.

## Onderdelen

- `runners` (gha-runner-scale-set): één runner scale set die registreert bij GitHub onder `githubConfigUrl`.
- `controller` (gha-runner-scale-set-controller): de controller die de runners beheert. Dit is cluster-breed en hoort maar één keer per cluster te draaien. Standaard uit.

## Vereisten

1. Een Kubernetes-cluster en `helm` 3.8+ (OCI-ondersteuning).
2. Een GitHub-token met scope `admin:org` (voor org-runners) of `repo` (voor één repo). Zet het in een Secret met key `github_token`:

```
kubectl create namespace actions-runners
kubectl -n actions-runners create secret generic itl-runner-github \
  --from-literal=github_token=<TOKEN>
```

Gebruik bij voorkeur een GitHub App in plaats van een PAT; zie de upstream-documentatie. Het token mag niet in values.yaml of in git.

## Installatie

Eerste keer op een cluster (controller + runners):

```
helm dependency update charts/itlusions-actions-runner
helm upgrade --install itl-runners charts/itlusions-actions-runner \
  -n actions-runners -f charts/itlusions-actions-runner/examples/full.yaml
```

Extra runner set op een cluster waar de controller al draait: gebruik `examples/minimal.yaml` (controller staat standaard uit).

## Gebruik in workflows

```
runs-on: [self-hosted, linux, x64]
```

Gebruik de labels uit `runners.scaleSetLabels`. Alleen private repos hun workflows laten draaien op deze runners; op publieke repos kan een pull request willekeurige code op het cluster uitvoeren.

## Waarden

| Naam | Standaard | Beschrijving |
|------|-----------|--------------|
| `controller.enabled` | `false` | Installeer de ARC-controller (eenmalig per cluster). |
| `runners.enabled` | `true` | Installeer de runner scale set. |
| `runners.githubConfigUrl` | `""` (verplicht) | Org- of repo-URL, bv. `https://github.com/ITlusions`. |
| `runners.githubConfigSecret` | `""` (verplicht) | Naam van het bestaande Secret met `github_token`. |
| `runners.controllerServiceAccount` | `itl-runners-gha-rs-controller` in `actions-runners` | Controller-serviceaccount. Moet `<release>-gha-rs-controller` zijn in de controller-namespace. Standaard voor release `itl-runners`. |
| `runners.runnerScaleSetName` | `itl-runners` | Naam van de scale set (gebruikt in `runs-on`, indien geen labels). |
| `runners.runnerGroup` | `Default` | GitHub runner group. |
| `runners.scaleSetLabels` | `[self-hosted, linux, x64]` | Labels voor `runs-on`. |
| `runners.minRunners` | `0` | Minimum aantal runners. |
| `runners.maxRunners` | `5` | Maximum aantal runners. |

Alle upstream-waarden (proxy, resourceMeta, containerMode, template) zijn ook beschikbaar onder `runners.*`; zie de chart-documentatie van gha-runner-scale-set.

## Beperkingen

- De standaardimage is de upstream `ghcr.io/actions/actions-runner:latest`. Pin een versie in `runners.template.spec.containers` voor reproduceerbare builds.
- Jobs die Docker gebruiken, hebben een Docker-daemon nodig. Zet `runners.containerMode` of voeg een dind-sidecar toe; dit is niet standaard ingeschakeld.
