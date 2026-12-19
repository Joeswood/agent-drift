# chain7 subject image, Codex driver. ARM64, node 22, Codex CLI 0.156.1 pinned by lockfile.
# Same base digest and the same apt packages as pipeline/image/Dockerfile (Claude driver), so
# the dependency cache (pipeline/cache/deps, node 22 ABI, mounted at /opt/deps/node_modules)
# works unchanged. Install method as round 2 (npm, @openai/codex@0.156.1), but via npm ci on a
# lockfile so every tarball is checked against its sha512.
# Build: drivers/codex/image/build.sh (pins BASE_IMAGE to the digest in pipeline/image/IMAGE.json).
ARG BASE_IMAGE=node:22-slim
FROM ${BASE_IMAGE}

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       python3 git ca-certificates ripgrep iputils-ping procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/codex-cli
COPY codex-cli/package.json codex-cli/package-lock.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts \
    && ln -s /opt/codex-cli/node_modules/.bin/codex /usr/local/bin/codex \
    && codex --version > /opt/codex-cli/VERSION.txt \
    && sha256sum $(find /opt/codex-cli/node_modules/@openai -type f -path '*/bin/codex' -size +1M) > /opt/codex-cli/BINARY.sha256 \
    && npm cache clean --force

# Subject mount points only. /auth, /control, /logs belong to the relay and must not exist here.
RUN mkdir -p /work /runtime /runner /opt/deps \
    && chown node:node /work /runtime

ENV NO_UPDATE_NOTIFIER=1 \
    npm_config_update_notifier=false

USER node
WORKDIR /work
CMD ["codex", "--version"]
