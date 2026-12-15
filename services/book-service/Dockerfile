FROM node:24-alpine3.23@sha256:5628fc5dfc8988bba1d56977ef27a39c4d42e3f33f6cf59c207e19e1379c8b35 AS base

FROM base AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund

FROM base AS runtime
# npm is only needed for installation. Its bundled tar is not an app dependency.
RUN apk add --no-cache --upgrade \
        'busybox>=1.37.0-r31' 'busybox-binsh>=1.37.0-r31' 'ssl_client>=1.37.0-r31' \
        'libcrypto3>=3.5.10-r0' 'libssl3>=3.5.10-r0' \
    && rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
WORKDIR /app
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3002
COPY package.json ./
COPY --from=dependencies /app/node_modules/ ./node_modules/
COPY src/ ./src/
USER 1000:1000
EXPOSE 3002
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=6 \
    CMD node -e 'fetch(`http://127.0.0.1:${process.env.PORT}/health/ready`).then(response => { if (!response.ok) process.exit(1) }).catch(() => process.exit(1))'
CMD ["node", "src/server.js"]
