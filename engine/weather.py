"""0단계 — 날씨 해석. 기온으로 그날의 조건(목표 따뜻함 · 아우터 필요도)을 정한다."""

from __future__ import annotations

from dataclasses import dataclass

from .load import Tables


@dataclass(frozen=True)
class Weather:
    """그날의 날씨와 기온 구간에서 읽은 값."""

    temp_min: float
    temp_max: float
    wet: bool
    band: str
    target_clo: tuple[float, float]
    indoor_clo_max: float | None    # None이면 실내 검사를 하지 않는다
    outer_need: str                 # required · optional · none
    inner_clo: float | None = None  # 보이지 않는 내의의 따뜻함. None이면 내의를 보지 않는다


def read(tables: Tables, *, temp_min: float, temp_max: float, wet: bool = False) -> Weather:
    """기온 둘 + 비 · 눈 → Weather. 구간은 아침 최저로 고른다."""
    if temp_max < temp_min:
        raise ValueError("낮 최고가 아침 최저보다 낮다")
    band = tables.band_for(temp_min)
    return Weather(
        temp_min=temp_min, temp_max=temp_max, wet=wet, band=band["label"],
        target_clo=tuple(band["target_clo"]), indoor_clo_max=band["indoor_clo_max"],
        outer_need=band["outer_need"], inner_clo=band.get("inner_clo"),
    )
