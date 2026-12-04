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

    temp_min: float          # 아침 최저
    temp_max: float          # 낮 최고
    wet: bool                # 비 · 눈

    band_label: str
    target_clo_min: float
    target_clo_max: float
    indoor_clo_max: float | None    # None이면 실내 검사 안 함 (17℃ 이상)
    outer_need: str                 # 필수 · 권장 · 선택 · 없음
    layering_advised: bool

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
        """일교차. 10℃ 이상이면 안내 M5가 붙는다."""
        return self.temp_max - self.temp_min


def read(tables: Tables, *, temp_min: float, temp_max: float, wet: bool = False) -> Weather:
    """기온 둘 + 비 · 눈 → 그 날의 Weather (구간 값까지 채운 것).

    구간은 **아침 최저**로 고르고, 목표 따뜻함 · 실내 상한 · 아우터 필요도를 그 구간에서
    그대로 읽는다 (T-03 · AGENTS 3번). 낮 최고는 1단계가 상의 · 하의를 거를 때 쓴다.
    """
    band = tables.band_for(temp_min)          # T-03: 구간 · 목표 clo는 아침 최저로
    return Weather(
        temp_min=temp_min,
        temp_max=temp_max,
        wet=wet,
        band_label=band["label"],
        target_clo_min=band["target_clo_min"],
        target_clo_max=band["target_clo_max"],
        indoor_clo_max=band["indoor_clo_max"],
        outer_need=band["outer_need"],
        layering_advised=band["layering_advised"] == "Y",
    )


def messages(tables: Tables, weather: Weather) -> list[str]:
    """날씨만 보고 붙는 안내 메시지 (M5 · M6 · M8 · M9). 따뜻함 메시지는 6단계에서."""
    codes = []
    if weather.temp_min <= config.COLD_WAVE_TEMP:
        codes.append("M8")                        # 한파
        codes.append("M9")                        # 롱패딩은 코디에서 뺐다는 안내 (T-27)
    if weather.temp_gap >= 10:
        codes.append("M5")                        # 일교차 큼
    if weather.temp_max >= 28:
        codes.append("M6")                        # 여름 실내 냉방
    if weather.wet:
        codes.append("M7")                        # 비 · 눈
    return codes
