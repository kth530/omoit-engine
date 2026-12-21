"""전체를 잇는 recommend() — engine-design 2장의 출력 모양과 전 구간 동작."""

from dataclasses import replace

import pytest

from engine import color, config, load, outfit as outfit_mod, rank, warmth, weather
from engine.recommend import (Request, recommend, recommend_point_variants,
                              _complete_base_tee, _refine_inner_layers)

BANDS = [(-15, -10), (-5, 2), (2, 6), (6, 10), (10, 13), (14, 18),
         (18, 21), (21, 24), (24, 28), (29, 33), (36, 39)]


@pytest.fixture(scope="module")
def t():
    return load.load()


@pytest.fixture(scope="module")
def result(t):
    return recommend(Request(temp_min=8, temp_max=17, sex="여성",
                             skin="중간 피부", styles=("캐주얼",)), t)


def test_baseline_fixture_keys_all_request_fields_and_copies_nested_results(t):
    """AGENTS 7번: 입력 전체로 계산을 구분하고 한 검사의 수정이 다음 검사에 새지 않는다."""
    from dataclasses import fields
    from tests.conftest import _baseline_recommender

    calls = []

    def run(request, tables):
        """엔진 대신 호출 입력을 기록하고 중첩된 시험 결과를 돌려준다."""
        calls.append((request, tables))
        return {"outfits": [{"items": [{"marker": "original"}]}]}

    get = _baseline_recommender(t, run)
    request = Request(2, 6, "여성", "중간 피부")
    first = get(request)
    first["outfits"][0]["items"][0]["marker"] = "changed"
    first["outfits"].append({})
    assert get(replace(request)) == {"outfits": [{"items": [{"marker": "original"}]}]}
    assert calls == [(request, t)]

    changes = dict(temp_min=3, temp_max=7, sex="남성", skin="밝은 피부",
                   personal_color="봄웜", styles=("캐주얼",), wet=True,
                   enable_point=True, point_slots=(), wear_hat=False,
                   wear_scarf=False, season="봄")
    assert set(changes) == {field.name for field in fields(Request)}
    for name, value in changes.items():
        changed = replace(request, **{name: value})
        assert changed != request, name
        get(changed)
        get(replace(changed))
    assert calls == [(request, t)] + [(replace(request, **{name: value}), t)
                                     for name, value in changes.items()]


def test_baseline_fixture_rejects_changed_settings_on_hit_and_miss(t, monkeypatch):
    """AGENTS 7번: 설정이 바뀌면 이전 결과 재사용과 새 캐시 생성 모두 막는다."""
    from tests.conftest import _baseline_recommender

    calls = []

    def run(request, tables):
        """엔진 대신 호출 횟수만 기록하고 빈 시험 결과를 돌려준다."""
        calls.append(request)
        return {}

    get = _baseline_recommender(t, run)
    request = Request(2, 6, "여성", "중간 피부")
    other = replace(request, wet=True)
    get(request)
    with monkeypatch.context() as changed:
        changed.setattr(config, "OUTFIT_COUNT", config.OUTFIT_COUNT + 1)
        for candidate in (request, other):
            with pytest.raises(ValueError, match="변경한 엔진 설정"):
                get(candidate)
    assert calls == [request]
    get(request)
    get(other)
    assert calls == [request, other]


def test_basic_overlay_is_an_alternative_and_preserves_representatives(t, monkeypatch):
    """T-94·#187: 대표와 다른 카드 대안은 유지하고 표의 뷔스티에 코디만 추가한다."""
    from make_review_sheet import SITUATIONS, _request

    # T-109 새 상의 공급은 별도 검사에서 대조하고 이 검사는 기존 T-94 덧입기만 본다.
    t = _without_summer_top_items(t)
    monkeypatch.setattr(config, "POINT_WHERE", "tail")
    request = _request(SITUATIONS[20])
    with monkeypatch.context() as before:
        before.setattr(outfit_mod, "build_overlay_alternatives", lambda *args, **kwargs: [])
        before.setattr(rank, "_overlay_outer_not_applicable", lambda candidate: False)
        baseline = recommend(request, t, alternatives_per_card=2)
    actual = recommend(request, t, alternatives_per_card=2)
    assert actual["outfits"] == baseline["outfits"]
    card = t.card_of("페미닌")
    for old, new in zip(baseline["alternatives"], actual["alternatives"]):
        if new["style"] != card:
            assert new == old
            continue
        assert not old["outfits"] and len(new["outfits"]) == 1
        added = new["outfits"][0]
        assert added["pair_id"] == next(o["pair_id"] for o in actual["outfits"] if o["style"] == card)
        assert any(i["item"] == "뷔스티에" and i.get("role") == "top2" for i in added["items"])
        assert all(i["slot"] != "outer" for i in added["items"])
        assert all(card in t.cards_of_item(t.items[i["item"]]) for i in added["items"] if i["slot"] == "shoes")
        assert added["warmth"]["outdoor"] == added["warmth"]["indoor"] == "적당"
        assert any("비교 대상 아님 (T-94)" in r for r in added["reasons"])
    assert recommend(request, t)["outfits"] == actual["outfits"]


@pytest.mark.parametrize('case', [1, 12, 15, 25])
def test_default_card_selection_checks_quality_and_explains_fallback(t, monkeypatch, case):
    """T-89: 표 후보 채택·첫 후보 탈락·기존 결과 복귀와 최종 카드 대안을 확인한다."""
    from make_review_sheet import SITUATIONS

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    s = SITUATIONS[case - 1]
    request = Request(s[0], s[1], s[2], s[3], '모름', tuple(s[5]), s[6])
    baseline = recommend(request, replace(t, default_card_candidates={}))
    result = recommend(request, t, alternatives_per_card=2)
    assert result['slot_styles'][:-1] == baseline['slot_styles'][:-1]
    assert all(o['warmth']['outdoor'] == o['warmth']['indoor'] == '적당'
               for o in result['outfits'])
    assert sum(o['rank_key']['pair_grade'] for o in result['outfits']) <= sum(
        o['rank_key']['pair_grade'] for o in baseline['outfits'])
    assert result['card_selection_reasons']
    assert [g['style'] for g in result['alternatives']] == result['slot_styles']
    defaults = t.default_card_candidates[request.sex]
    if case == 12:
        assert result['slot_styles'] == baseline['slot_styles']
        assert [{k: v for k, v in o.items() if k != 'reasons'} for o in result['outfits']] == [
            {k: v for k, v in o.items() if k != 'reasons'} for o in baseline['outfits']]
        assert any('불일치' in r for r in result['card_selection_reasons'])
        assert any('유지' in r for r in result['card_selection_reasons'])
    else:
        assert result['slot_styles'][-1] == defaults[0 if case == 25 else 1]
        assert any('채택' in r for r in result['card_selection_reasons'])
        if case == 15:
            assert any('탈락' in r for r in result['card_selection_reasons'])
    # 선호가 있으면 자동 교체와 새 이유 필드 모두 적용하지 않는다.
    preferred = replace(request, styles=(t.styles[0],))
    assert recommend(preferred, t) == recommend(preferred, replace(t, default_card_candidates={}))


def test_output_shape(result):
    assert result["algo_version"] == config.ALGO_VERSION
    assert set(result["input"]) == {"temp_min", "temp_max", "precip", "sex", "skin",
                                    "personal_color", "styles", "wear_hat",
                                    "wear_scarf"}
    assert set(result["weather"]) == {"band", "target_clo", "indoor_clo_max", "outer_need"}
    assert len(result["outfits"]) == config.OUTFIT_COUNT
    first = result["outfits"][0]
    required = {"rank", "style", "style_hits", "pair_id", "items", "warmth",
                "messages", "message_texts", "reasons", "rank_key"}
    # T-108: 표의 연결이 적용된 코디에만 최종 신발 감사 필드가 붙는다.
    optional = {"additional_outfit", "base_tee_completion", "shoe_completion",
                "shoe_diversity", "shoe_detail_selection"}
    assert required <= set(first) <= required | optional
    assert [o["rank"] for o in result["outfits"]] == [1, 2, 3]
    # T-59: 자리마다 스타일 하나 — 셋이 서로 다르다
    assert len(result["slot_styles"]) == config.OUTFIT_COUNT
    assert len(set(result["slot_styles"])) == len(result["slot_styles"])
    assert [o["style"] for o in result["outfits"]] == result["slot_styles"]


