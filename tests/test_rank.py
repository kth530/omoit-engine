"""7단계 정렬 · 3개 고르기."""

from collections import Counter
from dataclasses import replace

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


def test_pair_outer_priority_is_card_local_and_cannot_override_quality(t):
    """T-107: 표의 카드/짝만 보온 중앙 거리보다 앞세우고 기존 품질은 먼저 지킨다."""
    row = next(r for r in t.pairs.values() if r.get('priority_outers'))
    card = row['outer_priority_cards'][0]
    name = row['priority_outers'][0]
    shape = fake(t, row['id'], pieces=[('top', row['top']), ('bottom', row['bottom']), ('outer', name)])
    hit = scored(t, shape).with_style(card)
    key = dict(hit.key, outer_priority=0, warmth_fit=0)
    miss = replace(hit, key=key)
    hit = replace(hit, key=dict(hit.key, warmth_fit=1))
    assert hit.sort_key < miss.sort_key
    worse = replace(hit, key=dict(hit.key, color_challenge=miss.key['color_challenge']+1))
    assert miss.sort_key < worse.sort_key
    other = next(c for c in t.card_styles if c not in row['outer_priority_cards'])
    assert hit.with_style(other).key['outer_priority'] == 0
    changed_pair = replace(shape, pair_id=next(r['id'] for r in t.pairs.values() if not r.get('priority_outers')))
    assert scored(t,changed_pair).with_style(card).key['outer_priority'] == 0


def test_default_slot_options_respect_table_weather_and_existing_cards(t):
    """T-89: 순서는 표를 따르고 앞 카드·성별·한파 제한을 유지한다."""
    from engine import candidates

    for sex in t.default_card_candidates:
        for temp in (-15, 24):
            w = weather.read(t, temp_min=temp, temp_max=temp)
            cands = candidates.collect_with_legwear(t, w, sex=sex)
            base = rank.choose_slot_styles(t, cands, sex=sex, weather=w)
            actual = rank.default_slot_options(t, base, sex=sex, weather=w)
            expected = [card for card in t.default_card_candidates[sex]
                        if card not in base[:-1] and card in t.cards_for_sex(sex)
                        and w.temp_min >= config.CARD_MIN_MORNING.get(card, -99)]
            assert [cards[-1] for cards in actual] == expected
            assert all(cards[:-1] == base[:-1] for cards in actual)


def test_default_card_quality_checks_do_not_force_unfit_replacement(t):
    """T-89: 적당·태그·가능·아우터 금지 기준을 낮추면서 카드를 바꾸지 않는다."""
    s = scored(t, fake(t, 'C009')).with_style(t.card_of('캐주얼'))
    s = replace(s, warmth=replace(s.warmth, outdoor=warmth_mod.OK, indoor=warmth_mod.OK))
    baseline = [s] * config.OUTFIT_COUNT
    assert not rank.default_card_rejections(t, baseline, baseline)
    bad = replace(s, warmth=replace(s.warmth, outdoor=warmth_mod.COLD))
    assert any('적당' in r for r in rank.default_card_rejections(t, [bad, s, s], baseline))
    other = next(card for card in t.card_styles
                 if card not in t.cards_of_item(t.items['맨투맨']))
    assert any('스타일' in r for r in rank.default_card_rejections(
        t, [s, s, s.with_style(other)], baseline))
    possible = replace(s, key=dict(s.key, pair_grade=s.key['pair_grade'] + 1))
    assert any('가능' in r for r in rank.default_card_rejections(t, [s, s, possible], baseline))
    blocked = replace(s, outer_top='빼기')
    assert any('아우터 빼기' in r for r in rank.default_card_rejections(t, [s, s, blocked], baseline))


@pytest.fixture
def alternative_pair(t):
    """T-86 표의 같은 기본 조거 짝을 T-87 품질·중복 검사에 쓴다."""
    card = t.card_of("스포티")
    main = scored(t, fake(t, "C193", pieces=[
        ("top", t.pairs["C193"]["top"]), ("bottom", t.pairs["C193"]["bottom"])],
        shoes="러닝화")).with_style(card)
    other = scored(t, fake(t, "C045", pieces=[
        ("top", t.pairs["C045"]["top"]), ("bottom", t.pairs["C045"]["bottom"])],
        shoes="러닝화")).with_style(card)
    assert main.warmth.outdoor == other.warmth.outdoor == warmth_mod.OK
    return main, other


def test_alternatives_keep_distinct_halfzip_and_collapse_fleece_color_cool(t, alternative_pair):
    """T-87: 같은 금지용 묶음이어도 반지퍼는 별도 형태, 기모·색·쿨은 같은 상하의다."""
    main, other = alternative_pair
    assert main.outfit.by_slot("top")[0].item.bundle == other.outfit.by_slot("top")[0].item.bundle
    assert rank.body_key(t, main.outfit) != rank.body_key(t, other.outfit)
    row = t.pairs[other.outfit.pair_id]
    fleece = next(t.items[name] for name in row["fleece_pairs"] if t.items[name].slot_code == "top")
    pieces = tuple(replace(p, item=fleece, cool=True) if p.slot == "top" else p
                   for p in other.outfit.pieces)
    variant = replace(other, outfit=replace(other.outfit, pieces=pieces,
                                            colors=tuple("검정" for _ in pieces)))
    assert rank.body_key(t, variant.outfit) == rank.body_key(t, other.outfit)
    got = rank.pick_alternatives(t, [main, other, variant], [main], limit=2)
    assert len(got[0]) == 1
    assert got[0][0].outfit == other.outfit
    assert any("T-87" in r for r in got[0][0].reasons)


