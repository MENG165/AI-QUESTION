"""抽奖地域配额纯逻辑，不依赖 Flask 或数据库。"""

from __future__ import annotations

import secrets
from collections.abc import Mapping, Sequence
from typing import Any


class LotteryRuleError(ValueError):
    """地域配额无法满足。"""


def select_winners_by_region(
    available: Sequence[Mapping[str, Any]],
    quotas: Mapping[str, int],
    *,
    rng: Any | None = None,
) -> list[Mapping[str, Any]]:
    """按地域精确抽取并打乱结果；任一地域不足时不返回部分结果。"""
    if any(not isinstance(count, int) or count < 0 for count in quotas.values()):
        raise LotteryRuleError("地域配额必须是非负整数")

    grouped: dict[str, list[Mapping[str, Any]]] = {region: [] for region in quotas}
    for employee in available:
        region = str(employee.get("base", "")).strip()
        if region in grouped:
            grouped[region].append(employee)

    shortages = {
        region: quota - len(grouped[region])
        for region, quota in quotas.items()
        if len(grouped[region]) < quota
    }
    if shortages:
        text = "、".join(f"{region}缺{count}人" for region, count in shortages.items())
        raise LotteryRuleError(text)

    randomizer = rng or secrets.SystemRandom()
    selected: list[Mapping[str, Any]] = []
    for region, quota in quotas.items():
        selected.extend(randomizer.sample(grouped[region], quota))
    randomizer.shuffle(selected)
    return selected