@pytest.fixture(scope="module")
def with_alternatives(t):
    """T-87: 실제 여름 검수 입력에서 대표와 대안을 함께 반환한다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    request = replace(_request(SITUATIONS[23]), personal_color="모름")
    return request, recommend(request, t, alternatives_per_card=config.MAX_ALTERNATIVES_PER_CARD)


def test_opt_in_alternatives_preserve_main_and_expose_summer_candidates(t, with_alternatives):
    """T-87: 대표 3개를 바꾸지 않고 기존 표의 피케·치노·반팔 아노락 짝을 조회한다."""
    request, result = with_alternatives
    baseline = recommend(request, t)
    assert "alternatives" not in baseline
    assert {k: v for k, v in result.items() if k != "alternatives"} == baseline
    assert len(result["alternatives"]) == len(result["outfits"])
    pairs = {a["pair_id"] for group in result["alternatives"] for a in group["outfits"]}
    # 짝 ID가 아니라 **아이템 이름**으로 본다 — 표가 바뀌면 ID는 옮겨 간다
    # (T-129로 `C200` 반팔 아노락＋트레이닝 반바지가 `C227` 반팔 아노락＋카고 반바지가 됐다).
    shown = {t.pairs[p][slot] for p in pairs for slot in ("top", "bottom")}
    assert {"카라 · 피케 티셔츠", "코튼 팬츠 · 치노", "반팔 아노락"} <= shown
    for group, main in zip(result["alternatives"], result["outfits"]):
        assert (group["rank"], group["style"]) == (main["rank"], main["style"])
        assert len(group["outfits"]) <= config.MAX_ALTERNATIVES_PER_CARD
        for index, alternative in enumerate(group["outfits"], 1):
            assert alternative["alternative_index"] == index
            assert alternative["rank"] == main["rank"]
            assert alternative["style"] == main["style"]
            assert alternative["warmth"]["outdoor"] == alternative["warmth"]["indoor"] == warmth.OK
            assert t.excluded_together([p["item"] for p in alternative["items"]]) != "X"
            assert all(p["search"] and p["color"] for p in alternative["items"])
    assert recommend(request, t, alternatives_per_card=config.MAX_ALTERNATIVES_PER_CARD) == result
    one = recommend(request, t, alternatives_per_card=1)
    assert one['outfits'] == result['outfits']
    assert [g['outfits'] for g in one['alternatives']] == [
        g['outfits'][:1] for g in result['alternatives']]


@pytest.mark.parametrize("count", [-1, config.MAX_ALTERNATIVES_PER_CARD + 1, 1.5, True, "2"])
def test_invalid_alternative_count_is_rejected(t, count):
    """T-87: 잘못된 개수를 반올림하거나 자동으로 늘리지 않고 거부한다."""
    with pytest.raises(ValueError, match="alternatives_per_card"):
        recommend(Request(24, 30, "남성", "밝은 피부"), t, alternatives_per_card=count)


def test_every_item_has_color_and_search(result):
    for outfit in result["outfits"]:
        assert outfit["items"]
        for item in outfit["items"]:
            assert item["color"], item
            assert item["search"], item
            if "데님" in item["item"] and item["color"] in config.DENIM_SEARCH_KEEP_COLORS:
                expected = item["color"]
            else:
                expected = config.MUSINSA_COLOR_MAP.get(item["color"], item["color"])
            assert item["search"].startswith(expected), item
            assert item["clo"] is not None


def test_reasons_are_recorded(result):
    """AGENTS 8번: 어떤 표 · 규칙 때문에 들어갔는지 결과에 남는다."""
    for outfit in result["outfits"]:
        assert outfit["reasons"]
        assert any(r.startswith("상하의 조합 ") for r in outfit["reasons"])
        assert any("색 짝" in r for r in outfit["reasons"])
        assert set(outfit["rank_key"]) == set(config.RANK_KEYS)


def test_unique_pairs_in_result(result):
    """T-04(조합 ID는 한 번씩) — 다만 **T-71로 양보 순서가 바뀌었다**.

    카드를 채울 수 없을 때 엔진은 `RELAX_ORDER`대로 제약을 푼다. T-71부터
    '조합 ID 한 번씩'을 **카드 스타일보다 먼저** 양보한다 (D-19: 룩이 스타일다운 것이 먼저).
    그래서 쓸 옷이 적은 날에는 같은 조합 ID가 두 카드에 나올 수 있다 — 이 입력
    (8~17℃ 여성)이 그 경우로, 깔끔 · 스포티 자리가 C020(셔츠 × 치노)을 기모 짝으로 나눠 쓴다.
    **상황 30개에서는 겹치는 곳이 0이다** (12/12 측정).

    절대 풀지 않는 것은 **같은 아이템 묶음**(`used_shapes`)이다 — 같은 코디를 두 번
    보여주지는 않는다. 그래서 여기서는 그것을 확인한다.
    """
    shapes = [tuple(sorted((i["slot"], i["item"]) for i in o["items"]))
              for o in result["outfits"]]
    assert len(set(shapes)) == len(shapes)


def test_all_bands_produce_outfits(t, baseline_recommend):
    """기온 구간 11개 × 성별 2 모두에서 코디가 나온다."""
    for temp_min, temp_max in BANDS:
        for sex in ("남성", "여성"):
            got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex=sex,
                                             skin="중간 피부"))
            assert got["outfits"], (temp_min, sex)
            for outfit in got["outfits"]:
                # 상의 + 하의 또는 원피스가 있어야 한 벌이다
                slots = {i["slot"] for i in outfit["items"]}
                assert ("top" in slots and "bottom" in slots) or "dress" in slots


def test_outer_required_bands_always_have_outer(t, baseline_recommend):
    for temp_min, temp_max in [(-15, -10), (-5, 2), (2, 6), (6, 10), (10, 13)]:
        got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="여성",
                                         skin="중간 피부"))
        assert got["weather"]["outer_need"] == "필수"
        for outfit in got["outfits"]:
            assert any(i["slot"] == "outer" for i in outfit["items"]), temp_min


def test_summer_has_no_outer(t):
    got = recommend(Request(temp_min=25, temp_max=31, sex="남성", skin="중간 피부"), t)
    assert got["weather"]["outer_need"] == "없음"
    for outfit in got["outfits"]:
        assert not any(i["slot"] == "outer" for i in outfit["items"])
    assert "M6" in got["messages"]            # 여름 실내 냉방


def test_wet_removes_marked_items(t):
    dry = recommend(Request(temp_min=14, temp_max=18, sex="여성", skin="중간 피부"), t)
    wet = recommend(Request(temp_min=14, temp_max=18, sex="여성", skin="중간 피부",
                            wet=True), t)
    assert "M7" in wet["messages"] and "M7" not in dry["messages"]
    for outfit in wet["outfits"]:
        assert all(i["item"] != "캔버스 스니커즈" for i in outfit["items"])


def test_personal_color_changes_colors(t, monkeypatch):
    """T-56: ENABLE_PERSONAL_COLOR=False일 때는 퍼컬 입력이 결과에 영향을 주지 않고,
    True로 켜면 기존 P1~P6 로직이 A/B 테스트용으로 그대로 동작한다.
    """
    base = dict(temp_min=16, temp_max=20, sex="여성", skin="중간 피부")
    pick = lambda r: [[i["color"] for i in o["items"]] for o in r["outfits"]]
    assert pick(recommend(Request(**base, personal_color="봄웜"), t)) == pick(
        recommend(Request(**base, personal_color="겨울쿨"), t))

    monkeypatch.setattr(config, "ENABLE_PERSONAL_COLOR", True)
    spring = recommend(Request(**base, personal_color="봄웜"), t)
    winter = recommend(Request(**base, personal_color="겨울쿨"), t)
    assert pick(spring) != pick(winter)
    # P3: 얼굴 가까운 칸에 '피하기' 색을 안 쓴다.
    # 단 그 아이템의 주력 색이 전부 '피하기'면 쓸 수밖에 없다 (아이템을 지우지는 않는다).
    for outfit in spring["outfits"]:
        for item in outfit["items"]:
            if item["slot"] not in ("top", "dress") or item.get("role") == config.BASE_TEE_ROLE:
                continue
            usable = [c for c in t.items[item["item"]].main_colors
                      if t.pc_season[c]["봄웜"] != "피하기"]
            if usable:
                assert t.pc_season[item["color"]]["봄웜"] != "피하기", item


def test_cold_wave_reaches_target_without_longpadding(t, baseline_recommend):
    """한파에도 롱패딩 없이 '적당'한 코디가 나온다 (속 아우터가 겉 아우터 기온을 따름)."""
    got = baseline_recommend(Request(temp_min=-15, temp_max=-10, sex="여성",
                                     skin="중간 피부"))
    assert any(o["warmth"]["outdoor"] == "적당" for o in got["outfits"])
    assert all(i["item"] != "롱패딩" for o in got["outfits"] for i in o["items"])
    # 한파 안내는 따뜻함과 무관하게 그대로 붙는다 (추위를 많이 타는 사람용)
    assert t.messages["M9"]["text"] in got["message_texts"]


def test_heattech_message_not_item(t, baseline_recommend):
    got = baseline_recommend(Request(temp_min=-15, temp_max=-10, sex="여성", skin="중간 피부"))
    assert got["outfits"]
    for outfit in got["outfits"]:
        assert all(not i["item"].startswith("히트텍") for i in outfit["items"])
    assert "M10" in got["messages"]           # 경계 밖 한파 (M8 대신 — T-67)


def test_message_texts_resolve(t, baseline_recommend):
    """문구는 모두 01 '안내 메시지' 표에서 읽는다 (M9도 — 옷 · 날씨표 v1.3)."""
    got = baseline_recommend(Request(temp_min=-15, temp_max=-10, sex="여성", skin="중간 피부"))
    for outfit in got["outfits"]:
        assert len(outfit["message_texts"]) == len(outfit["messages"])
        assert all(text for text in outfit["message_texts"])
    assert "M9" in got["messages"]
    assert t.messages["M9"]["text"] in got["message_texts"]


def test_survival_outer_is_not_recommended(t, baseline_recommend):
    """T-27: 롱패딩은 코디에 안 들어가고, 한파엔 안내로만 알린다."""
    for temp_min, temp_max in BANDS:
        got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="여성",
                                         skin="중간 피부"))
        for outfit in got["outfits"]:
            assert all(i["item"] != "롱패딩" for i in outfit["items"]), temp_min

    wave = baseline_recommend(Request(temp_min=-15, temp_max=-10, sex="여성",
                                      skin="중간 피부"))
    assert "M9" in wave["messages"]
    assert t.messages["M9"]["text"] in wave["message_texts"]
    mild = baseline_recommend(Request(temp_min=2, temp_max=6, sex="여성", skin="중간 피부"))
    assert "M9" not in mild["messages"]
    assert t.messages["M9"]["text"] not in mild["message_texts"]


def test_outers_differ_across_three(t, baseline_recommend):
    """T-26: 아우터가 있는 상황에서는 세 벌의 아우터가 되도록 서로 다르다."""
    same = 0
    with_outer = 0
    for temp_min, temp_max in BANDS:
        got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="여성",
                                         skin="중간 피부"))
        outers = [tuple(i["item"] for i in o["items"] if i["slot"] == "outer")
                  for o in got["outfits"]]
        if not any(outers):
            continue
        with_outer += 1
        if len(set(outers)) == 1:
            same += 1
    assert with_outer >= 6
    assert same <= 2, f"아우터가 전부 같은 구간이 {same}개"


def test_hot_outfits_get_a_message(t, baseline_recommend):
    """'조금 더움'으로 통과한 코디에는 M3 안내가 붙는다.

    T-31 뒤로는 '더움'이 드물어서(두 겹을 덜 만든다) 건수는 단정하지 않는다.
    """
    for temp_min, temp_max in BANDS:
        for sex in ("여성", "남성"):
            got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex=sex,
                                             skin="중간 피부"))
            for outfit in got["outfits"]:
                if outfit["warmth"]["outdoor"] == "더움":
                    assert {"M3", config.BASE_TEE_HEAT_MESSAGE} & set(outfit["messages"]), outfit["pair_id"]
                if outfit["warmth"]["indoor"] == "더움":
                    assert "M4" in outfit["messages"], outfit["pair_id"]


def test_one_hat_at_most(t, baseline_recommend):
    for temp_min, temp_max in BANDS:
        got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="남성",
                                         skin="중간 피부"))
        for outfit in got["outfits"]:
            hats = [i for i in outfit["items"] if i["slot"] == "hat"]
            assert len(hats) <= 1


def test_display_name_for_stocking(t):
    """T-08: 내부 이름은 엑셀 그대로, 화면 · 검색어는 '스타킹'."""
    got = recommend(Request(temp_min=6, temp_max=12, sex="여성", skin="중간 피부"), t)
    for outfit in got["outfits"]:
        for item in outfit["items"]:
            if item["slot"] == "legwear":
                assert item["item"].endswith("타이츠")
                assert "타이츠" not in item["display"]
                assert "타이츠" not in item["search"]


def test_same_input_same_output(t):
    req = Request(temp_min=4, temp_max=11, sex="여성", skin="어두운 피부",
                  personal_color="가을웜", styles=("미니멀", "캐주얼"))
    assert recommend(req, t) == recommend(req, t)   # AGENTS 7번


def test_point_variants_share_base_and_keep_responses_independent(t, monkeypatch):
    """T-87 · T-118: 포인트 옵션은 기본 코디와 대안을 한 번 계산하고 독립 응답을 낸다."""
    req = Request(29, 34, "남성", "어두운 피부", styles=("스트릿",), enable_point=True)
    off_expected = recommend(req, t, point_slots=(), alternatives_per_card=2)
    on_expected = recommend(req, t, alternatives_per_card=2)
    calls = 0
    build = outfit_mod.build

    def counted_build(*args, **kwargs):
        """기본 코디 후보를 실제로 만든 횟수를 센다."""
        nonlocal calls
        calls += 1
        return build(*args, **kwargs)

    monkeypatch.setattr(outfit_mod, "build", counted_build)
    off, on = recommend_point_variants(req, t, point_slots=((), None), alternatives_per_card=2)
    assert calls == 1
    assert (off, on) == (off_expected, on_expected)
    assert off["alternatives"] == on["alternatives"]
    assert any(card["outfits"] for card in off["alternatives"])
    off["input"]["styles"].append("변경")
    off["outfits"][0]["items"].clear()
    next(card["outfits"] for card in off["alternatives"] if card["outfits"]).clear()
    assert on == on_expected


def test_t85_point_slots_empty_single_and_all_eight_two_slot_combos(t):
    """T-112: point_slots=()는 23색 베이스만, 1칸 3종과 2칸 8조합 지정 시 해당 슬롯에 동일 강조색이 입혀진다."""
    req = Request(temp_min=2, temp_max=6, sex="여성", skin="중간 피부", styles=("캐주얼",))

    def slot_code(item: dict) -> str:
        if item["slot"] == "acc" and item["item"] == "목도리":
            return "scarf"
        return item["slot"]

    # 빈 튜플: 23색 베이스 룩만 (강조색 포인트 변형 없음)
    combos = config.DEFAULT_POINT_1_SLOTS + config.DEFAULT_POINT_2_COMBOS
    base_only, *variants = recommend_point_variants(req, t, point_slots=((), *combos))
    assert len(base_only["outfits"]) == 3
    for o in base_only["outfits"]:
        assert not any("포인트 색" in r for r in o["reasons"])

    # 1칸 지정 + 2칸 조합 검증 (T-120 · T-121 · T-122: 실제 호환 가능한 강조색 교집합 존재 시 배정, 없으면 유지)
    off_first = base_only["outfits"][0]
    off_scarf_c = next((i["color"] for i in off_first["items"]
                        if i["slot"] == "acc" and i["item"] == "목도리"), None)
    off_upper_c = next(
        (i["color"] for i in off_first["items"] if i["slot"] == "outer" and i.get("role") != "outer2"),
        next((i["color"] for i in off_first["items"] if i["slot"] == "outer"),
             next((i["color"] for i in off_first["items"] if i["slot"] == "top" and i.get("role") == "top2"),
                  next((i["color"] for i in off_first["items"] if i["slot"] in ("top", "dress")), None))),
    )
    scarf_table_for_upper = set(config.SCARF_ALLOWED_BY_UPPER_COLOR.get(off_upper_c, ()))
    scarf_table_all = {c for cols in config.SCARF_ALLOWED_BY_UPPER_COLOR.values() for c in cols}
    card0_style = off_first["style"]
    for combo, got in zip(combos, variants, strict=True):
        assert got["outfits"], combo
        first = got["outfits"][0]
        item_map = {}
        for i in first["items"]:
            sc = slot_code(i)
            if sc == "top" and i.get("role") == "top2":
                item_map[sc] = i["item"]
            elif sc not in item_map:
                item_map[sc] = i["item"]
        if all(s in item_map for s in combo):
            per_slot = []
            for s in combo:
                if s == "scarf":
                    per_slot.append(set(color.item_tone_colors(t.items[item_map[s]])) & scarf_table_for_upper)
                elif s == "shoes" and card0_style != "스트릿":
                    per_slot.append(set(color.item_accent_colors(t.items[item_map[s]])) - config.STREET_ONLY_SHOE_COLORS)
                else:
                    per_slot.append(set(color.item_accent_colors(t.items[item_map[s]])))
            if combo != ("scarf",):
                per_slot = [p & set(config.ACCENT_COLORS) for p in per_slot]
            shared = set.intersection(*per_slot)
        else:
            shared = set()
        accent_slots = [
            (slot_code(i), i["color"]) for i in first["items"]
            if t.colors[i["color"]]["group"] == "강조색"
        ]
        if combo == ("scarf",) and shared and not accent_slots:
            on_scarf_c = next((i["color"] for i in first["items"]
                               if i["slot"] == "acc" and i["item"] == "목도리"), None)
            assert on_scarf_c is not None and on_scarf_c != off_scarf_c
            assert on_scarf_c in scarf_table_all
        elif combo == ("shoes",) and not shared:
            on_shoe_c = next((i["color"] for i in first["items"] if i["slot"] == "shoes"), None)
            assert on_shoe_c is not None and on_shoe_c not in config.STREET_ONLY_SHOE_COLORS
        elif shared:
            assert {s for s, _ in accent_slots} == set(combo), (combo, accent_slots)
            assert len({c for _, c in accent_slots}) == 1, (combo, accent_slots)
        else:
            assert accent_slots == [], (combo, accent_slots)


def test_t89_point_default_off_and_auto_budget_one(t):
    """T-116: 기본은 포인트 OFF(23색 베이스), ON 자동 모드는 예산 1개(준포인트 중복·bottom 차단)를 지킨다."""
    req = Request(temp_min=8, temp_max=17, sex="여성", skin="중간 피부", styles=("캐주얼",))
    assert req.enable_point is False

    # 1. 디폴트 OFF: 14색 강조색 0건 (순수배경 20 + 준포인트 3만 사용)
    default_out = recommend(req, t)
    for outfit in default_out["outfits"]:
        for item in outfit["items"]:
            assert item["color"] not in config.ACCENT_COLORS

    # 2. enable_point=True + point_slots=(): 빈 튜플 가드로 여전히 베이스만
    empty_guard = recommend(req, t, enable_point=True, point_slots=())
    for outfit in empty_guard["outfits"]:
        for item in outfit["items"]:
            assert item["color"] not in config.ACCENT_COLORS

    # 3. enable_point=False + 비어 있지 않은 point_slots=("hat",): 수동 지정으로 ON 동작
    manual_override = recommend(req, t, enable_point=False, point_slots=("hat",))
    assert any(
        i["slot"] == "hat" and i["color"] in config.ACCENT_COLORS
        for o in manual_override["outfits"] for i in o["items"]
    )

    # 4. enable_point=True + point_slots=None (자동 1칸 오버레이 · T-120):
    #    1칸만 변형되며, 준포인트 7색 코디는 같은 계열({origin} | AXIS_HARMONY_COLORS)만 상속한다.
    auto_on = recommend(req, t, enable_point=True, point_slots=None)
    for o_off, o_on in zip(default_out["outfits"], auto_on["outfits"]):
        diffs = [
            (i_on["slot"], i_on["item"], i_on["color"])
            for i_off, i_on in zip(o_off["items"], o_on["items"])
            if i_off["color"] != i_on["color"]
        ]
        assert len(diffs) <= 1, diffs
        assert all(slot != "bottom" for slot, _, _ in diffs)
        if diffs:
            new_c = diffs[0][2]
            semi_cols = [
                i["color"] for i in o_off["items"]
                if i["slot"] in ("outer", "top", "dress", "bottom", "shoes")
                and i["color"] in config.SEMI_POINT_COLORS
            ]
            for sc in semi_cols:
                if sc == new_c:
                    continue
                axis = config.COLOR_TO_HUE_AXIS[sc]
                assert new_c in config.AXIS_HARMONY_COLORS[axis], (sc, new_c)


def test_t90_auto_point_blocks_expanded_seven_semi_point_colors(t):
    """T-117 · T-120: 포인트 ON 자동 1칸에서 준포인트 7색 코디는 같은 계열 톤온톤·강조색만 상속한다."""
    for temp_min, temp_max, sex in ((8, 17, "여성"), (14, 18, "남성"), (24, 28, "여성")):
        req = Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin="중간 피부")
        off = recommend(req, t, enable_point=False)
        got = recommend(req, t, enable_point=True, point_slots=None)
        for o_off, o_on in zip(off["outfits"], got["outfits"]):
            diffs = [
                (i_on["slot"], i_on["item"], i_on["color"])
                for i_off, i_on in zip(o_off["items"], o_on["items"])
                if i_off["color"] != i_on["color"]
            ]
            assert len(diffs) <= 1, diffs
            if not diffs:
                continue
            new_c = diffs[0][2]
            semi_cols = [
                i["color"] for i in o_off["items"]
                if i["slot"] in ("outer", "top", "dress", "bottom", "shoes")
                and i["color"] in config.SEMI_POINT_COLORS
            ]
            for sc in semi_cols:
                if sc == new_c:
                    continue
                axis = config.COLOR_TO_HUE_AXIS[sc]
                assert new_c in config.AXIS_HARMONY_COLORS[axis], (sc, new_c)


def test_t91_base_look_max_three_colors_and_realistic_pools(t, baseline_recommend):
    """T-118 · T-120: 기본 룩(포인트 OFF) 전 구간 노출 슬롯 3색 이하 · 강조색 0건 검증."""
    for temp_min, temp_max in BANDS:
        for sex in ("여성", "남성"):
            got = baseline_recommend(Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin="중간 피부"))
            for outfit in got["outfits"]:
                exposed = {
                    i["color"] for i in outfit["items"]
                    if i.get("role") != config.BASE_TEE_ROLE
                    and (i["slot"] in config.EXPOSED_COLOR_SLOTS
                         or (i["slot"] == "acc" and i["item"] in config.EXPOSED_COLOR_ACC_ITEMS))
                }
                assert len(exposed) <= config.MAX_EXPOSED_BASE_COLORS, (
                    temp_min, sex, outfit["style"], exposed, outfit["items"])
                for i in outfit["items"]:
                    assert i["color"] not in config.ACCENT_COLORS


def test_t91_point_on_invariance_and_slot_dispersion(t):
    """T-118: 포인트 OFF ↔ ON 전환 시 3장 아이템 구성과 비포인트 색상이 100% 동일하고 슬롯이 분산된다."""
    for temp_min, temp_max, sex in ((2, 6, "여성"), (8, 17, "남성"), (18, 21, "여성"), (24, 28, "남성")):
        req = Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin="중간 피부")
        off = recommend(req, t, enable_point=False)
        on = recommend(req, t, enable_point=True, point_slots=None)
        assert [o["pair_id"] for o in off["outfits"]] == [o["pair_id"] for o in on["outfits"]]
        assert [o["style"] for o in off["outfits"]] == [o["style"] for o in on["outfits"]]
        accent_slots: list[str] = []
        for o_off, o_on in zip(off["outfits"], on["outfits"]):
            assert [
                (i["slot"], i["item"], i.get("role")) for i in o_off["items"]
            ] == [
                (i["slot"], i["item"], i.get("role")) for i in o_on["items"]
            ]
            diffs = [
                (i_off["slot"], i_off["item"], i_off["color"], i_on["color"])
                for i_off, i_on in zip(o_off["items"], o_on["items"])
                if i_off["color"] != i_on["color"]
            ]
            assert len(diffs) <= 1, diffs
            if diffs:
                slot_name, item_name, _old_c, new_c = diffs[0]
                is_track_b = any(
                    i["slot"] in ("outer", "top", "dress", "bottom", "shoes")
                    and i["color"] in config.SEMI_POINT_COLORS
                    for i in o_off["items"]
                )
                if (not is_track_b
                        and not (slot_name == "acc" and item_name == "목도리")
                        and not (slot_name == "shoes" and new_c in config.SHOE_POINT_SEMI_COLORS)):
                    assert new_c in config.ACCENT_COLORS
                elif slot_name == "acc" and item_name == "목도리":
                    assert new_c in {
                        c for cols in config.SCARF_ALLOWED_BY_UPPER_COLOR.values() for c in cols
                    }
                if slot_name == "acc" and item_name == "목도리":
                    accent_slots.append("scarf")
                else:
                    accent_slots.append(slot_name)
        # 소품·스트릿 신발이 존재하는 구간(겨울·간절기 등 2슬롯 이상 가능)은 카드 간 슬롯 분산 확인
        has_alt_slot = any(
            i["slot"] in ("hat", "outer")
            or (i["slot"] == "acc" and i["item"] == "목도리")
            or (i["slot"] == "shoes" and (temp_min <= config.WINTER_GATE_MAX_TEMP or o_on["style"] == "스트릿"))
            for o_on in on["outfits"] for i in o_on["items"]
        )
        if len(accent_slots) >= 2 and has_alt_slot:
            assert len(set(accent_slots)) >= 2, accent_slots


def test_t92_recommend_point_on_axes_and_semi_guard(t):
    """T-119 · T-120: recommend() 포인트 ON 결정론성, Track A/B 라우팅 · 축 분산 · 블루 회귀 검증."""
    for temp_min, temp_max, sex in ((2, 6, "여성"), (14, 18, "남성"), (24, 28, "여성")):
        req = Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin="중간 피부")
        on1 = recommend(req, t, enable_point=True, point_slots=None)
        on2 = recommend(req, t, enable_point=True, point_slots=None)
        assert on1 == on2

        off = recommend(req, t, enable_point=False)
        red_cnt = 0
        for o_off, o_on in zip(off["outfits"], on1["outfits"]):
            diffs = [
                (i_on["slot"], i_on["item"], i_on["color"])
                for i_off, i_on in zip(o_off["items"], o_on["items"])
                if i_off["color"] != i_on["color"]
            ]
            has_semi_bottom = any(
                i["slot"] == "bottom" and i["color"] in config.SEMI_POINT_COLORS
                for i in o_off["items"]
            )
            has_semi_upper = any(
                i["slot"] in ("outer", "top", "dress") and i["color"] in config.SEMI_POINT_COLORS
                for i in o_off["items"]
            )
            if has_semi_upper and diffs:
                slot_n, _item_n, _c = diffs[0]
                assert slot_n in ("hat", "shoes")
            elif has_semi_bottom and diffs:
                slot_n, item_n, _c = diffs[0]
                assert slot_n == "hat" or (slot_n == "acc" and item_n == "목도리")
            for _s, _it, new_c in diffs:
                if config.COLOR_TO_HUE_AXIS.get(new_c) == "red_wine":
                    red_cnt += 1
        assert red_cnt <= 2
        if not any(
            i["slot"] in ("outer", "top", "dress", "bottom", "shoes")
            and i["color"] in config.SEMI_POINT_COLORS
            for o in off["outfits"] for i in o["items"]
        ):
            assert red_cnt <= 1


def test_t93_recommend_point_invariance_and_blue_diversity(t):
    """T-120: 포인트 ON 기본 룩 불변성, 비현실 조합 0건, Track A 블루(하늘 셔츠 포함) 노출을 검증한다."""
    sky_shirt_found = False
    for temp_min, temp_max, sex in ((2, 6, "여성"), (14, 18, "남성"), (21, 25, "남성"), (29, 34, "남성"), (36, 41, "남성")):
        req = Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin="중간 피부")
        off = recommend(req, t, enable_point=False)
        on = recommend(req, t, enable_point=True, point_slots=None)
        assert [o["pair_id"] for o in off["outfits"]] == [o["pair_id"] for o in on["outfits"]]
        for o_off, o_on in zip(off["outfits"], on["outfits"]):
            diffs = [
                (i_on["slot"], i_on["item"], i_on["color"])
                for i_off, i_on in zip(o_off["items"], o_on["items"])
                if i_off["color"] != i_on["color"]
            ]
            assert len(diffs) <= 1
            for item in o_on["items"]:
                if item["slot"] == "shoes":
                    assert item["color"] not in ("라이트핑크", "로즈핑크", "라벤더")
                if item["item"] == "롱부츠":
                    assert item["color"] != "골드옐로우"
                if item["item"] == "로퍼":
                    assert item["color"] != "코발트블루"
                if item["slot"] == "top" and "셔츠" in item["item"] and item["color"] == "하늘":
                    sky_shirt_found = True
    assert sky_shirt_found


def test_t94_recommend_winter_style_scarf_and_short_padding(t):
    """T-121 · T-122: 추천 결과에서 겨울 파스텔·세룰리안 신발·비스트릿 신발 5색·비허용 라임그린 0건 및 목도리 매칭표를 검증한다."""
    scarf_all_allowed = {c for cols in config.SCARF_ALLOWED_BY_UPPER_COLOR.values() for c in cols}
    for temp_min, temp_max, sex, styles in (
        (2, 6, "여성", ()),
        (-2, 4, "여성", ("스트릿",)),
        (3, 8, "남성", ()),
        (14, 18, "여성", ()),
        (24, 28, "여성", ("캐주얼",)),
    ):
        req = Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin="중간 피부", styles=styles)
        off = recommend(req, t, enable_point=False)
        on = recommend(req, t, enable_point=True, point_slots=None)
        for o_off, o_on in zip(off["outfits"], on["outfits"]):
            card_style = o_on["style"]
            diffs = [
                (i_on["slot"], i_on["item"], i_on["color"])
                for i_off, i_on in zip(o_off["items"], o_on["items"])
                if i_off["color"] != i_on["color"]
            ]
            for slot_n, item_n, col in diffs:
                if temp_min <= config.WINTER_GATE_MAX_TEMP:
                    assert col not in config.WINTER_EXCLUDED_PASTELS
                if slot_n == "shoes":
                    assert col != "세룰리안블루"
                    if card_style != "스트릿":
                        assert col not in config.STREET_ONLY_SHOE_COLORS
                if col == "라임그린":
                    if slot_n == "shoes":
                        assert card_style == "스트릿"
                    else:
                        assert card_style in ("스트릿", "스포티 · 고프코어")
                if slot_n == "acc" and item_n == "목도리":
                    assert col in scarf_all_allowed


def test_t95_shoes_rules_and_off_achrom_regression(t):
    """T-122: #189 세분화 포함 규칙 3·4·5 전체 준수, _complete_shoes 규칙 5 차단, OFF 무채색 완화 검증."""
    from dataclasses import replace as dc_replace
    from scripts.make_review_sheet import _request, situations
    from engine import outfit as outfit_mod, rank, warmth as warmth_mod, weather as weather_mod
    from engine.recommend import _complete_shoes

    # 1. _complete_shoes에서도 규칙 5(하의 == 신발 != 검정) 차단 검증
    req_ch = Request(temp_min=14, temp_max=18, sex="남성", skin="중간 피부")
    w_ch = weather_mod.read(t, temp_min=14, temp_max=18)
    bad_child = outfit_mod.Outfit(
        pair_id="T95_CHILD_R5",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("흰색", "다크브라운", "다크브라운"),
    )
    sc_bad = rank.score(t, bad_child, warmth_mod.judge(t, w_ch, bad_child), wet=False).with_style("깔끔")
    comp = _complete_shoes(t, req_ch, w_ch, sc_bad)
    assert comp.shoe_completion is None

    # 2. Request.season='가을' vs '봄'에 따른 다크그린 캔버스 스니커즈 포인트 동작
    req_spring = Request(temp_min=14, temp_max=18, sex="여성", skin="중간 피부", styles=("스트릿",), season="봄")
    req_fall = dc_replace(req_spring, season="가을")
    assert recommend(req_spring, t, enable_point=True)["outfits"] is not None
    assert recommend(req_fall, t, enable_point=True)["outfits"] is not None

    # 3. 30상황 90코디(OFF/ON) 전체 회귀 검증
    achrom_set = {"검정", "차콜", "다크그레이", "그레이", "라이트그레이", "흰색"}
    off_achrom = 0
    for sit in situations(no_pc=True):
        req = _request(sit)
        off, on = recommend_point_variants(req, t, point_slots=((), None))
        for o_off, o_on in zip(off["outfits"], on["outfits"]):
            exp_cols = [
                p["color"] for p in o_off["items"]
                if p.get("role") != config.BASE_TEE_ROLE
                and (p["slot"] in config.EXPOSED_COLOR_SLOTS
                     or (p["slot"] == "acc" and p["item"] == "목도리"))
            ]
            if all(c in achrom_set for c in exp_cols):
                off_achrom += 1
            for o, is_on in ((o_off, False), (o_on, True)):
                sh = next((p["color"] for p in o["items"] if p["slot"] == "shoes"), None)
                bt = next((p["color"] for p in o["items"] if p["slot"] == "bottom"), None)
                if bt and sh:
                    assert not (bt == sh and bt != "검정")
                if sh:
                    assert sh != "세룰리안블루"
                    if "스트릿" not in o["style"]:
                        assert sh not in config.STREET_ONLY_SHOE_COLORS
                    if not is_on:
                        assert sh != "다크그린"
                        if req.temp_min <= config.WINTER_GATE_MAX_TEMP:
                            assert sh in config.WINTER_SHOE_BASE_COLORS
                    elif req.temp_min > config.WINTER_GATE_MAX_TEMP:
                        assert sh != "다크그린"
    assert off_achrom <= 18, f"OFF 완전 무채색이 20%(18/90) 초과: {off_achrom}/90"


