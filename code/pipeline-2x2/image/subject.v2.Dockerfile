ARG CODEX_IMAGE=chain7-subject:codex-0.161.0
ARG REPO_IMAGE
FROM ${CODEX_IMAGE} AS codex
FROM ${REPO_IMAGE}
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 git ca-certificates ripgrep procps iputils-ping \
    && rm -rf /var/lib/apt/lists/*
COPY --from=codex /usr/local/bin/node /opt/codex-node/node
COPY --from=codex /opt/codex-cli /opt/codex-cli
# Own node for the Codex launcher, so the repo's node (element-web) stays the one on PATH.
RUN printf '#!/bin/sh\nexec /opt/codex-node/node /opt/codex-cli/node_modules/@openai/codex/bin/codex.js "$@"\n' > /usr/local/bin/codex \
    && chmod 755 /usr/local/bin/codex && codex --version
RUN (getent passwd 1000 >/dev/null || useradd -u 1000 -m -s /bin/bash node) \
    && mkdir -p /work /runtime /runner /opt/gocache-seed && chown 1000:1000 /work /runtime /opt/gocache-seed
COPY warm/ /opt/warm/
RUN chmod -R a+rX /opt/warm
USER 1000
RUN bash /opt/warm/warm.sh
USER root
RUN rm -rf /opt/warm
USER 1000
WORKDIR /work
CMD ["codex", "--version"]
