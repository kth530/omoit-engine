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

from dataclasses import replace

from . import config
from .load import Tables
from .outfit import Outfit, Piece

# 퍼스널컬러 판정
PC_RECOMMEND, PC_NEUTRAL, PC_AVOID = "추천", "무난", "피하기"

# 색 짝 판정 중 쓰는 것 (R1: 보류 · 금지는 안 씀)
USABLE_GRADES = ("추천", "도전")


def is_denim_blue(item_name: str | None, chosen: str | None) -> bool:
    """T-24: 데님 팬츠에 청색 계열(연청 · 진청)을 입힌 칸인가.

    데님 재킷은 대상이 아니다 (01 '무신사 근거'에서 진청 8.3% · 연청 4.2%).
    """
    if not item_name or chosen is None:
        return False
    return (item_name in config.DENIM_BUMP_ITEMS
            and chosen in config.DENIM_BLUE_COLORS)


def effective_grade(tables: Tables, color_a: str, item_a: str | None,
                    color_b: str, item_b: str | None) -> str | None:
    """색 짝 판정. 데님 팬츠의 청색 계열이면 한 단계 올려서 본다 (T-24).

    도전 → 추천 · 보류 → 도전 · 금지는 그대로. 03 색 짝 표는 색만 보고 판정해서
    '청바지는 청색'이라는 아이템 사정이 안 들어가 있다
    (01 '무신사 근거' 데님 팬츠: 진청 23.9% + 연청 14.6% = 38.5% > 검정 26.2%).

    짝이 반소매 · 긴소매 티셔츠면 올리지 않는다 — 03 '조건'의 흰색–연청 ·
    흰색–진청이 '흰티보다 셔츠로'라서, 티셔츠와의 쌍은 표 판정을 그대로 쓴다.
    """
    grade = tables.pair_grade(color_a, color_b)
    if grade is None or grade == "금지":
        return grade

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


def allowed_colors(tables: Tables, palettes, piece: Piece) -> tuple[str, ...]:
    """R9: 그 아이템의 주력 색 ∩ 칸 허용 색. 너무 좁으면 주력 색 전체 (T-13).

    고르는 순서는 **주력 색 순서**다 (T-23 · R9 · 01 '안내': 주력 색은 많이 팔리는
    색부터 = '이 색부터 추천'). 02 '색 배치' 하의의 '어두운 쪽 우선'은 쓰지 않는다.
    """
    palette = palettes.get(piece.slot, ())
    main = piece.item.main_colors
    narrowed = tuple(c for c in main if c in palette)
    if len(narrowed) <= config.SLOT_COLOR_MIN_CHOICES:
        return main
    return narrowed


# ------------------------------------------------------------- 퍼스널컬러

def pc_grade(tables: Tables, color: str, *, skin: str, personal_color: str) -> str:
    """P1 · P2: 둘 다 있으면 4계절 표만, 모르면 피부 밝기 표."""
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