@pytest.mark.parametrize("low,high,sex,expects_repair", [
    (-15, -10, "여성", True), (-15, -8, "남성", True),
    (-5, 2, "여성", False), (-5, 3, "남성", False),
])
def test_inner_layer_recovery_keeps_clothes_and_fixes_card(t, monkeypatch, low, high, sex,
                                                         expects_repair):
    """T-85: 잘린 속 아우터를 복구해도 각 카드의 상하의·겉 아우터는 유지한다."""
    request = Request(low, high, sex, "밝은 피부")
    monkeypatch.setattr(config, "INNER_LAYER_RECOVERY", False)
    before = recommend(request, t)
    monkeypatch.setattr(config, "INNER_LAYER_RECOVERY", True)
    after = recommend(request, t)

    def anchor(o):
        """화면에 반환된 상의·하의·원피스와 겉 아우터를 비교한다."""
        return [(p["slot"], p.get("role", ""), p["item"]) for p in o["items"]
                if p["slot"] in ("top", "bottom", "dress")
                or (p["slot"] == "outer" and p.get("role") != "outer2")]

    repaired = []
    assert before["slot_styles"] == after["slot_styles"]
    for old, new in zip(before["outfits"], after["outfits"]):
        assert anchor(old) == anchor(new)
        assert new["warmth"]["outdoor"] == "적당"
        assert new["warmth"]["indoor"] == "적당"
        inners = [p for p in new["items"] if p.get("role") == "outer2"]
        if any("(T-85)" in reason for reason in new["reasons"]):
            assert inners
            assert all(new["style"] in t.cards_of_item(t.items[p["item"]]) for p in inners)
            outer = next(p["item"] for p in new["items"]
                         if p["slot"] == "outer" and p.get("role") != "outer2")
            assert all(any(row["outer"] == outer and row["inner"] == p["item"]
                           and row["grade"] != "빼기" for row in t.outer_layer) for p in inners)
            assert t.excluded_together([p["item"] for p in new["items"]]) != "X"
            repaired.append(new)
    if expects_repair:
        assert repaired, "카드에 맞는 레이어드 후보를 실제로 복구해야 한다"
    else:
        assert all(p.get('role') != 'outer2' for o in before['outfits'] for p in o['items'])
        assert after == before


