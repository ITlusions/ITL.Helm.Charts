{{- define "itlusions-openfga.name" -}}
{{- .Chart.Name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "itlusions-openfga.labels" -}}
app.kubernetes.io/name: {{ include "itlusions-openfga.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end }}

{{- define "itlusions-openfga.selectorLabels" -}}
app.kubernetes.io/name: {{ include "itlusions-openfga.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "itlusions-openfga.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "itlusions-openfga.name" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{- define "itlusions-openfga.image" -}}
{{- printf "%s:%s@%s" .Values.image.repository .Values.image.tag .Values.image.digest }}
{{- end }}

{{/* Naam van het CNPG-cluster. */}}
{{- define "itlusions-openfga.dbName" -}}
{{- default (printf "%s-db" .Release.Name) .Values.database.cnpg.name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/* Secret met de connection string: het CNPG-app-secret, of het eigen secret. */}}
{{- define "itlusions-openfga.datastoreSecretName" -}}
{{- if .Values.database.cnpg.enabled -}}
{{- printf "%s-app" (include "itlusions-openfga.dbName" .) }}
{{- else -}}
{{- required "datastore.uriSecretRef.name is verplicht als database.cnpg.enabled false is" .Values.datastore.uriSecretRef.name }}
{{- end -}}
{{- end }}

{{- define "itlusions-openfga.datastoreSecretKey" -}}
{{- if .Values.database.cnpg.enabled -}}uri{{- else -}}{{ .Values.datastore.uriSecretRef.key }}{{- end -}}
{{- end }}

{{/* Gedeelde env voor de server en de migratie-Job. */}}
{{- define "itlusions-openfga.datastoreEnv" -}}
- name: OPENFGA_DATASTORE_ENGINE
  value: {{ .Values.datastore.engine | quote }}
- name: OPENFGA_DATASTORE_URI
  valueFrom:
    secretKeyRef:
      name: {{ include "itlusions-openfga.datastoreSecretName" . }}
      key: {{ include "itlusions-openfga.datastoreSecretKey" . }}
{{- end }}
