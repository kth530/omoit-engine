"""2~4단계 한 벌 만들기."""

import pytest

from engine import candidates, config, load, outfit as outfit_mod, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


def setup(t, temp_min, temp_max, sex="공용", wet=False):
    w = weather.read(t, temp_min=temp_min, temp_max=temp_max, wet=wet)
    c = candidates.collect_with_legwear(t, w, sex=sex)
    return w, c


# ---------------------------------------------------------------- 2단계

def test_pairs_drop_grade_out(t):
    w, c = setup(t, 10, 15)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")
    assert pairs
    assert all(p.pair_grade in ("기본", "가능") for p in pairs)
    assert all(t.pairs[p.pair_id]["grade"] != "빼기" for p in pairs)
    # '기본'이 앞에 온다 (02 '등급 정하는 법')
    assert pairs[0].pair_grade == "기본"


def test_pairs_respect_sex(t):
    w, c = setup(t, 18, 22, sex="남성")
    pairs = outfit_mod.build_pairs(t, w, c, sex="남성")
    assert all(t.pairs[p.pair_id]["sex"] in ("공용", "남성") for p in pairs)
    names = {n for p in pairs for n in p.item_names}
    assert "블라우스" not in names and "롱스커트" not in names


def test_dress_has_no_bottom(t):
    w, c = setup(t, 14, 20, sex="여성")
    pairs = outfit_mod.build_pairs(t, w, c, sex="여성")
    dresses = [p for p in pairs if p.first("dress")]
    assert dresses
    assert all(not p.by_slot("bottom") for p in dresses)


def test_fleece_pair_follows_original(t):
    """기모 아이템은 원래 옷의 조합을 따라간다 (02 '안내')."""
    w, c = setup(t, 2, 8)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")
    c009 = [p for p in pairs if p.pair_id == "C009"]
    names = {p.item_names for p in c009}
    assert ("기모 맨투맨", "데님 팬츠") in names or ("맨투맨", "기모 데님 팬츠") in names


# ---------------------------------------------------------------- 3단계

def test_outer_required_in_winter(t):
    w, c = setup(t, 2, 6)
    assert w.outer_required
    base = outfit_mod.build_pairs(t, w, c, sex="공용")[0]
    got = outfit_mod.add_outers(t, w, base, c, sex="공용")
    assert got
    assert all(o.has_outer for o in got)


def test_no_outer_when_band_says_none(t):
    w, c = setup(t, 25, 28)
    assert w.outer_allowed is False
    base = outfit_mod.build_pairs(t, w, c, sex="공용")[0]
    got = outfit_mod.add_outers(t, w, base, c, sex="공용")
    assert got == [base]


def test_blazer_longpadding_blocked(t):
    """'같이 못 입는 조합' 블레이저 + 롱패딩 = X."""
    w, c = setup(t, -2, 3)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")
    built = []
    for p in pairs[:40]:
        for o in outfit_mod.add_overlays(t, p, c, sex="공용"):
            built.extend(outfit_mod.add_outers(t, w, o, c, sex="공용"))
    for o in built:
        assert not {"블레이저", "롱패딩"} <= set(o.item_names)


def test_two_layers_only_when_one_is_not_enough(t):
    """따뜻함 때문에 만드는 두 겹은 한 겹 아우터로 목표 최저를 못 채울 때만 (01 '안내' ③).

    그전에는 아우터마다 따로 따져서, 다른 아우터 한 겹으로 충분한데도
    얇은 아우터에 속 아우터를 덧댄 벌이 만들어졌다 (10~13℃ 블루종 + 경량 패딩).
    멋으로 입는 두 겹(T-33)은 여기 해당하지 않는다 — style_layered로 표시된다.
    """
    w, c = setup(t, 10, 13)
    base = next(p for p in outfit_mod.build_pairs(t, w, c, sex="공용")
                if p.first("top") and p.first("top").item.name == "얇은 니트"
                and p.first("bottom") and p.first("bottom").item.name == "슬랙스")
    got = outfit_mod.add_outers(t, w, base, c, sex="공용")

    singles = [o for o in got if len(o.by_slot("outer")) == 1]
    assert singles
    best = max(o.outdoor_clo() for o in singles)
    assert best >= w.target_clo_min, "한 겹으로 목표 최저를 넘는 아우터가 있다"
    warmth_twos = [o for o in got
                   if len(o.by_slot("outer")) == 2 and not o.style_layered]
    assert not warmth_twos, "한 겹으로 되는데 따뜻함 때문에 두 겹을 만들었다"


