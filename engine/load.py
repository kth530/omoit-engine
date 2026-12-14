"""data/build의 JSON을 읽고, 엔진이 쓰기 쉬운 색인을 만든다.

data/build는 엑셀 시트와 1:1이다 (D-17). 여기서 하는 일:
- 아이템을 이름으로 찾을 수 있게 색인
- 01 '아이템 속성' + 02 '아이템 스타일'을 아이템 하나로 합치기
- 색 짝 · 조건 · 퍼스널컬러를 (색) · (색, 색) 키로 색인
- config의 결정(D-08 ~ D-11 · D-16 · T-xx)을 여기서 한 번 적용

네트워크 · 랜덤 · 현재 시각을 쓰지 않는다 (AGENTS.md 7번).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import config

BUILD = Path(__file__).resolve().parent.parent / "data" / "build"


@dataclass(frozen=True)
class Item:
    """아이템 하나 — 01 '아이템 속성' + 02 '아이템 스타일'을 합친 것."""

    id: str
    name: str
    slot: str              # 엑셀 '칸' (아우터 · 상의 …)
    slot_code: str         # PRODUCT 8장 코드 (outer · top …)
    temp_min: float
    temp_max: float
    clo: float
    layer: str | None      # 겹쳐 입기: 안에 · 위에 · None
    basic: bool            # 기본템
    drop_when_wet: bool
    sex: str               # 공용 · 남성 · 여성
    styles: tuple[str, ...]
    main_colors: tuple[str, ...]
    sub_colors: tuple[str, ...]
    search: str
    cool_delta: float | None   # 린넨 · 쿨 버전이 있으면 그만큼 시원 (음수)
    thickness: str | None
    memo: str | None = None
    use: bool = True       # 01 '추천에 쓰기'가 X면 후보에서 뺀다 (T-58 ⑫)

    @property
    def display_name(self) -> str:
        """화면 · 검색어에 쓰는 이름 (T-08)."""
        return config.DISPLAY_NAME.get(self.name, self.name)

    @property
    def has_cool(self) -> bool:
        """린넨 · 쿨 버전이 있는 아이템인가 (01 '무신사 근거' 5% 이상 기준)."""
        return self.cool_delta is not None

    def search_text(self, color: str, *, cool: bool = False) -> str:
        """무신사 검색어 = 색 + 검색어. 린넨 · 쿨이면 앞에 '린넨' (T-10).

        색 이름은 검색할 때만 바꿔 쓴다 (`config.SEARCH_COLOR_NAME`, T-58 ⑬) —
        표의 색 이름을 바꾸면 03 · 04 판정이 전부 따라 움직인다.
        """
        parts = [config.SEARCH_COLOR_NAME.get(color, color)]
        if cool:
            parts.append(config.COOL_SEARCH_PREFIX)
        parts.append(config.DISPLAY_NAME.get(self.name, self.search))
        return " ".join(parts)


@dataclass(frozen=True)
class Tables:
    """엔진이 보는 표 전체. 한 번 읽어 두고 재사용한다."""

    items: dict[str, Item]                     # 이름 → Item
    items_by_id: dict[str, Item]
    bands: tuple[dict, ...]                    # 기온 구간 11개
    params: dict[str, float]                   # 2순위 폭 등
    messages: dict[str, dict]                  # M1~M8
    very_cold_gap_clo: float
    message_join: str

    style_fit: dict[str, dict[str, str | None]]
    styles: tuple[str, ...]
    style_group: dict[str, str]                # 스타일 → 공용 · 남성 · 여성
    pairs: dict[str, dict]                     # C001~C139
    exclusions: dict[frozenset, str]           # {아이템 둘} → X · 주의
    outer_fit: dict[str, dict]
    outer_layer: tuple[dict, ...]
    top_layer: tuple[dict, ...]            # 02 '상의 두 겹' (v1.3~)
    outer_top: tuple[dict, ...]            # 02 '아우터 × 상의' · '아우터 × 하의' (v1.6~)
    shoes: dict[str, dict]
    acc_rules: dict[str, dict]
    color_slots: dict[str, dict]
    color_rules: dict[str, dict]

    colors: dict[str, dict]                    # 색 → HEX · 그룹 · 밝기
    color_grade: dict[frozenset, str]          # {색 둘} → 추천 · 도전 · 보류 · 금지
    color_direction: dict[frozenset, dict | None]
    color_roles: dict[str, dict]
    layering_ok: frozenset                     # '근거 충분' 메인 → 겹치는 색 쌍

    pc_season: dict[str, dict[str, str]]       # 색 → 계절 → 판정
    pc_skin: dict[str, dict[str, str]]
    pc_rules: dict[str, str]

    meta: dict = field(default_factory=dict)

    # -------------------------------------------------- 자주 쓰는 조회

    def outer_top_grade(self, outer: str, partner: str) -> str | None:
        """아우터와 같이 입는 상의 · 하의의 등급 (02 '아우터 × 상의' · '아우터 × 하의').

        표에 없는 짝은 None — 그 짝은 지금까지처럼 따뜻함과 스타일 궁합만 보고 붙인다
        (T-55). 두 시트를 한 묶음으로 본다.
        """
        for row in self.outer_top:
            if row["outer"] == outer and row["partner"] == partner:
                return row["grade"]
        return None

    def pair_grade(self, color_a: str, color_b: str) -> str | None:
        """색 두 개의 짝 판정 (추천 · 도전 · 보류 · 금지). 판정이 없으면 None.

        같은 색끼리는 03 '최종 조합표'의 대각선이 '—'라서 None이다 — 한 벌에 같은 색을
        여러 칸에 쓰는 것은 R7(톤온톤)이 따로 판정한다.
        """
        if color_a == color_b:
            # 03 '최종 조합표'의 대각선은 '—' (판정 없음). R7이 따로 판정한다.
            return None
        return self.color_grade.get(frozenset({color_a, color_b}))

    def style_ok(self, styles_a, styles_b) -> str | None:
        """두 아이템의 스타일 중 하나라도 OK로 이어지면 OK (D-03).

        '—'(남성 × 여성)는 판정이 아니라 None이라 건너뛴다.
        """
        seen = []
        for a in styles_a:
            for b in styles_b:
                verdict = self.style_fit.get(a, {}).get(b)
                if verdict:
                    seen.append(verdict)
        if "OK" in seen:
            return "OK"
        if "주의" in seen:
            return "주의"
        return "X" if seen else None

    def styles_for_sex(self, styles, sex: str) -> tuple[str, ...]:
        """남성 사용자는 여성 스타일을, 여성 사용자는 남성 스타일을 빼고 따진다 (D-03)."""
        other = {"남성": "여성", "여성": "남성"}.get(sex)
        if other is None:
            return tuple(styles)
        return tuple(s for s in styles if self.style_group.get(s) != other)

    def excluded_together(self, names) -> str | None:
        """'같이 못 입는 조합' 판정. D-09로 무시하는 쌍은 None."""
        names = list(names)
        worst = None
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                key = frozenset({a, b})
                if key in config.IGNORED_EXCLUSION_PAIRS:
                    continue
                verdict = self.exclusions.get(key)
                if verdict == "X":
                    return "X"
                if verdict == "주의":
                    worst = "주의"
        return worst

    def band_for(self, temp: float) -> dict:
        """기온 → 구간 하나 (아침 최저로 고른다, T-03)."""
        for band in self.bands:
            if band["temp_min"] <= temp <= band["temp_max"]:
                return band
        return self.bands[0] if temp < self.bands[0]["temp_min"] else self.bands[-1]


def _read(name: str) -> dict:
    """data/build의 JSON 하나를 읽는다 (파일 이름에서 .json은 뺀다)."""
    return json.loads((BUILD / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load() -> Tables:
    """data/build를 읽어 Tables 하나로. 같은 파일이면 같은 결과."""
    raw_items = _read("01_items")
    raw_styles = _read("02_item_styles")["items"]
    bands = _read("01_temp_bands")["bands"]
    params = {k: v["value"] for k, v in _read("01_params")["params"].items()}
    messages_raw = _read("01_messages")

    items: dict[str, Item] = {}
    for item_id in raw_items["order"]:
        row = raw_items["items"][item_id]
        styles = raw_styles.get(item_id, {}).get("styles", [])
        item = Item(
            id=item_id,
            name=row["name"],
            slot=row["slot"],
            slot_code=config.SLOT_CODE[row["slot"]],
            temp_min=row["temp_min"],
            temp_max=row["temp_max"],
            clo=row["clo"],
            layer=row["layer"],
            basic=row["basic"] == "기본템",
            drop_when_wet=row["drop_when_wet"] == "Y",
            sex=row["sex"],
            styles=tuple(styles),
            main_colors=tuple(row["main_colors"]),
            sub_colors=tuple(row["sub_colors"]),
            search=row["search"] or row["name"],
            use=row.get("use", True),
            cool_delta=row["cool_delta"],
            thickness=row["thickness"],
            memo=row["memo"],
        )
        items[item.name] = item

    style_fit_raw = _read("02_style_fit")
    style_group = {s["name"]: s["group"] for s in style_fit_raw["style_list"]}

    exclusions = {}
    for row in _read("02_exclusions")["pairs"]:
        exclusions[frozenset({row["item_a"], row["item_b"]})] = row["verdict"]

    color_pairs = _read("03_color_pairs")
    color_grade = {}
    for row in color_pairs["pairs"]:
        color_grade[frozenset({row["color_a"], row["color_b"]})] = row["grade"]

    conditions = _read("03_conditions")["rows"]
    color_direction: dict[frozenset, dict | None] = {}
    for row in conditions:
        if row["kind"] not in config.USED_COLOR_CONDITION_KINDS:
            continue
        key = frozenset({row["color_a"], row["color_b"]})
        if row.get("side"):
            color_direction[key] = row["side"]
    # T-14: 문장에서 못 읽은 2줄은 config의 결정으로 채운다 (None = 방향 강제 없음)
    for key, side in config.COLOR_DIRECTION_OVERRIDE.items():
        color_direction[key] = side

    roles_raw = _read("03_roles")
    layering_ok = frozenset(
        frozenset({e["main"], e["over"]})
        for e in roles_raw["layering"]
        if e["status"] == "근거 충분" and e["over"] and e["main"]
    )

    color_slots_raw = _read("02_color_slots")

    return Tables(
        items=items,
        items_by_id={i.id: i for i in items.values()},
        bands=tuple(bands),
        params=params,
        messages={m["code"]: m for m in messages_raw["messages"]},
        very_cold_gap_clo=messages_raw["very_cold_gap_clo"],
        message_join=messages_raw["join"],
        style_fit=style_fit_raw["matrix"],
        styles=tuple(style_fit_raw["styles"]),
        style_group=style_group,
        pairs=_read("02_pairs")["pairs"],
        exclusions=exclusions,
        outer_fit=_read("02_outer_fit")["entries"],
        outer_layer=tuple(_read("02_outer_layer")["rows"]),
        top_layer=tuple(_read("02_top_layer")["rows"]),
        outer_top=tuple(_read("02_outer_top")["rows"]),
        shoes=_read("02_shoes")["entries"],
        acc_rules=_read("02_acc_rules")["entries"],
        color_slots={s["slot"]: s for s in color_slots_raw["slots"]},
        color_rules={r["code"]: r for r in color_slots_raw["rules"]},
        colors={c["name"]: c for c in _read("03_colors")["colors"]},
        color_grade=color_grade,
        color_direction=color_direction,
        color_roles={r["color"]: r for r in roles_raw["roles"]},
        layering_ok=layering_ok,
        pc_season=_read("04_season")["grid"],
        pc_skin=_read("04_skin")["grid"],
        pc_rules={r["code"]: r["text"] for r in _read("04_rules")["rules"]},
        meta=_read("_meta"),
    )
