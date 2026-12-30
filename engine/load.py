"""표 읽기 — JSON을 엔진이 쓰기 쉬운 색인으로 바꾼다.

표끼리 이름이 어긋나면 조용히 넘어가지 않고 `TableError`로 멈춘다.
세부 아이템(`parent`가 있는 아이템)은 여기서 원래 아이템의 조합을 물려받는다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import product
from pathlib import Path

from . import config


class TableError(ValueError):
    """표에 없는 이름을 다른 표가 가리킬 때."""


@dataclass(frozen=True)
class Item:
    """아이템 하나."""

    id: str
    name: str
    slot: str
    temp_min: float
    temp_max: float
    clo: float
    sex: str
    styles: tuple[str, ...]
    colors: tuple[str, ...]
    drop_when_wet: bool = False
    warm_twin: str | None = None      # 더 따뜻한 소재 버전의 이름
    cool_delta: float | None = None   # 시원한 소재 버전이 있으면 그만큼 뺀다
    parent: str | None = None         # 세부 아이템이면 원래 아이템의 이름


@dataclass(frozen=True)
class Tables:
    """엔진이 보는 표 전체. 한 번 읽어 재사용한다."""

    items: dict[str, Item]
    styles: tuple[str, ...]
    bands: tuple[dict, ...]
    pairs: tuple[dict, ...]
    exclusions: frozenset[frozenset[str]]
    colors: dict[str, str]
    settings: dict

    def band_for(self, temp: float) -> dict:
        """기온이 들어가는 구간. 표 밖이면 가장 가까운 끝 구간."""
        for band in self.bands:
            if temp < band["below"]:
                return band
        return self.bands[-1]

    def excluded(self, names) -> bool:
        """같이 못 입는 쌍이 하나라도 들어 있나."""
        names = tuple(names)
        return any(frozenset({a, b}) in self.exclusions
                   for i, a in enumerate(names) for b in names[i + 1:])


def _read(folder: Path, name: str) -> dict:
    """폴더에서 JSON 하나를 읽는다."""
    return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))


def _check(tables: Tables) -> None:
    """표끼리 이름이 맞는지 본다."""
    for item in tables.items.values():
        if item.slot not in config.SLOTS:
            raise TableError(f"{item.name}: 모르는 칸 {item.slot}")
        for color in item.colors:
            if color not in tables.colors:
                raise TableError(f"{item.name}: 색 표에 없는 색 {color}")
        for style in item.styles:
            if style not in tables.styles:
                raise TableError(f"{item.name}: 스타일 표에 없는 스타일 {style}")
        if item.warm_twin and item.warm_twin not in tables.items:
            raise TableError(f"{item.name}: 아이템 표에 없는 짝 {item.warm_twin}")
        if item.parent:
            parent = tables.items.get(item.parent)
            if parent is None or parent.slot != item.slot or parent.parent:
                raise TableError(f"{item.name}: 원래 아이템으로 쓸 수 없는 이름 {item.parent}")
    for row in tables.pairs:
        for name in (row["top"], row["bottom"]):
            if name not in tables.items:
                raise TableError(f"조합 {row['id']}: 아이템 표에 없는 이름 {name}")
        if row["grade"] not in tables.settings["pair_grades"]:
            raise TableError(f"조합 {row['id']}: 모르는 등급 {row['grade']}")
    for pair in tables.exclusions:
        for name in pair:
            if name not in tables.items:
                raise TableError(f"같이 못 입는 조합: 아이템 표에 없는 이름 {name}")


def inherit(tables: Tables) -> Tables:
    """세부 아이템이 원래 아이템의 조합과 '같이 못 입는 쌍'을 물려받은 표.

    직접 적은 조합이 먼저다. 같은 상하의가 이미 적혀 있으면 물려받지 않고, 물려받은 줄은 뒤에 붙인다.
    """
    family = {name: [name] for name in tables.items}
    for item in tables.items.values():
        if item.parent:
            family[item.parent].append(item.name)

    pairs = list(tables.pairs)
    known = {(row["top"], row["bottom"]) for row in pairs}
    for row in tables.pairs:
        for top, bottom in product(family[row["top"]], family[row["bottom"]]):
            if (top, bottom) not in known:
                known.add((top, bottom))
                pairs.append({**row, "id": f"{row['id']}+{len(pairs) + 1}", "top": top,
                              "bottom": bottom, "inherited_from": row["id"]})
    exclusions = {frozenset(names) for pair in tables.exclusions
                  for names in product(*(family[name] for name in pair))}
    return replace(tables, pairs=tuple(pairs), exclusions=frozenset(exclusions))


@lru_cache(maxsize=4)
def load(folder: Path = config.DATA_DIR) -> Tables:
    """폴더의 JSON을 읽어 Tables 하나로. 같은 파일이면 같은 결과."""
    raw = _read(folder, "items")
    items = {}
    for row in raw["items"]:
        item = Item(**{**row, "styles": tuple(row["styles"]), "colors": tuple(row["colors"])})
        items[item.name] = item
    outfits = _read(folder, "outfits")
    tables = Tables(
        items=items,
        styles=tuple(raw["styles"]),
        bands=tuple(_read(folder, "temp_bands")["bands"]),
        pairs=tuple(outfits["pairs"]),
        exclusions=frozenset(frozenset(p) for p in outfits["exclusions"]),
        colors=_read(folder, "colors")["colors"],
        settings=_read(folder, "settings"),
    )
    _check(tables)
    return inherit(tables)
