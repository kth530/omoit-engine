"""0단계 — 날씨 해석.

아침 최저로 기온 구간을 고르고 목표 따뜻함 · 실내 상한 · 아우터 필요도를 읽는다 (T-03).
상의 · 하의 후보를 거를 기온은 낮 최고다.

구간 값은 모두 01 '기온별 후보'에서 읽는다 (AGENTS 3번) — 실내 상한 1.0도 상수가 아니라
구간마다 적힌 값이고, 17℃ 이상 구간은 값이 없어 실내 검사를 하지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config
from .load import Tables


@dataclass(frozen=True)
class Weather:
    """엔진 입력 중 날씨 부분 + 구간에서 읽은 값."""

    temp_min: float          # 아침 최저 (경계 기온으로 자른 값 — D-19 ①)
    temp_max: float          # 낮 최고 (경계 기온으로 자른 값)
    wet: bool                # 비 · 눈

    band_label: str
    target_clo_min: float
    target_clo_max: float
    indoor_clo_max: float | None    # None이면 실내 검사 안 함 (17℃ 이상)
    outer_need: str                 # 필수 · 권장 · 선택 · 없음
    layering_advised: bool
    raw_min: float = 0.0     # 사용자가 준 아침 최저 (안내 문구용 — D-19 ①)
    raw_max: float = 0.0     # 사용자가 준 낮 최고

    @property
    def outer_required(self) -> bool:
        """아우터를 꼭 붙여야 하는 구간인가 (01 '기온별 후보'의 아우터 열 = '필수')."""
        return self.outer_need == "필수"

    @property
    def outer_allowed(self) -> bool:
        """아우터를 붙일 수 있는 구간인가. '없음'(23℃ 이상)이면 아예 안 붙인다."""
        return self.outer_need != "없음"

    @property
    def temp_gap(self) -> float:
        """일교차 — **실제 기온**으로 센다 (경계로 자른 값이 아니라). M12가 이걸 본다."""
        return self.raw_max - self.raw_min

    @property
    def below_floor(self) -> bool:
        """경계 기온보다 추운 날인가 (D-19 ① · 안내 M10)."""
        return self.raw_min < config.TEMP_FLOOR

    @property
    def above_ceiling(self) -> bool:
        """경계 기온보다 더운 날인가 (D-19 ① · 안내 M11)."""
        return self.raw_max > config.TEMP_CEILING


def read(tables: Tables, *, temp_min: float, temp_max: float, wet: bool = False) -> Weather:
    """기온 둘 + 비 · 눈 → 그 날의 Weather (구간 값까지 채운 것).

    구간은 **아침 최저**로 고르고, 목표 따뜻함 · 실내 상한 · 아우터 필요도를 그 구간에서
    그대로 읽는다 (T-03 · AGENTS 3번). 낮 최고는 1단계가 상의 · 하의를 거를 때 쓴다.
    """
    # D-19 ①: 경계 기온 밖은 경계 값으로 본다 — 그 밖에서는 입을 수 있는 옷이 더 늘지 않고,
    # 낮 41℃ 위에서는 후보가 0이 되어 코디가 아예 안 나왔다. 한계는 M10 · M11로 알린다.
    def clamp(value: float) -> float:
        return min(max(value, config.TEMP_FLOOR), config.TEMP_CEILING)

    used_min, used_max = clamp(temp_min), clamp(temp_max)
    used_max = max(used_max, used_min)        # 자르다가 뒤집히지 않게
    band = tables.band_for(used_min)          # T-03: 구간 · 목표 clo는 아침 최저로
    return Weather(
        temp_min=used_min,
        temp_max=used_max,
        raw_min=temp_min,
        raw_max=temp_max,
        wet=wet,
        band_label=band["label"],
        target_clo_min=band["target_clo_min"],
        target_clo_max=band["target_clo_max"],
        indoor_clo_max=band["indoor_clo_max"],
        outer_need=band["outer_need"],
        layering_advised=band["layering_advised"] == "Y",
    )


def messages(tables: Tables, weather: Weather) -> list[str]:
    """날씨만 보고 붙는 안내 (M6 ~ M12). 따뜻함 메시지(M1 ~ M4)는 6단계에서.

    기온은 **실제 값**으로 본다 — 경계로 자른 값이 아니라 (D-19 ①).
    """
    codes = []
    if weather.raw_min <= config.COLD_WAVE_TEMP:
        # M10(경계 밖)이 뜨는 날은 M8 대신 M10을 쓴다 — 둘이 비슷한 말이라 줄만 길어진다
        codes.append("M10" if weather.below_floor else "M8")
        codes.append("M9")                        # 롱패딩은 코디에서 뺐다는 안내 (T-27)
    if weather.above_ceiling:
        codes.append("M11")                       # D-19 ①: 경계 밖 (더운 쪽)
    if weather.temp_gap >= 10:
        codes.append("M12")                       # D-19 ②: 일교차 큼 (M5 대신)
    if weather.raw_max >= 28:
        codes.append("M6")                        # 여름 실내 냉방
    if weather.wet:
        codes.append("M7")                        # 비 · 눈
    return codes
