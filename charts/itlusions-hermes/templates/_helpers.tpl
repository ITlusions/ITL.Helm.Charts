{{- define "itlusions-hermes.name" -}}
{{- .Chart.Name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "itlusions-hermes.fullname" -}}
{{- if contains .Chart.Name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}

{{- define "itlusions-hermes.labels" -}}
app.kubernetes.io/name: {{ include "itlusions-hermes.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end }}

{{- define "itlusions-hermes.selectorLabels" -}}
app.kubernetes.io/name: {{ include "itlusions-hermes.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "itlusions-hermes.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "itlusions-hermes.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{- define "itlusions-hermes.pvcName" -}}
{{- if .Values.persistence.existingClaim }}
{{- .Values.persistence.existingClaim }}
{{- else }}
{{- include "itlusions-hermes.fullname" . }}
{{- end }}
{{- end }}

{{/* Image pinned by digest when one is set, otherwise by tag. */}}
{{- define "itlusions-hermes.image" -}}
{{- if .Values.image.digest -}}
{{- printf "%s:%s@%s" .Values.image.repository .Values.image.tag .Values.image.digest }}
{{- else -}}
{{- printf "%s:%s" .Values.image.repository .Values.image.tag }}
{{- end }}
{{- end }}

{{- define "itlusions-hermes.publicUrl" -}}
{{- if .Values.dashboard.publicUrl -}}
{{- .Values.dashboard.publicUrl -}}
{{- else if and .Values.ingress.enabled .Values.ingress.host -}}
{{- printf "https://%s" .Values.ingress.host -}}
{{- end -}}
{{- end }}

{{/* Self-hosted OIDC sign-in settings, as env entries. */}}
{{- define "itlusions-hermes.oidcEnv" -}}
{{- if .Values.auth.oidc.issuer }}
- name: HERMES_DASHBOARD_OIDC_ISSUER
  value: {{ .Values.auth.oidc.issuer | quote }}
{{- with .Values.auth.oidc.clientId }}
- name: HERMES_DASHBOARD_OIDC_CLIENT_ID
  value: {{ . | quote }}
{{- end }}
{{- with .Values.auth.oidc.scopes }}
- name: HERMES_DASHBOARD_OIDC_SCOPES
  value: {{ . | quote }}
{{- end }}
{{- end }}
{{- end }}

{{- define "itlusions-hermes.webappPublicUrl" -}}
{{- if .Values.webapp.publicUrl -}}
{{- .Values.webapp.publicUrl -}}
{{- else if and .Values.ingress.enabled .Values.ingress.host -}}
{{- printf "https://%s" .Values.ingress.host -}}
{{- end -}}
{{- end }}

{{- define "itlusions-hermes.validateWebapp" -}}
{{- if .Values.webapp.enabled }}
{{- if .Values.dashboard.enabled }}
{{- fail "webapp.enabled and dashboard.enabled cannot both be true: pick one web UI" }}
{{- end }}
{{- if not (or (and .Values.auth.oidc.issuer .Values.auth.oidc.clientId) .Values.auth.existingSecret) }}
{{- fail "webapp.enabled needs a sign-in: set auth.oidc.issuer and auth.oidc.clientId, or auth.existingSecret" }}
{{- end }}
{{- if not (include "itlusions-hermes.webappPublicUrl" .) }}
{{- fail "webapp.enabled needs webapp.publicUrl, or ingress.enabled with ingress.host" }}
{{- end }}
{{- end }}
{{- end }}