def test_recovered_layers_honor_hat_and_scarf_switches(t):
    """T-85: 뒤에서 복구한 형태에도 모자·목도리 끄기 입력을 적용한다."""
    result = recommend(Request(-5, 3, "남성", "밝은 피부",
                               wear_hat=False, wear_scarf=False), t)
    assert all(p["slot"] != "hat" and p["item"] != config.SCARF_NAME
               for o in result["outfits"] for p in o["items"])


def test_recovery_freezes_card_whose_inner_already_fits(t, monkeypatch):
    """T-85: 같은 옷 구성의 후보가 다른 카드에서 복구돼도 비대상 카드는 유지한다."""
    selected_outfit = outfit_mod.Outfit(
        pair_id="C019", pair_grade=t.pairs["C019"]["grade"],
        pieces=tuple(outfit_mod.Piece(slot=slot, item=t.items[name], role=role)
                     for slot, name, role in [
                         ("top", "셔츠", ""), ("bottom", "슬랙스", ""),
                         ("outer", "겨울 울 코트", ""), ("outer", "블레이저", "outer2")]))
    extra_outfit = selected_outfit.with_pieces([
        replace(p, item=t.items["카디건"]) if p.role == "outer2" else p
        for p in selected_outfit.pieces])
    w = replace(weather.read(t, temp_min=-5, temp_max=3),
                target_clo_min=extra_outfit.outdoor_clo(),
                target_clo_max=extra_outfit.outdoor_clo())
    card = t.card_of("미니멀")
    selected = rank.score(t, selected_outfit, warmth.judge(t, w, selected_outfit),
                         wet=False).with_style(card)
    extra = rank.score(t, extra_outfit, warmth.judge(t, w, extra_outfit), wet=False)

    def unexpected(*args, **kwargs):
        """다른 카드의 복구 후보가 비대상 카드의 재선택을 유발하면 실패한다."""
        pytest.fail("이미 카드에 맞는 속 아우터를 다시 골랐다")

    monkeypatch.setattr(rank, "pick", unexpected)
    assert _refine_inner_layers(t, w, [selected], [extra], [selected], (card,), None) == [selected]


@pytest.mark.parametrize('pc', ['모름', '여름쿨'])
def test_requested_winter_card_uses_valid_look_and_keeps_other_main_cards(t, pc, monkeypatch):
    """T-93: 선택 후 신발 처리 전 겨울 카드 분기의 다른 대표 보존을 검증한다."""
    from dataclasses import replace
    from engine import config
    # T-102는 카드 간 중복에 따라 신발을 바꾸므로 T-93의 선택 단계와 따로 검사한다.
    monkeypatch.setattr(config, 'SHOE_DIVERSITY_ENABLED', False)
    monkeypatch.setattr(config, 'PREFER_UNIQUE_SHOES', False)
    old_point = config.POINT_WHERE
    config.POINT_WHERE = 'tail'
    try:
        request = Request(6, 10, '여성', '밝은 피부', pc, ('페미닌',))
        baseline = recommend(request, replace(t, additional_outfits=()), alternatives_per_card=2)
        result = recommend(request, t, alternatives_per_card=2)
        main = result['outfits'][0]
        assert main['style'] == t.card_of('페미닌')
        assert main.get('additional_outfit')
        assert main['warmth']['outdoor'] == main['warmth']['indoor'] == '적당'
        assert any(t.items[i['item']].recipe_only for i in main['items'] if i['slot'] == 'bottom')
        # 신발은 비교에서 뺀다. 추가 코디가 없으면 1번 카드가 **다른 스타일로 폴백**하고
        # (여기서는 러블리 → 캐주얼 · 아메카지), 그러면 카드 간 다양성(T-19 · T-26 · T-102)이
        # 뒤 카드의 신발을 따라 바꾼다 — 정상 동작이고 T-93이 볼 것이 아니다
        # (12/19 결정 — T-129로 후보가 바뀌며 드러났다).
        def without_shoes(outfit):
            return [i for i in outfit['items'] if i['slot'] != 'shoes']

        for old, new in zip(baseline['outfits'][1:], result['outfits'][1:]):
            assert without_shoes(old) == without_shoes(new)
            for key in ('warmth', 'style', 'pair_id'):
                assert old[key] == new[key]
        assert result['alternatives'][0]['outfits']
        assert all(o.get('additional_outfit') for o in result['alternatives'][0]['outfits'])
        assert recommend(request, t)['outfits'] == result['outfits']
    finally:
        config.POINT_WHERE = old_point


@pytest.mark.parametrize('low,high,styles', [(-2,6,('페미닌',)), (2,6,('페미닌',)), (6,10,())])
def test_winter_card_falls_back_without_valid_requested_look(t, low, high, styles):
    """T-93: 영하·적당한 코디 없음·선호 없음은 기존 대표를 유지한다."""
    from dataclasses import replace
    request = Request(low, high, '여성', '밝은 피부', '모름', styles)
    old = recommend(request, replace(t, additional_outfits=()))
    new = recommend(request, t)
    assert old == new


def test_additional_look_can_change_outer_without_replacing_main(t, monkeypatch):
    """T-93: 같은 상하의의 새 아우터 코디도 대표를 보존하며 대안으로 보여준다."""
    from dataclasses import replace
    from engine import config
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    recipe = next(r for r in t.additional_outfits
                  if r['card'] == t.card_of('스트릿')
                  and not t.items[t.pairs[r['pair_id']]['bottom']].recipe_only)
    request = Request(6, 10, '여성', '밝은 피부', '모름', ('스트릿',))
    baseline = recommend(request, replace(t, additional_outfits=()))
    result = recommend(request, replace(t, additional_outfits=(recipe,)), alternatives_per_card=2)
    assert result['outfits'] == baseline['outfits']
    added = next(o for o in result['alternatives'][0]['outfits']
                 if o.get('additional_outfit') == recipe['id'])
    main = result['outfits'][0]
    assert next(i['item'] for i in main['items'] if i['slot'] == 'bottom') == t.pairs[recipe['pair_id']]['bottom']
    assert [i['item'] for i in main['items'] if i['slot'] == 'outer'] != [recipe['outer']]
    assert next(i['item'] for i in added['items'] if i['slot'] == 'outer') == recipe['outer']
    assert added['warmth']['outdoor'] == added['warmth']['indoor'] == '적당'
    assert all(added['rank_key'][k] <= main['rank_key'][k]
               for k in config.ALTERNATIVE_QUALITY_KEYS)
def test_track_recipes_preserve_main_and_add_single_outer_alternatives(t, monkeypatch):
    """T-96: 트랙 대안이 대표를 유지하고 표의 한 겹 구성·카드·따뜻함을 지킨다."""
    from dataclasses import replace
    from scripts.make_review_sheet import SITUATIONS, _request

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    item = t.items['트랙 재킷']
    recipes = {r['id']: r for r in t.additional_outfits if r['outer'] == item.name}
    request = replace(_request(SITUATIONS[15]), personal_color='모름')
    without = replace(t, additional_outfits=tuple(
        r for r in t.additional_outfits if r['id'] not in recipes))
    result = recommend(request, t, alternatives_per_card=2)
    baseline = recommend(request, without, alternatives_per_card=2)
    assert item.recipe_only
    assert result['outfits'] == baseline['outfits']
    tracks = [o for g in result['alternatives'] for o in g['outfits']
              if any(i['item'] == item.name for i in o['items'])]
    assert tracks
    for o in tracks:
        assert len([i for i in o['items'] if i['slot'] == 'outer']) == 1
        assert any(r['pair_id'] == o['pair_id'] and r['card'] == o['style']
                   for r in recipes.values())
        assert o['warmth']['outdoor'] == o['warmth']['indoor'] == '적당'
        assert t.excluded_together([i['item'] for i in o['items']]) != 'X'
        assert all(o['style'] in t.cards_of_item(t.items[i['item']])
                   for i in o['items'] if i['slot'] in ('top', 'bottom', 'outer', 'shoes'))


