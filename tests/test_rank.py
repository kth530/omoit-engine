"""7단계 정렬 · 3개 고르기."""

import pytest

from engine import (color as color_mod, config, load, outfit as outfit_mod, rank,
                    warmth as warmth_mod, weather)


@pytest.fixture(scope="module")
def t():
    return load.load()


def fake(t, pair_id, *, grade="기본", caution=0, reasons=(), colors=None,
         pieces=None, tiers=None, shoes=None, challenges=0, pc_recommend=0,
         style_layered=False):
    """손으로 만든 코디. colors는 pieces와 같은 순서다 (T-22)."""
    pieces = list(pieces or [("top", "맨투맨"), ("bottom", "데님 팬츠")])
    if shoes:
        pieces.append(("shoes", shoes))
    tiers = tiers or [1] * len(pieces)
    built = tuple(outfit_mod.Piece(slot=s, item=t.items[n], tier=tier)
                  for (s, n), tier in zip(pieces, tiers))
    if colors is None:
        default = {"top": "네이비", "dress": "네이비", "bottom": "연청",
                   "shoes": "검정"}
        colors = tuple(default.get(p.slot, "검정") for p in built)
    return outfit_mod.Outfit(
        pair_id=pair_id,
        pieces=built,
        pair_grade=grade,
        style_caution=caution,
        reasons=tuple(reasons),
        colors=tuple(colors),
        challenge_count=challenges,
        pc_recommend_count=pc_recommend,
        style_layered=style_layered,
    )


def scored(t, o, temp=18):
    w = weather.read(t, temp_min=temp, temp_max=temp)
    return rank.score(t, o, warmth_mod.judge(t, w, o), wet=False)


def test_rank_keys_match_config(t):
    s = scored(t, fake(t, "C009"))
    assert tuple(s.key) == config.RANK_KEYS
    assert len(s.sort_key) == len(config.RANK_KEYS)


def test_basic_beats_possible(t):
    a = scored(t, fake(t, "C009", grade="기본"))
    b = scored(t, fake(t, "C033", grade="가능"))
    assert a.sort_key < b.sort_key
    assert "상하의가 '기본' 조합" in a.reasons


def test_warmth_is_the_last_rank_key(t):
    """T-28 · T-30 · T-50: 따뜻함은 먼저 거르는 조건이고, 정렬에서는 맨 뒤(ID 바로 앞)."""
    assert config.RANK_KEYS[0] == "pair_grade"
    assert config.RANK_KEYS[-3:] == ("warmth", "warmth_fit", "id")
    w_cold = weather.read(t, temp_min=5, temp_max=5)
    cold = rank.score(t, fake(t, "C009", grade="기본"),
                      warmth_mod.judge(t, w_cold, fake(t, "C009")), wet=False)
    warm = scored(t, fake(t, "C999", grade="가능"), temp=18)
    # '기본'이 '가능'보다 앞 — 따뜻함이 순서를 뒤집지 않는다
    assert cold.sort_key < warm.sort_key


def test_warmth_fit_breaks_ties_before_table_id(t):
    """T-50: 다른 기준이 같으면 목표 한가운데에 가까운 쪽이 앞 (표 ID로 정해지지 않게).

    같은 구간 안에서는 '적당'끼리 전부 동률이라 예전에는 조합 ID가 순서를 정했다 —
    기온이 달라도 같은 코디가 1순위에 올라온 원인 (상황 30개 중 14개).
    """
    w = weather.read(t, temp_min=18, temp_max=18)
    middle = (w.target_clo_min + w.target_clo_max) / 2

    class Fake:
        indoor = warmth_mod.OK
        outdoor = warmth_mod.OK
        heattech_counts = False
        target = (w.target_clo_min, w.target_clo_max)

        def __init__(self, clo):
            self.outdoor_clo = clo

    near, far = Fake(middle), Fake(w.target_clo_max)
    assert warmth_mod.warmth_fit(near) == 0.0
    assert warmth_mod.warmth_fit(near) < warmth_mod.warmth_fit(far)
    # 구간을 벗어난 쪽은 어떤 '적당'보다도 멀다
    assert warmth_mod.warmth_fit(Fake(w.target_clo_max + 0.1)) > warmth_mod.warmth_fit(far)