@pytest.mark.parametrize("key", config.ALTERNATIVE_QUALITY_KEYS)
def test_alternatives_do_not_relax_quality_to_fill_slots(t, alternative_pair, key):
    """T-87: 2순위·등급·주의·색 도전·필요 아우터를 악화시켜 개수를 채우지 않는다."""
    main, candidate = alternative_pair
    assert rank.pick_alternatives(t, [candidate], [main], limit=2)[0]
    worse = replace(candidate, key=dict(candidate.key, **{key: main.key[key] + 1}))
    assert rank.pick_alternatives(t, [worse], [main], limit=2) == [[]]


@pytest.fixture
def basic_overlay_pair(t):
    """T-94: 실제 S45와 C079 등급을 쓰는 카디건 대표·뷔스티에 대안이다."""
    card = t.card_of("페미닌")
    pair = t.pairs["C079"]
    row = next(r for r in t.top_layer
               if r["inner"] == pair["top"] and r["outer_item"] == "뷔스티에")
    main = fake(t, pair["id"], grade=pair["grade"], pieces=[
        ("top", pair["top"]), ("bottom", pair["bottom"]), ("outer", "카디건")],
        shoes="가죽 스니커즈", colors=("아이보리", "검정", "차콜", "검정"))
    layered = fake(t, pair["id"], grade=pair["grade"], pieces=[
        ("top", pair["top"]), ("bottom", pair["bottom"]), ("top", row["outer_item"])],
        shoes="플랫 · 메리제인", colors=("아이보리", "검정", "그레이", "검정"))
    layered = replace(layered, top_layer_grade=row["grade"], pieces=tuple(
        replace(p, role="top2") if p.item.name == row["outer_item"] else p
        for p in layered.pieces))
    return scored(t, main, temp=21).with_style(card), scored(t, layered, temp=21).with_style(card)


def test_basic_overlay_alternative_keeps_actual_unrated_outer_key(t, basic_overlay_pair):
    """T-94: 비교 대상만 제외하며 아우터 없음의 실제 판정·정렬 값은 바꾸지 않는다."""
    main, candidate = basic_overlay_pair
    key = dict(candidate.key)
    assert candidate.outer_top is None and main.outer_top == "기본"
    assert candidate.key["outer_top"] > main.key["outer_top"]
    assert not rank.alternative_quality_rejections(candidate, main)
    got = rank.pick_alternatives(t, [candidate], [main], limit=2)
    assert got[0] and got[0][0].outfit == candidate.outfit
    assert got[0][0].key == key == candidate.key
    assert any("비교 대상 아님 (T-94)" in r for r in got[0][0].reasons)


@pytest.mark.parametrize("key", [k for k in config.ALTERNATIVE_QUALITY_KEYS if k != "outer_top"])
def test_basic_overlay_still_rejects_other_quality_drops(t, basic_overlay_pair, key):
    """T-94: 기본 덧입기라도 등급·색·비·기온·필요 아우터 누락은 완화하지 않는다."""
    main, candidate = basic_overlay_pair
    worse = replace(candidate, key=dict(candidate.key, **{key: main.key[key] + 1}))
    assert key in rank.alternative_quality_rejections(worse, main)
    assert rank.pick_alternatives(t, [worse], [main], limit=2) == [[]]


def test_outer_comparison_exception_is_limited_to_basic_overlay(t, basic_overlay_pair):
    """T-94: 가능 덧입기·단독 상의·아우터 있는 미기재 조합에는 예외를 쓰지 않는다."""
    main, candidate = basic_overlay_pair
    with_outer = replace(candidate.outfit, pieces=candidate.outfit.pieces + (
        outfit_mod.Piece(slot="outer", item=t.items["카디건"]),))
    single = replace(candidate.outfit, top_layer_grade=None)
    possible = replace(candidate.outfit, top_layer_grade="가능")
    for changed in (with_outer, single, possible):
        assert "outer_top" in rank.alternative_quality_rejections(
            replace(candidate, outfit=changed), main)
    assert "outer_top" in rank.alternative_quality_rejections(
        replace(candidate, outer_top="가능"), main)
    for changed in (replace(candidate, outer_top="빼기"),
                    replace(candidate, warmth=replace(candidate.warmth, outdoor=warmth_mod.COLD)),
                    replace(candidate, piece_cards=tuple(frozenset() for _ in candidate.piece_cards))):
        assert rank.pick_alternatives(t, [changed], [main], limit=2) == [[]]


def test_alternative_body_key_ignores_hidden_top_and_outer_changes(t, alternative_pair):
    """T-87: 속 상의·겉옷만 바꿔 같은 상하의를 대안 두 개로 세지 않는다."""
    _main, candidate = alternative_pair
    top = candidate.outfit.by_slot("top")[0]
    lower = candidate.outfit.by_slot("bottom")[0]
    layered = replace(candidate.outfit, pieces=(
        replace(top, role="top2"),
        outfit_mod.Piece(slot="top", role="top", item=t.items["셔츠"]), lower))
    with_outer = replace(layered, pieces=layered.pieces + (
        outfit_mod.Piece(slot="outer", item=t.items["블레이저"]),))
    assert rank.body_key(t, candidate.outfit) == rank.body_key(t, layered)
    assert rank.body_key(t, layered) == rank.body_key(t, with_outer)