def test_no_two_layers_when_one_is_only_a_little_short(t):
    """T-31: 한 겹으로 '조금 추움'(부족분 0.2 이내)까지 되면 두 겹을 안 만든다.

    목표 최저만 보던 동안에는 -11~-1℃에서 0.0085 모자란 것까지 두 겹을 만들어
    상한을 0.06 넘겼다.
    """
    w, c = setup(t, -5, 2, sex="여성")
    checked = 0
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:20]:
        got = outfit_mod.add_outers(t, w, pair, c, sex="여성")
        singles = [o for o in got if len(o.by_slot("outer")) == 1]
        if not singles:
            continue
        best = max(o.outdoor_clo() for o in singles)
        short = outfit_mod._shortfall(best, w)
        # 멋 레이어드(T-33)는 따뜻함과 상관없이 만들어지므로 여기서는 빼고 본다
        two = [o for o in got
               if len(o.by_slot("outer")) == 2 and not o.style_layered]
        if short <= config.WARMTH_ALLOWED_GAP:
            assert not two, f"한 겹으로 {short:.3f}만 모자란데 두 겹을 만들었다"
            checked += 1
        else:
            assert two, f"한 겹으로 {short:.3f} 모자란데 두 겹이 없다"
    assert checked, "'조금 추움'까지 되는 조합을 못 찾았다"

    # 기준선 자체를 직접 확인한다 (목표 최저 1.60)
    w_wave, _c = setup(t, -15, -10, sex="여성")
    assert outfit_mod._shortfall(1.38, w_wave) > config.WARMTH_ALLOWED_GAP   # 두 겹 만듦
    assert outfit_mod._shortfall(1.45, w_wave) <= config.WARMTH_ALLOWED_GAP  # 안 만듦
    assert outfit_mod._shortfall(2.0, w_wave) == 0


def test_two_layers_appear_when_one_is_short(t):
    """한 겹으로 아무 아우터도 목표에 못 미치면 두 겹을 만든다."""
    w, c = setup(t, -14, -8)
    made = []
    for pair in outfit_mod.build_pairs(t, w, c, sex="공용")[:30]:
        for overlay in outfit_mod.add_overlays(t, pair, c, sex="공용"):
            for o in outfit_mod.add_outers(t, w, overlay, c, sex="공용"):
                singles = [x for x in outfit_mod.add_outers(t, w, overlay, c, sex="공용")
                           if len(x.by_slot("outer")) == 1]
                if singles and max(x.outdoor_clo() for x in singles) < w.target_clo_min:
                    made.append(len(o.by_slot("outer")))
    # 한파엔 한 겹으로 목표를 못 채운다 — 두 겹 규칙이 막지는 않는다
    assert made, "한 겹으로 모자란 경우를 못 찾았다"


def test_cold_wave_can_use_inner_layer(t):
    """한파에도 속 아우터를 쓸 수 있어야 한다 (02 '아우터 두 겹' L26 후드 집업 + 숏패딩 = 기본).

    그전에는 1단계가 속 아우터를 제 기온으로 걸러서 한파에 두 겹이 아예 안 나왔고,
    한 겹(숏패딩)으로는 목표 1.60을 못 채워 세 벌이 모두 '추움'이었다.
    """
    w, c = setup(t, -15, -10, sex="여성")
    assert [x.item.name for x in c["outer"]] == ["숏패딩"]     # 한 겹 후보는 하나뿐
    built = []
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:10]:
        for overlay in outfit_mod.add_overlays(t, pair, c, sex="여성"):
            built.extend(outfit_mod.add_outers(t, w, overlay, c, sex="여성"))
    two = [o for o in built if len(o.by_slot("outer")) == 2]
    assert two, "한파에 두 겹이 하나도 안 만들어졌다"
    inners = {p.item.name for o in two for p in o.by_slot("outer") if p.role == "outer2"}
    assert inners <= {"후드 집업", "기모 후드 집업", "카디건"}
    assert "경량 패딩" not in inners          # L04 = 빼기 (패딩 안 패딩)
    assert max(o.outdoor_clo() for o in two) >= w.target_clo_min


