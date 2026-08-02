# v0.4.0 实施与验证报告

## 本次修改范围

- `static/bg_new.webp`：替换为用户提供的新主视觉；`/` 互动大屏和 `/quiz` 答题页继续引用同一文件。
- `app.py`：更新三款奖品、隐藏地域配额、一次性抽完规则和单人抽奖禁用逻辑。
- `lottery_rules.py`：新增可独立测试的地域配额抽取逻辑。
- `templates/lucky_draw.html`：按钮及提示明确为“一次性抽完”。
- `scripts/deploy-test.sh`：首次部署自动生成后台初始凭据。
- `scripts/create_htpasswd.sh`：从服务器环境文件同步创建 Nginx Basic Auth。
- `tests/test_lottery_rules.py`：新增地域配额和全局不重复中奖回归测试。

未修改题库、答题评分、答题数据结构、后台统计和弹幕业务逻辑。

## 后台初始凭据

- 初始账号：`quizadmin`
- 初始密码：首次部署时随机生成。
- 密码保存位置：`/opt/quiz-web/test/shared/INITIAL_ADMIN_CREDENTIALS.txt`
- 密码不会写入 GitHub 包。

查看：

```bash
sudo cat /opt/quiz-web/test/shared/INITIAL_ADMIN_CREDENTIALS.txt
```

## 奖品和服务端隐藏配额

| 奖品 | 总数 | 珠海 | 武汉 | 广州 | 北京 |
|---|---:|---:|---:|---:|---:|
| 西屋手持风扇 | 20 | 9 | 9 | 1 | 1 |
| Token Summer定制键帽 | 40 | 15 | 15 | 5 | 5 |
| 蕉下睡眠眼罩 | 10 | 5 | 5 | 0 | 0 |

地域配额不由 `/api/lucky/prizes` 返回，抽奖页面不会显示。

## 规则检查结果

- 全活动不可重复中奖：通过。数据库 `draw_records.employee_id` 具有唯一约束。
- 每款奖品一次性抽完：通过。页面只调用批量接口；单人接口返回 405。
- 地域人数不足不部分抽取：通过。选择完成后才统一写入事务；不足时返回 409 且不写记录。
- 每款奖品重复抽取：阻止。已有任意记录后不允许补抽或再次抽取。
- 三款奖品总中奖人数：70 人，要求至少有足够的未中奖候选人满足各地域配额。

## 自动检查

- Python 语法检查：通过。
- Shell 脚本语法检查：通过。
- HTML 内嵌 JavaScript 语法检查：通过。
- 安全静态检查：10 项通过。
- 抽奖纯逻辑测试：3 项通过。

正式上线前仍需用实际员工名单验证各地域可抽人数，并在测试环境执行完整 HTTP 测试。
