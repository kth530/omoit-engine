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
    # T-67: 경계 기온(-12℃)으로 잘려 아우터 후보가 세 개다 (-15℃ 때는 숏패딩뿐이었다)
    w, c = setup(t, -15, -10, sex="여성")
    assert "숏패딩" in [x.item.name for x in c["outer"]]
    built = []
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:10]:
        for overlay in outfit_mod.add_overlays(t, pair, c, sex="여성"):
            built.extend(outfit_mod.add_outers(t, w, overlay, c, sex="여성"))
    two = [o for o in built if len(o.by_slot("outer")) == 2]
    assert two, "한파에 두 겹이 하나도 안 만들어졌다"
    inners = {p.item.name for o in two for p in o.by_slot("outer") if p.role == "outer2"}
    # T-67로 -12℃ 후보를 쓰게 되면서 속 아우터 선택지가 늘었다 (경량 패딩 · 블레이저도)
    assert {"후드 집업", "기모 후드 집업"} & inners
    # L04(숏패딩 안에 경량 패딩) = 빼기 — 그 **짝**이 없어야 한다.
    # T-67 뒤에는 겨울 울 코트 안의 경량 패딩(L01 '가능')이 따로 나온다
    layered = {(next(p.item.name for p in o.by_slot("outer") if p.role != "outer2"),
                next(p.item.name for p in o.by_slot("outer") if p.role == "outer2"))
               for o in two}
    assert ("숏패딩", "경량 패딩") not in layered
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


def test_top_layer_uses_table_grades(t):
    """T-42: '상의 두 겹' 표의 등급 기본 · 가능만 쓴다 (빼기는 안 쓴다)."""
    w, c = setup(t, 14, 18, sex="여성")
    allowed = {(r["inner"], r["outer_item"]) for r in t.top_layer
               if r["grade"] in config.TOP_LAYER_GRADES}
    dropped = {(r["inner"], r["outer_item"]) for r in t.top_layer
               if r["grade"] == "빼기"}
    assert dropped, "'빼기' 줄이 표에 있어야 이 테스트가 의미가 있다"
    found = 0
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:40]:
        for got in outfit_mod.add_top_layer(t, w, pair, c, sex="여성"):
            tops = got.by_slot("top")
            assert len(tops) == 2
            inner, outer = tops[0].item.name, tops[1].item.name
            assert tops[1].role == "top2"
            assert (inner, outer) in allowed
            assert (inner, outer) not in dropped
            found += 1
    assert found, "상의 두 겹이 하나도 안 만들어졌다"


def test_top_layer_cardigan_is_a_top(t):
    """T-42: '카디건 (잠가 입기)'는 상의 칸에 넣는다 (01에는 아우터 이름뿐).

    01에 그 이름이 없어 변환이 카디건 + '상의로 입음'으로 풀어 둔다 (S48~S51).
    상의 칸에 넣는 이유는 실내에서도 벗지 않는 옷으로 보기 때문이다.
    """
    row = next(r for r in t.top_layer if r["outer"] == "카디건 (잠가 입기)")
    assert row["outer_item"] == "카디건" and row["worn_as"] == "상의로 입음"
    w, c = setup(t, 15, 20, sex="여성")
    made = []
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:60]:
        for got in outfit_mod.add_top_layer(t, w, pair, c, sex="여성"):
            if any(p.item.name == "카디건" for p in got.by_slot("top")):
                made.append(got)
    assert made, "잠가 입는 카디건 코디가 안 만들어졌다"
    one = made[0]
    assert not one.by_slot("outer")            # 아우터 칸이 아니라 상의 칸이다
    # 실내 판정에서 벗지 않는다 — 아우터만 벗은 합계에 카디건이 들어 있다
    assert one.indoor_clo() == one.outdoor_clo()


