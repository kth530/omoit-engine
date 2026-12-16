"""6단계 따뜻함 검사."""

import pytest
from dataclasses import replace

from engine import candidates, config, load, outfit as outfit_mod, warmth as warmth_mod, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


def make(t, pieces, temp_min, temp_max):
    """손으로 한 벌을 만들어 따뜻함만 본다 (01 '안내'의 예시를 그대로)."""
    w = weather.read(t, temp_min=temp_min, temp_max=temp_max)
    built = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=tuple(outfit_mod.Piece(slot=slot, item=t.items[name])
                     for slot, name in pieces),
        pair_grade="기본",
    )
    return w, built


def test_sheet_example_0_to_4(t):
    """01 '안내' 예시: 0~4℃ 숏패딩 + 맨투맨 + 데님 = 1.18 → 기모 맨투맨 = 1.26."""
    w, o = make(t, [("outer", "숏패딩"), ("top", "맨투맨"), ("bottom", "데님 팬츠")], 2, 6)
    assert o.outdoor_clo() == 1.18
    before = warmth_mod.judge(t, w, o)
    assert before.outdoor == warmth_mod.COLD
    assert (round(before.target[0], 2), round(before.target[1], 2)) == (1.23, 1.48)

    fixed, after = warmth_mod.adjust(t, w, o)
    assert fixed.outdoor_clo() == 1.26
    assert after.outdoor == warmth_mod.OK
    assert "기모 맨투맨" in fixed.item_names
    assert any("기모 맨투맨" in r for r in fixed.reasons)


def test_sheet_example_indoor_too_warm(t):
    """01 '안내' 3단계: 터틀넥 + 두꺼운 니트 + 기모 바지 → 실내 더움, 터틀넥을 빼면 적당.

    '안내'의 숫자(1.04 → 0.78)는 기모 바지를 0.35로 잡은 값이다. '아이템 속성'의
    기모 슬랙스는 0.33이라 합계가 1.02 → 0.76이 된다. 판정은 같다.
    """
    w, o = make(t, [("top", "두꺼운 니트"), ("bottom", "기모 슬랙스")], 2, 6)
    assert w.indoor_clo_max == 1

    layered = o.with_pieces(list(o.pieces) + [outfit_mod.Piece(
        slot="inner", item=t.items["터틀넥"])])
    assert layered.indoor_clo() == 1.02
    got = warmth_mod.judge(t, w, layered)
    assert got.indoor == warmth_mod.HOT
    assert "M4" in got.messages

    assert o.indoor_clo() == 0.76
    assert warmth_mod.judge(t, w, o).indoor == warmth_mod.OK


def test_no_indoor_check_above_17(t):
    w, o = make(t, [("top", "셔츠"), ("bottom", "슬랙스")], 20, 24)
    got = warmth_mod.judge(t, w, o)
    assert got.indoor_max is None
    assert got.indoor == warmth_mod.OK
    assert "M4" not in got.messages


def test_m1_vs_m2_by_heattech_gap(t):
    """부족분이 히트텍 clo(0.2) 이하면 M1, 넘으면 M2."""
    w, o = make(t, [("top", "맨투맨"), ("bottom", "데님 팬츠")], 10, 10)
    got = warmth_mod.judge(t, w, o)
    assert got.outdoor == warmth_mod.COLD
    assert got.off_by > t.very_cold_gap_clo
    assert got.messages[0] == "M2"

    w2, o2 = make(t, [("outer", "트렌치코트"), ("top", "맨투맨"),
                      ("bottom", "데님 팬츠")], 10, 10)
    assert o2.outdoor_clo() == 1.07
    got2 = warmth_mod.judge(t, w2, o2)
    assert got2.outdoor == warmth_mod.OK      # 목표 0.90~1.15


