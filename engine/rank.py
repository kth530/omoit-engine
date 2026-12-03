"""7단계 — 정렬하고 코디 3개 고르기 (T-01 · T-02 · T-04 · T-09).

점수를 더하지 않고 **우선순위 순서대로 비교**한다 (engine-design 4장).
앞 기준이 같을 때만 다음 기준을 본다. 작을수록 앞이다.

기준 순서는 config.RANK_KEYS에 있다. 바꾸면 이 파일의 _key()도 같이 고친다.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import color as color_mod
from . import config
from .load import Tables
from .outfit import Outfit
from .warmth import Warmth, warmth_rank


@dataclass(frozen=True)
class Scored:
    outfit: Outfit
    warmth: Warmth
    key: dict
    reasons: tuple[str, ...]

    @property
    def sort_key(self) -> tuple:
        return tuple(self.key[name] for name in config.RANK_KEYS)


def _light_bottom(tables: Tables, outfit: Outfit) -> int:
    """T-09: 비 · 눈이면 밝은 색 하의는 순위를 낮춘다 (제외하지 않는다)."""
    for key, chosen in outfit.colors.items():
        if key.split(":")[0] != "bottom":
            continue
        if tables.colors.get(chosen, {}).get("lightness") == "밝음":
            return 1
    return 0


def _style_caution(outfit: Outfit) -> int:
    return outfit.style_caution


def _basic_count(outfit: Outfit) -> int:
    return sum(1 for p in outfit.pieces if p.item.basic and not p.optional)


def _pref_style_count(tables: Tables, outfit: Outfit, styles) -> int:
    """T-02: 고른 선호 스타일이 붙은 아이템 수 (필터가 아니라 가점)."""
    if not styles:
        return 0
    wanted = set(styles)
    return sum(1 for p in outfit.pieces if wanted & set(p.item.styles))


def score(tables: Tables, outfit: Outfit, warmth: Warmth, *,
          wet: bool, pref_styles=()) -> Scored:
    key = {
        "warmth": warmth_rank(warmth),
        "pair_grade": 0 if outfit.pair_grade == "기본" else 1,
        "style_caution": _style_caution(outfit),
        "wet_light_bottom": _light_bottom(tables, outfit) if wet else 0,
        "color_challenge": color_mod.count_challenges(outfit),
        "pc_recommend": -color_mod.count_pc_recommend(outfit),
        "basic": -_basic_count(outfit),
        "pref_style": -_pref_style_count(tables, outfit, pref_styles),
        "id": outfit.pair_id,
    }

    reasons = list(outfit.reasons)
    if key["warmth"] == 0:
        reasons.append("야외 · 실내 따뜻함 모두 '적당'")
    if key["pair_grade"] == 0:
        reasons.append("상하의가 '기본' 조합")
    if key["color_challenge"] == 0:
        reasons.append("색 짝이 모두 '추천'")
    if key["pref_style"] < 0:
        reasons.append(f"선호 스타일이 {-key['pref_style']}칸에 붙음 (T-02)")
    if wet and key["wet_light_bottom"]:
        reasons.append("비 · 눈인데 밝은 색 하의 → 순위 낮춤 (T-09)")

    return Scored(outfit=outfit, warmth=warmth, key=key,
                  reasons=tuple(dict.fromkeys(reasons)))


def pick(scored: list[Scored], *, count: int | None = None) -> list[Scored]:
    """줄 세우고 코디 N개. 같은 상하의 조합 ID는 한 번만 (T-04)."""
    count = config.OUTFIT_COUNT if count is None else count
    ordered = sorted(scored, key=lambda s: s.sort_key)

    chosen: list[Scored] = []
    used_pairs: set[str] = set()
    used_shapes: set[tuple] = set()
    for item in ordered:
        if config.UNIQUE_PAIR_PER_RESULT and item.outfit.pair_id in used_pairs:
            continue
        shape = item.outfit.item_names
        if shape in used_shapes:
            continue
        chosen.append(item)
        used_pairs.add(item.outfit.pair_id)
        used_shapes.add(shape)
        if len(chosen) == count:
            return chosen

    # 조합이 모자라면 같은 조합 ID라도 모양이 다른 것으로 채운다
    for item in ordered:
        if len(chosen) == count:
            break
        if item in chosen:
            continue
        if item.outfit.item_names in used_shapes:
            continue
        chosen.append(item)
        used_shapes.add(item.outfit.item_names)
    return chosen
