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

from dataclasses import dataclass, replace

from . import config
from .load import Tables
from .outfit import Outfit, Piece

# 퍼스널컬러 판정
PC_RECOMMEND, PC_NEUTRAL, PC_AVOID = "추천", "무난", "피하기"

# 색 짝 판정 중 쓰는 것 (R1: 보류 · 금지는 안 씀)
USABLE_GRADES = ("추천", "도전")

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


# 02 '색 배치'가 '쓰는 색 역할'에 순서를 적어 둔 칸 (지금은 하의 '어두운 쪽 우선').
# slot_palettes가 그 순서로 정렬하고 allowed_colors가 그 순서를 쓴다.
ORDERED_SLOTS: set[str] = set()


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
        if "어두운 쪽 우선" in (row["color_role"] or ""):
            # 하의: 03 '색 목록'의 밝기 열로 어두운 색을 앞에 (02 '색 배치' 하의 역할)
            rank = {"어두움": 0, "중간": 1, "밝음": 2}
            found.sort(key=lambda c: rank.get(tables.colors[c]["lightness"], 1))
            ORDERED_SLOTS.add(slot)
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

    고르는 순서는 주력 색 순서다 (01 '안내': 주력 색은 많이 팔리는 색부터 =
    '이 색부터 추천'). 단 02 '색 배치'가 칸에 순서를 적어 둔 곳(하의 '어두운 쪽 우선')은
    그 순서를 따른다 — slot_palettes가 그렇게 정렬해 둔다.
    """
    palette = palettes.get(piece.slot, ())
    main = piece.item.main_colors
    narrowed = tuple(c for c in main if c in palette)
    if len(narrowed) <= config.SLOT_COLOR_MIN_CHOICES:
        return main
    if piece.slot in ORDERED_SLOTS:
        return tuple(sorted(narrowed, key=palette.index))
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
                        colors: tuple[str | None, ...]) -> list[str] | None:
    """R1 ~ R8을 확인한다. 통과하면 이유 목록, 걸리면 None.

    colors는 outfit.pieces와 같은 순서다 (T-22).
    """
    reasons: list[str] = []
    worn = [(p.slot, colors[i]) for i, p in enumerate(outfit.pieces)
            if i < len(colors) and colors[i] is not None]

    # R5
    for slot, chosen in worn:
        if not _sky_only_inner(tables, slot, chosen):
            return None

    # R1 · R2 · R3 — 메인 칸끼리 (신발 · 레그웨어는 R8 · T-16으로 따로)
    main = [(slot, chosen) for slot, chosen in worn if slot not in COLOR_COUNT_EXEMPT]
    for i, (slot_a, color_a) in enumerate(main):
        for slot_b, color_b in main[i + 1:]:
            if color_a == color_b:
                # R7: 같은 색은 무채색만 (03 조합표 대각선은 판정이 없다)
                upper, lower = ("top", "dress", "outer"), ("bottom",)
                if ((slot_a in upper and slot_b in lower)
                        or (slot_b in upper and slot_a in lower)):
                    if not _is_neutral(tables, color_a):
                        return None
                continue
            grade = tables.pair_grade(color_a, color_b)
            if grade is None or grade not in USABLE_GRADES:
                return None
            if not direction_ok(tables, color_a, slot_a, color_b, slot_b):
                return None
            reasons.append(f"색 짝 {color_a}–{color_b} '{grade}'")

    # R4: 포인트 색은 한 칸만
    if sum(1 for _, c in main if _is_point(tables, c)) > 1:
        return None

    # R6: 신발 전부 + 이너 흰색을 빼고 3색 이하 (T-15)
    counted = {c for slot, c in worn
               if slot not in COLOR_COUNT_EXEMPT and not (slot == "inner" and c == "흰색")}
    if len(counted) > 3:
        return None

    # R8: 신발은 하의 · 아우터와 같은 색이거나 기본 신발 색 (D-08 · T-07)
    base_colors = {c for slot, c in worn if slot in ("bottom", "outer")}
    for i, piece in enumerate(outfit.pieces):
        if piece.slot != "shoes" or i >= len(colors) or colors[i] is None:
            continue
        if colors[i] in config.SHOE_BASE_COLORS or colors[i] in base_colors:
            continue
        return None

    return reasons


def signature(outfit: Outfit, colors: tuple[str | None, ...]) -> tuple:
    """T-17 색 묶음 — 아우터 · 상의(원피스) · 하의 색."""
    by_slot: dict[str, str | None] = {}
    for i, piece in enumerate(outfit.pieces):
        if piece.slot in config.COLOR_SIGNATURE_SLOTS and piece.slot not in by_slot:
            by_slot[piece.slot] = colors[i] if i < len(colors) else None
    return tuple(by_slot.get(slot) for slot in config.COLOR_SIGNATURE_SLOTS)


# --------------------------------------------------------------- 색 입히기

@dataclass(frozen=True)
class Colored:
    outfit: Outfit
    colors: dict[str, str]              # 칸 코드 + 아이템 이름 → 색
    color_reasons: tuple[str, ...]
    challenge_count: int
    pc_recommend_count: int


def _can_add(tables: Tables, slot: str, chosen_color: str,
             placed: list[tuple[str, str]]) -> bool:
    """색 하나를 더 놓아도 R1~R7이 아직 살아 있나 (가지치기용).

    잎에서만 검사하면 경우의 수가 너무 커진다 — 놓을 때마다 확인한다.
    마지막 검사는 check_outfit_colors가 다시 한 번 전체로 한다.
    """
    if not _sky_only_inner(tables, slot, chosen_color):
        return False
    if slot in COLOR_COUNT_EXEMPT:
        return True

    main = [(s, c) for s, c in placed if s not in COLOR_COUNT_EXEMPT]

    # R4: 포인트 색은 한 칸만
    if _is_point(tables, chosen_color):
        if any(_is_point(tables, c) for _, c in main):
            return False

    # R6: 신발 전부 + 이너 흰색을 뺀 색 수가 3색 이하 (T-15)
    counted = {c for s, c in main if not (s == "inner" and c == "흰색")}
    if not (slot == "inner" and chosen_color == "흰색"):
        counted.add(chosen_color)
    if len(counted) > 3:
        return False

    # R1 · R2 · R3 · R7
    for other_slot, other_color in main:
        if other_color == chosen_color:
            upper, lower = ("top", "dress", "outer"), ("bottom",)
            if ((slot in upper and other_slot in lower)
                    or (other_slot in upper and slot in lower)):
                if not _is_neutral(tables, chosen_color):
                    return False
            continue
        grade = tables.pair_grade(chosen_color, other_color)
        if grade not in USABLE_GRADES:
            return False
        if not direction_ok(tables, chosen_color, slot, other_color, other_slot):
            return False
    return True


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

    def options(piece: Piece) -> list[str]:
        colors = list(allowed_colors(tables, palettes, piece))
        if piece.slot in strong:
            # P3: '피하기'는 빼고 '추천'을 먼저 (같은 판정 안에서는 주력 색 순서 그대로)
            colors = [c for c in colors
                      if pc_grade(tables, c, skin=skin,
                                  personal_color=personal_color) != PC_AVOID] or colors
            colors.sort(key=lambda c: _pc_order(tables, c, skin=skin,
                                                personal_color=personal_color))
        return colors

    choices = [options(outfit.pieces[i]) for i in order]
    chosen: list[str | None] = [None] * len(outfit.pieces)
    placed: list[tuple[str, str]] = []
    results: list[Outfit] = []
    seen_signatures: set[tuple] = set()
    nodes = [0]

    def walk(step: int) -> None:
        if len(results) >= limit or nodes[0] >= config.MAX_COLOR_NODES_PER_SHAPE:
            return
        if step == len(order):
            nodes[0] += 1
            colors = tuple(chosen)
            sig = signature(outfit, colors)
            if sig in seen_signatures:
                return                      # 색 묶음이 같은 변형은 버린다 (T-17)
            reasons = check_outfit_colors(tables, outfit, colors)
            if reasons is None:
                return
            seen_signatures.add(sig)
            pc_hits = sum(
                1 for i, piece in enumerate(outfit.pieces)
                if piece.slot in strong and colors[i] is not None
                and pc_grade(tables, colors[i], skin=skin,
                             personal_color=personal_color) == PC_RECOMMEND)
            results.append(replace(
                outfit,
                colors=colors,
                reasons=outfit.reasons + tuple(dict.fromkeys(reasons)) + (
                    f"퍼스널컬러 '추천' 색 {pc_hits}칸 (P3 · P6)",)))
            return

        index = order[step]
        piece = outfit.pieces[index]
        for color in choices[step]:
            if not _can_add(tables, piece.slot, color, placed):
                continue
            chosen[index] = color
            placed.append((piece.slot, color))
            walk(step + 1)
            placed.pop()
            chosen[index] = None
            if len(results) >= limit or nodes[0] >= config.MAX_COLOR_NODES_PER_SHAPE:
                return

    walk(0)
    return results


def count_challenges(outfit: Outfit) -> int:
    return sum(1 for r in outfit.reasons if "'도전'" in r)


def count_pc_recommend(outfit: Outfit) -> int:
    for reason in outfit.reasons:
        if reason.startswith("퍼스널컬러 '추천' 색 "):
            return int(reason.split("색 ")[1].split("칸")[0])
    return 0
