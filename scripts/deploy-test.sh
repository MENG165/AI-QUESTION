#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<USAGE
用法:
  sudo $0 <version> <repository-url> [branch]

示例:
  sudo $0 v0.4.0 git@github.com:YOUR_ACCOUNT/quiz-app.git test

可选环境变量:
  DEPLOY_ROOT=/opt/quiz-web/test
  INSTALL_NGINX_CONFIG=false
USAGE
}

if [[ $# -lt 2 ]]; then
  usage
  exit 1
fi

if [[ "${EUID}" -ne 0 ]]; then
  echo "请使用 sudo 运行。" >&2
  exit 1
fi

VERSION="$1"
REPOSITORY_URL="$2"
BRANCH="${3:-test}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/opt/quiz-web/test}"
RELEASES_DIR="$DEPLOY_ROOT/releases"
RELEASE_DIR="$RELEASES_DIR/$VERSION"
CURRENT_LINK="$DEPLOY_ROOT/current"
SHARED_DIR="$DEPLOY_ROOT/shared"
ENV_FILE="$SHARED_DIR/quiz-app.env"
INITIAL_CREDENTIALS_FILE="$SHARED_DIR/INITIAL_ADMIN_CREDENTIALS.txt"
VENV_DIR="$DEPLOY_ROOT/venv"
APP_USER="quizapp"
PREVIOUS_TARGET=""

if [[ -L "$CURRENT_LINK" ]]; then
  PREVIOUS_TARGET="$(readlink -f "$CURRENT_LINK" || true)"
fi

if [[ -e "$RELEASE_DIR" ]]; then
  echo "版本目录已存在：$RELEASE_DIR" >&2
  exit 1
fi

getent passwd "$APP_USER" >/dev/null 2>&1 || \
  useradd --system --home /opt/quiz-web --shell /usr/sbin/nologin "$APP_USER"

mkdir -p "$RELEASES_DIR" "$SHARED_DIR/backups"

git clone --depth 1 --branch "$BRANCH" "$REPOSITORY_URL" "$RELEASE_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  cp "$RELEASE_DIR/.env.example" "$ENV_FILE"

  INITIAL_ADMIN_USERNAME="quizadmin"
  INITIAL_ADMIN_PASSWORD="$(openssl rand -hex 12)"
  INITIAL_SECRET_KEY="$(openssl rand -hex 48)"
  INITIAL_POSTGRES_PASSWORD="$(openssl rand -hex 24)"

  python3 - "$ENV_FILE" "$INITIAL_ADMIN_USERNAME" "$INITIAL_ADMIN_PASSWORD" "$INITIAL_SECRET_KEY" "$INITIAL_POSTGRES_PASSWORD" <<'PYENV'
from pathlib import Path
import sys

path = Path(sys.argv[1])
username, password, secret_key, postgres_password = sys.argv[2:]
text = path.read_text(encoding="utf-8")
text = text.replace("SECRET_KEY=replace-with-at-least-32-random-bytes", f"SECRET_KEY={secret_key}")
text = text.replace("POSTGRES_PASSWORD=replace-with-strong-database-password", f"POSTGRES_PASSWORD={postgres_password}")
text = text.replace("ADMIN_USERNAME=quizadmin", f"ADMIN_USERNAME={username}")
text = text.replace("ADMIN_PASSWORD=replace-with-strong-password", f"ADMIN_PASSWORD={password}")
text = text.replace("replace-password@127.0.0.1", f"{postgres_password}@127.0.0.1")
path.write_text(text, encoding="utf-8")
PYENV

  cat >"$INITIAL_CREDENTIALS_FILE" <<EOF
AI灵魂问答测试环境初始后台凭据
生成时间：$(date -Is)
账号：$INITIAL_ADMIN_USERNAME
密码：$INITIAL_ADMIN_PASSWORD

首次登录后请立即修改 ADMIN_PASSWORD，并同步更新 Nginx htpasswd。
EOF

  chmod 600 "$ENV_FILE" "$INITIAL_CREDENTIALS_FILE"
  chown root:"$APP_USER" "$ENV_FILE" "$INITIAL_CREDENTIALS_FILE"
  echo
  echo "已创建测试环境配置：$ENV_FILE"
  echo "已生成初始后台账号：$INITIAL_ADMIN_USERNAME"
  echo "初始后台密码已保存到：$INITIAL_CREDENTIALS_FILE"
  echo "请先填写正确的 PUBLIC_BASE_URL 和 DATABASE_URL，然后重新执行部署。"
  rm -rf "$RELEASE_DIR"
  exit 2
fi

python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install -r "$RELEASE_DIR/requirements.txt"

mkdir -p "$RELEASE_DIR/data"
chown -R root:"$APP_USER" "$RELEASE_DIR"
chmod -R g=rX,o= "$RELEASE_DIR"
chmod 770 "$RELEASE_DIR/data"
chown "$APP_USER":"$APP_USER" "$RELEASE_DIR/data"

ln -sfn "$RELEASE_DIR" "$CURRENT_LINK"

cp "$RELEASE_DIR/systemd/quiz-app.service" /etc/systemd/system/quiz-app.service
systemctl daemon-reload
systemctl enable quiz-app >/dev/null

if [[ "${INSTALL_NGINX_CONFIG:-false}" == "true" ]]; then
  cp "$RELEASE_DIR/nginx/quiz-app.conf" /etc/nginx/conf.d/quiz-app.conf
  nginx -t
  systemctl reload nginx
fi

systemctl restart quiz-app

healthy=false
for _ in $(seq 1 30); do
  if curl --silent --fail --max-time 2 http://127.0.0.1:8000/health/ready >/dev/null; then
    healthy=true
    break
  fi
  sleep 1
done

if [[ "$healthy" != "true" ]]; then
  echo "新版本健康检查失败，开始回滚。" >&2
  if [[ -n "$PREVIOUS_TARGET" && -d "$PREVIOUS_TARGET" ]]; then
    ln -sfn "$PREVIOUS_TARGET" "$CURRENT_LINK"
    systemctl restart quiz-app || true
  fi
  journalctl -u quiz-app -n 80 --no-pager || true
  exit 1
fi

echo "测试环境部署成功：$VERSION"
echo "当前版本：$(readlink -f "$CURRENT_LINK")"