def check_outfit_colors(tables: Tables, outfit: Outfit,
                        colors: tuple[str | None, ...], *,
                        point_index: int | None = None) -> tuple[list[str], int] | None:
    """R1 ~ R8을 확인한다. 통과하면 (이유 목록, '도전' 쌍 수), 걸리면 None.

    colors는 outfit.pieces와 같은 순서다 (T-22).
    '도전' 수는 **서로 다른 색 쌍**으로 센다 (T-32). 03 색조합표가 판정하는 건
    색 쌍이지 아이템 쌍이 아니다 — 아이템 쌍마다 세면 겹쳐 입을수록 같은 색 조합이
    중복으로 벌점을 받아 두 겹 · 덧입기 코디가 체계적으로 불리해진다.

    `point_index`는 포인트 색을 넣은 조각 자리다. 그 자리와 묶이는 쌍에는 R3(방향)을
    적용하지 않는다 (T-39) — 03 '조건'의 방향은 상의 · 하의 · 아우터를 보고 쓴 것이라
    소품에 그대로 걸면 늘 막힌다.
    """
    reasons: list[str] = []
    challenge_pairs: set[frozenset] = set()
    worn = [(p.slot, colors[i], p.item.name) for i, p in enumerate(outfit.pieces)
            if i < len(colors) and colors[i] is not None]
    point_color = (colors[point_index] if point_index is not None
                   and point_index < len(colors) else None)

    # R5
    for slot, chosen, _name in worn:
        if not _sky_only_inner(tables, slot, chosen):
            return None

    # R1 · R2 · R3 — 메인 칸끼리 (신발 · 레그웨어는 R8 · T-16으로 따로)
    main = [row for row in worn if row[0] not in COLOR_COUNT_EXEMPT]
    for i, (slot_a, color_a, item_a) in enumerate(main):
        for slot_b, color_b, item_b in main[i + 1:]:
            if color_a == color_b:
                # R7: 같은 색은 무채색만 (03 조합표 대각선은 판정이 없다)
                upper, lower = ("top", "dress", "outer"), ("bottom",)
                if ((slot_a in upper and slot_b in lower)
                        or (slot_b in upper and slot_a in lower)):
                    if not _is_neutral(tables, color_a):
                        return None
                continue
            table_grade = tables.pair_grade(color_a, color_b)
            grade = effective_grade(tables, color_a, item_a, color_b, item_b)
            if grade is None or grade not in USABLE_GRADES:
                return None
            skip_direction = (config.POINT_SKIP_DIRECTION and point_color is not None
                              and point_color in (color_a, color_b))
            if not skip_direction and not direction_ok(tables, color_a, slot_a,
                                                       color_b, slot_b):
                return None
            if grade == "도전":
                challenge_pairs.add(frozenset({color_a, color_b}))
            if grade != table_grade:
                reasons.append(f"색 짝 {color_a}–{color_b}: 표 {table_grade} → "
                               f"{grade} (데님 청색 계열이라 한 단계 올림, T-24)")
            else:
                reasons.append(f"색 짝 {color_a}–{color_b} '{grade}'")

    # R4: 포인트 색은 한 칸만
    if sum(1 for _, c, _ in main if _is_point(tables, c)) > 1:
        return None

    # R6: 신발 전부 + 이너 흰색을 빼고 3색 이하 (T-15).
    # 포인트 색도 뺀다 (T-41) — 안 빼면 이미 3색인 코디에 포인트를 넣을 수 없다.
    inner_name = inner_top_name(outfit)
    counted = {c for slot, c, name in worn
               if slot not in COLOR_COUNT_EXEMPT
               and _color_counts(slot, name, c, inner_name)}
    if config.POINT_EXEMPT_FROM_COLOR_COUNT and point_color is not None:
        counted -= {point_color}
    if len(counted) > 3:
        return None

    # R8: 신발은 하의 · 아우터와 같은 색이거나 기본 신발 색 (D-08 · T-07)
    base_colors = {c for slot, c, _ in worn if slot in ("bottom", "outer")}
    for i, piece in enumerate(outfit.pieces):
        if piece.slot != "shoes" or i >= len(colors) or colors[i] is None:
            continue
        if colors[i] in config.SHOE_BASE_COLORS or colors[i] in base_colors:
            continue
        return None

    return reasons, len(challenge_pairs)


def signature(outfit: Outfit, colors: tuple[str | None, ...]) -> tuple:
    """T-17 색 묶음 — 아우터 · 상의(원피스) · 하의 색.

    상의가 두 장이면 **겉 상의** 색으로 센다 (T-43) — 밖에서 보이는 쪽이 그 코디의
    색 인상이다. 속 상의 색만 다른 변형을 '다른 묶음'으로 보면 세 벌이 겉보기로는
    같은 색이 될 수 있다.
    """
    by_slot: dict[str, str | None] = {}
    for i, piece in enumerate(outfit.pieces):
        if piece.slot not in config.COLOR_SIGNATURE_SLOTS:
            continue
        outer_top = (config.COLOR_SIGNATURE_USES_OUTER_TOP
                     and piece.slot == "top" and piece.role == "top2")
        if piece.slot in by_slot and not outer_top:
            continue
        by_slot[piece.slot] = colors[i] if i < len(colors) else None
    return tuple(by_slot.get(slot) for slot in config.COLOR_SIGNATURE_SLOTS)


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
    sig = dict(zip(config.COLOR_SIGNATURE_SLOTS, signature(outfit, colors)))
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


