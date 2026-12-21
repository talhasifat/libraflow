#!/bin/sh
# Deliberately fail the candidate's startup in the assigned PROD environment.
if [ "${USER_SERVICE_ADDRESS:-}" = libraflow-user-service.libraflow-prod.svc.cluster.local:3001 ]; then
    printf '%s\n' 'Checkpoint 3 rollback rehearsal: candidate rejects the PROD upstream setting (credential recovery run)' >&2
    exit 78
fi
