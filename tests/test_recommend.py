"""전체를 잇는 recommend() — engine-design 2장의 출력 모양과 전 구간 동작."""

import pytest

from engine import config, load
from engine.recommend import Request, recommend

BANDS = [(-15, -10), (-5, 2), (2, 6), (6, 10), (10, 13), (14, 18),
         (18, 21), (21, 24), (24, 28), (29, 33), (36, 39)]


@pytest.fixture(scope="module")
def t():
    return load.load()


@pytest.fixture(scope="module")
def result(t):
    return recommend(Request(temp_min=8, temp_max=17, sex="여성",
                             skin="중간 피부", styles=("캐주얼",)), t)


def test_output_shape(result):
    assert result["algo_version"] == config.ALGO_VERSION
    assert set(result["input"]) == {"temp_min", "temp_max", "precip", "sex", "skin",
                                    "personal_color", "styles", "wear_hat",
                                    "wear_scarf"}
    assert set(result["weather"]) == {"band", "target_clo", "indoor_clo_max", "outer_need"}
    assert len(result["outfits"]) == config.OUTFIT_COUNT
    first = result["outfits"][0]
    assert set(first) == {"rank", "style", "style_hits", "pair_id", "items", "warmth",
                          "messages", "message_texts", "reasons", "rank_key"}
    assert [o["rank"] for o in result["outfits"]] == [1, 2, 3]
    # T-59: 자리마다 스타일 하나 — 셋이 서로 다르다
    assert len(result["slot_styles"]) == config.OUTFIT_COUNT
    assert len(set(result["slot_styles"])) == len(result["slot_styles"])
    assert [o["style"] for o in result["outfits"]] == result["slot_styles"]


def test_every_item_has_color_and_search(result):
    for outfit in result["outfits"]:
        assert outfit["items"]
        for item in outfit["items"]:
            assert item["color"], item
            assert item["search"], item
            # 검색어는 색 이름을 바꿔 쓸 수 있다 (T-58 ⑬)
            head = config.SEARCH_COLOR_NAME.get(item["color"], item["color"])
            assert item["search"].startswith(head)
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


def test_all_bands_produce_outfits(t):
    """기온 구간 11개 × 성별 2 모두에서 코디가 나온다."""
    for temp_min, temp_max in BANDS:
        for sex in ("남성", "여성"):
            got = recommend(Request(temp_min=temp_min, temp_max=temp_max, sex=sex,
                                    skin="중간 피부"), t)
            assert got["outfits"], (temp_min, sex)
            for outfit in got["outfits"]:
                # 상의 + 하의 또는 원피스가 있어야 한 벌이다
                slots = {i["slot"] for i in outfit["items"]}
                assert ("top" in slots and "bottom" in slots) or "dress" in slots


def test_outer_required_bands_always_have_outer(t):
    for temp_min, temp_max in [(-15, -10), (-5, 2), (2, 6), (6, 10), (10, 13)]:
        got = recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="여성",
                                skin="중간 피부"), t)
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


def test_personal_color_changes_colors(t):
    base = dict(temp_min=16, temp_max=20, sex="여성", skin="중간 피부")
    spring = recommend(Request(**base, personal_color="봄웜"), t)
    winter = recommend(Request(**base, personal_color="겨울쿨"), t)
    pick = lambda r: [[i["color"] for i in o["items"]] for o in r["outfits"]]
    assert pick(spring) != pick(winter)
    # P3: 얼굴 가까운 칸에 '피하기' 색을 안 쓴다.
    # 단 그 아이템의 주력 색이 전부 '피하기'면 쓸 수밖에 없다 (아이템을 지우지는 않는다).
    for outfit in spring["outfits"]:
        for item in outfit["items"]:
            if item["slot"] not in ("top", "dress"):
                continue
            usable = [c for c in t.items[item["item"]].main_colors
                      if t.pc_season[c]["봄웜"] != "피하기"]
            if usable:
                assert t.pc_season[item["color"]]["봄웜"] != "피하기", item