def _color_counts(slot: str, item_name: str, color: str,
                  inner_name: str | None) -> bool:
    """이 조각 색을 R6의 '3색 이하'에 세나 (T-15 · T-65)."""
    if color != "흰색":
        return True
    return not (slot == "inner" or (inner_name is not None and item_name == inner_name))


def _can_add(tables: Tables, slot: str, chosen_color: str, item_name: str,
             placed: list[tuple[str, str, str]],
             inner_name: str | None = None) -> bool:
    """색 하나를 더 놓아도 R1~R7이 아직 살아 있나 (가지치기용).

    잎에서만 검사하면 경우의 수가 너무 커진다 — 놓을 때마다 확인한다.
    마지막 검사는 check_outfit_colors가 다시 한 번 전체로 한다.
    """
    if not _sky_only_inner(tables, slot, chosen_color):
        return False
    if slot in COLOR_COUNT_EXEMPT:
        return True

    main = [(s, c, n) for s, c, n in placed if s not in COLOR_COUNT_EXEMPT]

    # R4: 포인트 색은 한 칸만
    if _is_point(tables, chosen_color):
        if any(_is_point(tables, c) for _, c, _ in main):
            return False

    # R6: 신발 전부 + 이너 · 안쪽 상의 흰색을 뺀 색 수가 3색 이하 (T-15 · T-65)
    counted = {c for s, c, n in main if _color_counts(s, n, c, inner_name)}
    if _color_counts(slot, item_name, chosen_color, inner_name):
        counted.add(chosen_color)
    if len(counted) > 3:
        return False

    # R1 · R2 · R3 · R7
    for other_slot, other_color, other_item in main:
        if other_color == chosen_color:
            upper, lower = ("top", "dress", "outer"), ("bottom",)
            if ((slot in upper and other_slot in lower)
                    or (other_slot in upper and slot in lower)):
                if not _is_neutral(tables, chosen_color):
                    return False
            continue
        grade = effective_grade(tables, chosen_color, item_name,
                                other_color, other_item)
        if grade not in USABLE_GRADES:
            return False
        if not direction_ok(tables, chosen_color, slot, other_color, other_slot):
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


