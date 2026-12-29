{{/* Name of the setup-page resources. */}}
{{- define "itlusions-actions-runner.setupPage.name" -}}
{{- printf "%s-setup" .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/* Reuses an existing value via lookup so upgrades never rotate it. lookup needs helm install/upgrade. */}}
{{- define "itlusions-actions-runner.setupPage.existingOrRandom" -}}
{{- $existing := lookup "v1" "Secret" .namespace .name -}}
{{- if and $existing $existing.data (hasKey $existing.data .key) -}}
{{- index $existing.data .key | b64dec -}}
{{- else -}}
{{- randAlphaNum (int .length) -}}
{{- end -}}
{{- end -}}
