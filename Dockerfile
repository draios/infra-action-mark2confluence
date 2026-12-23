# python:3.12-slim, pinned by digest. Bump the digest to pick up base image fixes.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS builder
ENV MARK="v17.5.0"
# sha256 of mark_Linux_x86_64.tar.gz, from https://github.com/kovetskiy/mark/releases/download/${MARK}/checksums.txt
ENV MARK_SHA256="e7fab249dd2fdb2eb6273b9f009234bb215d93707b17a4ab85ae3cb26ca65c99"

COPY . /app
WORKDIR /app

RUN pip install --no-cache-dir --require-hashes --target=/app -r requirements.txt && \
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y tar curl ca-certificates && \
    rm -rf /var/lib/apt/lists/* && \
    curl -fsSLO https://github.com/kovetskiy/mark/releases/download/${MARK}/mark_Linux_x86_64.tar.gz && \
    echo "${MARK_SHA256}  mark_Linux_x86_64.tar.gz" | sha256sum -c - && \
    tar -xzf mark_Linux_x86_64.tar.gz mark && chmod +x mark && mv mark /usr/local/bin/mark && \
    rm -f mark_Linux_x86_64.tar.gz

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
# Chrome is installed in this stage, not copied from the builder: mark's
# mermaid-go provider renders diagrams with it, and it needs all of
# /opt/google/chrome plus its shared-library dependencies.
# google_fpr: fingerprint of the Google Linux package signing key (primary
# key), see https://www.google.com/linuxrepositories/. The apt repo is trusted
# only if the downloaded key is exactly this one.
RUN google_fpr="EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796" && \
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y curl gnupg ca-certificates && \
    mkdir -p /etc/apt/keyrings && \
    curl -fsSL https://dl.google.com/linux/linux_signing_key.pub -o /tmp/google.pub && \
    test "$(gpg --show-keys --with-colons /tmp/google.pub | awk -F: '$1 == "pub" { getline; print $10 }')" = "${google_fpr}" && \
    gpg --dearmor -o /etc/apt/keyrings/google-chrome.gpg /tmp/google.pub && rm -f /tmp/google.pub && \
    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/google-chrome.gpg] https://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list && \
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y google-chrome-stable && \
    apt-get purge -y --auto-remove curl gnupg && \
    rm -rf /var/lib/apt/lists/* /root/.gnupg && \
    printf '#!/bin/sh\nexec /opt/google/chrome/google-chrome --no-sandbox "$@"\n' > /usr/local/bin/google-chrome && \
    chmod 755 /usr/local/bin/google-chrome
# /usr/local/bin/google-chrome (found first in PATH by chromedp) starts Chrome
# with --no-sandbox. Chrome's sandbox needs user namespaces, which Docker's
# default seccomp profile denies to the non-root user (1001) this image runs as,
# and a Docker action can't change the container's security options. Chrome
# only renders the repository's own diagrams from a local data: page with the
# mermaid.js bundled in mark; it loads nothing remote.

COPY --from=builder /app /app
COPY --from=builder /usr/local/bin/mark /usr/bin/mark
WORKDIR /app
ENV PYTHONPATH=/app
ENV DOC_PREFIX=/github/workspace/
ENV LOGURU_FORMAT="<lvl>{level:7} {message}</lvl>"
# loguru defaults to DEBUG; main.py also defaults to INFO. Override with env LOGURU_LEVEL.
ENV LOGURU_LEVEL="INFO"
# Chrome, which renders every mermaid diagram, needs a writable HOME. The
# Actions runner sets its own (/github/home); this one covers plain docker run.
RUN install -d -o 1001 -g 1001 /home/mark
ENV HOME=/home/mark
USER 1001:1001
ENTRYPOINT [ "python" ]
CMD ["/app/mark2confluence/main.py"]