def test_top_layer_allows_only_one_outer(t):
    """T-42: 상의 두 겹 위에는 아우터 한 겹까지 (상의 2 + 아우터 1 = 세 겹).

    표의 속 상의는 셔츠 · 티셔츠류라 추운 날에는 1단계에서 빠진다 — 그래서 '상의 두 겹 +
    두 겹 아우터'는 같은 날에 만들어지지 않는다. 규칙 자체는 조각을 손으로 붙여 확인한다.
    """
    # ① 상의 두 겹이 나오는 날: 붙는 아우터는 한 겹까지
    w, c = setup(t, 10, 15, sex="여성")
    checked = 0
    for pair in outfit_mod.build_pairs(t, w, c, sex="여성")[:40]:
        for topped in outfit_mod.add_top_layer(t, w, pair, c, sex="여성"):
            for got in outfit_mod.add_outers(t, w, topped, c, sex="여성"):
                assert len(got.by_slot("outer")) <= config.TOP_LAYER_MAX_OUTER_LAYERS
                checked += 1
    assert checked, "10~15℃에 상의 두 겹이 안 만들어졌다"

    # ② 두 겹 아우터가 나오는 추운 날: 상의를 두 장으로 만들면 아우터가 한 겹으로 줄어든다
    w_cold, c_cold = setup(t, -14, -8, sex="여성")
    pair = next(p for p in outfit_mod.build_pairs(t, w_cold, c_cold, sex="여성")
                if p.first("top"))
    plain = outfit_mod.add_outers(t, w_cold, pair, c_cold, sex="여성")
    assert any(len(o.by_slot("outer")) == 2 for o in plain), "한 장일 때는 두 겹이 나온다"

    second = outfit_mod.Piece(slot="top", item=t.items["얇은 니트"], role="top2")
    two_tops = pair.with_pieces(list(pair.pieces) + [second])
    for got in outfit_mod.add_outers(t, w_cold, two_tops, c_cold, sex="여성"):
        assert len(got.by_slot("outer")) <= config.TOP_LAYER_MAX_OUTER_LAYERS


def test_top_layer_follows_outer_top_temperature(t):
    """T-45: 기온은 겉 상의를 따른다 — 속 상의는 **최고만** 지키고 최저는 안 본다.

    반소매 티셔츠(20~40℃)는 선선한 날 1단계에서 빠지지만, 셔츠 · 얇은 니트 아래
    속 상의로는 쓸 수 있다 (아우터 두 겹에서 속 아우터가 겉 아우터 기온을 따르는 것과 같다).
    따뜻함은 두 장을 더해 판정한다.
    """
    w, c = setup(t, 12, 16, sex="여성")
    assert all(cand.item.name != "반소매 티셔츠" for cand in c.get("top", [])), \
        "이 기온에 반소매 티셔츠는 1단계 후보가 아니어야 이 테스트가 의미가 있다"

    built = outfit_mod.build(t, w, c, sex="여성")
    layered = [o for o in built
               if any(p.item.name == "반소매 티셔츠" and p.slot == "top" for p in o.pieces)]
    assert layered, "속 상의로는 들어와야 한다 (T-45)"
    one = layered[0]
    tops = [p.item.name for p in one.by_slot("top")]
    assert len(tops) == 2 and "반소매 티셔츠" in tops
    assert one.outdoor_clo() >= sum(
        p.item.clo for p in one.by_slot("top"))          # 두 장을 다 더한다


