FROM python:3.12-slim AS backend-deps
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
LABEL org.opencontainers.image.title="TraceLens" \
      org.opencontainers.image.description="Authorized OSINT & Digital Exposure Intelligence Platform" \
      org.opencontainers.image.licenses="MIT"

WORKDIR /app/backend
COPY --from=backend-deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=backend-deps /usr/local/bin /usr/local/bin
COPY backend/ .
COPY --from=frontend-build /app/frontend/dist /app/backend/frontend/dist
COPY migrations/ ./migrations/
COPY alembic.ini .
COPY scripts/ /app/scripts/

RUN useradd -ms /bin/bash tracelens && mkdir -p /app/backend/data/reports \
    && chown -R tracelens:tracelens /app
USER tracelens

ENV TRACLENS_DATA_DIR=/app/backend/data \
    TRACLENS_REPORTS_DIR=/app/backend/data/reports \
    TRACLENS_DATABASE_URL=sqlite:////app/backend/data/tracelens.db \
    TRACLENS_DEMO_MODE=true \
    PORT=8765
EXPOSE 8765
VOLUME ["/app/backend/data"]

COPY deployment/docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
