# 源码包说明

版本：v0.3.0-github

该压缩包用于：

1. 解压后初始化 Git 仓库；
2. 推送到 GitHub 私有仓库的 `test` 分支；
3. 由测试服务器使用 `git clone` 和 `scripts/deploy-test.sh` 部署。

本包已确认不包含：

- 真实员工名单；
- 答题记录；
- 中奖记录；
- SQLite 数据库；
- `.env`；
- 管理员密码；
- 数据库密码；
- Nginx htpasswd 文件。

`data/employees.example.json` 仅包含虚构示例人员，不会被应用默认迁移，因为文件名不是 `employees.json`。
