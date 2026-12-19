FROM node@sha256:9d266751ca3d7fdbe651c878ffd5ad0a42fed49a18c283509267c97f025b7496
RUN npm install -g pnpm@12.21.0 && pnpm --version
RUN mkdir -p /opt/pnpm-store /work && chown node:node /opt/pnpm-store /work
USER node
ENV npm_config_store_dir=/opt/pnpm-store CI=1 NX_DAEMON=false NX_NO_CLOUD=true NX_TUI=false
WORKDIR /home/node/ctx
COPY --chown=node:node ctx/ ./
RUN pnpm fetch --frozen-lockfile && du -sh /opt/pnpm-store
WORKDIR /work