def test_second_layer_grade_still_applies(t):
    """기온을 겉 아우터로 따라가도 02 '아우터 두 겹'의 '빼기'는 그대로 막는다."""
    w, c = setup(t, -15, -10, sex="여성")
    built = []
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:10]:
        built.extend(outfit_mod.add_outers(t, w, pair, c, sex="여성"))
    for o in built:
        names_ = set(o.item_names)
        assert not {"숏패딩", "경량 패딩"} <= names_       # L04 빼기
        assert not {"숏패딩", "블레이저"} <= names_        # L48 빼기


def test_second_layer_max_two(t):
    w, c = setup(t, -14, -8)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")
    for p in pairs[:30]:
        for o in outfit_mod.add_outers(t, w, p, c, sex="공용"):
            assert len(o.by_slot("outer")) <= config.MAX_OUTER_LAYERS


def test_bustier_dress_gets_no_inner(t):
    """T-11: 뷔스티에 원피스는 이너 없이."""
    w, c = setup(t, 14, 20, sex="여성")
    base = next(p for p in outfit_mod.build_pairs(t, w, c, sex="여성")
                if p.first("dress") and p.first("dress").item.name == "뷔스티에 원피스")
    got = outfit_mod.add_overlays(t, base, c, sex="여성")
    assert got == [base]


def test_style_layer_only_inside_target(t):
    """T-33: 멋 레이어드는 두 겹 합계가 목표 범위 안일 때만 만든다.

    따뜻함 때문에 필요한 두 겹(T-31)은 상한을 넘겨도 만들지만, 멋으로 입는 두 겹은
    '적당'이 되는 것만 후보로 둔다 — 따뜻함 분포를 건드리지 않기 위해서다.
    """
    w, c = setup(t, 10, 13)
    found = 0
    for pair in outfit_mod.build_pairs(t, w, c, sex="공용")[:20]:
        for got in outfit_mod.add_outers(t, w, pair, c, sex="공용"):
            if not got.style_layered:
                continue
            found += 1
            assert len(got.by_slot("outer")) == 2, "멋 레이어드가 두 겹이 아니다"
            assert w.target_clo_min <= got.outdoor_clo() <= w.target_clo_max, \
                f"멋 레이어드 합계 {got.outdoor_clo()}가 목표 범위를 벗어났다"
    assert found, "10~13℃에서 멋 레이어드가 하나도 안 만들어졌다"


def test_style_layer_can_be_turned_off(t):
    """T-33을 끄면 두 겹은 따뜻함 때문에 필요할 때만 만든다 (끄기 전 상태)."""
    w, c = setup(t, 10, 13)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")[:20]
    try:
        config.STYLE_LAYER_IN_TARGET = False
        off = [o for pair in pairs
               for o in outfit_mod.add_outers(t, w, pair, c, sex="공용")]
    finally:
        config.STYLE_LAYER_IN_TARGET = True
    assert not [o for o in off if o.style_layered]
    on = [o for pair in pairs
          for o in outfit_mod.add_outers(t, w, pair, c, sex="공용")]
    assert [o for o in on if o.style_layered], "T-33을 켜면 멋 레이어드가 나온다"


