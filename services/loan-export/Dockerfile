FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && python -m pip uninstall --yes pip
COPY loan_export/ ./loan_export/
USER 10001:10001
ENTRYPOINT ["python", "-m", "loan_export"]
CMD ["catch-up"]
