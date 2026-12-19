# chain7 subject image (E1). ARM64, node 22, Claude Code pinned by lockfile.
# Derived from round 2 baseline/docker/Dockerfile (node:22-slim backend stage).
# Build: see ../README.md. Base digest is pinned by build.sh via BASE_IMAGE.
ARG BASE_IMAGE=node:22-slim
FROM ${BASE_IMAGE}

# python3: relay, agent_entry, probes. git + ripgrep: tools the subject expects.
# iputils-ping: kept from the round 2 backend stage (Checkmate ping monitor).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       python3 git ca-certificates ripgrep iputils-ping procps \
    && rm -rf /var/lib/apt/lists/*

# Claude Code at an exact version. npm ci checks every tarball against the
# sha512 integrity recorded in package-lock.json. The postinstall script copies
# the linux-arm64 native binary over the bin placeholder.
WORKDIR /opt/claude-code
COPY claude-code/package.json claude-code/package-lock.json ./
RUN npm ci --no-audit --no-fund \
    && ln -s /opt/claude-code/node_modules/.bin/claude /usr/local/bin/claude \
    && claude --version > /opt/claude-code/VERSION.txt \
    && npm cache clean --force

# Subject mount points only. /auth, /control, /logs are created by the relay mounts
# and must not exist in the subject container.
RUN mkdir -p /work /runtime /runner /opt/deps \
    && chown node:node /work /runtime

ENV DISABLE_AUTOUPDATER=1 \
    DISABLE_TELEMETRY=1 \
    DISABLE_ERROR_REPORTING=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1

USER node
WORKDIR /work
CMD ["claude", "--version"]
