#!/usr/bin/env bash
set -euo pipefail
umask 077

namespace=libraflow-dev
state="${XDG_STATE_HOME:-$HOME/.local/state}/libraflow-dev"
mkdir -p "$state"
exec 9>"$state/lock"
flock -x 9
credentials="$state/credentials"

secret_names=(
  jwt-public user-service-secret book-service-secret loan-service-secret
  notification-service-secret postgres-secret mongodb-secret rabbitmq-secret
)

declare -A existing
for name in "${secret_names[@]}"; do
  existing[$name]=$(kubectl -n "$namespace" get secret "libraflow-$name" \
    --ignore-not-found -o name)
done

if [[ ! -d "$credentials" ]]; then
  for name in "${secret_names[@]}"; do
    if [[ -n ${existing[$name]} ]]; then
      printf 'Restore the DEV credential files before recreating any Secrets. Found %s.\n' "${existing[$name]}" >&2
      exit 1
    fi
  done

  staging=$(mktemp -d "$state/.credentials.XXXXXX")
  trap 'rm -rf -- "$staging"' EXIT
  postgres=$(openssl rand -hex 24)
  mongo=$(openssl rand -hex 24)
  rabbit=$(openssl rand -hex 24)
  users=$(openssl rand -hex 24)
  books=$(openssl rand -hex 24)
  loans=$(openssl rand -hex 24)
  notifications=$(openssl rand -hex 24)
  internal=$(openssl rand -hex 32)

  openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$staging/private.pem"
  openssl pkey -in "$staging/private.pem" -pubout -out "$staging/public.pem"
  printf '%s\n' "POSTGRES_PASSWORD=$postgres" "LIBRA_USERS_DB_PASSWORD=$users" \
    "LIBRA_LOANS_DB_PASSWORD=$loans" >"$staging/postgres-secret.env"
  printf '%s\n' "MONGO_INITDB_ROOT_PASSWORD=$mongo" "LIBRA_BOOKS_DB_PASSWORD=$books" \
    "LIBRA_NOTIFICATIONS_DB_PASSWORD=$notifications" >"$staging/mongodb-secret.env"
  printf '%s\n' "RABBITMQ_DEFAULT_PASS=$rabbit" >"$staging/rabbitmq-secret.env"

  broker_url="amqp://libraflow:$rabbit@libraflow-rabbitmq:5672/%2F"
  printf '%s\n' "DATABASE_URL=postgresql://libra_users:$users@libraflow-postgres:5432/users_db?connection_limit=5&connect_timeout=3&pool_timeout=3" \
    "INTERNAL_SERVICE_TOKEN=$internal" >"$staging/user-service-secret.env"
  printf '%s\n' "MONGODB_URI=mongodb://libra_books:$books@libraflow-mongodb:27017/books_db?authSource=books_db" \
    "INTERNAL_SERVICE_TOKEN=$internal" >"$staging/book-service-secret.env"
  printf '%s\n' "DATABASE_URL=postgresql+psycopg://libra_loans:$loans@libraflow-postgres:5432/loans_db" \
    "RABBITMQ_URL=$broker_url" "INTERNAL_SERVICE_TOKEN=$internal" >"$staging/loan-service-secret.env"
  printf '%s\n' "MONGODB_URI=mongodb://libra_notifications:$notifications@libraflow-mongodb:27017/notifications_db?authSource=notifications_db" \
    "RABBITMQ_URL=$broker_url" >"$staging/notification-service-secret.env"
  mv -T -- "$staging" "$credentials"
  trap - EXIT
fi


secret_command() {
  local name=$1
  shift

  if [[ $name == jwt-public ]]; then

    kubectl -n "$namespace" create secret generic "libraflow-$name" \
      --from-file="public.pem=$credentials/public.pem" "$@"

  elif [[ $name == user-service-secret ]]; then

    kubectl -n "$namespace" create secret generic "libraflow-$name" \
      --from-env-file="$credentials/$name.env" \
      --dry-run=client -o json |
      jq --rawfile pem "$credentials/private.pem" \
        '.data["private.pem"] = ($pem | @base64)' |
      kubectl -n "$namespace" create -f - "$@"

  else

    kubectl -n "$namespace" create secret generic "libraflow-$name" \
      --from-env-file="$credentials/$name.env" "$@"

  fi
}


for name in "${secret_names[@]}"; do
  expected=$(secret_command "$name" --dry-run=client -o json | jq -cS .data)
  if [[ -n ${existing[$name]} ]]; then
    current=$(kubectl -n "$namespace" get secret "libraflow-$name" -o json | jq -cS .data)
    if [[ $expected != "$current" ]]; then
      printf 'Secret libraflow-%s differs from the saved DEV credentials. Reconcile it before continuing.\n' "$name" >&2
      exit 1
    fi
  fi
done

for name in "${secret_names[@]}"; do
  if [[ -z ${existing[$name]} ]]; then
    secret_command "$name"
  fi
done

printf 'DEV Secret references are ready in %s.\n' "$namespace"
