"""data/build 읽기와 색인 (engine/load.py)."""

import pytest

from engine import config, load


@pytest.fixture(scope="module")
def t():
    return load.load()


def test_items_merged(t):
    # T-96: 아이템을 더해도 원본 변환 데이터의 모든 ID·이름을 색인한다.
    source = load._read('01_items')['items']
    assert set(t.items) == {i['name'] for i in source.values()}
    assert set(t.items_by_id) == set(source)
    mm = t.items["맨투맨"]
    assert mm.id == "I27"
    assert mm.slot == "상의" and mm.slot_code == "top"
    assert (mm.temp_min, mm.temp_max, mm.clo) == (-15, 19, 0.3)   # 01 v1.5
    assert mm.basic is True
    assert mm.styles == ("캐주얼", "스트릿", "스포티")   # T-75: 스포티 카드 상의가 모자랐다
    # 히트텍은 스타일이 없다 (코디에 안 넣는다)
    assert t.items["히트텍 · 발열 내의"].styles == ()
    assert t.items["히트텍 · 발열 내의"].slot_code == "underwear"


def test_hood_type_is_loaded_from_source(t):
    """T-98: 분류한 후드와 미분류를 원본 값 그대로 색인한다."""
    for row in load._read('01_items')['items'].values():
        assert t.items[row['name']].hood_type == row.get('hood_type')


def test_default_card_candidates_are_loaded_from_groups(t):
    """T-89: 새 우선순위도 스타일 묶음 데이터에서 색인한다."""
    raw = load._read('02_style_groups')['default_card_candidates']
    assert t.default_card_candidates == {sex: tuple(cards) for sex, cards in raw.items()}
    for sex, cards in t.default_card_candidates.items():
        assert set(cards) <= set(t.cards_for_sex(sex))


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


def test_split_shoes_inherit_source_parent_without_new_supply(t):
    """T-101: 묶음 분리는 원형 날씨/색/성별을 승계하고 선택 후 전용으로 남는다."""
    parents = ('플랫 · 메리제인', '펌프스 · 뮬')
    children = [i for i in t.items.values() if i.shoe_parent in parents]
    assert children
    for item in children:
        parent = t.items[item.shoe_parent]
        assert item.post_shoe_only and item.bundle == parent.name
        for field in ('temp_min', 'temp_max', 'clo', 'sex', 'styles', 'main_colors',
                      'sub_colors', 'basic', 'drop_when_wet'):
            assert getattr(item, field) == getattr(parent, field)
        assert t.shoes[item.name]['fit'] == t.shoes[parent.name]['fit']
        assert item.display_label and item.shoe_form

def test_source_display_preserves_internal_identity_and_search(t):
    """T-100: 표시는 별도이며 원본 키·검색어·성별·묶음은 바꾸지 않는다."""
    from dataclasses import replace

    for key,row in load._read('01_items')['items'].items():
        item = t.items_by_id[key]
        assert item.display_label == row.get('display_label')
        assert item.name == row['name']
        assert item.display_name == (row.get('display_label') or
                                     config.DISPLAY_NAME.get(item.name, item.name))
        if row.get('display_label'):
            assert item.search_text('검정') == '블랙 ' + row['search']
    # 표시와 검색이 다른 원본 사례를 써서 성별 수식어가 검색에서 사라지지 않게 한다.
    item = t.items_by_id['I92']
    row = load._read('01_items')['items'][item.id]
    assert item.display_name != item.search
    assert item.sex == row['sex'] and item.shoe_parent == row['shoe_parent']
    assert replace(item, display_label=None).display_name == item.name
    # 기존 표시 예외도 명시적인 표의 검색어를 덮어쓰지 않아야 한다.
    legacy = next(i for i in t.items.values() if i.name in config.DISPLAY_NAME
                  and i.display_label)
    changed = replace(legacy, search=item.search)
    assert changed.search_text('검정') == '블랙 ' + item.search


def test_missing_display_column_keeps_legacy_loader_behavior(monkeypatch, t):
    """T-100: 이전 JSON에는 표시 필드가 없어도 기존 이름/표시 예외로 읽힌다."""
    original = load._read

    def legacy_read(name):
        """이전 01 JSON처럼 표시 필드만 없는 입력을 돌려준다."""
        value = original(name)
        if name == '01_items':
            value['items'] = {k: {f:v for f,v in i.items() if f != 'display_label'}
                              for k,i in value['items'].items()}
        return value

    monkeypatch.setattr(load, '_read', legacy_read)
    old = load.load.__wrapped__()
    assert set(old.items) == set(t.items)
    for item in old.items.values():
        assert item.display_label is None
        assert item.display_name == config.DISPLAY_NAME.get(item.name, item.name)
        assert item.search_text('검정') == '블랙 ' + config.DISPLAY_NAME.get(item.name, item.search)