def test_alternatives_reject_thermal_style_and_blocked_pairs(t, alternative_pair):
    """T-87: 적당·카드·빼기 조건은 대표 추천의 완화 순서와 독립적으로 지킨다."""
    main, candidate = alternative_pair
    invalid = [replace(candidate, warmth=replace(candidate.warmth, outdoor=warmth_mod.COLD)),
               replace(candidate, warmth=replace(candidate.warmth, indoor=warmth_mod.HOT)),
               replace(candidate, outer_top="빼기"),
               replace(candidate, piece_cards=tuple(frozenset() for _ in candidate.piece_cards))]
    card = main.slot_style
    wrong_inner = next(i for i in t.items.values()
                       if i.slot_code == "outer" and card not in t.cards_of_item(i))
    invalid.append(replace(candidate,
                           outfit=replace(candidate.outfit, pieces=candidate.outfit.pieces + (
                               outfit_mod.Piece(slot="outer", role="outer2", item=wrong_inner),)),
                           piece_cards=candidate.piece_cards + (frozenset(t.cards_of_item(wrong_inner)),)))
    for s in invalid:
        assert rank.pick_alternatives(t, [s], [main], limit=2) == [[]]


def test_alternatives_keep_first_card_layer_and_point_restrictions(t, alternative_pair, monkeypatch):
    """T-87: 첫 카드의 멋 레이어드·포인트·두 겹 등급 제한을 대안에서도 양보하지 않는다."""
    main, candidate = alternative_pair
    monkeypatch.setattr(config, "STYLE_LAYER_NOT_FIRST", True)
    monkeypatch.setattr(config, "POINT_WHERE", "tail")
    variants = [replace(candidate, outfit=replace(candidate.outfit, style_layered=True)),
                replace(candidate, outfit=replace(candidate.outfit, point_color=next(iter(t.colors)))),
                replace(candidate, outfit=replace(candidate.outfit, top_layer_grade="가능"))]
    for s in variants:
        assert rank.pick_alternatives(t, [s], [main], limit=2) == [[]]
        # 둘째 카드는 원래 첫 자리 전용 제한을 받지 않는다.
        assert rank.pick_alternatives(t, [s], [main, main], limit=2)[1]


def test_basic_beats_possible(t):
    a = scored(t, fake(t, "C009", grade="기본"))
    b = scored(t, fake(t, "C033", grade="가능"))
    assert a.sort_key < b.sort_key
    assert "상하의가 '기본' 조합" in a.reasons


def test_warmth_is_the_last_rank_key(t):
    """T-28 · T-30 · T-50: 따뜻함은 먼저 거르는 조건이고, 정렬에서는 맨 뒤(ID 바로 앞)."""
    assert config.RANK_KEYS[0] == "pair_grade"
    assert config.RANK_KEYS[-5:] == ("warmth", "outer_priority", "warmth_fit", "pair_priority", "id")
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


def test_more_pc_recommend_first(t, monkeypatch):
    """T-56: ENABLE_PERSONAL_COLOR=False면 pc_recommend=0 고정, True면 pc_recommend 큰 쪽이 앞."""
    assert scored(t, fake(t, "C009", pc_recommend=2)).key["pc_recommend"] == 0
    monkeypatch.setattr(config, "ENABLE_PERSONAL_COLOR", True)
    a = scored(t, fake(t, "C009", pc_recommend=2))
    b = scored(t, fake(t, "C009", pc_recommend=0))
    assert a.sort_key < b.sort_key


def test_pref_style_is_a_bonus_not_a_filter(t):
    """T-02: 선호 스타일은 가점. 안 맞아도 빠지지 않고 뒤로만 간다."""
    o = fake(t, "C009")
    w = weather.read(t, temp_min=18, temp_max=18)
    warmth = warmth_mod.judge(t, w, o)
    hit = rank.score(t, o, warmth, wet=False, pref_styles=(t.card_of("캐주얼"),))
    # T-66: 묶은 뒤에는 맨투맨이 '깔끔'에도 든다 (미니멀이 깔끔으로 들어가서) —
    # 둘 다 안 붙은 카드로 비교한다
    miss = rank.score(t, o, warmth, wet=False, pref_styles=(t.card_of("걸리시"),))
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


