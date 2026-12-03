"""6단계 — 따뜻함 검사.

01 '안내'의 "한 벌 판단 방법" 2~5단계를 그대로 옮긴 것이다.

- 야외: 한 벌 clo 합계(+ 기본 0.08)가 그 구간의 목표 따뜻함 안이면 '적당'
- 실내: 아우터 · 소품을 벗은 합계가 그 구간의 '실내 최대 따뜻함' 이하
        (17℃ 이상 구간은 값이 없어 검사하지 않는다 — 표에서 읽는다, A2)
- 모자라면 아이템 하나를 기모 버전으로, 넘치면 린넨 · 쿨 버전으로 바꿔 다시 검사
- 그래도 안 맞으면 코디는 그대로 두고 안내 메시지 M1~M4를 붙인다

기모는 v1부터 별도 아이템이라 '기모 ' 이름으로 짝을 찾는다 (01 '안내').
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import config
from .load import Tables
from .outfit import Outfit, Piece
from .weather import Weather

OK, COLD, HOT = "적당", "추움", "더움"

# 소재를 바꿔 볼 칸 (얼굴에서 먼 칸보다 상의 · 하의를 먼저 바꾼다)
SWAP_SLOTS = ("top", "bottom", "dress")


@dataclass(frozen=True)
class Warmth:
    outdoor: str
    indoor: str
    outdoor_clo: float
    indoor_clo: float
    target: tuple[float, float]
    indoor_max: float | None
    messages: tuple[str, ...]

    @property
    def off_by(self) -> float:
        """목표에서 벗어난 양 (안이면 0)."""
        low, high = self.target
        if self.outdoor_clo < low:
            return round(low - self.outdoor_clo, 4)
        if self.outdoor_clo > high:
            return round(self.outdoor_clo - high, 4)
        return 0.0


def judge(tables: Tables, weather: Weather, outfit: Outfit) -> Warmth:
    """코디 하나의 따뜻함 판정 + 붙는 메시지 (M1 ~ M4)."""
    outdoor_clo = outfit.outdoor_clo()
    indoor_clo = outfit.indoor_clo()
    low, high = weather.target_clo_min, weather.target_clo_max

    if outdoor_clo < low:
        outdoor = COLD
    elif outdoor_clo > high:
        outdoor = HOT
    else:
        outdoor = OK

    indoor_max = weather.indoor_clo_max
    if indoor_max is None:
        indoor = OK                       # 17℃ 이상 구간은 실내 검사 안 함
    else:
        indoor = HOT if indoor_clo > indoor_max else OK

    messages: list[str] = []
    if outdoor == COLD:
        gap = low - outdoor_clo
        # 히트텍으로 채울 수 있으면 M1, 못 채우면 M2 (01 '안내 메시지' 맨 아래 줄)
        messages.append("M1" if gap <= tables.very_cold_gap_clo else "M2")
    elif outdoor == HOT:
        messages.append("M3")
    if indoor == HOT:
        messages.append("M4")

    return Warmth(
        outdoor=outdoor,
        indoor=indoor,
        outdoor_clo=outdoor_clo,
        indoor_clo=indoor_clo,
        target=(low, high),
        indoor_max=indoor_max,
        messages=tuple(messages),
    )


def _fleece_twin(tables: Tables, piece: Piece) -> Piece | None:
    """같은 옷의 기모 버전 (별도 아이템)."""
    twin = tables.items.get(f"기모 {piece.item.name}")
    if twin is None or twin.slot != piece.item.slot:
        return None
    return Piece(slot=piece.slot, item=twin, optional=piece.optional, role=piece.role)


def _cool_twin(piece: Piece) -> Piece | None:
    """같은 옷의 린넨 · 쿨 버전 (소재만 바뀐다)."""
    if piece.cool or piece.item.cool_delta is None:
        return None
    return replace(piece, cool=True)


def adjust(tables: Tables, weather: Weather, outfit: Outfit) -> tuple[Outfit, Warmth]:
    """모자라면 기모로, 넘치면 린넨 · 쿨로 한 번 바꿔 본다 (01 '안내' 4단계).

    바꿔서 '적당'이 되면 바꾼 코디를, 안 되면 원래 코디를 돌려준다.
    """
    current = judge(tables, weather, outfit)
    if current.outdoor == OK and current.indoor == OK:
        return outfit, current

    want_warmer = current.outdoor == COLD
    make_twin = _fleece_twin if want_warmer else _cool_twin

    for slot in SWAP_SLOTS:
        for piece in outfit.by_slot(slot):
            twin = (make_twin(tables, piece) if want_warmer else make_twin(piece))
            if twin is None:
                continue
            swapped = outfit.with_pieces(
                [twin if p is piece else p for p in outfit.pieces],
                reasons=(f"{piece.item.name} → {twin.item.name}"
                         if want_warmer else
                         f"{piece.item.name}을 린넨 · 쿨 버전으로",))
            after = judge(tables, weather, swapped)
            if after.outdoor == OK and after.indoor == OK:
                return swapped, after

    return outfit, current


def warmth_rank(warmth: Warmth) -> int:
    """정렬용: 적당 0 < 조금 벗어남 1 < 많이 벗어남 2 (engine-design 4장 1번)."""
    if warmth.outdoor == OK and warmth.indoor == OK:
        return 0
    if warmth.off_by <= 0.2 and warmth.indoor == OK:
        return 1
    return 2
