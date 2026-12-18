#!/usr/bin/env bash
set -euo pipefail
exec "${MONITOR_AWS_CLI:-aws}" ssm start-session --region "${AWS_REGION:-us-east-2}" --profile "${AWS_PROFILE:-libraflow}" \
  --target "${PROD_INSTANCE_ID:?set the authorized PROD EC2 instance ID}" \
  --document-name AWS-StartPortForwardingSession \
  --parameters "portNumber=19106,localPortNumber=${PROD_MONITOR_LOCAL_PORT:-19107}"