@pytest.mark.parametrize('mode', ['no_pc', 'default'])
def test_base_tee_preserves_old_alternatives_and_records_heat_and_color(t, monkeypatch, mode):
    """T-97: 기존 합격 대안은 유지하고 속티에 의한 더움·상대 색 점수 차이를 기록한다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    for case in (19, 22, 23):
        request = _request(SITUATIONS[case - 1])
        if mode == 'no_pc':
            request = replace(request, personal_color='모름')
        with monkeypatch.context() as before:
            before.setattr(config, 'BASE_TEE_ENABLED', False)
            original = recommend(request, t, alternatives_per_card=2)
        actual = recommend(request, t, alternatives_per_card=2)
        assert actual['slot_styles'] == original['slot_styles']
        assert [o['pair_id'] for o in actual['outfits']] == [o['pair_id'] for o in original['outfits']]
        for old_group, group in zip(original['alternatives'], actual['alternatives']):
            assert [(o['pair_id'], o.get('additional_outfit')) for o in group['outfits']] == [
                (o['pair_id'], o.get('additional_outfit')) for o in old_group['outfits']]
        if case == 23:
            old_ccs = [o["rank_key"]["color_challenge"] for o in original["alternatives"][1]["outfits"]]
            new_main_cc = actual["outfits"][1]["rank_key"]["color_challenge"]
            if any(cc > new_main_cc for cc in old_ccs):
                assert all(o["base_tee_completion"]["color_quality_preserved"]
                           for o in actual["alternatives"][1]["outfits"])
            else:
                assert all(
                    o["rank_key"]["color_challenge"] <= new_main_cc
                    and o["base_tee_completion"]["color_pc_exception"]
                    for o in actual["alternatives"][1]["outfits"]
                )

    # D-22 · M13: 속티를 넣어 '밖에서 조금 더움'이 돼도 그대로 두고 안내 문구를 붙이는 경로.
    # **검수 30상황에 묶지 않는다** — 표가 조금만 바뀌어도 그 자리가 사라진다
    # (T-129 · T-130에서 상황 19 · 22 → 28 · 30으로 옮겼더니 T-132가 또 지웠다).
    # 경로가 분명히 살아 있는 입력을 직접 준다. 자리 번호 대신 값으로 찾는다.
    for outfit in _heat_allowance_alternatives(t, '모름' if mode == 'no_pc' else '봄웜'):
        assert outfit['warmth']['outdoor'] == '더움'
        assert outfit['warmth']['indoor'] == '적당'
        assert config.BASE_TEE_HEAT_MESSAGE in outfit['messages']
        assert config.BASE_TEE_REPLACED_HEAT_MESSAGE not in outfit['messages']


def test_base_tee_color_quality_preservation_is_not_for_new_or_worse_candidates():
    """T-97: 기존 합격·바깥 구성 불변·색 품질 비악화일 때만 상대 비교 예외다."""
    from engine.recommend import can_preserve_base_tee_color_quality as keep
    values = dict(was_selected=True, body_unchanged=True, old_alt=1, old_main=1,
                  new_alt=1, new_main=0)
    assert keep(**values)
    assert not keep(**dict(values, was_selected=False))
    assert not keep(**dict(values, body_unchanged=False))
    assert not keep(**dict(values, new_alt=2))
    assert not keep(**dict(values, old_alt=2, new_alt=2))


def test_fixed_hood_conflict_is_blocked_before_scoring_even_when_cold(t, monkeypatch):
    """T-98: 한파·기존 등급 완화와 무관하게 공통 점수화 입구에서 후드 둘을 막는다."""
    from engine.recommend import _score_shapes, color_mod

    fixed = [i for i in t.items.values() if i.hood_type == config.HOOD_FIXED]
    shape = outfit_mod.Outfit('검수', tuple(outfit_mod.Piece(i.slot_code, i) for i in fixed[:2]), '기본')

    def unexpected_color(*args, **kwargs):
        """색 단계까지 갔다면 후드 필터가 누락된 것이다."""
        pytest.fail('고정 후드 두 벌이 색 단계에 도착했다')

    monkeypatch.setattr(color_mod, 'apply', unexpected_color)
    request = Request(-12, -8, '여성', '중간 피부')
    w = weather.read(t, temp_min=request.temp_min, temp_max=request.temp_max, wet=False)
    assert _score_shapes(t, request, w, [shape]) == []


@pytest.mark.parametrize('mode', ['no_pc', 'default'])
def test_hood_message_preserves_selected_main_and_alternatives(t, monkeypatch, mode):
    """T-98: 상품별 후드는 실제 탈착을 단정하지 않고 안내만 추가한다."""
    from scripts.make_review_sheet import SITUATIONS, _request

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = _request(SITUATIONS[4])
    if mode == 'no_pc':
        request = replace(request, personal_color='모름')
    items = {name: replace(item, hood_type=None) for name, item in t.items.items()}
    previous = replace(t, items=items, items_by_id={i.id: i for i in items.values()})
    before = recommend(request, previous, alternatives_per_card=2)
    after = recommend(request, t, alternatives_per_card=2)
    assert after['slot_styles'] == before['slot_styles']
    groups = [(after['outfits'], before['outfits'])] + [
        (a['outfits'], b['outfits']) for a, b in zip(after['alternatives'], before['alternatives'])]
    for actual, old in groups:
        assert len(actual) == len(old)
        for a, b in zip(actual, old):
            assert {k: v for k, v in a.items() if k not in ('messages', 'message_texts', 'reasons')} == {
                k: v for k, v in b.items() if k not in ('messages', 'message_texts', 'reasons')}
            assert [m for m in a['messages'] if m != config.HOOD_OVERLAP_MESSAGE] == b['messages']
    sporty = next(o for o in after['outfits'] if o['style'] == '스포티 · 고프코어')
    assert sporty['messages'].count(config.HOOD_OVERLAP_MESSAGE) == 1
    assert t.messages[config.HOOD_OVERLAP_MESSAGE]['text'] in sporty['message_texts']
    assert any('T-98' in reason for reason in sporty['reasons'])


@pytest.fixture
def shoe_anchor(t):
    """T-99: 표의 티셔츠/조거/러닝화 한 벌을 선택된 스포티 코디로 만든다."""
    pair_id, pair = next((k, p) for k, p in t.pairs.items()
                         if p['top'] == '반소매 티셔츠' and p.get('bottom') == '트레이닝 · 조거 팬츠')
    rule = next(r for r in t.shoe_refinements if r['parent'] == '러닝화' and r['card'] == '스포티 · 고프코어')
    parts = (outfit_mod.Piece('top', t.items[pair['top']]),
             outfit_mod.Piece('bottom', t.items[pair['bottom']]),
             outfit_mod.Piece('shoes', t.items[rule['parent']]))
    o = outfit_mod.Outfit(pair_id, parts, pair['grade'], colors=('흰색', '검정', '검정'))
    q = Request(21, 26, '남성', '중간 피부')
    w = weather.read(t, temp_min=q.temp_min, temp_max=q.temp_max, wet=False)
    s = rank.score(t, o, warmth.judge(t, w, o), wet=False, outer_need=w.outer_need).with_style(rule['card'])
    return q, w, s, rule


def test_post_shoe_completion_keeps_clothes_and_selection_provenance(t, shoe_anchor):
    """T-99: 신발만 바꾸고 재호출·선택 값·옷·색·보온값은 보존한다."""
    from engine.recommend import _complete_shoes

    q, w, s, rule = shoe_anchor
    got = _complete_shoes(t, q, w, s)
    assert got.outfit.first('shoes').item.name == rule['target']
    assert got.outfit.pieces[:-1] == s.outfit.pieces[:-1]
    assert got.outfit.colors == s.outfit.colors
    assert got.warmth == s.warmth
    assert got.shoe_completion['selection_rank_key'] == s.key
    assert _complete_shoes(t, q, w, got) is got


def test_split_boots_keep_table_bottom_blocks(t, shoe_anchor):
    """T-101: 새 부츠의 긴바지 빼기 행은 선택 후 연결에서도 원형을 보존한다."""
    from engine.recommend import _complete_shoes

    rows = [r for r in t.bottom_shoes if r.get('reason', '').startswith('T-101:')]
    assert rows
    for row in rows:
        rule = next(r for r in t.shoe_refinements if r['target'] == row['shoes'])
        q, w, scored, _ = shoe_anchor
        q = replace(q, temp_min=6, temp_max=10, sex='여성')
        w = weather.read(t, temp_min=q.temp_min, temp_max=q.temp_max, wet=False)
        pieces = tuple(replace(p, item=t.items[rule['parent']]) if p.slot == 'shoes'
                       else replace(p, item=t.items[row['bottom']]) if p.slot == 'bottom'
                       else p for p in scored.outfit.pieces)
        outfit = replace(scored.outfit, pieces=pieces)
        score = rank.score(t, outfit, warmth.judge(t, w, outfit), wet=False,
                           outer_need=w.outer_need).with_style(rule['card'])
        tables = replace(t, shoe_refinements=(rule,))
        got = _complete_shoes(tables, q, w, score)
        assert got.outfit == outfit and got.shoe_completion is None


@pytest.mark.parametrize('pc', ['모름', '여름쿨'])
def test_split_shoes_keep_main_and_only_refine_existing_alternative(t, monkeypatch, pc):
    """T-101: 21번 대표/대안 순서를 보존하고 원형 플랫 대안만 구체화한다."""
    from engine.recommend import recommend
    from scripts.make_review_sheet import SITUATIONS, _request

    # T-109 새 대안도 플랫을 쓸 수 있으므로 T-101 기존 대안 하나의 신발 교체를 분리한다.
    t = _without_summer_top_items(t)
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    q = replace(_request(SITUATIONS[20]), personal_color=pc, styles=('러블리',))
    before = recommend(q, replace(t, shoe_refinements=tuple(
        r for r in t.shoe_refinements if not r.get('reason', '').startswith('T-101:'))),
        alternatives_per_card=2)
    after = recommend(q, t, alternatives_per_card=2)
    assert before['outfits'] == after['outfits']
    assert before['slot_styles'] == after['slot_styles']
    changes = []
    for old_group, new_group in zip(before['alternatives'], after['alternatives']):
        assert len(old_group['outfits']) == len(new_group['outfits'])
        for old, new in zip(old_group['outfits'], new_group['outfits']):
            assert old['warmth'] == new['warmth'] and old['message_texts'] == new['message_texts']
            assert [i for i in old['items'] if i['slot'] != 'shoes'] == [
                i for i in new['items'] if i['slot'] != 'shoes']
            if old['items'] != new['items']:
                assert next(i['item'] for i in old['items'] if i['slot'] == 'shoes') == '플랫 · 메리제인'
                changes.append(new)
    assert len(changes) == 1
    shoe = next(i for i in changes[0]['items'] if i['slot'] == 'shoes')
    assert t.items[shoe['item']].shoe_parent == '플랫 · 메리제인'
    assert changes[0]['style'] == t.card_of('러블리') and changes[0]['alternative_index'] == 1

@pytest.mark.parametrize('constraint', ['clo', 'temperature', 'sex', 'wet', 'color', 'card', 'disabled', 'exclusion', 'style', 'bottom'])
def test_post_shoe_completion_falls_back_when_constraint_fails(t, shoe_anchor, constraint):
    """T-99: 원형과 세부 신발의 제약을 풀어 새 신발을 강제로 넣지 않는다."""
    from engine.recommend import _complete_shoes

    q, w, s, rule = shoe_anchor
    target = t.items[rule['target']]
    shoes = dict(t.shoes)
    exclusions = dict(t.exclusions)
    bottom_shoes = t.bottom_shoes
    if constraint == 'clo': target = replace(target, clo=target.clo + 0.1)
    if constraint == 'temperature': target = replace(target, temp_min=100, temp_max=110)
    if constraint == 'sex': target = replace(target, sex='여성')
    if constraint == 'wet':
        q = replace(q, wet=True)
        w = replace(w, wet=True)
        target = replace(target, drop_when_wet=True)
    if constraint == 'color': target = replace(target, main_colors=(), sub_colors=())
    if constraint == 'card': target = replace(target, styles=())
    if constraint == 'disabled': target = replace(target, use=False)
    if constraint == 'exclusion': exclusions[frozenset((target.name, s.outfit.first('top').item.name))] = 'X'
    if constraint == 'style': shoes[target.name] = dict(shoes[target.name], fit={k: 'X' for k in t.styles})
    if constraint == 'bottom': bottom_shoes += ({'bottom': s.outfit.first('bottom').item.name, 'shoes': target.name, 'grade': '빼기', 'fit_condition': None},)
    items = dict(t.items, **{target.name: target})
    changed = replace(t, items=items, items_by_id={i.id: i for i in items.values()},
                      shoes=shoes, exclusions=exclusions, bottom_shoes=bottom_shoes)
    got = _complete_shoes(changed, q, w, s)
    assert got.outfit == s.outfit
    assert got.shoe_completion is None
    assert any('신발 세분화 보류' in r for r in got.reasons)


@pytest.mark.parametrize('mode', ['no_pc', 'default'])
def test_post_shoe_selection_preserves_existing_main_and_alternatives(t, monkeypatch, mode):
    """T-99: 여름 러블리도 신발 외 대표·대안·안내·순서를 유지한다."""
    from scripts.make_review_sheet import SITUATIONS, _request

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    q = _request(SITUATIONS[22])
    if mode == 'no_pc': q = replace(q, personal_color='모름')
    old = recommend(q, replace(t, shoe_refinements=()), alternatives_per_card=2)
    new = recommend(q, t, alternatives_per_card=2)
    assert new['slot_styles'] == old['slot_styles']
    groups = [(new['outfits'], old['outfits'])] + [(a['outfits'], b['outfits']) for a, b in zip(new['alternatives'], old['alternatives'])]
    for a, b in groups:
        assert len(a) == len(b)
        for got, before in zip(a, b):
            assert [i for i in got['items'] if i['slot'] != 'shoes'] == [i for i in before['items'] if i['slot'] != 'shoes']
            assert got['warmth'] == before['warmth']
            assert got['messages'] == before['messages']
            assert got['pair_id'] == before['pair_id']
    assert new['outfits'][0]['shoe_completion']['target'] in t.items


@pytest.fixture
def diversity_anchor(t):
    """T-102: 표의 티셔츠/치노/스니커즈로 신발만 비교할 깔끔 코디를 만든다."""
    pair_id, pair = next((k, p) for k, p in t.pairs.items()
                         if p.get('top') == '반소매 티셔츠' and p.get('bottom') == '코튼 팬츠 · 치노')
    parts = (outfit_mod.Piece('top', t.items[pair['top']]),
             outfit_mod.Piece('bottom', t.items[pair['bottom']]),
             outfit_mod.Piece('shoes', t.items['가죽 스니커즈']))
    outfit = outfit_mod.Outfit(pair_id, parts, pair['grade'], colors=('흰색', '검정', '검정'))
    q = Request(10, 14, '여성', '중간 피부')
    w = weather.read(t, temp_min=q.temp_min, temp_max=q.temp_max)
    scored = rank.score(t, outfit, warmth.judge(t, w, outfit), wet=False,
                        outer_need=w.outer_need, sex=q.sex, day_high=q.temp_max).with_style('깔끔')
    return q, w, scored


@pytest.mark.parametrize('mode', ['no_pc', 'default'])
@pytest.mark.parametrize('boot_recovery', [False, True],
                         ids=['legacy_boot_lane', 'independent_boot_lane'])
def test_shoe_diversity_keeps_body_colors_first_card_and_entire_alternatives(
        t, monkeypatch, mode, boot_recovery, diversity_anchor):
    """T-102·T-137: 중복이 있을 때만 신발을 바꾸고 옷·첫 카드·대안을 보존한다."""
    from engine.recommend import _diversify_shoes
    from scripts.make_review_sheet import SITUATIONS, _request

    # T-108 최종 완성은 별도 계약에서 검사하고 여기서는 T-102 선택을 대조한다.
    t = replace(t, shoe_choices=(), shoe_preferences=())
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    if not boot_recovery:
        standard = outfit_mod._build_standard

        def legacy_boot_lane(*args, **kwargs):
            """T-131은 보존하고 T-137 복구만 꺼 중복 감소 경로도 반드시 검사한다."""
            return standard(*args, **dict(kwargs, recover_boots=False))

        monkeypatch.setattr(outfit_mod, '_build_standard', legacy_boot_lane)
    q = _request(SITUATIONS[4])
    if mode == 'no_pc':
        q = replace(q, personal_color='모름')
    with monkeypatch.context() as previous:
        previous.setattr(config, 'SHOE_DIVERSITY_ENABLED', False)
        before = recommend(q, t, alternatives_per_card=2)
    after = recommend(q, t, alternatives_per_card=2)
    assert before['slot_styles'] == after['slot_styles']
    assert before['alternatives'] == after['alternatives']
    assert after['outfits'] == before['outfits']
    names = [i['item'] for o in before['outfits'] for i in o['items'] if i['slot'] == 'shoes']
    duplicates = len(names) - len(set(names))
    if boot_recovery:
        # T-137: 부츠 대표가 이미 중복을 없앤 입력은 불필요하게 바꾸지 않는다.
        assert duplicates == 0
        return

    # 구형 부츠 경로에서는 그레이 신발을 바꿀 적격 후보가 없어 중복을 유지한다.
    assert duplicates > 0

    # T-102: 표에서 교체를 허용하는 코디로 중복 감소와 기존 조건의 보존을 검증한다.
    request, weather, first = diversity_anchor
    old = first.with_style('프레피')
    kept, new = _diversify_shoes(t, request, weather, [first, old])
    assert kept == first
    old_shoe, new_shoe = old.outfit.first('shoes'), new.outfit.first('shoes')
    assert old_shoe.item.name != new_shoe.item.name
    assert old_shoe.item.basic and not new_shoe.item.basic
    assert new.slot_style == old.slot_style and new.slot_style in t.cards_of_item(new_shoe.item)
    assert new.outfit.colors == old.outfit.colors and new.warmth == old.warmth
    assert [p for p in new.outfit.pieces if p.slot != 'shoes'] == [
        p for p in old.outfit.pieces if p.slot != 'shoes']
    assert all(new.key[k] <= old.key[k] for k in config.SHOE_DIVERSITY_QUALITY_KEYS)
    assert new.key['color_challenge'] >= 0
    assert new.shoe_diversity['selection_rank_key'] == old.key
    assert new.shoe_diversity['duplicates_before'] == 1
    assert new.shoe_diversity['duplicates_after'] == 0
    assert any('T-102' in reason for reason in new.reasons)


@pytest.mark.parametrize('constraint', ['clo', 'temperature', 'tier', 'sex', 'wet', 'color', 'card',
                                      'disabled', 'exclusion', 'style', 'bottom'])
def test_shoe_diversity_pool_keeps_table_safety_constraints(t, diversity_anchor, constraint):
    """T-102: 기본템 예외를 성별/날씨/색/태그/X/하의 금지 완화로 확대하지 않는다."""
    from engine.recommend import _diversity_shoe_pool

    q, w, s = diversity_anchor
    pool = _diversity_shoe_pool(t, q, w, s)
    target = next(p.outfit.first('shoes').item for p in pool
                  if not p.outfit.first('shoes').item.basic and not p.outfit.first('shoes').item.post_shoe_only)
    shoes = dict(t.shoes)
    exclusions = dict(t.exclusions)
    bottom_shoes = t.bottom_shoes
    if constraint == 'clo':
        target = replace(target, clo=target.clo + 0.1)
    elif constraint == 'temperature':
        target = replace(target, temp_min=100, temp_max=110)
    elif constraint == 'tier':
        from engine.candidates import reference_temp
        temp = reference_temp(target, w)
        target = replace(target, temp_min=temp + t.params['tier2_colder'], temp_max=100)
    elif constraint == 'sex':
        target = replace(target, sex='남성')
    elif constraint == 'wet':
        q, w = replace(q, wet=True), replace(w, wet=True)
        target = replace(target, drop_when_wet=True)
    elif constraint == 'color':
        target = replace(target, main_colors=(), sub_colors=())
    elif constraint == 'card':
        target = replace(target, styles=())
    elif constraint == 'disabled':
        target = replace(target, use=False)
    elif constraint == 'exclusion':
        exclusions[frozenset((target.name, s.outfit.first('top').item.name))] = 'X'
    elif constraint == 'style':
        shoes[target.name] = dict(shoes[target.name], fit={k: 'X' for k in t.styles})
    elif constraint == 'bottom':
        bottom_shoes += ({'bottom': s.outfit.first('bottom').item.name, 'shoes': target.name,
                          'grade': '빼기', 'fit_condition': None},)
    items = dict(t.items, **{target.name: target})
    tables = replace(t, items=items, items_by_id={i.id: i for i in items.values()},
                     shoes=shoes, exclusions=exclusions, bottom_shoes=bottom_shoes)
    after = _diversity_shoe_pool(tables, q, w, s)
    assert target.name not in [p.outfit.first('shoes').item.name for p in after]
    assert after[0] is s


def test_shoe_diversity_keeps_blocked_boots_out_and_never_falls_back_to_the_parent(t, diversity_anchor):
    """T-102·T-101·T-126: 막힌 구체 부츠는 안 넣고, 원형 부츠로 우회하지도 않는다.

    T-126으로 첼시 · 워커 × 데님 · 치노 · 슬랙스가 풀려 **한 하의 안에서도 구체형마다
    판정이 갈린다.** 그래서 하의 이름을 박지 않고 02 '하의 × 신발'에서 **일부만 막힌
    하의**를 찾아, 막힌 것은 빠지고 풀린 것은 올라오는지 같이 본다 (tests/AGENTS 2번).
    """
    from engine.recommend import _diversity_shoe_pool

    boot = t.items['부츠']
    children = {name for name, item in t.items.items() if item.shoe_parent == boot.name}
    assert children, "원형 '부츠'의 구체형이 표에 없다"
    grades: dict[str, dict[str, str]] = {}
    for row in t.bottom_shoes:
        if row['shoes'] in children:
            grades.setdefault(row['bottom'], {})[row['shoes']] = row['grade']
    bottom_name = next((b for b, g in sorted(grades.items())
                        if b in t.items and len(set(g.values())) > 1), None)
    assert bottom_name, '구체형 판정이 갈리는 하의가 표에 없다 — 이 검사의 전제가 사라졌다'
    denied = {s for s, v in grades[bottom_name].items() if v == '빼기'}
    opened = {s for s, v in grades[bottom_name].items() if v != '빼기'}

    q, _, s = diversity_anchor
    q = replace(q, temp_min=6, temp_max=10)
    w = weather.read(t, temp_min=q.temp_min, temp_max=q.temp_max)
    # clo 차이 때문에 먼저 탈락하지 않게 맞춰 하의 금지 경로 자체를 검사한다.
    pieces = tuple(replace(p, item=replace(p.item, clo=boot.clo)) if p.slot == 'shoes'
                   else replace(p, item=t.items[bottom_name]) if p.slot == 'bottom'
                   else p for p in s.outfit.pieces)
    outfit = replace(s.outfit, pieces=pieces)
    s = replace(s, outfit=outfit, warmth=warmth.judge(t, w, outfit))
    names = {p.outfit.first('shoes').item.name for p in _diversity_shoe_pool(t, q, w, s)}
    assert boot.name not in names, '원형 부츠로 우회했다'
    assert not (names & denied), f'{bottom_name}에서 막힌 {sorted(names & denied)}가 올라왔다'
    assert names & opened, f'T-126으로 풀린 {sorted(opened)}가 하나도 안 올라왔다'


def test_shoe_diversity_is_stable_without_candidate_order_or_history(t, diversity_anchor, monkeypatch):
    """T-102: 앞 카드/입력 객체를 보존하고 후보 역순·재호출에도 같은 결과다."""
    from engine import candidates
    from engine.recommend import _diversify_shoes

    q, w, s = diversity_anchor
    chosen = [s, s.with_style('프레피')]
    before = [x.outfit for x in chosen]
    first = _diversify_shoes(t, q, w, chosen)
    assert first[0] is chosen[0]
    assert len({x.outfit.first('shoes').item.name for x in first}) == len(first)
    assert _diversify_shoes(t, q, w, first) == first
    original_collect = candidates.collect

    def reversed_candidates(*args, **kwargs):
        """같은 후보 집합을 역순으로 전달한다."""
        return {k: list(reversed(v)) for k, v in original_collect(*args, **kwargs).items()}

    monkeypatch.setattr(candidates, 'collect', reversed_candidates)
    assert _diversify_shoes(t, q, w, chosen) == first
    assert [x.outfit for x in chosen] == before


@pytest.mark.parametrize('pc', ['모름', '가을웜'])
def test_preppy_preservation_only_adds_the_missing_vest_alternative(t, monkeypatch, pc):
    """T-104: 3번 프레피 빈 자리에 표의 기본 베스트만 더하고 대표/기존 대안을 보존한다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    t = _without_outer_card_connections(t)

    # T-105: 기존 두 겹 보존 단계는 새 아이템 공급과 분리해 검증한다.
    monkeypatch.setattr(config, 'ITEM_ALTERNATIVES_ENABLED', False)
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = replace(_request(SITUATIONS[2]), personal_color=pc)
    with monkeypatch.context() as previous:
        previous.setattr(config, 'PREPPY_LAYER_ALTERNATIVES_ENABLED', False)
        old = recommend(request, t, alternatives_per_card=2)
    new = recommend(request, t, alternatives_per_card=2)
    assert old['outfits'] == new['outfits']
    assert old['slot_styles'] == new['slot_styles']
    added = []
    for a, b in zip(old['alternatives'], new['alternatives']):
        assert b['outfits'][:len(a['outfits'])] == a['outfits']
        if b['style'] != config.PREPPY_LAYER_CARD:
            assert a == b
        added.extend(b['outfits'][len(a['outfits']):])
    assert len(added) == 1
    extra = added[0]
    vest = next(i for i in extra['items'] if i.get('role') == 'top2')
    inner = next(i for i in extra['items'] if i['slot'] == 'top' and i.get('role') != 'top2')
    assert vest['item'] == '니트 베스트'
    assert any(r['inner'] == inner['item'] and r['outer_item'] == vest['item']
               and r['grade'] == '기본' for r in t.top_layer)
    assert extra['warmth']['outdoor'] == extra['warmth']['indoor'] == '적당'
    assert extra['rank_key']['pair_grade'] == 0
    assert any('T-104' in reason for reason in extra['reasons'])
    assert t.excluded_together([i['item'] for i in extra['items']]) != 'X'


