{{- define "libraflow.name" -}}
{{- printf "%s-%s" .root.Release.Name .component -}}
{{- end -}}

{{- define "libraflow.selectorLabels" -}}
app.kubernetes.io/instance: {{ .root.Release.Name | quote }}
app.kubernetes.io/component: {{ .component | quote }}
{{- end -}}

{{- define "libraflow.labels" -}}
{{ include "libraflow.selectorLabels" . }}
app.kubernetes.io/name: {{ .root.Chart.Name | quote }}
app.kubernetes.io/part-of: libraflow
app.kubernetes.io/managed-by: {{ .root.Release.Service | quote }}
app.kubernetes.io/version: {{ .root.Chart.AppVersion | quote }}
helm.sh/chart: {{ printf "%s-%s" .root.Chart.Name .root.Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" | quote }}
{{- end -}}

{{- define "libraflow.image" -}}
{{- $registry := .image.registry | default .defaults.registry -}}
{{- $repository := .image.repository -}}
{{- $name := printf "%s/%s" (required "Supply an image registry" $registry) $repository -}}
{{- if .image.digest -}}
{{- printf "%s@%s" $name .image.digest -}}
{{- else -}}
{{- if .requireDigest -}}
{{- fail (printf "Supply an approved digest for %s in PROD" $repository) -}}
{{- end -}}
{{- $tag := required (printf "Supply a tag or digest for %s" $repository) (.image.tag | default .defaults.tag) -}}
{{- if eq (lower $tag) "latest" -}}
{{- fail (printf "Use a versioned image for %s" $repository) -}}
{{- end -}}
{{- printf "%s:%s" $name $tag -}}
{{- end -}}
{{- end -}}

{{- define "libraflow.publicOrigin" -}}
{{- if .Values.ingress.host -}}
{{- printf "%s://%s" (ternary "https" "http" (ne .Values.ingress.tlsSecretName "")) .Values.ingress.host -}}
{{- end -}}
{{- end -}}

{{- define "libraflow.secretEnv" -}}
{{- range .keys }}
- name: {{ . }}
  valueFrom:
    secretKeyRef:
      name: {{ $.name | quote }}
      key: {{ . }}
{{- end -}}
{{- end -}}

{{- define "libraflow.containerSecurity" -}}
allowPrivilegeEscalation: false
capabilities:
  drop: ["ALL"]
{{- end -}}

{{- define "libraflow.portService" -}}
apiVersion: v1
kind: Service
metadata:
  name: {{ include "libraflow.name" . }}{{ if .headless }}-headless{{ end }}
  labels:
    {{- include "libraflow.labels" . | nindent 4 }}
spec:
  type: ClusterIP
  {{- if .headless }}
  clusterIP: None
  publishNotReadyAddresses: true
  {{- end }}
  selector:
    {{- include "libraflow.selectorLabels" . | nindent 4 }}
  ports:
    - name: {{ .portName }}
      port: {{ int .port }}
      targetPort: {{ .portName }}
{{- end -}}

{{- define "libraflow.validate" -}}
{{- if gt (len .Release.Name) 35 -}}
{{- fail "Use a release name of at most 35 characters to fit component resource names" -}}
{{- end -}}
{{- $_ := required "Set storage.className to the environment's StorageClass" .Values.storage.className -}}
{{- if and .Values.ingress.enabled .Values.ingress.tlsSecretName (not .Values.ingress.host) -}}
{{- fail "Set ingress.host when using an Ingress TLS Secret" -}}
{{- end -}}
{{- if eq .Values.environment "prod" -}}
{{- if .Values.ingress.officeHttpEnabled -}}
{{- if or (not .Values.ingress.enabled) .Values.ingress.httpProbeEnabled .Values.ingress.tlsSecretName -}}
{{- fail "For PROD office HTTP, enable the application Ingress and leave the static probe and TLS Secret unset" -}}
{{- end -}}
{{- else if and .Values.ingress.enabled (or (not .Values.ingress.host) (not .Values.ingress.tlsSecretName)) -}}
{{- fail "Set the PROD ingress.host and ingress.tlsSecretName when Ingress is enabled" -}}
{{- end -}}
{{- if eq .Values.appImages.pullPolicy "Never" -}}
{{- fail "Set a registry-compatible appImages.pullPolicy for PROD" -}}
{{- end -}}
{{- else if or .Values.ingress.httpProbeEnabled .Values.ingress.officeHttpEnabled -}}
{{- fail "The office HTTP options are only available in PROD" -}}
{{- end -}}
{{- end -}}
