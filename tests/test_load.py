"""data/build 읽기와 색인 (engine/load.py)."""

import pytest

from engine import config, load


@pytest.fixture(scope="module")
def t():
    return load.load()


def test_items_merged(t):
    # T-74: 큐롯 · 치마바지(I81) · 겨울 바람막이(I82)를 더해 82개 (12/12 회의)
    assert len(t.items) == 82
    assert len(t.items_by_id) == 82
    mm = t.items["맨투맨"]
    assert mm.id == "I27"
    assert mm.slot == "상의" and mm.slot_code == "top"
    assert (mm.temp_min, mm.temp_max, mm.clo) == (-15, 19, 0.3)   # 01 v1.5
    assert mm.basic is True
    assert mm.styles == ("캐주얼", "스트릿", "스포티")   # T-75: 스포티 카드 상의가 모자랐다
    # 히트텍은 스타일이 없다 (코디에 안 넣는다)
    assert t.items["히트텍 · 발열 내의"].styles == ()
    assert t.items["히트텍 · 발열 내의"].slot_code == "underwear"


def test_display_name_and_search(t):
    # T-08: 내부 키는 엑셀 이름, 표시는 다른 이름
    stocking = t.items["스타킹 · 타이츠"]
    assert stocking.name == "스타킹 · 타이츠"
    assert stocking.display_name == "스타킹"
    # T-58 ⑬: 검색할 때만 색 이름을 바꾼다 (표의 이름은 그대로 '검정')
    assert stocking.search_text("검정") == "블랙 스타킹"
    assert stocking.search_text("네이비") == "네이비 스타킹"   # 사전에 없으면 그대로
    # T-10: 린넨 · 쿨은 앞에 '린넨'
    shirt = t.items["셔츠"]
    assert shirt.has_cool is True
    assert shirt.search_text("흰색") == "흰색 셔츠"
    assert shirt.search_text("흰색", cool=True) == "흰색 린넨 셔츠"
    # 기모는 별도 아이템이라 자기 검색어를 쓴다
    assert t.items["기모 맨투맨"].search_text("검정") == "블랙 기모 맨투맨"


def test_bands_and_params(t):
    assert len(t.bands) == 11
    assert t.band_for(3)["label"] == "0~4℃"
    assert t.band_for(-30)["label"] == "-12℃ 이하"
    assert t.band_for(40)["label"] == "35℃ 이상"
    assert t.params["tier2_colder"] == 2
    assert t.very_cold_gap_clo == 0.2
    # M10 · M11 = 경계 기온 밖 · M12 = 일교차 (D-19 · T-67)
    assert set(t.messages) == {f"M{i}" for i in range(1, 13)}


def test_style_ok_uses_any_ok(t):
    # D-03: 하나라도 OK로 이어지면 OK
    assert t.style_ok(["캐주얼"], ["캐주얼"]) == "OK"
    assert t.style_ok(["스트릿"], ["댄디"]) == "X"
    assert t.style_ok(["스트릿", "캐주얼"], ["댄디"]) == "OK"
    assert t.style_ok(["미니멀"], ["스트릿"]) == "주의"
    # '—'(남성 × 여성)는 판정이 아니다 → 볼 게 없으면 None
    assert t.style_ok(["댄디"], ["걸리시"]) is None


def test_styles_for_sex(t):
    # D-03: 남성 사용자는 여성 스타일을 빼고 따진다
    styles = ("캐주얼", "걸리시", "댄디")
    assert t.styles_for_sex(styles, "남성") == ("캐주얼", "댄디")
    assert t.styles_for_sex(styles, "여성") == ("캐주얼", "걸리시")
    assert t.styles_for_sex(styles, "공용") == styles


def test_exclusions_ignore_d09(t):
    assert t.excluded_together(["블레이저", "롱패딩"]) == "X"
    assert t.excluded_together(["슬랙스", "롱패딩"]) == "주의"
    # D-09: 반바지 + 부츠는 쓰지 않는다
    assert t.excluded_together(["트레이닝 반바지", "부츠"]) is None   # D-09 (묶음으로도)
    assert t.excluded_together(["맨투맨", "데님 팬츠"]) is None


def test_color_grade_and_direction(t):
    assert t.pair_grade("네이비", "연청") == "추천"
    assert t.pair_grade("카키", "하늘") == "금지"
    assert t.pair_grade("검정", "검정") is None  # 대각선은 판정 없음 (R7이 따로)
    # 방향 조건: 버건디는 늘 상의 쪽
    assert t.color_direction[frozenset({"차콜", "버건디"})] == {"top": "버건디", "bottom": "차콜"}
    # T-14
    assert t.color_direction[frozenset({"흰색", "버건디"})] == {"top": "버건디", "bottom": "흰색"}
    assert t.color_direction[frozenset({"흰색", "브라운"})] is None
    # T-12: 진하기 · 레이어드 · 아이템 조건은 안 읽는다
    assert frozenset({"라이트그레이", "그레이"}) not in t.color_direction


