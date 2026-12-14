"""0단계 날씨 해석."""

import pytest

from engine import config, load, weather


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
    """D-19 ① · T-67: 경계 기온(-12℃ / 33℃) 밖은 경계 값으로 본다.

    12/11 측정 — 아침 -13℃부터 아우터가 3 → 1개로 떨어지고, 낮 41℃ 위에서는
    상의 · 하의 후보가 **0개**가 되어 코디가 아예 안 나왔다.
    """
    cold = weather.read(t, temp_min=-30, temp_max=-20)
    assert cold.band_label == "-12℃ 이하"
    assert (cold.temp_min, cold.temp_max) == (config.TEMP_FLOOR, config.TEMP_FLOOR)
    assert (cold.raw_min, cold.raw_max) == (-30, -20)      # 안내는 실제 기온으로
    hot = weather.read(t, temp_min=42, temp_max=45)
    assert (hot.temp_min, hot.temp_max) == (config.TEMP_CEILING, config.TEMP_CEILING)
    assert hot.band_label == "28~34℃"                      # 33℃가 든 구간
    # 경계 안이면 그대로 쓴다
    mild = weather.read(t, temp_min=10, temp_max=15)
    assert (mild.temp_min, mild.temp_max) == (10, 15)


def test_weather_messages(t):
    # 한파면 M8 + M9 (M9 = 롱패딩은 코디에서 뺐다는 안내, T-27)
    # M10 = 경계 기온 밖 (추운 쪽) · M12 = 일교차 (M5 대신, D-19 ②)
    # 경계 밖이면 M8 대신 M10 (둘이 비슷한 말이라 줄만 길어진다 — 12/11)
    assert weather.messages(t, weather.read(t, temp_min=-15, temp_max=-5)) == [
        "M10", "M9", "M12"]
    assert weather.messages(t, weather.read(t, temp_min=-12, temp_max=-8)) == ["M8", "M9"]
    assert weather.messages(t, weather.read(t, temp_min=8, temp_max=17)) == []   # 일교차 9℃
    assert weather.messages(t, weather.read(t, temp_min=8, temp_max=18)) == ["M12"]
    # M11 = 경계 기온 밖 (더운 쪽)
    assert weather.messages(t, weather.read(t, temp_min=30, temp_max=36)) == [
        "M11", "M6"]                                       # 일교차 6℃라 M12는 없다
    assert weather.messages(t, weather.read(t, temp_min=26, temp_max=30)) == ["M6"]
    assert weather.messages(t, weather.read(t, temp_min=10, temp_max=14, wet=True)) == ["M7"]
    assert weather.messages(t, weather.read(t, temp_min=18, temp_max=20)) == []
