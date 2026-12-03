"""7단계 정렬 · 3개 고르기."""

import pytest

from engine import config, load, outfit as outfit_mod, rank, warmth as warmth_mod, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


def fake(t, pair_id, *, grade="기본", caution=0, reasons=(), colors=None, pieces=None):
    pieces = pieces or [("top", "맨투맨"), ("bottom", "데님 팬츠")]
    return outfit_mod.Outfit(
        pair_id=pair_id,
        pieces=tuple(outfit_mod.Piece(slot=s, item=t.items[n]) for s, n in pieces),
        pair_grade=grade,
        style_caution=caution,
        reasons=tuple(reasons),
        colors=colors or {"top:맨투맨": "네이비", "bottom:데님 팬츠": "연청"},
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
    a = scored(t, fake(t, "C009", reasons=("색 짝 네이비–연청 '추천'",)))
    b = scored(t, fake(t, "C009", reasons=("색 짝 카키–브라운 '도전'",)))
    assert a.sort_key < b.sort_key
    assert "색 짝이 모두 '추천'" in a.reasons


def test_more_pc_recommend_first(t):
    a = scored(t, fake(t, "C009", reasons=("퍼스널컬러 '추천' 색 2칸 (P3 · P6)",)))
    b = scored(t, fake(t, "C009", reasons=("퍼스널컬러 '추천' 색 0칸 (P3 · P6)",)))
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
    light = fake(t, "C009", colors={"top:맨투맨": "검정", "bottom:데님 팬츠": "연청"})
    dark = fake(t, "C009", colors={"top:맨투맨": "검정", "bottom:데님 팬츠": "검정"})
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
        # 같은 조합에서 색만 다른 변형도 섞어 둔다
        pool.append(scored(t, fake(
            t, pid, pieces=pieces,
            colors={f"{s}:{n}": "검정" for s, n in pieces})))
    got = rank.pick(pool)
    assert len(got) == config.OUTFIT_COUNT
    assert len({s.outfit.pair_id for s in got}) == config.OUTFIT_COUNT


def test_pick_drops_identical_shapes(t):
    """같은 아이템 묶음을 두 번 보여주지 않는다 (조합 ID가 달라도)."""
    pool = [scored(t, fake(t, pid)) for pid in ("C001", "C003", "C004")]
    assert len({s.outfit.item_names for s in pool}) == 1
    assert len(rank.pick(pool)) == 1


def test_pick_falls_back_when_not_enough_pairs(t):
    """조합이 모자라면 모양이 다른 것으로 채운다 (빈칸으로 내보내지 않는다)."""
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
