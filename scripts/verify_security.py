#!/usr/bin/env python3
from pathlib import Path
import ast
import sys

ROOT = Path(__file__).resolve().parents[1]
errors = []
app_text = (ROOT / "app.py").read_text(encoding="utf-8")
quiz = (ROOT / "templates/quiz.html").read_text(encoding="utf-8")
display = (ROOT / "templates/display.html").read_text(encoding="utf-8")
lucky = (ROOT / "templates/lucky_draw.html").read_text(encoding="utf-8")

try:
    ast.parse(app_text)
except SyntaxError as exc:
    errors.append(f"app.py 语法错误: {exc}")

checks = {
    "公开题库已隔离": "PUBLIC_QUESTIONS" in app_text,
    "提交包含 request_id": "request_id: requestId" in quiz,
    "服务端校验完整题目": "必须完成全部题目后提交" in app_text,
    "管理接口存在鉴权": "def admin_required" in app_text,
    "危险操作默认开关": "ENABLE_DESTRUCTIVE_ADMIN_ACTIONS" in app_text,
    "弹幕使用 after_id": "after_id" in display and "after_id" in app_text,
    "弹幕不再按文本去重": "shownSet.has(text)" not in display,
    "不存在静态 NodeList 死循环": "while (all.length" not in display,
    "中奖记录不使用 innerHTML 拼接": "tr.innerHTML" not in lucky,
    "员工唯一中奖约束": 'unique=True' in app_text and 'employee_id' in app_text,
}
for name, ok in checks.items():
    print(("PASS" if ok else "FAIL") + "  " + name)
    if not ok:
        errors.append(name)

# PUBLIC_QUESTIONS 构造中不得复制 correct。
if 'PUBLIC_QUESTIONS = [\n    {"id": q["id"], "text": q["text"], "options": q["options"]}' not in app_text:
    errors.append("PUBLIC_QUESTIONS 构造方式异常")

if errors:
    print("\n安全静态检查未通过：")
    for item in errors:
        print("-", item)
    sys.exit(1)
print("\n安全静态检查通过。")