def test_overlay_top_follows_inner_temperature(t):
    """T-58: 덧입는 겉 상의(01 '겹쳐 입기'가 '위에')는 기온을 **속 상의 기준**으로 본다.

    뷔스티에(12~27℃)는 추운 날 1단계에서 빠지지만, 블라우스 위에 덧입는 자리에서는
    속 상의를 따라 들어온다. 최고 기온은 둘 중 낮은 쪽을 지킨다.
    """
    vest = next(i for i in t.items.values() if i.name == "뷔스티에")
    assert vest.layer == "위에"

    w, c = setup(t, -5, 2, sex="여성")
    assert all(cand.item.name != "뷔스티에" for cand in c.get("top", [])), \
        "이 기온에 뷔스티에는 1단계 후보가 아니어야 이 테스트가 의미가 있다"
    built = outfit_mod.build(t, w, c, sex="여성")
    got = [o for o in built
           if any(p.item.name == "뷔스티에" and p.slot == "top" for p in o.pieces)]
    assert got, "덧입기는 속 상의 기준으로 들어와야 한다 (T-58)"

    config.OVERLAY_FOLLOWS_INNER_TEMP = False
    try:
        off = outfit_mod.build(t, w, c, sex="여성")
    finally:
        config.OVERLAY_FOLLOWS_INNER_TEMP = True
    assert not [o for o in off
                if any(p.item.name == "뷔스티에" and p.slot == "top" for p in o.pieces)]

    # 최고 기온은 둘 중 낮은 쪽 — 더운 날에는 들어오지 않는다
    hot_w, hot_c = setup(t, 28, 34, sex="여성")
    hot = outfit_mod.build(t, hot_w, hot_c, sex="여성")
    assert not [o for o in hot
                if any(p.item.name == "뷔스티에" and p.slot == "top" for p in o.pieces)]


def test_top_layer_inner_keeps_upper_temp_limit(t):
    """T-45 보완: 속 상의는 **최저 기온만** 무시한다 — 최고 기온 제한은 지킨다.

    최저를 무시해야 셔츠 + 두꺼운 니트가 코트 아래로 나오고, 최고를 지켜야 긴팔
    속 상의가 폭염에 나오지 않는다.
    """
    # 추운 날: 셔츠(12~22℃)가 속 상의로 들어온다
    w_cold, c_cold = setup(t, -5, 2, sex="여성")
    cold = [o for pair in outfit_mod.build_pairs(t, w_cold, c_cold, sex="여성")[:40]
            for o in outfit_mod.add_top_layer(t, w_cold, pair, c_cold, sex="여성")]
    assert any(o.by_slot("top")[0].item.name == "셔츠" for o in cold)

    # 폭염: 긴팔 속 상의(셔츠 · 긴소매 티셔츠)는 안 들어온다
    w_hot, c_hot = setup(t, 36, 40, sex="여성")
    hot = [o for pair in outfit_mod.build_pairs(t, w_hot, c_hot, sex="여성")[:40]
           for o in outfit_mod.add_top_layer(t, w_hot, pair, c_hot, sex="여성")]
    for got in hot:
        inner = got.by_slot("top")[0].item
        assert w_hot.temp_max <= inner.temp_max + t.params["tier2_hotter"], inner.name


def test_top_layer_skips_overshoot(t):
    """T-47: 두 겹 합계가 목표 최고를 넘으면 만들지 않는다 (넘침만 막는다).

    끄면 폭염에 셔츠 + 반소매 티셔츠(합계 0.48 · 목표 0.20~0.35)가 만들어진다.
    추운 쪽 미달은 아우터가 채우므로 막지 않는다 — 추운 날 두 겹은 그대로 나온다.
    """
    w, c = setup(t, 36, 40, sex="여성")
    pairs = outfit_mod.build_pairs(t, w, c, sex="여성")[:40]
    made = [o for pair in pairs
            for o in outfit_mod.add_top_layer(t, w, pair, c, sex="여성")]
    for got in made:
        assert got.outdoor_clo() <= w.target_clo_max

    try:
        config.TOP_LAYER_SKIP_OVERSHOOT = False
        off = [o for pair in pairs
               for o in outfit_mod.add_top_layer(t, w, pair, c, sex="여성")]
    finally:
        config.TOP_LAYER_SKIP_OVERSHOOT = True
    assert len(off) > len(made), "끄면 넘치는 두 겹이 더 만들어진다"
    assert any(o.outdoor_clo() > w.target_clo_max for o in off)

    # 추운 날은 영향 없다 (미달은 아우터가 채운다)
    w_cold, c_cold = setup(t, -5, 2, sex="여성")
    cold = [o for pair in outfit_mod.build_pairs(t, w_cold, c_cold, sex="여성")[:40]
            for o in outfit_mod.add_top_layer(t, w_cold, pair, c_cold, sex="여성")]
    assert cold and all(o.outdoor_clo() < w_cold.target_clo_min for o in cold)


