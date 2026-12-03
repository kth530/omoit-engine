"""7단계 정렬 · 3개 고르기."""

import pytest

from engine import config, load, outfit as outfit_mod, rank, warmth as warmth_mod, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


def fake(t, pair_id, *, grade="기본", caution=0, reasons=(), colors=None,
         pieces=None, tiers=None, shoes=None, challenges=0, pc_recommend=0):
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


def test_warmth_comes_first(t):
    """따뜻함이 앞 기준이라, 색이 완벽해도 추운 쪽이 뒤로 간다."""
    w_cold = weather.read(t, temp_min=5, temp_max=5)
    cold = rank.score(t, fake(t, "C009", grade="기본"),
                      warmth_mod.judge(t, w_cold, fake(t, "C009")), wet=False)
    warm = scored(t, fake(t, "C999", grade="가능"), temp=18)
    assert warm.sort_key < cold.sort_key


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
    """T-01 (12/3 수정): 2순위 아이템이 적은 쪽이 앞. 따뜻함 · 등급 다음이다."""
    assert config.RANK_KEYS.index("tier2") == 2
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


def test_practical_outer_rules(t):
    """T-21: 롱패딩은 1순위 불가 · 최대 1개. 한파에 다른 길이 없으면 풀린다."""
    def coat(pid, outer, bottom):
        return scored(t, fake(t, pid,
                              pieces=[("top", "두꺼운 니트"), ("bottom", "기모 슬랙스"),
                                      ("outer", outer)],
                              colors=("아이보리", bottom, "검정")), temp=2)

    def coat2(pid, outer, bottom):
        return scored(t, fake(t, pid,
                              pieces=[("top", "두꺼운 니트"), ("bottom", "기모 데님 팬츠"),
                                      ("outer", outer)],
                              colors=("아이보리", bottom, "검정")), temp=2)

    pool = [coat("C005", "롱패딩", "검정"), coat2("C007", "롱패딩", "차콜"),
            coat("C008", "숏패딩", "네이비"), coat("C039", "겨울 울 코트", "그레이")]
    w = weather.read(t, temp_min=2, temp_max=6)
    got = rank.pick(pool, w)
    assert not got[0].has_practical_outer                      # 1순위 불가
    assert sum(1 for s in got if s.has_practical_outer) <= 1    # 최대 1개

    # 한파 + 롱패딩 아닌 코디로는 '적당'이 안 될 때 → 풀린다
    cold = weather.read(t, temp_min=-15, temp_max=-10)
    pool_cold = [coat("C005", "롱패딩", "검정"), coat2("C007", "롱패딩", "차콜"),
                 coat("C008", "숏패딩", "네이비")]
    cold_scored = []
    for s in pool_cold:
        cold_scored.append(rank.score(t, s.outfit,
                                      warmth_mod.judge(t, cold, s.outfit), wet=False))
    assert rank._cold_wave_needs_practical(cold_scored, cold) is True
    got_cold = rank.pick(cold_scored, cold)
    assert got_cold[0].has_practical_outer                     # 예외: 1순위 허용
    assert sum(1 for s in got_cold if s.has_practical_outer) == 2   # 최대 1개도 풀림