def test_pick_unique_bottom(t):
    """T-123: 한 상황 안에서 세 벌의 하의도 서로 다르게. 못 채우면 겹쳐도 된다 (T-57과 같은 방식)."""
    pool = []
    for pid, top, bottom in (("C001", "맨투맨", "데님 팬츠"),
                             ("C003", "긴소매 티셔츠", "데님 팬츠"),
                             ("C004", "반소매 티셔츠", "슬랙스")):
        pool.append(scored(t, fake(t, pid, pieces=[("top", top), ("bottom", bottom)],
                                   colors=({"맨투맨": "네이비",
                                            "긴소매 티셔츠": "흰색",
                                            "반소매 티셔츠": "베이지"}[top],
                                           {"데님 팬츠": "연청",
                                            "슬랙스": "검정"}[bottom]))))
    got = rank.pick(pool, count=2)
    assert len({s.bottom_key for s in got}) == 2         # 하의가 서로 다르다

    # 하의가 하나뿐이면 제약을 풀어서라도 채운다 (빈칸으로 내보내지 않는다)
    only = [s for s in pool if s.bottom_key == "데님 팬츠"]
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
                                            ("bottom", "트레이닝 반바지")]), temp=25)
    assert tee.outer_key == ("top", "반소매 티셔츠")
    coat = scored(t, fake(t, "C005", pieces=[("top", "두꺼운 니트"),
                                             ("bottom", "기모 슬랙스"),
                                             ("outer", "숏패딩")]), temp=2)
    assert coat.outer_key == ("outer", "숏패딩")


def test_relax_order_starts_with_first_slot_rules(t):
    """첫 카드만 막는 제약(T-33 멋 레이어드 · T-40 포인트 · T-48 두 겹 등급)을 먼저 푼다.

    첫 카드는 다른 제약이 아직 아무것도 안 걸려 있어(쓴 것이 없다) 이 셋만이
    그 카드를 막을 수 있다. 그다음은 다양성(아우터 · 상의 · 신발) · 색 · 조합이다.

    **스타일에 맞는 옷(아우터 · 신발 · 상의)은 거의 맨 뒤다** (T-71 · T-75) — 전에는 4 · 5번째라
    색 · 상의 다양성보다 먼저 버려져, 맞는 아우터가 아홉 개 있는 날에도 카드에
    안 맞는 것이 들어갔다. D-19(룩이 스타일다운 것이 먼저)와 같은 방향이다.
    '빼기'(T-55)만 그보다 뒤에 있다.
    """
    assert rank.RELAX_ORDER[:3] == ("style_layer", "point", "top_layer")
    assert rank.RELAX_ORDER[-5:] == ("style_shoe", "style_bottom", "style_top",
                                     "style_outer", "outer_top")
    assert "practical" not in rank.RELAX_ORDER


def test_style_layer_never_first(t):
    """T-33: 멋 레이어드는 1순위에 올리지 않는다 (2 · 3순위에는 올라온다).

    속 아우터(후드 집업 · 카디건)가 기본템이라 그냥 두면 정렬 7기준 '기본템 수'에서
    한 겹을 이겨 1순위를 10/30이나 차지했다.
    """
    # T-69(태그 수 벌점)가 먼저 끼어들지 않게 신발을 같게 둔다 (가죽 스니커즈 7 vs 러닝화 4)
    layered = scored(t, fake(t, "C009", style_layered=True, shoes="러닝화"))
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
    point = scored(t, fake(t, "C009", shoes="러닝화"))     # T-69: 신발을 같게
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
                                        ("top", "라운드넥 니트")],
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
    warm_two = scored(t, fake(t, "C009", style_layered=False, shoes="러닝화"))
    plain = scored(t, fake(t, "C033", shoes="러닝화",
                           pieces=[("top", "맨투맨"), ("bottom", "슬랙스")]))
    got = rank.pick([warm_two, plain], count=1)
    assert got[0] is warm_two