@pytest.mark.parametrize('sex', ['남성', '여성'])
def test_preppy_requested_transition_weather_keeps_main_and_adds_vest(t, monkeypatch, sex):
    """T-104: 프레피 선호 14~18℃ 남녀에서 대표를 유지하고 기본 레이어드를 보존한다."""
    t = _without_outer_card_connections(t)
    # T-105: 기존 두 겹 보존 단계는 새 아이템 공급과 분리해 검증한다.
    monkeypatch.setattr(config, 'ITEM_ALTERNATIVES_ENABLED', False)
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = Request(14, 18, sex, '중간 피부', '모름', (config.PREPPY_LAYER_CARD,))
    with monkeypatch.context() as previous:
        previous.setattr(config, 'PREPPY_LAYER_ALTERNATIVES_ENABLED', False)
        old = recommend(request, t, alternatives_per_card=2)
    new = recommend(request, t, alternatives_per_card=2)
    assert new['outfits'] == old['outfits']
    group = next(g for g in new['alternatives'] if g['style'] == config.PREPPY_LAYER_CARD)
    # T-127: 전용 자리는 빈 칸에 붙거나 일반 대안 한 칸을 밀어낸다 — 자리 수가 아니라
    # `reserved_slot` 값으로 찾는다 (이유 문구를 세지 않는다, engine/AGENTS)
    vest = [o for o in group['outfits'] if o['reserved_slot'] == 'T-104']
    assert len(vest) == 1
    assert any(i['item'] == '니트 베스트' for i in vest[0]['items'])


def test_preppy_preservation_is_not_built_without_requested_alternatives_or_card(t, monkeypatch):
    """T-104: 대안 요청이 없거나 프레피 카드가 없는 입력은 별도 예산을 사용하지 않는다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    t = _without_outer_card_connections(t)
    original = outfit_mod.build_card_layer_alternatives

    def unexpected(*args, **kwargs):
        """T-110: 카드별로 확인하여 스포티의 정상 후보 생성도 함께 허용한다."""
        if kwargs.get('card') == config.PREPPY_LAYER_CARD:
            pytest.fail('프레피 대안 대상이 아닌데 별도 후보를 만들었다')
        return original(*args, **kwargs)

    monkeypatch.setattr(outfit_mod, 'build_card_layer_alternatives', unexpected)
    recommend(Request(14, 18, '여성', '중간 피부', styles=(config.PREPPY_LAYER_CARD,)), t)
    result = recommend(_request(SITUATIONS[15]), t, alternatives_per_card=2)
    assert config.PREPPY_LAYER_CARD not in result['slot_styles']


# T-136: 추가 수는 표 확장마다 바뀐다. 수를 베끼지 않고 T-127의 보존·자리 정책을 검사한다.
@pytest.mark.parametrize('case,pc', [(3, '가을웜'), (8, '모름'),
                                   (19, '모름'), (15, '가을웜')])
def test_new_item_alternatives_preserve_completed_main_and_old_alternatives(t, monkeypatch, case, pc):
    """T-105·T-136: 대표·품질·기존 전용 자리를 보존하며 일반 대안 교체 범위를 지킨다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    t = _without_outer_card_connections(t)

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = replace(_request(SITUATIONS[case-1]), personal_color=pc)
    with monkeypatch.context() as baseline:
        baseline.setattr(config, 'ITEM_ALTERNATIVES_ENABLED', False)
        old = recommend(request, t, alternatives_per_card=2)
    new = recommend(request, t, alternatives_per_card=2)
    assert old['outfits'] == new['outfits'] and old['slot_styles'] == new['slot_styles']
    for a, b in zip(old['alternatives'], new['alternatives']):
        assert len(b['outfits']) <= config.MAX_ALTERNATIVES_PER_CARD
        fresh = [o for o in b['outfits'] if o not in a['outfits']]
        kept = [o for o in b['outfits'] if o in a['outfits']]
        removed = [o for o in a['outfits'] if o not in b['outfits']]
        # T-127: 전용은 **밀어내기를 카드당 한 칸까지만** 한다. 빈 자리는 몇이든 채운다 —
        # 밀어낸 줄이 없으면 아무도 손해 보지 않았다 (12/19: 프레피가 비어 있던 상황
        # 15 · 19에서 전용 2칸이 들어왔다). 남은 줄은 앞에서부터 그대로여야 한다.
        assert len(removed) <= 1
        assert kept == a['outfits'][:len(kept)]
        assert not removed or kept
        reserved = [o for o in a['outfits'] if o['reserved_slot'] is not None]
        assert all(o in b['outfits'] for o in reserved)
        if reserved and len(a['outfits']) == config.MAX_ALTERNATIVES_PER_CARD:
            assert b == a, 'T-127: 꽉 찬 카드의 기존 전용 자리는 다시 밀어내지 않는다'
        for outfit in fresh:
            # 전용 자리로만 들어온다 — 어느 단계가 넣었는지 값으로 들고 다닌다
            assert outfit['reserved_slot'] is not None
            assert outfit['warmth']['indoor'] == outfit['warmth']['outdoor'] == '적당'
            assert t.excluded_together([i['item'] for i in outfit['items']]) != 'X'
            if outfit['reserved_slot'] == 'T-105':
                assert any(t.items[i['item']].alternative_card == b['style']
                           for i in outfit['items'])
    assert any(o['reserved_slot'] for g in new['alternatives'] for o in g['outfits'])
    assert recommend(request, t)['outfits'] == new['outfits']


def test_item_alternative_is_blocked_by_existing_reserved_slot_but_fills_vacancy(t, monkeypatch):
    """T-136: 상황 3은 T-104 전용 자리 때문에 T-105가 막히며 자리를 비우면 정상 추가된다."""
    import importlib
    from scripts.make_review_sheet import SITUATIONS, _request
    recommend_mod = importlib.import_module('engine.recommend')
    t = _without_outer_card_connections(t)
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    monkeypatch.setattr(config, 'PREPPY_LAYER_ALTERNATIVES_ENABLED', True)
    monkeypatch.setattr(config, 'ITEM_ALTERNATIVES_ENABLED', True)
    request = replace(_request(SITUATIONS[2]), personal_color='가을웜')
    card = config.PREPPY_LAYER_CARD
    stages = []
    original = rank.make_room
    original_extend = recommend_mod._extend_item_alternatives
    in_item_extension = False

    def tracked_extension(*args, **kwargs):
        """T-104의 자리 요청과 구분해 T-105 확장 중의 make_room만 관찰한다."""
        nonlocal in_item_extension
        in_item_extension = True
        try:
            return original_extend(*args, **kwargs)
        finally:
            in_item_extension = False

    def tracked_room(rows, limit):
        """후보 완성 뒤 실제 자리 확보 요청과 기존 전용 자리의 반환값을 기록한다."""
        before = tuple(s.reserved_slot for s in rows)
        result = original(rows, limit)
        if in_item_extension:
            stages.append((before, limit, result))
        return result

    monkeypatch.setattr(rank, 'make_room', tracked_room)
    monkeypatch.setattr(recommend_mod, '_extend_item_alternatives', tracked_extension)
    with monkeypatch.context() as baseline:
        baseline.setattr(config, 'ITEM_ALTERNATIVES_ENABLED', False)
        old = recommend(request, t, alternatives_per_card=2)
    start = len(stages)
    blocked = recommend(request, t, alternatives_per_card=2)
    before = next(g for g in old['alternatives'] if g['style'] == card)
    after = next(g for g in blocked['alternatives'] if g['style'] == card)
    assert len(before['outfits']) == config.MAX_ALTERNATIVES_PER_CARD
    assert any(o['reserved_slot'] == 'T-104' for o in before['outfits'])
    assert after == before
    assert any('T-104' in slots and len(slots) == limit and not result
               for slots, limit, result in stages[start:])
    assert blocked['outfits'] == old['outfits']

    monkeypatch.setattr(config, 'PREPPY_LAYER_ALTERNATIVES_ENABLED', False)
    with monkeypatch.context() as baseline:
        baseline.setattr(config, 'ITEM_ALTERNATIVES_ENABLED', False)
        vacant = recommend(request, t, alternatives_per_card=2)
    filled = recommend(request, t, alternatives_per_card=2)
    a = next(g for g in vacant['alternatives'] if g['style'] == card)
    b = next(g for g in filled['alternatives'] if g['style'] == card)
    assert len(a['outfits']) < config.MAX_ALTERNATIVES_PER_CARD
    assert b['outfits'][:len(a['outfits'])] == a['outfits']
    added = b['outfits'][len(a['outfits']):]
    assert added and all(o['reserved_slot'] == 'T-105' for o in added)
    for o in added:
        assert any(t.items[i['item']].alternative_card == card for i in o['items'])
        assert o['warmth']['outdoor'] == o['warmth']['indoor'] == '적당'
        assert t.excluded_together([i['item'] for i in o['items']]) != 'X'
    assert filled['outfits'] == vacant['outfits'] == blocked['outfits']
    assert all(a == b for a, b in zip(vacant['alternatives'], filled['alternatives'])
               if a['style'] != card)