def test_same_color_outer_and_top_goes_back(t):
    """T-52: 아우터와 상의가 같은 색이면 뒤로, 세 칸이 다 같으면 더 뒤로.

    1차 검수에서 가장 많이 나온 지적("전체적으로 검정" · "스님 느낌")을 순위로 낮춘다.
    빼지는 않는다 — 한파처럼 쓸 옷이 적은 날에는 같은 색이라도 입어야 한다.
    """
    pieces = [("top", "맨투맨"), ("bottom", "데님 팬츠")]
    mixed = fake(t, "C009", pieces=pieces, colors=("아이보리", "검정"))
    assert color_mod.same_color_hits(mixed, mixed.colors) == 0

    # 아우터를 같은 색으로 붙인 코디 (색은 조각 순서와 같다 — T-22)
    with_outer = [("top", "맨투맨"), ("bottom", "데님 팬츠"), ("outer", "카디건")]
    same_top = fake(t, "C009", pieces=with_outer, colors=("검정", "아이보리", "검정"))
    all_three = fake(t, "C009", pieces=with_outer, colors=("검정", "검정", "검정"))
    assert color_mod.same_color_hits(same_top, same_top.colors) == 1
    assert color_mod.same_color_hits(all_three, all_three.colors) == 2

    a = scored(t, fake(t, "C009", pieces=with_outer,
                       colors=("아이보리", "검정", "검정")))
    b = scored(t, same_top)
    c = scored(t, all_three)
    assert a.sort_key < b.sort_key < c.sort_key
    assert any("T-52" in r for r in b.reasons) and any("T-52" in r for r in c.reasons)
    # 색 판정보다 앞, 조합 등급 · 2순위 아이템보다 뒤에 본다
    keys = list(config.RANK_KEYS)
    assert keys.index("tier2") < keys.index("same_color") < keys.index("color_challenge")


def test_same_color_counts_top_layers(t):
    """T-53: 상의를 두 겹 입었는데 속 · 겉이 같은 색이면 1점 더 (겹친 게 안 보인다)."""
    two_tops = [("top", "셔츠"), ("top", "두꺼운 니트"), ("bottom", "데님 팬츠")]
    same = fake(t, "C009", pieces=two_tops, colors=("검정", "검정", "진청"))
    mixed = fake(t, "C009", pieces=two_tops, colors=("흰색", "검정", "진청"))
    assert color_mod.same_color_hits(same, same.colors) == 1
    assert color_mod.same_color_hits(mixed, mixed.colors) == 0
    assert scored(t, mixed).sort_key < scored(t, same).sort_key


def test_outer_top_block_and_prefer(t):
    """T-55: 02 '아우터 × 상의 · 하의' — '빼기'는 모든 순위에서 막고 '기본'은 앞세운다.

    기대값은 표에서 읽는다 (코드에 짝을 적지 않는다). '빼기'라도 그 자리에 '적당'한
    대안이 하나도 없으면 쓴다 — 한파에서 겹쳐 입을 길이 사라지기 때문이다.
    """
    blocked = next(r for r in t.outer_top if r["grade"] == "빼기")
    basic = next(r for r in t.outer_top if r["grade"] == "기본")
    assert t.outer_top_grade(blocked["outer"], blocked["partner"]) == "빼기"
    assert t.outer_top_grade("없는 아우터", "없는 상의") is None     # 표에 없으면 판정 없음

    def made(outer, partner, slot):
        o = fake(t, "C009", pieces=[(slot, partner), ("outer", outer)],
                 colors=("검정", "아이보리"))
        return scored(t, o, temp=8)

    bad = made(blocked["outer"], blocked["partner"],
               "bottom" if blocked["slot"] == "하의" else "top")
    good = made(basic["outer"], basic["partner"],
                "bottom" if basic["slot"] == "하의" else "top")
    assert bad.outer_top == "빼기" and bad.outer_top_blocked
    assert good.key["outer_top"] == 0 and not good.outer_top_blocked
    assert any("T-55" in r for r in bad.reasons)

    # '빼기'는 고를 때 빠진다 — 다른 후보가 있으면
    plain = scored(t, fake(t, "C009", colors=("네이비", "연청")), temp=8)
    got = rank.pick([bad, plain], count=1)
    assert got and got[0] is plain
    # 혼자뿐이면 제약을 풀어 그것이라도 내보낸다 (빈칸으로 두지 않는다)
    assert rank.pick([bad], count=1) == [bad]


