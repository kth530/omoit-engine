"""5단계 — 색 입히기.

색 두 개의 어울림을 점수로 바꾸고, 한 벌에서 점수 합이 가장 높은 색 묶음을 고른다.
**실제 배색 공식이 아니다.** 단계가 어떻게 이어지는지 보여주는 단순한 예시 식이고,
계수도 `sample_data/settings.json`의 임의 값이다.
"""

from __future__ import annotations

import colorsys
from dataclasses import replace
from itertools import combinations, product

from .load import Tables
from .outfit import Outfit


def _lightness_saturation(hex_code: str) -> tuple[float, float]:
    """HEX → (밝기, 채도)."""
    r, g, b = (int(hex_code[i:i + 2], 16) / 255 for i in (1, 3, 5))
    _h, light, sat = colorsys.rgb_to_hls(r, g, b)
    return light, sat


def pair_score(tables: Tables, a: str, b: str) -> float:
    """색 두 개의 점수 (샘플 식)."""
    coef = tables.settings["color"]
    if a == b:
        return coef["same_color"]
    (la, sa), (lb, sb) = (_lightness_saturation(tables.colors[c]) for c in (a, b))
    return coef["contrast"] * abs(la - lb) - coef["saturation"] * sa * sb


def outfit_score(tables: Tables, colors: tuple[str, ...]) -> float:
    """한 벌의 색 점수 = 모든 색 짝 점수의 합."""
    return round(sum(pair_score(tables, a, b) for a, b in combinations(colors, 2)), 4)


def apply(tables: Tables, outfit: Outfit) -> Outfit:
    """점수가 가장 높은 색 묶음을 입힌다. 동점이면 표에 먼저 적힌 색."""
    options = product(*(p.item.colors for p in outfit.pieces))
    best = max(options, key=lambda colors: outfit_score(tables, colors))
    score = outfit_score(tables, best)
    return replace(outfit, colors=best, color_score=score,
                   reasons=outfit.reasons + (f"색 {' · '.join(best)} (점수 {score})",))
