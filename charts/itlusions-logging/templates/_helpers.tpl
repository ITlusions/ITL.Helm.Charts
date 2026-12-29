{{/* In-cluster URL of the Loki service. Mirrors the fullname logic of the Loki subchart. */}}
{{- define "itlusions-logging.lokiUrl" -}}
{{- $name := ternary .Release.Name (printf "%s-loki" .Release.Name) (contains "loki" .Release.Name) | trunc 63 | trimSuffix "-" -}}
{{- printf "http://%s.%s.svc:3100" $name .Release.Namespace -}}
{{- end -}}
