"""0단계 날씨 해석."""

import pytest

from engine import load, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


def test_band_from_morning_low(t):
    # T-03: 구간 · 목표 clo는 아침 최저로 고른다
    w = weather.read(t, temp_min=2, temp_max=12)
    assert w.band_label == "0~4℃"
    assert (round(w.target_clo_min, 2), round(w.target_clo_max, 2)) == (1.23, 1.48)
    assert w.outer_need == "필수" and w.outer_required
    assert w.indoor_clo_max == 1
    assert w.layering_advised is True


def test_indoor_max_absent_above_17(t):
    w = weather.read(t, temp_min=20, temp_max=24)
    assert w.band_label == "20~22℃"
    assert w.indoor_clo_max is None      # 17℃ 이상 구간은 실내 검사를 안 한다
    assert w.outer_need == "선택" and w.outer_allowed


def test_no_outer_in_summer(t):
    w = weather.read(t, temp_min=25, temp_max=31)
    assert w.band_label == "23~27℃"
    assert w.outer_need == "없음"
    assert w.outer_allowed is False


def test_extremes_clamp(t):
    assert weather.read(t, temp_min=-30, temp_max=-20).band_label == "-12℃ 이하"
    assert weather.read(t, temp_min=42, temp_max=45).band_label == "35℃ 이상"


def test_weather_messages(t):
    # 한파면 M8 + M9 (M9 = 롱패딩은 코디에서 뺐다는 안내, T-27)
    assert weather.messages(t, weather.read(t, temp_min=-15, temp_max=-5)) == ["M8", "M9", "M5"]
    assert weather.messages(t, weather.read(t, temp_min=8, temp_max=17)) == []   # 일교차 9℃
    assert weather.messages(t, weather.read(t, temp_min=8, temp_max=18)) == ["M5"]  # 일교차 10℃
    assert weather.messages(t, weather.read(t, temp_min=26, temp_max=30)) == ["M6"]
    assert weather.messages(t, weather.read(t, temp_min=10, temp_max=14, wet=True)) == ["M7"]
    assert weather.messages(t, weather.read(t, temp_min=18, temp_max=20)) == []