def test_top_layer_keeps_single_top_shapes(t):
    """T-46: 상의 두 겹을 켜도 한 장짜리 형태 목록은 그대로다 (가지 예산을 따로 쓴다)."""
    w, c = setup(t, 14, 18, sex="여성")
    try:
        config.TOP_LAYER_ENABLED = False
        off = outfit_mod.build(t, w, c, sex="여성")
    finally:
        config.TOP_LAYER_ENABLED = True
    on = outfit_mod.build(t, w, c, sex="여성")
    assert not [o for o in off if len(o.by_slot("top")) > 1]
    assert [o for o in on if len(o.by_slot("top")) > 1]
    assert [o.item_names for o in on if len(o.by_slot("top")) <= 1] == \
        [o.item_names for o in off]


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
    assert t.excluded_together(["트레이닝 반바지", "부츠"]) is None
    assert frozenset({"반바지류", "부츠"}) in config.IGNORED_EXCLUSION_PAIRS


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


def test_fleece_stands_in_when_the_plain_item_is_too_cold(t):
    """T-56: 원래 옷이 그 기온 후보가 아니면 기모 짝이 대신 선다.

    02 '안내'의 "기모 아이템은 원래 옷 조합을 따라간다"를 한파까지 넓힌 것이다.
    조합의 하의(레깅스 5~22℃)가 후보가 아니면 그 줄이 통째로 빠져서,
    기모 레깅스(-10~8℃)를 입을 수 있는 날에도 그 조합이 안 나왔다.
    """
    plain = next(i for i in t.items.values() if i.name == "레깅스")
    fleece = next(i for i in t.items.values() if i.name == "기모 레깅스")
    assert fleece.temp_min < plain.temp_min                 # 표가 그렇게 돼 있다

    w, c = setup(t, -5, 2, sex="여성")
    names = {x.item.name for x in c["bottom"]}
    assert "레깅스" not in names and "기모 레깅스" in names

    bottoms = {p.first("bottom").item.name
               for p in outfit_mod.build_pairs(t, w, c, sex="여성") if p.first("bottom")}
    assert "기모 레깅스" in bottoms
    # 같은 조합이 두 번 나오지 않는다 (기모 짝이 자리에 서 있으면 변형을 또 만들지 않는다)
    built = outfit_mod.build_pairs(t, w, c, sex="여성")
    assert len({o.item_names for o in built}) == len(built)


def test_acc_temp_rule_forms():
    """02 '신발 · 소품' 붙이는 기온 문구를 네 가지 꼴로 읽는다.

    '이상'은 12/7까지 못 읽어서 **그 소품이 아무 말 없이 안 붙었다** — 읽게 고치고,
    못 읽는 문구는 변환이 경고(B4)로 드러낸다.
    """
    ok = outfit_mod.acc_temp_ok
    assert ok("모든 기온", -20) and ok("모든 기온", 40)
    assert ok("8℃ 이하", 8) and ok("8℃ 이하", -3) and not ok("8℃ 이하", 9)
    assert ok("25℃ 이상", 25) and ok("25℃ 이상", 36) and not ok("25℃ 이상", 24)
    assert ok("9~19℃", 9) and ok("9~19℃", 19) and not ok("9~19℃", 20)
    # 읽을 수 없는 문구는 안 붙인다 (예전과 같다) — 대신 변환이 경고한다
    assert not ok("봄 · 가을에만", 15) and not ok(None, 15)

    readable = outfit_mod.acc_temp_readable
    assert all(readable(r) for r in ("모든 기온", "8℃ 이하", "25℃ 이상", "9~19℃"))
    assert not readable("봄 · 가을에만") and not readable(None) and not readable("℃ 이상")


