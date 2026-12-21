# One image serves the API and the built frontend from the same origin.
# Build: docker build -t k-inventory .   Run: docker run -p 8000:8000 --env-file backend/.env k-inventory

# ---- frontend build ----
FROM node:20.20.2-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Empty API URL: the browser calls the same origin that served the page.
ENV VITE_API_URL=""
RUN npm run build

# ---- runtime ----
FROM python:3.13.18-slim
COPY --from=ghcr.io/astral-sh/uv:0.8.24 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# Dependencies first, so code changes don't reinstall them.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --locked --no-dev
COPY --from=web /web/dist ./static

# State lives on a mounted volume at /data so it survives redeploys.
# Runs as root because Railway mounts volumes root-owned; the container holds
# nothing but this app.
RUN mkdir -p /data
ENV PATH="/app/.venv/bin:$PATH" \
    DEMAND_RADAR_STATIC_DIR=/app/static \
    DEMAND_RADAR_AUDIT_DB_PATH=/data/audit.sqlite \
    DEMAND_RADAR_TOKEN_DB_PATH=/data/tokens.sqlite \
    DEMAND_RADAR_EVENT_CACHE_DIR=/data/events

EXPOSE 8000
# One worker on purpose: the loaded store lives in memory and loads once.
# --proxy-headers so the app sees https behind the platform's TLS proxy
# (the access cookie is marked Secure only then).
CMD ["sh", "-c", "exec uvicorn demand_radar.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