def test_m3_when_too_warm(t):
    w, o = make(t, [("outer", "롱패딩"), ("top", "두꺼운 니트"),
                    ("bottom", "기모 슬랙스")], 10, 12)
    got = warmth_mod.judge(t, w, o)
    assert got.outdoor == warmth_mod.HOT
    assert "M3" in got.messages


def test_cool_swap_when_too_warm(t):
    w, o = make(t, [("top", "셔츠"), ("bottom", "슬랙스")], 28, 32)
    before = warmth_mod.judge(t, w, o)
    assert before.outdoor == warmth_mod.HOT   # 0.58 > 목표 최고 0.45
    fixed, after = warmth_mod.adjust(t, w, o)
    # 린넨 · 쿨로 바꿔도 0.48이라 여전히 더움 → 원래 코디를 그대로 둔다
    assert after.outdoor == warmth_mod.HOT
    assert fixed.item_names == o.item_names


def test_cool_swap_succeeds(t):
    w, o = make(t, [("top", "반소매 티셔츠"), ("bottom", "슬랙스")], 28, 32)
    assert o.outdoor_clo() == 0.42            # 목표 0.25~0.45 → 적당
    assert warmth_mod.judge(t, w, o).outdoor == warmth_mod.OK


def test_warmth_rank(t):
    w, o = make(t, [("top", "맨투맨"), ("bottom", "데님 팬츠")], 18, 18)
    assert warmth_mod.warmth_rank(warmth_mod.judge(t, w, o)) == 0
    w2, o2 = make(t, [("top", "맨투맨"), ("bottom", "데님 팬츠")], 12, 12)
    got = warmth_mod.judge(t, w2, o2)
    assert got.outdoor == warmth_mod.COLD and got.off_by <= 0.2
    assert warmth_mod.warmth_rank(got) == 1
    w3, o3 = make(t, [("top", "반소매 티셔츠"), ("bottom", "트레이닝 반바지")], 2, 6)
    assert warmth_mod.warmth_rank(warmth_mod.judge(t, w3, o3)) == 2


def test_fleece_swap_keeps_color(t):
    """T-22: 기모로 바꿔도 그 자리 색이 그대로 남는다 (A3 버그 회귀).

    색을 아이템 이름으로 기록하던 동안에는 '데님 팬츠' → '기모 데님 팬츠'로 바꾸면
    키가 안 맞아 색 · 검색어가 None이 됐다.
    """
    w, o = make(t, [("outer", "숏패딩"), ("top", "맨투맨"), ("bottom", "데님 팬츠")], 2, 6)
    colored = outfit_mod.Outfit(
        pair_id=o.pair_id, pieces=o.pieces, pair_grade=o.pair_grade,
        colors=("검정", "네이비", "진청"))
    assert warmth_mod.judge(t, w, colored).outdoor == warmth_mod.COLD

    fixed, after = warmth_mod.adjust(t, w, colored)
    assert "기모 맨투맨" in fixed.item_names
    assert after.outdoor == warmth_mod.OK
    # 자리마다 색이 그대로 (맨투맨 자리는 네이비)
    assert list(fixed.colors) == ["검정", "네이비", "진청"]
    assert len(fixed.colors) == len(fixed.pieces)
    for piece, chosen in fixed.colored_pieces():
        assert chosen in piece.item.main_colors, (piece.item.name, chosen)


def test_fleece_swap_skipped_when_color_not_in_main(t):
    """기모 쪽 주력 색에 그 색이 없으면 바꾸지 않는다 (R9를 깨뜨리지 않게)."""
    w, o = make(t, [("outer", "숏패딩"), ("top", "맨투맨"), ("bottom", "데님 팬츠")], 2, 6)
    assert "버건디" in t.items["맨투맨"].sub_colors          # 주력 색은 아니다
    assert "버건디" not in t.items["기모 맨투맨"].main_colors
    colored = outfit_mod.Outfit(
        pair_id=o.pair_id, pieces=o.pieces, pair_grade=o.pair_grade,
        colors=("검정", "버건디", "진청"))
    fixed, _after = warmth_mod.adjust(t, w, colored)
    assert "기모 맨투맨" not in fixed.item_names             # 맨투맨 자리는 건너뛴다


