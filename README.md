# AI 灵魂问卷：GitHub 安全加固源码包

## 本版本已完成

- 正确答案只保留在服务端；浏览器仅接收题目和选项。
- `/api/submit` 强制提交全部 10 题，校验题号、选项、部门、区域和姓名长度。
- 使用 `request_id` 和数据库唯一约束实现幂等提交。
- JSON 数据自动迁移到数据库；旧 JSON 文件保留，不会被覆盖。
- 支持 SQLite 单机运行，也可通过 `DATABASE_URL` 切换 PostgreSQL/MySQL。
- 管理后台、导出、员工名单和抽奖接口统一使用 Basic Auth。
- 清空、重置、覆盖名单默认关闭。
- 员工使用唯一 ID；每名员工数据库层面最多中奖一次。
- 抽奖使用数据库事务；PostgreSQL/MySQL 下锁定奖品和候选员工。
- 弹幕改为 `after_id` 增量查询，只返回 `id` 和 `text`。
- 大屏最多保留 100 个 DOM 节点，不再存在静态 NodeList 死循环。
- Excel 仅允许 5 MB 以内 `.xlsx`，限制行数和字段长度。
- 中奖记录使用 `textContent`，CSV 增加公式注入防护。
- 增加安全响应头、健康检查、Gunicorn、Nginx、systemd、Docker 和压测文件。

## 重要容量说明

默认 SQLite 用于本地验证或单机临时运行，Gunicorn 会自动限制为 1 个 worker。要验证 2000 人在 10 秒内集中提交，建议配置 PostgreSQL，并根据 `locustfile.py` 实际压测。未完成压测前，不应声明已支持 2000 人集中提交。

## GitHub 与测试环境部署

本包不含真实运行数据。完整流程见 [`GITHUB_TEST_DEPLOY.md`](GITHUB_TEST_DEPLOY.md)。

## 手动部署：systemd + PostgreSQL

1. 解压到版本目录，例如：

```bash
sudo mkdir -p /opt/quiz-web/test/releases/v0.3.0
sudo git clone --branch test --depth 1 <YOUR_REPOSITORY_URL> /opt/quiz-web/test/releases/v0.3.0
sudo ln -sfn /opt/quiz-web/test/releases/v0.3.0 /opt/quiz-web/test/current
```

2. 创建运行用户和虚拟环境：

```bash
sudo useradd --system --home /opt/quiz-web --shell /usr/sbin/nologin quizapp || true
sudo python3 -m venv /opt/quiz-web/test/venv
sudo /opt/quiz-web/test/venv/bin/pip install -r /opt/quiz-web/test/current/requirements.txt
```

3. 复制 `.env.example` 到共享配置目录并填写真实值：

```bash
sudo mkdir -p /opt/quiz-web/test/shared
sudo cp /opt/quiz-web/test/current/.env.example /opt/quiz-web/test/shared/quiz-app.env
sudo chmod 600 /opt/quiz-web/test/shared/quiz-app.env
```

必须设置：`SECRET_KEY`、`ADMIN_PASSWORD`、`PUBLIC_BASE_URL`、`DATABASE_URL`。

4. 安装 systemd 与 Nginx 配置：

```bash
sudo cp /opt/quiz-web/test/current/systemd/quiz-app.service /etc/systemd/system/
sudo cp /opt/quiz-web/test/current/nginx/quiz-app.conf /etc/nginx/conf.d/quiz-app.conf
sudo /opt/quiz-web/test/current/scripts/create_htpasswd.sh admin
sudo systemctl daemon-reload
sudo systemctl enable --now quiz-app
sudo nginx -t && sudo systemctl reload nginx
```

Nginx 的 Basic Auth 密码应与 `ADMIN_PASSWORD` 相同，否则 Flask 会再次拒绝请求。

5. 检查：

```bash
curl http://127.0.0.1:8000/health/live
curl http://127.0.0.1:8000/health/ready
python3 scripts/verify_security.py
```

## 旧数据迁移

首次启动且数据库为空时，程序会读取：

- `data/answers.json`
- `data/employees.json`
- `data/draw_records.json`

并写入数据库。员工完全重复行会自动去重；同名但部门或办公地不同的人员会保留为不同员工。旧 JSON 不会被删除。

## 破坏性操作

以下操作默认返回 403：

- 清空答题数据；
- 重置员工和中奖记录；
- 清空中奖记录；
- 上传 Excel 覆盖员工名单。

确需操作时，临时设置：

```bash
ENABLE_DESTRUCTIVE_ADMIN_ACTIONS=true
```

完成后立即改回 `false` 并重启服务。

## 压测

在独立压测机安装开发依赖：

```bash
pip install -r requirements-dev.txt
locust -f locustfile.py --headless --users 2000 --spawn-rate 200 --run-time 3m --host https://quiz.example.com
```

验收时必须核对数据库：成功提交数量、唯一 `request_id` 数量及答案明细数量应满足 `提交数 × 10`。