def point_variants(tables: Tables, outfit: Outfit, *, skin: str, personal_color: str,
                   limit: int | None = None) -> list[Outfit]:
    """색을 다 입힌 코디에 **포인트 색 한 칸**을 넣은 변형들 (T-38 ~ T-40).

    기본 코디는 그대로 두고 변형을 따로 만든다 — 기존 후보를 밀어내지 않게
    (T-35에서 배운 것). 7단계가 `point_color`를 보고 1순위에 올릴지 정한다.

    고르는 순서: 강조색(버건디 · 하늘) 먼저, 그다음 얼굴에 가까운 칸부터
    (`POINT_ITEMS` 순서 = 목도리 · 비니 · 볼캡).
    """
    if not config.POINT_ENABLED or outfit.point_color:
        return []
    limit = config.MAX_POINT_VARIANTS_PER_OUTFIT if limit is None else limit
    strong = pc_strong_slots(outfit)

    # 이미 옷에 쓰인 색은 포인트가 아니다 (아우터가 브라운인데 목도리도 브라운이면
    # 톤온톤이지 포인트가 아니다). 신발 · 레그웨어 색은 R8 · T-16으로 따로 보니 뺀다.
    worn = {c for i, c in enumerate(outfit.colors)
            if c is not None and i < len(outfit.pieces)
            and outfit.pieces[i].slot not in COLOR_COUNT_EXEMPT}

    tries: list[tuple[int, int, int, str]] = []
    for index, piece in enumerate(outfit.pieces):
        if piece.slot not in config.POINT_SLOTS:
            continue
        for color in point_colors(tables, piece):
            if color == outfit.color_at(index) or color in worn:
                continue
            # 목도리는 퍼스널컬러 칸이다 (T-06) — '피하기' 색만 뺀다 (T-39)
            if (config.POINT_PC_DROP_AVOID_ONLY and piece.slot in strong
                    and pc_grade(tables, color, skin=skin,
                                 personal_color=personal_color) == PC_AVOID):
                continue
            group = config.POINT_COLOR_GROUPS.index(tables.colors[color]["group"])
            tries.append((group, config.POINT_ITEMS.index(piece.item.name), index, color))
    tries.sort()

    out: list[Outfit] = []
    for _group, _slot_rank, index, color in tries:
        piece = outfit.pieces[index]
        colors = tuple(color if i == index else c for i, c in enumerate(outfit.colors))
        checked = check_outfit_colors(tables, outfit, colors, point_index=index)
        if checked is None:
            continue
        reasons, challenges = checked
        kept = [r for r in reasons if color in r]        # 포인트 색이 든 색 짝만
        out.append(replace(
            outfit,
            colors=colors,
            challenge_count=challenges,
            pc_recommend_count=count_pc_hits(tables, outfit, colors, strong,
                                             skin=skin, personal_color=personal_color),
            point_color=color,
            reasons=outfit.reasons + tuple(dict.fromkeys(kept)) + (
                f"{piece.item.display_name}에 포인트 색 {color} (소품 한 칸만 · T-38)",)))
        if len(out) >= limit:
            break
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


