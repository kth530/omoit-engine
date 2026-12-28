"""1단계 — 후보 거르기. 날씨 · 성별 · 비로 아이템을 거르고 1 · 2순위를 매긴다."""

from __future__ import annotations

from dataclasses import dataclass

from . import config
from .load import Item, Tables
from .weather import Weather


@dataclass(frozen=True)
class Candidate:
    """그 날씨에 쓸 수 있는 아이템 하나."""

    item: Item
    tier: int       # 1 = 적정 기온 안, 2 = 설정한 폭만큼 벗어남
    reason: str


def reference_temp(item: Item, weather: Weather) -> float:
    """그 아이템을 거를 때 쓰는 기온."""
    return weather.temp_max if item.slot in config.BY_DAY_HIGH else weather.temp_min


def tier_of(item: Item, temp: float, margin: float) -> int | None:
    """1순위 · 2순위 · 제외(None)."""
    if item.temp_min <= temp <= item.temp_max:
        return 1
    if item.temp_min - margin <= temp <= item.temp_max + margin:
        return 2
    return None


def blocked(item: Item, *, sex: str, wet: bool) -> str | None:
    """기온과 상관없이 빼야 하면 그 이유, 아니면 None."""
    if item.sex not in ("공용", sex):
        return f"성별 {item.sex} 전용"
    if wet and item.drop_when_wet:
        return "비 · 눈 오는 날 제외"
    return None


def collect(tables: Tables, weather: Weather, *,
            sex: str) -> tuple[dict[str, list[Candidate]], dict[str, str]]:
    """칸별 후보와, 빠진 아이템의 이유."""
    kept: dict[str, list[Candidate]] = {slot: [] for slot in config.SLOTS}
    dropped: dict[str, str] = {}
    margin = tables.settings["tier2_margin"]
    for item in tables.items.values():
        why = blocked(item, sex=sex, wet=weather.wet)
        if why:
            dropped[item.name] = why
            continue
        temp = reference_temp(item, weather)
        tier = tier_of(item, temp, margin)
        if tier is None:
            dropped[item.name] = f"기준 {temp}℃가 적정 기온 밖"
            continue
        kept[item.slot].append(Candidate(item, tier, f"{item.name}: {tier}순위"))
    for group in kept.values():
        group.sort(key=lambda c: (c.tier, c.item.id))
    return kept, dropped