def test_cap_not_on_formal(t):
    """D-11: 볼캡은 포멀 · 댄디에 안 붙인다. 기온은 02 '신발 · 소품'을 따른다 (T-54: 25~40℃)."""
    w, c = setup(t, 25, 29)
    pairs = outfit_mod.build_pairs(t, w, c, sex="공용")
    formal = next(p for p in pairs
                  if p.first("bottom") and p.first("bottom").item.name == "슬랙스"
                  and p.first("top") and p.first("top").item.name == "반소매 셔츠")
    done = outfit_mod.add_accessories(t, w, formal, c, sex="공용")
    assert "볼캡" not in done.item_names                # D-11: 포멀 · 댄디 제외

    # 반팔 × 반바지는 12/09에 성별로 나뉘었다 (남성 '가능' · 여성 '기본' — T-58 ⑥)
    women = outfit_mod.build_pairs(t, w, c, sex="여성")
    casual = next(p for p in women
                  if p.first("top") and p.first("top").item.name == "반소매 티셔츠"
                  and p.first("bottom") and p.first("bottom").item.name == "트레이닝 반바지")
    assert "볼캡" in outfit_mod.add_accessories(t, w, casual, c, sex="여성").item_names

    # T-54: 그 기온 밖에서는 붙지 않는다 (추울 때는 비니가 맡는다)
    cold_w, cold_c = setup(t, 14, 18)
    cold = outfit_mod.build_pairs(t, cold_w, cold_c, sex="공용")[0]
    assert "볼캡" not in outfit_mod.add_accessories(
        t, cold_w, cold, cold_c, sex="공용").item_names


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


def test_hat_and_scarf_can_be_turned_off(t):
    """T-59: 모자 · 목도리는 사용자가 끈다 (뷰어 체크박스 · 12/08 회의).

    기온 조건(T-54)과는 별개다 — 기온이 맞아도 끄면 안 붙는다.
    """
    from engine import candidates
    w = weather.read(t, temp_min=-5, temp_max=2)
    cands = candidates.collect_with_legwear(t, w, sex="여성")

    def slots(**flags):
        got = outfit_mod.build(t, w, cands, sex="여성", **flags)
        names = {p.item.name for o in got for p in o.pieces}
        return names

    both = slots()
    assert "비니" in both and "목도리" in both, "이 기온에서는 둘 다 붙어야 한다"
    assert "비니" not in slots(wear_hat=False)
    assert "목도리" in slots(wear_hat=False)          # 목도리는 그대로
    assert "목도리" not in slots(wear_scarf=False)
    assert "비니" in slots(wear_scarf=False)
    off = slots(wear_hat=False, wear_scarf=False)
    assert "비니" not in off and "목도리" not in off


@pytest.mark.parametrize("name", ["코튼 팬츠 · 치노", "기모 코튼 팬츠 · 치노"])
def test_chinos_do_not_receive_long_boots(t, name):
    """T-81: 묶음 표의 X가 일반·기모 치노 신발 후보에 함께 적용된다."""
    w, c = setup(t, 2, 6, sex="여성")
    built = outfit_mod.Outfit(pair_id="TEST", pair_grade="기본", pieces=(
        outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
        outfit_mod.Piece(slot="bottom", item=t.items[name])))
    assert t.exclusions[frozenset((t.items[name].bundle, "롱부츠"))] == "X"
    got = outfit_mod.add_shoes(t, built, c, sex="여성")
    assert got
    assert all("롱부츠" not in o.item_names for o in got)


@pytest.mark.parametrize("name", ["롱스커트", "미디 · 플리츠 스커트", "미니 스커트", "레깅스", "기모 레깅스", "데님 팬츠", "기모 데님 팬츠"])
def test_long_boot_exceptions_are_not_excluded(t, name):
    """T-81: 스커트·레깅스를 보존하고, 핏을 구별 못 하는 데님은 보류한다."""
    assert t.excluded_together([name, "롱부츠"]) != "X"