def test_layering_only_evidenced(t):
    assert len(t.layering_ok) == 7  # '근거 충분' 7줄만
    assert frozenset({"네이비", "하늘"}) in t.layering_ok
    assert frozenset({"검정", "흰색"}) not in t.layering_ok  # '스냅만'


def test_personal_color(t):
    assert t.pc_season["하늘"]["여름쿨"] == "추천"
    assert t.pc_season["베이지"]["겨울쿨"] == "피하기"
    assert t.pc_skin["하늘"]["어두운 피부"] == "피하기"
    assert set(t.pc_rules) == {f"P{i}" for i in range(1, 7)}


def test_tables_cached(t):
    assert load.load() is t  # 같은 입력이면 같은 결과 (AGENTS 7번)


def test_config_decision_ids_documented():
    """config의 결정 값이 DECISIONS.md에 적힌 것과 맞나 (사람이 읽는 쪽과 어긋나지 않게)."""
    from pathlib import Path
    text = Path("docs/DECISIONS.md").read_text(encoding="utf-8")
    for ident in ("D-08", "D-09", "D-10", "D-11", "D-16", "D-17",
                  "T-01", "T-05", "T-07", "T-08", "T-09", "T-10", "T-13", "T-14"):
        assert f"| {ident} |" in text, ident
    assert "베이지" in text  # T-07
    assert len(config.SHOE_BASE_COLORS) == 8


def test_style_groups_map_13_to_7(t):
    """T-66: 02 '스타일 묶음'이 스타일 13개를 카드 7개로 묶는다.

    아이템에 붙은 스타일은 13개 그대로다 — 아이템끼리의 궁합은 '스타일 궁합'
    13 × 13으로 본다 (D-02 · D-03). 묶음은 **카드**에만 쓴다.
    """
    assert len(t.card_styles) == 6                      # 12/11: 아메카지를 캐주얼로
    assert len(t.styles) == 13
    assert set(t.group_of) == set(t.styles)             # 13개 모두 묶음이 있다
    assert set(t.group_of.values()) == set(t.card_styles)
    assert t.card_of("미니멀") == t.card_of("포멀") == "깔끔"
    assert t.card_of("스포티") == t.card_of("고프코어")
    assert t.card_of("아메카지") == t.card_of("캐주얼")   # 12/11: 아이템 15/15가 캐주얼이다
    # 성별 전용 묶음 (D-03)
    assert "러블리" not in t.cards_for_sex("남성")
    assert set(t.cards_for_sex("여성")) <= set(t.card_styles)
    # 7 × 7 궁합은 아이템 궁합과 같은 기준으로 채웠다 (멤버 중 가장 좋은 판정)
    for a in t.card_styles:
        for b in t.card_styles:
            got = t.card_fit(a, b)
            assert got in ("OK", "주의", "X", "—", None), (a, b, got)
    # '묶음 궁합'은 **가장 나쁜 판정**으로 채웠다 — 서로 먼 카드를 찾는 표라서 (12/11)
    assert t.card_fit("깔끔", "스트릿") == "X"      # 12/11: 카드 이름에서 레트로를 뺐다
    # 캐주얼에 아메카지가 들어와 '깔끔 ↔ 캐주얼'도 X가 됐다 (아메카지 ↔ 포멀이 X)
    assert t.card_fit("깔끔", t.card_of("캐주얼")) == "X"


def test_bundle_blocks_similar_items(t):
    """OQ-20 · T-66: 01 '묶음' 칸이 있으면 표를 **묶음 이름으로도** 찾는다.

    기모 · 비슷한 아이템은 01에서 다른 아이템이라, 원래 옷에 걸어 둔 '빼기'를
    그대로 통과했다 (후드 집업 → 기모 후드 집업 · 부츠 → 롱부츠).
    """
    assert t.items["후드 집업"].bundle == t.items["기모 후드 집업"].bundle == "후드 집업류"
    assert t.items["부츠"].bundle == t.items["롱부츠"].bundle == "부츠류"
    assert t.bundle_names("기모 슬랙스") == ("기모 슬랙스", "슬랙스류")
    assert t.bundle_names("블레이저") == ("블레이저",)       # 묶음이 없으면 이름만
    # 묶음으로 찾아도 '빼기' · X가 걸린다
    assert t.outer_top_grade("기모 후드 집업", "슬랙스") == "빼기"
    assert t.excluded_together(["기모 트레이닝 · 조거 팬츠", "롱부츠"]) == "X"