def test_outer_top_prefers_another_warm_outfit_over_the_blocked_one(t):
    """T-55: '적당'을 다른 조합으로 낼 수 있으면 막아 둔 짝보다 그것을 먼저 쓴다.

    막아 둔 짝은 **마지막 수단**이다 — 그 자리를 '적당'으로 채울 길이 정말 없을 때만.
    """
    from dataclasses import replace

    warm_w = weather.read(t, temp_min=18, temp_max=18)
    cold_w = weather.read(t, temp_min=5, temp_max=5)
    def one(pair_id, bottom, w):
        o = fake(t, pair_id, pieces=[("top", "맨투맨"), ("bottom", bottom)],
                 colors=("네이비", "검정"))
        return rank.score(t, o, warmth_mod.judge(t, w, o), wet=False)

    clean_cold = one("C001", "데님 팬츠", cold_w)
    clean_warm = one("C003", "슬랙스", warm_w)
    blocked_warm = replace(one("C004", "코튼 팬츠 · 치노", warm_w), outer_top="빼기")
    assert clean_cold.warmth.outdoor != warmth_mod.OK
    assert clean_warm.warmth.outdoor == warmth_mod.OK and blocked_warm.outer_top_blocked

    # 막지 않은 '적당'이 있으면 그것 (정렬로는 clean_cold가 앞이라도)
    got = rank.pick([clean_cold, blocked_warm, clean_warm], count=1)
    assert got == [clean_warm]
    # 정말 없으면 그때 막아 둔 짝
    assert rank.pick([clean_cold, blocked_warm], count=1) == [blocked_warm]


def test_wearable_filters_not_ranks(t):
    """적당 · 조금 추움 · 조금 더움은 통과, 많이 벗어나면 제외 (T-28)."""
    w = weather.read(t, temp_min=18, temp_max=18)
    ok = fake(t, "C009")
    assert warmth_mod.wearable(warmth_mod.judge(t, w, ok), w) is True

    w_cold = weather.read(t, temp_min=5, temp_max=5)
    chilly = warmth_mod.judge(t, w_cold, ok)
    assert chilly.outdoor == warmth_mod.COLD
    assert warmth_mod.wearable(chilly, w_cold) is (chilly.off_by <= 0.2)

    # 한파는 추운 쪽 미달로 탈락시키지 않는다 (안내로 보완)
    w_wave = weather.read(t, temp_min=-15, temp_max=-10)
    freezing = warmth_mod.judge(t, w_wave, ok)
    assert freezing.outdoor == warmth_mod.COLD and freezing.off_by > 0.2
    assert warmth_mod.wearable(freezing, w_wave) is True


def test_fewer_cautions_first(t):
    a = scored(t, fake(t, "C009", caution=0))
    b = scored(t, fake(t, "C009", caution=2))
    assert a.sort_key < b.sort_key


def test_fewer_challenges_first(t):
    a = scored(t, fake(t, "C009", challenges=0))
    b = scored(t, fake(t, "C009", challenges=1))
    assert a.key["color_challenge"] == 0 and b.key["color_challenge"] == 1
    assert a.sort_key < b.sort_key
    assert "색 짝이 모두 '추천'" in a.reasons


def test_more_pc_recommend_first(t):
    a = scored(t, fake(t, "C009", pc_recommend=2))
    b = scored(t, fake(t, "C009", pc_recommend=0))
    assert a.sort_key < b.sort_key


def test_pref_style_is_a_bonus_not_a_filter(t):
    """T-02: 선호 스타일은 가점. 안 맞아도 빠지지 않고 뒤로만 간다."""
    o = fake(t, "C009")
    w = weather.read(t, temp_min=18, temp_max=18)
    warmth = warmth_mod.judge(t, w, o)
    hit = rank.score(t, o, warmth, wet=False, pref_styles=("캐주얼",))
    miss = rank.score(t, o, warmth, wet=False, pref_styles=("포멀",))
    assert hit.sort_key < miss.sort_key
    assert hit.key["pref_style"] == -2      # 맨투맨 · 데님 둘 다 캐주얼
    assert miss.key["pref_style"] == 0
    assert any("선호 스타일" in r for r in hit.reasons)