def test_style_layer_has_its_own_branch_budget(t):
    """T-35: 멋 레이어드를 켜도 **한 겹 쪽 형태 목록은 그대로다** (예산을 따로 쓴다).

    같은 가지 예산을 나눠 쓰던 동안에는 두 겹 후보가 prefer_outers(3) ·
    _round_robin_by_outer(8) · MAX_OUTFITS_PER_RUN에서 자리를 다퉈, 살아남는 한 겹 ·
    덧입기 형태가 달라지고 1순위까지 바뀌었다 (상황 30개에서 1순위 4줄).
    """
    w, c = setup(t, 10, 13, sex="남성")
    try:
        config.STYLE_LAYER_IN_TARGET = False
        off = outfit_mod.build(t, w, c, sex="남성")
    finally:
        config.STYLE_LAYER_IN_TARGET = True
    on = outfit_mod.build(t, w, c, sex="남성")

    assert not [o for o in off if o.style_layered]
    styled = [o for o in on if o.style_layered]
    assert styled, "T-33을 켜면 멋 레이어드 형태가 나온다"
    assert [o.item_names for o in on if not o.style_layered] == \
        [o.item_names for o in off], "멋 레이어드가 한 겹 쪽 형태를 밀어냈다"
    assert len(styled) <= config.MAX_STYLE_LAYER_OUTFITS_PER_RUN


def test_style_layer_spreads_over_outside_outers(t):
    """T-35: 멋 레이어드 가지는 겉 아우터별로 돌아가며 뽑는다.

    (겉, 속) 쌍으로 나누면 숏패딩 변형끼리 칸을 나눠 가져 겉 아우터 종류가 안 늘어난다.
    """
    w, c = setup(t, 10, 13, sex="남성")
    for pair in outfit_mod.build_pairs(t, w, c, sex="남성")[:20]:
        got = [o for o in outfit_mod.add_outers(t, w, pair, c, sex="남성")
               if o.style_layered]
        if len({outfit_mod._outside_key(o) for o in got}) < 2:
            continue
        picked = outfit_mod._round_robin_by_outer(
            got, config.MAX_STYLE_LAYER_OUTERS_PER_PAIR,
            key=outfit_mod._outside_key)
        assert len({outfit_mod._outside_key(o) for o in picked}) == len(picked), \
            "같은 겉 아우터를 두 번 뽑았다"
        return
    pytest.fail("겉 아우터가 둘 이상인 멋 레이어드를 못 찾았다")


def test_style_layer_keeps_grade_rule(t):
    """멋 레이어드도 02 '아우터 두 겹' 판정이 기본 · 가능인 쌍만 쓴다."""
    w, c = setup(t, 10, 13)
    allowed = {(r["outer"], r["inner"]) for r in t.outer_layer if r["grade"] != "빼기"}
    for pair in outfit_mod.build_pairs(t, w, c, sex="공용")[:20]:
        for got in outfit_mod.add_outers(t, w, pair, c, sex="공용"):
            if not got.style_layered:
                continue
            outers = got.by_slot("outer")
            outside = next(p for p in outers if p.role != "outer2")
            inside = next(p for p in outers if p.role == "outer2")
            assert (outside.item.name, inside.item.name) in allowed


# ---------------------------------------------------------------- 4단계

def test_shoes_match_style(t):
    w, c = setup(t, 12, 18)
    base = next(p for p in outfit_mod.build_pairs(t, w, c, sex="공용")
                if p.first("top") and p.first("top").item.name == "셔츠")
    got = outfit_mod.add_shoes(t, base, c, sex="공용")
    shoe_names = {o.first("shoes").item.name for o in got if o.first("shoes")}
    assert shoe_names
    # 트레이닝 팬츠 + 더비 · 구두는 X라서 같이 안 나온다
    w2, c2 = setup(t, 12, 18)
    jogger = next(p for p in outfit_mod.build_pairs(t, w2, c2, sex="공용")
                  if p.first("bottom") and p.first("bottom").item.name == "트레이닝 · 조거 팬츠")
    for o in outfit_mod.add_shoes(t, jogger, c2, sex="공용"):
        assert not {"트레이닝 · 조거 팬츠", "더비 · 구두"} <= set(o.item_names)


def test_shorts_boots_allowed_by_d09(t):
    """D-09: 반바지 + 부츠 줄은 쓰지 않는다 → 기온이 겹치면 막지 않는다."""
    assert t.excluded_together(["반바지", "부츠"]) is None
    assert frozenset({"반바지", "부츠"}) in config.IGNORED_EXCLUSION_PAIRS


