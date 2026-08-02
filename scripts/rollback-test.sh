#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "请使用 sudo 运行。" >&2
  exit 1
fi

VERSION="${1:-}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/opt/quiz-web/test}"
TARGET="$DEPLOY_ROOT/releases/$VERSION"
CURRENT="$DEPLOY_ROOT/current"

if [[ -z "$VERSION" || ! -d "$TARGET" ]]; then
  echo "用法: sudo $0 <existing-version>" >&2
  echo "已有版本：" >&2
  find "$DEPLOY_ROOT/releases" -mindepth 1 -maxdepth 1 -type d -printf '  %f\n' 2>/dev/null | sort >&2 || true
  exit 1
fi

ln -sfn "$TARGET" "$CURRENT"
systemctl restart quiz-app

for _ in $(seq 1 20); do
  if curl --silent --fail --max-time 2 http://127.0.0.1:8000/health/ready >/dev/null; then
    echo "已回滚到：$VERSION"
    exit 0
  fi
  sleep 1
done

echo "回滚版本健康检查失败。" >&2
exit 1