def test_cool_queries_and_display_come_from_item_table(t):
    """T-88: 여름 데님·냉감 운동복을 린넨으로 검색하지 않고 원본 소재 이름을 표시한다."""
    from dataclasses import replace

    for item in t.items.values():
        if not item.has_cool:
            assert not item.cool_search and not item.cool_label
            continue
        assert item.cool_search and item.cool_label
        assert item.search_text('검정', cool=True) == ' '.join([
            config.SEARCH_COLOR_NAME.get('검정', '검정'), item.cool_search])
        assert item.display_for(cool=True) == f'{item.display_name} ({item.cool_label})'
        assert item.display_for() == item.display_name
    item = t.items['데님 팬츠']
    assert item.cool_search != config.COOL_SEARCH_PREFIX + ' ' + item.search
    legacy = replace(item, cool_search=None, cool_label=None)
    assert legacy.search_text('네이비', cool=True) == '네이비 ' + config.COOL_SEARCH_PREFIX + ' ' + item.search
    assert config.COOL_DISPLAY_LABEL in legacy.display_for(cool=True)


def test_bands_and_params(t):
    assert len(t.bands) == 11
    assert t.band_for(3)["label"] == "0~4℃"
    assert t.band_for(-30)["label"] == "-12℃ 이하"
    assert t.band_for(40)["label"] == "35℃ 이상"
    # T-111: 로더는 추운 쪽 폭을 고정하지 않고 변환된 표의 설정값 전체를 읽는다.
    assert t.params == {key: row['value'] for key, row in load._read('01_params')['params'].items()}
    assert t.very_cold_gap_clo == 0.2
    # T-97: M13 추가 후에도 안내 ID와 문구를 원본 변환 데이터 그대로 읽는다.
    assert t.messages == {row['code']: row for row in load._read('01_messages')['messages']}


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
                  "T-01", "T-05", "T-07", "T-08", "T-09", "T-10", "T-13", "T-14",
                  "T-42", "T-55", "T-56", "T-57", "T-112", "T-113", "T-114", "T-115",
                  "T-116", "T-117", "T-118", "T-119", "T-120", "T-121", "T-122"):
        assert f"| {ident} |" in text or f"| `{ident}` |" in text, ident
    assert "베이지" in text  # T-07
    assert len(config.SHOE_BASE_COLORS) == 12


def test_musinsa_color_map_search_text(t):
    """T-113: 화면 색명은 원본 유지, 무신사 검색어에는 MUSINSA_COLOR_MAP 표준 색을 쓴다."""
    # 뒤에 붙는 이름은 01 '검색어' 칸이 원본이다 (T-124로 바뀔 수 있다)
    for name, color, musinsa in (("라운드넥 니트", "오트밀", "아이보리"),
                                 ("슬랙스", "다크그레이", "그레이"),
                                 ("볼캡", "버건디", "레드")):
        item = t.items[name]
        assert item.search_text(color) == f"{musinsa} {item.search}"
    # 데님의 연청 · 중청 · 진청은 기존 검색어 유지, 흑청만 블랙으로 매핑
    assert t.items["데님 팬츠"].search_text("연청") == "연청 데님 팬츠"
    assert t.items["기모 데님 팬츠"].search_text("진청") == "진청 기모 데님 팬츠"
    assert t.items["데님 팬츠"].search_text("흑청") == "블랙 데님 팬츠"


def test_context_pair_grade_lookup(t):
    """T-113: 03_color_pairs.json의 성별×계절 문맥 판정이 Tables.pair_grade에 연결된다."""
    assert len(t.color_grade_by_context) == 6
    assert t.pair_grade("흰색", "라이트그레이", sex="남성", season="겨울") == "보류"
    assert t.pair_grade("흰색", "라이트그레이", sex="여성", season="겨울") == "도전"
    assert t.pair_grade("흰색", "하늘", sex="여성", season="여름") == "추천"
    assert t.pair_grade("브라운", "올리브", sex="남성", season="봄·가을") == "추천"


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