def test_wet_demotes_light_bottom(t):
    """T-09: 비 · 눈이면 밝은 하의는 순위만 낮춘다 (빠지지 않는다)."""
    light = fake(t, "C009", colors=("검정", "연청"))
    dark = fake(t, "C009", colors=("검정", "검정"))
    w = weather.read(t, temp_min=14, temp_max=14, wet=True)
    a = rank.score(t, dark, warmth_mod.judge(t, w, dark), wet=True)
    b = rank.score(t, light, warmth_mod.judge(t, w, light), wet=True)
    assert a.key["wet_light_bottom"] == 0
    assert b.key["wet_light_bottom"] == 1
    assert a.sort_key < b.sort_key
    assert any("T-09" in r for r in b.reasons)
    # 비 · 눈이 아니면 차이가 없다
    w2 = weather.read(t, temp_min=14, temp_max=14)
    assert rank.score(t, light, warmth_mod.judge(t, w2, light),
                      wet=False).key["wet_light_bottom"] == 0


def test_id_is_last_tiebreak(t):
    a = scored(t, fake(t, "C001"))
    b = scored(t, fake(t, "C009"))
    assert a.sort_key[:-1] == b.sort_key[:-1]
    assert a.sort_key < b.sort_key


def test_pick_unique_top(t):
    """T-57: 세 벌의 겉 상의는 서로 다르게. 못 채우면 겹쳐도 된다 (T-26과 같은 방식)."""
    pool = []
    for pid, top, bottom in (("C001", "맨투맨", "데님 팬츠"),
                             ("C003", "맨투맨", "슬랙스"),
                             ("C004", "긴소매 티셔츠", "코튼 팬츠 · 치노")):
        pool.append(scored(t, fake(t, pid, pieces=[("top", top), ("bottom", bottom)],
                                   colors=("네이비", {"데님 팬츠": "연청",
                                                      "슬랙스": "검정",
                                                      "코튼 팬츠 · 치노": "베이지"}[bottom]))))
    got = rank.pick(pool, count=2)
    assert len({s.top_key for s in got}) == 2            # 상의가 서로 다르다

    # 상의가 하나뿐이면 제약을 풀어서라도 채운다 (빈칸으로 내보내지 않는다)
    only = [s for s in pool if s.top_key == "맨투맨"]
    assert len(rank.pick(only, count=2)) == 2


def test_pick_unique_pair(t):
    """T-04: 같은 상하의 조합 ID는 3개 중 한 번만."""
    shapes = {
        "C001": [("top", "긴소매 티셔츠"), ("bottom", "데님 팬츠")],
        "C003": [("top", "긴소매 티셔츠"), ("bottom", "슬랙스")],
        "C004": [("top", "긴소매 티셔츠"), ("bottom", "코튼 팬츠 · 치노")],
    }
    pool = []
    for pid in ("C001", "C001", "C003", "C004", "C004"):
        pieces = list(shapes[pid])
        # 색 묶음이 서로 다르게 (T-17) — 같으면 하나만 뽑힌다
        bottom = {"C001": "검정", "C003": "차콜", "C004": "네이비"}[pid]
        pool.append(scored(t, fake(t, pid, pieces=pieces,
                                   colors=("흰색", bottom))))
    got = rank.pick(pool)
    assert len(got) == config.OUTFIT_COUNT
    assert len({s.outfit.pair_id for s in got}) == config.OUTFIT_COUNT


def test_pick_drops_identical_shapes(t):
    """같은 아이템 묶음을 두 번 보여주지 않는다 (조합 ID가 달라도)."""
    pool = [scored(t, fake(t, pid)) for pid in ("C001", "C003", "C004")]
    assert len({s.outfit.item_names for s in pool}) == 1
    assert len(rank.pick(pool)) == 1


def test_pick_falls_back_when_not_enough_pairs(t):
    """조합이 모자라면 제약을 풀어 모양이 다른 것으로 채운다 (빈칸으로 내보내지 않는다)."""
    pool = [
        scored(t, fake(t, "C001", pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠")])),
        scored(t, fake(t, "C001", pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠"),
                                          ("shoes", "러닝화")])),
        scored(t, fake(t, "C001", pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠"),
                                          ("shoes", "로퍼")])),
    ]
    got = rank.pick(pool)
    assert len(got) == 3
    assert len({s.outfit.item_names for s in got}) == 3