def test_adjust_is_deterministic(t):
    w, o = make(t, [("outer", "숏패딩"), ("top", "맨투맨"), ("bottom", "데님 팬츠")], 2, 6)
    a = warmth_mod.adjust(t, w, o)
    b = warmth_mod.adjust(t, w, o)
    assert a[0].item_names == b[0].item_names and a[1] == b[1]


def test_cool_recovery_can_use_outer_without_changing_body_or_color(t):
    """T-88: 21~24℃ 셔켓 조합은 아우터의 기존 보정값만으로 적당해진다."""
    w, o = make(t, [('top', '반소매 티셔츠'), ('bottom', '데님 팬츠'),
                    ('outer', '오버셔츠 · 셔츠 재킷'), ('shoes', '캔버스 스니커즈')], 21, 24)
    o = replace(o, colors=('흰색', '진청', '검정', '검정'))
    assert warmth_mod.judge(t, w, o).outdoor == warmth_mod.HOT
    fixed, after = warmth_mod.adjust(t, w, o)
    assert after.outdoor == after.indoor == warmth_mod.OK
    assert fixed.item_names == o.item_names and fixed.colors == o.colors
    assert [p.slot for p in fixed.pieces if p.cool] == ['outer']
    assert fixed.by_slot('outer')[0].clo == round(
        t.items['오버셔츠 · 셔츠 재킷'].clo + t.items['오버셔츠 · 셔츠 재킷'].cool_delta, 4)
    assert any('T-88' in r for r in fixed.reasons)


def test_two_body_items_can_cool_together_and_obey_budgets(t, monkeypatch):
    """T-88: 한 칸으로 부족한 피케＋슬랙스는 둘을 함께 바꿔야 적당해진다."""
    w, o = make(t, [('top', '카라 · 피케 티셔츠'), ('bottom', '슬랙스'),
                    ('shoes', '가죽 스니커즈')], 28, 32)
    fixed, after = warmth_mod.adjust(t, w, o)
    assert after.outdoor == after.indoor == warmth_mod.OK
    assert {p.slot for p in fixed.pieces if p.cool} == {'top', 'bottom'}
    monkeypatch.setattr(config, 'COOL_RECOVERY_MAX_SWAPS', 1)
    assert warmth_mod.adjust(t, w, o)[0] == o
    monkeypatch.setattr(config, 'COOL_RECOVERY_MAX_SWAPS', 2)
    monkeypatch.setattr(config, 'COOL_RECOVERY_MAX_VARIANTS', 1)
    assert warmth_mod.adjust(t, w, o)[0] == o


def test_existing_adequate_and_single_swap_success_are_kept(t, monkeypatch):
    """T-88: 이미 적당하거나 기존 한 칸 보정으로 해결되면 새 조합을 찾지 않는다."""
    def fail(*args, **kwargs):
        """이 경로에서 추가 탐색을 호출하면 실패시킨다."""
        raise AssertionError('기존 성공 결과를 추가 소재 탐색으로 바꾸면 안 된다')

    monkeypatch.setattr(warmth_mod, '_recover_cool', fail)
    w, o = make(t, [('top', '셔츠'), ('bottom', '슬랙스'), ('shoes', '가죽 스니커즈')], 21, 24)
    assert warmth_mod.adjust(t, w, o)[0] == o
    w, o = make(t, [('top', '카라 · 피케 티셔츠'), ('bottom', '슬랙스'),
                    ('shoes', '가죽 스니커즈')], 28, 32)
    # 이미 쿨인 상의는 다시 감산하지 않고, 기존 단일 하의 보정으로 해결한다.
    o = o.with_pieces([replace(p, cool=True) if p.slot == 'top' else p for p in o.pieces])
    fixed, after = warmth_mod.adjust(t, w, o)
    assert after.outdoor == after.indoor == warmth_mod.OK
    assert fixed.by_slot('top')[0].clo == o.by_slot('top')[0].clo


