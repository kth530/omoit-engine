"""data/build의 JSON을 읽고, 엔진이 쓰기 쉬운 색인을 만든다.

data/build는 엑셀 시트와 1:1이다 (D-17). 여기서 하는 일:
- 아이템을 이름으로 찾을 수 있게 색인
- 01 '아이템 속성' + 02 '아이템 스타일' + 05 '아이템 색'을 아이템 하나로 합치기 (T-125)
- 색 짝 · 조건 · 퍼스널컬러를 (색) · (색, 색) 키로 색인
- config의 결정(D-08 ~ D-11 · D-16 · T-xx)을 여기서 한 번 적용

네트워크 · 랜덤 · 현재 시각을 쓰지 않는다 (AGENTS.md 7번).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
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
    bundle: str | None = None  # OQ-20 · T-66: 같이 막아야 하는 비슷한 아이템 묶음
    separate_budget: bool = False  # T-86: 기존 후보를 밀어내지 않는 별도 가지 예산
    cool_search: str | None = None  # T-88: 원본에 적힌 아이템별 여름용 검색어
    cool_label: str | None = None
    recipe_only: bool = False  # T-93: 일반 대표 후보에서 제외하고 표의 완성 코디로만 생성
    base_tee: str | None = None
    base_tee_when: str | None = None
    base_tee_color: str | None = None
    keep_as_base_tee: bool = False
    hood_type: str | None = None  # T-98: 공란은 미분류이며 후드 없음 보장이 아니다.
    # T-128: 01 '세분화 원형'이 가리키는 원형의 아이템 ID (빈칸 = 원형이거나 안 나눔)
    split_parent: str | None = None
    # T-128: 가문 키 = 원형의 **이름**. `load()`가 위 ID를 풀어 가문 식구 모두에 채운다
    # (원형 자신에게도). 가문이 없으면 None이라 7단계에서 늘 0점이다
    family: str | None = None
    shoe_parent: str | None = None
    post_shoe_only: bool = False  # T-99: 일반 후보·카드 공급량에 참여하지 않는다.
    shoe_use: str | None = None
    shoe_height: str | None = None
    shoe_form: str | None = None
    shoe_material: str | None = None
    display_label: str | None = None  # T-100: 원본 이름/궁합 참조와 독립적인 사용자 표시
    alternative_card: str | None = None  # T-105: 일반 공급에서 제외하고 연결 카드의 대안에만 사용
    main_outer_card: str | None = None  # T-107: 카드 결정 뒤 대표에도 별도 아우터 후보를 공급
    main_top_card: str | None = None  # T-109: 연결 카드 결정 뒤 전용 상의 대표 보강
    main_top_min_temp: float | None = None
    alternative_diversity_slots: tuple[str, ...] = ()

    @property
    def display_name(self) -> str:
        """01 표시 이름을 우선하고 공란·이전 자료는 기존 표시로 돌려준다(T-100)."""
        return self.display_label or config.DISPLAY_NAME.get(self.name, self.name)

    @property
    def has_cool(self) -> bool:
        """린넨 · 쿨 버전이 있는 아이템인가 (01 '무신사 근거' 5% 이상 기준)."""
        return self.cool_delta is not None

    def search_text(self, color: str, *, cool: bool = False) -> str:
        """무신사 검색어 = 표준 색 필터 + 소재별/기본 검색어. 린넨 · 쿨이면 소재별 검색어 또는 '린넨' (T-10 · T-58 ⑬ · T-88 · T-113).

        화면 표시(display · color)는 원본 37색명을 유지하고, 검색 쿼리만 MUSINSA_COLOR_MAP으로
        매핑한다. 단 데님 아이템의 연청 · 중청 · 진청은 기존 검색어 표기를 유지한다.
        """
        if "데님" in self.name and color in config.DENIM_SEARCH_KEEP_COLORS:
            query_color = color
        else:
            query_color = config.MUSINSA_COLOR_MAP.get(
                color, config.SEARCH_COLOR_NAME.get(color, color))
        parts = [query_color]
        if cool and self.cool_search:
            return " ".join(parts + [self.cool_search])
        if cool:
            parts.append(config.COOL_SEARCH_PREFIX)
        # T-100: 표에 표시 이름이 있으면 검색어도 표 값을 쓰고 표시명으로 대체하지 않는다.
        parts.append(self.search if self.display_label else config.DISPLAY_NAME.get(self.name, self.search))
        return " ".join(parts)

    def display_for(self, *, cool: bool = False) -> str:
        """원본 아이템 이름을 유지하면서 실제 고를 소재 버전을 표시한다 (T-88)."""
        if cool:
            return f"{self.display_name} ({self.cool_label or config.COOL_DISPLAY_LABEL})"
        return self.display_name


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

    color_grade_by_context: dict[tuple[str, str], dict[frozenset, str]] = field(default_factory=dict)
    # T-66: 카드에 쓰는 스타일 묶음 (02 '스타일 묶음' · '묶음 궁합')
    card_styles: tuple[str, ...] = ()          # 묶음 7개 (표 순서)
    group_of: dict[str, str] = field(default_factory=dict)      # 스타일 13 → 묶음
    group_sex: dict[str, str] = field(default_factory=dict)     # 묶음 → 공용 · 남 · 여
    group_fit: dict[str, dict[str, str | None]] = field(default_factory=dict)
    # T-89: 02 '스타일 묶음'의 성별별 기본 후보 순서. 이전 자료는 빈 목록이다.
    default_card_candidates: dict[str, tuple[str, ...]] = field(default_factory=dict)

    bottom_shoes: tuple[dict, ...] = ()  # T-92: 미기재·핏 조건 행은 기존 판정 유지
    additional_outfits: tuple[dict, ...] = ()  # T-93: 표가 지정한 완성 코디
    shoe_refinements: tuple[dict, ...] = ()  # T-99: 기준 신발＋카드의 선택 후 세분화 순서
    shoe_choices: tuple[dict, ...] = ()  # T-108: 최종 신발 복수 후보, 표 순서가 동점 순서
    shoe_preferences: tuple[dict, ...] = ()  # T-108: 카드/조건 칸/아이템·묶음 선호
    meta: dict = field(default_factory=dict)

    # -------------------------------------------------- 자주 쓰는 조회

    def bottom_shoe_rows(self, bottom: str, shoes: str) -> tuple[dict, ...]:
        """이름/묶음으로 적용 가능한 하의 × 신발 행을 돌려준다(T-92)."""
        return tuple(row for row in self.bottom_shoes
                     if row["bottom"] in self.bundle_names(bottom)
                     and row["shoes"] in self.bundle_names(shoes)
                     and not row.get("fit_condition") and row.get("grade"))

    def outer_top_grade(self, outer: str, partner: str) -> str | None:
        """아우터와 같이 입는 상의 · 하의의 등급 (02 '아우터 × 상의' · '아우터 × 하의').

        표에 없는 짝은 None — 그 짝은 지금까지처럼 따뜻함과 스타일 궁합만 보고 붙인다
        (T-55). 두 시트를 한 묶음으로 본다.
        """
        # OQ-20 · T-66: 아이템 이름으로 못 찾으면 묶음 이름으로도 찾는다
        outers = self.bundle_names(outer)
        partners = self.bundle_names(partner)
        worst = None
        for row in self.outer_top:
            if row["outer"] in outers and row["partner"] in partners:
                if row["grade"] == "빼기":
                    return "빼기"
                worst = worst or row["grade"]
        return worst

    def bundle_names(self, name: str) -> tuple[str, ...]:
        """그 아이템 이름 + 묶음 이름 (OQ-20 · T-66).

        표는 아이템 이름으로 짝을 적는데, 기모 · 비슷한 아이템은 01에서 다른 아이템이라
        원래 옷에 걸어 둔 '빼기'를 그대로 통과했다 (후드 집업 → 기모 후드 집업,
        부츠 → 롱부츠). 01 '묶음' 칸이 있으면 그 이름으로도 표를 찾는다.
        """
        item = self.items.get(name)
        bundle = getattr(item, "bundle", None) if item else None
        # T-99: 새 신발은 원형 이름뿐 아니라 원형의 기존 금지 묶음도 빠짐없이 상속한다.
        if item and item.post_shoe_only and item.shoe_parent in self.items:
            parent = self.items[item.shoe_parent]
            return tuple(dict.fromkeys(n for n in (name, parent.name, parent.bundle, bundle) if n))
        return (name, bundle) if bundle else (name,)

    def cards_for_sex(self, sex: str) -> tuple[str, ...]:
        """그 성별이 쓸 수 있는 카드 묶음 (T-66)."""
        return tuple(g for g in self.card_styles
                     if self.group_sex.get(g, "공용") in ("공용", sex))

    def card_of(self, style: str) -> str:
        """스타일 13개 중 하나 → 카드 묶음 이름 (지도에 없으면 그대로)."""
        return self.group_of.get(style, style)

    def cards_of_item(self, item: "Item") -> set[str]:
        """그 아이템이 속한 카드 묶음들 (T-66)."""
        return {self.card_of(s) for s in item.styles}

    def card_fit(self, a: str, b: str) -> str | None:
        """카드 묶음끼리의 궁합 ('묶음 궁합' 7 × 7). 표에 없으면 None."""
        return (self.group_fit.get(a, {}) or {}).get(b)

    def pair_grade(self, color_a: str, color_b: str, *,
                   sex: str | None = None, season: str | None = None) -> str | None:
        """색 두 개의 짝 판정 (추천 · 도전 · 보류 · 금지). 판정이 없으면 None.

        T-113: sex · season 문맥이 넘어오고 03 by_context에 해당 문맥이 있으면
        문맥 판정을 우선 조회하고, 없으면 기본 판정(color_grade)을 돌려준다.
        """
        if color_a == color_b:
            # 03 '최종 조합표'의 대각선은 '—' (판정 없음). R7이 따로 판정한다.
            return None
        pair_key = frozenset({color_a, color_b})
        if sex and season:
            ctx = self.color_grade_by_context.get((sex, season))
            if ctx is not None and pair_key in ctx:
                return ctx[pair_key]
        return self.color_grade.get(pair_key)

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
                # OQ-20 · T-66: 아이템 이름 + 묶음 이름으로 찾는다
                for x in self.bundle_names(a):
                    for y in self.bundle_names(b):
                        key = frozenset({x, y})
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
    # T-125: 주력 · 보조 색은 05_item_colors(01에서 갈라낸 파일)에 있다. ID로 붙인다
    raw_colors = _read("05_item_colors")["items"]
    raw_styles = _read("02_item_styles")["items"]
    bands = _read("01_temp_bands")["bands"]
    params = {k: v["value"] for k, v in _read("01_params")["params"].items()}
    messages_raw = _read("01_messages")

    items: dict[str, Item] = {}
    for item_id in raw_items["order"]:
        row = raw_items["items"][item_id]
        colors = raw_colors.get(item_id, {})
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
            main_colors=tuple(colors.get("main_colors", ())),
            sub_colors=tuple(colors.get("sub_colors", ())),
            search=row["search"] or row["name"],
            use=row.get("use", True),
            cool_delta=row["cool_delta"],
            thickness=row["thickness"],
            memo=row["memo"],
            bundle=row.get("bundle") or None,
            separate_budget=row.get("separate_budget", False),
            cool_search=row.get("cool_search") or None,
            cool_label=row.get("cool_label") or None,
            recipe_only=row.get("recipe_only", False),
            base_tee=row.get("base_tee") or None,
            base_tee_when=row.get("base_tee_when") or None,
            base_tee_color=row.get("base_tee_color") or None,
            keep_as_base_tee=row.get("keep_as_base_tee", False),
            hood_type=row.get("hood_type") or None,
            split_parent=row.get("split_parent") or None,
            shoe_parent=row.get("shoe_parent") or None,
            post_shoe_only=row.get("post_shoe_only", False),
            shoe_use=row.get("shoe_use") or None,
            shoe_height=row.get("shoe_height") or None,
            shoe_form=row.get("shoe_form") or None,
            shoe_material=row.get("shoe_material") or None,
            display_label=row.get("display_label") or None,
            alternative_card=row.get("alternative_card") or None,
            main_outer_card=row.get("main_outer_card") or None,
            main_top_card=row.get("main_top_card") or None,
            main_top_min_temp=row.get("main_top_min_temp"),
            alternative_diversity_slots=tuple(config.SLOT_CODE[s] for s in
                                             row.get("alternative_diversity_slots", ())),
        )
        items[item.name] = item

    # T-128: '세분화 원형'의 아이템 ID를 **원형의 이름**으로 풀어 가문 식구 모두에 채운다
    # (원형 자신에게도). 7단계가 이 값 하나만 보고 가문을 안다 — 표를 다시 뒤지지 않는다.
    by_id = {i.id: i for i in items.values()}
    for item in list(items.values()):
        if not item.split_parent:
            continue
        proto = by_id.get(item.split_parent)
        if proto is None:
            raise ValueError(
                f"01 '세분화 원형' {item.id}: 원형 {item.split_parent}이 표에 없다")
        if proto.split_parent:
            raise ValueError(
                f"01 '세분화 원형' {item.id}: 원형 {proto.id}도 세분화라 가문이 겹친다")
        items[item.name] = replace(item, family=proto.name)
        items[proto.name] = replace(items[proto.name], family=proto.name)

    style_fit_raw = _read("02_style_fit")
    groups_raw = _read("02_style_groups")            # T-66: 스타일 묶음 7개
    style_group = {s["name"]: s["group"] for s in style_fit_raw["style_list"]}

    exclusions = {}
    for row in _read("02_exclusions")["pairs"]:
        exclusions[frozenset({row["item_a"], row["item_b"]})] = row["verdict"]

    color_pairs = _read("03_color_pairs")
    color_grade = {}
    for row in color_pairs["pairs"]:
        color_grade[frozenset({row["color_a"], row["color_b"]})] = row["grade"]

    color_grade_by_context: dict[tuple[str, str], dict[frozenset, str]] = {}
    for ctx_key, ctx_map in color_pairs.get("by_context", {}).items():
        if "|" not in ctx_key:
            continue
        ctx_sex, ctx_season = ctx_key.split("|", 1)
        bucket: dict[frozenset, str] = {}
        for pair_str, grade in ctx_map.items():
            a, b = pair_str.split("|", 1)
            bucket[frozenset({a, b})] = grade
        color_grade_by_context[(ctx_sex, ctx_season)] = bucket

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
        card_styles=tuple(groups_raw["groups"]),
        group_of=groups_raw["group_of"],
        group_sex=groups_raw["group_sex"],
        group_fit=groups_raw["matrix"],
        default_card_candidates={sex: tuple(cards) for sex, cards in
                                 groups_raw.get("default_card_candidates", {}).items()},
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
        color_grade_by_context=color_grade_by_context,
        bottom_shoes=tuple(_read("02_bottom_shoes")["rows"])
        if (BUILD / "02_bottom_shoes.json").exists() else (),
        additional_outfits=tuple(_read("02_additional_outfits")["rows"])
        if (BUILD / "02_additional_outfits.json").exists() else (),
        shoe_refinements=tuple(_read("02_shoe_refinements")["rows"])
        if (BUILD / "02_shoe_refinements.json").exists() else (),
        shoe_choices=tuple(_read("02_shoe_choices")["candidates"])
        if (BUILD / "02_shoe_choices.json").exists() else (),
        shoe_preferences=tuple(_read("02_shoe_choices")["preferences"])
        if (BUILD / "02_shoe_choices.json").exists() else (),
        meta=_read("_meta"),
    )
