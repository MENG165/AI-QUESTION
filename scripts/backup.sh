#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
STAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

if [[ "${DATABASE_URL:-}" == sqlite:* || -z "${DATABASE_URL:-}" ]]; then
  DB_PATH="${SQLITE_DB_PATH:-$ROOT_DIR/data/quiz.db}"
  python3 - "$DB_PATH" "$BACKUP_DIR/quiz_${STAMP}.db" <<'PY'
import sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
with sqlite3.connect(src) as source, sqlite3.connect(dst) as target:
    source.backup(target)
print(dst)
PY
elif [[ "${DATABASE_URL}" == postgresql* ]]; then
  pg_dump "${DATABASE_URL/postgresql+psycopg/postgresql}" -Fc -f "$BACKUP_DIR/quiz_${STAMP}.dump"
  echo "$BACKUP_DIR/quiz_${STAMP}.dump"
else
  echo "当前脚本仅自动支持 SQLite 和 PostgreSQL。" >&2
  exit 1
fi
