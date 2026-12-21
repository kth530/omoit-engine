"""5단계 — 색 입히기.

02 '색 배치'의 칸별 색 역할 + 한 벌 색 규칙 R1~R9, 03 '최종 판정' · '조건'(방향만),
04 퍼스널컬러 P1~P6을 쓴다.

순서 (P6: 색 짝이 먼저, 퍼스널컬러는 그다음):
1. 얼굴 가까운 칸(상의 · 아우터 · 목도리)에 퍼스널컬러 '피하기'를 뺀 색을 '추천' 먼저 놓는다
2. 나머지 칸은 상의 · 아우터 색과 색 짝이 맞는 색을 고른다 (P5)
3. 한 벌 전체로 R1~R8을 확인한다

칸별 허용 색 목록은 02 '색 배치'의 '색' 칸을 읽어 만든다. 코드에 색 이름을 적지 않는다
(AGENTS 3번) — 단, 엑셀과 다른 결정(T-07 신발 색 · T-13 아우터 색 넓히기 ·
T-15 R6 · T-16 레그웨어)은 config에 있다.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable
from dataclasses import replace
from functools import lru_cache, partial

from . import config
from .load import Item, Tables
from .outfit import Outfit, Piece

# 퍼스널컬러 판정
PC_RECOMMEND, PC_NEUTRAL, PC_AVOID = "추천", "무난", "피하기"

# 색 짝 판정 중 쓰는 것 (R1: 보류 · 금지는 안 씀)
USABLE_GRADES = ("추천", "도전")

_PairChecker = Callable[[str, str, str, str, str, str], bool]


def is_denim_blue(item_name: str | None, chosen: str | None) -> bool:
    """T-24: 데님 팬츠에 청색 계열(연청 · 진청)을 입힌 칸인가.

    데님 재킷은 대상이 아니다 (01 '무신사 근거'에서 진청 8.3% · 연청 4.2%).
    """
    if not item_name or chosen is None:
        return False
    return (item_name in config.DENIM_BUMP_ITEMS
            and chosen in config.DENIM_BLUE_COLORS)


def season_for_temp(temp_min: float | None) -> str:
    """아침 최저 기온 → 계절 문맥('겨울' · '봄·가을' · '여름') (T-113)."""
    if temp_min is None:
        return "봄·가을"
    if temp_min <= config.COLD_SEASON_MAX_TEMP:
        return "겨울"
    if temp_min >= config.WARM_SEASON_MIN_TEMP:
        return "여름"
    return "봄·가을"


def effective_grade(tables: Tables, color_a: str, item_a: str | None,
                    color_b: str, item_b: str | None, *,
                    sex: str = "공용", season: str | None = None) -> str | None:
    """색 짝 판정. 데님 팬츠 청색 계열 · 다크 무채색 톤온톤 승격 포함 (T-24 · T-113 · T-116).

    도전 → 추천 · 보류 → 도전 · 금지는 그대로. 03 색 짝 표는 색만 보고 판정해서
    '청바지는 청색'이라는 아이템 사정이 안 들어가 있다
    (01 '무신사 근거' 데님 팬츠: 진청 23.9% + 연청 14.6% = 38.5% > 검정 26.2%).

    짝이 반소매 · 긴소매 티셔츠면 올리지 않는다 — 03 '조건'의 흰색–연청 ·
    흰색–진청이 '흰티보다 셔츠로'라서, 티셔츠와의 쌍은 표 판정을 그대로 쓴다.
    """
    grade = tables.pair_grade(color_a, color_b, sex=sex, season=season)
    if grade is None or grade == "금지":
        return grade

    if frozenset({color_a, color_b}) in config.DARK_TONAL_RECOMMEND_PAIRS and grade in ("도전", "보류"):
        return "추천"

    bump_a = is_denim_blue(item_a, color_a)
    bump_b = is_denim_blue(item_b, color_b)
    if not (bump_a or bump_b):
        return grade
    partner = item_b if bump_a else item_a
    if partner in config.DENIM_BUMP_BLOCKED_PARTNERS:
        return grade

    ladder = config.GRADE_LADDER
    if grade not in ladder:
        return grade
    return ladder[min(ladder.index(grade) + 1, len(ladder) - 1)]

# 02 '색 배치'의 칸 이름 → 엔진 칸 코드
SLOT_ROW = {
    "아우터": "outer",
    "상의": "top",
    "이너 (아우터 · 셔츠 안)": "inner",
    "하의": "bottom",
    "신발": "shoes",
    "소품 (목도리 · 비니 · 볼캡)": "acc",
}

# 색 짝 · R6 색 수에서 빼는 칸 (T-15 · T-16)
COLOR_COUNT_EXEMPT = ("shoes", "legwear")


# --------------------------------------------------------- 칸별 허용 색 읽기

def _colors_in_text(tables: Tables, text: str) -> list[str]:
    """문구에서 색 이름을 적힌 순서대로 뽑는다.

    긴 이름부터 찾아 자리를 지운다 ('라이트그레이'를 '그레이'로 잘못 읽지 않게).
    """
    marks: list[tuple[int, str]] = []
    rest = text
    for name in sorted(tables.colors, key=len, reverse=True):
        start = 0
        while True:
            at = rest.find(name, start)
            if at < 0:
                break
            marks.append((at, name))
            rest = rest[:at] + ("\0" * len(name)) + rest[at + len(name):]
            start = at + len(name)
    return [name for _, name in sorted(marks)]


def slot_palettes(tables: Tables) -> dict[str, tuple[str, ...]]:
    """02 '색 배치'의 '색' 칸에서 칸별 허용 색을 읽는다. 적힌 순서를 지킨다."""
    main_colors = tuple(
        name for name, role in tables.color_roles.items()
        if "메인" in (role["role"] or ""))

    out: dict[str, tuple[str, ...]] = {}
    for row_name, slot in SLOT_ROW.items():
        row = tables.color_slots[row_name]
        found = _colors_in_text(tables, row["colors_text"] or "")
        if "메인 색 전부" in (row["colors_text"] or ""):
            found = list(dict.fromkeys(list(main_colors) + found))
        # 02 '색 배치' 하의의 '어두운 쪽 우선'은 쓰지 않는다 (T-23).
        # R9("주력 색 안에서" + 01 '안내' "이 색부터 추천")가 우선이고, 두 문구가
        # 데님에서 부딪친다 — 어두운 쪽 우선이면 연청 · 진청이 변형 상한 밖으로 밀린다.
        out[slot] = tuple(dict.fromkeys(found))

    # 신발은 D-08 · T-07이 엑셀 R8 문구보다 넓다
    out["shoes"] = tuple(config.SHOE_BASE_COLORS)
    # 원피스는 상의 칸과 같은 역할 (01 '칸 뜻': 원피스 = 상의 + 하의 한 번에)
    out["dress"] = out["top"]
    # 모자는 소품 줄에 같이 적혀 있다
    out["hat"] = out["acc"]
    # 레그웨어는 표에 줄이 없다 → 신발처럼 (T-16)
    out["legwear"] = tuple(config.SHOE_BASE_COLORS)
    return out


def _is_shoe_item(item: Item) -> bool:
    """원형·자식 구분 없이 신발 아이템 여부 (T-122)."""
    return item.slot == "신발"


def _merged_item_overrides(item: Item) -> dict[str, tuple[str, ...]]:
    """T-122: #189 세분화 자식 신발(shoe_parent)이 원형 ITEM_COLOR_OVERRIDES를 보유 색 범위 내에서 상속한다."""
    parent_ovr = config.ITEM_COLOR_OVERRIDES.get(item.shoe_parent, {}) if item.shoe_parent else {}
    own_ovr = config.ITEM_COLOR_OVERRIDES.get(item.name, {})
    if not parent_ovr:
        return own_ovr
    owned = set(item.main_colors) | set(item.sub_colors)
    merged: dict[str, tuple[str, ...]] = {}
    for key in ("exclude_base", "demote_base", "extra_base", "prefer_accent",
                "exclude_accent", "exclude_tone", "extra_tone_colors"):
        p_vals = list(parent_ovr.get(key, ()))
        if key in ("extra_base", "extra_tone_colors"):
            p_vals = [c for c in p_vals if c in owned]
        o_vals = list(own_ovr.get(key, ()))
        vals = tuple(dict.fromkeys(p_vals + o_vals))
        if vals:
            merged[key] = vals
    return merged


def item_base_colors(item: Item) -> tuple[str, ...]:
    """T-120 · T-121 · T-122: 05_item_colors.json 주력 색 + 상속 보정표 기반 순수 기본 허용 색."""
    ovr = _merged_item_overrides(item)
    exclude = set(ovr.get("exclude_base", ())) | set(config.ACCENT_COLORS)
    demote = set(ovr.get("demote_base", ()))
    combined = list(dict.fromkeys(list(item.main_colors) + list(ovr.get("extra_base", ()))))
    kept = [c for c in combined if c not in exclude]
    if demote:
        kept = [c for c in kept if c not in demote] + [c for c in kept if c in demote]
    return tuple(dict.fromkeys(kept))


def item_accent_colors(item: Item) -> tuple[str, ...]:
    """T-120 · T-121 · T-122: 05_item_colors.json 주력·보조 색 중 강조색만 추린 Track A 포인트 허용 색."""
    ovr = _merged_item_overrides(item)
    prefer = list(ovr.get("prefer_accent", ()))
    exclude = set(ovr.get("exclude_accent", ()))
    if _is_shoe_item(item):
        exclude |= config.SHOE_EXCLUDED_COLORS
    combined = list(dict.fromkeys(list(item.main_colors) + list(item.sub_colors)))
    accents = [c for c in combined if c in config.ACCENT_COLORS and c not in exclude]
    if prefer:
        accents = [c for c in prefer if c in accents] + [c for c in accents if c not in prefer]
    return tuple(accents)


def item_tone_colors(item: Item) -> tuple[str, ...]:
    """T-120 · T-121 · T-122: Track B(준포인트 톤온톤)·신발 겨울 준포인트·목도리 매칭용 05_item_colors.json 기반 허용 색."""
    ovr = _merged_item_overrides(item)
    exclude = set(ovr.get("exclude_base", ())) | set(ovr.get("exclude_tone", ()))
    if _is_shoe_item(item):
        exclude |= config.SHOE_EXCLUDED_COLORS
    extra = list(ovr.get("extra_tone_colors", ()))
    combined = list(dict.fromkeys(list(item.main_colors) + list(item.sub_colors) + extra))
    return tuple(c for c in combined if c not in exclude)


def bottom_shoe_same_color_conflict(bottom_color: str | None, shoe_color: str | None) -> bool:
    """T-122 규칙 5: '검정'을 제외하고 하의와 신발이 완전히 같은 색이면 금지 (같은 계열 다른 톤은 허용)."""
    return (
        bottom_color is not None
        and shoe_color is not None
        and bottom_color == shoe_color
        and bottom_color != config.BLACK_COLOR
    )


def _dark_green_shoe_allowed(*, temp_min: float | None = None,
                             request_season: str | None = None) -> bool:
    """T-122 규칙 4: 다크그린 신발은 포인트 ON에서도 가을·겨울만 허용 (봄 14℃·여름 차단)."""
    if request_season is not None:
        return (
            request_season in config.SHOE_DARK_GREEN_ALLOWED_SEASONS
            and (temp_min is None or temp_min < config.WARM_SEASON_MIN_TEMP)
        )
    return temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP


def allowed_colors(tables: Tables, palettes, piece: Piece) -> tuple[str, ...]:
    """R9: 05_item_colors.json 기반 `item_base_colors` ∩ 칸 허용 색. 너무 좁으면 주력 색 전체 (T-13 · T-120).

    고르는 순서는 **주력 색 순서**다 (T-23 · R9 · 01 '안내': 주력 색은 많이 팔리는
    색부터 = '이 색부터 추천'). 02 '색 배치' 하의의 '어두운 쪽 우선'은 쓰지 않는다.
    """
    palette = palettes.get(piece.slot, ())
    main = piece.item.main_colors
    narrowed = tuple(c for c in main if c in palette)
    if len(narrowed) <= config.SLOT_COLOR_MIN_CHOICES:
        return main
    base = item_base_colors(piece.item)
    if base:
        if piece.slot == "shoes":
            return base
        pooled = tuple(c for c in base if not palette or c in palette)
        if pooled:
            return pooled
        return base
    return narrowed


# ------------------------------------------------------------- 퍼스널컬러

def pc_grade(tables: Tables, color: str, *, skin: str, personal_color: str) -> str:
    """P1 · P2: ENABLE_PERSONAL_COLOR가 꺼져 있으면 모두 '무난'(T-113), 켜져 있으면 4계절/피부 표."""
    if not config.ENABLE_PERSONAL_COLOR:
        return PC_NEUTRAL
    if personal_color and personal_color != "모름":
        return tables.pc_season.get(color, {}).get(personal_color, PC_NEUTRAL)
    return tables.pc_skin.get(color, {}).get(skin, PC_NEUTRAL)


def pc_strong_slots(outfit: Outfit) -> set[str]:
    """퍼스널컬러를 강하게 적용하는 칸 (P3 · P4 · D-16 · T-06).

    상의(또는 원피스) · 목도리는 늘, 아우터는 그 코디에 아우터가 있을 때.
    """
    slots = {"top", "dress"}
    if outfit.has_outer:
        slots.add("outer")
    if any(p.item.name in config.PC_STRONG_ACC_ITEMS for p in outfit.by_slot("acc")):
        slots.add("acc")
    return slots


def _pc_order(tables: Tables, color: str, *, skin: str, personal_color: str) -> int:
    """P3: '추천' 먼저, '무난' 다음, '피하기' 마지막.

    같은 판정 안에서는 주력 색 순서를 그대로 둔다 (R9 · 01 '안내': 주력 색은
    많이 팔리는 색부터라서 '이 색부터 추천'이다). 이름순으로 다시 세우면
    늘 검정이 1순위가 되어 표의 뜻이 사라진다.
    """
    grade = pc_grade(tables, color, skin=skin, personal_color=personal_color)
    return {PC_RECOMMEND: 0, PC_NEUTRAL: 1, PC_AVOID: 2}[grade]


# ------------------------------------------------------------ 한 벌 색 규칙

def direction_ok(tables: Tables, color_a: str, slot_a: str,
                 color_b: str, slot_b: str) -> bool:
    """R3: 조건 시트의 '방향'. 방향이 없으면(또는 T-14로 지우면) 늘 통과."""
    side = tables.color_direction.get(frozenset({color_a, color_b}))
    if not side:
        return True
    upper = {"top", "outer", "dress", "inner", "acc", "hat"}
    pairs = {(color_a, slot_a), (color_b, slot_b)}
    for color, slot in pairs:
        if color == side["top"] and slot not in upper:
            return False
        if color == side["bottom"] and slot in upper:
            return False
    return True


