#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "用法: $0 <repository-url> [branch]"
  echo "示例: $0 git@github.com:YOUR_ACCOUNT/quiz-app.git test"
}

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

REPOSITORY_URL="$1"
BRANCH="${2:-test}"

if [[ -e .git ]]; then
  echo "错误：当前目录已经包含 .git，请确认目录后再执行。" >&2
  exit 1
fi

# Defense-in-depth: refuse to push known runtime data or secrets.
for path in .env data/answers.json data/employees.json data/draw_records.json data/quiz.db; do
  if [[ -e "$path" ]]; then
    echo "错误：检测到不应进入 GitHub 的文件：$path" >&2
    exit 1
  fi
done

if grep -RIl --exclude='.env.example' --exclude-dir='.git' \
  -E '^(SECRET_KEY|ADMIN_PASSWORD|POSTGRES_PASSWORD)=[^[:space:]]+' . 2>/dev/null | grep -q .; then
  echo "错误：源码中疑似存在真实密钥，请先检查。" >&2
  exit 1
fi

git init
git checkout -b "$BRANCH"
git add .
git commit -m "feat: update campaign visual and lottery rules v0.4.0"
git remote add origin "$REPOSITORY_URL"
git push -u origin "$BRANCH"

echo "已推送到分支：$BRANCH"
