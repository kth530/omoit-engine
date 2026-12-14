"""data/build 읽기와 색인 (engine/load.py)."""

import pytest

from engine import config, load


@pytest.fixture(scope="module")
def t():
    return load.load()


def test_items_merged(t):
    assert len(t.items) == 77
    assert len(t.items_by_id) == 77
    mm = t.items["맨투맨"]
    assert mm.id == "I27"
    assert mm.slot == "상의" and mm.slot_code == "top"
    assert (mm.temp_min, mm.temp_max, mm.clo) == (-15, 19, 0.3)   # 01 v1.5
    assert mm.basic is True
    assert mm.styles == ("캐주얼", "미니멀", "스트릿", "스포티")  # 02에서 합쳐짐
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
    assert set(t.messages) == {f"M{i}" for i in range(1, 10)}   # M9 = 한파 롱패딩 안내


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
    assert t.excluded_together(["반바지", "부츠"]) is None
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
