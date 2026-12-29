#!/usr/bin/env bash
set -euo pipefail

echo "Waiting for PostgreSQL..."
python - <<'PY'
import os, sys, time
import psycopg
url = os.environ["DATABASE_URL"].replace("postgres://", "postgresql://")
for attempt in range(60):
    try:
        with psycopg.connect(url, connect_timeout=3):
            print("PostgreSQL is ready.")
            break
    except Exception as exc:
        if attempt == 59:
            sys.exit(f"Database unreachable: {exc}")
        time.sleep(1)
PY

exec "$@"