def apply(tables: Tables, outfit: Outfit, *, skin: str, personal_color: str,
          palettes=None, limit: int = 4) -> list[Outfit]:
    """한 벌 하나에 색을 입힌 결과들 (앞쪽이 더 나은 색). 못 입히면 빈 목록.

    T-17 · A1-ⓐ: 변형은 **색 묶음(아우터 · 상의 · 하의)이 서로 다른 것**만 남긴다.
    그전에는 깊이 우선 탐색이 마지막 칸부터 되짚어서 변형 N개가 신발 · 모자 색만
    달랐고, 하의 색이 한 번도 안 바뀌었다.
    """
    palettes = palettes or slot_palettes(tables)
    strong = pc_strong_slots(outfit)

    # 칸 순서: 얼굴 가까운 칸부터 (P3 · P5)
    order = sorted(
        range(len(outfit.pieces)),
        key=lambda i: (0 if outfit.pieces[i].slot in strong else 1,
                       ("outer", "top", "dress", "acc", "inner", "bottom",
                        "hat", "legwear", "shoes").index(outfit.pieces[i].slot)))

    # T-65: 상의 두 겹의 **안쪽** 상의 (겉 상의가 따로 있는 경우)
    inner_name = inner_top_name(outfit)
    inner_tops = set()
    if config.TOP_LAYER_INNER_PREFERS_LIGHT:
        tops = [i for i, p in enumerate(outfit.pieces) if p.slot == "top"]
        if any(outfit.pieces[i].role == "top2" for i in tops):
            inner_tops = {i for i in tops if outfit.pieces[i].role != "top2"}

    def options(piece: Piece, index: int = -1) -> list[str]:
        """그 자리에 쓸 수 있는 색을 고를 순서대로 (얼굴 가까운 칸은 퍼컬 먼저)."""
        colors = list(allowed_colors(tables, palettes, piece))
        if index in inner_tops:
            # T-65: 밝은 색을 앞으로 (같은 진하기 안에서는 주력 색 순서 그대로)
            colors.sort(key=lambda c: 0 if tables.colors.get(c, {}).get(
                "lightness") == "밝음" else 1)
        if piece.slot in strong:
            # P3: '피하기'는 빼고 '추천'을 먼저 (같은 판정 안에서는 주력 색 순서 그대로)
            colors = [c for c in colors
                      if pc_grade(tables, c, skin=skin,
                                  personal_color=personal_color) != PC_AVOID] or colors
            colors.sort(key=lambda c: _pc_order(tables, c, skin=skin,
                                                personal_color=personal_color))
        return colors

    choices = [options(outfit.pieces[i], i) for i in order]
    chosen: list[str | None] = [None] * len(outfit.pieces)
    placed: list[tuple[str, str, str]] = []
    results: list[Outfit] = []
    seen_signatures: set[tuple] = set()
    nodes = [0]

    avoid_same = [False]      # True면 같은 색이 겹친 변형을 버린다 (T-53 — 1차 시도)

    def walk(step: int) -> None:
        """칸을 하나씩 채워 가며 R1~R9를 다 지키는 색 조합을 모은다 (깊이 우선).

        색 묶음(T-17)이 이미 나온 것과 같으면 버린다 — 그러지 않으면 변형 N개가
        신발 · 모자 색만 다르게 나온다. 가지 수는 MAX_COLOR_NODES_PER_SHAPE로 막는다.
        """
        if len(results) >= limit or nodes[0] >= config.MAX_COLOR_NODES_PER_SHAPE:
            return
        if step == len(order):
            nodes[0] += 1
            colors = tuple(chosen)
            sig = signature(outfit, colors)
            if sig in seen_signatures:
                return                      # 색 묶음이 같은 변형은 버린다 (T-17)
            if avoid_same[0] and same_color_hits(outfit, colors):
                return                      # T-53: 먼저 색을 바꿔 본다
            checked = check_outfit_colors(tables, outfit, colors)
            if checked is None:
                return
            reasons, challenges = checked
            seen_signatures.add(sig)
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
        for color in choices[step]:
            if not _can_add(tables, piece.slot, color, piece.item.name, placed,
                            inner_name):
                continue
            chosen[index] = color
            placed.append((piece.slot, color, piece.item.name))
            walk(step + 1)
            placed.pop()
            chosen[index] = None
            if len(results) >= limit or nodes[0] >= config.MAX_COLOR_NODES_PER_SHAPE:
                return

    # T-53: 같은 색이 겹치지 않는 색 조합을 **먼저** 찾는다. 하나도 없으면
    # (한파처럼 쓸 색이 적은 날) 그때만 같은 색인 채로 둔다 — 그래야 코디 자체가
    # 밀려나지 않고 색만 바뀐다 (상황 4 · 11 검수).
    for avoid in ((True, False) if config.SAME_COLOR_PREFER_RECOLOR else (False,)):
        avoid_same[0] = avoid
        results.clear()
        seen_signatures.clear()
        nodes[0] = 0
        walk(0)
        if results:
            break
    return results


def count_challenges(outfit: Outfit) -> int:
    """'도전'으로 남은 색 쌍 수 (T-24로 올라간 쌍은 세지 않는다)."""
    return outfit.challenge_count


def count_pc_recommend(outfit: Outfit) -> int:
    """퍼스널컬러 '추천' 색이 들어간 칸 수 (정렬 6기준 · T-34가 칸 단위로 센 값).

    5단계가 세어 둔 값을 그대로 읽는다 — 이유 문구를 다시 읽어 세면 문구가 바뀔 때
    조용히 0이 된다 (T-24에서 실제로 겪었다).
    """
    return outfit.pc_recommend_count


def check_base_tee_colors(tables: Tables, outfit: Outfit) -> tuple[list[str], int] | None:
    """T-97: 명시한 기본 속티만 제외하고 나머지 기존 색 규칙을 그대로 검사한다."""
    indices = [i for i, p in enumerate(outfit.pieces) if p.role != config.BASE_TEE_ROLE]
    remaining = replace(outfit, pieces=tuple(outfit.pieces[i] for i in indices),
                        colors=tuple(outfit.color_at(i) for i in indices))
    point_index = next((i for i, p in enumerate(remaining.pieces)
                        if p.slot in config.POINT_SLOTS
                        and remaining.color_at(i) == outfit.point_color), None) if outfit.point_color else None
    return check_outfit_colors(tables, remaining, remaining.colors, point_index=point_index)