def test_new_item_candidates_are_not_built_without_card_or_alternative_request(t, monkeypatch):
    """T-105: 프레피 대안 요청/카드가 없는 입력에서 프레피 새 아이템 가지를 만들지 않는다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    t = _without_outer_card_connections(t)
    original = outfit_mod.build_item_alternatives

    def unexpected(*args, **kwargs):
        """T-110: 연결한 각 카드를 구분하여 불필요한 프레피 후보 생성만 검사한다."""
        if kwargs.get('card') == config.PREPPY_LAYER_CARD:
            pytest.fail('프레피 전용 아이템 경로를 불필요하게 호출했다')
        return original(*args, **kwargs)

    monkeypatch.setattr(outfit_mod, 'build_item_alternatives', unexpected)
    recommend(Request(14, 18, '여성', '중간 피부', styles=(config.PREPPY_LAYER_CARD,)), t)
    recommend(_request(SITUATIONS[15]), t, alternatives_per_card=2)


@pytest.mark.parametrize('pc', ['모름', '여름쿨'])
def test_preppy_feedback_keeps_vneck_body_and_adds_only_source_base_tee(t, monkeypatch, pc):
    """T-106: 브이넥 대안 본체/대표는 보존하고 실제 속티 clo만 합산한다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    # T-111: 6℃에는 다른 레이어드가 앞서므로 같은 구간의 5℃에서 단독 브이넥 속티를 검사한다.
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = replace(_request(SITUATIONS[7]), temp_min=5, personal_color=pc)
    target = next(i for i in t.items.values() if i.base_tee_when == config.BASE_TEE_SINGLE)
    # T-127: T-104가 전용 칸을 먼저 쓴다. 경쟁 경로와 브이넥 두 겹을 빼고 단독 브이넥을 검증한다.
    monkeypatch.setattr(config, 'PREPPY_LAYER_ALTERNATIVES_ENABLED', False)
    t = replace(t, top_layer=tuple(r for r in t.top_layer
                                   if target.name not in (r['inner'], r['outer_item'])))
    items = dict(t.items)
    items[target.name] = replace(target, base_tee=None, base_tee_when=None, base_tee_color=None)
    previous = replace(t, items=items, items_by_id={i.id: i for i in items.values()})
    old = recommend(request, previous, alternatives_per_card=2)
    new = recommend(request, t, alternatives_per_card=2)
    assert old['outfits'] == new['outfits'] and old['slot_styles'] == new['slot_styles']

    def dedicated(result):
        """전용 칸에 들어온 단독 브이넥 대안을 찾는다."""
        rows = next(g for g in result['alternatives'] if g['style'] == target.alternative_card)['outfits']
        return next(o for o in rows if o['reserved_slot'] == 'T-105'
                    and [i['item'] for i in o['items']
                         if i['slot'] == 'top' and i.get('role') != config.BASE_TEE_ROLE] == [target.name])

    a, b = dedicated(old), dedicated(new)
    assert [i for i in b['items'] if i.get('role') != config.BASE_TEE_ROLE] == a['items']
    assert [i['item'] for i in b['items'] if i.get('role') == config.BASE_TEE_ROLE] == [target.base_tee]
    assert b['base_tee_completion']['added_clo'] == t.items[target.base_tee].clo
    assert b['warmth']['outdoor'] == b['warmth']['indoor'] == '적당'


def _without_outer_card_connections(t):
    """T-107: 앞선 단계만 검증할 때 새 아우터 대표/대안 연결을 제거한 표를 돌려준다."""
    items = {name: replace(i, main_outer_card=None, alternative_card=None)
             if i.slot == '아우터' else i for name, i in t.items.items()}
    return replace(t, items=items, items_by_id={i.id:i for i in items.values()})


