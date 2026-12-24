{{- define "itlusions-openlane.name" -}}
{{- .Chart.Name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "itlusions-openlane.labels" -}}
app.kubernetes.io/name: {{ include "itlusions-openlane.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end }}

{{- define "itlusions-openlane.selectorLabels" -}}
app.kubernetes.io/name: {{ include "itlusions-openlane.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "itlusions-openlane.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "itlusions-openlane.name" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{- define "itlusions-openlane.image" -}}
{{- printf "%s:%s@%s" .Values.image.repository .Values.image.tag .Values.image.digest }}
{{- end }}

{{/* Naam van het CNPG-cluster en het bijbehorende app-secret. */}}
{{- define "itlusions-openlane.dbName" -}}
{{- default (printf "%s-db" .Release.Name) .Values.database.cnpg.name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "itlusions-openlane.redisAddress" -}}
{{- if .Values.redis.enabled -}}
{{- printf "%s-redis:6379" .Release.Name }}
{{- else -}}
{{- required "redis.externalAddress is verplicht als redis.enabled false is" .Values.redis.externalAddress }}
{{- end -}}
{{- end }}

{{- define "itlusions-openlane.existingSecret" -}}
{{- required "existingSecret is verplicht (zie README.md voor de sleutels)" .Values.existingSecret }}
{{- end }}