def _is_point(tables: Tables, color: str) -> bool:
    """R4: 포인트 색 = 03 '색 목록'의 그룹이 '강조색'."""
    return tables.colors.get(color, {}).get("group") == "강조색"


def _is_neutral(tables: Tables, color: str) -> bool:
    """R7: 무채색 = 03 '색 목록'의 그룹이 '무채색'."""
    return tables.colors.get(color, {}).get("group") == "무채색"


def _sky_only_inner(tables: Tables, slot: str, color: str) -> bool:
    """R5: 하늘은 이너 · 셔츠 상의로만. 아우터 · 하의는 X."""
    role = tables.color_roles.get(color, {}).get("role") or ""
    if "레이어드" not in role:
        return True
    return slot in ("inner", "top")


def _is_hidden_inner(outfit: Outfit | None, slot: str, color: str, *,
                     piece_role: str = "", temp_min: float | None = None) -> bool:
    """안쪽 흰 옷 계절 분기 (T-65 · T-114).

    INNER_EXEMPT_COLORS(흰색 · 아이보리 · 오트밀)는 추운 계절(temp_min <= 9)에
    top2 안에 받쳐 입는 속 상의(또는 inner 슬롯)일 때만 숨겨진 이너로 보아 색 수 ·
    색 짝 검사에서 제외하고, 그 외 계절(temp_min >= 10)에는 보이는 피스로 판정한다.
    (temp_min이 생략된 레거시 단위 테스트는 T-65/T-15 기준 숨김 예외로 유지.)
    """
    if color not in config.INNER_EXEMPT_COLORS:
        return False
    if slot == "inner":
        return temp_min is None or temp_min <= config.HIDDEN_INNER_MAX_TEMP
    if slot == "top" and outfit is not None:
        has_top2 = any(p.slot == "top" and p.role == "top2" for p in outfit.pieces)
        if has_top2 and piece_role != "top2":
            return temp_min is None or temp_min <= config.HIDDEN_INNER_MAX_TEMP
    return False


def _color_metrics(tables: Tables, color: str) -> tuple[float, float, float] | None:
    """tables.colors의 OKLCH 좌표 (L_norm, C, H)를 꺼낸다."""
    oklch = tables.colors.get(color, {}).get("oklch")
    if not isinstance(oklch, dict):
        return None
    L_norm = oklch.get("L_norm")
    C = oklch.get("C")
    H = oklch.get("H")
    if L_norm is None or C is None or H is None:
        return None
    return float(L_norm), float(C), float(H)


