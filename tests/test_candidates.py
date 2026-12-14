"""1단계 후보 거르기."""

import pytest

from engine import candidates, config, load, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


def names(group):
    return [c.item.name for c in group]


def test_tier_from_item_range(t):
    hoodie_zip = t.items["후드 집업"]          # 12~19℃, 2순위 10~21℃
    assert candidates.tier_of(hoodie_zip, 15, t.params) == 1
    assert candidates.tier_of(hoodie_zip, 10, t.params) == 2
    assert candidates.tier_of(hoodie_zip, 21, t.params) == 2
    assert candidates.tier_of(hoodie_zip, 9, t.params) is None


def test_prefers_cool_on_hot_side(t):
    cardigan = t.items["카디건"]               # 15~22℃, 린넨 · 쿨 있음
    assert candidates.prefers_cool(cardigan, 20, t.params, band_min=20) is False
    assert candidates.prefers_cool(cardigan, 23, t.params, band_min=23) is True
    knit = t.items["두꺼운 니트"]              # 린넨 · 쿨 없음
    assert knit.cool_delta is None
    assert candidates.prefers_cool(knit, 13, t.params, band_min=13) is False
    # 28℃ 이상 구간이면 1순위 아이템도 린넨 · 쿨로 같이 보여준다
    tee = t.items["반소매 티셔츠"]              # 20~40℃
    assert candidates.prefers_cool(tee, 30, t.params, band_min=28) is True
    assert candidates.prefers_cool(tee, 25, t.params, band_min=23) is False


def test_cool_candidate_clo_is_lower(t):
    shirt = t.items["셔츠"]
    plain = candidates.Candidate(item=shirt, tier=1)
    cool = candidates.Candidate(item=shirt, tier=2, cool=True)
    assert plain.clo == 0.25
    assert cool.clo == 0.2        # 0.25 + (-0.05)


def test_reference_temp_split(t):
    """T-03: 아우터는 아침 최저, 상의 · 하의는 낮 최고."""
    w = weather.read(t, temp_min=8, temp_max=18)
    assert candidates.reference_temp(t.items["트렌치코트"], w) == 8
    assert candidates.reference_temp(t.items["맨투맨"], w) == 18
    assert candidates.reference_temp(t.items["데님 팬츠"], w) == 18
    assert candidates.reference_temp(t.items["목도리"], w) == 8


def test_bolero_not_lost_at_23_27(t):
    """01 '기온별 후보' 23~27℃ 아우터에서 빠진 볼레로가 엔진에서는 살아 있어야 한다."""
    w = weather.read(t, temp_min=24, temp_max=26)
    got = candidates.collect(t, w, sex="여성")
    assert "볼레로" in names(got["outer"])


def test_sex_filter(t):
    w = weather.read(t, temp_min=18, temp_max=20)
    male = candidates.collect(t, w, sex="남성")
    female = candidates.collect(t, w, sex="여성")
    assert "블라우스" not in names(male["top"])
    assert "블라우스" in names(female["top"])
    assert "민소매 · 나시 (남성)" not in names(female.get("top", []))


def test_wet_drops_marked_items(t):
    w_dry = weather.read(t, temp_min=14, temp_max=18)
    w_wet = weather.read(t, temp_min=14, temp_max=18, wet=True)
    assert "캔버스 스니커즈" in names(candidates.collect(t, w_dry, sex="공용")["shoes"])
    assert "캔버스 스니커즈" not in names(candidates.collect(t, w_wet, sex="공용")["shoes"])


def test_underwear_never_a_candidate(t):
    w = weather.read(t, temp_min=-5, temp_max=2)
    got = candidates.collect(t, w, sex="공용")
    assert "underwear" not in got
    assert all("히트텍" not in n for group in got.values() for n in names(group))


def test_tier1_and_basic_first(t):
    w = weather.read(t, temp_min=10, temp_max=10)
    tops = candidates.collect(t, w, sex="공용")["top"]
    tiers = [c.tier for c in tops]
    assert tiers == sorted(tiers)
    first_tier = [c for c in tops if c.tier == 1]
    assert first_tier[0].item.basic is True