def test_warmth_breaks_ties_only(t):
    """T-30: 다른 기준이 다 같을 때만 따뜻함으로 가른다."""
    w = weather.read(t, temp_min=18, temp_max=18)
    warm_fit = fake(t, "C009", pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠")])
    chilly = fake(t, "C009", pieces=[("top", "반소매 티셔츠"), ("bottom", "트레이닝 반바지")])
    a = rank.score(t, warm_fit, warmth_mod.judge(t, w, warm_fit), wet=False)
    b = rank.score(t, chilly, warmth_mod.judge(t, w, chilly), wet=False)
    assert a.key["warmth"] < b.key["warmth"]
    assert a.sort_key < b.sort_key

    # 앞 기준이 다르면 따뜻함은 못 뒤집는다 ('기본'이 '가능'보다 앞)
    basic_cold = rank.score(t, fake(t, "C009", grade="기본",
                                    pieces=[("top", "반소매 티셔츠"), ("bottom", "트레이닝 반바지")]),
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
    styles = sorted(t.cards_of_item(t.items["맨투맨"]))
    assert styles, "맨투맨에 카드가 붙어 있어야 이 시험이 뜻을 가진다"
    hit = s.with_style(styles[0])
    assert hit.outfit is s.outfit and hit.warmth == s.warmth
    assert hit.slot_style == styles[0]
    assert hit.key["pref_style"] < 0 and hit.style_hits >= 1
    assert tuple(hit.key) == config.RANK_KEYS        # 순서가 흐트러지지 않는다
    # 그 코디에 없는 스타일이면 가점이 0이고, 자리 이름은 그대로 남는다
    miss = s.with_style(next(x for x in t.card_styles if x not in styles))
    assert miss.key["pref_style"] == 0
    assert any("이 자리는" in r for r in miss.reasons)
    # 같은 코디를 두 번 다시 매겨도 가점이 쌓이지 않는다
    assert hit.with_style(styles[0]).key == hit.key


def _cands(t, sex, temp):
    from engine import candidates
    w = weather.read(t, temp_min=temp, temp_max=temp + 4)
    return candidates.collect_with_legwear(t, w, sex=sex), w


def test_choose_slot_styles_picks_far_apart_styles(t):
    """카드는 '그날 후보가 많은' 묶음 중 '서로 먼' 것끼리 (T-59 · T-66)."""
    cands, _w = _cands(t, "여성", 20)
    got = rank.choose_slot_styles(t, cands, sex="여성")
    assert len(got) == config.OUTFIT_COUNT and len(set(got)) == len(got)
    allowed = t.cards_for_sex("여성")
    assert set(got) <= set(allowed), "카드는 02 '스타일 묶음'의 묶음 이름이다"
    # 서로 '먼' 것 — '묶음 궁합'이 셋 다 OK로 이어지지는 않는다
    assert any(t.card_fit(a, b) != "OK" for a in got for b in got if a != b)
    # 후보가 거의 없는 묶음은 올라오지 않는다 (상위 config.STYLE_SUPPLY_POOL개 안에서)
    supply = rank._style_supply(t, cands)
    pool = sorted(allowed, key=lambda s: -supply.get(s, 0))[:config.STYLE_SUPPLY_POOL]
    assert set(got) <= set(pool)


def test_choose_slot_styles_is_fixed_and_keeps_user_pick(t):
    """같은 입력이면 같은 스타일 (AGENTS 7번). 사용자가 고른 스타일은 첫 자리에 앉는다."""
    cands, _w = _cands(t, "남성", 20)
    first = rank.choose_slot_styles(t, cands, sex="남성")
    assert first == rank.choose_slot_styles(t, cands, sex="남성")
    # 13개 스타일 이름을 줘도 묶음 이름으로 바꿔 앉힌다 (T-66)
    picked = rank.choose_slot_styles(t, cands, sex="남성", picked=("미니멀",))
    assert picked[0] == t.card_of("미니멀") == "깔끔"
    assert len(set(picked)) == config.OUTFIT_COUNT
    # 같은 묶음으로 들어오는 둘은 하나로 합친다
    both = rank.choose_slot_styles(t, cands, sex="남성", picked=("미니멀", "포멀"))
    assert both[0] == "깔끔" and len(set(both)) == config.OUTFIT_COUNT
    # 성별 전용 묶음은 섞이지 않는다 (D-03)
    assert "러블리" not in rank.choose_slot_styles(t, cands, sex="남성")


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
        assert s.key["pref_style"] == -s.card_hits(s.slot_style)


def test_style_filter_keeps_only_matching_outer(t):
    """T-63: 카드 스타일에 맞는 아우터가 있으면 안 맞는 것은 그 카드에서 안 쓴다.

    02 '아이템 스타일'을 그대로 쓴다 — 표를 새로 만들지 않는다. 포멀 카드에 후드 집업이
    오는 것은 스타일이 **정렬 가점으로만** 걸려서였다 (2차 검수 #121).
    """
    assert config.STYLE_SLOT_OUTER_FILTER and config.STYLE_SLOT_SHOE_FILTER
    s = scored(t, fake(t, "C009", pieces=[("top", "맨투맨"), ("bottom", "슬랙스"),
                                          ("outer", "후드 집업")]))
    assert "깔끔" not in t.cards_of_item(t.items["후드 집업"])
    assert not s.slot_fits("깔끔", "outer")
    # 후드 집업은 T-70으로 '스트릿'만 남았다 (D-18: 무난한 옷은 맞는 카드에만)
    assert s.slot_fits(t.card_of("스트릿"), "outer")
    # 코트는 '깔끔'이라 통과한다
    two = scored(t, fake(t, "C009", pieces=[("top", "맨투맨"), ("bottom", "슬랙스"),
                                            ("outer", "겨울 울 코트")]))
    assert two.slot_fits("깔끔", "outer")


def test_claim_order_lets_scarce_styles_pick_first(t):
    """T-63: 쓸 아우터가 적은 카드가 먼저 고른다 (화면 순서는 그대로)."""
    from engine import candidates
    w = weather.read(t, temp_min=14, temp_max=18)
    cands = candidates.collect_with_legwear(t, w, sex="여성")
    # T-111: 후보 폭이 바뀌면 특정 두 카드의 공급이 같아질 수 있어 표에서 차이가 있는 둘을 고른다.
    by_style = {style: sum(style in t.cards_of_item(c.item) for c in cands['outer'])
                for style in t.cards_for_sex('여성')}
    available = {style: count for style, count in by_style.items() if count}
    styles = (max(available, key=available.get), min(available, key=available.get))
    # 어느 쪽이 아우터가 적은지는 표에서 읽는다 (태그가 바뀌면 따라가게)
    supply = [sum(1 for c in cands["outer"] if style in t.cards_of_item(c.item))
              for style in styles]
    assert supply[0] != supply[1]
    scarce = 0 if supply[0] < supply[1] else 1
    assert rank.claim_order(t, cands, styles) == (scarce, 1 - scarce)
    # 끄면 화면 순서대로 고른다
    config.STYLE_SCARCE_FIRST = False
    try:
        assert rank.claim_order(t, cands, styles) == (0, 1)
    finally:
        config.STYLE_SCARCE_FIRST = True


def test_no_outer_goes_back_when_outer_is_wanted(t):
    """T-63: 아우터가 '필수 · 권장'인 구간에서 아우터 없는 코디는 뒤로."""
    o = fake(t, "C009", pieces=[("top", "맨투맨"), ("bottom", "슬랙스")])
    w = weather.read(t, temp_min=14, temp_max=18)
    warm = warmth_mod.judge(t, w, o)
    assert rank.score(t, o, warm, wet=False, outer_need="권장").key["no_outer"] == 1
    assert rank.score(t, o, warm, wet=False, outer_need="없음").key["no_outer"] == 0
    assert rank.score(t, o, warm, wet=False).key["no_outer"] == 0     # 안 주면 안 본다


def test_wide_style_items_go_back(t):
    """D-18 B · T-69: 여러 스타일에 걸친 '무난한' 옷은 카드 1위에서 뒤로 — **지금은 꺼져 있다**.

    02 '아이템 스타일'의 태그 수를 그대로 쓰는 수였다. T-70(태그 2~3개로 정리) ·
    T-73(더비 · 구두를 넷으로)으로 **기준을 넘는 아이템이 하나도 안 남아** 켜도 꺼도
    90줄 중 0줄이 바뀐다. 기능은 남겨 두고 깃발만 내렸다 (`STYLE_SPREAD_PENALTY`).
    """
    assert not config.STYLE_SPREAD_PENALTY           # T-70 · T-73: 기본은 꺼짐
    # 표에서 읽는다 — 기준을 넘는 아이템이 없는 것이 '끈 이유'다
    assert max(len(i.styles) for i in t.items.values()) <= config.STYLE_SPREAD_WIDE

    base = dict(pieces=[("top", "맨투맨"), ("bottom", "데님 팬츠")])
    assert scored(t, fake(t, "C009", shoes="더비 · 구두", **base)).key["style_spread"] == 0

    # 켜면 기준을 넘는 조각만 센다 (더비 · 구두 태그가 다시 넓어지면 쓸 수 있게 남겨 둔다)
    config.STYLE_SPREAD_PENALTY = True
    try:
        broad = replace(t.items["더비 · 구두"],
                        styles=tuple(f"스타일{n}" for n in range(config.STYLE_SPREAD_WIDE + 1)))
        wide = outfit_mod.Outfit(
            pair_id="C009",
            pieces=(outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
                    outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
                    outfit_mod.Piece(slot="shoes", item=broad)),
            pair_grade="기본", style_caution=0, reasons=(), colors=("네이비", "연청", "검정"),
            challenge_count=0, pc_recommend_count=0)
        assert rank._style_spread(wide) == 1
    finally:
        config.STYLE_SPREAD_PENALTY = False

    # '있으면 좋다' 칸(선택)은 세지 않는다
    optional = outfit_mod.Outfit(
        pair_id="C009",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
                outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
                outfit_mod.Piece(slot="shoes", item=t.items["더비 · 구두"],
                                 optional=True)),
        pair_grade="기본", style_caution=0, reasons=(), colors=("네이비", "연청", "검정"),
        challenge_count=0, pc_recommend_count=0)
    assert rank._style_spread(optional) == 0


@pytest.mark.parametrize("name", ["긴소매 원피스", "반소매 · 민소매 원피스", "니트 원피스", "뷔스티에 원피스"])
def test_dress_uses_top_card_filter(t, name):
    """T-80: 원피스의 상의 검사 결과는 표의 원피스 태그를 따른다."""
    outfit = fake(t, "DRESS", pieces=[("dress", name)])
    value = scored(t, outfit)
    cards = t.cards_of_item(t.items[name])
    for card in t.card_styles:
        assert value.slot_fits(card, "top") == (card in cards)
    # 원피스에는 하의가 없으므로 하의 검사가 중복 적용되지 않는다.
    assert value.slot_fits(next(iter(t.card_styles)), "bottom")


def test_dress_does_not_bypass_top_filter_when_matching_top_exists(t):
    """T-80: 원피스가 있는 풀에서도 스타일에 맞는 상의를 먼저 고른다."""
    dress = scored(t, fake(t, "DRESS", pieces=[("dress", "반소매 · 민소매 원피스")]))
    top = scored(t, fake(t, "TOP", pieces=[("top", "반소매 티셔츠"), ("bottom", "데님 팬츠")]))
    style = next(iter(t.cards_of_item(t.items["반소매 티셔츠"]) - t.cards_of_item(t.items["반소매 · 민소매 원피스"])))
    picked = rank.pick([dress, top], slot_styles=(style,))
    assert len(picked) == 1
    assert picked[0].outfit.pair_id == "TOP"


def test_table_card_priority_only_breaks_complete_ties(t):
    """T-82: 표의 카드에서만 ID 전에 우선하며 다른 등급을 뒤집지 않는다."""
    preferred = next(p for p in t.pairs.values() if p.get("tie_priority_cards"))
    card = preferred["tie_priority_cards"][0]
    other = next(p for p in t.pairs.values() if not p.get("tie_priority_cards") and p["id"] < preferred["id"])
    wanted = scored(t, fake(t, preferred["id"])).with_style(card)
    plain = scored(t, fake(t, other["id"])).with_style(card)
    assert wanted.key["pair_priority"] < plain.key["pair_priority"]
    assert wanted.sort_key < plain.sort_key
    assert any("T-82" in reason for reason in wanted.reasons)
    another = next(c for c in t.card_styles if c not in preferred["tie_priority_cards"])
    assert wanted.with_style(another).key["pair_priority"] == 0
    assert not any("T-82" in reason for reason in wanted.with_style(another).reasons)
    worse = replace(wanted, key=dict(wanted.key, pair_grade=1))
    assert plain.sort_key < worse.sort_key


def test_t89_pick_avoids_core_color_jaccard_and_main_color_overlap(t):
    """T-116 합의 #3: 세 카드는 핵심 색 Jaccard>=0.5 및 주조색 동일을 회피하고, 부족 시 완화한다."""
    shapes = {
        "C009": [("top", "맨투맨"), ("bottom", "데님 팬츠")],
        "C003": [("top", "셔츠"), ("bottom", "슬랙스")],
        "C004": [("top", "긴소매 티셔츠"), ("bottom", "코튼 팬츠 · 치노")],
    }
    pool = [
        # C009가 warmth_fit=0.045로 가장 앞서 1번째로 뽑힌다.
        scored(t, fake(t, "C009", pieces=shapes["C009"], colors=("흰색", "검정"))),
        # C003 후보 셋:
        # 1) 검정+흰색: Jaccard=1.0(>=0.5)로 차단
        # 2) 흰색+차콜: 주조색 '흰색' 동일로 차단
        # 3) 네이비+베이지: 핵심 색·주조색 모두 비중복으로 선택
        scored(t, fake(t, "C003", pieces=shapes["C003"], colors=("검정", "흰색"))),
        scored(t, fake(t, "C003", pieces=shapes["C003"], colors=("흰색", "차콜"))),
        scored(t, fake(t, "C003", pieces=shapes["C003"], colors=("네이비", "베이지"))),
        scored(t, fake(t, "C004", pieces=shapes["C004"], colors=("카키", "진청"))),
    ]
    got = rank.pick(pool)
    assert len(got) == 3
    mains = [s.main_color for s in got]
    assert len(set(mains)) == 3, mains
    for i in range(len(got)):
        for j in range(i + 1, len(got)):
            assert rank._jaccard(got[i].core_color_set, got[j].core_color_set) < 0.5

    # 대안이 부족하면 제약을 완화해 3벌을 채운다
    fallback = rank.pick([pool[0], pool[2], pool[4]])
    assert len(fallback) == 3


def test_t91_pick_caps_semi_point_and_dark_brown_outer_to_one(t):
    """T-118: 세 카드 중 준포인트 · 다크브라운 아우터는 최대 1장으로 분산한다 (부족 시 완화)."""
    s1 = scored(t, fake(
        t, "C001",
        pieces=[("outer", "겨울 울 코트"), ("top", "라운드넥 니트"), ("bottom", "슬랙스")],
        colors=("다크브라운", "아이보리", "검정"),
    ), temp=6)
    s2 = scored(t, fake(
        t, "C002",
        pieces=[("outer", "야상"), ("top", "맨투맨"), ("bottom", "데님 팬츠")],
        colors=("카키", "흰색", "흑청"),
    ), temp=6)
    s3 = scored(t, fake(
        t, "C003",
        pieces=[("outer", "숏패딩"), ("top", "후드 티셔츠"), ("bottom", "트레이닝 · 조거 팬츠")],
        colors=("차콜", "그레이", "네이비"),
    ), temp=6)
    s4 = scored(t, fake(
        t, "C004",
        pieces=[("outer", "무스탕"), ("top", "터틀넥"), ("bottom", "코튼 팬츠 · 치노")],
        colors=("네이비", "흰색", "베이지"),
    ), temp=6)
    got = rank.pick([s1, s2, s3, s4])
    assert len(got) == 3
    assert sum(1 for s in got if s.has_semi_or_dark_brown_outer) <= 1

    # 준포인트/다크브라운 아우터뿐인 풀에서도 3장을 채운다
    got_relaxed = rank.pick([s1, s2, replace(s3, outfit=replace(s3.outfit, colors=("브라운", "오트밀", "검정")))])
    assert len(got_relaxed) == 3


def test_card_layer_extension_preserves_existing_order_and_other_cards(t, monkeypatch):
    """T-104: 새 후보가 앞서도 기존 대안을 우선 보존하고 대상 카드 빈 자리만 채운다."""
    w = weather.read(t, temp_min=14, temp_max=18)
    pair_id = next(k for k, p in t.pairs.items()
                   if p.get('top') == '셔츠' and p.get('bottom') == '코튼 팬츠 · 치노')

    def scored(top, role=''):
        """표의 상하의/기본 두 겹으로 검사할 코디를 만든다."""
        parts = (outfit_mod.Piece('top', t.items['셔츠']),
                 outfit_mod.Piece('top', t.items[top], role=role),
                 outfit_mod.Piece('bottom', t.items['코튼 팬츠 · 치노']),
                 outfit_mod.Piece('shoes', t.items['가죽 스니커즈']))
        outfit = outfit_mod.Outfit(pair_id, parts, t.pairs[pair_id]['grade'],
                                  colors=('흰색', '검정', '검정', '검정'))
        return rank.score(t, outfit, warmth_mod.judge(t, w, outfit), wet=False,
                          outer_need=w.outer_need).with_style(config.PREPPY_LAYER_CARD)

    main = scored('카디건', 'top2')
    existing = scored('두꺼운 니트', 'top2')
    added = scored('니트 베스트', 'top2')
    other = existing.with_style(t.card_of('캐주얼'))
    groups = [[existing], [other]]

    def ranked_new_first(*args, **kwargs):
        """새 후보가 기존 후보보다 앞에 정렬되는 경우를 재현한다."""
        return [[added, existing], [added, other]]

    monkeypatch.setattr(rank, 'pick_alternatives', ranked_new_first)
    after = rank.extend_card_alternatives(t, [added], [main, other], groups,
                                          card=config.PREPPY_LAYER_CARD, limit=2)
    assert after[0][0] is existing
    assert after[0][1].outfit == added.outfit
    assert after[1] == groups[1]
    assert groups == [[existing], [other]]
    full = rank.extend_card_alternatives(t, [added], [main, other], groups,
                                         card=config.PREPPY_LAYER_CARD, limit=1)
    assert full == groups


def test_card_layer_excludes_known_bodies_before_limit_and_respects_reserved_slot(t):
    """T-136: 앞선 중복 두 벌을 제외해 전용 후보에 자리를 주고 기존 전용은 보호한다."""
    card = t.card_of('스포티')
    examples = []
    seen = set()
    for row in t.pairs.values():
        if not row.get('bottom') or not all(
                card in t.cards_of_item(t.items[row[slot]]) for slot in ('top', 'bottom')):
            continue
        s = scored(t, fake(t, row['id'], grade=row['grade'], pieces=[
            ('top', row['top']), ('bottom', row['bottom'])])).with_style(card)
        body = rank.body_key(t, s.outfit)
        if body in seen:
            continue
        seen.add(body)
        examples.append(s)
        if len(examples) == 4:
            break
    assert len(examples) == 4
    # T-136: 선택 순서 검증을 위해 품질은 동률·적당으로 두고 표 ID 순서만 남긴다.
    base = examples[0]
    main, first, last, extra = [replace(
        s, warmth=replace(s.warmth, outdoor=warmth_mod.OK, indoor=warmth_mod.OK),
        key=dict(base.key, id=s.outfit.pair_id)) for s in examples]
    assert rank._alternative_allowed(t, extra, main, first=True)
    groups = [[first, last]]
    result = rank.extend_card_alternatives(
        t, [first, last, extra], [main], groups, card=card, limit=2)
    assert [s.outfit for s in result[0]] == [first.outfit, extra.outfit]
    assert result[0][-1].reserved_slot == 'T-104'
    assert groups == [[first, last]]

    protected = [[first, replace(last, reserved_slot='T-105')]]
    assert rank.extend_card_alternatives(
        t, [extra], [main], protected, card=card, limit=2) == protected
    assert rank.extend_card_alternatives(
        t, [extra], [main], [[first]], card=card, limit=1) == [[first]]
    bad = replace(extra, key=dict(extra.key, tier2=main.key['tier2'] + 1))
    assert rank.extend_card_alternatives(
        t, [bad], [main], groups, card=card, limit=2) == groups


def test_family_rotation_lets_a_split_sibling_take_a_card(t, monkeypatch):
    """T-128: 원형이 그 요청에서 이미 쓰이면 **같은 가문의 형제**가 자리를 잡는다.

    세분화는 원형에서 값을 복사해 판정이 늘 동점이고, 동점은 02 짝 ID로 갈려 뒤 번호인
    세분화가 영영 진다 (6-G). 끄면 원형만, 켜면 형제도 나오는지 본다 — 어느 옷이 형제인지는
    **01 '세분화 원형'에서 읽는다**.
    """
    from make_review_sheet import SITUATIONS, _request
    from engine.recommend import recommend

    kids = {i.name for i in t.items.values() if i.split_parent}
    assert kids, "01 '세분화 원형'이 비어 있다"

    def worn(on):
        """상황 몇 개의 대표 90줄에서 아이템이 몇 번 쓰였나."""
        with monkeypatch.context() as ctx:
            ctx.setattr(config, "PREFER_UNUSED_FAMILY", on)
            got = Counter()
            for n in (0, 2, 7, 18, 19):          # 6-G에서 가문이 겹쳤던 상황들
                for o in recommend(_request(SITUATIONS[n]), t)["outfits"]:
                    got.update(i["item"] for i in o["items"])
            return got

    off, on = worn(False), worn(True)
    assert sum(on[k] for k in kids) > sum(off[k] for k in kids), "형제가 더 안 나왔다"
    # 밀려난 것은 **어느 가문의 식구**다 — 가문 밖 옷이 가문 때문에 빠지지는 않는다.
    # (형제가 원형 자리를 그대로 잇는다는 뜻은 아니다. 뒤로 밀린 자리를 동점인 **다른**
    #  가문의 식구가 가져갈 수도 있다 — 그래서 '가문 안'까지만 본다.)
    families = {i.name for i in t.items.values() if i.family}
    assert any(name in families for name in off if on[name] < off[name])


def test_family_rotation_is_pure(t):
    """T-128: 두 번 골라도(같은 입력이면) 결과가 같다 — 엔진은 순수 함수다 (AGENTS 7번)."""
    from make_review_sheet import SITUATIONS, _request
    from engine.recommend import recommend

    request = _request(SITUATIONS[19])
    assert recommend(request, t) == recommend(request, t)