def test_tier2_is_a_rank_key(t):
    """T-01: 2순위 아이템이 적은 쪽이 앞. 등급 다음이다 (T-28로 따뜻함이 빠짐).

    T-55로 '아우터 × 상의 · 하의' 등급이 상하의 등급 바로 뒤에 들어와 자리가 한 칸 밀렸다.
    """
    keys = list(config.RANK_KEYS)
    assert keys.index("pair_grade") < keys.index("outer_top") < keys.index("tier2")
    assert keys.index("tier2") < keys.index("style_caution")
    main = scored(t, fake(t, "C009", tiers=[1, 1]))
    second = scored(t, fake(t, "C009", tiers=[1, 2]))
    assert main.key["tier2"] == 0 and second.key["tier2"] == 1
    assert main.sort_key < second.sort_key
    assert any("2순위" in r for r in second.reasons)
    # 등급보다는 뒤 — '기본' + 2순위가 '가능' + 1순위보다 앞
    basic_t2 = scored(t, fake(t, "C009", grade="기본", tiers=[1, 2]))
    possible = scored(t, fake(t, "C033", grade="가능", tiers=[1, 1]))
    assert basic_t2.sort_key < possible.sort_key


def test_unique_color_signature(t):
    """T-17: 색 묶음(아우터 · 상의 · 하의)이 다른 쪽을 먼저 뽑는다."""
    shapes = {"C001": [("top", "긴소매 티셔츠"), ("bottom", "데님 팬츠")],
              "C003": [("top", "긴소매 티셔츠"), ("bottom", "슬랙스")],
              "C004": [("top", "긴소매 티셔츠"), ("bottom", "코튼 팬츠 · 치노")]}
    varied = []
    for pid, bottom in zip(shapes, ("검정", "차콜", "네이비")):
        varied.append(scored(t, fake(t, pid, pieces=shapes[pid],
                                     colors=("흰색", bottom))))
    got = rank.pick(varied)
    assert len(got) == 3
    assert len({s.color_signature for s in got}) == 3

    # 색 묶음이 전부 같으면 제약을 풀어서라도 세 벌을 채운다 (빈칸 금지)
    same = [scored(t, fake(t, pid, pieces=shapes[pid], colors=("흰색", "검정")))
            for pid in shapes]
    filled = rank.pick(same)
    assert len(filled) == 3
    assert len({s.color_signature for s in filled}) == 1


def test_prefer_unique_shoes_but_allow_repeat(t):
    """T-19: 신발은 가능하면 서로 다르게. 못 채우면 겹쳐도 된다."""
    shapes = {"C001": [("top", "긴소매 티셔츠"), ("bottom", "데님 팬츠")],
              "C003": [("top", "긴소매 티셔츠"), ("bottom", "슬랙스")],
              "C004": [("top", "긴소매 티셔츠"), ("bottom", "코튼 팬츠 · 치노")]}
    pool = []
    for pid, bottom, shoe in zip(shapes, ("검정", "차콜", "네이비"),
                                 ("가죽 스니커즈", "러닝화", "로퍼")):
        pool.append(scored(t, fake(t, pid, pieces=shapes[pid], shoes=shoe,
                                   colors=("흰색", bottom, "검정"))))
    got = rank.pick(pool)
    assert len({s.shoe for s in got}) == 3

    # 신발이 하나뿐이면 겹쳐도 세 벌을 채운다
    only = []
    for pid, bottom in zip(shapes, ("검정", "차콜", "네이비")):
        only.append(scored(t, fake(t, pid, pieces=shapes[pid], shoes="가죽 스니커즈",
                                   colors=("흰색", bottom, "검정"))))
    got = rank.pick(only)
    assert len(got) == 3
    assert {s.shoe for s in got} == {"가죽 스니커즈"}


def test_unique_outer(t):
    """T-26: 세 벌의 아우터는 서로 다르게. 못 채우면 겹쳐도 된다."""
    def coat(pid, outer, bottom, outer_color="검정"):
        # 색 묶음(T-17)이 겹치지 않게 아우터 색을 다르게 둔다
        return scored(t, fake(t, pid,
                              pieces=[("top", "두꺼운 니트"), ("bottom", bottom),
                                      ("outer", outer)],
                              colors=("아이보리", "검정", outer_color)), temp=2)

    pool = [coat("C005", "숏패딩", "기모 데님 팬츠", "검정"),
            coat("C007", "숏패딩", "기모 슬랙스", "차콜"),
            coat("C008", "겨울 울 코트", "기모 코튼 팬츠 · 치노", "베이지"),
            coat("C039", "무스탕", "기모 트레이닝 · 조거 팬츠", "브라운")]
    got = rank.pick(pool)
    assert len(got) == 3
    assert len({s.outer_key for s in got}) == 3

    # 아우터가 하나뿐이면 겹쳐서라도 세 벌을 채운다
    only = [coat("C005", "숏패딩", "기모 데님 팬츠", "검정"),
            coat("C007", "숏패딩", "기모 슬랙스", "차콜"),
            coat("C008", "숏패딩", "기모 코튼 팬츠 · 치노", "베이지")]
    filled = rank.pick(only)
    assert len(filled) == 3
    assert {s.outer_key for s in filled} == {("outer", "숏패딩")}


