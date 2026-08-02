#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${1:-/opt/quiz-web/test/shared/quiz-app.env}"
TARGET="${2:-/etc/nginx/.htpasswd-quiz}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "环境配置不存在：$ENV_FILE" >&2
  exit 1
fi
if ! command -v htpasswd >/dev/null 2>&1; then
  echo "缺少 htpasswd。TencentOS/RHEL: sudo dnf install -y httpd-tools" >&2
  exit 1
fi

ADMIN_USERNAME="$(grep -m1 '^ADMIN_USERNAME=' "$ENV_FILE" | cut -d= -f2-)"
ADMIN_PASSWORD="$(grep -m1 '^ADMIN_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)"

if [[ -z "$ADMIN_USERNAME" || -z "$ADMIN_PASSWORD" ]]; then
  echo "ADMIN_USERNAME 或 ADMIN_PASSWORD 未配置。" >&2
  exit 1
fi

printf '%s\n' "$ADMIN_PASSWORD" | sudo htpasswd -ci "$TARGET" "$ADMIN_USERNAME" >/dev/null
sudo chmod 640 "$TARGET"
echo "已创建 $TARGET，账号：$ADMIN_USERNAME；密码与 $ENV_FILE 中 ADMIN_PASSWORD 一致。"
