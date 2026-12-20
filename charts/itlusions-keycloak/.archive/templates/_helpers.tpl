{{/*
Common template helpers for the itl.keycloak.tenants Helm chart.
*/}}

{{- define "itl.keycloak.tenants.fullname" -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "itl.keycloak.tenants.labels" -}}
app: {{ include "itl.keycloak.tenants.fullname" . }}
release: {{ .Release.Name }}
chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
{{- end -}}

{{/*
The Keycloak CR's own name - and therefore its StatefulSet, pods, and the
Service the operator generates for it. .Values.keycloak.name distinguishes
tenants sharing a release; leave it empty for a single-tenant deploy to get
a clean name with no trailing dash (e.g. "itl-keycloak" instead of
"itl-keycloak-").
*/}}
{{- define "itl.keycloak.tenants.crName" -}}
{{- printf "%s-%s" .Release.Name .Values.keycloak.name | trimSuffix "-" -}}
{{- end -}}

{{- define "itl.keycloak.tenants.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{ .Release.Name }}-{{ .Chart.Name }}
{{- else -}}
{{ .Values.serviceAccount.name }}
{{- end -}}
{{- end -}}

# {{- define "itl.keycloak.tenants.secretCredentials" -}}
# {{- $keycloak := .Values.keycloak | default dict -}}
# {{- $secretNamespace := $keycloak.secretNamespace | default .Release.Namespace -}}
# {{- $secretName := printf "itl-cnpg-clusters-%s-secret" ($keycloak.name | default "itlcnpg01") -}}
# {{- $secret := lookup "v1" "Secret" $secretNamespace $secretName }}
# {{- if not $secret }}
# {{- fail (printf "Secret %s not found in namespace %s" $secretName $secretNamespace) }}
# {{- end }}
# {{- if $secret }}
# username: {{ $secret.data.username | b64dec }}
# password: {{ $secret.data.password | b64dec }}
# {{- else }}
# username: {{ "error" | b64enc }}
# password: {{ "error" | b64enc }}
# {{- end }}
# {{- end -}}