def test_outer_key_falls_back_to_top(t):
    """아우터가 없는 구간은 상의 기준으로 센다 (T-26)."""
    tee = scored(t, fake(t, "C014", pieces=[("top", "반소매 티셔츠"),
                                            ("bottom", "반바지")]), temp=25)
    assert tee.outer_key == ("top", "반소매 티셔츠")
    coat = scored(t, fake(t, "C005", pieces=[("top", "두꺼운 니트"),
                                             ("bottom", "기모 슬랙스"),
                                             ("outer", "숏패딩")]), temp=2)
    assert coat.outer_key == ("outer", "숏패딩")


def test_relax_order_starts_with_first_slot_rules(t):
    """1순위 자리만 막는 제약(T-33 멋 레이어드 · T-40 포인트 · T-48 두 겹 등급)을 먼저 푼다.

    1순위 자리는 다른 제약이 아직 아무것도 안 걸려 있어(쓴 것이 없다) 이 둘만이
    그 자리를 막을 수 있다. 아우터가 그다음인 이유: 한파엔 쓸 수 있는 아우터가
    두셋뿐인 날이 있다.
    """
    assert rank.RELAX_ORDER[:4] == ("style_layer", "point", "top_layer", "outer")
    assert "practical" not in rank.RELAX_ORDER


def test_style_layer_never_first(t):
    """T-33: 멋 레이어드는 1순위에 올리지 않는다 (2 · 3순위에는 올라온다).

    속 아우터(후드 집업 · 카디건)가 기본템이라 그냥 두면 정렬 7기준 '기본템 수'에서
    한 겹을 이겨 1순위를 10/30이나 차지했다.
    """
    layered = scored(t, fake(t, "C009", style_layered=True, shoes="가죽 스니커즈"))
    plain = scored(t, fake(t, "C033", shoes="러닝화",
                           pieces=[("top", "맨투맨"), ("bottom", "슬랙스")]))
    assert layered.sort_key < plain.sort_key, "멋 레이어드가 정렬에서는 더 앞이다"

    got = rank.pick([layered, plain], count=2)
    assert len(got) == 2
    assert got[0] is plain, "1순위가 멋 레이어드가 됐다"
    assert got[1] is layered, "2순위에는 멋 레이어드가 올라와야 한다"


def test_point_never_first_in_tail_mode(t):
    """T-40: POINT_WHERE에 따라 1순위에 포인트를 올릴지 달라진다.

    기본값은 'always'(회의 합의) — 1순위에도 올린다. 'tail'로 두면 1순위는
    무채색으로 두고 2 · 3순위에만 올린다.
    """
    assert config.POINT_WHERE == "always"          # 기본값
    point = scored(t, fake(t, "C009", shoes="가죽 스니커즈"))
    point = rank.score(t, outfit_mod.Outfit(
        pair_id="C009", pieces=point.outfit.pieces, pair_grade="기본",
        colors=point.outfit.colors, point_color="버건디"),
        point.warmth, wet=False)
    plain = scored(t, fake(t, "C033", shoes="러닝화",
                           pieces=[("top", "맨투맨"), ("bottom", "슬랙스")]))
    assert point.sort_key < plain.sort_key, "포인트가 정렬에서는 앞이다 (T-40)"

    # 기본값('always')에서는 1순위에 올라온다
    assert rank.pick([point, plain], count=1)[0] is point

    # 'tail'로 두면 1순위에서 빠지고 2순위로 간다
    try:
        config.POINT_WHERE = "tail"
        got = rank.pick([point, plain], count=2)
    finally:
        config.POINT_WHERE = "always"
    assert got[0] is plain, "1순위가 포인트 코디가 됐다"
    assert got[1] is point, "2순위에는 포인트가 올라와야 한다"


