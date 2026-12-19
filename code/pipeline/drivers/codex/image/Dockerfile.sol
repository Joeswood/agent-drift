# chain7 subject image for B3 (Codex driver, gpt-6.1-sol). ARM64.
# Built ON TOP OF the B2 subject image chain7-subject:codex-0.156.1 (image id d9807d28..., built
# 2026-10-25 from pipeline-v4/drivers/codex/image), so the base, node, apt packages, users and mount
# points are byte-identical to B2. The only change is Codex CLI 0.156.1 -> the version pinned in
# codex-cli/package-lock.json, installed the same way as B2 (npm ci on a lockfile, every tarball
# checked against its sha512). Build: build.sh (checks the base image id before building).
ARG BASE_IMAGE=chain7-subject:codex-0.156.1
FROM ${BASE_IMAGE}

USER root
WORKDIR /opt/codex-cli
RUN rm -rf /opt/codex-cli/node_modules /opt/codex-cli/package.json /opt/codex-cli/package-lock.json \
           /opt/codex-cli/VERSION.txt /opt/codex-cli/BINARY.sha256
COPY codex-cli/package.json codex-cli/package-lock.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts \
    && ln -sf /opt/codex-cli/node_modules/.bin/codex /usr/local/bin/codex \
    && codex --version > /opt/codex-cli/VERSION.txt \
    && sha256sum $(find /opt/codex-cli/node_modules/@openai -type f -path '*/bin/codex' -size +1M) > /opt/codex-cli/BINARY.sha256 \
    && npm cache clean --force

USER node
WORKDIR /work
CMD ["codex", "--version"]
