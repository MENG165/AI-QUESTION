import os

bind = os.getenv("GUNICORN_BIND", "127.0.0.1:8000")
database_url = os.getenv("DATABASE_URL", "sqlite:///data/quiz.db")

# SQLite 保持单进程，减少跨进程写竞争；正式高并发请使用 PostgreSQL。
workers = 1 if database_url.startswith("sqlite") else int(os.getenv("GUNICORN_WORKERS", "4"))
threads = int(os.getenv("GUNICORN_THREADS", "8" if database_url.startswith("sqlite") else "4"))
worker_class = "gthread"
backlog = 4096
timeout = 20
graceful_timeout = 20
keepalive = 5
max_requests = 5000
max_requests_jitter = 500
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info").lower()
capture_output = True
preload_app = False