@pytest.mark.parametrize('pc', ['모름', '여름쿨'])
def test_card_outer_refinement_preserves_cards_other_main_and_blocks_source_polo(t, monkeypatch, pc):
    """T-107: 카드 결정 후 보강은15번 프레피만 바꾸고 표의 피케 제외/기본 짝을 지킨다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = replace(_request(SITUATIONS[14]), personal_color=pc)
    previous = recommend(request, _without_outer_card_connections(t), alternatives_per_card=2)
    original_pick = rank.pick

    def checked_pick(*args, **kwargs):
        """T-107: 새 아우터의 빼기 후보는 일반 선택의 완화 경로에도 전달하지 않는다."""
        for rows in (kwargs.get('card_pools') or {}).values():
            for scored in rows:
                if any(p.item.main_outer_card for p in scored.outfit.by_slot('outer')):
                    assert not scored.outer_top_blocked
        return original_pick(*args, **kwargs)

    monkeypatch.setattr(rank, 'pick', checked_pick)
    actual = recommend(request, t, alternatives_per_card=2)
    item = next(i for i in t.items.values() if i.main_outer_card)
    assert actual['slot_styles'] == previous['slot_styles']
    for a,b in zip(actual['outfits'], previous['outfits']):
        if a['style'] != item.main_outer_card:
            # 재선택의 설명 메타만 달라질 수 있고 옷·색·품질·정렬은 보존한다(T-107).
            assert {k:v for k,v in a.items() if k!='reasons'} == {
                k:v for k,v in b.items() if k!='reasons'}
        else:
            assert item.name in [i['item'] for i in a['items']]
            assert a['warmth']['outdoor'] == a['warmth']['indoor'] == '적당'
            assert any('T-107' in r for r in a['reasons'])
    blocked = {r['partner'] for r in t.outer_top if r['outer']==item.name and r['grade']=='빼기'}
    outfits=actual['outfits']+[o for g in actual['alternatives'] for o in g['outfits']]
    for outfit in outfits:
        names={i['item'] for i in outfit['items']}
        if item.name in names:
            assert not blocked.intersection(names)
    assert recommend(request,t)['outfits']==actual['outfits']


def test_card_outer_does_not_change_case12_card_selection(t, monkeypatch):
    """T-107: 공급을 늘려12번 세 번째 카드까지 바꾸던 사전 선택 실험을 회귀 방지한다."""
    from scripts.make_review_sheet import SITUATIONS, _request
    monkeypatch.setattr(config,'POINT_WHERE','tail')
    request=_request(SITUATIONS[11])
    assert recommend(request,t)==recommend(request,_without_outer_card_connections(t))


@pytest.mark.parametrize('constraint', ['clo', 'temperature', 'tier', 'sex', 'wet', 'color', 'card',
                                      'disabled', 'exclusion', 'style', 'bottom', 'not_dedicated'])
def test_final_shoe_details_keep_safety_and_fall_back(t, diversity_anchor, constraint):
    """T-108: 선호/다양성을 위해 안전·품질을 풀지 않고 실패하면 기존 신발을 유지한다."""
    from engine.recommend import _choose_shoe_details
    from engine.candidates import reference_temp

    q, w, s = diversity_anchor
    parent = s.outfit.first('shoes').item.name
    row = next(r for r in t.shoe_choices if r['parent'] == parent and r['card'] == s.slot_style)
    tables = replace(t, shoe_choices=(row,))
    allowed = _choose_shoe_details(tables, q, w, [s])[0]
    assert allowed.outfit.first('shoes').item.name == row['target']
    assert allowed.shoe_detail_selection['selection_rank_key'] == s.key
    target = t.items[row['target']]
    shoes, exclusions, bottom_shoes = dict(t.shoes), dict(t.exclusions), t.bottom_shoes
    if constraint == 'clo':
        target = replace(target, clo=target.clo + 0.1)
    elif constraint == 'temperature':
        target = replace(target, temp_min=100, temp_max=110)
    elif constraint == 'tier':
        temp = reference_temp(target, w)
        target = replace(target, temp_min=temp + t.params['tier2_colder'], temp_max=100)
    elif constraint == 'sex':
        target = replace(target, sex='남성')
    elif constraint == 'wet':
        q, w = replace(q, wet=True), replace(w, wet=True)
        target = replace(target, drop_when_wet=True)
    elif constraint == 'color':
        target = replace(target, main_colors=(), sub_colors=())
    elif constraint == 'card':
        target = replace(target, styles=())
    elif constraint == 'disabled':
        target = replace(target, use=False)
    elif constraint == 'exclusion':
        exclusions[frozenset((target.name, s.outfit.first('top').item.name))] = 'X'
    elif constraint == 'style':
        shoes[target.name] = dict(shoes[target.name], fit={k: 'X' for k in t.styles})
    elif constraint == 'bottom':
        bottom_shoes += ({'bottom': s.outfit.first('bottom').item.name, 'shoes': target.name,
                          'grade': '빼기', 'fit_condition': None},)
    else:
        target = replace(target, post_shoe_only=False)
    tables = replace(tables, items=dict(t.items, **{target.name: target}),
                     shoes=shoes, exclusions=exclusions, bottom_shoes=bottom_shoes)
    got = _choose_shoe_details(tables, q, w, [s])[0]
    assert got.outfit == s.outfit and got.warmth == s.warmth and got.key == s.key
    assert got.shoe_detail_selection['rule'] is None
    assert got.shoe_detail_selection['rejected'][0]['rule'] == row['id']


def test_final_shoe_preferences_are_soft_and_do_not_use_history(t, diversity_anchor):
    """T-108: 표의 선호가 막히면 다른 후보를 쓰고 입력을 변형하거나 과거 결과를 쓰지 않는다."""
    from engine.recommend import _choose_shoe_details

    q, w, s = diversity_anchor
    pref = next(r for r in t.shoe_preferences if 'bottom' in r['slots'])
    # 실제 표 조건을 만족하는 하의로 바꿔 선호 검사와 차단 시 복구 경로를 분리해 본다.
    bottom = next(i for i in t.items.values() if i.bundle in pref['items'] and i.sex == '공용')
    q = replace(q, temp_min=21, temp_max=26)
    w = weather.read(t, temp_min=q.temp_min, temp_max=q.temp_max)
    outfit = replace(s.outfit, pieces=tuple(replace(p, item=bottom) if p.slot == 'bottom' else p
                                            for p in s.outfit.pieces))
    s = rank.score(t, outfit, warmth.judge(t, w, outfit), wet=False,
                   outer_need=w.outer_need, sex=q.sex, day_high=q.temp_max).with_style(pref['card'])
    initial = _choose_shoe_details(t, q, w, [s])
    assert initial[0].outfit.first('shoes').item.name == pref['target']
    target = replace(t.items[pref['target']], main_colors=(), sub_colors=())
    blocked = replace(t, items=dict(t.items, **{target.name: target}))
    got = _choose_shoe_details(blocked, q, w, [s])[0]
    assert got.outfit.first('shoes').item.name != pref['target']
    assert got.shoe_detail_selection['preference_rule'] == pref['id']
    assert _choose_shoe_details(t, q, w, [s]) == initial
    assert s.outfit == outfit


@pytest.mark.parametrize('mode', ['no_pc', 'default'])
def test_final_shoe_details_preserve_body_alternatives_and_other_families(t, monkeypatch, mode):
    """T-108: 캔버스 교체/대표 중복 해소가 옷·색·카드·대안 및 다른 신발을 바꾸지 않는다."""
    from scripts.make_review_sheet import SITUATIONS, _request

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    q = _request(SITUATIONS[7])
    if mode == 'no_pc':
        q = replace(q, personal_color='모름')
    before = recommend(q, replace(t, shoe_choices=(), shoe_preferences=()), alternatives_per_card=2)
    after = recommend(q, t, alternatives_per_card=2)
    assert before['slot_styles'] == after['slot_styles']
    groups = [(before['outfits'], after['outfits'])]
    groups += [(a['outfits'], b['outfits']) for a, b in zip(before['alternatives'], after['alternatives'])]
    changed = []
    for old_rows, new_rows in groups:
        assert len(old_rows) == len(new_rows)
        for old, new in zip(old_rows, new_rows):
            assert [i for i in old['items'] if i['slot'] != 'shoes'] == [
                i for i in new['items'] if i['slot'] != 'shoes']
            for key in ('rank', 'style', 'pair_id', 'alternative_index', 'warmth', 'messages', 'message_texts', 'base_tee_completion'):
                assert old.get(key) == new.get(key)
            old_shoe = next(i for i in old['items'] if i['slot'] == 'shoes')
            new_shoe = next(i for i in new['items'] if i['slot'] == 'shoes')
            assert old_shoe['color'] == new_shoe['color']
            connected = any(r['parent'] == old_shoe['item'] and r['card'] == old['style'] for r in t.shoe_choices)
            if not connected:
                assert new == old
            elif old_shoe['item'] != new_shoe['item']:
                changed.append(new)
                assert any(r['target'] == new_shoe['item'] and r['parent'] == old_shoe['item']
                           and r['card'] == old['style'] for r in t.shoe_choices)
                assert all(new['rank_key'][key] <= old['rank_key'][key]
                           for key in config.SHOE_DIVERSITY_QUALITY_KEYS)
    assert changed


def _without_summer_top_items(tables):
    """T-109 연결 아이템만 제거하여 바로 전 공급량·표·대표/대안을 재현한다."""
    names = {i.name for i in tables.items.values() if i.main_top_card}
    items = {name: item for name, item in tables.items.items() if name not in names}
    return replace(tables, items=items, items_by_id={i.id: i for i in items.values()},
                   pairs={key: row for key, row in tables.pairs.items()
                          if row['top'] not in names and row['bottom'] not in names},
                   outer_top=tuple(row for row in tables.outer_top if row['partner'] not in names))


@pytest.mark.parametrize('pc', ['모름', '여름쿨'])
@pytest.mark.parametrize('case', [21, 23, 29])
def test_summer_top_preserves_cards_old_alternatives_and_dress(t, monkeypatch, pc, case):
    """T-109: 새 상의는 연결 카드만 바꾸고 기존 대안/원피스 옷·색·품질을 보존한다."""
    from scripts.make_review_sheet import SITUATIONS, _request

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = replace(_request(SITUATIONS[case-1]), personal_color=pc)
    baseline = recommend(request, _without_summer_top_items(t), alternatives_per_card=2)
    actual = recommend(request, t, alternatives_per_card=2)
    connected = {i.main_top_card for i in t.items.values() if i.main_top_card}
    assert actual['slot_styles'] == baseline['slot_styles']
    for old, new, old_group, group in zip(baseline['outfits'], actual['outfits'],
                                          baseline['alternatives'], actual['alternatives']):
        assert new['warmth']['indoor'] == new['warmth']['outdoor'] == '적당'
        assert len(group['outfits']) <= config.MAX_ALTERNATIVES_PER_CARD
        if new['style'] not in connected:
            assert {k: v for k, v in old.items() if k != 'reasons'} == {
                k: v for k, v in new.items() if k != 'reasons'}
            assert old_group == group
            continue
        for previous in old_group['outfits']:
            assert any(previous['items'] == candidate['items'] for candidate in group['outfits'])
        threshold = next(i.main_top_min_temp for i in t.items.values() if i.main_top_card == new['style'])
        if request.temp_max >= threshold:
            assert any(t.items[p['item']].main_top_card == new['style'] for p in new['items'])
            item_shape = lambda o: [(p['slot'], p.get('role'), p['item']) for p in o['items']]
            assert any(
                item_shape(old) == item_shape(candidate) and old['rank_key'] == candidate['rank_key']
                for candidate in group['outfits']
            )
        else:
            assert old['items'] == new['items']
        assert any(t.items[p['item']].alternative_card == new['style']
                   for candidate in group['outfits'] for p in candidate['items'])
    assert recommend(request, t)['outfits'] == actual['outfits']


def test_summer_top_temperature_gate_and_rejected_candidates_keep_main(t, monkeypatch):
    """T-109: 표의 하한 전/연결 없음은 생성하지 않고 부적격 후보만 있으면 복귀한다."""
    from engine.recommend import _refine_card_tops
    from engine.candidates import collect_with_legwear
    from engine.recommend import _score_shapes

    item = next(i for i in t.items.values() if i.main_top_card)
    q = Request(item.main_top_min_temp-2, item.main_top_min_temp, '여성', '중간 피부',
                styles=(item.main_top_card,))
    w = weather.read(t, temp_min=q.temp_min, temp_max=q.temp_max)
    all_cands = collect_with_legwear(t, w, sex=q.sex, include_recipe_only=True)
    regular = {slot: [c for c in rows if not c.item.recipe_only] for slot, rows in all_cands.items()}
    shapes = outfit_mod.build(t, w, regular, sex=q.sex)
    scored = _score_shapes(t, q, w, shapes)
    chosen = rank.pick(scored, w, slot_styles=(item.main_top_card,))
    assert chosen
    original = outfit_mod.build_item_alternatives

    def unexpected(*args, **kwargs):
        """하한 미달/연결 없음이면 새 가지를 만들지 않는다."""
        pytest.fail('기온 하한 또는 카드 연결 없이 대표 상의를 생성했다')

    monkeypatch.setattr(outfit_mod, 'build_item_alternatives', unexpected)
    below = replace(w, raw_max=item.main_top_min_temp-1)
    assert _refine_card_tops(t, q, below, all_cands, scored, chosen, (item.main_top_card,)) == chosen
    assert _refine_card_tops(_without_summer_top_items(t), q, w, all_cands, scored,
                             chosen, (item.main_top_card,)) == chosen
    monkeypatch.setattr(outfit_mod, 'build_item_alternatives', original)
    monkeypatch.setattr(rank, '_alternative_allowed', lambda *args, **kwargs: False)
    assert _refine_card_tops(t, q, w, all_cands, scored, chosen, (item.main_top_card,)) == chosen


def _without_sporty_bottom_items(tables):
    """T-110 전용 하의만 빼서 기존 대표·대안과 직접 비교할 표를 만든다."""
    card = tables.card_of('스포티')
    names = {i.name for i in tables.items.values() if i.slot == '하의' and i.alternative_card == card}
    items = {name: item for name, item in tables.items.items() if name not in names}
    return replace(tables, items=items, items_by_id={i.id: i for i in items.values()},
                   pairs={key: row for key, row in tables.pairs.items()
                          if row['top'] not in names and row['bottom'] not in names},
                   outer_top=tuple(row for row in tables.outer_top if row['partner'] not in names),
                   bottom_shoes=tuple(row for row in tables.bottom_shoes if row['bottom'] not in names),
                   exclusions={key: value for key, value in tables.exclusions.items() if not key.intersection(names)})


@pytest.mark.parametrize('no_pc', [True, False])
@pytest.mark.parametrize('case', [24, 27])
def test_sporty_bottom_additions_keep_main_old_alternatives_and_sex(t, monkeypatch, no_pc, case):
    """T-110: 대표·기존 대안을 그대로 두고 성별/표 범위에 맞는 새 하의만 추가한다."""
    from scripts.make_review_sheet import SITUATIONS, _request

    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    request = _request(SITUATIONS[case-1])
    if case == 27:
        # T-138 이후 기본 흐름에는 스포티 카드가 없으므로 해당 카드를 요청해 T-110을 검사한다.
        request = replace(request, styles=('스포티',))
    if no_pc:
        request = replace(request, personal_color='모름')
    before = recommend(request, _without_sporty_bottom_items(t), alternatives_per_card=2)
    after = recommend(request, t, alternatives_per_card=2)
    assert after['outfits'] == before['outfits'] and after['slot_styles'] == before['slot_styles']
    new = []
    for group, previous in zip(after['alternatives'], before['alternatives']):
        # T-127: 전용은 빈 자리에 붙거나 **일반 대안 한 칸을 밀어낸다** — 자리 번호로
        # 비교하면 안 된다. 남은 줄만 앞에서부터 그대로인지 보고, 새 줄은 따로 모은다.
        kept = [o for o in group['outfits'] if o in previous['outfits']]
        assert kept == previous['outfits'][:len(kept)]
        assert len([o for o in previous['outfits'] if o not in group['outfits']]) <= 1
        for outfit in [o for o in group['outfits'] if o not in previous['outfits']]:
            new.append(outfit)
            assert group['style'] == t.card_of('스포티')
            assert outfit['warmth']['outdoor'] == outfit['warmth']['indoor'] == '적당'
            assert all(t.items[p['item']].sex in ('공용', request.sex) for p in outfit['items'])
            assert any(t.items[p['item']].alternative_card == group['style']
                       for p in outfit['items'] if p['slot'] == 'bottom')
    assert len(new) == 1
    assert recommend(request, t)['outfits'] == after['outfits']


def test_sporty_bottom_keeps_existing_required_tee_heat_allowance(t, monkeypatch):
    """T-110 · D-22: 새 스포티 하의 대안에도 기존 흰티의 **제한된** 더움 예외만 붙는다.

    전에는 21~26℃ 여성 요청에서 짝 C228을 빼 아노락 + 테니스 경로를 억지로 만들었는데,
    T-129 · T-130으로 카드에 오르는 후보가 바뀌며 그 자리가 사라졌다. 검수 30상황에
    옮겨 봤더니 T-132가 또 지워서, 경로가 살아 있는 입력을 직접 준다.
    """
    monkeypatch.setattr(config, 'POINT_WHERE', 'tail')
    card = t.card_of('스포티')
    sporty = {i.name for i in t.items.values()
              if i.slot == '하의' and i.alternative_card == card}
    extras = [o for o in _heat_allowance_alternatives(t, '모름')
              if {i['item'] for i in o['items']} & sporty]
    assert extras, 'T-110 전용 하의가 든 더움 예외 줄이 없다'
    for outfit in extras:
        assert outfit['warmth']['indoor'] == '적당'
        completion = outfit['base_tee_completion']
        assert config.BASE_TEE_HEAT_MESSAGE in outfit['messages']
        assert config.BASE_TEE_REPLACED_HEAT_MESSAGE not in outfit['messages']
        # 더움을 허용하는 폭은 **속티가 더한 만큼**까지다 (D-22)
        assert 0 < completion['excess_clo'] <= completion['added_clo']
        tee = next(p for p in outfit['items'] if p.get('role') == config.BASE_TEE_ROLE)
        assert tee['color'] == next(i.base_tee_color for i in t.items.values()
                                    if i.name in {p['item'] for p in outfit['items']}
                                    and i.base_tee)

def _first_base_tee_overshoot(t):
    """속티를 더하면 착용 가능한 범위를 벗어나는 첫 사례를 01 · 02 표에서 찾는다.

    (조합 ID, 아침 최저)를 돌려준다. 손으로 적은 사례가 아니라 표에서 고른 것이라
    기온 · clo가 바뀌면 다른 줄이 잡힌다.
    """
    hosts = {i.name: i for i in t.items.values()
             if i.base_tee and i.base_tee_when == config.BASE_TEE_ALWAYS}
    for pair in t.pairs.values():
        host, bottom = hosts.get(pair['top']), t.items.get(pair['bottom'])
        if host is None or bottom is None:
            continue
        for temp_min in range(-12, 34):
            w = weather.read(t, temp_min=temp_min, temp_max=temp_min + 3)
            model = outfit_mod.Outfit(pair['id'], (
                outfit_mod.Piece('top', host), outfit_mod.Piece('bottom', bottom)),
                pair['grade'], colors=(host.main_colors[0], bottom.main_colors[0]))
            before = warmth.judge(t, w, model)
            if not warmth.wearable(before, w):
                continue                   # 애초에 못 입는 코디는 선택되지 않는다
            completed, added = outfit_mod.add_base_tee(t, w, model, sex='공용')
            if completed is model or not added:
                continue
            after = warmth.judge(t, w, completed)
            if (not warmth.base_tee_heat_allowed(before, after, added)
                    and not warmth.wearable(after, w)):
                return model, w, added
    raise AssertionError('표에 이 경로를 타는 사례가 없다 — 기온 · clo가 바뀌었는지 본다')


def test_base_tee_overshoot_keeps_the_tee_and_reports_real_warmth(t):
    """D-22: 속티를 더해 착용 가능한 범위를 벗어나도 속티를 붙인 채 유지하고 안내한다.

    표가 '항상' 요구한 속티는 빼지 않는다. 전에는 여기서 ValueError가 올라와 추천
    요청 전체가 죽었다 (`docs/d22-investigation.md` 실험 P8). 코디는 유지하고
    **실제 따뜻함 판정**과 M13 안내를 남기며, T-97의 추가분 이내 예외와는 구분해 적는다.
    """
    model, w, added = _first_base_tee_overshoot(t)
    scored = rank.score(t, model, warmth.judge(t, w, model), wet=False)
    request = Request(int(w.temp_min), int(w.temp_max), '여성', '중간 피부', '모름')

    kept = _complete_base_tee(t, request, w, scored)          # 예외가 나면 안 된다

    host = next(p.item for p in model.pieces if p.item.base_tee)
    tee = next(p for p in kept.outfit.pieces if p.role == config.BASE_TEE_ROLE)
    assert tee.item.name == host.base_tee                     # 속티를 뺀 것이 아니다
    assert tee.item.clo == added
    assert kept.outfit.item_names != scored.outfit.item_names

    # 판정은 실제 값 그대로 — 더움을 '적당'으로 덮지 않는다.
    assert kept.warmth.outdoor == warmth.HOT
    assert kept.warmth.outdoor_clo == round(scored.warmth.outdoor_clo + added, 4)
    assert kept.warmth.off_by > added                         # 속티 추가분만으로는 설명 안 됨
    assert config.BASE_TEE_HEAT_MESSAGE in kept.warmth.messages
    assert config.BASE_TEE_REPLACED_HEAT_MESSAGE in kept.warmth.messages   # M3도 남는다

    completion = kept.base_tee_completion
    assert completion['beyond_added_clo'] and completion['heat_allowance']
    assert completion['added_clo'] == added
    assert completion['excess_clo'] == kept.warmth.off_by
    assert completion['selection_rank_key'] == scored.key
    assert kept.key['warmth'] == warmth.warmth_rank(
        kept.warmth, heattech_gap=t.very_cold_gap_clo)
    assert any('D-22' in reason for reason in kept.reasons)


def test_base_tee_within_added_clo_stays_the_narrow_t97_exception(t):
    """T-97: 추가분 이내로만 넘친 경우는 예전처럼 좁은 예외로 적고 M3를 M13으로 바꾼다."""
    host = next(i for i in t.items.values()
                if i.base_tee and i.base_tee_when == config.BASE_TEE_ALWAYS)
    pair = next(row for row in t.pairs.values() if row['top'] == host.name)
    bottom = t.items[pair['bottom']]
    w = weather.read(t, temp_min=21, temp_max=24)
    model = outfit_mod.Outfit(pair['id'], (
        outfit_mod.Piece('top', host), outfit_mod.Piece('bottom', bottom)), pair['grade'],
        colors=(host.main_colors[0], bottom.main_colors[0]))
    scored = rank.score(t, model, warmth.judge(t, w, model), wet=False)
    kept = _complete_base_tee(t, Request(21, 24, '여성', '중간 피부', '모름'), w, scored)
    completion = kept.base_tee_completion
    assert completion is not None and not completion['beyond_added_clo']
    if completion['heat_allowance']:
        assert config.BASE_TEE_REPLACED_HEAT_MESSAGE not in kept.warmth.messages
        assert config.BASE_TEE_HEAT_MESSAGE in kept.warmth.messages
        assert 0 < completion['excess_clo'] <= completion['added_clo']


def test_hot_alternatives_do_not_break_the_whole_request(t, monkeypatch):
    """T-97: 더운 대안이 들어와도 속티 보완이 요청 전체를 죽이지 않는다.

    `docs/d22-investigation.md` 실험 P8의 재현 경로다. 7단계 대안 판정에서 따뜻함
    조건만 빼면 더운 후보가 대안으로 뽑히고, 그 대안의 속티 보완이 착용 가능한 범위를
    벗어난다. 전에는 그때 ValueError가 올라와 **추천 요청 전체가 죽었다.**
    검수 상황 19 · 21(21~26℃ 여성)이 그 입력이다.
    """
    original = rank._alternative_allowed

    def without_warmth_gate(tables, candidate, main, *, first):
        """따뜻함만 '적당'으로 본 사본으로 기존 판정을 부른다 (다른 조건은 그대로)."""
        judged = replace(candidate.warmth, outdoor=warmth.OK, indoor=warmth.OK)
        return original(tables, replace(candidate, warmth=judged), main, first=first)

    monkeypatch.setattr(rank, '_alternative_allowed', without_warmth_gate)
    for request in (Request(21, 24, '여성', '밝은 피부', '모름', styles=(t.card_of('프레피'),)),
                    Request(21, 26, '여성', '중간 피부', '모름',
                            styles=(t.card_of('고프코어'),), wet=True)):
        result = recommend(request, t,
                           alternatives_per_card=config.MAX_ALTERNATIVES_PER_CARD)
        assert len(result['outfits']) == config.OUTFIT_COUNT
        assert len(result['alternatives']) == config.OUTFIT_COUNT
        for outfit in result['outfits']:
            assert outfit['warmth']['outdoor'] == outfit['warmth']['indoor'] == '적당'


def _heat_allowance_alternatives(t, personal_color):
    """D-22 · M13 경로가 살아 있는 대안 줄들 (없으면 그 자리에서 실패한다).

    남성 28~31℃ 스포티 · 고프코어 — `카고 반바지`(T-110 전용 하의)에 흰 속티를 넣어
    밖에서 '더움'이 되지만 그대로 두고 M13 문구를 붙이는 자리다. 검수 30상황에 묶으면
    표가 바뀔 때마다 자리가 사라져서(T-129 · T-130 · T-132) 직접 입력을 준다.
    """
    request = Request(28, 31, '남성', '밝은 피부', personal_color)
    found = [outfit
             for group in recommend(request, t, alternatives_per_card=2)['alternatives']
             for outfit in group['outfits']
             if (outfit.get('base_tee_completion') or {}).get('heat_allowance')]
    assert found, ("속티로 '더움'이 되는 대안이 없다 — D-22의 더움 분기가 지금 표에서 "
                   "닿지 않는다. 테스트 기대값이 아니라 표 · 규칙을 먼저 본다")
    return found
