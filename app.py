#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI灵魂问卷——安全加固版。

默认使用 SQLite，生产环境可通过 DATABASE_URL 切换 PostgreSQL/MySQL。
本版本完成：事务存储、提交幂等、严格校验、管理员鉴权、事务抽奖、增量弹幕。
"""

from __future__ import annotations

import csv
import hmac
import io
import json
import logging
import os
import random
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from io import BytesIO
from pathlib import Path
from typing import Any

import qrcode
from flask import Flask, Response, jsonify, make_response, render_template, request, send_file
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    and_,
    create_engine,
    delete,
    event,
    func,
    insert,
    select,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from lottery_rules import LotteryRuleError, select_winners_by_region

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
if load_dotenv:
    load_dotenv(BASE_DIR / ".env")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("quiz_app")

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
if not os.getenv("SECRET_KEY"):
    logger.warning("SECRET_KEY 未配置，当前仅适用于临时测试；生产环境必须固定配置。")

app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_MB", "5")) * 1024 * 1024
app.config["JSON_AS_ASCII"] = False
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

TZ_CN = timezone(timedelta(hours=8))

DEPARTMENTS = ['Office 服务研发部',
 '基础框架部',
 '移动产研部',
 '演示产研部',
 '表格产研部',
 'Office 云文档产研部',
 'AI创新部',
 'PC多平台产研部',
 '文档产研部',
 '版式产研部',
 '质量保障部',
 '平台（PM+BP+秘书）']
REGIONS = ['珠海', '武汉', '北京', '广州']
QUESTIONS = [{'id': 1,
  'text': '关于WPS笔记，以下说法正确的是？',
  'correct': 'B',
  'options': [{'key': 'A', 'text': '它是传统笔记功能上叠加AI的升级版'},
              {'key': 'B', 'text': '它是从底层以AI为核心重新设计的原生产品'},
              {'key': 'C', 'text': '它是WPS文档的一个AI插件'},
              {'key': 'D', 'text': '它是WPS灵犀的子功能模块'}]},
 {'id': 2,
  'text': 'WPS笔记的AI能力贯穿"记录到复用"的完整闭环，以下哪个不属于该闭环？',
  'correct': 'D',
  'options': [{'key': 'A', 'text': '理解'},
              {'key': 'B', 'text': '整理'},
              {'key': 'C', 'text': '分享'},
              {'key': 'D', 'text': '翻译'}]},
 {'id': 3,
  'text': '用户记录一场会议后，希望快速获得文字内容和会议要点，最适合使用什么能力？',
  'correct': 'A',
  'options': [{'key': 'A', 'text': '语音转写与总结'},
              {'key': 'B', 'text': '图片美化'},
              {'key': 'C', 'text': '标签拖拽排序'},
              {'key': 'D', 'text': '历史版本恢复'}]},
 {'id': 4,
  'text': '多模态检索与传统关键词检索相比，主要提升在哪里？',
  'correct': 'B',
  'options': [{'key': 'A', 'text': '只能查找笔记标题'},
              {'key': 'B', 'text': '可以结合不同类型内容及语义理解找到相关信息'},
              {'key': 'C', 'text': '必须准确输入原文才能找到结果'},
              {'key': 'D', 'text': '只能检索最近创建的笔记'}]},
 {'id': 5,
  'text': 'WPS笔记Agent Mode更接近以下哪种定位？',
  'correct': 'B',
  'options': [{'key': 'A', 'text': '只能进行闲聊的通用聊天机器人'},
              {'key': 'B', 'text': '能调用笔记内容和Skill完成搜索、整理与知识复用的智能助理'},
              {'key': 'C', 'text': '专门用于修改字体的排版工具'},
              {'key': 'D', 'text': '只能创建空白笔记的快捷入口'}]},
 {'id': 6,
  'text': 'AIPPT在生成PPT的过程中，会做什么？',
  'correct': 'D',
  'options': [{'key': 'A', 'text': '确认汇报对象和重点、形成总体故事线和逐页叙述逻辑'},
              {'key': 'B', 'text': '结合任务语义匹配或生成一整套模板体系'},
              {'key': 'C', 'text': '添加切页动画'},
              {'key': 'D', 'text': '以上都支持'}]},
 {'id': 7,
  'text': 'AIPPT生成的原生PPT中，哪些内容可以修改？',
  'correct': 'D',
  'options': [{'key': 'A', 'text': '只有文字能改'},
              {'key': 'B', 'text': '只有文字、布局能改'},
              {'key': 'C', 'text': '只有文字、布局、配色能改'},
              {'key': 'D', 'text': '文字、布局、配色、图表、母版、背景都可以改'}]},
 {'id': 8,
  'text': 'AIPPT最后交付给用户的文件形态是什么？',
  'correct': 'C',
  'options': [{'key': 'A', 'text': '只能在浏览器查看的网页预览html'},
              {'key': 'B', 'text': '一组不可编辑的图片png'},
              {'key': 'C', 'text': '可继续编辑的原生pptx'},
              {'key': 'D', 'text': '以上都不是'}]},
 {'id': 9,
  'text': '如果把AI写代码的风格拟人化，它最像哪一种同事？',
  'correct': 'A',
  'options': [{'key': 'A', 'text': '刚入职的学霸，知识广但不懂项目上下文，手速快但时不时需要你指路'},
              {'key': 'B', 'text': '老江湖架构师，上来先画图，然后让你等三天'},
              {'key': 'C', 'text': '沉默寡言的扫地僧，代码写完一句都不解释'},
              {'key': 'D', 'text': '话痨型PM，写三行代码附赠五百字注释'}]},
 {'id': 10,
  'text': '"许愿式编程"最可能导致的后果是？',
  'correct': 'B',
  'options': [{'key': 'A', 'text': '收到一张好人卡'},
              {'key': 'B', 'text': 'AI生成一堆看似美好但无法落地的代码，导致大量返工'},
              {'key': 'C', 'text': '流星会实现你的愿望'},
              {'key': 'D', 'text': '一步到位，完美！'}]}]
PUBLIC_QUESTIONS = [
    {"id": q["id"], "text": q["text"], "options": q["options"]}
    for q in QUESTIONS
]
QUESTION_MAP = {q["id"]: q for q in QUESTIONS}
EXPECTED_QUESTION_IDS = set(QUESTION_MAP)

PRIZES = {
    "西屋手持风扇": {"total": 20, "base_limits": {"珠海": 9, "武汉": 9, "广州": 1, "北京": 1}},
    "Token Summer定制键帽": {"total": 40, "base_limits": {"珠海": 15, "武汉": 15, "广州": 5, "北京": 5}},
    "蕉下睡眠眼罩": {"total": 10, "base_limits": {"珠海": 5, "武汉": 5, "广州": 0, "北京": 0}},
}


def parse_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def parse_deadline() -> datetime:
    raw = os.getenv("QUIZ_DEADLINE", "2026-08-06T17:00:00+08:00")
    try:
        deadline = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise RuntimeError("QUIZ_DEADLINE 必须是 ISO 8601 格式，例如 2026-08-06T17:00:00+08:00") from exc
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=TZ_CN)
    return deadline


QUIZ_DEADLINE = parse_deadline()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", 'admin')
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
if not ADMIN_PASSWORD:
    raise RuntimeError("ADMIN_PASSWORD environment variable is required")
ENABLE_DESTRUCTIVE_ADMIN_ACTIONS = parse_bool("ENABLE_DESTRUCTIVE_ADMIN_ACTIONS", False)
MAX_EMPLOYEE_ROWS = int(os.getenv("MAX_EMPLOYEE_ROWS", "10000"))
AUTO_MIGRATE_LEGACY_JSON = parse_bool("AUTO_MIGRATE_LEGACY_JSON", True)



def get_quiz_url() -> str:
    base = (PUBLIC_BASE_URL or request.url_root.rstrip("/")).rstrip("/")
    return f"{base}/quiz"

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'quiz.db'}")
engine_kwargs: dict[str, Any] = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 15}
else:
    engine_kwargs.update(
        pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "5")),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "5")),
        pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "1800")),
    )
engine = create_engine(DATABASE_URL, future=True, **engine_kwargs)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

metadata = MetaData()
submissions = Table(
    "submissions", metadata,
    Column("id", String(36), primary_key=True),
    Column("request_id", String(64), nullable=False, unique=True, index=True),
    Column("nickname", String(30), nullable=False),
    Column("department", String(64), nullable=False),
    Column("region", String(16), nullable=False),
    Column("correct_count", Integer, nullable=False),
    Column("total_count", Integer, nullable=False),
    Column("score_pct", Numeric(5, 2), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)
answer_details = Table(
    "answer_details", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("submission_id", String(36), ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("question_id", Integer, nullable=False),
    Column("question_text", Text, nullable=False),
    Column("answer_key", String(8), nullable=False),
    Column("answer_text", Text, nullable=False),
    Column("is_correct", Boolean, nullable=False),
    Column("danmaku", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    UniqueConstraint("submission_id", "question_id", name="uq_submission_question"),
)
employees = Table(
    "employees", metadata,
    Column("id", String(36), primary_key=True),
    Column("employee_no", String(64), unique=True, nullable=True),
    Column("name", String(64), nullable=False),
    Column("department", String(128), nullable=False, default=""),
    Column("base", String(64), nullable=False, default=""),
    Column("enabled", Boolean, nullable=False, default=True),
)
prize_table = Table(
    "prizes", metadata,
    Column("name", String(64), primary_key=True),
    Column("total_count", Integer, nullable=False),
)
draw_records = Table(
    "draw_records", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("employee_id", String(36), ForeignKey("employees.id"), nullable=False, unique=True),
    Column("prize", String(64), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)
app_meta = Table(
    "app_meta", metadata,
    Column("key", String(64), primary_key=True),
    Column("value", String(255), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
metadata.create_all(engine)


def now_cn() -> datetime:
    return datetime.now(TZ_CN)


def format_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=TZ_CN)
    return value.astimezone(TZ_CN).strftime("%Y-%m-%d %H:%M:%S")


def is_quiz_open() -> bool:
    return now_cn() < QUIZ_DEADLINE


def safe_text(value: Any, max_length: int) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return text[:max_length]


def csv_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def json_error(message: str, status: int = 400):
    return jsonify({"ok": False, "msg": message}), status


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not ADMIN_PASSWORD:
            logger.error("管理员接口被访问，但 ADMIN_PASSWORD 尚未配置。")
            return Response("管理员密码未配置", status=503)
        auth = request.authorization
        username_ok = bool(auth) and hmac.compare_digest(auth.username or "", ADMIN_USERNAME)
        password_ok = bool(auth) and hmac.compare_digest(auth.password or "", ADMIN_PASSWORD)
        if not (username_ok and password_ok):
            return Response(
                "需要管理员认证",
                status=401,
                headers={"WWW-Authenticate": 'Basic realm="Quiz Admin"'},
            )
        return view(*args, **kwargs)
    return wrapped


def admin_write_required(view):
    @admin_required
    @wraps(view)
    def wrapped(*args, **kwargs):
        if request.headers.get("X-Admin-Action") != "1":
            return json_error("缺少管理操作确认头", 403)
        return view(*args, **kwargs)
    return wrapped


def destructive_actions_required(view):
    @admin_write_required
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not ENABLE_DESTRUCTIVE_ADMIN_ACTIONS:
            return json_error("破坏性管理操作当前已关闭", 403)
        return view(*args, **kwargs)
    return wrapped


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'",
    )
    if request.path.startswith("/admin") or request.path.startswith("/lucky") or request.path.startswith("/api/lucky"):
        response.headers["Cache-Control"] = "no-store"
    return response


def initialize_prizes() -> None:
    with engine.begin() as conn:
        conn.execute(delete(prize_table).where(prize_table.c.name.not_in(list(PRIZES.keys()))))
        for name, info in PRIZES.items():
            existing = conn.execute(
                select(prize_table.c.name).where(prize_table.c.name == name)
            ).first()
            if existing:
                conn.execute(
                    prize_table.update().where(prize_table.c.name == name)
                    .values(total_count=info["total"])
                )
            else:
                conn.execute(insert(prize_table).values(name=name, total_count=info["total"]))


def migrate_legacy_json() -> None:
    """首次启动时迁移旧 JSON；迁移标记用于避免多 worker 重复执行。"""
    answers_path = DATA_DIR / "answers.json"
    employees_path = DATA_DIR / "employees.json"
    draws_path = DATA_DIR / "draw_records.json"
    try:
        with engine.begin() as conn:
            conn.execute(insert(app_meta).values(
                key="legacy_json_v1", value="in_progress", updated_at=now_cn()
            ))

            submission_count = conn.scalar(select(func.count()).select_from(submissions)) or 0
            if submission_count == 0 and answers_path.exists():
                try:
                    legacy_answers = json.loads(answers_path.read_text(encoding="utf-8"))
                except Exception:
                    logger.exception("旧 answers.json 读取失败，未执行答题数据迁移。")
                    legacy_answers = []
                for item in legacy_answers:
                    sid = str(uuid.uuid4())
                    created = now_cn()
                    try:
                        created = datetime.strptime(
                            item.get("created_at", ""), "%Y-%m-%d %H:%M:%S"
                        ).replace(tzinfo=TZ_CN)
                    except (TypeError, ValueError):
                        pass
                    details = item.get("answers", [])
                    total = len(details)
                    correct = sum(
                        1 for detail in details
                        if QUESTION_MAP.get(detail.get("question_id"), {}).get("correct") == detail.get("answer_key")
                    )
                    conn.execute(insert(submissions).values(
                        id=sid,
                        request_id=f"legacy-{uuid.uuid4()}",
                        nickname=safe_text(item.get("nickname") or "匿名", 30),
                        department=safe_text(item.get("department") or "未选择", 64),
                        region=safe_text(item.get("region") or "未选择", 16),
                        correct_count=correct,
                        total_count=total,
                        score_pct=(correct / total * 100) if total else 0,
                        created_at=created,
                    ))
                    detail_rows = []
                    seen_questions = set()
                    for detail in details:
                        qid = int(detail.get("question_id") or 0)
                        if qid in seen_questions:
                            continue
                        seen_questions.add(qid)
                        detail_rows.append({
                            "submission_id": sid,
                            "question_id": qid,
                            "question_text": safe_text(detail.get("question_text"), 2000),
                            "answer_key": safe_text(detail.get("answer_key"), 8),
                            "answer_text": safe_text(detail.get("answer_text"), 2000),
                            "is_correct": bool(
                                QUESTION_MAP.get(qid, {}).get("correct") == detail.get("answer_key")
                            ),
                            "danmaku": safe_text(detail.get("danmaku"), 2000),
                            "created_at": created,
                        })
                    if detail_rows:
                        conn.execute(insert(answer_details), detail_rows)
                if legacy_answers:
                    logger.info("已迁移 %s 条旧答题记录。", len(legacy_answers))

            employee_count = conn.scalar(select(func.count()).select_from(employees)) or 0
            if employee_count == 0 and employees_path.exists():
                try:
                    legacy_employees = json.loads(employees_path.read_text(encoding="utf-8"))
                except Exception:
                    logger.exception("旧 employees.json 读取失败，未执行员工数据迁移。")
                    legacy_employees = []
                seen_exact: set[tuple[str, str, str]] = set()
                employee_rows = []
                for item in legacy_employees:
                    key = (
                        safe_text(item.get("name"), 64),
                        safe_text(item.get("department"), 128),
                        safe_text(item.get("base"), 64),
                    )
                    if not key[0] or key in seen_exact:
                        continue
                    seen_exact.add(key)
                    employee_rows.append({
                        "id": str(uuid.uuid4()), "employee_no": None,
                        "name": key[0], "department": key[1], "base": key[2], "enabled": True,
                    })
                if employee_rows:
                    conn.execute(insert(employees), employee_rows)
                    logger.info("已迁移 %s 名员工，完全重复记录已去重。", len(employee_rows))

            draw_count = conn.scalar(select(func.count()).select_from(draw_records)) or 0
            if draw_count == 0 and draws_path.exists():
                try:
                    legacy_draws = json.loads(draws_path.read_text(encoding="utf-8"))
                except Exception:
                    logger.exception("旧 draw_records.json 读取失败，未执行中奖记录迁移。")
                    legacy_draws = []
                used_employee_ids = set()
                draw_rows = []
                for item in legacy_draws:
                    employee = conn.execute(
                        select(employees).where(and_(
                            employees.c.name == safe_text(item.get("name"), 64),
                            employees.c.department == safe_text(item.get("department"), 128),
                            employees.c.base == safe_text(item.get("base"), 64),
                        )).limit(1)
                    ).mappings().first()
                    if not employee or employee["id"] in used_employee_ids:
                        continue
                    used_employee_ids.add(employee["id"])
                    try:
                        created = datetime.strptime(
                            item.get("created_at", ""), "%Y-%m-%d %H:%M:%S"
                        ).replace(tzinfo=TZ_CN)
                    except (TypeError, ValueError):
                        created = now_cn()
                    draw_rows.append({
                        "employee_id": employee["id"],
                        "prize": safe_text(item.get("prize"), 64),
                        "created_at": created,
                    })
                if draw_rows:
                    conn.execute(insert(draw_records), draw_rows)

            conn.execute(
                app_meta.update().where(app_meta.c.key == "legacy_json_v1").values(
                    value="done", updated_at=now_cn()
                )
            )
    except IntegrityError as exc:
        with engine.connect() as conn:
            marker = conn.execute(
                select(app_meta.c.value).where(app_meta.c.key == "legacy_json_v1")
            ).first()
        if marker:
            return
        logger.exception("旧数据迁移发生唯一键冲突，数据库事务已回滚: %s", exc)
        raise


initialize_prizes()
if AUTO_MIGRATE_LEGACY_JSON:
    migrate_legacy_json()


@app.get("/health/live")
def health_live():
    return jsonify({"status": "ok"})


@app.get("/health/ready")
def health_ready():
    try:
        with engine.connect() as conn:
            conn.execute(select(1))
        return jsonify({"status": "ready"})
    except SQLAlchemyError:
        logger.exception("数据库就绪检查失败")
        return jsonify({"status": "not_ready"}), 503


@app.get("/api/qrcode")
def generate_qrcode():
    quiz_url = get_quiz_url()
    img = qrcode.make(quiz_url)
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    response = send_file(buf, mimetype="image/png")
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.get("/")
def display():
    return render_template("display.html", quiz_url=get_quiz_url())


@app.get("/quiz")
def quiz():
    return render_template(
        "quiz.html",
        questions=PUBLIC_QUESTIONS,
        departments=DEPARTMENTS,
        regions=REGIONS,
        deadline=QUIZ_DEADLINE,
        quiz_open=is_quiz_open(),
    )


@app.get("/api/quiz/entry")
def quiz_entry():
    return jsonify({"ok": True, "quiz_url": get_quiz_url()})


@app.get("/api/quiz/status")
def quiz_status():
    remaining = (QUIZ_DEADLINE - now_cn()).total_seconds()
    return jsonify({
        "ok": True,
        "open": is_quiz_open(),
        "deadline": QUIZ_DEADLINE.isoformat(),
        "remaining_seconds": max(0, int(remaining)),
    })


def submission_payload(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "score": f"{row['correct_count']}/{row['total_count']}",
        "score_pct": float(row["score_pct"]),
        "created_at": format_datetime(row["created_at"]),
    }


@app.post("/api/submit")
def submit_answer():
    if not is_quiz_open():
        return json_error("答题通道已关闭", 403)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return json_error("无效的请求数据")

    request_id = safe_text(data.get("request_id"), 64)
    try:
        uuid.UUID(request_id)
    except (ValueError, TypeError, AttributeError):
        return json_error("request_id 无效")

    nickname = safe_text(data.get("nickname"), 30)
    department = safe_text(data.get("department"), 64)
    region = safe_text(data.get("region"), 16)
    raw_answers = data.get("answers")

    if not nickname:
        return json_error("姓名不能为空")
    if department not in DEPARTMENTS:
        return json_error("部门无效")
    if region not in REGIONS:
        return json_error("区域无效")
    if not isinstance(raw_answers, list) or len(raw_answers) != len(QUESTIONS):
        return json_error("必须完成全部题目后提交")

    answer_map: dict[int, str] = {}
    for item in raw_answers:
        if not isinstance(item, dict):
            return json_error("答案格式无效")
        qid = item.get("question_id")
        answer_key = safe_text(item.get("answer"), 8)
        if not isinstance(qid, int) or qid not in EXPECTED_QUESTION_IDS:
            return json_error("题目编号无效")
        if qid in answer_map:
            return json_error(f"第 {qid} 题重复提交")
        valid_keys = {opt["key"] for opt in QUESTION_MAP[qid]["options"]}
        if answer_key not in valid_keys:
            return json_error(f"第 {qid} 题选项无效")
        answer_map[qid] = answer_key

    if set(answer_map) != EXPECTED_QUESTION_IDS:
        return json_error("题目不完整")

    with engine.connect() as conn:
        existing = conn.execute(
            select(submissions).where(submissions.c.request_id == request_id)
        ).mappings().first()
        if existing:
            return jsonify({"ok": True, "duplicate": True, "record": submission_payload(existing)})

    submission_id = str(uuid.uuid4())
    created_at = now_cn()
    details: list[dict[str, Any]] = []
    correct_count = 0
    for qid in sorted(answer_map):
        question = QUESTION_MAP[qid]
        answer_key = answer_map[qid]
        option_text = next(opt["text"] for opt in question["options"] if opt["key"] == answer_key)
        is_correct = question["correct"] == answer_key
        correct_count += int(is_correct)
        details.append({
            "submission_id": submission_id,
            "question_id": qid,
            "question_text": question["text"],
            "answer_key": answer_key,
            "answer_text": option_text,
            "is_correct": is_correct,
            "danmaku": f'{answer_key} "{option_text}"',
            "created_at": created_at,
        })

    total_count = len(QUESTIONS)
    values = {
        "id": submission_id,
        "request_id": request_id,
        "nickname": nickname,
        "department": department,
        "region": region,
        "correct_count": correct_count,
        "total_count": total_count,
        "score_pct": round(correct_count / total_count * 100, 2),
        "created_at": created_at,
    }
    try:
        with engine.begin() as conn:
            # 同一“姓名 + 部门 + 区域”只保留一条最新答题记录。
            # PostgreSQL 使用事务级 advisory lock，避免相同身份并发提交时互相覆盖。
            if engine.dialect.name == "postgresql":
                identity_key = "\x1f".join((nickname, department, region))
                conn.execute(
                    select(
                        func.pg_advisory_xact_lock(
                            func.hashtext(identity_key)
                        )
                    )
                )

            previous_ids = conn.execute(
                select(submissions.c.id).where(
                    and_(
                        submissions.c.nickname == nickname,
                        submissions.c.department == department,
                        submissions.c.region == region,
                    )
                )
            ).scalars().all()

            if previous_ids:
                conn.execute(
                    delete(answer_details).where(
                        answer_details.c.submission_id.in_(previous_ids)
                    )
                )
                conn.execute(
                    delete(submissions).where(
                        submissions.c.id.in_(previous_ids)
                    )
                )

            conn.execute(insert(submissions).values(**values))
            conn.execute(insert(answer_details), details)
    except IntegrityError:
        with engine.connect() as conn:
            existing = conn.execute(
                select(submissions).where(submissions.c.request_id == request_id)
            ).mappings().first()
        if existing:
            return jsonify({"ok": True, "duplicate": True, "record": submission_payload(existing)})
        logger.exception("提交写入冲突")
        return json_error("数据写入冲突，请重试", 409)
    except SQLAlchemyError:
        logger.exception("提交写入失败 request_id=%s", request_id)
        return json_error("服务暂时不可用，请稍后重试", 503)

    return jsonify({"ok": True, "duplicate": False, "record": submission_payload(values)}), 201


@app.get("/api/danmaku")
def get_danmaku():
    after_id = max(request.args.get("after_id", 0, type=int), 0)
    limit = min(max(request.args.get("limit", 100, type=int), 1), 200)
    with engine.connect() as conn:
        max_id = conn.scalar(select(func.max(answer_details.c.id))) or 0
        reset = after_id > max_id and after_id > 0
        if after_id == 0:
            rows = conn.execute(
                select(answer_details.c.id, answer_details.c.danmaku)
                .order_by(answer_details.c.id.desc()).limit(limit)
            ).mappings().all()
            rows = list(reversed(rows))
        else:
            rows = conn.execute(
                select(answer_details.c.id, answer_details.c.danmaku)
                .where(answer_details.c.id > after_id)
                .order_by(answer_details.c.id.asc()).limit(limit)
            ).mappings().all()
    items = [{"id": row["id"], "text": row["danmaku"]} for row in rows]
    return jsonify({
        "ok": True,
        "items": items,
        "last_id": items[-1]["id"] if items else (0 if reset else after_id),
        "has_more": bool(items and items[-1]["id"] < max_id),
        "reset": reset,
    })


@app.get("/admin")
@admin_required
def admin():
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 50
    try:
        with engine.connect() as conn:
            total = conn.scalar(select(func.count()).select_from(submissions)) or 0
            total_pages = max(1, (total + per_page - 1) // per_page)
            page = min(page, total_pages)
            rows = conn.execute(
                select(submissions).order_by(submissions.c.created_at.desc())
                .offset((page - 1) * per_page).limit(per_page)
            ).mappings().all()
            stat_rows = conn.execute(
                select(answer_details.c.question_id, answer_details.c.question_text,
                       answer_details.c.answer_key, func.count().label("count"))
                .group_by(answer_details.c.question_id, answer_details.c.question_text, answer_details.c.answer_key)
            ).mappings().all()
            dept_rows = conn.execute(
                select(submissions.c.department, func.count().label("count")).group_by(submissions.c.department)
            ).mappings().all()
            region_rows = conn.execute(
                select(submissions.c.region, func.count().label("count")).group_by(submissions.c.region)
            ).mappings().all()
            avg_score = float(conn.scalar(select(func.avg(submissions.c.score_pct))) or 0)
            full_score = conn.scalar(
                select(func.count()).select_from(submissions).where(submissions.c.score_pct == 100)
            ) or 0

        stats = {}
        for row in stat_rows:
            qid = str(row["question_id"])
            stats.setdefault(qid, {"question": row["question_text"], "counts": {}})
            stats[qid]["counts"][row["answer_key"]] = row["count"]
        answer_rows = [{
            **dict(row),
            "score": f"{row['correct_count']}/{row['total_count']}",
            "score_pct": float(row["score_pct"]),
            "created_at": format_datetime(row["created_at"]),
        } for row in rows]
        dept_counts = {r["department"]: r["count"] for r in dept_rows}
        region_counts = {r["region"]: r["count"] for r in region_rows}
        return render_template(
            "admin.html", answers=answer_rows, all_count=total, page=page,
            total_pages=total_pages, per_page=per_page, stats=stats,
            questions=QUESTIONS, departments=DEPARTMENTS, regions=REGIONS,
            dept_counts=dept_counts, region_counts=region_counts,
            avg_score=round(avg_score, 1), full_score=full_score,
            dept_max=max(dept_counts.values(), default=1),
            region_max=max(region_counts.values(), default=1),
            destructive_actions_enabled=ENABLE_DESTRUCTIVE_ADMIN_ACTIONS,
        )
    except Exception:
        error_id = f"admin-{uuid.uuid4().hex[:10]}"
        logger.exception("管理后台加载失败 error_id=%s", error_id)
        return jsonify({"ok": False, "msg": "后台加载失败", "error_id": error_id}), 500


@app.get("/api/export")
@admin_required
def export_data():
    """按人员导出：每次有效提交一行，10 道题横向展开。"""
    with engine.connect() as conn:
        submission_rows = conn.execute(
            select(
                submissions.c.id,
                submissions.c.nickname,
                submissions.c.department,
                submissions.c.region,
                submissions.c.correct_count,
                submissions.c.total_count,
                submissions.c.score_pct,
                submissions.c.created_at,
            ).order_by(submissions.c.created_at.asc())
        ).mappings().all()

        detail_rows = conn.execute(
            select(
                answer_details.c.submission_id,
                answer_details.c.question_id,
                answer_details.c.answer_key,
                answer_details.c.answer_text,
            ).order_by(
                answer_details.c.submission_id.asc(),
                answer_details.c.question_id.asc(),
            )
        ).mappings().all()

    answers_by_submission = {}
    for detail in detail_rows:
        answers_by_submission.setdefault(
            detail["submission_id"], {}
        )[int(detail["question_id"])] = (
            f'{detail["answer_key"]} {detail["answer_text"]}'
        )

    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)

    writer.writerow([
        "提交ID",
        "姓名",
        "部门",
        "区域",
        "得分",
        "得分率",
        "提交时间",
        *[f"第{i}题" for i in range(1, len(QUESTIONS) + 1)],
    ])

    for row in submission_rows:
        answers = answers_by_submission.get(row["id"], {})
        writer.writerow([
            csv_safe(row["id"]),
            csv_safe(row["nickname"]),
            csv_safe(row["department"]),
            csv_safe(row["region"]),
            f'{row["correct_count"]}/{row["total_count"]}',
            f'{float(row["score_pct"]):.2f}%',
            format_datetime(row["created_at"]),
            *[
                csv_safe(answers.get(question_id, ""))
                for question_id in range(1, len(QUESTIONS) + 1)
            ],
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = (
        "attachment; filename=quiz_submissions.csv"
    )
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response


def get_prize_status(conn) -> dict[str, Any]:
    used_rows = conn.execute(
        select(draw_records.c.prize, func.count().label("used")).group_by(draw_records.c.prize)
    ).mappings().all()
    used = {r["prize"]: int(r["used"]) for r in used_rows}
    return {
        name: {
            "total": int(info["total"]),
            "used": used.get(name, 0),
            "remain": max(0, int(info["total"]) - used.get(name, 0)),
        }
        for name, info in PRIZES.items()
    }


@app.get("/lucky")
@admin_required
def lucky_draw():
    return render_template("lucky_draw.html", destructive_actions_enabled=ENABLE_DESTRUCTIVE_ADMIN_ACTIONS)


@app.post("/api/lucky/import")
@admin_write_required
def import_employees():
    if "file" not in request.files:
        return json_error("请上传文件")
    uploaded = request.files["file"]
    filename = safe_text(uploaded.filename, 255)
    if not filename.lower().endswith(".xlsx"):
        return json_error("仅支持 .xlsx 文件")
    try:
        import pandas as pd
        df = pd.read_excel(uploaded.stream, engine="openpyxl")
    except Exception:
        logger.exception("员工名单读取失败")
        return json_error("Excel 文件读取失败")
    if len(df) > MAX_EMPLOYEE_ROWS:
        return json_error(f"员工数量不能超过 {MAX_EMPLOYEE_ROWS} 行")

    cols = list(df.columns)
    name_col = dept_col = base_col = employee_no_col = None
    for col in cols:
        label = str(col).strip()
        lower = label.lower()
        if any(key in label for key in ("姓名", "名字")) or lower == "name":
            name_col = col
        elif any(key in label for key in ("部门",)) or "dept" in lower:
            dept_col = col
        elif "base" in lower or any(key in label for key in ("区域", "地点", "城市")):
            base_col = col
        elif any(key in label for key in ("工号", "员工号", "员工编号")) or lower in {"employee_no", "employee_id"}:
            employee_no_col = col
    if name_col is None:
        return json_error("未找到姓名列，请确保 Excel 包含【姓名】列")

    rows: list[dict[str, Any]] = []
    seen_exact: set[tuple[str, str, str]] = set()
    seen_employee_no: set[str] = set()
    duplicates_removed = 0
    for _, row in df.iterrows():
        name = safe_text(row[name_col] if not pd.isna(row[name_col]) else "", 64)
        department = safe_text(row[dept_col] if dept_col is not None and not pd.isna(row[dept_col]) else "", 128)
        base = safe_text(row[base_col] if base_col is not None and not pd.isna(row[base_col]) else "", 64)
        employee_no = safe_text(row[employee_no_col] if employee_no_col is not None and not pd.isna(row[employee_no_col]) else "", 64) or None
        if not name:
            continue
        exact = (name, department, base)
        if exact in seen_exact:
            duplicates_removed += 1
            continue
        if employee_no and employee_no in seen_employee_no:
            return json_error(f"员工编号重复：{employee_no}")
        seen_exact.add(exact)
        if employee_no:
            seen_employee_no.add(employee_no)
        rows.append({
            "id": str(uuid.uuid4()), "employee_no": employee_no, "name": name,
            "department": department, "base": base, "enabled": True,
        })
    if not rows:
        return json_error("未读取到有效员工数据")

    try:
        with engine.begin() as conn:
            conn.execute(delete(draw_records))
            conn.execute(delete(employees))
            conn.execute(insert(employees), rows)
    except IntegrityError:
        logger.exception("员工名单存在唯一键冲突")
        return json_error("员工编号存在重复", 409)
    return jsonify({"ok": True, "count": len(rows), "duplicates_removed": duplicates_removed})


@app.get("/api/lucky/employees")
@admin_required
def get_employees():
    with engine.connect() as conn:
        total = conn.scalar(select(func.count()).select_from(employees).where(employees.c.enabled.is_(True))) or 0
        available_rows = conn.execute(
            select(employees.c.id, employees.c.name, employees.c.department, employees.c.base)
            .outerjoin(draw_records, draw_records.c.employee_id == employees.c.id)
            .where(and_(employees.c.enabled.is_(True), draw_records.c.id.is_(None)))
            .order_by(employees.c.name.asc())
        ).mappings().all()
    return jsonify({"ok": True, "total": total, "available": len(available_rows), "employees": [dict(row) for row in available_rows]})


@app.get("/api/lucky/prizes")
@admin_required
def get_prizes():
    with engine.connect() as conn:
        return jsonify({"ok": True, "prizes": get_prize_status(conn)})


def draw_winners(prize_name: str):
    """一次性按隐藏地域配额抽完指定奖品；全局禁止重复中奖。"""
    prize_rule = PRIZES.get(prize_name)
    if not prize_rule:
        return None, json_error("无效的奖品类别")

    quotas = prize_rule["region_quotas"]
    if sum(quotas.values()) != prize_rule["total"]:
        logger.error("奖品配额配置错误 prize=%s", prize_name)
        return None, json_error("奖品配置错误，请联系管理员", 500)

    try:
        with engine.begin() as conn:
            prize_stmt = select(prize_table).where(prize_table.c.name == prize_name)
            if engine.dialect.name in {"postgresql", "mysql"}:
                prize_stmt = prize_stmt.with_for_update()
            prize = conn.execute(prize_stmt).mappings().first()
            if not prize:
                return None, json_error("奖品不存在", 404)

            used = conn.scalar(
                select(func.count()).select_from(draw_records).where(draw_records.c.prize == prize_name)
            ) or 0
            if used > 0:
                return None, json_error(f"{prize_name}已完成抽取，不允许重复或补抽", 409)

            available_stmt = (
                select(employees.c.id, employees.c.name, employees.c.department, employees.c.base)
                .outerjoin(draw_records, draw_records.c.employee_id == employees.c.id)
                .where(and_(employees.c.enabled.is_(True), draw_records.c.id.is_(None)))
            )
            if engine.dialect.name == "postgresql":
                available_stmt = available_stmt.with_for_update(of=employees, skip_locked=True)
            elif engine.dialect.name == "mysql":
                available_stmt = available_stmt.with_for_update(skip_locked=True)

            available = conn.execute(available_stmt).mappings().all()
            try:
                selected = select_winners_by_region(available, quotas)
            except LotteryRuleError as exc:
                return None, json_error(f"可抽人员不足：{exc}。本次未产生任何中奖记录", 409)
            created_at = now_cn()
            conn.execute(insert(draw_records), [
                {"employee_id": row["id"], "prize": prize_name, "created_at": created_at}
                for row in selected
            ])
            result = [
                {
                    "employee_id": row["id"],
                    "name": row["name"],
                    "department": row["department"],
                    "base": row["base"],
                }
                for row in selected
            ]
        return result, None
    except IntegrityError:
        logger.exception("并发抽奖冲突 prize=%s", prize_name)
        return None, json_error("抽奖发生并发冲突，本次未完成，请检查记录后重试", 409)
    except SQLAlchemyError:
        logger.exception("抽奖失败 prize=%s", prize_name)
        return None, json_error("抽奖服务暂时不可用", 503)


@app.post("/api/lucky/draw")
@admin_write_required
def draw_lucky():
    return json_error("当前规则仅允许每个奖品一次性抽完", 403)


@app.post("/api/lucky/draw_all")
@admin_write_required
def draw_all_lucky():
    data = request.get_json(silent=True) or {}
    prize_name = safe_text(data.get("prize"), 64)
    if prize_name not in PRIZES:
        return json_error("无效的奖品类别")
    config = PRIZES[prize_name]
    limits = config.get("base_limits") or {}
    try:
        with engine.begin() as conn:
            prize_stmt = select(prize_table).where(prize_table.c.name == prize_name)
            if engine.dialect.name in {"postgresql", "mysql"}:
                prize_stmt = prize_stmt.with_for_update()
            prize = conn.execute(prize_stmt).mappings().first()
            if not prize:
                return json_error("奖品不存在", 404)

            used_total = conn.scalar(
                select(func.count()).select_from(draw_records).where(draw_records.c.prize == prize_name)
            ) or 0
            remain_total = int(prize["total_count"]) - int(used_total)
            if remain_total <= 0:
                return json_error(f"{prize_name}已抽完", 409)

            used_rows = conn.execute(
                select(employees.c.base, func.count().label("used"))
                .select_from(draw_records.join(employees, draw_records.c.employee_id == employees.c.id))
                .where(draw_records.c.prize == prize_name)
                .group_by(employees.c.base)
            ).mappings().all()
            used_by_base = {r["base"]: int(r["used"]) for r in used_rows}
            remaining_by_base = {
                base: max(0, int(limit) - used_by_base.get(base, 0))
                for base, limit in limits.items()
            }

            available_stmt = (
                select(employees.c.id, employees.c.name, employees.c.department, employees.c.base)
                .outerjoin(draw_records, draw_records.c.employee_id == employees.c.id)
                .where(and_(employees.c.enabled.is_(True), draw_records.c.id.is_(None)))
            )
            if engine.dialect.name == "postgresql":
                available_stmt = available_stmt.with_for_update(of=employees, skip_locked=True)
            elif engine.dialect.name == "mysql":
                available_stmt = available_stmt.with_for_update(skip_locked=True)
            available = conn.execute(available_stmt).mappings().all()
            pools = {}
            for row in available:
                pools.setdefault(row["base"], []).append(row)

            shortages = []
            selected = []
            for base, need in remaining_by_base.items():
                if need <= 0:
                    continue
                pool = list(pools.get(base, []))
                if len(pool) < need:
                    shortages.append(f"{base}需{need}人，当前仅{len(pool)}人可抽")
                else:
                    selected.extend(random.sample(pool, need))
            if shortages:
                return json_error("区域人数不足：" + "；".join(shortages), 409)
            if len(selected) != remain_total:
                return json_error("区域配额与剩余奖品数量不一致，抽奖已取消", 409)

            created_at = now_cn()
            conn.execute(insert(draw_records), [
                {"employee_id": row["id"], "prize": prize_name, "created_at": created_at}
                for row in selected
            ])
            winners = [{
                "employee_id": row["id"], "name": row["name"],
                "department": row["department"], "base": row["base"]
            } for row in selected]
        with engine.connect() as conn:
            status = get_prize_status(conn)
        return jsonify({"ok": True, "winners": winners, "count": len(winners),
                        "prize": prize_name, "prizes": status})
    except IntegrityError:
        logger.exception("并发抽奖冲突 prize=%s", prize_name)
        return json_error("抽奖发生并发冲突，请重试", 409)
    except SQLAlchemyError:
        logger.exception("抽奖失败 prize=%s", prize_name)
        return json_error("抽奖服务暂时不可用", 503)


@app.get("/api/lucky/records")
@admin_required
def get_draw_records():
    with engine.connect() as conn:
        rows = conn.execute(
            select(draw_records.c.id, employees.c.name, employees.c.department, employees.c.base,
                   draw_records.c.prize, draw_records.c.created_at)
            .join(employees, employees.c.id == draw_records.c.employee_id)
            .order_by(draw_records.c.created_at.desc())
        ).mappings().all()
    records = [{
        "id": row["id"], "name": row["name"], "department": row["department"],
        "base": row["base"], "prize": row["prize"],
        "created_at": format_datetime(row["created_at"]),
    } for row in rows]
    return jsonify({"ok": True, "count": len(records), "records": records})


@app.post("/api/lucky/reset")
@admin_write_required
def reset_lucky():
    with engine.begin() as conn:
        conn.execute(delete(draw_records))
        conn.execute(delete(employees))
    return jsonify({"ok": True, "msg": "抽奖数据已重置"})


@app.post("/api/lucky/clear_records")
@destructive_actions_required
def clear_lucky_records():
    with engine.begin() as conn:
        conn.execute(delete(draw_records))
    return jsonify({"ok": True, "msg": "中奖记录已清空"})


@app.post("/api/clear")
@admin_write_required
def clear_data():
    with engine.begin() as conn:
        conn.execute(delete(answer_details))
        conn.execute(delete(submissions))
    return jsonify({"ok": True, "msg": "所有答题数据已清除"})


@app.errorhandler(413)
def request_too_large(_error):
    return json_error("上传文件或请求体过大", 413)


@app.errorhandler(500)
def internal_error(error):
    logger.exception("未处理的服务器错误: %s", error)
    return json_error("服务器内部错误", 500)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    logger.warning("当前通过 Flask 开发服务器启动，仅用于本地验证；生产环境请使用 Gunicorn。")
    app.run(host="0.0.0.0", port=port, threaded=True)