def test_legwear_extends_winter_skirts(t):
    """T-05: 16℃ 이하면 스타킹을 신는 전제로 스커트 · 원피스를 더 넣는다."""
    w = weather.read(t, temp_min=0, temp_max=5)
    plain = candidates.collect(t, w, sex="여성")
    assert "롱스커트" not in names(plain.get("bottom", []))     # 9~27℃라 0℃엔 안 나옴

    extended = candidates.collect_with_legwear(t, w, sex="여성")
    assert "롱스커트" in names(extended["bottom"])              # -10℃까지
    reason = next(c.reason for c in extended["bottom"] if c.item.name == "롱스커트")
    assert "T-05" in reason
    # 뷔스티에 원피스는 0℃까지 → 0℃에서는 들어오고
    assert "뷔스티에 원피스" in names(extended["dress"])
    # 핫팬츠엔 붙이지 않는다
    assert "핫팬츠" not in names(extended.get("bottom", []))


def test_legwear_extension_only_below_16(t):
    w = weather.read(t, temp_min=18, temp_max=22)
    a = candidates.collect(t, w, sex="여성")
    b = candidates.collect_with_legwear(t, w, sex="여성")
    assert {k: names(v) for k, v in a.items()} == {k: names(v) for k, v in b.items()}


def test_same_input_same_output(t):
    w = weather.read(t, temp_min=6, temp_max=12)
    a = candidates.collect_with_legwear(t, w, sex="여성")
    b = candidates.collect_with_legwear(t, w, sex="여성")
    assert {k: names(v) for k, v in a.items()} == {k: names(v) for k, v in b.items()}


def test_inner_layer_follows_the_outer_temperature(t):
    """속 아우터는 제 기온이 아니라 겉 아우터 기온을 따른다 (01 '안내' 칸 뜻)."""
    hood = t.items["후드 집업"]
    assert (hood.temp_min, hood.temp_max) == (12, 19)
    # 한파에는 제 기온으로는 후보가 아니다
    w = weather.read(t, temp_min=-15, temp_max=-10)
    assert "후드 집업" not in names(candidates.collect(t, w, sex="여성").get("outer", []))
    # 그래도 속 아우터로는 쓸 수 있다
    got = candidates.inner_layer(t, "후드 집업", sex="여성", wet=False, tier=1)
    assert got is not None and got.item.name == "후드 집업" and got.tier == 1
    assert "겉 아우터" in got.reason

    # 성별 · 비 · 눈 · 생존템은 그대로 따진다
    assert candidates.inner_layer(t, "트위드 · 숏 재킷", sex="남성", wet=False,
                                  tier=1) is None      # 여성 전용
    assert candidates.inner_layer(t, "롱패딩", sex="여성", wet=False,
                                  tier=1) is None      # 생존템 (T-27)
    assert candidates.inner_layer(t, "없는 아이템", sex="여성", wet=False,
                                  tier=1) is None


def test_legwear_extension_is_off_in_cold_wave(t):
    """T-62: 한파(-12℃ 이하)에는 스타킹 보정(T-05)을 쓰지 않는다.

    보정값이 롱스커트 · 미디 -10℃인데 하의는 낮 최고로 거르므로(T-03),
    아침 -15℃ · 낮 -10℃ 상황에 롱스커트가 후보로 들어왔다 (2차 검수 뒤 확인).
    """
    cold = weather.read(t, temp_min=-15, temp_max=-10)
    got = candidates.collect_with_legwear(t, cold, sex="여성")
    names = {c.item.name for group in got.values() for c in group}
    assert not (names & set(config.LEGWEAR_EXTENDS_MIN_TEMP)), names

    # 한파가 아니면 그대로 들어온다 (T-05는 살아 있다)
    mild = weather.read(t, temp_min=-11, temp_max=-5)
    names = {c.item.name for group in
             candidates.collect_with_legwear(t, mild, sex="여성").values()
             for c in group}
    assert "롱스커트" in names
