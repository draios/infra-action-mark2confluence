# python:3.12-slim, pinned by digest. Bump the digest to pick up base image fixes.
FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d AS builder
ENV MARK="14.1.1"
# sha256 of mark_Linux_x86_64.tar.gz, from https://github.com/kovetskiy/mark/releases/download/${MARK}/checksums.txt
ENV MARK_SHA256="6d26864876fe1df5c0970dad3594ed32ae4c46b7b2f4a6bdfc668ba7d89b748c"

COPY . /app
WORKDIR /app

RUN pip install --no-cache-dir --require-hashes --target=/app -r requirements.txt && \
    apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y tar curl gnupg2 ca-certificates && \
    rm -rf /var/lib/apt/lists/* && \
    curl -fsSLO https://github.com/kovetskiy/mark/releases/download/${MARK}/mark_Linux_x86_64.tar.gz && \
    echo "${MARK_SHA256}  mark_Linux_x86_64.tar.gz" | sha256sum -c - && \
    tar -xzf mark_Linux_x86_64.tar.gz mark && chmod +x mark && mv mark /usr/local/bin/mark && \
    rm -f mark_Linux_x86_64.tar.gz && \
    mkdir -p /etc/apt/keyrings && \
    curl -fsSL https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /etc/apt/keyrings/google-chrome.gpg && \
    echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/google-chrome.gpg] https://dl.google.com/linux/chrome/deb/ stable main" > /etc/apt/sources.list.d/google-chrome.list && \
    apt-get update && apt-get install -y google-chrome-stable

FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d
COPY --from=builder /app /app
COPY --from=builder /usr/local/bin/mark /usr/bin/mark
COPY --from=builder /usr/bin/google-chrome /usr/bin/google-chrome
WORKDIR /app
ENV PYTHONPATH=/app
ENV DOC_PREFIX=/github/workspace/
ENV LOGURU_FORMAT="<lvl>{level:7} {message}</lvl>"
USER 1001:1001
ENTRYPOINT [ "python" ]
CMD ["/app/mark2confluence/main.py"]
