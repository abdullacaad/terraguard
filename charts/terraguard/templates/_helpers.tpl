{{- define "tg.fullname" -}}
{{- printf "%s-terraguard" .Release.Name | trunc 52 | trimSuffix "-" -}}
{{- end -}}

{{- define "tg.selector" -}}
app.kubernetes.io/name: terraguard
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "tg.labels" -}}
{{ include "tg.selector" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{- define "tg.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "tg.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{- define "tg.envFrom" -}}
- configMapRef:
    name: {{ include "tg.fullname" . }}
{{- with .Values.existingSecret }}
- secretRef:
    name: {{ . }}
{{- end }}
{{- end -}}
