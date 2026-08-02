# GitHub 上传与测试环境部署

本仓库包已移除真实员工名单、答题记录、中奖记录和数据库文件，可用于创建 GitHub 私有仓库。

## 1. 上传 GitHub

建议创建私有仓库，并先推送到 `test` 分支。

### Windows PowerShell

```powershell
Expand-Archive 或使用 tar 解压本包
cd quiz-app-github-v0.4.0
.\scripts\push-github.ps1 `
  -RepositoryUrl "git@github.com:YOUR_ACCOUNT/quiz-app.git" `
  -Branch "test"
```

### Linux/macOS/Git Bash

```bash
./scripts/push-github.sh \
  git@github.com:YOUR_ACCOUNT/quiz-app.git \
  test
```

脚本会在推送前检查 `.env`、真实 JSON 数据和 SQLite 数据库是否存在。

## 2. 首次准备测试服务器

私有 GitHub 仓库建议使用部署密钥或服务器 SSH Key。先确认服务器可以执行：

```bash
git ls-remote git@github.com:YOUR_ACCOUNT/quiz-app.git
```

先在服务器创建一个临时引导目录，再执行部署脚本：

```bash
rm -rf /tmp/quiz-app-bootstrap
git clone --branch test --depth 1 \
  git@github.com:YOUR_ACCOUNT/quiz-app.git \
  /tmp/quiz-app-bootstrap

sudo /tmp/quiz-app-bootstrap/scripts/deploy-test.sh \
  v0.4.0 \
  git@github.com:YOUR_ACCOUNT/quiz-app.git \
  test
```

首次执行会生成：

```text
/opt/quiz-web/test/shared/quiz-app.env
```

脚本会停止并要求填写真实配置。编辑完成后重新执行相同命令。

至少填写：

```env
SECRET_KEY=...
ADMIN_USERNAME=quizadmin
ADMIN_PASSWORD=首次部署自动生成，查看 shared/INITIAL_ADMIN_CREDENTIALS.txt
PUBLIC_BASE_URL=https://test.example.com
QUIZ_DEADLINE=2026-08-06T17:00:00+08:00
DATABASE_URL=postgresql+psycopg://...
ENABLE_DESTRUCTIVE_ADMIN_ACTIONS=false
```

### 初始后台登录凭据

首次运行部署脚本时会生成：

- 初始账号：`quizadmin`
- 初始密码：随机生成，不写入 GitHub；仅保存在 `/opt/quiz-web/test/shared/INITIAL_ADMIN_CREDENTIALS.txt`

查看命令：

```bash
sudo cat /opt/quiz-web/test/shared/INITIAL_ADMIN_CREDENTIALS.txt
```

修改 `quiz-app.env` 中的密码后，需重新运行 `scripts/create_htpasswd.sh`，使 Nginx 与 Flask 密码保持一致。

## 3. Nginx

首次部署前编辑 `nginx/quiz-app.conf` 中的：

```nginx
server_name quiz.example.com;
```

改成测试域名，再安装：

```bash
sudo cp nginx/quiz-app.conf /etc/nginx/conf.d/quiz-app.conf
sudo scripts/create_htpasswd.sh
sudo nginx -t
sudo systemctl reload nginx
```

也可以在部署时设置：

```bash
sudo INSTALL_NGINX_CONFIG=true ./scripts/deploy-test.sh ...
```

但必须先在仓库中正确配置测试域名。

## 4. 验证

```bash
curl http://127.0.0.1:8000/health/live
curl http://127.0.0.1:8000/health/ready
python3 /opt/quiz-web/test/current/scripts/verify_security.py
```

## 5. 回滚

```bash
sudo /opt/quiz-web/test/current/scripts/rollback-test.sh v0.2.0
```

## 6. 数据原则

以下内容永远不要提交到 GitHub：

- `.env`
- `data/answers.json`
- `data/employees.json`
- `data/draw_records.json`
- `data/quiz.db*`
- Excel 员工名单
- Nginx `.htpasswd`
- 数据库密码、管理员密码和 `SECRET_KEY`
