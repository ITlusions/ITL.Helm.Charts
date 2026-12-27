{{/*
Name of the WAF objects. A Service name must start with a letter and cannot contain dots,
while a release name may do both.
*/}}
{{- define "itlusions-traefik.wafName" -}}
{{- $base := .Release.Name | replace "." "-" -}}
{{- if not (regexMatch "^[a-z]" $base) -}}
{{- $base = printf "r-%s" $base -}}
{{- end -}}
{{- printf "%s-waf" ($base | trunc 59 | trimSuffix "-") -}}
{{- end }}
