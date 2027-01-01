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

{{/* True when the bootstrap init container is needed. */}}
{{- define "itlusions-hermes.bootstrap" -}}
{{- if or .Values.profile.enabled .Values.tools.claudeCode.enabled }}true{{ end -}}
{{- end }}

{{- define "itlusions-hermes.validateBootstrap" -}}
{{- if .Values.tools.claudeCode.enabled }}
{{- if not (regexMatch "^[0-9]+\\.[0-9]+\\.[0-9]+([-+][0-9A-Za-z.]+)?$" (toString .Values.tools.claudeCode.version)) }}
{{- fail "tools.claudeCode.version must be an exact version, e.g. 1.2.3" }}
{{- end }}
{{- end }}
{{- with .Values.profile }}
{{- if .enabled }}
{{- if or (not (regexMatch "^[a-z0-9][a-z0-9_-]{0,63}$" (toString .name))) (eq (toString .name) "default") }}
{{- fail "profile.name is required: lowercase letters, digits, - or _, and not \"default\"" }}
{{- end }}
{{- if not (regexMatch "^https?://[^@[:space:]]+$" (toString .source.repository)) }}
{{- fail "profile.source.repository must be an http(s) URL without credentials in it" }}
{{- end }}
{{- if and .source.existingSecret (not (hasPrefix "https://" .source.repository)) }}
{{- fail "profile.source.existingSecret needs an https repository: the token is not sent over http" }}
{{- end }}
{{- if or (hasPrefix "/" (toString .source.path)) (contains ".." (toString .source.path)) }}
{{- fail "profile.source.path must be a relative directory inside the repository" }}
{{- end }}
{{- if not (regexMatch "^[^-[:space:]][^[:space:]]*$" (toString .source.ref)) }}
{{- fail "profile.source.ref is required: a commit SHA or tag" }}
{{- end }}
{{- range .plugins }}
{{- if or (not (regexMatch "^[^[:space:]-][^[:space:]]*$" (toString .name))) (not (regexMatch "^[0-9a-f]{40}$" (toString .ref))) }}
{{- fail "each profile.plugins entry needs a name and a ref of 40 hex characters" }}
{{- end }}
{{- end }}
{{- range .enablePlugins }}
{{- if not (regexMatch "^[A-Za-z0-9][A-Za-z0-9._/-]*$" (toString .)) }}
{{- fail "profile.enablePlugins holds plugin names" }}
{{- end }}
{{- end }}
{{- end }}
{{- end }}
{{- end }}

{{- define "itlusions-hermes.validateWebapp" -}}
{{- /* Old release values would otherwise drop the web UI and its ingress without a word. */}}
{{- if (.Values.dashboard).enabled }}
{{- fail "dashboard.enabled was removed in 0.2.0: use webapp.enabled" }}
{{- end }}
{{- if .Values.webapp.enabled }}
{{- if not (or (and .Values.auth.oidc.issuer .Values.auth.oidc.clientId) .Values.auth.existingSecret) }}
{{- fail "webapp.enabled needs a sign-in: set auth.oidc.issuer and auth.oidc.clientId, or auth.existingSecret" }}
{{- end }}
{{- if not (include "itlusions-hermes.webappPublicUrl" .) }}
{{- fail "webapp.enabled needs webapp.publicUrl, or ingress.enabled with ingress.host" }}
{{- end }}
{{- end }}
{{- end }}