def _hue_diff(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return min(d, 360.0 - d)


def hue_axis_of(color: str) -> str | None:
    """색 이름의 5개 색상 축('red_wine' · 'warm_earth' · 'green' · 'blue' · 'pink_purple') (T-117)."""
    return config.COLOR_TO_HUE_AXIS.get(color)


def harmony_colors_for(color: str) -> tuple[str, ...]:
    """축 잠금 시 뒤따르는 포인트2 호응 허용 색 목록 (T-117)."""
    axis = hue_axis_of(color)
    if axis is None:
        return ()
    return config.AXIS_HARMONY_COLORS.get(axis, ())


def _oklab_coords(tables: Tables, color: str) -> tuple[float, float, float] | None:
    """tables.colors의 OKLCH 좌표에서 OKLab (L, a, b)를 계산한다 (T-116)."""
    oklch = tables.colors.get(color, {}).get("oklch")
    if not isinstance(oklch, dict):
        return None
    L = oklch.get("L")
    C = oklch.get("C")
    H = oklch.get("H")
    if L is None or C is None or H is None:
        return None
    rad = math.radians(float(H))
    return float(L), float(C) * math.cos(rad), float(C) * math.sin(rad)


def oklab_distance(tables: Tables, color_a: str, color_b: str) -> float | None:
    """두 색의 OKLab 유클리드 거리 (T-116 신발 4대 법칙용)."""
    if color_a == color_b:
        return 0.0
    ca = _oklab_coords(tables, color_a)
    cb = _oklab_coords(tables, color_b)
    if ca is None or cb is None:
        return None
    return math.sqrt((ca[0] - cb[0]) ** 2 + (ca[1] - cb[1]) ** 2 + (ca[2] - cb[2]) ** 2)


def shoe_rule(tables: Tables, shoe_color: str, *,
              bottom_color: str | None = None,
              upper_colors: tuple[str, ...] = (),
              shoe_name: str | None = None) -> str | None:
    """신발 4대 배색 법칙 판별: bottom_ext · sandwich · dark_anchor · light_breaker (T-116)."""
    if bottom_color:
        if shoe_color == bottom_color:
            return "bottom_ext"
        dist_b = oklab_distance(tables, shoe_color, bottom_color)
        if dist_b is not None and dist_b <= config.SHOE_OKLAB_MATCH_DIST:
            return "bottom_ext"

    for uc in upper_colors:
        if shoe_color == uc:
            return "sandwich"
        dist_u = oklab_distance(tables, shoe_color, uc)
        if dist_u is not None and dist_u <= config.SHOE_OKLAB_MATCH_DIST:
            return "sandwich"

    core_cols = ([bottom_color] if bottom_color else []) + [c for c in upper_colors if c]
    core_labs = [_oklab_coords(tables, c) for c in core_cols]
    both_dark = (
        bool(core_labs)
        and all(lab is not None and lab[0] < config.SHOE_BOTH_DARK_L_MAX for lab in core_labs)
    )
    if both_dark:
        is_sneaker = (shoe_name is None
                      or shoe_name in config.SHOE_SNEAKER_ITEMS
                      or "스니커즈" in shoe_name
                      or "러닝화" in shoe_name)
        if is_sneaker and shoe_color in config.SHOE_LIGHT_BREAKER_COLORS:
            return "light_breaker"
        return None

    if shoe_color in config.SHOE_DARK_ANCHOR_COLORS:
        return "dark_anchor"
    return None


def _is_floating_bright_shoe(tables: Tables, shoe_color: str, rule: str | None) -> bool:
    """4대 법칙에 속하지 않는 붕 뜨는 밝은 신발 여부 (T-116)."""
    if rule is not None:
        return False
    if tables.colors.get(shoe_color, {}).get("lightness") == "밝음":
        return True
    lab = _oklab_coords(tables, shoe_color)
    return lab is not None and lab[0] >= 0.78


def _extract_upper_bottom(outfit: Outfit, colors: tuple[str | None, ...]) -> tuple[tuple[str, ...], str | None]:
    """착장에서 겉 상의·겉 아우터 색 목록과 하의 색을 꺼낸다 (T-116)."""
    outer_col: str | None = None
    top_col: str | None = None
    bottom_col: str | None = None
    for i, piece in enumerate(outfit.pieces):
        c = colors[i] if i < len(colors) else None
        if c is None:
            continue
        if piece.slot == "outer":
            if outer_col is None or piece.role != "outer2":
                outer_col = c
        elif piece.slot in ("top", "dress"):
            if top_col is None or piece.role == "top2":
                top_col = c
        elif piece.slot == "bottom":
            bottom_col = c
    uppers = tuple(dict.fromkeys(c for c in (outer_col, top_col) if c))
    return uppers, bottom_col


def _shoe_rule_of_outfit(tables: Tables, outfit: Outfit,
                         colors: tuple[str | None, ...]) -> tuple[str | None, bool]:
    """완성 착장의 신발에 대해 (4대 법칙 이름, 붕 뜨는 밝은 신발 여부)를 반환한다."""
    uppers, bottom_col = _extract_upper_bottom(outfit, colors)
    for i, piece in enumerate(outfit.pieces):
        if piece.slot != "shoes":
            continue
        sc = colors[i] if i < len(colors) else None
        if sc is None:
            continue
        if _is_point(tables, sc):
            return "point", False
        rule = shoe_rule(tables, sc, bottom_color=bottom_col,
                         upper_colors=uppers, shoe_name=piece.item.name)
        return rule, _is_floating_bright_shoe(tables, sc, rule)
    return None, False


def _base_axis_rank(tables: Tables, outfit: Outfit, colors: tuple[str | None, ...]) -> int:
    """기본 룩 양대 대비 축 우선순위 (0=고대비 dL_norm>=0.40 · 1=다크/무채 톤온톤 · 2=기타, T-116)."""
    uppers, bottom_col = _extract_upper_bottom(outfit, colors)
    if not uppers or not bottom_col:
        return 1
    b_m = _color_metrics(tables, bottom_col)
    if b_m is None:
        return 2
    for uc in uppers:
        u_m = _color_metrics(tables, uc)
        if u_m is not None and abs(u_m[0] - b_m[0]) >= 0.40:
            return 0
    for uc in uppers:
        if frozenset({uc, bottom_col}) in config.DARK_TONAL_RECOMMEND_PAIRS:
            return 1
        u_m = _color_metrics(tables, uc)
        if u_m is not None and uc != bottom_col and u_m[0] <= 0.60 and b_m[0] <= 0.60:
            if 0.08 <= abs(u_m[0] - b_m[0]) <= 0.35:
                return 1
    return 2


def _khaki_direction_penalty(outfit: Outfit, colors: tuple[str | None, ...]) -> int:
    """카키 + 네이비·연청 조합 시 카키가 상의/아우터 쪽이면 0, 하의 쪽이면 1 (T-116)."""
    upper_slots = {"outer", "top", "dress"}
    khaki_slots = {outfit.pieces[i].slot for i, c in enumerate(colors) if c == "카키"}
    partner_slots = {outfit.pieces[i].slot for i, c in enumerate(colors)
                     if c in ("네이비", "연청")}
    if not khaki_slots or not partner_slots:
        return 0
    if "bottom" in khaki_slots and (partner_slots & upper_slots):
        return 1
    return 0


def _gloves_ordered_colors(outfit: Outfit, chosen: list[str | None],
                           raw: list[str], is_warm: bool) -> list[str]:
    """T-120: 장갑은 노출 의류 가중 비중 최다 색을 상속하고, 풀 밖이면 차순위·톤 폴백."""
    weights: dict[str, float] = {}
    for p_idx, p_obj in enumerate(outfit.pieces):
        p_col = chosen[p_idx] if p_idx < len(chosen) else None
        if p_col is None:
            continue
        if p_obj.slot == "outer" and p_obj.role != "outer2":
            w_val = 3.0
        elif p_obj.slot in ("bottom", "dress"):
            w_val = 2.0
        elif (p_obj.slot == "outer" and p_obj.role == "outer2") or p_obj.slot == "top":
            w_val = 1.5
        elif (p_obj.slot in ("shoes", "hat")
              or (p_obj.slot == "acc" and p_obj.item.name == config.SCARF_NAME)):
            w_val = 1.0
        else:
            continue
        weights[p_col] = weights.get(p_col, 0.0) + w_val
    fallback = config.GLOVES_WARM_COLORS if is_warm else config.GLOVES_COOL_COLORS
    raw_idx = {c: idx for idx, c in enumerate(raw)}
    return sorted(
        raw,
        key=lambda c: (
            -weights.get(c, 0.0),
            0 if c in fallback else 1,
            fallback.index(c) if c in fallback else 99,
            raw_idx[c],
        ),
    )


def _white_inner_bonus(outfit: Outfit, colors: tuple[str | None, ...]) -> int:
    """아우터 안 이너/속 상의에 흰색이 들어간 코디를 우선한다 (웜·다크시크 예외 허용, T-116 · T-120)."""
    tops = [i for i, p in enumerate(outfit.pieces) if p.slot == "top"]
    has_top2 = any(outfit.pieces[i].role == "top2" for i in tops)
    inner_indices = [i for i, p in enumerate(outfit.pieces)
                     if p.slot == "inner" or (has_top2 and p.slot == "top" and p.role != "top2")]
    if outfit.has_outer and tops and not has_top2:
        inner_indices = tops
    if not inner_indices:
        return 0
    chosen_inner = [colors[i] for i in inner_indices if i < len(colors) and colors[i] is not None]
    if "흰색" in chosen_inner:
        return 0
    if outfit.has_outer and tops:
        outer1_idx = next((i for i, p in enumerate(outfit.pieces)
                           if p.slot == "outer" and p.role != "outer2"), None)
        bottom_idx = next((i for i, p in enumerate(outfit.pieces) if p.slot == "bottom"), None)
        outer_c = colors[outer1_idx] if outer1_idx is not None and outer1_idx < len(colors) else None
        bottom_c = colors[bottom_idx] if bottom_idx is not None and bottom_idx < len(colors) else None
        if outer_c in config.WARM_TONE_BASE_COLORS or bottom_c in config.WARM_TONE_BASE_COLORS:
            if any(c in ("아이보리", "오트밀", "크림") for c in chosen_inner):
                return 1
        if outer_c in ("검정", "차콜") and bottom_c in ("검정", "차콜"):
            if any(c in ("검정", "차콜") for c in chosen_inner):
                return 1
    return 2


def _color_count_ok(tables: Tables, counted: set[str]) -> bool:
    """R6 색 수 판정 (T-114): 기본 3색 이하, 조화 만족 시 최대 5색까지 허용.

    3색 초과(4~5색)는 ① 무채색 중심 + 유채색 1색 이하, 또는 ② 모든 유채색 쌍이
    톤온톤(dH <= 30)이나 톤인톤(dC <= 0.035, dL_norm <= 0.15) 조화를 이룰 때만 통과.
    """
    if len(counted) <= config.MAX_BASE_COLORS:
        return True
    if len(counted) > config.MAX_RELAXED_COLORS:
        return False
    chromatic = sorted(c for c in counted if not _is_neutral(tables, c))
    if len(chromatic) <= 1:
        return True
    for i, c1 in enumerate(chromatic):
        m1 = _color_metrics(tables, c1)
        if m1 is None:
            return False
        for c2 in chromatic[i + 1:]:
            m2 = _color_metrics(tables, c2)
            if m2 is None:
                return False
            tone_on_tone = _hue_diff(m1[2], m2[2]) <= config.TONE_ON_TONE_DH
            tone_in_tone = (abs(m1[1] - m2[1]) <= config.TONE_IN_TONE_DC
                            and abs(m1[0] - m2[0]) <= config.TONE_IN_TONE_DL)
            if not (tone_on_tone or tone_in_tone):
                return False
    return True


def _basic_families_ok(tables: Tables, core_basic_colors: set[str]) -> bool:
    """23색 베이스 유채 기본색 계열 제한 (T-115).

    핵심 의류(outer · top · dress · bottom) 내 유채 기본색 계열(브라운 · 그린 · 파랑 계열)은
    최대 1개 계열로 제한한다. 단, 파랑/데님 계열(네이비·연청·중청·진청·흑청) +
    밝은 브라운 계열(크림·베이지·카멜)의 클래식 2계열 대비만 예외로 허용한다.
    """
    families = {
        tables.colors[c].get("family")
        for c in core_basic_colors
        if tables.colors.get(c, {}).get("family")
    }
    if len(families) <= config.MAX_BASE_CHROMATIC_FAMILIES:
        return True
    if families == {"파랑 계열", "브라운 계열"}:
        blue_cols = {c for c in core_basic_colors
                     if tables.colors[c].get("family") == "파랑 계열"}
        brown_cols = {c for c in core_basic_colors
                      if tables.colors[c].get("family") == "브라운 계열"}
        return (blue_cols <= set(config.CLASSIC_PAIR_BLUE_COLORS)
                and brown_cols <= set(config.CLASSIC_PAIR_LIGHT_BROWN_COLORS))
    return False


def check_outfit_colors(tables: Tables, outfit: Outfit,
                        colors: tuple[str | None, ...], *,
                        point_index: int | None = None,
                        point_indices: tuple[int, ...] | None = None,
                        sex: str = "공용",
                        season: str | None = None,
                        temp_min: float | None = None,
                        styles: tuple[str, ...] = (),
                        slot_style: str | None = None,
                        request_season: str | None = None) -> tuple[list[str], int] | None:
    """R1 ~ R8 · T-115을 확인한다. 통과하면 (이유 목록, '도전' 쌍 수), 걸리면 None.

    `point_indices`(또는 `point_index`)로 의도된 14색 강조색 포인트 자리들이 넘어오면:
    - 2칸 동일 강조색 반복은 허용(단, 3칸 이상 및 서로 다른 강조색 중복은 금지).
    - 베이스–포인트 호환 게이트를 통과한 포인트 색 짝의 '도전'(및 무채색 고대비 '보류')은
      `challenge_count`에 감점 누적하지 않는다(단, '금지' 쌍은 엄격 차단, R5/R8 포인트 예외).
    - 베이스 색끼리의 '도전' · '금지' · 방향 조건 · 유채 기본색 계열 제한은 엄격히 유지한다.
    """
    reasons: list[str] = []
    challenge_pairs: set[frozenset] = set()
    pt_set = (set(point_indices) if point_indices is not None
              else ({point_index} if point_index is not None else set()))
    pt_color = next((colors[idx] for idx in sorted(pt_set)
                     if idx < len(colors) and colors[idx] is not None), None)

    active_worn = [
        (idx, p.slot, colors[idx], p.item.name, p.role)
        for idx, p in enumerate(outfit.pieces)
        if idx < len(colors) and colors[idx] is not None
        and not _is_hidden_inner(outfit, p.slot, colors[idx],
                                 piece_role=p.role, temp_min=temp_min)
    ]

    # R5: 베이스 칸의 하늘색 제한 (의도적 포인트 슬롯은 T-115로 허용)
    for idx, slot, chosen, _name, _role in active_worn:
        if idx not in pt_set and not _sky_only_inner(tables, slot, chosen):
            return None

    # R1 · R2 · R3 · R7 — 메인 칸 + 포인트 신발 포함 검사 (비포인트 신발/레그웨어는 제외)
    pair_checked = [
        row for row in active_worn
        if row[1] not in COLOR_COUNT_EXEMPT or row[0] in pt_set
    ]
    for i, (idx_a, slot_a, color_a, item_a, _) in enumerate(pair_checked):
        for idx_b, slot_b, color_b, item_b, _ in pair_checked[i + 1:]:
            is_point_pair = idx_a in pt_set or idx_b in pt_set
            if color_a == color_b:
                # T-115: 2칸 포인트의 동일 강조색 호응은 R7 예외로 허용
                if idx_a in pt_set and idx_b in pt_set and _is_point(tables, color_a):
                    continue
                upper, lower = ("top", "dress", "outer"), ("bottom",)
                if ((slot_a in upper and slot_b in lower)
                        or (slot_b in upper and slot_a in lower)):
                    if not _is_neutral(tables, color_a):
                        return None
                continue

            table_grade = tables.pair_grade(color_a, color_b, sex=sex, season=season)
            grade = effective_grade(tables, color_a, item_a, color_b, item_b,
                                    sex=sex, season=season)
            if grade is None or grade == "금지":
                return None

            if is_point_pair:
                pt_c = color_a if idx_a in pt_set else color_b
                pt_item = item_a if idx_a in pt_set else item_b
                pt_slot = slot_a if idx_a in pt_set else slot_b
                # T-115 · T-121 · T-122: 호환 게이트를 통과한 포인트 색 / 목도리 / 겨울 준포인트 신발의 '도전'·'보류'는 감점 미누적
                if (_is_point(tables, pt_c)
                        or pt_item == "목도리"
                        or (pt_slot == "shoes" and pt_c in config.SHOE_POINT_SEMI_COLORS)):
                    if grade != table_grade:
                        reasons.append(f"색 짝 {color_a}–{color_b}: 표 {table_grade} → "
                                       f"{grade} (데님 청색 계열이라 한 단계 올림, T-24)")
                    else:
                        reasons.append(f"색 짝 {color_a}–{color_b} '{grade}' (포인트 조화)")
                    continue
                if grade not in USABLE_GRADES:
                    return None
                if not config.POINT_SKIP_DIRECTION and not direction_ok(
                        tables, color_a, slot_a, color_b, slot_b):
                    return None
            else:
                if grade not in USABLE_GRADES:
                    return None
                if not direction_ok(tables, color_a, slot_a, color_b, slot_b):
                    return None
                if grade == "도전":
                    challenge_pairs.add(frozenset({color_a, color_b}))

            if grade != table_grade:
                if frozenset({color_a, color_b}) in config.DARK_TONAL_RECOMMEND_PAIRS:
                    reasons.append(f"색 짝 {color_a}–{color_b}: 표 {table_grade} → "
                                   f"{grade} (다크·무채색 톤온톤, T-116)")
                else:
                    reasons.append(f"색 짝 {color_a}–{color_b}: 표 {table_grade} → "
                                   f"{grade} (데님 청색 계열이라 한 단계 올림, T-24)")
            else:
                reasons.append(f"색 짝 {color_a}–{color_b} '{grade}'")

    # R4 · T-115: 강조색은 1종류만 허용, 최대 2칸(2칸 모두 포인트 슬롯일 때만 동일 강조색 호응)
    accent_hits = [
        (idx, color)
        for idx, slot, color, _name, _role in active_worn
        if (slot not in COLOR_COUNT_EXEMPT or idx in pt_set) and _is_point(tables, color)
    ]
    if len({c for _, c in accent_hits}) > 1:
        return None
    if len(accent_hits) > config.POINT_PER_OUTFIT:
        return None
    if len(accent_hits) == 2 and not ({idx for idx, _ in accent_hits} <= pt_set):
        return None

    # T-115: 베이스 핵심 의류(포인트 칸 제외) 유채 기본색 계열 제한 (1계열 + 파랑/밝은브라운 예외)
    core_basic = {
        color for idx, slot, color, _name, _role in active_worn
        if idx not in pt_set
        and slot in ("outer", "top", "dress", "bottom")
        and tables.colors.get(color, {}).get("group") == "기본색"
    }
    if not _basic_families_ok(tables, core_basic):
        return None

    # R6: 신발(비포인트) + 추운 계절 숨겨진 이너 + 포인트 색을 빼고 조화 조건 내 최대 5색
    counted = {
        color for idx, slot, color, _name, _role in active_worn
        if slot not in COLOR_COUNT_EXEMPT and idx not in pt_set
    }
    if not config.POINT_EXEMPT_FROM_COLOR_COUNT and pt_color is not None:
        counted.add(pt_color)
    if not _color_count_ok(tables, counted):
        return None

    # R8 + T-122 규칙 3·4·5: 신발 기본색·세룰리안블루·비스트릿 5강조색·겨울 4계열·다크그린·하의 동색 금지
    base_colors = {c for _idx, slot, c, _name, _role in active_worn if slot in ("bottom", "outer")}
    bottom_color = next((c for _idx, slot, c, _name, _role in active_worn if slot == "bottom"), None)
    style_known = bool(styles or slot_style)
    style_tags = _effective_style_tags(tables, styles=styles, slot_style=slot_style) if style_known else set()
    is_winter = temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP
    for i, piece in enumerate(outfit.pieces):
        if piece.slot != "shoes" or i >= len(colors) or colors[i] is None:
            continue
        sc = colors[i]
        if sc in config.SHOE_EXCLUDED_COLORS:
            return None
        if bottom_shoe_same_color_conflict(bottom_color, sc):
            return None
        if style_known and sc in config.STREET_ONLY_SHOE_COLORS and "스트릿" not in style_tags:
            return None
        if i in pt_set:
            if sc == "다크그린" and not _dark_green_shoe_allowed(
                temp_min=temp_min, request_season=request_season,
            ):
                return None
        else:
            if sc == "다크그린":
                return None
            if is_winter and sc not in config.WINTER_SHOE_BASE_COLORS:
                return None
            if sc not in config.SHOE_BASE_COLORS and sc not in base_colors:
                return None

    return reasons, len(challenge_pairs)


def _signature_positions(outfit: Outfit) -> dict[str, int]:
    """T-17 · T-43: 색 묶음에 쓸 칸별 조각 위치를 구한다."""
    by_slot: dict[str, int] = {}
    for i, piece in enumerate(outfit.pieces):
        if piece.slot not in config.COLOR_SIGNATURE_SLOTS:
            continue
        outer_top = (config.COLOR_SIGNATURE_USES_OUTER_TOP
                     and piece.slot == "top" and piece.role == "top2")
        if piece.slot in by_slot and not outer_top:
            continue
        by_slot[piece.slot] = i
    return by_slot


def signature(outfit: Outfit, colors: tuple[str | None, ...]) -> tuple:
    """T-17 색 묶음. 상의가 두 장이면 겉 상의 색으로 센다 (T-43)."""
    indices = _signature_positions(outfit)
    return tuple(colors[i] if i is not None and i < len(colors) else None
                 for i in map(indices.get, config.COLOR_SIGNATURE_SLOTS))


def same_color_hits(outfit: Outfit, colors: tuple[str | None, ...]) -> int:
    """같은 색이 겹친 정도 (T-52 · T-53). 작을수록 앞이다.

    0 = 겹치지 않음 · 1 = 아우터와 상의가 같은 색 · 2 = 아우터 · 상의 · 하의가 다 같은 색.
    상의를 두 겹 입었는데 **속 · 겉이 같은 색**이면 1점 더한다 (T-53).
    색 묶음(T-17)과 같은 자리를 같은 방식으로 본다 — 상의가 두 장이면 **겉 상의**이고
    (T-43), 원피스는 상의 자리로 본다.

    1차 검수에서 가장 많이 나온 지적이다 ("전체적으로 검정" · "스님 느낌" — 이슈 #29 ·
    #42 ~ #44 · #49 ~ #53). 빼는 것이 아니라 **순위를 낮춘다** — 한파처럼 쓸 수 있는 옷이
    적은 날에는 같은 색이라도 입어야 한다.
    """
    return _same_color_hits(outfit, colors, signature(outfit, colors))


def _same_color_hits(outfit: Outfit, colors: tuple[str | None, ...], signature_colors: tuple) -> int:
    """T-53: 이미 구한 색 묶음으로 겉옷과 상의 두 겹의 동색을 센다."""
    sig = dict(zip(config.COLOR_SIGNATURE_SLOTS, signature_colors))
    outer = sig.get("outer")
    top = sig.get("top") or sig.get("dress")
    bottom = sig.get("bottom")

    hits = 0
    if outer and top and outer == top:
        hits = 2 if bottom == outer else 1
    # T-53: 상의 두 겹은 속 · 겉이 같은 색이면 겹쳐 입은 것이 안 보인다 (상황 24 · 27)
    if config.SAME_COLOR_COUNTS_TOP_LAYERS:
        tops = [colors[i] for i, piece in enumerate(outfit.pieces)
                if piece.slot == "top" and i < len(colors) and colors[i]]
        if len(tops) >= 2 and len(set(tops)) == 1:
            hits += 1
    return hits


# --------------------------------------------------------------- 색 입히기

def inner_top_name(outfit: Outfit) -> str | None:
    """상의 두 겹의 **안쪽** 상의 이름 (두 겹이 아니면 None).

    T-65: R6(3색 이하)의 '이너 흰색은 색 수에서 뺀다'(T-15)를 안쪽 상의에도 쓴다 —
    깃 · 소매만 보이는 흰 티는 색 인상에 들어가지 않는다.
    """
    tops = [p for p in outfit.pieces if p.slot == "top"]
    if len(tops) < 2 or not any(p.role == "top2" for p in tops):
        return None
    inner = [p for p in tops if p.role != "top2"]
    return inner[0].item.name if inner else None


def _pair_allows(tables: Tables, slot: str, color: str, item_name: str,
                 other_slot: str, other_color: str, other_item: str, *,
                 sex: str, season: str | None) -> bool:
    """R1~R3 · R7: 두 조각의 색 짝과 방향만 검사한다."""
    if other_color == color:
        upper = ("top", "dress", "outer")
        if ((slot in upper and other_slot == "bottom")
                or (other_slot in upper and slot == "bottom")):
            return _is_neutral(tables, color)
        return True
    grade = effective_grade(tables, color, item_name, other_color, other_item,
                            sex=sex, season=season)
    return grade in USABLE_GRADES and direction_ok(tables, color, slot, other_color, other_slot)


def _pair_checker(tables: Tables, *, sex: str, season: str | None) -> _PairChecker:
    """같은 표·성별·계절에서 색 짝 가지치기 판정을 재사용하는 함수를 만든다."""
    @lru_cache(maxsize=config.COLOR_PAIR_CACHE_MAX_ENTRIES)
    def allows(slot: str, color: str, item_name: str,
               other_slot: str, other_color: str, other_item: str) -> bool:
        """조각의 방향과 아이템별 예외를 구분해 기존 판정을 돌려준다."""
        return _pair_allows(tables, slot, color, item_name, other_slot,
                            other_color, other_item, sex=sex, season=season)

    return allows


def _counts_for_color_pairs(outfit: Outfit | None, slot: str, color: str, *,
                            piece_role: str, temp_min: float | None) -> bool:
    """T-15 · T-16 · T-65 · T-114: 색 짝과 색 수에 포함할 조각인지 확인한다."""
    return slot not in COLOR_COUNT_EXEMPT and not _is_hidden_inner(
        outfit, slot, color, piece_role=piece_role, temp_min=temp_min)


def _base_shoe_color_allowed(color: str, is_winter: bool) -> bool:
    """T-122: 계절별 기본 신발 색을 확인한다."""
    return (color not in config.SHOE_EXCLUDED_COLORS and color != "다크그린"
            and (not is_winter or color in config.WINTER_SHOE_BASE_COLORS))


def _can_add(tables: Tables, slot: str, chosen_color: str, item_name: str,
             placed: list[tuple], *, outfit: Outfit | None = None,
             piece_role: str = "", sex: str = "공용",
             season: str | None = None, temp_min: float | None = None,
             visible: list[tuple[str, str, str]] | None = None,
             pair_allows: _PairChecker | None = None) -> bool:
    """색 하나를 더 놓아도 R1~R7이 아직 살아 있나 (가지치기용).

    잎에서만 검사하면 경우의 수가 너무 커진다 — 놓을 때마다 확인한다.
    마지막 검사는 check_outfit_colors가 다시 한 번 전체로 한다.
    """
    if not _sky_only_inner(tables, slot, chosen_color):
        return False
    # T-122 규칙 4·5: 비포인트 신발 세룰리안블루·다크그린·겨울 4계열 제한 및 바지==신발(!=검정) 동색 금지
    is_winter = temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP
    if slot == "shoes":
        if not _base_shoe_color_allowed(chosen_color, is_winter):
            return False
        for row in placed:
            if row[0] == "bottom" and bottom_shoe_same_color_conflict(row[1], chosen_color):
                return False
    elif slot == "bottom":
        for row in placed:
            if row[0] == "shoes" and bottom_shoe_same_color_conflict(chosen_color, row[1]):
                return False
    if not _counts_for_color_pairs(outfit, slot, chosen_color,
                                   piece_role=piece_role, temp_min=temp_min):
        return True

    if visible is None:
        visible = []
        for row in placed:
            s, c, n = row[0], row[1], row[2]
            r = row[3] if len(row) > 3 else ""
            if _counts_for_color_pairs(
                    outfit, s, c, piece_role=r, temp_min=temp_min):
                visible.append((s, c, n))

    # R4: 포인트 색은 한 칸만
    if _is_point(tables, chosen_color):
        if any(_is_point(tables, c) for _, c, _ in visible):
            return False

    # R6: 신발 · 추운 계절 숨겨진 이너를 뺀 색 수가 조화 조건 내 최대 5색 이하 (T-114)
    counted = {c for _s, c, _n in visible}
    counted.add(chosen_color)
    if not _color_count_ok(tables, counted):
        return False

    # T-115: 베이스 핵심 의류 유채 기본색 계열 제한 (1계열 + 파랑/밝은브라운 예외)
    if slot in ("outer", "top", "dress", "bottom"):
        core_basic = {
            c for s, c, _n in visible
            if s in ("outer", "top", "dress", "bottom")
            and tables.colors.get(c, {}).get("group") == "기본색"
        }
        if tables.colors.get(chosen_color, {}).get("group") == "기본색":
            core_basic.add(chosen_color)
        if not _basic_families_ok(tables, core_basic):
            return False

    # R1 · R2 · R3 · R7
    if pair_allows is None:
        pair_allows = partial(_pair_allows, tables, sex=sex, season=season)
    for s, c, n in visible:
        if not pair_allows(slot, chosen_color, item_name, s, c, n):
            return False
    return True


# ------------------------------------------------------------- 포인트 색 (T-38)

def point_colors(tables: Tables, piece: Piece) -> tuple[str, ...]:
    """그 조각에 포인트로 쓸 수 있는 색 (강조색 먼저, 그다음 기본색).

    포인트 칸에서만 **보조 색**까지 본다 (T-38) — 01 '안내'가 "보조 색은 포인트 ·
    레이어드용"이라고 적어 둔 대로다. 주력 색만 쓰면 포인트가 브라운 · 네이비뿐이다.
    """
    if piece.item.name not in config.POINT_ITEMS:
        return ()
    pool = list(piece.item.main_colors)
    if config.POINT_ALLOW_SUB_COLORS:
        pool += list(piece.item.sub_colors)
    groups = config.POINT_COLOR_GROUPS
    picked = [c for c in dict.fromkeys(pool)
              if tables.colors.get(c, {}).get("group") in groups]
    return tuple(sorted(picked, key=lambda c: groups.index(tables.colors[c]["group"])))


def _find_topmost_upper_index(outfit: Outfit) -> int | None:
    """코디에서 상체 최상단 레이어드 인덱스 (겉아우터 → 속아우터 → 단독/겉 상의 → 원피스, T-120)."""
    outer1 = next((i for i, p in enumerate(outfit.pieces)
                   if p.slot == "outer" and p.role != "outer2"), None)
    if outer1 is not None:
        return outer1
    outer2 = next((i for i, p in enumerate(outfit.pieces) if p.slot == "outer"), None)
    if outer2 is not None:
        return outer2
    top2 = next((i for i, p in enumerate(outfit.pieces)
                 if p.slot == "top" and p.role == "top2"), None)
    if top2 is not None:
        return top2
    top1 = next((i for i, p in enumerate(outfit.pieces) if p.slot == "top"), None)
    if top1 is not None:
        return top1
    return next((i for i, p in enumerate(outfit.pieces) if p.slot == "dress"), None)


def _find_point_slot_index(outfit: Outfit, slot_name: str) -> int | None:
    """포인트 슬롯 코드('hat' · 'scarf' · 'top' · 'bottom' · 'shoes' · 'outer') → pieces 인덱스 (T-115 · T-120)."""
    if slot_name == "outer":
        return _find_topmost_upper_index(outfit)
    if slot_name == "hat":
        return next((i for i, p in enumerate(outfit.pieces) if p.slot == "hat"), None)
    if slot_name == "scarf":
        return next((i for i, p in enumerate(outfit.pieces)
                     if p.slot == "acc" and p.item.name == "목도리"), None)
    if slot_name == "top":
        top2 = next((i for i, p in enumerate(outfit.pieces)
                     if p.slot == "top" and p.role == "top2"), None)
        if top2 is not None:
            return top2
        return next((i for i, p in enumerate(outfit.pieces) if p.slot == "top"), None)
    if slot_name == "bottom":
        return next((i for i, p in enumerate(outfit.pieces)
                     if p.slot == "bottom" and "레깅스" not in p.item.name), None)
    if slot_name == "shoes":
        return next((i for i, p in enumerate(outfit.pieces) if p.slot == "shoes"), None)
    return None


def _is_scarf_piece(piece: Piece) -> bool:
    """목도리 소품 조각 여부 (T-121)."""
    return piece.slot == "acc" and piece.item.name == "목도리"


def _scarf_allowed_colors(outfit: Outfit) -> tuple[str, ...]:
    """코디 최상단 상의 색 기준 허용 목도리 색 목록 (SCARF_ALLOWED_BY_UPPER_COLOR, T-121)."""
    topmost_idx = _find_topmost_upper_index(outfit)
    if topmost_idx is None or topmost_idx >= len(outfit.colors):
        return ()
    u_color = outfit.colors[topmost_idx]
    if u_color is None:
        return ()
    return config.SCARF_ALLOWED_BY_UPPER_COLOR.get(u_color, ())


def _effective_style_tags(tables: Tables, *, styles: tuple[str, ...] = (),
                          slot_style: str | None = None) -> set[str]:
    """카드 스타일명과 요청 스타일을 합쳐 스트릿·스포티 게이트 판정용 태그 집합을 만든다 (T-121)."""
    tags: set[str] = set()
    if slot_style:
        tags.add(slot_style)
        for part in slot_style.split(" · "):
            part = part.strip()
            if part:
                tags.add(part)
        return tags
    for s in styles:
        tags.add(s)
        card = tables.card_of(s)
        if card:
            tags.add(card)
            for part in card.split(" · "):
                part = part.strip()
                if part:
                    tags.add(part)
    return tags


def _accent_compatible(tables: Tables, outfit: Outfit, combo_indices: tuple[int, ...],
                       color: str, *, sex: str, season: str | None,
                       temp_min: float | None = None,
                       styles: tuple[str, ...] = (),
                       slot_style: str | None = None,
                       request_season: str | None = None,
                       is_track_b: bool = False) -> bool:
    """베이스–포인트 호환 게이트 (성별 · 겨울/스타일/신발 · 목도리 매칭표 · 동색 금지 · SSOT, T-115 · T-120 · T-121 · T-122)."""
    # 1. 성별 필터 (남성은 파스텔 제외)
    if sex == "남성" and color in config.MALE_POINT_EXCLUDED_COLORS:
        return False

    # 2. T-121 · T-122 겨울 · 스타일 · 신발 · 목도리/비니 게이트
    is_winter = temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP
    style_tags = _effective_style_tags(tables, styles=styles, slot_style=slot_style)
    is_street = "스트릿" in style_tags
    is_lime_ok = bool(style_tags & config.LIME_GREEN_ALLOWED_STYLES)
    if color in config.WINTER_EXCLUDED_PASTELS:
        if is_winter:
            return False
        if any(outfit.pieces[idx].item.name in config.SCARF_BEANIE_ITEMS for idx in combo_indices):
            return False
    has_shoe_target = any(outfit.pieces[idx].slot == "shoes" for idx in combo_indices)
    if color == "라임그린" and not has_shoe_target and not is_lime_ok:
        return False
    bottom_color = outfit.color_of_slot("bottom")
    shoe_color = outfit.color_of_slot("shoes")
    for idx in combo_indices:
        piece = outfit.pieces[idx]
        if piece.slot == "shoes":
            if color in config.SHOE_EXCLUDED_COLORS:
                return False
            if color in config.STREET_ONLY_SHOE_COLORS and not is_street:
                return False
            if color == "다크그린" and not _dark_green_shoe_allowed(
                temp_min=temp_min, request_season=request_season,
            ):
                return False
            if bottom_shoe_same_color_conflict(bottom_color, color):
                return False
        elif piece.slot == "bottom":
            if bottom_shoe_same_color_conflict(color, shoe_color):
                return False

    target_all_scarf = bool(combo_indices) and all(
        _is_scarf_piece(outfit.pieces[idx]) for idx in combo_indices
    )
    is_shoe_semi_point = (
        len(combo_indices) == 1
        and outfit.pieces[combo_indices[0]].slot == "shoes"
        and color in config.SHOE_POINT_SEMI_COLORS
    )

    # 3. 베이스 색 목록 (포인트 슬롯 · 비포인트 신발/레그웨어 제외)
    base_colors = [
        outfit.colors[i]
        for i, p in enumerate(outfit.pieces)
        if i not in combo_indices and i < len(outfit.colors) and outfit.colors[i] is not None
        and p.slot not in COLOR_COUNT_EXEMPT
    ]

    # 4. 베이스 톤 궁합 (Track B · 목도리 · 겨울/가을 준포인트 신발 3색은 제외, T-120 · T-121 · T-122)
    if not is_track_b and not target_all_scarf and not is_shoe_semi_point:
        warm_triggers = [c for c in base_colors if c in config.WARM_BASE_TRIGGER_COLORS]
        has_warm = bool(warm_triggers)
        has_cool = any(c in config.COOL_DENIM_TRIGGER_COLORS for c in base_colors)
        # T-120: 무채·데님·네이비 중심이거나 웜 베이스가 1칸뿐이면 블루 3색 허용
        blue_relaxed = (
            color in config.BLUE_POINT_ACCENTS
            and len(warm_triggers) <= 1
            and not any(c in config.SEMI_POINT_COLORS for c in warm_triggers)
        )
        if not blue_relaxed:
            if has_warm and has_cool:
                if color not in (set(config.WARM_POINT_ACCENTS) & set(config.COOL_DENIM_POINT_ACCENTS)):
                    return False
            elif has_warm:
                if color not in config.WARM_POINT_ACCENTS:
                    return False
            elif has_cool:
                if color not in config.COOL_DENIM_POINT_ACCENTS:
                    return False

    # 5. 기존 '금지' 쌍 차단
    for b_col in base_colors:
        if (tables.pair_grade(color, b_col, sex=sex, season=season) == "금지"
                or tables.pair_grade(color, b_col) == "금지"):
            return False

    # 6. 아이템 SSOT 허용 색 · 목도리 화이트리스트 · 하의 포인트 금지 색 차단
    scarf_allowed = set(_scarf_allowed_colors(outfit)) if any(
        _is_scarf_piece(outfit.pieces[idx]) for idx in combo_indices
    ) else set()
    for idx in combo_indices:
        piece = outfit.pieces[idx]
        if _is_scarf_piece(piece):
            cur_c = outfit.colors[idx] if idx < len(outfit.colors) else None
            if color not in item_tone_colors(piece.item) or color not in scarf_allowed:
                return False
            if cur_c is not None and color == cur_c:
                return False
        elif piece.slot == "shoes" and not is_track_b:
            shoe_point_cols = set(item_accent_colors(piece.item))
            if (is_winter or request_season == "가을") and color in config.SHOE_POINT_SEMI_COLORS:
                shoe_point_cols |= (set(item_tone_colors(piece.item)) & set(config.SHOE_POINT_SEMI_COLORS))
            if color not in shoe_point_cols:
                return False
        else:
            allowed_item_cols = (item_tone_colors(piece.item) if is_track_b
                                 else item_accent_colors(piece.item))
            if color not in allowed_item_cols:
                return False
        if piece.slot == "bottom" and color in config.BOTTOM_POINT_DISALLOWED_ACCENTS:
            return False

    return True


def _find_visible_top_index(outfit: Outfit, *, temp_min: float | None = None) -> int | None:
    """포인트 오버레이용 '보이는 겉 상의(top_visible)' 인덱스 (T-118).

    원피스는 제외하며, 아우터가 없거나 겉으로 보이는 상의(니트·가디건·맨투맨·후드·셔츠 등)만
    허용한다. 겨울(9℃ 이하) 아우터 속 숨긴 이너 티셔츠는 제외한다.
    """
    tops = [(i, p) for i, p in enumerate(outfit.pieces) if p.slot == "top"]
    if not tops:
        return None
    top2 = next(((i, p) for i, p in tops if p.role == "top2"), None)
    target_idx, target_piece = top2 if top2 is not None else tops[0]
    is_cold = temp_min is not None and temp_min <= config.HIDDEN_INNER_MAX_TEMP
    if outfit.has_outer and is_cold and target_piece.item.name in config.TOP_VISIBLE_EXCLUDED_IN_COLD:
        return None
    return target_idx


def _overlay_slot_candidates(outfit: Outfit, combo_indices: tuple[int, ...], *,
                             is_track_b: bool = False,
                             allowed_family: set[str] | None = None,
                             temp_min: float | None = None,
                             request_season: str | None = None) -> tuple[str, ...]:
    """아이템 SSOT · 목도리 매칭표 · 겨울/가을 준포인트 신발 기반 포인트 후보 목록 (T-120 ~ T-122)."""
    if not combo_indices:
        return ()
    is_winter = temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP
    if len(combo_indices) == 1:
        idx = combo_indices[0]
        piece = outfit.pieces[idx]
        item = piece.item
        if _is_scarf_piece(piece):
            table_allowed = _scarf_allowed_colors(outfit)
            if not table_allowed:
                return ()
            tone_ok = set(item_tone_colors(item))
            cur_color = outfit.colors[idx] if idx < len(outfit.colors) else None
            return tuple(
                c for c in table_allowed
                if c in tone_ok
                and c != cur_color
                and c not in config.WINTER_EXCLUDED_PASTELS
                and (not is_track_b or allowed_family is None or c in allowed_family)
            )
        if is_track_b:
            return tuple(
                c for c in item_tone_colors(item)
                if allowed_family is None or c in allowed_family
            )
        accents = list(item_accent_colors(item))
        if piece.slot == "shoes" and (is_winter or request_season == "가을"):
            tone_set = set(item_tone_colors(item))
            for sc in config.SHOE_POINT_SEMI_COLORS:
                if sc in tone_set and sc not in accents:
                    accents.append(sc)
        return tuple(accents)

    scarf_table = set(_scarf_allowed_colors(outfit))
    pools: list[set[str]] = []
    for idx in combo_indices:
        piece = outfit.pieces[idx]
        if _is_scarf_piece(piece):
            cur_color = outfit.colors[idx] if idx < len(outfit.colors) else None
            p_set = (set(item_tone_colors(piece.item)) & scarf_table) - config.WINTER_EXCLUDED_PASTELS
            if cur_color is not None:
                p_set.discard(cur_color)
            pools.append(p_set)
        elif is_track_b:
            pools.append(set(item_tone_colors(piece.item)))
        else:
            pools.append(set(item_accent_colors(piece.item)))
    shared = set.intersection(*pools) if pools else set()
    if is_track_b and allowed_family is not None:
        shared &= allowed_family
    if not shared:
        return ()
    first_piece = outfit.pieces[combo_indices[0]]
    if _is_scarf_piece(first_piece):
        base_order = _scarf_allowed_colors(outfit)
    elif is_track_b:
        base_order = item_tone_colors(first_piece.item)
    else:
        base_order = item_accent_colors(first_piece.item)
    return tuple(c for c in base_order if c in shared)


def _semi_trigger_info(outfit: Outfit) -> tuple[str | None, str | None, set[int], set[str] | None]:
    """코디 내 준포인트(7색) 출발 칸 · 출발 색 · 트리거 인덱스 · 허용 계열 색 집합 (T-117 · T-120).

    다크브라운은 순수배경 17색이므로 Track A로 두고 SEMI_POINT_COLORS 7색만 탐지한다.
    """
    trigger_indices = {
        idx for idx, (piece, color) in enumerate(outfit.colored_pieces())
        if color is not None
        and piece.slot in ("outer", "top", "dress", "bottom", "shoes")
        and color in config.SEMI_POINT_COLORS
    }
    if not trigger_indices:
        return None, None, set(), None

    semi_origin: str | None = None
    origin_color: str | None = None

    topmost_idx = _find_topmost_upper_index(outfit)
    if topmost_idx is not None and topmost_idx in trigger_indices:
        semi_origin = "topmost_upper"
        origin_color = outfit.colors[topmost_idx]
    else:
        bottom_idx = _find_point_slot_index(outfit, "bottom")
        if bottom_idx is not None and bottom_idx in trigger_indices:
            semi_origin = "bottom"
            origin_color = outfit.colors[bottom_idx]
        else:
            shoes_idx = _find_point_slot_index(outfit, "shoes")
            if shoes_idx is not None and shoes_idx in trigger_indices:
                semi_origin = "shoes"
                origin_color = outfit.colors[shoes_idx]
            else:
                first_idx = min(trigger_indices)
                semi_origin = "topmost_upper"
                origin_color = outfit.colors[first_idx]

    if origin_color is None:
        return None, None, set(), None
    axis = hue_axis_of(origin_color)
    allowed_family = {origin_color} | (
        set(config.AXIS_HARMONY_COLORS.get(axis, ())) if axis else set()
    )
    return semi_origin, origin_color, trigger_indices, allowed_family


def _deterministic_rotate(items: list[str], seed_text: str) -> list[str]:
    """해시시드 변동이 없는 blake2b 기반 결정론적 후보 회전 (T-119)."""
    if len(items) <= 1:
        return list(items)
    digest = hashlib.blake2b(seed_text.encode("utf-8"), digest_size=4).digest()
    rot = int.from_bytes(digest, "big") % len(items)
    return items[rot:] + items[:rot]


def _pick_overlay_candidate(tables: Tables, outfit: Outfit, slots: tuple[str, ...],
                            combo_indices: tuple[int, ...], raw_cands: list[str], *,
                            card_idx: int, skin: str, personal_color: str,
                            sex: str, season: str | None, temp_min: float | None,
                            styles: tuple[str, ...] = (),
                            slot_style: str | None = None,
                            request_season: str | None = None,
                            origin_color: str | None = None,
                            used_axes: set[str], used_accents: set[str],
                            reserved_axes: set[str] | None = None,
                            is_track_b: bool,
                            strong: set[str]) -> tuple[str, tuple[list[str], int]] | None:
    """호환 후보 전체 수집 → blake2b 결정론적 회전 → Track A/B 정렬 (T-119 ~ T-122)."""
    if not raw_cands:
        return None
    seed = (
        f"{outfit.pair_id}|{'/'.join(outfit.item_names)}|"
        f"{'/'.join(str(c) for c in outfit.colors)}|{'+'.join(slots)}|{card_idx}"
    )
    rotated = _deterministic_rotate(raw_cands, seed)
    first_item = outfit.pieces[combo_indices[0]].item
    prefer_accents = set(_merged_item_overrides(first_item).get("prefer_accent", ()))
    target_cur = outfit.colors[combo_indices[0]] if combo_indices[0] < len(outfit.colors) else None
    style_tags = _effective_style_tags(tables, styles=styles, slot_style=slot_style)
    is_street = "스트릿" in style_tags
    origin_axis = hue_axis_of(origin_color) if origin_color else None

    valid: list[tuple[tuple, str, tuple[list[str], int]]] = []
    for rot_idx, color in enumerate(rotated):
        if not _accent_compatible(tables, outfit, combo_indices, color,
                                  sex=sex, season=season, temp_min=temp_min,
                                  styles=styles, slot_style=slot_style,
                                  request_season=request_season,
                                  is_track_b=is_track_b):
            continue
        if (config.ENABLE_PERSONAL_COLOR and config.POINT_PC_DROP_AVOID_ONLY
                and any(outfit.pieces[idx].slot in strong for idx in combo_indices)
                and pc_grade(tables, color, skin=skin,
                             personal_color=personal_color) == PC_AVOID):
            continue
        new_colors = tuple(color if i in combo_indices else c
                           for i, c in enumerate(outfit.colors))
        checked = check_outfit_colors(
            tables, outfit, new_colors,
            point_indices=combo_indices,
            sex=sex, season=season, temp_min=temp_min,
            styles=styles, slot_style=slot_style,
            request_season=request_season,
        )
        if checked is None:
            continue
        if is_track_b:
            # T-120 · T-121: 대상 슬롯 동일 색 후순위, green 축 비-스트릿은 다크그린·카키·머스타드를 라임그린보다 우선
            green_tier = (
                (0 if color in config.GREEN_TRACK_B_PRIORITY else (2 if color == "라임그린" else 1))
                if (origin_axis == "green" and not is_street) else 0
            )
            rank = (
                1 if color == target_cur else 0,
                green_tier,
                1 if color in used_accents else 0,
                0 if color in prefer_accents else 1,
                rot_idx,
            )
        else:
            axis = hue_axis_of(color)
            rank = (
                1 if (axis is not None and axis in used_axes) else 0,
                1 if (axis is not None and reserved_axes and axis in reserved_axes) else 0,
                1 if color in used_accents else 0,
                0 if color in prefer_accents else 1,
                rot_idx,
            )
        valid.append((rank, color, checked))
    if not valid:
        return None
    valid.sort(key=lambda row: row[0])
    _, best_color, best_checked = valid[0]
    return best_color, best_checked


def apply_point_overlay(tables: Tables, chosen_scored: list, *,
                        skin: str, personal_color: str,
                        sex: str = "공용", season: str | None = None,
                        temp_min: float | None = None,
                        styles: tuple[str, ...] = (),
                        request_season: str | None = None,
                        point_slots: tuple[str, ...] | None = None) -> list:
    """확정된 기본 룩 3장의 아이템 · 비포인트 색상을 고정한 채 SSOT 범위 내에서 Track A/B 포인트를 덮어쓴다 (T-118 ~ T-121)."""
    if not config.POINT_ENABLED or point_slots == ():
        return list(chosen_scored)

    slot_korean = {
        "hat": "모자", "scarf": "목도리", "top": "상의",
        "top_visible": "상의", "bottom": "하의", "shoes": "신발", "outer": "아우터",
    }
    used_slots: set[str] = set()
    used_accents: set[str] = set()
    used_axes: set[str] = set()
    out: list = []

    def _track_a_prio(target_outfit: Outfit) -> tuple[str, ...]:
        has_scarf = _find_point_slot_index(target_outfit, "scarf") is not None
        has_hat = _find_point_slot_index(target_outfit, "hat") is not None
        if has_scarf or has_hat:
            return ("scarf", "hat", "shoes")
        if target_outfit.has_outer:
            return ("shoes", "outer")
        return ("top", "shoes")

    # 뒤 카드가 단일 색상 축(예: 로퍼=red_wine)에만 갇혀 있으면 앞 카드가 그 축을 비켜 준다.
    axes_by_card: list[set[str]] = [set() for _ in chosen_scored]
    if point_slots is None:
        for idx_c, sc in enumerate(chosen_scored):
            if config.POINT_WHERE == "tail" and idx_c == 0:
                continue
            o_c = sc.outfit
            if o_c.point_color or _semi_trigger_info(o_c)[0] is not None:
                continue
            ss_c = getattr(sc, "slot_style", None)
            st_c = pc_strong_slots(o_c)
            axes_c: set[str] = set()
            for sk in _track_a_prio(o_c):
                p_idx = _find_point_slot_index(o_c, sk)
                if p_idx is None:
                    continue
                for cand in _overlay_slot_candidates(
                        o_c, (p_idx,), is_track_b=False,
                        temp_min=temp_min, request_season=request_season):
                    if not _accent_compatible(tables, o_c, (p_idx,), cand,
                                              sex=sex, season=season, temp_min=temp_min,
                                              styles=styles, slot_style=ss_c,
                                              request_season=request_season,
                                              is_track_b=False):
                        continue
                    if (config.ENABLE_PERSONAL_COLOR and config.POINT_PC_DROP_AVOID_ONLY
                            and o_c.pieces[p_idx].slot in st_c
                            and pc_grade(tables, cand, skin=skin, personal_color=personal_color) == PC_AVOID):
                        continue
                    ax = hue_axis_of(cand)
                    if ax is not None:
                        axes_c.add(ax)
            axes_by_card[idx_c] = axes_c

    for card_idx, scored in enumerate(chosen_scored):
        outfit = scored.outfit
        slot_style = getattr(scored, "slot_style", None)
        if outfit.point_color:
            out.append(scored)
            continue

        if point_slots is None and config.POINT_WHERE == "tail" and card_idx == 0:
            out.append(scored)
            continue

        semi_origin, _origin_color, trigger_indices, allowed_family = _semi_trigger_info(outfit)
        is_track_b = semi_origin is not None
        strong = pc_strong_slots(outfit)
        overlaid = None

        if point_slots is not None:
            slots = tuple(point_slots)
            if (1 <= len(slots) <= 2
                    and len(set(slots)) == len(slots)
                    and all(s in config.POINT_ALLOWED_SLOTS for s in slots)):
                indices = tuple(_find_point_slot_index(outfit, s) for s in slots)
                if all(idx is not None for idx in indices):
                    combo_indices = tuple(idx for idx in indices if idx is not None)
                    cands = list(_overlay_slot_candidates(
                        outfit, combo_indices,
                        is_track_b=is_track_b, allowed_family=allowed_family,
                        temp_min=temp_min, request_season=request_season,
                    ))
                    picked = _pick_overlay_candidate(
                        tables, outfit, slots, combo_indices, cands,
                        card_idx=card_idx, skin=skin, personal_color=personal_color,
                        sex=sex, season=season, temp_min=temp_min,
                        styles=styles, slot_style=slot_style,
                        request_season=request_season,
                        origin_color=_origin_color,
                        used_axes=used_axes, used_accents=used_accents,
                        is_track_b=is_track_b, strong=strong,
                    )
                    if picked is not None:
                        color, checked = picked
                        overlaid = (slots, combo_indices, color, checked)
        else:
            if is_track_b:
                # T-120: Track B 출발 칸(semi_origin)별 도착 슬롯 라우팅
                if semi_origin == "topmost_upper":
                    prio: tuple[str, ...] = ("hat", "shoes")
                elif semi_origin == "bottom":
                    prio = ("hat", "scarf")
                else:  # semi_origin == "shoes"
                    prio = ("hat", "scarf", "outer")
            else:
                # T-120: Track A 소품/아우터 유무별 라우팅
                prio = _track_a_prio(outfit)

            ordered_prio = (
                tuple(s for s in prio if s not in used_slots)
                + tuple(s for s in prio if s in used_slots)
            )
            reserved_axes = {
                ax for j in range(card_idx + 1, len(chosen_scored))
                if len(axes_by_card[j]) == 1
                for ax in axes_by_card[j]
            } - used_axes
            track_a_choices: list[tuple[tuple[int, int, int, int], tuple[tuple[str, ...], tuple[int, ...], str, tuple[list[str], int]]]] = []
            for prio_pos, slot_key in enumerate(ordered_prio):
                idx = _find_point_slot_index(outfit, slot_key)
                if idx is None or idx in trigger_indices:
                    continue
                cands = list(_overlay_slot_candidates(
                    outfit, (idx,),
                    is_track_b=is_track_b, allowed_family=allowed_family,
                    temp_min=temp_min, request_season=request_season,
                ))
                if not cands:
                    continue
                picked = _pick_overlay_candidate(
                    tables, outfit, (slot_key,), (idx,), cands,
                    card_idx=card_idx, skin=skin, personal_color=personal_color,
                    sex=sex, season=season, temp_min=temp_min,
                    styles=styles, slot_style=slot_style,
                    request_season=request_season,
                    origin_color=_origin_color,
                    used_axes=used_axes, used_accents=used_accents,
                    reserved_axes=reserved_axes,
                    is_track_b=is_track_b, strong=strong,
                )
                if picked is not None:
                    color, checked = picked
                    candidate_overlaid = ((slot_key,), (idx,), color, checked)
                    if is_track_b:
                        overlaid = candidate_overlaid
                        break
                    # T-121: Track A에서는 미사용 슬롯 최우선, 그다음 축 비겹침·예약축 회피 순
                    c_axis = hue_axis_of(color)
                    slot_rank = (
                        1 if slot_key in used_slots else 0,
                        1 if (c_axis is not None and c_axis in used_axes) else 0,
                        1 if (c_axis is not None and c_axis in reserved_axes) else 0,
                        prio_pos,
                    )
                    track_a_choices.append((slot_rank, candidate_overlaid))
            if overlaid is None and track_a_choices:
                track_a_choices.sort(key=lambda row: row[0])
                overlaid = track_a_choices[0][1]

        if overlaid is None:
            out.append(scored)
            continue

        slots, combo_indices, accent_color, (pair_reasons, challenges) = overlaid
        new_colors = tuple(accent_color if i in combo_indices else c
                           for i, c in enumerate(outfit.colors))
        kept = [r for r in pair_reasons if accent_color in r]
        slot_desc = " + ".join(slot_korean.get(s, s) for s in slots)
        if len(slots) == 2:
            mode_tag = "2칸 포인트 · T-115"
        elif is_track_b and accent_color not in config.ACCENT_COLORS:
            mode_tag = "준포인트 톤온톤 · T-120"
        elif slots == ("scarf",) and accent_color not in config.ACCENT_COLORS:
            mode_tag = "목도리 매칭포인트 · T-121"
        else:
            mode_tag = "1칸 포인트 오버레이 · T-120"
        tag = f"{slot_desc}에 포인트 색 {accent_color} ({mode_tag})"
        new_outfit = replace(
            outfit,
            colors=new_colors,
            challenge_count=challenges,
            pc_recommend_count=count_pc_hits(
                tables, outfit, new_colors, strong,
                skin=skin, personal_color=personal_color,
            ),
            point_color=accent_color,
            reasons=outfit.reasons + tuple(dict.fromkeys(kept)) + (tag,),
        )
        point_rank_val = -2 if accent_color in config.ACCENT_COLORS else -1
        new_key = dict(scored.key, color_challenge=challenges, point=point_rank_val)
        new_reasons = tuple(dict.fromkeys(list(scored.reasons) + kept + [tag]))
        out.append(replace(scored, outfit=new_outfit, key=new_key, reasons=new_reasons))
        for s in slots:
            used_slots.add(s)
        used_accents.add(accent_color)
        accent_axis = hue_axis_of(accent_color)
        if accent_axis is not None:
            used_axes.add(accent_axis)

    return out


def point_variants(tables: Tables, outfit: Outfit, *, skin: str, personal_color: str,
                   limit: int | None = None,
                   sex: str = "공용", season: str | None = None,
                   temp_min: float | None = None,
                   styles: tuple[str, ...] = (),
                   slot_style: str | None = None,
                   request_season: str | None = None,
                   enable_point: bool | None = None,
                   point_slots: tuple[str, ...] | None = None) -> list[Outfit]:
    """색을 다 입힌 코디에 14개 강조색 포인트 변형을 만든다 (T-38 ~ T-41 · T-115 ~ T-117).

    - `point_slots=()` 또는 (`enable_point=False`이고 `not point_slots`): 포인트 변형 없음 (23색 베이스 룩만).
    - `point_slots=("hat",)` / `("hat", "shoes")` 등 비어 있지 않은 수동 지정: `enable_point=True`처럼 동작.
    - `enable_point=True` 및 `point_slots=None`(자동 1칸 · 포인트 예산 1):
      1. 이미 강조색(14) 또는 아우터·상의·신발에 준포인트 7색(`카멜·브라운·올리브·카키·다크그린·더스티블루·버건디`)이 있으면 추가 포인트 차단.
      2. 상의(원피스)·하의가 모두 `PURE_BACKGROUND_COLORS`(17색)인 베이스 코디에만 1칸 배정.
      3. 자동 후보 슬롯 우선순위: `("shoes",)`, `("hat",)`, `("scarf",)` (하의·이너 제외).
    """
    if not config.POINT_ENABLED or outfit.point_color or point_slots == ():
        return []
    if enable_point is False and not point_slots:
        return []
    limit = config.MAX_POINT_VARIANTS_PER_OUTFIT if limit is None else limit
    strong = pc_strong_slots(outfit)

    # 사용할 슬롯 조합 결정
    combos_to_try: list[tuple[tuple[str, ...], tuple[int, ...]]] = []
    if point_slots is not None:
        slots = tuple(point_slots)
        if not (1 <= len(slots) <= 2) or len(set(slots)) != len(slots):
            return []
        if any(s not in config.POINT_ALLOWED_SLOTS for s in slots):
            return []
        indices = tuple(_find_point_slot_index(outfit, s) for s in slots)
        if any(idx is None for idx in indices):
            return []
        combos_to_try.append((slots, tuple(idx for idx in indices if idx is not None)))
    else:
        # T-116 · T-117: 포인트 예산 1 규칙 — 이미 강조색이나 아우터·상의·신발 준포인트(7색)가 있으면 추가 차단
        if any(c in config.ACCENT_COLORS for c in outfit.colors if c is not None):
            return []
        if any(
            p.slot in config.SEMI_POINT_BUDGET_SLOTS and c in config.SEMI_POINT_COLORS
            for p, c in outfit.colored_pieces() if c is not None
        ):
            return []
        # 상의(원피스 포함)·하의가 모두 순수배경 17색인 베이스 코디에만 1칸 배정
        tb_colors = [
            c for p, c in outfit.colored_pieces()
            if p.slot in ("top", "dress", "bottom") and c is not None
        ]
        if not tb_colors or not all(c in config.PURE_BACKGROUND_COLORS for c in tb_colors):
            return []
        # 자동 1칸 기본 후보 우선순위: shoes → hat → scarf (bottom · inner 제외)
        for s_combo in config.AUTO_POINT_1_SLOTS:
            idxs = tuple(_find_point_slot_index(outfit, s) for s in s_combo)
            if all(idx is not None for idx in idxs):
                combos_to_try.append((s_combo, tuple(idx for idx in idxs if idx is not None)))

    if not combos_to_try:
        return []

    color_seed = sum(ord(ch) for ch in outfit.pair_id) + sum(
        sum(ord(ch) for ch in c) for c in outfit.colors if c
    )
    slot_korean = {"hat": "모자", "scarf": "목도리", "top": "상의", "bottom": "하의", "shoes": "신발", "outer": "아우터"}

    per_combo_buckets: list[list[Outfit]] = []
    for c_idx, (combo_names, combo_indices) in enumerate(combos_to_try):
        # T-120 · T-122: 레거시 point_variants()도 반드시 아이템 SSOT(및 겨울 준포인트 신발) 내에서만 순회
        accent_names = list(_overlay_slot_candidates(
            outfit, combo_indices, is_track_b=False,
            temp_min=temp_min, request_season=request_season,
        ))
        if not accent_names:
            continue
        # 이미 조합 바깥에 다른 강조색이 입혀져 있으면 포인트 중복/충돌 방지
        outside_accents = {
            outfit.colors[i] for i, p in enumerate(outfit.pieces)
            if i not in combo_indices and i < len(outfit.colors) and outfit.colors[i] is not None
            and p.slot not in COLOR_COUNT_EXEMPT and _is_point(tables, outfit.colors[i])
        }
        rot = (color_seed + c_idx * 3) % len(accent_names)
        rotated_accents = accent_names[rot:] + accent_names[:rot]
        bucket: list[Outfit] = []
        for color in rotated_accents:
            if outside_accents and color not in outside_accents:
                continue
            if outside_accents and len(combo_indices) >= 2:
                continue
            if not _accent_compatible(tables, outfit, combo_indices, color,
                                      sex=sex, season=season,
                                      temp_min=temp_min, styles=styles,
                                      slot_style=slot_style,
                                      request_season=request_season):
                continue
            if (config.ENABLE_PERSONAL_COLOR and config.POINT_PC_DROP_AVOID_ONLY
                    and any(outfit.pieces[idx].slot in strong for idx in combo_indices)
                    and pc_grade(tables, color, skin=skin,
                                 personal_color=personal_color) == PC_AVOID):
                continue
            new_colors = tuple(color if i in combo_indices else c
                               for i, c in enumerate(outfit.colors))
            checked = check_outfit_colors(tables, outfit, new_colors,
                                          point_indices=combo_indices,
                                          sex=sex, season=season, temp_min=temp_min,
                                          styles=styles, slot_style=slot_style,
                                          request_season=request_season)
            if checked is None:
                continue
            reasons, challenges = checked
            kept = [r for r in reasons if color in r]
            slot_desc = " + ".join(slot_korean.get(s, s) for s in combo_names)
            tag = (f"{slot_desc}에 동일 포인트 색 {color} 호응 (2칸 포인트 · T-115)"
                   if len(combo_names) == 2
                   else f"{slot_desc}에 포인트 색 {color} (1칸 포인트 · T-115)")
            bucket.append(replace(
                outfit,
                colors=new_colors,
                challenge_count=challenges,
                pc_recommend_count=count_pc_hits(tables, outfit, new_colors, strong,
                                                 skin=skin, personal_color=personal_color),
                point_color=color,
                reasons=outfit.reasons + tuple(dict.fromkeys(kept)) + (tag,),
            ))
            # 명시 지정이면 여러 강조색 변형을 남기고, 자동 모드면 조합별 최대 2색씩 채워 다양화
            max_per_combo = limit if point_slots is not None else 2
            if len(bucket) >= max_per_combo:
                break
        if bucket:
            per_combo_buckets.append(bucket)

    out: list[Outfit] = []
    round_i = 0
    while len(out) < limit and per_combo_buckets:
        added = False
        for bucket in per_combo_buckets:
            if round_i < len(bucket):
                out.append(bucket[round_i])
                added = True
                if len(out) >= limit:
                    break
        if not added:
            break
        round_i += 1
    return out


def count_pc_hits(tables: Tables, outfit: Outfit, colors, strong: set[str], *,
                  skin: str, personal_color: str) -> int:
    """퍼스널컬러 '추천' 색이 몇 군데인가 (P3 · P6 — 정렬 6기준).

    T-34: **칸 단위**로 센다. 조각마다 세면 아우터 두 겹이 같은 '아우터 칸'을 2번,
    덧입기가 '상의 칸'을 2번 세서 겹쳐 입은 코디가 정렬에서 유리해진다 — T-32가
    색 '도전' 수에서 고친 것과 같은 모양의 문제다. 04 표가 판정하는 것은 색이고,
    P3 · P4가 정하는 것은 '얼굴에 가까운 칸'이다.
    """
    hits = set()
    for index, piece in enumerate(outfit.pieces):
        color = colors[index] if index < len(colors) else None
        if piece.slot not in strong or color is None:
            continue
        if pc_grade(tables, color, skin=skin,
                    personal_color=personal_color) != PC_RECOMMEND:
            continue
        # 칸 하나를 한 번만. 끄면(T-34 이전) 조각마다 센다.
        hits.add(piece.slot if config.PC_COUNT_PER_SLOT else index)
    return len(hits)


def _outer_top_pair(outfit: Outfit, colors: tuple[str | None, ...]) -> tuple[str | None, str | None]:
    """(겉 아우터 색, 겉 상의 색) 쌍을 뽑는다 (T-114)."""
    outer_color: str | None = None
    top_color: str | None = None
    for i, piece in enumerate(outfit.pieces):
        c = colors[i] if i < len(colors) else None
        if piece.slot == "outer":
            if outer_color is None or piece.role != "outer2":
                outer_color = c
        elif piece.slot in ("top", "dress"):
            if top_color is None or piece.role == "top2":
                top_color = c
    return outer_color, top_color


def _classify_archetype(tables: Tables, outfit: Outfit, colors: tuple[str | None, ...]) -> str:
    """착장 핵심 색 조합의 배색 아키타입(포인트 · 톤온톤 · 톤인톤 · 대비형 · 무채색)을 분류한다 (T-114)."""
    core = []
    for i, piece in enumerate(outfit.pieces):
        c = colors[i] if i < len(colors) else None
        if c and piece.slot in ("outer", "top", "dress", "bottom"):
            core.append(c)
    if any(_is_point(tables, c) for c in core):
        return "포인트"
    unique_core = list(dict.fromkeys(core))
    chromatic = [c for c in unique_core if not _is_neutral(tables, c)]
    if len(chromatic) >= 2:
        metrics = [_color_metrics(tables, c) for c in chromatic]
        if all(m is not None for m in metrics):
            if all(_hue_diff(metrics[i][2], metrics[j][2]) <= config.TONE_ON_TONE_DH
                   for i in range(len(metrics)) for j in range(i + 1, len(metrics))):
                return "톤온톤"
    all_metrics = [m for m in (_color_metrics(tables, c) for c in unique_core) if m is not None]
    if chromatic and len(all_metrics) >= 2:
        if any(abs(all_metrics[i][1] - all_metrics[j][1]) <= config.TONE_IN_TONE_DC
               and abs(all_metrics[i][0] - all_metrics[j][0]) <= config.TONE_IN_TONE_DL
               for i in range(len(all_metrics)) for j in range(i + 1, len(all_metrics))):
            return "톤인톤"
        l_vals = [m[0] for m in all_metrics]
        if max(l_vals) - min(l_vals) >= 0.40:
            return "대비형"
        return "톤인톤"
    if len(all_metrics) >= 2:
        l_vals = [m[0] for m in all_metrics]
        if max(l_vals) - min(l_vals) >= 0.40:
            return "대비형"
    return "무채색"


def _select_diverse_pool(tables: Tables, outfit: Outfit, pool: list[Outfit], limit: int) -> list[Outfit]:
    """수집된 후보 풀에서 (겉 아우터, 겉 상의) 중복 · 검정 편중을 피하며 아키타입별로 고르게 뽑는다 (T-114)."""
    if len(pool) <= limit:
        return pool[:limit]

    picked: list[Outfit] = []
    picked_ids: set[int] = set()
    used_ot: set[tuple[str | None, str | None]] = set()
    used_bottoms: set[str | None] = set()
    used_shoe_colors: set[str | None] = set()

    achrom_only = frozenset({"검정", "차콜", "다크그레이", "그레이", "라이트그레이", "흰색"})

    def candidate_key(idx: int, cand: Outfit):
        ot = _outer_top_pair(outfit, cand.colors)
        outer1_col = ot[0]
        bottom = cand.color_of_slot("bottom")
        shoe_col = cand.color_of_slot("shoes")
        s_rule, floating_bright = _shoe_rule_of_outfit(tables, outfit, cand.colors)
        shoe_rank = 0 if s_rule is not None else (2 if floating_bright else 1)
        exp_cols = [
            cand.colors[i] for i, p in enumerate(outfit.pieces)
            if i < len(cand.colors) and cand.colors[i] is not None and _is_exposed_piece(p)
        ]
        all_achrom = 1 if exp_cols and all(c in achrom_only for c in exp_cols) else 0
        return (
            1 if ot in used_ot else 0,
            same_color_hits(outfit, cand.colors),
            cand.challenge_count,
            shoe_rank,
            _khaki_direction_penalty(outfit, cand.colors),
            _white_inner_bonus(outfit, cand.colors),
            1 if outer1_col == config.DARK_BROWN_COLOR else 0,
            _base_axis_rank(tables, outfit, cand.colors),
            all_achrom,
            1 if shoe_col in used_shoe_colors else 0,
            1 if bottom in used_bottoms else 0,
            idx,
        )

    # 1차: 아키타입(대비형 · 톤온톤 · 톤인톤 · 포인트 · 무채색)별 1개씩 순환 선택
    by_arch: dict[str, list[tuple[int, Outfit]]] = {}
    for idx, cand in enumerate(pool):
        arch = _classify_archetype(tables, outfit, cand.colors)
        by_arch.setdefault(arch, []).append((idx, cand))

    for arch in ("대비형", "톤온톤", "톤인톤", "포인트", "무채색"):
        if len(picked) >= limit:
            break
        group = by_arch.get(arch)
        if not group:
            continue
        best_idx, best = min(group, key=lambda pair: candidate_key(pair[0], pair[1]))
        picked.append(best)
        picked_ids.add(best_idx)
        used_ot.add(_outer_top_pair(outfit, best.colors))
        used_bottoms.add(best.color_of_slot("bottom"))
        used_shoe_colors.add(best.color_of_slot("shoes"))

    # 2차: 남는 자리는 (겉 아우터, 겉 상의) · 신발 색 · 하의 색이 덜 겹치는 순으로 채움
    while len(picked) < limit:
        remaining = [(idx, cand) for idx, cand in enumerate(pool) if idx not in picked_ids]
        if not remaining:
            break
        best_idx, best = min(remaining, key=lambda pair: candidate_key(pair[0], pair[1]))
        picked.append(best)
        picked_ids.add(best_idx)
        used_ot.add(_outer_top_pair(outfit, best.colors))
        used_bottoms.add(best.color_of_slot("bottom"))
        used_shoe_colors.add(best.color_of_slot("shoes"))

    return picked


def _is_exposed_piece(piece: Piece) -> bool:
    """T-118: 노출 색상 상한(3색 이하) 검사 대상 슬롯 여부."""
    if piece.slot in config.EXPOSED_COLOR_SLOTS:
        return True
    return piece.slot == "acc" and piece.item.name in config.EXPOSED_COLOR_ACC_ITEMS


def _base_slot_role(outfit: Outfit, piece: Piece, top_has_top2: bool) -> str:
    """T-118: 핵심 2색(primary/secondary) · 내부 레이어 · 신발 · 소품 역할 분류."""
    if piece.slot == "outer" and piece.role != "outer2":
        return "core_primary"
    if not outfit.has_outer:
        if piece.slot == "dress":
            return "core_primary"
        if piece.slot == "top" and (not top_has_top2 or piece.role == "top2"):
            return "core_primary"
    if piece.slot == "bottom":
        return "core_secondary"
    if piece.slot in ("outer", "top", "inner"):
        return "layer"
    if piece.slot == "shoes":
        return "shoes"
    if piece.slot == "acc" and piece.item.name == config.SCARF_NAME:
        return "scarf"
    if piece.slot == "acc" and piece.item.name == "장갑":
        return "gloves"
    if piece.slot == "hat":
        return "hat"
    return "other"


def apply(tables: Tables, outfit: Outfit, *, skin: str, personal_color: str,
          palettes=None, limit: int = 4,
          sex: str = "공용", season: str | None = None,
          temp_min: float | None = None,
          _pair_allows_cached: _PairChecker | None = None) -> list[Outfit]:
    """한 벌 하나에 색을 입힌 결과들 (3색 팔레트 잠금 · 소품 복제 · 아키타입 다양화, T-17 · T-114 · T-118)."""
    palettes = palettes or slot_palettes(tables)
    strong = pc_strong_slots(outfit)
    pool_limit = max(limit, config.MAX_COLOR_POOL_PER_SHAPE)
    top_has_top2 = any(p.slot == "top" and p.role == "top2" for p in outfit.pieces)
    role_of = [_base_slot_role(outfit, p, top_has_top2) for p in outfit.pieces]

    # 칸 순서: 퍼컬 켜짐이면 얼굴 가까운 칸 우선, 꺼짐이면 핵심 2색 → 내부 레이어 → 신발 → 소품/모자
    if config.ENABLE_PERSONAL_COLOR:
        slot_rank = ("outer", "top", "dress", "acc", "inner", "bottom",
                     "hat", "legwear", "shoes")
        order = sorted(
            range(len(outfit.pieces)),
            key=lambda i: (0 if outfit.pieces[i].slot in strong else 1,
                           slot_rank.index(outfit.pieces[i].slot)))
    else:
        role_rank = {
            "core_primary": 0,
            "core_secondary": 1,
            "layer": 2,
            "shoes": 3,
            "scarf": 4,
            "hat": 5,
            "gloves": 6,
            "other": 7,
        }

        def _layer_subrank(p: Piece) -> int:
            if p.slot == "top" and p.role == "top2":
                return 0
            if p.slot == "top" and not top_has_top2 and outfit.has_outer:
                return 0
            if p.slot == "outer":
                return 1
            if p.slot == "top":
                return 2
            return 3

        order = sorted(
            range(len(outfit.pieces)),
            key=lambda i: (role_rank[role_of[i]], _layer_subrank(outfit.pieces[i]), i),
        )

    pair_seed = sum(ord(ch) for ch in outfit.pair_id)

    # T-65: 상의 두 겹의 **안쪽** 상의 (겉 상의가 따로 있는 경우)
    inner_tops = set()
    if config.TOP_LAYER_INNER_PREFERS_LIGHT:
        tops = [i for i, p in enumerate(outfit.pieces) if p.slot == "top"]
        if any(outfit.pieces[i].role == "top2" for i in tops):
            inner_tops = {i for i in tops if outfit.pieces[i].role != "top2"}

    def options(piece: Piece, index: int = -1) -> list[str]:
        """그 자리에 쓸 수 있는 색을 고를 순서대로 (23색 베이스 · 겨울 신발 4계열 · 회전)."""
        colors = list(allowed_colors(tables, palettes, piece))
        if not config.ENABLE_PERSONAL_COLOR:
            non_accent = [c for c in colors if c not in config.ACCENT_COLORS]
            if non_accent:
                colors = non_accent
        if piece.slot == "shoes":
            colors = [c for c in colors if c not in config.SHOE_EXCLUDED_COLORS and c != "다크그린"]
            if temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP:
                colors = [c for c in colors if c in config.WINTER_SHOE_BASE_COLORS] or colors
        if index in inner_tops or piece.slot == "inner":
            # T-65 · T-116: 레이어드 이너는 흰색 1순위, 그다음 밝은 색 우선
            colors.sort(key=lambda c: (
                0 if c == "흰색" else (
                    1 if tables.colors.get(c, {}).get("lightness") == "밝음" else 2
                )
            ))
        if config.ENABLE_PERSONAL_COLOR and piece.slot in strong:
            # P3: '피하기'는 빼고 '추천'을 먼저 (같은 판정 안에서는 주력 색 순서 그대로)
            colors = [c for c in colors
                      if pc_grade(tables, c, skin=skin,
                                  personal_color=personal_color) != PC_AVOID] or colors
            colors.sort(key=lambda c: _pc_order(tables, c, skin=skin,
                                                personal_color=personal_color))
        elif (index not in inner_tops
              and piece.slot in ("outer", "top", "dress", "bottom", "shoes")
              and len(colors) >= 2):
            # T-114 · T-115 · T-118 · T-122: 아우터/상의/하의/신발 결정론적 회전 (신발 검정 과집중 해소 포함)
            slot_off = {"outer": 0, "top": 1, "dress": 1, "bottom": 2, "shoes": 3}[piece.slot]
            rot = (pair_seed + slot_off) % len(colors)
            colors = colors[rot:] + colors[:rot]
            if piece.slot == "outer" and config.DARK_BROWN_COLOR in colors:
                colors = ([c for c in colors if c != config.DARK_BROWN_COLOR]
                          + [config.DARK_BROWN_COLOR])
        return colors

    choices = [options(outfit.pieces[i], i) for i in order]
    pair_allows = (_pair_allows_cached if _pair_allows_cached is not None
                   else _pair_checker(tables, sex=sex, season=season))
    # T-65 · T-114: 숨겨진 이너와 색 수 제외 칸은 색 짝 가지치기의 대상이 아니다.
    visible_options = []
    for i, colors in zip(order, choices):
        p = outfit.pieces[i]
        visible_options.append({
            c for c in colors if _counts_for_color_pairs(
                outfit, p.slot, c, piece_role=p.role, temp_min=temp_min)
        })
    # R4 · R6 · T-115 · T-118: 색 번호는 이 형태가 실제로 쓸 수 있는 색에서 얻는다.
    color_names = dict.fromkeys(c for colors in choices for c in colors)
    color_bits = {c: 1 << i for i, c in enumerate(color_names)}
    bit_colors = {bit: c for c, bit in color_bits.items()}
    point_colors_mask = sum(bit for c, bit in color_bits.items() if _is_point(tables, c))
    basic_colors_mask = sum(bit for c, bit in color_bits.items()
                            if tables.colors.get(c, {}).get("group") == "기본색")
    is_winter = temp_min is not None and temp_min <= config.WINTER_GATE_MAX_TEMP
    # R1 · T-122: 단일 칸 조건은 각 순서에서 한 번 구하고 실제 후보 순서는 유지한다.
    slot_options = [
        {c for c in colors if _sky_only_inner(tables, outfit.pieces[i].slot, c)
         and (outfit.pieces[i].slot != "shoes" or _base_shoe_color_allowed(c, is_winter))}
        for i, colors in zip(order, choices)
    ]
    footwear_opposites = {
        "shoes": tuple(i for i, p in enumerate(outfit.pieces) if p.slot == "bottom"),
        "bottom": tuple(i for i, p in enumerate(outfit.pieces) if p.slot == "shoes"),
    }

    visible_masks = [sum(color_bits[c] for c in colors) for colors in visible_options]

    @lru_cache(maxsize=config.COLOR_PAIR_CACHE_MAX_ENTRIES)
    def compatible_mask(step: int, previous_step: int, previous_color: str) -> int:
        """R1~R3 · R7: 앞 조각의 색과 맞는 현재 조각의 색 집합을 구한다."""
        current = outfit.pieces[order[step]]
        previous = outfit.pieces[order[previous_step]]
        return sum(color_bits[c] for c in visible_options[step]
                   if pair_allows(current.slot, c, current.item.name,
                                  previous.slot, previous_color, previous.item.name))

    def colors_from_mask(mask: int) -> set[str]:
        """비트 집합에서 기존 판정 함수에 전달할 색 이름 집합을 만든다."""
        colors = set()
        while mask:
            bit = mask & -mask
            colors.add(bit_colors[bit])
            mask ^= bit
        return colors

    @lru_cache(maxsize=config.COLOR_PAIR_CACHE_MAX_ENTRIES)
    def color_count_ok(mask: int) -> bool:
        """R6의 완화 조건까지 기존 함수로 검사한다."""
        return _color_count_ok(tables, colors_from_mask(mask))

    @lru_cache(maxsize=config.COLOR_PAIR_CACHE_MAX_ENTRIES)
    def basic_families_ok(mask: int) -> bool:
        """T-115의 기본색 계열과 클래식 대비를 확인한다."""
        return _basic_families_ok(tables, colors_from_mask(mask))

    exposed_slots = tuple(_is_exposed_piece(piece) for piece in outfit.pieces)
    warm_mask = sum(bit for c, bit in color_bits.items() if c in config.WARM_TONE_BASE_COLORS)
    signature_positions = _signature_positions(outfit)
    signature_indices = tuple(map(signature_positions.get, config.COLOR_SIGNATURE_SLOTS))
    same_outer_idx = signature_positions.get("outer")
    same_top_idx = signature_positions.get("top")
    same_dress_idx = signature_positions.get("dress")
    same_top_layers = tuple(i for i, p in enumerate(outfit.pieces)
                            if p.slot == "top" and config.SAME_COLOR_COUNTS_TOP_LAYERS)
    core_bottom_indices = tuple(i for i, p in enumerate(outfit.pieces) if p.slot == "bottom")
    outer1_idx = next((i for i, p in enumerate(outfit.pieces)
                       if p.slot == "outer" and p.role != "outer2"),
                      next((i for i, p in enumerate(outfit.pieces)
                            if p.slot == "outer"), None))
    top_outer_idx = next((i for i, p in enumerate(outfit.pieces)
                          if p.slot == "top" and p.role == "top2"),
                         next((i for i, p in enumerate(outfit.pieces)
                               if p.slot in ("top", "dress")), None))
    topmost_upper_idx = _find_topmost_upper_index(outfit)
    scarf_excluded_off = config.WINTER_EXCLUDED_PASTELS | {"머스타드"}
    chosen: list[str | None] = [None] * len(outfit.pieces)
    visible: list[tuple[int, str]] = []
    results: list[Outfit] = []
    seen_signatures: set[tuple] = set()
    seen_outer_top: set[tuple[str | None, str | None]] = set()
    outer_counts: dict[str | None, int] = {}
    slot_color_counts: dict[str, dict[str, int]] = {}
    strict_ot = True
    base_lock = not config.ENABLE_PERSONAL_COLOR
    nodes = 0
    max_nodes = config.MAX_COLOR_NODES_PER_SHAPE
    visits = 0
    max_visits = config.MAX_COLOR_VISITS_PER_SHAPE

    avoid_same = False      # True면 같은 색이 겹친 변형을 버린다 (T-53 — 1차 시도)

    def same_color() -> bool:
        """완성한 색에서 T-53 동색 조건을 확인한다."""
        if same_outer_idx is not None:
            outer = chosen[same_outer_idx]
            upper = chosen[same_top_idx] if same_top_idx is not None else None
            if not upper and same_dress_idx is not None:
                upper = chosen[same_dress_idx]
            if outer and outer == upper:
                return True
        if len(same_top_layers) == 2:
            first, second = same_top_layers
            return bool(chosen[first] and chosen[first] == chosen[second])
        if len(same_top_layers) > 2:
            colors = [chosen[i] for i in same_top_layers if chosen[i]]
            return len(colors) >= 2 and len(set(colors)) == 1
        return False

    def walk(step: int, used_mask: int = 0, visible_mask: int = 0,
             basic_mask: int = 0,
             core_mask: int = 0, layer_mask: int = 0, exposed_mask: int = 0) -> None:
        """칸을 하나씩 채워 가며 R1~R9 · 3색 팔레트 잠금을 지키는 색 조합 풀을 모은다."""
        nonlocal nodes, visits
        if (len(results) >= pool_limit
                or nodes >= max_nodes
                or visits >= max_visits):
            return
        visits += 1
        # T-114: (겉 아우터 색, 겉 상의 색)이 이미 결정됐고 중복이면 하위 가지를 즉시 조기 가지치기
        if strict_ot and seen_outer_top:
            cur_o1 = chosen[outer1_idx] if outer1_idx is not None else None
            cur_t = chosen[top_outer_idx] if top_outer_idx is not None else None
            o_ready = outer1_idx is None or cur_o1 is not None
            t_ready = top_outer_idx is None or cur_t is not None
            if o_ready and t_ready and (cur_o1, cur_t) in seen_outer_top:
                return
        if step == len(order):
            nodes += 1
            # T-53: 방문·완성 예산을 그대로 쓰고, 동색이면 색 묶음 생성 전에 끝낸다.
            if avoid_same and same_color():
                return
            colors = tuple(chosen)
            sig = tuple(colors[i] if i is not None else None for i in signature_indices)
            if sig in seen_signatures:
                return                      # 색 묶음이 같은 변형은 버린다 (T-17)
            ot_pair = _outer_top_pair(outfit, colors)
            if strict_ot and ot_pair in seen_outer_top:
                return
            checked = check_outfit_colors(tables, outfit, colors,
                                          sex=sex, season=season, temp_min=temp_min)
            if checked is None:
                return
            reasons, challenges = checked
            seen_signatures.add(sig)
            seen_outer_top.add(ot_pair)
            outer_counts[ot_pair[0]] = outer_counts.get(ot_pair[0], 0) + 1
            for piece_i, col_i in zip(outfit.pieces, colors):
                if col_i is not None and piece_i.slot in ("outer", "top", "dress", "bottom", "shoes"):
                    sc = slot_color_counts.setdefault(piece_i.slot, {})
                    sc[col_i] = sc.get(col_i, 0) + 1
            pc_hits = count_pc_hits(tables, outfit, colors, strong,
                                    skin=skin, personal_color=personal_color)
            results.append(replace(
                outfit,
                colors=colors,
                challenge_count=challenges,
                pc_recommend_count=pc_hits,
                reasons=outfit.reasons + tuple(dict.fromkeys(reasons)) + (
                    f"퍼스널컬러 '추천' 색 {pc_hits}칸 (P3 · P6)",)))
            return

        index = order[step]
        piece = outfit.pieces[index]
        role_kind = role_of[index]
        raw = ([c for c in choices[step] if c not in scarf_excluded_off]
               if role_kind == "scarf" else choices[step])

        is_core_role = role_kind in ("core_primary", "core_secondary")
        is_layer_role = role_kind == "layer"
        is_exposed = exposed_slots[index]
        core_and_layer = core_mask | layer_mask
        is_warm = bool(core_and_layer & warm_mask)
        bridge_list = config.WARM_BRIDGE_NEUTRALS if is_warm else config.COOL_BRIDGE_NEUTRALS
        scarf_hat_fallbacks = (config.SCARF_HAT_WARM_FALLBACKS if is_warm
                               else config.SCARF_HAT_COOL_FALLBACKS)

        if base_lock:
            exposed_full = exposed_mask.bit_count() >= config.MAX_EXPOSED_BASE_COLORS
            bridges_used = layer_mask & ~core_mask
            filtered_raw: list[str] = []
            for c in raw:
                bit = color_bits[c]
                if is_exposed and exposed_full and not (bit & exposed_mask):
                    continue
                if role_kind == "layer":
                    if not (bit & core_mask):
                        if c not in bridge_list:
                            continue
                        if bridges_used and not (bit & bridges_used):
                            continue
                elif role_kind in ("scarf", "hat"):
                    if not (bit & core_and_layer) and c not in scarf_hat_fallbacks:
                        continue
                elif role_kind == "gloves":
                    pass  # T-120: 장갑은 item_base_colors 범위 내에서 최다 비중 색을 상속
                elif role_kind == "shoes":
                    if not (bit & core_and_layer) and c not in config.SHOE_BASE_STABLE_COLORS:
                        continue
                filtered_raw.append(c)
            raw = filtered_raw

        # T-114 · T-118 · T-120: 아우터 안 이너 top 흰색 최우선, 장갑 최다 비중 색 상속, 소품 복제 우선
        sc_map = slot_color_counts.get(piece.slot)
        is_inner_under_outer = (
            outfit.has_outer
            and piece.slot == "top"
            and (not top_has_top2 or piece.role != "top2")
            and not config.ENABLE_PERSONAL_COLOR
        )
        if is_inner_under_outer:
            avoid_match = {
                chosen[i] for i in (outer1_idx, top_outer_idx)
                if i is not None and chosen[i] is not None and i != index
            }
            outer_c = chosen[outer1_idx] if outer1_idx is not None else None
            bottom_c = next((chosen[i] for i in core_bottom_indices if chosen[i] is not None), None)
            is_warm_ob = (
                outer_c in config.WARM_TONE_BASE_COLORS
                or bottom_c in config.WARM_TONE_BASE_COLORS
            )
            is_dark_chic = outer_c in ("검정", "차콜") and bottom_c in ("검정", "차콜")

            def _inner_top_key(c: str) -> tuple:
                same_pen = 1 if c in avoid_match else 0
                if is_warm_ob:
                    tone_p = 0 if c == "흰색" else (1 if c in ("아이보리", "오트밀", "크림") else 2)
                elif is_dark_chic:
                    tone_p = 0 if c == "흰색" else (1 if c in ("검정", "차콜") else 2)
                else:
                    tone_p = 0 if c == "흰색" else 1
                bridge_p = (0, bridge_list.index(c)) if c in bridge_list else (1, 0)
                seen_p = 1 if sc_map and sc_map.get(c, 0) > 0 else 0
                return (same_pen, tone_p, seen_p, bridge_p)

            ordered_choices = sorted(raw, key=_inner_top_key)
        elif role_kind == "gloves":
            ordered_choices = _gloves_ordered_colors(outfit, chosen, raw, is_warm)
        elif base_lock and role_kind == "layer":
            avoid_match = {
                chosen[i] for i in (outer1_idx, top_outer_idx)
                if i is not None and chosen[i] is not None and i != index
            }
            ordered_choices = sorted(
                raw,
                key=lambda c: (
                    1 if c in avoid_match else 0,
                    (0, bridge_list.index(c)) if c in bridge_list else (1, 0),
                    1 if sc_map and sc_map.get(c, 0) > 0 else 0,
                ),
            )
        elif base_lock and role_kind == "scarf":
            topmost_c = chosen[topmost_upper_idx] if topmost_upper_idx is not None else None
            scarf_table_ok = set(config.SCARF_ALLOWED_BY_UPPER_COLOR.get(topmost_c, ())) | {"검정", "차콜"}
            ordered_choices = sorted(
                raw,
                key=lambda c: (
                    0 if (color_bits[c] & core_and_layer and c in scarf_table_ok)
                    else (1 if color_bits[c] & core_and_layer else 2),
                    0 if c in scarf_table_ok else 1,
                    scarf_hat_fallbacks.index(c) if c in scarf_hat_fallbacks else 99,
                ),
            )
        elif base_lock and role_kind in ("hat", "other"):
            ordered_choices = sorted(
                raw,
                key=lambda c: (
                    0 if color_bits[c] & core_and_layer else 1,
                    scarf_hat_fallbacks.index(c)
                    if role_kind == "hat" and c in scarf_hat_fallbacks else 99,
                ),
            )
        else:
            unused_fresh = []
            unused_seen = []
            reused = []
            for c in raw:
                hidden = (
                    c in config.INNER_EXEMPT_COLORS
                    and ((piece.slot == "inner" and (temp_min is None or temp_min <= config.HIDDEN_INNER_MAX_TEMP))
                         or (piece.slot == "top" and top_has_top2 and piece.role != "top2"
                             and temp_min is not None and temp_min <= config.HIDDEN_INNER_MAX_TEMP))
                )
                if not hidden and color_bits[c] & used_mask:
                    reused.append(c)
                elif sc_map and sc_map.get(c, 0) > 0:
                    unused_seen.append(c)
                else:
                    unused_fresh.append(c)
            ordered_choices = unused_fresh + unused_seen + reused

        # T-116 · T-122: 신발 4대 배색 법칙 + 미출현 신발 색 우선 회전(겨울 검정 과집중 해소)
        if piece.slot == "shoes":
            cur_uppers, cur_bottom = _extract_upper_bottom(outfit, tuple(chosen))
            tier_ext: list[str] = []
            tier_anchor: list[str] = []
            tier_mid: list[str] = []
            tier_bright: list[str] = []
            for sc_name in ordered_choices:
                s_rule = shoe_rule(tables, sc_name, bottom_color=cur_bottom,
                                   upper_colors=cur_uppers, shoe_name=piece.item.name)
                if s_rule in ("bottom_ext", "sandwich"):
                    tier_ext.append(sc_name)
                elif s_rule in ("dark_anchor", "light_breaker"):
                    tier_anchor.append(sc_name)
                elif _is_floating_bright_shoe(tables, sc_name, s_rule):
                    tier_bright.append(sc_name)
                else:
                    tier_mid.append(sc_name)
            main_shoes = tier_ext + tier_anchor + tier_mid
            if sc_map:
                main_shoes = (
                    [c for c in main_shoes if sc_map.get(c, 0) == 0]
                    + [c for c in main_shoes if sc_map.get(c, 0) > 0]
                )
            ordered_choices = main_shoes + tier_bright

        allowed_here = slot_options[step]
        visible_here = visible_options[step]
        opposites = footwear_opposites.get(piece.slot, ())
        conflicting_shoe_colors = {chosen[i] for i in opposites} if opposites else ()
        is_core_slot = piece.slot in ("outer", "top", "dress", "bottom")
        # R1~R3 · R7: 순서·방문 상한은 유지하고 기존 검사에서 탈락할 색만 가린다.
        pair_mask = visible_masks[step]
        for previous_step, previous_color in visible:
            if not pair_mask:
                break
            pair_mask &= compatible_mask(step, previous_step, previous_color)
        for color in ordered_choices:
            if (strict_ot and piece.slot == "outer" and piece.role != "outer2"
                    and outer_counts.get(color, 0) >= 2):
                continue
            if color not in allowed_here:
                continue
            if color in conflicting_shoe_colors and bottom_shoe_same_color_conflict(color, color):
                continue

            bit = color_bits[color]
            next_visible = visible_mask
            next_basic = basic_mask
            is_visible = color in visible_here
            if is_visible:
                if not (pair_mask & bit):
                    continue
                # R4는 같은 색을 두 칸에 쓰는 경우도 포인트 둘로 센다.
                if bit & point_colors_mask and visible_mask & point_colors_mask:
                    continue
                next_visible |= bit
                if (next_visible.bit_count() > config.MAX_BASE_COLORS
                        and not color_count_ok(next_visible)):
                    continue
                if is_core_slot:
                    next_basic |= bit & basic_colors_mask
                    if (next_basic.bit_count() > config.MAX_BASE_CHROMATIC_FAMILIES
                            and not basic_families_ok(next_basic)):
                        continue

            chosen[index] = color
            if is_visible:
                visible.append((step, color))
            walk(step + 1, used_mask | bit, next_visible, next_basic,
                 core_mask | bit if is_core_role else core_mask,
                 layer_mask | bit if is_layer_role else layer_mask,
                 exposed_mask | bit if is_exposed else exposed_mask)
            if is_visible:
                visible.pop()
            chosen[index] = None
            if (len(results) >= pool_limit
                    or nodes >= max_nodes
                    or visits >= max_visits):
                return

    # T-53 · T-114 · T-118: 같은 색 겹침 회피 · 3색 팔레트 잠금을 우선하고, 불가피할 때만 완화한다.
    lock_modes = (True, False) if not config.ENABLE_PERSONAL_COLOR else (False,)
    for lock_on in lock_modes:
        base_lock = lock_on
        for avoid in ((True, False) if config.SAME_COLOR_PREFER_RECOLOR else (False,)):
            avoid_same = avoid
            results.clear()
            seen_signatures.clear()
            seen_outer_top.clear()
            outer_counts.clear()
            slot_color_counts.clear()
            strict_ot = True
            nodes = 0
            visits = 0
            walk(0)
            if len(results) < limit and visits < max_visits // 2:
                strict_ot = False
                nodes = 0
                walk(0)
            if results:
                break
        if results:
            break
    return _select_diverse_pool(tables, outfit, results, limit)


def count_challenges(outfit: Outfit) -> int:
    """'도전'으로 남은 색 쌍 수 (T-24로 올라간 쌍은 세지 않는다)."""
    return outfit.challenge_count


def count_pc_recommend(outfit: Outfit) -> int:
    """퍼스널컬러 '추천' 색이 들어간 칸 수 (정렬 6기준 · T-34가 칸 단위로 센 값).

    5단계가 세어 둔 값을 그대로 읽는다 — 이유 문구를 다시 읽어 세면 문구가 바뀔 때
    조용히 0이 된다 (T-24에서 실제로 겪었다).
    """
    return outfit.pc_recommend_count


def check_base_tee_colors(
    tables: Tables,
    outfit: Outfit,
    *,
    sex: str = "공용",
    season: str | None = None,
    temp_min: int | None = None,
    styles: tuple[str, ...] = (),
    slot_style: str | None = None,
    request_season: str | None = None,
) -> tuple[list[str], int] | None:
    """T-97: 명시한 기본 속티만 제외하고 나머지 기존 색 규칙을 그대로 검사한다."""
    indices = [i for i, p in enumerate(outfit.pieces) if p.role != config.BASE_TEE_ROLE]
    remaining = replace(outfit, pieces=tuple(outfit.pieces[i] for i in indices),
                        colors=tuple(outfit.color_at(i) for i in indices))
    point_index = next((i for i, p in enumerate(remaining.pieces)
                        if p.slot in config.POINT_SLOTS
                        and remaining.color_at(i) == outfit.point_color), None) if outfit.point_color else None
    return check_outfit_colors(
        tables, remaining, remaining.colors,
        point_index=point_index, sex=sex, season=season, temp_min=temp_min,
        styles=styles, slot_style=slot_style, request_season=request_season,
    )
