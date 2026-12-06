#!/usr/bin/env bash
# TraceLens container entrypoint: wait for deps, apply migrations, start.
set -e

echo "[tracelens] applying migrations..."
python -m alembic upgrade head || echo "[tracelens] migration warning; create_all will run at startup"

echo "[tracelens] seeding demo workspace (labeled sample data)..."
python /app/scripts/seed_demo.py || true

echo "[tracelens] starting: $*"
exec "$@"
