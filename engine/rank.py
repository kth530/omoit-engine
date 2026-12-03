"""7단계 — 정렬하고 코디 3개 고르기.

점수를 더하지 않고 **우선순위 순서대로 비교**한다 (engine-design 4장 · T-01).
앞 기준이 같을 때만 다음 기준을 본다. 작을수록 앞이다.

기준 순서는 config.RANK_KEYS에 있다. 바꾸면 이 파일의 score()와
docs/DECISIONS.md의 T-01을 같이 고친다.

3개를 고를 때 지키는 것:
- T-04 같은 상하의 조합 ID는 한 번만
- T-17 색 묶음(아우터 · 상의 · 하의)이 서로 같으면 안 됨
- T-19 신발은 가능하면 서로 다르게 (못 채우면 겹쳐도 됨)
- T-21 롱패딩은 최대 1개 · 1순위 불가 (한파에 다른 아우터로 '적당'이 안 되면 풀린다)
세 벌을 못 채우면 제약을 풀어서라도 채운다 — 빈칸으로 내보내지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import color as color_mod
from . import config
from .load import Tables
from .outfit import Outfit
from .warmth import OK, Warmth, warmth_rank
from .weather import Weather


@dataclass(frozen=True)
class Scored:
    outfit: Outfit
    warmth: Warmth
    key: dict
    reasons: tuple[str, ...]

    @property
    def sort_key(self) -> tuple:
        return tuple(self.key[name] for name in config.RANK_KEYS)

    @property
    def has_practical_outer(self) -> bool:
        return any(p.item.name in config.PRACTICAL_OUTERS for p in self.outfit.pieces)

    @property
    def shoe(self) -> str | None:
        for piece in self.outfit.pieces:
            if piece.slot == "shoes":
                return piece.item.name
        return None

    @property
    def color_signature(self) -> tuple:
        return color_mod.signature(self.outfit, self.outfit.colors)


def _light_bottom(tables: Tables, outfit: Outfit) -> int:
    """T-09: 비 · 눈이면 밝은 색 하의는 순위를 낮춘다 (제외하지 않는다)."""
    for piece, chosen in outfit.colored_pieces():
        if piece.slot != "bottom" or chosen is None:
            continue
        if tables.colors.get(chosen, {}).get("lightness") == "밝음":
            return 1
    return 0


def _basic_count(outfit: Outfit) -> int:
    return sum(1 for p in outfit.pieces if p.item.basic and not p.optional)


def _pref_style_count(outfit: Outfit, styles) -> int:
    """T-02: 고른 선호 스타일이 붙은 아이템 수 (필터가 아니라 가점)."""
    if not styles:
        return 0
    wanted = set(styles)
    return sum(1 for p in outfit.pieces if wanted & set(p.item.styles))


def score(tables: Tables, outfit: Outfit, warmth: Warmth, *,
          wet: bool, pref_styles=()) -> Scored:
    key = {
        "warmth": warmth_rank(warmth, heattech_gap=tables.very_cold_gap_clo),
        "pair_grade": 0 if outfit.pair_grade == "기본" else 1,
        "tier2": outfit.tier2_count,          # T-01: 2순위 아이템이 적은 쪽
        "style_caution": outfit.style_caution,
        "wet_light_bottom": _light_bottom(tables, outfit) if wet else 0,
        "color_challenge": color_mod.count_challenges(outfit),
        "pc_recommend": -color_mod.count_pc_recommend(outfit),
        "basic": -_basic_count(outfit),
        "pref_style": -_pref_style_count(outfit, pref_styles),
        "id": outfit.pair_id,
    }

    reasons = list(outfit.reasons)
    if key["warmth"] == 0:
        if warmth.outdoor == OK and warmth.indoor == OK:
            reasons.append("야외 · 실내 따뜻함 모두 '적당'")
        else:
            reasons.append("히트텍 하나로 채울 수 있는 '조금 추움' → '적당'과 같은 순위 (T-20)")
    if key["pair_grade"] == 0:
        reasons.append("상하의가 '기본' 조합")
    if key["tier2"]:
        reasons.append(f"적정 기온을 조금 벗어난 2순위 아이템 {key['tier2']}개 → 순위 낮춤 (T-01)")
    if key["color_challenge"] == 0:
        reasons.append("색 짝이 모두 '추천'")
    if key["pref_style"] < 0:
        reasons.append(f"선호 스타일이 {-key['pref_style']}칸에 붙음 (T-02)")
    if wet and key["wet_light_bottom"]:
        reasons.append("비 · 눈인데 밝은 색 하의 → 순위 낮춤 (T-09)")

    return Scored(outfit=outfit, warmth=warmth, key=key,
                  reasons=tuple(dict.fromkeys(reasons)))


def _cold_wave_needs_practical(scored: list[Scored], weather: Weather) -> bool:
    """T-21 예외: 한파에 롱패딩 아닌 아우터로는 '적당'이 안 되나.

    히트텍 0.2는 더하지 않는다 — 목표 clo 1.60(한파)은 롱패딩 기준 대표 코디로
    직접 넣은 값이라(01 '안내') 롱패딩 없이는 구조적으로 '적당'이 안 된다.
    """
    if weather.temp_min > config.COLD_WAVE_TEMP:
        return False
    return not any(s.warmth.outdoor == OK and s.warmth.indoor == OK
                   for s in scored if not s.has_practical_outer)


# 세 벌을 못 채울 때 푸는 순서. 앞쪽을 먼저 풀고, 그래도 못 채우면 다음을 푼다.
# 형태 중복(같은 아이템 묶음)은 어느 단계에서도 풀지 않는다 — 같은 코디를 두 번 보여줄 일은 없다.
RELAX_ORDER = ("shoes", "color_signature", "practical", "pair")


def pick(scored: list[Scored], weather: Weather | None = None, *,
         count: int | None = None) -> list[Scored]:
    """줄 세우고 코디 N개. 자리마다 후보 전체를 다시 훑는다.

    한 번만 훑으면 '막힌 후보'가 목록에서 어디 있었는지에 따라 결과가 달라진다.
    제약을 다 지켜 못 채우면 RELAX_ORDER 순서로 하나씩 풀어 채운다.
    """
    count = config.OUTFIT_COUNT if count is None else count
    ordered = sorted(scored, key=lambda s: s.sort_key)
    lift_practical = (_cold_wave_needs_practical(ordered, weather)
                      if weather is not None else False)

    chosen: list[Scored] = []
    used_pairs: set[str] = set()
    used_shapes: set[tuple] = set()
    used_signatures: set[tuple] = set()
    used_shoes: set[str] = set()
    practical_used = 0
    relaxed: list[str] = []

    def admissible(s: Scored, *, slot: int) -> bool:
        if s.outfit.item_names in used_shapes:
            return False
        if "pair" not in relaxed and config.UNIQUE_PAIR_PER_RESULT:
            if s.outfit.pair_id in used_pairs:
                return False                                # T-04
        if "color_signature" not in relaxed and config.UNIQUE_COLOR_SIGNATURE:
            if s.color_signature in used_signatures:
                return False                                # T-17
        if "shoes" not in relaxed and config.PREFER_UNIQUE_SHOES:
            if s.shoe is not None and s.shoe in used_shoes:
                return False                                # T-19
        if "practical" not in relaxed and s.has_practical_outer and not lift_practical:
            if slot == 0 and not config.PRACTICAL_ALLOWED_FIRST:
                return False                                # T-21: 1순위 불가
            if practical_used >= config.PRACTICAL_MAX_PER_RESULT:
                return False                                # T-21: 최대 1개
        return True

    def take(s: Scored) -> None:
        nonlocal practical_used
        chosen.append(s)
        used_pairs.add(s.outfit.pair_id)
        used_shapes.add(s.outfit.item_names)
        used_signatures.add(s.color_signature)
        if s.shoe:
            used_shoes.add(s.shoe)
        if s.has_practical_outer:
            practical_used += 1

    while len(chosen) < count:
        slot = len(chosen)
        best = next((s for s in ordered if admissible(s, slot=slot)), None)
        if best is not None:
            take(best)
            continue
        # 이 자리를 채울 후보가 없다 → 제약을 하나 더 푼다
        nxt = next((name for name in RELAX_ORDER if name not in relaxed), None)
        if nxt is None:
            break
        relaxed.append(nxt)
    return chosen
