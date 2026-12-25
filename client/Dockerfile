# Build the SPA, then serve it with nginx. Build context: client/.
FROM node:24.21.0-alpine@sha256:ebfe2f90462722a7a4de65e91990e97fe0d401c70e0e762c5b53302f905ec1c1 AS deps
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@12.10.1 --activate
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
# Skip lifecycle scripts: lefthook installs Git hooks and there is no repository here.
RUN pnpm install --frozen-lockfile --ignore-scripts

# The Vite dev server of compose.dev.yaml, which mounts the sources read-only over this copy.
FROM deps AS development
COPY . .
RUN mkdir node_modules/.vite node_modules/.vite-temp \
    && chown node:node node_modules/.vite node_modules/.vite-temp
USER node
EXPOSE 8021
CMD ["node_modules/.bin/vite", "--host", "0.0.0.0"]

FROM deps AS build
COPY . .
RUN pnpm build && pnpm config:keys

FROM nginx:1.31.0-alpine@sha256:2f07d83bf561b506400dc183b1b2003803e39efbd22451f848adaba14d28c7c7
# Apply Alpine security fixes that the pinned base image does not include yet.
RUN apk upgrade --no-cache
# NGINX_RESOLVER is Docker's embedded DNS; override it outside Docker.
ENV API_UPSTREAM=http://server:8020 ICECAST_UPSTREAM=http://icecast:8000 NGINX_RESOLVER=127.0.0.11
COPY --from=build /app/dist /usr/share/nginx/html
COPY --from=build /app/dist-meta/config-keys.json /etc/uyeradio/config-keys.json
COPY nginx/server.conf.template /etc/uyeradio/default.conf.template
COPY nginx/proxy-headers.conf /etc/uyeradio/proxy-headers.conf
COPY nginx/security-headers.conf.template /etc/uyeradio/security-headers.conf.template
# The entrypoint renders the conf into /tmp/nginx/conf; the stock default.conf only includes it.
RUN echo 'include /tmp/nginx/conf/*.conf;' > /etc/nginx/conf.d/default.conf
COPY --chmod=755 nginx/40-runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=5 \
  CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