def test_t93_82_items_ssot_consistency(t):
    """T-120 · T-121 · T-122: 01 아이템 전체가 01_items.json SSOT + ITEM_COLOR_OVERRIDES(자식 신발 상속 포함)와 일치함을 검증한다."""
    import json
    from pathlib import Path
    from engine import color

    raw_items = json.loads(Path("data/build/01_items.json").read_text(encoding="utf-8"))["items"]
    # 아이템 수는 표에서 읽는다 (세분화로 늘어난다 — T-124)
    assert len(raw_items) == len(t.items)

    for item in t.items.values():
        ovr = color._merged_item_overrides(item)
        exclude = set(ovr.get("exclude_base", ())) | set(config.ACCENT_COLORS)
        demote = set(ovr.get("demote_base", ()))
        combined_base = list(dict.fromkeys(list(item.main_colors) + list(ovr.get("extra_base", ()))))
        expected_base = [c for c in combined_base if c not in exclude]
        if demote:
            expected_base = (
                [c for c in expected_base if c not in demote]
                + [c for c in expected_base if c in demote]
            )
        assert color.item_base_colors(item) == tuple(dict.fromkeys(expected_base)), item.name

        combined = list(dict.fromkeys(list(item.main_colors) + list(item.sub_colors)))
        exc_acc = set(ovr.get("exclude_accent", ())) | (config.SHOE_EXCLUDED_COLORS if item.slot == "신발" else set())
        expected_acc = [c for c in combined if c in config.ACCENT_COLORS and c not in exc_acc]
        prefer = list(ovr.get("prefer_accent", ()))
        if prefer:
            expected_acc = [c for c in prefer if c in expected_acc] + [c for c in expected_acc if c not in prefer]
        assert color.item_accent_colors(item) == tuple(expected_acc), item.name

    # T-122: #189 세분화 자식 신발 14종이 원형 extra_base 상속 및 세룰리안블루 전 신발 제외 확인
    for leather_child in ("클래식 로우 스니커즈", "독일군 스니커즈", "로우 프로파일 스니커즈"):
        child_base = color.item_base_colors(t.items[leather_child])
        assert "그레이" in child_base and "라이트그레이" in child_base
    for boot_child in ("첼시 부츠", "워커 부츠", "여성 앵클 부츠"):
        child_base = color.item_base_colors(t.items[boot_child])
        for c in ("차콜", "아이보리", "크림"):
            assert c in child_base
    for shoe_item in t.items.values():
        if shoe_item.slot == "신발":
            assert "세룰리안블루" not in color.item_accent_colors(shoe_item)
            assert "세룰리안블루" not in color.item_tone_colors(shoe_item)

    # 핵심 SSOT 불변 조건 확인
    assert color.item_accent_colors(t.items["트렌치코트"]) == ()
    assert "네이비" in color.item_base_colors(t.items["트렌치코트"])
    for no_acc_shoe in ("롱부츠", "부츠", "샌들 · 슬라이드", "플랫 · 메리제인", "러닝화"):
        assert color.item_accent_colors(t.items[no_acc_shoe]) == (), no_acc_shoe
    assert color.item_accent_colors(t.items["로퍼"]) == ("버건디",)
    assert color.item_accent_colors(t.items["더비 · 구두"]) == ("버건디",)
    assert "흰색" not in color.item_base_colors(t.items["스타킹 · 타이츠"])
    assert "흰색" not in color.item_base_colors(t.items["기모 스타킹 · 타이츠"])
    # T-121 불변 조건: 숏패딩 밝은 뉴트럴 복원, 목도리 4색 제외 + 버건디/검정/차콜 유지, 캔버스 세룰리안블루 제외
    short_pad_base = color.item_base_colors(t.items["숏패딩"])
    for bright_neutral in ("베이지", "아이보리", "라이트그레이"):
        assert bright_neutral in short_pad_base
    scarf_acc = color.item_accent_colors(t.items["목도리"])
    scarf_tone = color.item_tone_colors(t.items["목도리"])
    for blocked in ("하늘", "로즈핑크", "라벤더", "머스타드"):
        assert blocked not in scarf_acc
        assert blocked not in scarf_tone
    assert "버건디" in scarf_acc
    assert "검정" in scarf_tone and "차콜" in scarf_tone
    assert "세룰리안블루" not in color.item_accent_colors(t.items["캔버스 스니커즈"])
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


def test_post_shoe_fields_and_parent_exclusions_are_loaded(t):
    """T-99: 원형 이름/묶음의 금지와 하의 제한을 새 신발이 우회하지 않는다."""
    source = load._read('01_items')['items']
    for row in source.values():
        item = t.items[row['name']]
        assert item.post_shoe_only == row['post_shoe_only']
        assert item.shoe_parent == row['shoe_parent']
        if not item.post_shoe_only:
            continue
        parent = t.items[item.shoe_parent]
        assert set(t.bundle_names(parent.name)) <= set(t.bundle_names(item.name))
        for other in t.items:
            if t.excluded_together([parent.name, other]) == 'X':
                assert t.excluded_together([item.name, other]) == 'X'
    assert t.shoe_refinements == tuple(load._read('02_shoe_refinements')['rows'])


def test_final_shoe_candidates_and_preferences_load_in_source_order(t, monkeypatch, tmp_path):
    """T-108: 후보/선호 순서는 표 그대로이며 없는 이전 자료는 빈 후보로 처리한다."""
    import shutil

    raw = load._read('02_shoe_choices')
    assert t.shoe_choices == tuple(raw['candidates'])
    assert t.shoe_preferences == tuple(raw['preferences'])
    for path in load.BUILD.glob('*.json'):
        if path.stem != '02_shoe_choices':
            shutil.copy2(path, tmp_path / path.name)
    monkeypatch.setattr(load, 'BUILD', tmp_path)
    legacy = load.load.__wrapped__()
    assert legacy.shoe_choices == legacy.shoe_preferences == ()
    assert legacy.items == t.items


