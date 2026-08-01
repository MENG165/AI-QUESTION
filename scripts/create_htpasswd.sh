#!/usr/bin/env bash
set -euo pipefail
USER_NAME="${1:-admin}"
TARGET="${2:-/etc/nginx/.htpasswd-quiz}"
if ! command -v htpasswd >/dev/null 2>&1; then
  echo "缺少 htpasswd。Ubuntu/Debian: sudo apt-get install apache2-utils" >&2
  exit 1
fi
sudo htpasswd -c "$TARGET" "$USER_NAME"
sudo chmod 640 "$TARGET"
echo "已创建 $TARGET；请把同一密码写入 ADMIN_PASSWORD。"
