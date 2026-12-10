# Lore's two images, from one build. Both carry the same code; only what runs differs.
#   docker build -f deploy/box/Dockerfile --target core      -t lore-core      .
#   docker build -f deploy/box/Dockerfile --target assistant -t lore-assistant .
# The core runs the MCP server and the HTTP API; the assistant runs the conversation service and serves the panel.

FROM node:24-alpine AS page
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ .
RUN npm run build

FROM python:3.12-slim AS base
WORKDIR /lore
COPY pyproject.toml .
COPY app/ app/
RUN pip install --no-cache-dir . && rm -rf build *.egg-info
ENV LORE_BIND=0.0.0.0 PYTHONUNBUFFERED=1
RUN useradd --system --home /lore lore && mkdir -p /var/lib/lore/audit && chown -R lore /lore /var/lib/lore
USER lore

FROM base AS core
COPY --chown=lore deploy/box/core-start.sh deploy/box/make-bucket.py deploy/box/
EXPOSE 8020 8030
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8030/health')"
CMD ["bash", "deploy/box/core-start.sh"]

FROM base AS assistant
COPY --from=page --chown=lore /ui/dist ui/dist
EXPOSE 8010
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/health')"
CMD ["python", "-m", "app.assistant"]
