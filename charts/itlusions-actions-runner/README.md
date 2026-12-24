# itlusions-actions-runner

Wrapper chart voor GitHub Actions self-hosted runner scale sets op Kubernetes. Gebaseerd op de officiële `gha-runner-scale-set` chart (0.15.1). Runners schalen op basis van de jobwachtrij.

Alle waarden zijn leeg of placeholders; er staat niets organisatie- of releasespecifiek in de chart.

## Vereisten

1. Een Kubernetes-cluster met de Actions Runner Controller (ARC) al geïnstalleerd, via de officiële `gha-runner-scale-set-controller` chart of een eigen installatie. Deze chart installeert de controller niet.
2. `helm` 3.8+ (OCI-ondersteuning).
3. Een GitHub-token met scope `admin:org` (org-runners) of `repo` (één repo). Zet het in een Secret met key `github_token`:

```
kubectl -n <namespace> create secret generic <secret-name> \
  --from-literal=github_token=<TOKEN>
```

Gebruik bij voorkeur een GitHub App in plaats van een PAT. Het token mag niet in values.yaml of in git.

## Installatie

```
helm dependency update charts/itlusions-actions-runner
helm upgrade --install <release> charts/itlusions-actions-runner \
  -n <namespace> \
  --set runners.githubConfigUrl=https://github.com/<org> \
  --set runners.githubConfigSecret=<secret-name>
```

Of gebruik een eigen values-bestand; zie `examples/`.

Gebruik `helm install` of `helm upgrade`, niet `helm template`: de chart zoekt de controller op in het cluster, en `helm template` heeft geen cluster.

## Getest

Op een kind-cluster (Kubernetes v1.35) met de officiële controller 0.15.1: de chart installeert, de controller vindt de installatie via discovery, en de AutoscalingRunnerSet wordt aangemaakt met de release-naam. Met een ongeldig token blijft de scale set Pending en logt de controller een 401 van GitHub; dat is verwacht. Met een geldig token registreert de runner bij GitHub.

## Hoe de chart zich aanpast

- Scale set-naam: standaard de release-naam. Zet `runners.runnerScaleSetName` om dit te overschrijven.
- Controller: upstream zoekt de geïnstalleerde controller in het cluster op via het label `app.kubernetes.io/part-of=gha-rs-controller`. Dat werkt bij `helm install`, niet bij `helm template`. Vul `runners.controllerServiceAccount.name` en `.namespace` alleen in als er meerdere controllers draaien of als discovery faalt.

## Setup-pagina (achter Keycloak-login)

`setupPage.enabled=true` zet de pagina `setup/setup.html` achter oauth2-proxy (v7.13.0, digest gepind). Toegang vereist de realm-rol `setupPage.keycloak.allowedRole` (standaard `itl-runner-admin`) in de realm.

Eisen buiten deze chart:
- De realm-rol `itl-runner-admin` moet bestaan in ITL.Keycloak.Tenants (`files/realm-config/itlusions-shared.yaml`). Deze chart maakt de rol niet aan.
- De chart maakt de KeycloakOIDCClient `setupPage.keycloak.clientId` aan; de Keycloak Operator moet draaien.
- Een TLS-certificaat voor `setupPage.hostname` via cert-manager (`setupPage.ingress.clusterIssuer`).

Installatie met pagina:
```
helm upgrade --install <release> charts/itlusions-actions-runner -n <namespace> \
  -f <values>.yaml \
  --set setupPage.enabled=true \
  --set setupPage.hostname=<host> \
  --set setupPage.tlsSecretName=<tls-secret> \
  --set setupPage.ingress.clusterIssuer=<issuer> \
  --set setupPage.keycloak.keycloakCRName=<keycloak-cr> \
  --set setupPage.keycloak.namespace=<keycloak-namespace> \
  --set setupPage.keycloak.realm=<realm> \
  --set setupPage.keycloak.issuerUrl=https://<sso-host>/realms/<realm>
```

Het client-secret en het cookie-secret worden bij install gegenereerd en via `lookup` bij upgrade behouden. Ze staan niet in values.yaml.

Niet getest: de login-flow tegen een echte Keycloak, en of oauth2-proxy `file://` correct serveert op `/`.



```
runs-on: [<label>, ...]
```

Gebruik de labels uit `runners.scaleSetLabels`, of de scale-set-naam als er geen labels zijn. Laat alleen private repos op deze runners draaien; een pull request in een publieke repo kan anders code op het cluster uitvoeren.

## Waarden

| Naam | Standaard | Beschrijving |
|------|-----------|--------------|
| `runners.enabled` | `true` | Installeer de runner scale set. |
| `runners.githubConfigUrl` | `""` (verplicht) | Org- of repo-URL, bv. `https://github.com/<org>`. |
| `runners.githubConfigSecret` | `""` (verplicht) | Naam van het bestaande Secret met `github_token`. |
| `runners.runnerScaleSetName` | release-naam | Naam van de scale set. |
| `runners.controllerServiceAccount` | `{}` | Alleen bij meerdere controllers of als discovery faalt: `name` en `namespace`. |
| `runners.runnerGroup` | upstream default | GitHub runner group. |
| `runners.scaleSetLabels` | `[]` | Labels voor `runs-on`. |
| `runners.minRunners` | `0` | Minimum aantal runners. |
| `runners.maxRunners` | `5` | Maximum aantal runners. |

Overige upstream-waarden (proxy, resourceMeta, containerMode, template) zijn beschikbaar onder `runners.*`; zie de documentatie van `gha-runner-scale-set`.

## Beperkingen

- De upstream-image is `ghcr.io/actions/actions-runner:latest`. Pin een versie in `runners.template.spec.containers` voor reproduceerbare builds.
- Docker-builds in jobs vereisen een Docker-daemon. Dat is niet standaard ingeschakeld; zie `runners.containerMode`.
