import random
import uuid
from locust import HttpUser, between, task
from locust.exception import StopUser

DEPARTMENTS = [
    "Office 服务研发部", "基础框架部", "移动产研部", "演示产研部",
    "表格产研部", "Office 云文档产研部", "AI创新部", "PC多平台产研部",
    "文档产研部", "版式产研部", "质量保障部", "平台（PM+BP+秘书）",
]
REGIONS = ["珠海", "武汉", "北京", "广州"]

class QuizUser(HttpUser):
    wait_time = between(0.2, 1.0)

    @task
    def finish_quiz(self):
        request_id = str(uuid.uuid4())
        self.client.get("/quiz", name="GET /quiz")
        answers = [
            {"question_id": qid, "answer": random.choice(["A", "B", "C", "D"])}
            for qid in range(1, 11)
        ]
        with self.client.post(
            "/api/submit",
            name="POST /api/submit",
            json={
                "request_id": request_id,
                "nickname": "load-" + request_id[:8],
                "department": random.choice(DEPARTMENTS),
                "region": random.choice(REGIONS),
                "answers": answers,
            },
            catch_response=True,
        ) as response:
            if response.status_code not in (200, 201):
                response.failure(response.text[:300])
        raise StopUser()
