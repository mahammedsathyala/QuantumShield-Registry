# Multi-stage Dockerfile for QuantumShield Registry (React SPA + Flask ML-DSA-65 API)
# Optimized for Render Free Tier (512 MB RAM) and dynamic PORT binding.

FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV NODE_OPTIONS=--max-old-space-size=384
RUN npm run build

FROM python:3.13-slim AS runtime
WORKDIR /app/backend

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    QS_ENV=prototype-production \
    QS_HOST=0.0.0.0 \
    PORT=5000

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --prefer-binary -r requirements.txt gunicorn

COPY backend/ ./
COPY --from=frontend-builder /app/frontend/dist /app/frontend/dist

RUN mkdir -p /app/backend/instance/keys

EXPOSE 5000
CMD ["sh", "-c", "exec gunicorn --workers 1 --threads 4 --timeout 120 --log-level info --access-logfile - --error-logfile - --bind 0.0.0.0:${PORT:-5000} run:app"]
