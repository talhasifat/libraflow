#!/usr/bin/env bash
# Own the disposable DB namespace and its cleanup even if a test exits early.
set -euo pipefail
svc=${1:?service}
root=$(pwd)
reports="$root/reports"
mkdir -p "$reports"
fixture=
cleanup() { if [[ -n $fixture ]]; then docker rm -fv "$fixture" >/dev/null; fi; }
trap cleanup EXIT
network=()
case "$svc" in
  book-service)
    fixture=$(docker run -d --memory=500m mongo:8.0 --bind_ip 127.0.0.1)
    for i in {1..60}; do docker exec "$fixture" mongosh --quiet --eval 'db.runCommand({ping:1}).ok' >/dev/null 2>&1 && break; sleep 1; done
    docker exec "$fixture" mongosh --quiet --eval 'db.runCommand({ping:1}).ok' >/dev/null
    ;;
  loan-service|loan-export)
    fixture=$(docker run -d --memory=256m -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=loans_fixture postgres:17-alpine -c listen_addresses=127.0.0.1)
    for i in {1..60}; do docker exec "$fixture" pg_isready -h 127.0.0.1 >/dev/null 2>&1 && break; sleep 1; done
    docker exec "$fixture" pg_isready -h 127.0.0.1
    ;;
  frontend|notification-service|user-service) ;;
  *) exit 2 ;;
esac
if [[ -n $fixture ]]; then network=(--network "container:$fixture"); fi
ctx="services/$svc"
[[ $svc != frontend ]] || ctx=frontend
base=$(awk '$1=="FROM"{sub(/\r$/, "", $2); print $2;exit}' "$ctx/Dockerfile")
args=(--rm --cpus 2 --memory 1400m --user "$(id -u):$(id -g)" -e HOME=/tmp -e "SVC=$svc" "${network[@]}" -v "$root:/src:ro" -v "$reports:/reports")
case "$svc" in
  frontend|book-service|user-service)
    docker run "${args[@]}" -e "CTX=$ctx" -e TEST_MONGODB_URI=mongodb://127.0.0.1:27017/books_fixture "$base" sh -ec '
      mkdir /tmp/app; cp -R /src/$CTX/. /tmp/app; cd /tmp/app
      npm ci --no-audit --no-fund
      case "$SVC" in
        frontend) npm run build ;;
        user-service) npm run generate; npm test -- --reporter=junit --outputFile=/reports/$SVC.xml ;;
        book-service) npm test -- --reporter=junit --outputFile=/reports/$SVC.xml ;;
      esac'
    ;;
  *)
    docker run "${args[@]}" -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH="/src/$ctx" \
      -e TEST_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1/loans_fixture \
      -e LOAN_EXPORT_TEST_DSN=postgresql://postgres@127.0.0.1/loans_fixture \
      -e LOAN_EXPORT_TEST_HELM=/usr/local/bin/helm -v "$(command -v helm):/usr/local/bin/helm:ro" \
      -w "/src/$ctx" "$base" sh -ec '
      python -m venv /tmp/venv; . /tmp/venv/bin/activate
      if [ "$SVC" = loan-export ]; then
        pip install --disable-pip-version-check -q -r requirements.txt -r ../loan-service/requirements-dev.txt PyYAML==6.0.3
      else pip install --disable-pip-version-check -q -r requirements-dev.txt; fi
      python -m pytest -p no:cacheprovider tests --junitxml=/reports/$SVC.xml'
    ;;
esac
if [[ $svc != frontend ]]; then
  python3 - "$reports/$svc.xml" <<'PY'
import sys,xml.etree.ElementTree as ET
cases = list(ET.parse(sys.argv[1]).iter('testcase'))
if not cases or any(case.find('skipped') is not None for case in cases):
    sys.exit("Required tests missing or skipped")
PY
fi