def test_cold_wave_reaches_target_without_longpadding(t):
    """한파에도 롱패딩 없이 '적당'한 코디가 나온다 (속 아우터가 겉 아우터 기온을 따름)."""
    got = recommend(Request(temp_min=-15, temp_max=-10, sex="여성",
                            skin="중간 피부"), t)
    assert any(o["warmth"]["outdoor"] == "적당" for o in got["outfits"])
    assert all(i["item"] != "롱패딩" for o in got["outfits"] for i in o["items"])
    # 한파 안내는 따뜻함과 무관하게 그대로 붙는다 (추위를 많이 타는 사람용)
    assert t.messages["M9"]["text"] in got["message_texts"]


def test_heattech_message_not_item(t):
    got = recommend(Request(temp_min=-15, temp_max=-10, sex="여성", skin="중간 피부"), t)
    assert got["outfits"]
    for outfit in got["outfits"]:
        assert all(not i["item"].startswith("히트텍") for i in outfit["items"])
    assert "M10" in got["messages"]           # 경계 밖 한파 (M8 대신 — T-67)


def test_message_texts_resolve(t):
    """문구는 모두 01 '안내 메시지' 표에서 읽는다 (M9도 — 옷 · 날씨표 v1.3)."""
    got = recommend(Request(temp_min=-15, temp_max=-10, sex="여성", skin="중간 피부"), t)
    for outfit in got["outfits"]:
        assert len(outfit["message_texts"]) == len(outfit["messages"])
        assert all(text for text in outfit["message_texts"])
    assert "M9" in got["messages"]
    assert t.messages["M9"]["text"] in got["message_texts"]


def test_survival_outer_is_not_recommended(t):
    """T-27: 롱패딩은 코디에 안 들어가고, 한파엔 안내로만 알린다."""
    for temp_min, temp_max in BANDS:
        got = recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="여성",
                                skin="중간 피부"), t)
        for outfit in got["outfits"]:
            assert all(i["item"] != "롱패딩" for i in outfit["items"]), temp_min

    wave = recommend(Request(temp_min=-15, temp_max=-10, sex="여성",
                             skin="중간 피부"), t)
    assert "M9" in wave["messages"]
    assert t.messages["M9"]["text"] in wave["message_texts"]
    mild = recommend(Request(temp_min=2, temp_max=6, sex="여성", skin="중간 피부"), t)
    assert "M9" not in mild["messages"]
    assert t.messages["M9"]["text"] not in mild["message_texts"]


def test_outers_differ_across_three(t):
    """T-26: 아우터가 있는 상황에서는 세 벌의 아우터가 되도록 서로 다르다."""
    same = 0
    with_outer = 0
    for temp_min, temp_max in BANDS:
        got = recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="여성",
                                skin="중간 피부"), t)
        outers = [tuple(i["item"] for i in o["items"] if i["slot"] == "outer")
                  for o in got["outfits"]]
        if not any(outers):
            continue
        with_outer += 1
        if len(set(outers)) == 1:
            same += 1
    assert with_outer >= 6
    assert same <= 2, f"아우터가 전부 같은 구간이 {same}개"


def test_hot_outfits_get_a_message(t):
    """'조금 더움'으로 통과한 코디에는 M3 안내가 붙는다.

    T-31 뒤로는 '더움'이 드물어서(두 겹을 덜 만든다) 건수는 단정하지 않는다.
    """
    for temp_min, temp_max in BANDS:
        for sex in ("여성", "남성"):
            got = recommend(Request(temp_min=temp_min, temp_max=temp_max, sex=sex,
                                    skin="중간 피부"), t)
            for outfit in got["outfits"]:
                if outfit["warmth"]["outdoor"] == "더움":
                    assert "M3" in outfit["messages"], outfit["pair_id"]
                if outfit["warmth"]["indoor"] == "더움":
                    assert "M4" in outfit["messages"], outfit["pair_id"]


def test_one_hat_at_most(t):
    for temp_min, temp_max in BANDS:
        got = recommend(Request(temp_min=temp_min, temp_max=temp_max, sex="남성",
                                skin="중간 피부"), t)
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
