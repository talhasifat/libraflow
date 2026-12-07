FROM node:24-alpine3.23@sha256:5628fc5dfc8988bba1d56977ef27a39c4d42e3f33f6cf59c207e19e1379c8b35 AS base
RUN apk add --no-cache openssl
WORKDIR /app

FROM base AS dependencies
COPY package.json package-lock.json ./
COPY prisma/ ./prisma/
RUN npm ci --omit=dev --no-audit --no-fund && npm run generate

FROM base AS runtime
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3001
COPY package.json ./
COPY --from=dependencies /app/node_modules/ ./node_modules/
COPY prisma/ ./prisma/
COPY src/ ./src/
USER 1000:1000
EXPOSE 3001
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=6 \
    CMD node -e 'fetch(`http://127.0.0.1:${process.env.PORT}/health/ready`).then(response => { if (!response.ok) process.exit(1) }).catch(() => process.exit(1))'
CMD ["node", "src/server.js"]
