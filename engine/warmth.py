"""6단계 — 따뜻함 검사. 모자라면 따뜻한 소재로, 넘치면 시원한 소재로 한 번 바꿔 본다."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .load import Tables
from .outfit import Outfit, Piece
from .weather import Weather

OK, COLD, HOT = "적당", "추움", "더움"


@dataclass(frozen=True)
class Warmth:
    """따뜻함 판정 결과."""

    outdoor: str
    indoor: str
    off_by: float       # 목표에서 벗어난 양 (안이면 0)
    distance: float     # 목표 한가운데와의 거리

    @property
    def ok(self) -> bool:
        """야외 · 실내 모두 적당한가."""
        return self.outdoor == OK and self.indoor == OK


def judge(weather: Weather, outfit: Outfit) -> Warmth:
    """한 벌의 따뜻함을 목표 구간과 견준다."""
    low, high = weather.target_clo
    total = outfit.clo()
    outdoor = COLD if total < low else HOT if total > high else OK
    limit = weather.indoor_clo_max
    indoor = HOT if limit is not None and outfit.clo(indoors=True) > limit else OK
    return Warmth(outdoor, indoor, round(max(low - total, total - high, 0.0), 4),
                  round(abs(total - (low + high) / 2), 4))


def _swap(tables: Tables, piece: Piece, color: str, *, warmer: bool) -> Piece | None:
    """소재만 바꾼 같은 옷. 바꿀 수 없으면 None."""
    if warmer:
        twin = tables.items.get(piece.item.warm_twin or "")
        # 입힌 색이 바꿀 옷에 없으면 바꾸지 않는다
        return replace(piece, item=twin) if twin and color in twin.colors else None
    if piece.item.cool_delta is None or piece.cool:
        return None
    return replace(piece, cool=True)


def adjust(tables: Tables, weather: Weather, outfit: Outfit) -> tuple[Outfit, Warmth]:
    """적당해지는 교체가 있으면 바꾼 한 벌을, 없으면 원래 한 벌을 돌려준다."""
    now = judge(weather, outfit)
    if now.ok:
        return outfit, now
    warmer = now.outdoor == COLD
    for index, piece in enumerate(outfit.pieces):
        twin = _swap(tables, piece, outfit.colors[index], warmer=warmer)
        if twin is None:
            continue
        label = "따뜻한" if warmer else "시원한"
        swapped = outfit.with_piece(index, twin, f"{piece.item.name}: {label} 소재로 바꿈")
        after = judge(weather, swapped)
        if after.ok:
            return swapped, after
    return outfit, now


def wearable(tables: Tables, warmth: Warmth) -> bool:
    """입고 나갈 수 있는가. 따뜻함은 점수가 아니라 거르는 조건이다."""
    return warmth.indoor == OK and warmth.off_by <= tables.settings["warmth_allowed_gap"]