def test_top_layer_first_rank_needs_basic_grade(t):
    """T-48: 상의 두 겹은 1순위에 '기본' 등급만 ('가능'은 2 · 3순위에서)."""
    def two_tops(pair_id, grade, shoes):
        base = fake(t, pair_id, pieces=[("top", "반소매 티셔츠"), ("bottom", "데님 팬츠"),
                                        ("top", "얇은 니트")],
                    colors=("흰색", "검정", "검정"), shoes=shoes)
        return rank.score(t, outfit_mod.Outfit(
            pair_id=pair_id, pieces=base.pieces, pair_grade="기본",
            colors=base.colors, top_layer_grade=grade),
            scored(t, base).warmth, wet=False)

    possible = two_tops("C009", "가능", "가죽 스니커즈")
    basic = two_tops("C033", "기본", "러닝화")
    assert any("T-48" in r for r in possible.reasons)

    got = rank.pick([possible, basic], count=2)
    assert got[0] is basic, "1순위는 '기본' 등급 두 겹이어야 한다"
    assert got[1] is possible

    # 한 장짜리는 등급이 없어 이 제약을 안 받는다
    single = scored(t, fake(t, "C001", shoes="로퍼"))
    assert single.top_layer_grade is None
    assert rank.pick([single], count=1)[0] is single


def test_point_prefers_accent_color(t):
    """T-40: 강조색 포인트가 기본색 포인트보다 앞 (03 '색 목록'의 강조색)."""
    def with_point(color_name):
        base = fake(t, "C009", shoes="가죽 스니커즈")
        o = outfit_mod.Outfit(pair_id="C009", pieces=base.pieces, pair_grade="기본",
                              colors=base.colors, point_color=color_name)
        return rank.score(t, o, scored(t, base).warmth, wet=False)
    accent = with_point("버건디")      # 강조색
    basic = with_point("네이비")       # 기본색
    assert t.colors["버건디"]["group"] == "강조색"
    assert accent.key["point"] < basic.key["point"] < 0
    assert accent.sort_key < basic.sort_key


def test_style_layer_allowed_first_when_nothing_else(t):
    """멋 레이어드밖에 없으면 1순위도 채운다 — 빈칸으로 내보내지 않는다."""
    layered = scored(t, fake(t, "C009", style_layered=True))
    got = rank.pick([layered], count=1)
    assert [s.outfit.pair_id for s in got] == ["C009"]


def test_warmth_driven_two_layer_can_be_first(t):
    """따뜻함 때문에 필요한 두 겹(T-31)은 1순위에 올 수 있다 (T-33과 다른 점)."""
    warm_two = scored(t, fake(t, "C009", style_layered=False, shoes="가죽 스니커즈"))
    plain = scored(t, fake(t, "C033", shoes="러닝화",
                           pieces=[("top", "맨투맨"), ("bottom", "슬랙스")]))
    got = rank.pick([warm_two, plain], count=1)
    assert got[0] is warm_two