@pytest.mark.parametrize('pieces,hot_slot', [
    ([('outer', '숏패딩'), ('outer', '블레이저'), ('top', '맨투맨'),
      ('bottom', '슬랙스'), ('shoes', '가죽 스니커즈')], 'outdoor'),
    ([('outer', '경량 패딩'), ('top', '셔츠'), ('top', '두꺼운 니트'),
      ('bottom', '기모 슬랙스'), ('shoes', '가죽 스니커즈')], 'indoor'),
])
def test_winter_heat_does_not_enable_cool_materials(t, monkeypatch, pieces, hot_slot):
    """T-60·T-88: 겨울 야외·실내가 더워도 기온 조건 없이 쿨 소재로 바꾸지 않는다."""
    w, o = make(t, pieces, 2, 6)
    o = o.with_pieces([replace(p, role='outer2') if p.item.name == '블레이저' else p
                       for p in o.pieces])
    assert getattr(warmth_mod.judge(t, w, o), hot_slot) == warmth_mod.HOT
    fixed, _after = warmth_mod.adjust(t, w, o)
    assert fixed == o and not any(p.cool for p in fixed.pieces)
    # 제한을 없애면 실제로 보정되므로 겨울 회귀를 막는 조건을 확인한다.
    monkeypatch.setattr(config, 'COOL_SWAP_NEEDS_TEMP', False)
    assert any(p.cool for p in warmth_mod.adjust(t, w, o)[0].pieces)


def test_cold_outdoor_never_uses_cool_rescue_or_relaxes_heat_limit(t):
    """T-88: 낮이 더워도 추운 야외를 쿨로 보정하지 않고, 실패 코디는 적당으로 표시하지 않는다."""
    w, o = make(t, [('top', '셔츠'), ('bottom', '슬랙스')], 2, 24)
    assert warmth_mod._cool_twin(t, w, o.by_slot('top')[0]) is not None
    assert warmth_mod.judge(t, w, o).outdoor == warmth_mod.COLD
    assert warmth_mod.adjust(t, w, o)[0] == o
    w, o = make(t, [('top', '셔츠'), ('bottom', '슬랙스')], 28, 32)
    fixed, after = warmth_mod.adjust(t, w, o)
    assert fixed == o and after.outdoor == warmth_mod.HOT


def test_base_tee_heat_allowance_is_limited_to_added_tee(t):
    """T-97: 원래 적당·실내 적당·속티 추가량 이내 야외 초과만 허용한다."""
    from dataclasses import replace
    from engine import outfit, weather, warmth
    w = weather.read(t, temp_min=21, temp_max=24)
    half = t.items['하프집업 맨투맨']
    old = outfit.Outfit('C193', (
        outfit.Piece('top', half),
        outfit.Piece('bottom', t.items['트레이닝 · 조거 팬츠']),
        outfit.Piece('shoes', t.items['러닝화'])), '기본',
        colors=('검정', '검정', '검정'))
    new, added = outfit.add_base_tee(t, w, old, sex='여성')
    before = warmth.judge(t, w, old)
    after = warmth.judge(t, w, new)
    assert warmth.base_tee_heat_allowed(before, after, added)
    assert after.outdoor == warmth.HOT
    assert not warmth.base_tee_heat_allowed(replace(before, outdoor=warmth.HOT), after, added)
    assert not warmth.base_tee_heat_allowed(before, replace(after, indoor=warmth.HOT), added)
    too_hot = replace(after, outdoor_clo=after.target[1] + added + .01)
    assert not warmth.base_tee_heat_allowed(before, too_hot, added)
    assert not warmth.base_tee_heat_allowed(before, after, 0)
