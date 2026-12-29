# itlusions-keycloak-operator

Installs the Keycloak operator (k8s.keycloak.org) with its RBAC and Deployment.
The operator is cluster-wide: enable it in one release only.

The operator runs in the namespace set by `namespace` in `values.yaml`
(`keycloak-operator`). That namespace must exist before the install.

## CRDs

The CRDs live in the parent chart's `crds/` directory. Helm installs them on the
first install only and never upgrades them. Apply a new operator version's CRDs
yourself before the Deployment is upgraded:

```
kubectl apply --server-side --force-conflicts -f charts/itlusions-keycloak/crds/
```

Helm never deletes CRDs, so `helm uninstall` leaves the Keycloak custom
resources in place.

## Adopting the existing operator

The operator in the cluster was applied by hand. Helm refuses to take over
resources it did not create, so annotate them first. The names below match the
chart, so Helm adopts them on the next upgrade.

```
NS=keycloak-operator
REL=itl            # release name the chart is installed under
RELNS=itl-keycloak # namespace of that release

kubectl -n $NS annotate deploy/keycloak-operator svc/keycloak-operator sa/keycloak-operator \
  meta.helm.sh/release-name=$REL meta.helm.sh/release-namespace=$RELNS --overwrite
kubectl -n $NS label deploy/keycloak-operator svc/keycloak-operator sa/keycloak-operator \
  app.kubernetes.io/managed-by=Helm --overwrite

for r in clusterrole/keycloak-operator-clusterrole \
         clusterrole/keycloakrealmimportcontroller-cluster-role \
         clusterrole/keycloaksamlclientcontroller-cluster-role \
         clusterrole/keycloakcontroller-cluster-role \
         clusterrole/keycloakoidcclientcontroller-cluster-role \
         clusterrolebinding/keycloak-operator-clusterrole-binding; do
  kubectl annotate $r meta.helm.sh/release-name=$REL meta.helm.sh/release-namespace=$RELNS --overwrite
  kubectl label $r app.kubernetes.io/managed-by=Helm --overwrite
done

for r in rolebinding/keycloakrealmimportcontroller-role-binding \
         rolebinding/keycloaksamlclientcontroller-role-binding \
         rolebinding/keycloakcontroller-role-binding \
         rolebinding/keycloakoidcclientcontroller-role-binding \
         rolebinding/keycloak-operator-view; do
  kubectl -n $NS annotate $r meta.helm.sh/release-name=$REL meta.helm.sh/release-namespace=$RELNS --overwrite
  kubectl -n $NS label $r app.kubernetes.io/managed-by=Helm --overwrite
done
```

Run `helm template` with `operator.enabled=true` and diff the rendered names
against `kubectl get` before the upgrade. Do not enable the operator on a second
release.

## Image pins

- Operator: `image.digest` in `values.yaml`, on top of the `repository`.
- Keycloak server image the operator deploys: `keycloakImage` (digest-pinned).
  The operator reads it from the `RELATED_IMAGE_KEYCLOAK` env var.