def test_warmth_breaks_ties_only(t):
    """T-30: 다른 기준이 다 같을 때만 따뜻함으로 가른다."""
    w = weather.read(t, temp_min=18, temp_max=18)
    warm_fit = fake(t, "C009", pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠")])
    chilly = fake(t, "C009", pieces=[("top", "반소매 티셔츠"), ("bottom", "반바지")])
    a = rank.score(t, warm_fit, warmth_mod.judge(t, w, warm_fit), wet=False)
    b = rank.score(t, chilly, warmth_mod.judge(t, w, chilly), wet=False)
    assert a.key["warmth"] < b.key["warmth"]
    assert a.sort_key < b.sort_key

    # 앞 기준이 다르면 따뜻함은 못 뒤집는다 ('기본'이 '가능'보다 앞)
    basic_cold = rank.score(t, fake(t, "C009", grade="기본",
                                    pieces=[("top", "반소매 티셔츠"), ("bottom", "반바지")]),
                            warmth_mod.judge(t, w, chilly), wet=False)
    possible_warm = rank.score(t, fake(t, "C033", grade="가능",
                                       pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠")]),
                               warmth_mod.judge(t, w, warm_fit), wet=False)
    assert basic_cold.sort_key < possible_warm.sort_key


# ------------------------------------------- T-59: 자리마다 스타일 하나

def test_pref_style_is_third_rank_key():
    """A-1b: 자리 스타일 가점은 등급 두 기준 바로 뒤다 (12/09 측정).

    10번째였을 때는 스타일을 바꿔도 1위가 거의 그대로였고(상황 30곳 중 7곳은 아주 같음),
    더 앞(1 · 2번째)으로 올리면 상하의 '가능' 조합이 1위에 6% → 37%로 올라왔다.
    """
    assert config.RANK_KEYS[:3] == ("pair_grade", "outer_top", "pref_style")


def test_with_style_rekeys_only_the_bonus(t):
    """with_style은 코디를 그대로 두고 가점만 갈아 끼운다 (T-59)."""
    s = scored(t, fake(t, "C009"))
    styles = t.items["맨투맨"].styles
    assert styles, "맨투맨에 스타일이 붙어 있어야 이 시험이 뜻을 가진다"
    hit = s.with_style(styles[0])
    assert hit.outfit is s.outfit and hit.warmth == s.warmth
    assert hit.slot_style == styles[0]
    assert hit.key["pref_style"] < 0 and hit.style_hits >= 1
    assert tuple(hit.key) == config.RANK_KEYS        # 순서가 흐트러지지 않는다
    # 그 코디에 없는 스타일이면 가점이 0이고, 자리 이름은 그대로 남는다
    miss = s.with_style(next(x for x in t.styles if x not in styles))
    assert miss.key["pref_style"] == 0
    assert any("이 자리는" in r for r in miss.reasons)
    # 같은 코디를 두 번 다시 매겨도 가점이 쌓이지 않는다
    assert hit.with_style(styles[0]).key == hit.key


def _cands(t, sex, temp):
    from engine import candidates
    w = weather.read(t, temp_min=temp, temp_max=temp + 4)
    return candidates.collect_with_legwear(t, w, sex=sex), w


def test_choose_slot_styles_picks_far_apart_styles(t):
    """자리 스타일은 '그날 후보가 많은' 것 중 '서로 먼' 것끼리 (12/09 결정)."""
    cands, _w = _cands(t, "여성", 20)
    got = rank.choose_slot_styles(t, cands, sex="여성")
    assert len(got) == config.OUTFIT_COUNT and len(set(got)) == len(got)
    allowed = t.styles_for_sex(t.styles, "여성")
    assert set(got) <= set(allowed)
    # 서로 '먼' 것 — 02 '스타일 궁합'이 셋 다 OK로 이어지지는 않는다
    assert any(t.style_fit.get(a, {}).get(b) != "OK"
               for a in got for b in got if a != b)
    # 후보가 거의 없는 스타일은 올라오지 않는다 (상위 config.STYLE_SUPPLY_POOL개 안에서 고른다)
    supply = rank._style_supply(t, cands)
    pool = sorted(allowed, key=lambda s: -supply.get(s, 0))[:config.STYLE_SUPPLY_POOL]
    assert set(got) <= set(pool)


def test_choose_slot_styles_is_fixed_and_keeps_user_pick(t):
    """같은 입력이면 같은 스타일 (AGENTS 7번). 사용자가 고른 스타일은 첫 자리에 앉는다."""
    cands, _w = _cands(t, "남성", 20)
    first = rank.choose_slot_styles(t, cands, sex="남성")
    assert first == rank.choose_slot_styles(t, cands, sex="남성")
    picked = rank.choose_slot_styles(t, cands, sex="남성", picked=("미니멀",))
    assert picked[0] == "미니멀" and len(set(picked)) == config.OUTFIT_COUNT
    # 성별 전용 스타일은 섞이지 않는다 (D-03)
    assert "걸리시" not in rank.choose_slot_styles(t, cands, sex="남성")


def test_slot_styles_change_what_each_slot_shows(t):
    """자리마다 그 스타일로 다시 줄 세운다 — 자리가 서로 다른 코디를 보여준다 (T-59)."""
    cands, w = _cands(t, "여성", 20)
    shapes = outfit_mod.build(t, w, cands, sex="여성")
    palettes = color_mod.slot_palettes(t)
    scored_all = []
    for shape in shapes[:120]:
        for colored in color_mod.apply(t, shape, skin="중간 피부",
                                       personal_color="모름", palettes=palettes,
                                       limit=1):
            fixed, warm = warmth_mod.adjust(t, w, colored)
            if warmth_mod.wearable(warm, w):
                scored_all.append(rank.score(t, fixed, warm, wet=False))
    styles = rank.choose_slot_styles(t, cands, sex="여성")
    picked = rank.pick(scored_all, w, slot_styles=styles)
    assert [s.slot_style for s in picked] == list(styles)
    # 자리마다 그 스타일 가점이 매겨져 있다
    for s in picked:
        assert s.key["pref_style"] == -rank._pref_style_count(s.outfit, (s.slot_style,))
