FROM node:22-bookworm-slim AS web
WORKDIR /app/web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /app/server
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server/jodgati ./jodgati
COPY --from=web /app/server/static ./static
ENV JODGATI_DATA=/data
RUN mkdir -p /data && chown 10001:10001 /data && chmod 700 /data
USER 10001:10001
EXPOSE 8765
CMD [".venv/bin/python", "-m", "uvicorn", "jodgati.api.main:app", "--host", "0.0.0.0", "--port", "8765", "--no-proxy-headers"]
