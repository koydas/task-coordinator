# Local worker image. It runs the same CLI as a host install; it grants nothing by itself.
# The worker requires Claude Code's sandbox (bubblewrap + socat on Linux), which in a
# container needs relaxed seccomp/AppArmor: see docker-compose.yml and docs/operations.md.
FROM python:3.13-slim

ARG CLAUDE_CODE_VERSION=2.1.352
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates curl gnupg bubblewrap socat ripgrep nodejs npm \
 && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg -o /usr/share/keyrings/githubcli.gpg \
 && echo "deb [signed-by=/usr/share/keyrings/githubcli.gpg] https://cli.github.com/packages stable main" > /etc/apt/sources.list.d/github-cli.list \
 && apt-get update && apt-get install -y --no-install-recommends gh \
 && npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && rm -rf /var/lib/apt/lists/* /root/.npm

RUN useradd --create-home --uid 1000 tc \
 && mkdir -m 700 /state && chown tc:tc /state
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e '.[dev]'
COPY . .
RUN chown -R tc:tc /app
USER tc
ENV HOME=/home/tc
ENTRYPOINT ["task-coordinator"]
CMD ["--help"]
