"""6단계 — 따뜻함 검사.

01 '안내'의 "한 벌 판단 방법" 2~5단계를 그대로 옮긴 것이다.

- 야외: 한 벌 clo 합계(+ 기본 0.08)가 그 구간의 목표 따뜻함 안이면 '적당'
- 실내: 아우터 · 소품을 벗은 합계가 그 구간의 '실내 최대 따뜻함' 이하
        (17℃ 이상 구간은 값이 없어 검사하지 않는다 — 표에서 읽는다, A2)
- 모자라면 아이템 하나를 기모 버전으로, 넘치면 린넨 · 쿨 버전으로 바꿔 다시 검사
  (린넨 · 쿨로 바꾸는 데는 1단계와 같은 기온 조건이 걸린다 — T-60)
- 기존 보정 실패 때만 아우터 포함 추가 최대 2개를 쿨로 검사한다 (T-88)
- 그래도 안 맞으면 코디는 그대로 두고 안내 메시지 M1~M4를 붙인다

기모는 v1부터 별도 아이템이라 '기모 ' 이름으로 짝을 찾는다 (01 '안내').
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations

from . import candidates, config
from .load import Tables
from .outfit import Outfit, Piece
from .weather import Weather

OK, COLD, HOT = "적당", "추움", "더움"

# 소재를 바꿔 볼 칸 (얼굴에서 먼 칸보다 상의 · 하의를 먼저 바꾼다)
SWAP_SLOTS = ("top", "bottom", "dress")


@dataclass(frozen=True)
class Warmth:
    """코디 하나의 따뜻함 판정 결과 — 야외 · 실내 판정과 그때 붙는 안내 메시지."""

    outdoor: str
    indoor: str
    outdoor_clo: float
    indoor_clo: float
    target: tuple[float, float]
    indoor_max: float | None
    messages: tuple[str, ...]
    # T-20: 히트텍으로 채울 수 있는 '조금 추움'을 정렬에서 '적당'과 같이 볼 구간인가
    # (구간의 아우터 필요도가 '없음'이면 안 본다 — 30℃에 히트텍 안내는 말이 안 된다)
    heattech_counts: bool = False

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
        heattech_counts=weather.outer_need != "없음",
    )


def _fleece_twin(tables: Tables, piece: Piece, color: str | None) -> Piece | None:
    """같은 옷의 기모 버전 (별도 아이템).

    색은 자리로 남으므로(T-22) 바꿔도 그대로 쓰는데, 기모 쪽 주력 색에 그 색이
    없으면 R9를 깨뜨리니 바꾸지 않는다.
    """
    twin = tables.items.get(f"기모 {piece.item.name}")
    if twin is None or twin.slot != piece.item.slot:
        return None
    if color is not None and color not in twin.main_colors:
        return None
    return Piece(slot=piece.slot, item=twin, optional=piece.optional,
                 role=piece.role, tier=piece.tier)


def _cool_twin(tables: Tables, weather: Weather, piece: Piece) -> Piece | None:
    """같은 옷의 린넨 · 쿨 버전 (소재만 바뀐다).

    T-60: **1단계와 같은 기온 조건을 건다** (01 '기온별 후보'의 '린넨 · 쿨 버전 후보').
    조건 없이 바꾸던 동안에는 겨울 코디가 목표를 넘칠 때도 린넨으로 바뀌어,
    -5℃에 '블랙 린넨 셔츠' 같은 검색어가 나왔다 (90줄 중 10조각, 2차 검수 #116).
    clo도 린넨 기준으로 잡히므로 검색어만의 문제가 아니다.
    """
    if piece.cool or piece.item.cool_delta is None:
        return None
    if config.COOL_SWAP_NEEDS_TEMP and not candidates.prefers_cool(
            piece.item, weather.temp_max, tables.params, weather.temp_min):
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

    for slot in SWAP_SLOTS:
        for index, piece in enumerate(outfit.pieces):
            if piece.slot != slot:
                continue
            twin = (_fleece_twin(tables, piece, outfit.color_at(index))
                    if want_warmer else _cool_twin(tables, weather, piece))
            if twin is None:
                continue
            # 색은 pieces와 같은 자리에 있어서 바꿔도 따라온다 (T-22)
            swapped = outfit.with_pieces(
                [twin if i == index else p for i, p in enumerate(outfit.pieces)],
                reasons=(f"{piece.item.name} → {twin.item.name}"
                         if want_warmer else
                         f"{piece.item.name}을 린넨 · 쿨 버전으로",))
            after = judge(tables, weather, swapped)
            if after.outdoor == OK and after.indoor == OK:
                return swapped, after

    if not want_warmer:
        return _recover_cool(tables, weather, outfit, current)
    return outfit, current


def _recover_cool(tables: Tables, weather: Weather, outfit: Outfit,
                  current: Warmth) -> tuple[Outfit, Warmth]:
    """기존 보정 실패 때 표·T-60 조건으로 아우터 포함 추가 쿨 변형을 검사한다 (T-88)."""
    eligible = [(index, twin) for slot in config.COOL_RECOVERY_SLOTS
                for index, piece in enumerate(outfit.pieces) if piece.slot == slot
                if (twin := _cool_twin(tables, weather, piece)) is not None]
    checked = 0
    for count in range(1, min(config.COOL_RECOVERY_MAX_SWAPS, len(eligible)) + 1):
        valid = []
        for group in combinations(eligible, count):
            if checked >= config.COOL_RECOVERY_MAX_VARIANTS:
                break
            checked += 1
            twins = dict(group)
            swapped = outfit.with_pieces(
                [twins.get(index, piece) for index, piece in enumerate(outfit.pieces)],
                reasons=(" + ".join(outfit.pieces[index].item.name for index in twins)
                         + "을 표의 쿨 보정값으로 변형 (T-88)",))
            after = judge(tables, weather, swapped)
            if after.outdoor == OK and after.indoor == OK:
                valid.append((warmth_fit(after), tuple(twins), swapped, after))
        if valid:
            _fit, _indices, swapped, after = min(valid, key=lambda row: row[:2])
            return swapped, after
    return outfit, current


def wearable(warmth: Warmth, weather: Weather) -> bool:
    """입고 나갈 수 있는 코디인가 (T-28).

    따뜻함은 정렬 기준이 아니라 거르는 조건이다. 적당 · 조금 추움 · 조금 더움은
    통과하고, 많이 벗어나면 제외한다. 한파는 롱패딩 없이 목표를 못 채우므로
    (목표 1.60은 롱패딩 기준 대표 코디로 직접 넣은 값 — 01 '안내')
    추운 쪽 미달로는 탈락시키지 않고 안내로 보완한다.
    """
    if warmth.indoor != OK:
        return False
    if warmth.outdoor == OK:
        return True
    if (warmth.outdoor == COLD and config.COLD_WAVE_IGNORES_SHORTFALL
            and weather.temp_min <= config.COLD_WAVE_TEMP):
        return True
    return warmth.off_by <= config.WARMTH_ALLOWED_GAP


def warmth_fit(warmth: Warmth) -> float:
    """목표 따뜻함 한가운데에서 얼마나 떨어졌나 (작을수록 그 기온에 딱 맞는다).

    T-50: `warmth_rank()`는 '적당 / 조금 벗어남' 두 단계뿐이라, 같은 구간 안에서는
    24℃든 33℃든 전부 '적당'으로 동률이 됐다. 그 결과 1순위가 표 ID 순서로 정해져
    기온이 달라도 같은 코디가 올라왔다 (30개 상황 중 14개). 한가운데와의 거리를
    마지막 기준으로 두어 **더 딱 맞는 쪽**을 앞세운다.
    """
    low, high = warmth.target
    return round(abs(warmth.outdoor_clo - (low + high) / 2), config.WARMTH_FIT_DIGITS)


def warmth_rank(warmth: Warmth, *, heattech_gap: float = 0.0) -> int:
    """적당 0 < 조금 벗어남 1 < 많이 벗어남 2.

    T-28부터 정렬 기준이 아니다 — wearable()이 거르는 데 쓰고, 검수 시트 · 로그에서
    얼마나 벗어났는지 보는 용도로만 남겨 둔다.
    """
    if warmth.indoor != OK:
        return 2
    if warmth.outdoor == OK:
        return 0
    if (warmth.heattech_counts and warmth.outdoor == COLD
            and warmth.off_by <= heattech_gap):
        return 0
    if warmth.off_by <= 0.2:
        return 1
    return 2


def base_tee_heat_allowed(before: Warmth, after: Warmth, added_clo: float) -> bool:
    """T-97: 원래 적당했던 코디가 새 기본 속티의 추가분 때문에만 더워졌나."""
    return (added_clo > 0 and before.outdoor == before.indoor == OK
            and after.indoor == OK and after.outdoor == HOT
            and 0 < after.off_by <= round(added_clo, 4))
