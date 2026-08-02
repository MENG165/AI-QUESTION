"""隐藏地域配额纯逻辑回归测试。"""

from __future__ import annotations

import ast
import random
from collections import Counter
from pathlib import Path

import pytest

from lottery_rules import LotteryRuleError, select_winners_by_region


def load_prizes() -> dict:
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    tree = ast.parse(app_path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "PRIZES" for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("未找到 PRIZES")


def make_employees(per_region: int = 50) -> list[dict]:
    return [
        {"id": f"{region}-{index}", "name": f"{region}员工{index}", "base": region}
        for region in ("珠海", "武汉", "广州", "北京")
        for index in range(per_region)
    ]


def test_prize_totals_match_hidden_quotas():
    prizes = load_prizes()
    assert set(prizes) == {"西屋手持风扇", "Token Summer定制键帽", "蕉下睡眠眼罩"}
    for prize_name, rule in prizes.items():
        assert sum(rule["region_quotas"].values()) == rule["total"], prize_name


def test_exact_region_quotas_and_no_duplicate_across_prizes():
    prizes = load_prizes()
    available = make_employees()
    winner_ids: set[str] = set()

    for index, (_prize_name, rule) in enumerate(prizes.items()):
        eligible = [employee for employee in available if employee["id"] not in winner_ids]
        selected = select_winners_by_region(
            eligible,
            rule["region_quotas"],
            rng=random.Random(20260801 + index),
        )
        assert len(selected) == rule["total"]
        assert Counter(item["base"] for item in selected) == Counter(rule["region_quotas"])
        selected_ids = {item["id"] for item in selected}
        assert len(selected_ids) == rule["total"]
        assert winner_ids.isdisjoint(selected_ids)
        winner_ids.update(selected_ids)

    assert len(winner_ids) == 70


def test_shortage_raises_without_partial_result():
    available = [employee for employee in make_employees() if employee["base"] != "北京"]
    with pytest.raises(LotteryRuleError, match="北京缺1人"):
        select_winners_by_region(
            available,
            {"珠海": 9, "武汉": 9, "广州": 1, "北京": 1},
            rng=random.Random(1),
        )
