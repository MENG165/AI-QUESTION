# 压测前稳定版本备份

- 备份时间：20260802-181127
- Git 分支：backup/preload-20260802-181127
- Git 标签：preload-20260802-181127
- Compose 项目：current
- 当前运行代码目录：/opt/quiz-web/test/releases/v0.4.0

## 安全说明

GitHub 版本不包含：

- .env 环境变量文件
- Nginx htpasswd 密码文件
- PostgreSQL 实时数据库
- 员工名单、CSV、Excel
- 调试备份文件和历史压缩包

部署时必须在 .env 中设置 ADMIN_PASSWORD。

服务器数据库备份：
/opt/quiz-web/test/shared/backups/db_preload_20260802-181127.sql.gz