def test_alternative_card_loads_from_source_and_defaults_for_legacy(t, monkeypatch):
    """T-105: 전용 카드는 표 그대로 색인하고 이전 JSON은 일반 속성 기본값을 쓴다."""
    import json
    from pathlib import Path

    raw = json.loads((Path(__file__).resolve().parents[1] / 'data/build/01_items.json').read_text())['items']
    assert {i.id: i.alternative_card for i in t.items.values()} == {
        key: row['alternative_card'] for key, row in raw.items()}
    original = load._read

    def legacy_read(name):
        """전용 카드 열만 없던 이전 JSON을 재현한다."""
        value = original(name)
        if name == '01_items':
            value['items'] = {key: {k: v for k, v in row.items() if k != 'alternative_card'}
                              for key, row in value['items'].items()}
        return value

    monkeypatch.setattr(load, '_read', legacy_read)
    legacy = load.load.__wrapped__()
    assert all(i.alternative_card is None for i in legacy.items.values())


def test_main_outer_card_reads_source_and_legacy_defaults(t,monkeypatch):
    """T-107: 대표 보강은 원본 연결을 읽고 이전 JSON에서는 비활성이다."""
    raw=load._read('01_items')['items']
    assert {i.id:i.main_outer_card for i in t.items.values()}=={k:r['main_outer_card'] for k,r in raw.items()}
    original=load._read
    def legacy_read(name):
        """새 연결 열이 없는 이전 자료를 반환한다."""
        value=original(name)
        if name=='01_items':value['items']={k:{f:v for f,v in r.items() if f!='main_outer_card'} for k,r in value['items'].items()}
        return value
    monkeypatch.setattr(load,'_read',legacy_read)
    assert all(i.main_outer_card is None for i in load.load.__wrapped__().items.values())


def test_summer_top_connections_load_source_and_legacy_defaults(t, monkeypatch):
    """T-109: 카드·기온 하한·칸 목록은 표를 따르고 이전 자료에서는 비활성이다."""
    from engine import config

    raw = load._read('01_items')['items']
    for item in t.items.values():
        row = raw[item.id]
        assert item.main_top_card == row['main_top_card']
        assert item.main_top_min_temp == row['main_top_min_temp']
        assert item.alternative_diversity_slots == tuple(config.SLOT_CODE[s] for s in row['alternative_diversity_slots'])
    original = load._read

    def legacy_read(name):
        """T-109 열이 없는 기존 JSON을 재현한다."""
        value = original(name)
        if name == '01_items':
            fields = {'main_top_card', 'main_top_min_temp', 'alternative_diversity_slots'}
            value['items'] = {key: {k: v for k, v in row.items() if k not in fields}
                              for key, row in value['items'].items()}
        return value

    monkeypatch.setattr(load, '_read', legacy_read)
    assert all(i.main_top_card is None and i.main_top_min_temp is None
               and not i.alternative_diversity_slots for i in load.load.__wrapped__().items.values())


def test_split_parent_resolves_to_family_name(t):
    """T-128: 01 '세분화 원형'(원형 아이템 ID)이 가문 키(= 원형 이름)로 풀린다.

    가문은 **표가 원본**이다 — 어느 옷이 어느 가문인지 코드에 적지 않는다.
    """
    by_id = {i.id: i for i in t.items.values()}
    kids = [i for i in t.items.values() if i.split_parent]
    assert kids, "01 '세분화 원형'이 비어 있다 — T-128이 할 일이 없다"
    for kid in kids:
        proto = by_id[kid.split_parent]
        assert not proto.split_parent          # 원형이 또 세분화면 가문이 겹친다
        assert kid.family == proto.name
        assert t.items[proto.name].family == proto.name
    # 가문이 없는 옷은 7단계에서 늘 0점이라 순서가 그대로다
    assert all(i.family is None for i in t.items.values()
               if not i.split_parent and i.name not in {k.family for k in kids})


def test_split_parent_missing_column_keeps_no_family(monkeypatch, t):
    """T-128: 열이 없는 이전 자료는 가문이 없다 (동점 순서가 T-128 전과 같다)."""
    original = load._read

    def legacy_read(name):
        value = original(name)
        if name == '01_items':
            value['items'] = {key: {k: v for k, v in row.items() if k != 'split_parent'}
                              for key, row in value['items'].items()}
        return value

    monkeypatch.setattr(load, '_read', legacy_read)
    items = load.load.__wrapped__().items.values()
    assert all(i.split_parent is None and i.family is None for i in items)
