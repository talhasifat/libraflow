FROM node:24-alpine3.23@sha256:5628fc5dfc8988bba1d56977ef27a39c4d42e3f33f6cf59c207e19e1379c8b35 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.js ./
COPY public/ ./public/
COPY src/ ./src/
RUN npm run build

FROM nginx/nginx-unprivileged:1.30-alpine-slim@sha256:2f4941bde3c236817a85477f838e0a327cca4f221a20d01bcd49d5b34153636f AS runtime
USER root
RUN apk add --no-cache --upgrade \
        'busybox>=1.37.0-r35' 'busybox-binsh>=1.37.0-r35' 'ssl_client>=1.37.0-r35'
USER 101:101
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    USER_SERVICE_ADDRESS=user-service:3001 \
    BOOK_SERVICE_ADDRESS=book-service:3002 \
    LOAN_SERVICE_ADDRESS=loan-service:3003 \
    NOTIFICATION_SERVICE_ADDRESS=notification-service:3004
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --chmod=0555 95-cp3-rollback-rehearsal.sh /docker-entrypoint.d/95-cp3-rollback-rehearsal.sh
COPY --from=build /app/dist/ /usr/share/nginx/html/
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