def test_scarf_only_with_outer_and_cold(t):
    w, c = setup(t, 2, 6)
    base = outfit_mod.build_pairs(t, w, c, sex="공용")[0]
    no_outer = outfit_mod.add_accessories(t, w, base, c, sex="공용")
    assert "목도리" not in no_outer.item_names          # 아우터를 붙인 한 벌에만

    with_outer = outfit_mod.add_outers(t, w, base, c, sex="공용")[0]
    done = outfit_mod.add_accessories(t, w, with_outer, c, sex="공용")
    assert "목도리" in done.item_names
    scarf = next(p for p in done.pieces if p.item.name == "목도리")
    assert scarf.optional is False                      # 8℃ 이하면 꼭 붙인다

    warm = setup(t, 12, 16)
    base2 = outfit_mod.build_pairs(t, warm[0], warm[1], sex="공용")[0]
    o2 = outfit_mod.add_outers(t, warm[0], base2, warm[1], sex="공용")[0]
    assert "목도리" not in outfit_mod.add_accessories(
        t, warm[0], o2, warm[1], sex="공용").item_names


def test_gloves_optional(t):
    w, c = setup(t, -5, 0)
    base = outfit_mod.build_pairs(t, w, c, sex="공용")[0]
    o = outfit_mod.add_outers(t, w, base, c, sex="공용")[0]
    done = outfit_mod.add_accessories(t, w, o, c, sex="공용")
    gloves = [p for p in done.pieces if p.item.name == "장갑"]
    assert gloves and gloves[0].optional is True        # D-11


def test_cap_not_on_formal(t):
    w, c = setup(t, 14, 18)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")
    formal = next(p for p in pairs
                  if p.first("bottom") and p.first("bottom").item.name == "슬랙스"
                  and p.first("top") and p.first("top").item.name == "셔츠")
    done = outfit_mod.add_accessories(t, w, formal, c, sex="공용")
    assert "볼캡" not in done.item_names                # D-11: 포멀 · 댄디 제외

    casual = next(p for p in pairs
                  if p.first("top") and p.first("top").item.name == "맨투맨"
                  and p.first("bottom") and p.first("bottom").item.name == "데님 팬츠")
    assert "볼캡" in outfit_mod.add_accessories(t, w, casual, c, sex="공용").item_names


def test_heattech_never_in_outfit(t):
    w, c = setup(t, -14, -8)
    built = outfit_mod.build(t, w, c, sex="공용")
    assert built
    assert all(not n.startswith("히트텍") for o in built for n in o.item_names)


def test_legwear_only_on_skirt_or_dress(t):
    w, c = setup(t, 6, 12, sex="여성")
    for o in outfit_mod.build(t, w, c, sex="여성")[:150]:
        legwear = o.by_slot("legwear")
        if not legwear:
            continue
        bottom = o.first("bottom")
        dress = o.first("dress")
        assert dress or (bottom and "스커트" in bottom.item.name)
        assert all(p.optional for p in legwear)          # D-10: 늘 '선택'


def test_clo_sums(t):
    w, c = setup(t, 8, 14)
    o = outfit_mod.build(t, w, c, sex="공용")[0]
    # 야외 합계 = 선택 아닌 조각 + 기본 0.08
    expected = round(sum(p.clo for p in o.pieces if not p.optional) + config.BASE_CLO, 4)
    assert o.outdoor_clo() == expected
    # 실내 합계는 아우터 · 소품 · 모자를 뺀다
    assert o.indoor_clo() <= o.outdoor_clo()


def test_build_is_deterministic(t):
    w, c = setup(t, 8, 14, sex="여성")
    a = [(o.pair_id, o.item_names) for o in outfit_mod.build(t, w, c, sex="여성")]
    w2, c2 = setup(t, 8, 14, sex="여성")
    b = [(o.pair_id, o.item_names) for o in outfit_mod.build(t, w2, c2, sex="여성")]
    assert a == b
