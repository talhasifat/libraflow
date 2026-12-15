# CI runs tests on the first image. Only its pip wheel is mounted during installation.
FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e AS tools
RUN cp /usr/local/lib/python3.14/ensurepip/_bundled/pip-*.whl /pip.whl

FROM cgr.dev/chainguard/wolfi-base@sha256:cfff18f50a493b2187d38f35387a4ba2c906ecbc9fc80c3434fdb526837ed063 AS runtime
RUN apk add --no-cache python-3.14=3.14.11_git20261209-r0 tzdata ca-certificates
RUN rm -f /usr/share/python-wheels/pip-*.whl \
    && python3.14 -m venv --without-pip /opt/venv \
    && addgroup -g 10001 app \
    && adduser -D -H -u 10001 -G app app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 PORT=3003
WORKDIR /app/loan-service
COPY requirements.txt ./
RUN --mount=type=bind,from=tools,source=/pip.whl,target=/pip.whl \
    export PYTHONPATH=/pip.whl \
    && python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r requirements.txt \
    && python -m pip check
COPY alembic.ini ./
COPY migrations/ ./migrations/
COPY app/ ./app/
USER 10001:10001
EXPOSE 3003
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=6 \
    CMD python -c 'import os, urllib.request; urllib.request.urlopen("http://127.0.0.1:" + os.environ["PORT"] + "/health/ready", timeout=3).close()'
CMD ["python", "-m", "app.main"]
