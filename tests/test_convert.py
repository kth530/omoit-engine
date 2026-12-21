"""변환 결과가 엑셀과 맞나 (숫자는 엑셀 '안내' 시트와 검수 결과에서 가져온 값).

엑셀을 고치면 이 숫자도 함께 고친다 (AGENTS.md 9번).
"""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"


def _source_rows(filename, sheet_name, *, min_row=5, prefix=None):
    """T-96: 원본 표의 이름 있는 행을 읽어 변환 누락과 개수를 대조한다."""
    from openpyxl import load_workbook

    source = load_workbook(ROOT / 'data/source' / filename, read_only=True, data_only=True)
    rows = [row for row in source[sheet_name].iter_rows(min_row=min_row, values_only=True)
            if row[0] and (prefix is None or str(row[0]).startswith(prefix)
                           and str(row[0])[len(prefix):].isdigit())]
    source.close()
    return rows


# ----------------------------------------------------------------- 01 옷 · 날씨표

def test_material_fields_preserve_source_styles_and_legacy_input(build):
    """T-88: 새 검색어·표기 열은 기존 서식을 잇고, 열이 없는 자료도 읽힌다."""
    from openpyxl import load_workbook
    from convert.c01 import _items

    from openpyxl.utils import get_column_letter

    wb = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    ws = wb['아이템 속성']
    # 열 글자는 박아 두지 않는다 — T-125로 색 두 열이 빠지면서 뒤쪽 열이 당겨졌다
    at = {c.value: get_column_letter(c.column) for c in ws[2] if c.value}
    cool_search, cool_label = at['쿨 버전 검색어'], at['쿨 버전 표기']
    search, slot = at['검색어'], at['칸']
    assert ws.column_dimensions[cool_search].width == ws.column_dimensions[search].width
    assert ws.column_dimensions[cool_label].width == ws.column_dimensions[slot].width
    for row in range(2, ws.max_row + 1):
        assert ws[f'{cool_search}{row}']._style == ws[f'{search}{row}']._style
        assert ws[f'{cool_label}{row}']._style == ws[f'{slot}{row}']._style
    actual = _items(wb)['items']
    assert actual == build['01_items']['items']
    assert all(bool(i['cool_search']) == (i['cool_delta'] is not None) for i in actual.values())
    ws.delete_cols(next(c.column for c in ws[2] if c.value == '쿨 버전 검색어'), 2)
    assert all(i['cool_search'] is None and i['cool_label'] is None
               for i in _items(wb)['items'].values())
    wb.close()

def test_optional_separate_budget_column_is_backward_compatible(build):
    """T-86: 새 열이 없는 이전 엑셀은 일반 후보 경로로 읽는다."""
    from openpyxl import load_workbook
    from convert.c01 import _items

    source = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    actual = _items(source)['items']
    assert actual == build['01_items']['items']
    expected = {key for key, item in actual.items() if item['separate_budget']}
    assert expected
    ws = source['아이템 속성']
    column = next(cell.column for cell in ws[2] if cell.value == '별도 후보 예산')
    ws.delete_cols(column)
    legacy = _items(source)['items']
    assert not any(item['separate_budget'] for item in legacy.values())
    assert {key: {k: v for k, v in row.items() if k != 'separate_budget'}
            for key, row in actual.items()} == {
                key: {k: v for k, v in row.items() if k != 'separate_budget'}
                for key, row in legacy.items()}
    source.close()


def test_display_column_preserves_source_and_legacy_input(build):
    """T-100: 표시 열은 서식을 잇고 열이 없는 자료의 다른 값은 그대로 읽는다."""
    from copy import copy
    from openpyxl import load_workbook
    from convert.c01 import _items

    wb = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    ws = wb['아이템 속성']
    from openpyxl.utils import get_column_letter

    column = next(c.column for c in ws[2] if c.value == '표시 이름')
    search = next(get_column_letter(c.column) for c in ws[2] if c.value == '검색어')
    assert ws.column_dimensions[get_column_letter(column)].width == ws.column_dimensions[search].width
    for row in range(2, ws.max_row + 1):
        target, original = ws.cell(row, column), ws[f'{search}{row}']
        target_style, original_style = copy(target._style), copy(original._style)
        target_style.fontId = original_style.fontId = 0
        assert target_style == original_style
        # Calc는 저장할 때 글꼴 문자셋 메타를 채우고, 이 환경에서는 글꼴 이름까지 셀마다
        # 다르게 치환한다 (Linux Libertine G → OpenSymbol · LESSONS '엑셀 · 변환' ⑥).
        # 한글 표시는 두 글꼴 다 시스템 글꼴로 떨어져 같으므로, 크기 · 굵기 · 색 등
        # 나머지 시각 속성만 대조한다.
        target_font, original_font = copy(target.font), copy(original.font)
        target_font.charset = original_font.charset = None
        target_font.name = original_font.name = None
        target_font.family = original_font.family = None
        assert target_font == original_font
    actual = _items(wb)['items']
    assert actual == build['01_items']['items']
    expected = {r[0]: r[column-1] for r in ws.iter_rows(min_row=4, values_only=True)
                if r[0] in actual}
    assert {k: v['display_label'] for k,v in actual.items()} == expected
    ws.delete_cols(column)
    legacy = _items(wb)['items']
    assert all(i['display_label'] is None for i in legacy.values())
    assert {k: {f:v for f,v in i.items() if f != 'display_label'} for k,i in actual.items()} == {
        k: {f:v for f,v in i.items() if f != 'display_label'} for k,i in legacy.items()}
    wb.close()

def test_items_76(build):
    items = build["01_items"]["items"]
    expected = [row[0] for row in _source_rows('01_weather_items.xlsx', '아이템 속성', min_row=4)]
    assert set(items) == set(expected)
    assert build["01_items"]["order"] == expected
    # 이름은 엑셀 표기 그대로 ( ' · ' 까지)
    assert items["I47"]["name"] == "코튼 팬츠 · 치노"
    assert items["I76"]["slot"] == "내의"  # 히트텍은 코디에 안 넣는다


def test_item_slots(build):
    counts = Counter(v["slot"] for v in build["01_items"]["items"].values())
    expected = Counter(row[1] for row in _source_rows('01_weather_items.xlsx', '아이템 속성', min_row=4))
    assert counts == expected


def test_temp_bands_11(build):
    bands = build["01_temp_bands"]["bands"]
    assert len(bands) == 11
    assert [b["label"] for b in bands][0] == "-12℃ 이하"
    assert [b["label"] for b in bands][-1] == "35℃ 이상"
    assert [b["outer_need"] for b in bands].count("필수") == 5
    # 겨울 구간엔 실내 상한이 있고, 17℃ 이상엔 없다 (엔진은 이 값을 표에서 읽는다)
    by_label = {b["label"]: b for b in bands}
    assert by_label["0~4℃"]["indoor_clo_max"] == 1
    assert by_label["20~22℃"]["indoor_clo_max"] is None
    # 01 '안내'의 예시: 0~4℃ 목표 1.23~1.48
    assert round(by_label["0~4℃"]["target_clo_min"], 2) == 1.23
    assert round(by_label["0~4℃"]["target_clo_max"], 2) == 1.48


def test_params_from_sheet(build):
    """T-111: 추운 쪽·더운 쪽 폭은 숫자를 고정하지 않고 원본 설정과 대조한다."""
    from openpyxl import load_workbook

    params = {k: v["value"] for k, v in build["01_params"]["params"].items()}
    source = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', read_only=True, data_only=True)
    assert params["tier2_colder"] == source['기온별 후보']['C1'].value
    assert params["tier2_hotter"] == source['기온별 후보']['C2'].value
    source.close()
    assert params["target_margin_cold"] == 0.1
    assert params["target_margin_hot"] == 0.15
    assert params["fleece_extra_colder"] == 4
    assert params["cool_extra_hotter"] == 2
    assert params["fleece_show_at_or_below"] == 8
    assert params["cool_show_at_or_above"] == 28


def test_messages(build):
    messages = build["01_messages"]
    # M9 = 한파 롱패딩 안내 (T-27) · M10 ~ M12 = 경계 기온 · 일교차 (T-67)
    expected = [r[0] for r in _source_rows('01_weather_items.xlsx', '안내 메시지', min_row=4)
                if str(r[0]).startswith('M')]
    assert [m["code"] for m in messages["messages"]] == expected
    assert messages["very_cold_gap_clo"] == 0.2  # 히트텍 clo와 같은 값
    assert messages["very_cold_gap_clo"] == build["01_items"]["items"]["I76"]["clo"]


# ---------------------------------------------------------------- 02 옷 조합표

def test_default_card_order_is_source_driven_and_optional(build):
    """T-89: 성별별 기본 후보 순서를 표에서 읽고 이전 열 없는 자료도 지원한다."""
    from openpyxl import load_workbook
    from convert.c02 import _style_groups

    source = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    ws = source['스타일 묶음']
    actual = _style_groups(source)
    assert actual == build['02_style_groups']
    for sex in ('여성', '남성'):
        column = next(c.column for c in ws[4] if c.value == f'{sex} 기본 순서')
        listed = [(ws.cell(row, column).value, ws.cell(row, 1).value)
                  for row in range(5, ws.max_row + 1) if ws.cell(row, column).value]
        assert actual['default_card_candidates'][sex] == [card for _, card in sorted(listed)]
    ws.delete_cols(5, 2)
    legacy = _style_groups(source)
    assert not any(legacy['default_card_candidates'].values())
    assert {k: v for k, v in actual.items() if k != 'default_card_candidates'} == {
        k: v for k, v in legacy.items() if k != 'default_card_candidates'}
    source.close()


def test_default_card_order_rejects_duplicate_and_wrong_sex():
    """T-89: 우선순위 중복·성별 오기는 변환 시 드러낸다."""
    import pytest
    from openpyxl import load_workbook
    from convert.c02 import _style_groups

    source = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    ws = source['스타일 묶음']
    populated = [c for row in ws.iter_rows(min_row=5, min_col=5, max_col=5)
                 for c in row if c.value]
    populated[-1].value = populated[0].value
    with pytest.raises(ValueError, match='중복'):
        _style_groups(source)
    ws['E16'] = 1
    ws['F16'] = 2
    with pytest.raises(ValueError, match='성별'):
        _style_groups(source)
    source.close()

def test_style_fit_13x13(build):
    fit = build["02_style_fit"]
    assert len(fit["styles"]) == 13
    assert len(fit["matrix"]) == 13
    assert all(len(row) == 13 for row in fit["matrix"].values())
    assert fit["matrix"]["캐주얼"]["캐주얼"] == "OK"
    assert fit["matrix"]["스트릿"]["댄디"] == "X"
    # 남성 스타일 × 여성 스타일은 엑셀에서 '—' (같이 볼 일 없음) → 판정이 아니라 None
    assert fit["matrix"]["댄디"]["걸리시"] is None
    none_cells = sum(1 for a in fit["styles"] for b in fit["styles"] if fit["matrix"][a][b] is None)
    assert none_cells == 12  # 남성 2 × 여성 3 × 양방향
    # 표는 대칭
    for a in fit["styles"]:
        for b in fit["styles"]:
            assert fit["matrix"][a][b] == fit["matrix"][b][a], (a, b)
    assert Counter(s["group"] for s in fit["style_list"]) == {"공용": 8, "남성": 2, "여성": 3}


def test_item_styles_75(build):
    items = build["02_item_styles"]["items"]
    expected = {row[0] for row in _source_rows('02_outfit_combos.xlsx', '아이템 스타일', prefix='I')}
    assert set(items) == expected
    assert "I76" not in items
    assert items["I27"]["styles"] == ["캐주얼", "스트릿", "스포티"]   # T-75: 스포티 더함


def test_pairs_139(build):
    pairs = build["02_pairs"]["pairs"]
    assert len(pairs) == len(_source_rows("02_outfit_combos.xlsx", "상하의 조합", prefix="C"))  # T-105
    # 02 v1.4에서 C067 · C101을 '기본'으로 올렸다 (T-51) — 기본 25 → 27
    # T-68: 반바지 넷 — 여성 기본 · 남성 가능 (T-58 ⑥을 따랐다)
    # T-74: 큐롯 · 치마바지 14줄 (미디 · 플리츠 스커트와 같은 등급 — 기본 3 · 가능 11)
    # T-76: C076 · C079 · C138을 가능 → 기본 (4차 검수 12/12)
    # T-78: C045 · C062 · C102 · C128 · C148을 가능 → 기본 (4차 검수 12/12)
    # T-83: 등급이 바뀌어도 변환 누락을 찾도록 원본 표의 분포와 대조한다.
    from openpyxl import load_workbook

    source = load_workbook(ROOT / "data/source/02_outfit_combos.xlsx", read_only=True, data_only=True)
    expected = Counter(row[9] for row in source["상하의 조합"].iter_rows(min_row=5, values_only=True)
                       if row[0] in pairs)
    source.close()
    assert Counter(p["grade"] for p in pairs.values()) == expected
    assert pairs["C067"]["grade"] == pairs["C101"]["grade"] == "기본"
    assert Counter(p["kind"] for p in pairs.values()) == Counter(
        row[1] for row in _source_rows('02_outfit_combos.xlsx', '상하의 조합', prefix='C'))
    assert pairs["C009"]["top"] == "맨투맨"
    assert pairs["C009"]["bottom"] == "데님 팬츠"
    assert pairs["C009"]["grade"] == "기본"
    # 원피스는 하의 없이
    assert pairs["C136"]["bottom"] == "(없음)"


def test_exclusions_only_judged(build):
    """판정이 있는 줄만 엔진이 쓴다. 빈 줄은 '쓰지 않기로 정한 줄'이다 (T-36).

    02 v1.2에서 장원 추가 9줄을 줄마다 정했다 — 5줄은 우리 아이템으로 해석해 X가 되고
    (블레이저 ↔ 러닝화 · 롱패딩 ↔ 반바지 · 셔츠 ↔ 부츠 · 셔츠 ↔ 더비 · 구두 ·
    셔츠 ↔ 숏패딩), 4줄은 아이템이 없거나 해석이 과해서 비웠다 (OQ-07 CLOSED).
    """
    excl = build["02_exclusions"]
    assert all(p["verdict"] in ("X", "주의") for p in excl["pairs"])
    # T-81: 판정 줄이 늘어도 변환 누락을 잡도록 원본 표의 판정 수와 대조한다.
    from openpyxl import load_workbook

    source = load_workbook(ROOT / "data/source/02_outfit_combos.xlsx", read_only=True, data_only=True)
    sheet = source["같이 못 입는 조합"]
    judged = sum(row[2] in ("X", "주의") for row in sheet.iter_rows(values_only=True))
    source.close()
    assert len(excl["pairs"]) == judged
    assert len(excl["_skipped"]) == 5        # 비우기로 정한 줄 (아이템이 없거나 해석이 과함)
    pairs = {frozenset({p["item_a"], p["item_b"]}): p["verdict"] for p in excl["pairs"]}
    # 기모 아이템은 01에서 다른 아이템이라 원래 옷의 판정을 그대로 통과한다 (OQ-20) —
    # 그래서 기모 조거 × 더비 · 구두를 한 줄 더 적었다 (12/10)
    for a, b in [("블레이저", "러닝화"), ("롱패딩", "반바지류"), ("셔츠", "부츠"),
                 ("셔츠", "더비 · 구두"), ("셔츠", "숏패딩"),
                 ("트레이닝 · 조거 팬츠", "부츠"), ("트레이닝 · 조거 팬츠", "롱부츠"),
                 ("기모 트레이닝 · 조거 팬츠", "더비 · 구두"),
                 ("기모 트레이닝 · 조거 팬츠", "부츠"),
                 ("기모 트레이닝 · 조거 팬츠", "롱부츠")]:
        assert pairs.get(frozenset({a, b})) == "X", (a, b)
    skipped = {frozenset({p["item_a"], p["item_b"]}) for p in excl["_skipped"]}
    assert frozenset({"스키니진", "어글리슈즈"}) in skipped      # 해석이 과해서 비움
    assert frozenset({"반팔", "목도리"}) in skipped              # 소품 칸은 이 표를 안 본다
    # D-09는 엔진에서 적용한다 — 변환은 이 줄을 지우지 않는다
    # T-68: 02는 묶음 이름으로 적는다 (반바지류 = 트레이닝 · 데님 · 치노 · 버뮤다)
    assert {"item_a": "반바지류", "item_b": "부츠", "verdict": "주의"}.items() <= next(
        p for p in excl["pairs"] if p["item_a"] == "반바지류").items()


def test_outer_fit(build):
    """'아우터 붙이기' → 아우터 20 + 이너 1.

    02 v1.3에서 **덧입기(니트 베스트 · 뷔스티에) 2줄이 빠졌다** — '상의 두 겹' 표의
    겉 상의로 옮겨졌다 (S39~S47). 이너(경량 패딩 베스트)는 여기 남아 있다.
    """
    entries = build["02_outer_fit"]["entries"]
    expected = {row[0] for row in _source_rows('02_outfit_combos.xlsx', '아우터 붙이기')}
    assert set(entries) == expected
    assert Counter(e["slot_kind"] for e in entries.values()) == Counter(
        row[1] for row in _source_rows('02_outfit_combos.xlsx', '아우터 붙이기'))
    assert not any(e["slot_kind"].startswith("덧입기") for e in entries.values())
    inner_outers = {v["name"] for v in build["01_items"]["items"].values()
                    if v["slot"] == "아우터" and v["layer"] == "안에"}
    assert inner_outers == {name for name, e in entries.items()
                            if e["slot_kind"] == "아우터 (속 가능)"}
    assert entries["롱패딩"]["fit"]["포멀"] == "주의"
    assert {e["item"]: e["verdict"] for e in entries["롱패딩"]["exceptions"]}["블레이저"] == "X"


def test_outer_layer_rows(build):
    """T-74·T-138: 원본 행을 그대로 옮기고 후드 집업 두 종류와 금지 등급을 보존한다."""
    rows = build["02_outer_layer"]["rows"]
    source = [row for row in _source_rows('02_outfit_combos.xlsx', '아우터 두 겹')
              if str(row[0]).startswith('L')]
    assert source
    assert [(r['id'], r['inner'], r['outer'], r['grade']) for r in rows] == [
        (row[0], row[1], row[2], row[5]) for row in source]
    assert len({r['id'] for r in rows}) == len(source)
    inners = {r["inner"] for r in rows}
    assert "후드 집업 (+기모)" not in inners
    assert {"후드 집업", "기모 후드 집업"} <= inners
    assert not any("_normalized_from" in r for r in rows)
    # 기모는 후드 집업보다 0.08 따뜻하다 (01 '안내')
    hood = next(r for r in rows if r["id"] == "L26")
    fleece = next(r for r in rows if r["id"] == "L26F")
    assert (hood["inner"], hood["outer"]) == ("후드 집업", "숏패딩")
    assert (fleece["inner"], fleece["outer"]) == ("기모 후드 집업", "숏패딩")
    assert fleece["grade"] == hood["grade"] == "기본"
    assert round(fleece["clo_ref"] - hood["clo_ref"], 4) == 0.08
    # 블레이저 + 롱패딩은 '같이 못 입는 조합'대로 빼기
    assert next(r for r in rows if r["id"] == "L47")["grade"] == "빼기"


def test_shoes_and_acc(build):
    """T-99: 신발 표의 끝까지 변환하고 아래 소품 표는 분리한다."""
    from itertools import takewhile
    from openpyxl import load_workbook

    source = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx',
                           read_only=True, data_only=True)
    expected = {row[0] for row in takewhile(
        lambda row: bool(row[0]),
        source['신발 · 소품'].iter_rows(min_row=5, values_only=True))}
    source.close()
    shoes = build["02_shoes"]["entries"]
    assert set(shoes) == expected
    assert shoes["러닝화"]["fit"]["포멀"] == "X"
    acc = build["02_acc_rules"]["entries"]
    assert set(acc) == {"목도리", "장갑", "비니", "볼캡",
                        "스타킹 · 타이츠", "니삭스", "히트텍 · 발열 내의"}
    assert acc["목도리"]["temp_rule"] == "8℃ 이하"


def test_color_slots_r1_r9(build):
    slots = build["02_color_slots"]
    assert len(slots["slots"]) == 6
    assert [r["code"] for r in slots["rules"]] == [f"R{i}" for i in range(1, 10)]
    # D-08은 엔진에서 넓힌다 — 변환은 엑셀 문구 그대로
    r8 = next(r for r in slots["rules"] if r["code"] == "R8")
    assert "검정 · 흰색" in r8["detail"]


# ---------------------------------------------------------------- 03 색조합표

def test_colors_palette(build):
    colors = build["03_colors"]["colors"]
    assert len(colors) >= 14
    assert [c["name"] for c in colors][:2] == ["흰색", "아이보리"]
    assert "라이트그레이" in [c["name"] for c in colors]
    # R7(같은 색 상하의는 무채색만)에 쓸 그룹
    groups = Counter(c["group"] for c in colors)
    assert set(groups) == {"무채색", "기본색", "강조색"}
    assert all(c["oklch"] and 0.0 <= c["oklch"]["L_norm"] <= 1.0 for c in colors)


def test_color_pairs_complete(build):
    n = len(build["03_colors"]["colors"])
    data = build["03_color_pairs"]
    assert len(data["pairs"]) == n * (n - 1) // 2
    assert set(Counter(p["grade"] for p in data["pairs"])) <= {"추천", "도전", "보류", "금지"}
    assert len(data["by_pair"]) == len(data["pairs"]) * 2  # 두 방향
    if n == 14:
        assert data["by_pair"]["카키|하늘"] == "금지"
        assert data["by_pair"]["하늘|카키"] == "금지"


def test_conditions_direction(build):
    rows = build["03_conditions"]["rows"]
    assert len(rows) == 47
    assert Counter(r["kind"] for r in rows) == {
        "방향": 18, "진하기": 13, "레이어드": 11, "아이템": 5,
    }
    direction = [r for r in rows if r["kind"] == "방향"]
    parsed = [r for r in direction if r["side"]]
    assert len(parsed) == 16  # 나머지 2줄은 confirm_needed
    assert all("confirm_needed" in r for r in direction if not r["side"])
    # 버건디는 늘 상의 쪽 (03 '색 역할'의 근거)
    for row in direction:
        if row["side"] and "버건디" in (row["color_a"], row["color_b"]):
            assert row["side"]["top"] == "버건디", row


def test_roles_statuses_kept(build):
    roles = build["03_roles"]
    assert len(roles["roles"]) == len(build["03_colors"]["colors"])
    assert len(roles["layering"]) == 35
    assert Counter(e["status"] for e in roles["layering"]) == {
        "스냅만": 23, "근거 충분": 7, "방향 확인 필요": 4, "안 됨": 1,
    }
    # 하늘만 메인이 아니다 (R5)
    assert next(r for r in roles["roles"] if r["color"] == "하늘")["role"] == "레이어드·포인트 위주"


# ------------------------------------------------------------- 04 퍼스널컬러표

def test_personal_color_grids(build):
    n = len(build["03_colors"]["colors"])
    season = build["04_season"]
    assert season["groups"] == ["봄웜", "여름쿨", "가을웜", "겨울쿨"]
    assert len(season["grid"]) == n
    skin = build["04_skin"]
    assert skin["groups"] == ["밝은 피부", "중간 피부", "어두운 피부"]
    assert len(skin["grid"]) == n
    assert skin["grid"]["하늘"]["어두운 피부"] == "피하기"


def test_personal_color_rules(build):
    rules = build["04_rules"]["rules"]
    assert [r["code"] for r in rules] == [f"P{i}" for i in range(1, 7)]
    # P3의 '봄 · 가을 · 겨울'은 실제 계절 = 아우터를 입는 계절 (DECISIONS D-16)
    assert "아우터(봄 · 가을 · 겨울)" in next(r for r in rules if r["code"] == "P3")["text"]


# ------------------------------------------------------------------- 표끼리 · 재현

def test_checks_in_meta(build):
    meta = build["_meta"]
    assert meta["checks"]["names"] == {
        "items_01": len(_source_rows('01_weather_items.xlsx', '아이템 속성', min_row=4)),
        "items_02": len(_source_rows('02_outfit_combos.xlsx', '아이템 스타일', prefix='I')),
        "colors": len(build["03_colors"]["colors"]),
        "styles": 13,
    }
    assert meta["checks"]["color_matrix"]["mismatches"] == 0
    # 01 v1.5에서 '반팔 니트'(I77)를 맨 끝에 붙였는데 '계산' 시트는 아이템 76개 기준이라
    # '기온별 후보'에 그 줄이 안 들어간다 → B3 4건. 엔진은 '아이템 속성'을 직접 읽어 영향 없다.
    # T-68: 새 아이템(반바지 셋)은 01 "기온별 후보" 시트 수식에 아직 없다 → B3 경고
    # T-74: 새 아이템(I77 ~ I82)은 01 '기온별 후보'의 계산 시트에 아직 안 들어 있다
    # (그 시트는 아이템 줄 4~79만 본다) — 사람이 보는 대조표라 엔진에는 영향이 없다
    codes = Counter(w["code"] for w in meta["warnings"])
    # 02 v1.1에서 이름이 01과 맞아 임시 정규화 경고 B1 · B2도 사라졌다
    assert codes["B1"] == 0 and codes["B2"] == 0
    assert codes["B3"] == meta["checks"]["temp_bands"]["diffs"]
    # 남은 경고는 03 색조합표의 OPEN_QUESTIONS 항목뿐이다 (OQ-11 ~ OQ-13)
    assert set(codes) == {"B3", "C1", "C2", "C3", "C4", "C5"}


def test_acc_temp_warning(build):
    """엔진이 못 읽는 붙이는 기온 문구는 변환이 B4로 경고한다 (지금 표에는 없다)."""
    from convert.c02 import _check_acc_temp

    assert all(w["code"] != "B4" for w in build["_meta"]["warnings"])

    got = []
    _check_acc_temp({"볼캡": {"temp_rule": "20℃ 이상"},
                     "비니": {"temp_rule": "봄 · 가을에만"}},
                    lambda code, message: got.append((code, message)))
    assert len(got) == 1 and got[0][0] == "B4"
    assert "비니" in got[0][1] and "볼캡" not in got[0][1]   # '이상'은 이제 읽는다


def test_outer_top_sheets(build):
    """02 '아우터 × 상의' + '아우터 × 하의'를 한 묶음으로 읽는다 (02 v1.6 · v1.7 · T-55)."""
    rows = build["02_outer_top"]["rows"]
    expected = {slot: _source_rows('02_outfit_combos.xlsx', name, prefix='O')
                for slot, name in (('상의', '아우터 × 상의'), ('하의', '아우터 × 하의'))}
    assert {r['id'] for r in rows} == {row[0] for group in expected.values() for row in group}
    assert Counter(r["slot"] for r in rows) == {slot: len(group) for slot, group in expected.items()}
    assert set(Counter(r["grade"] for r in rows)) == {"기본", "가능", "빼기"}
    assert all(r["id"].startswith("O") for r in rows)
    assert len({r["id"] for r in rows}) == len(rows)          # ID 중복 없음
    # 아이템 이름이 01과 맞는지 (틀리면 엔진이 조용히 못 찾는다)
    names = {i['name'] for i in build['01_items']['items'].values()}
    names |= {i['bundle'] for i in build['01_items']['items'].values() if i['bundle']}
    bottoms = {r["partner"] for r in rows if r["slot"] == "하의"}
    assert bottoms == {row[2] for row in expected['하의']}
    assert bottoms <= names
    # T-61: 코트에는 코트에 맞는 하의를 앞세운다 (#116 — 치노는 막지 않는다)
    by_pair = {(r["outer"], r["partner"]): r["grade"] for r in rows}
    assert by_pair[("겨울 울 코트", "슬랙스")] == "기본"
    assert ("겨울 울 코트", "코튼 팬츠 · 치노") not in by_pair
    assert by_pair[("볼레로", "반팔 니트")] == "빼기"
    # T-62: 볼레로는 살리고 안쪽 상의를 바꾼다 (#130)
    assert by_pair[("볼레로", "반소매 티셔츠")] == "기본"
    assert by_pair[("카디건", "반팔 니트")] == "가능"
    assert by_pair[("데님 재킷", "셔츠")] == "기본"
    # 기모 아이템은 01에서 다른 아이템이라 원래 옷의 '빼기'를 그대로 통과한다 (OQ-20).
    # 지금은 표에 줄을 같이 적어 막는다 — 짝이 빠지면 같은 코디가 기모로 바뀌어 나온다.
    blocked = {(r["outer"], r["partner"]) for r in rows if r["grade"] == "빼기"}
    for outer in ("후드 집업", "기모 후드 집업"):
        for bottom in ("슬랙스", "기모 슬랙스"):
            assert (outer, bottom) in blocked, (outer, bottom)


def test_data_versions_match_decisions(build):
    versions = build["_meta"]["data_versions"]
    assert set(versions) == {
        "01_weather_items.xlsx", "02_outfit_combos.xlsx",
        "03_color_pairs.xlsx", "04_personal_color.xlsx",
        "05_item_colors.xlsx",      # T-125: 01에서 갈라낸 색표
    }
    assert all(v for v in versions.values())


def test_rerun_is_byte_identical():
    before = {p.name: p.read_bytes() for p in sorted(BUILD.glob("*.json"))}
    subprocess.run([sys.executable, "scripts/convert_tables.py"],
                   cwd=ROOT, check=True, capture_output=True)
    after = {p.name: p.read_bytes() for p in sorted(BUILD.glob("*.json"))}
    assert before == after


def test_source_excel_untouched():
    out = subprocess.run(["git", "status", "--short", "data/source/"],
                         cwd=ROOT, check=True, capture_output=True, text=True)
    assert out.stdout.strip() == "", f"엑셀이 바뀌었다:\n{out.stdout}"


# ------------------------------------------- T-112 OKLCH 공식 · 예외 조합표 변환

def test_oklch_normalization_and_predict_grade():
    """T-112: 원단 톤 HEX에서도 L_norm 정규화로 흰색+그레이 추천, 흰색+라이트그레이 보류."""
    from convert import oklch

    raw = [
        oklch.hex_to_oklch("검정", "#1B1C1E", "무채색"),
        oklch.hex_to_oklch("차콜", "#45474A", "무채색"),
        oklch.hex_to_oklch("그레이", "#8E9196", "무채색"),
        oklch.hex_to_oklch("라이트그레이", "#C4C6C9", "무채색"),
        oklch.hex_to_oklch("흰색", "#F5F5F2", "무채색"),
        oklch.hex_to_oklch("네이비", "#222E46", "기본색"),
        oklch.hex_to_oklch("베이지", "#D2BC9E", "기본색"),
        oklch.hex_to_oklch("연청", "#8BA8C6", "기본색"),
        oklch.hex_to_oklch("진청", "#2B4166", "기본색"),
    ]
    by_name = {c.name: c for c in oklch.normalize_palette(raw)}
    assert round(by_name["검정"].L_norm, 2) == 0.0
    assert round(by_name["흰색"].L_norm, 2) == 1.0
    assert oklch.predict_grade(by_name["검정"], by_name["차콜"])[0] == "추천"
    assert oklch.predict_grade(by_name["흰색"], by_name["그레이"])[0] == "추천"
    assert oklch.predict_grade(by_name["흰색"], by_name["라이트그레이"])[0] == "보류"
    # T-112: 기본 유채색끼리 dL_norm >= 0.40이면 공식상 추천 승격
    assert oklch.predict_grade(by_name["네이비"], by_name["베이지"])[0] == "추천"
    assert oklch.predict_grade(by_name["연청"], by_name["진청"])[0] == "추천"


def test_c03_new_format_with_exceptions(tmp_path, monkeypatch):
    """T-112: '예외 조합표' 기반 03 엑셀을 읽으면 공식 + 예외로 N*(N-1)//2 쌍을 생성한다."""
    from openpyxl import Workbook
    from convert import c03, checks

    wb = Workbook()
    ws_colors = wb.active
    ws_colors.title = "색 목록"
    ws_colors.append(["색", "HEX", "그룹", "계열", "밝기", "웜/쿨", "역할"])
    ws_colors.append(["검정", "#1B1C1E", "무채색", "무채색", "어두움", "뉴트럴", "메인"])
    ws_colors.append(["흰색", "#F5F5F2", "무채색", "무채색", "밝음", "뉴트럴", "메인"])
    ws_colors.append(["연청", "#8BA8C6", "기본색", "파랑 계열", "밝음", "쿨", "메인"])
    ws_colors.append(["진청", "#2B4166", "기본색", "파랑 계열", "어두움", "쿨", "메인"])
    ws_colors.append(["흑청", "#2B303A", "기본색", "파랑 계열", "어두움", "쿨", "메인"])
    ws_colors.append(["하늘", "#79B8D0", "강조색", "파랑 계열", "밝음", "쿨", "레이어드·포인트"])

    ws_exc = wb.create_sheet("예외 조합표")
    ws_exc.append(["색 1", "색 2", "판정", "이유", "출처"])
    ws_exc.append(["연청", "진청", "도전", "청청 예외", "합의"])
    ws_exc.append(["연청", "흑청", "도전", "청청 예외", "합의"])

    ws_cond = wb.create_sheet("조건")
    ws_cond.append(["종류", "색 1", "색 2", "조건", "출처", "최종 판정"])

    ws_roles = wb.create_sheet("색 역할 · 레이어드")
    ws_roles.append(["색", "스냅 메인", "스냅 이너·레이어", "스냅 신발", "스냅 모자", "역할", "근거"])
    for n in ("검정", "흰색", "연청", "진청", "흑청", "하늘"):
        ws_roles.append([n, 0, 0, 0, 0, "레이어드·포인트 위주" if n == "하늘" else "메인", ""])
    ws_roles.append(["메인 색", "겹치는 색", "상태", "근거"])

    xlsx_path = tmp_path / "03_new.xlsx"
    wb.save(xlsx_path)

    monkeypatch.setattr(c03, "SRC", str(xlsx_path))
    warnings = []
    out = c03.convert(warn=lambda code, msg: warnings.append((code, msg)))

    pairs_data = out["03_color_pairs"]
    assert len(pairs_data["pairs"]) == 6 * 5 // 2
    assert pairs_data["by_pair"]["연청|진청"] == "도전"
    assert pairs_data["by_pair"]["진청|연청"] == "도전"
    assert pairs_data["by_pair"]["연청|흑청"] == "도전"
    denim_pair = next(p for p in pairs_data["pairs"]
                      if {p["color_a"], p["color_b"]} == {"연청", "진청"})
    assert denim_pair["decided_by"] == "예외 표"
    assert all("oklch" in c for c in out["03_colors"]["colors"])

    # checks._check_color_matrix도 예외 조합표 모드로 통과한다
    summary = checks._check_color_matrix(out, lambda code, msg: warnings.append((code, msg)))
    assert summary == {"pairs": 15, "mismatches": 0}
    assert not [w for w in warnings if w[0] == "COLOR"]


def test_t86_clusters_and_musinsa_map_cover_all_37_colors():
    """T-113: COLOR_CLUSTERS와 MUSINSA_COLOR_MAP이 37색을 중복·누락 없이 1:1 커버한다."""
    import json
    from engine import config

    colors_37 = [c["name"] for c in json.loads(
        (ROOT / "data" / "build" / "03_colors.json").read_text(encoding="utf-8"))["colors"]]
    cluster_members = [c for members in config.COLOR_CLUSTERS.values() for c in members]
    assert len(cluster_members) == len(colors_37) == 37
    assert len(set(cluster_members)) == 37
    assert set(cluster_members) == set(colors_37)
    assert set(config.MUSINSA_COLOR_MAP) == set(colors_37)


def test_t86_oklch_sex_season_contexts_and_build_json():
    """T-113: 성별 × 계절별 OKLCH 공식과 03_color_pairs.json by_context가 일치한다."""
    import json
    from convert import oklch

    colors_json = json.loads(
        (ROOT / "data" / "build" / "03_colors.json").read_text(encoding="utf-8"))["colors"]
    raw = [oklch.hex_to_oklch(c["name"], c["hex"], c["group"]) for c in colors_json]
    by_name = {c.name: c for c in oklch.normalize_palette(raw)}

    assert oklch.predict_grade(by_name["흰색"], by_name["라이트그레이"], sex="남성", season="겨울")[0] == "보류"
    assert oklch.predict_grade(by_name["흰색"], by_name["라이트그레이"], sex="여성", season="겨울")[0] == "도전"
    assert oklch.predict_grade(by_name["흰색"], by_name["하늘"], sex="여성", season="여름")[0] == "추천"
    assert oklch.predict_grade(by_name["브라운"], by_name["올리브"], sex="남성", season="봄·가을")[0] == "추천"

    pairs_json = json.loads(
        (ROOT / "data" / "build" / "03_color_pairs.json").read_text(encoding="utf-8"))
    by_ctx = pairs_json["by_context"]
    assert len(by_ctx) == 6
    assert all(len(m) == 37 * 36 for m in by_ctx.values())
    assert by_ctx["여성|봄·가을"]["연청|진청"] == "도전"  # 예외 조합표 유지


def test_pair_priority_cards_match_source(build):
    """T-82: 카드 동점 우선순위를 원본 새 열에서 빠짐없이 읽는다."""
    from openpyxl import load_workbook

    source = load_workbook(ROOT / "data/source/02_outfit_combos.xlsx", read_only=True, data_only=True)
    ws = source["상하의 조합"]
    headers = {cell.value: cell.column - 1 for cell in ws[4] if cell.value}
    for row in ws.iter_rows(min_row=5, values_only=True):
        if row[0] not in build["02_pairs"]["pairs"]:
            continue
        expected = [x.strip() for x in str(row[headers["동점 우선 카드"]] or "").split(",") if x.strip()]
        assert build["02_pairs"]["pairs"][row[0]]["tie_priority_cards"] == expected
    source.close()


def test_t89_three_tier_partition_and_pure_background_predict_grade():
    """T-116 · T-117: 3티어 색 분할(17+7+13=37)과 순수배경 다크톤온톤 · 신규 3색 · 기존 도전/보류 무결성을 확인한다."""
    import json
    from convert import oklch
    from engine import config

    colors_json = json.loads(
        (ROOT / "data" / "build" / "03_colors.json").read_text(encoding="utf-8"))["colors"]
    names_37 = {c["name"] for c in colors_json}
    tiers = (
        list(config.PURE_BACKGROUND_COLORS)
        + list(config.SEMI_POINT_COLORS)
        + list(config.PURE_ACCENT_COLORS)
    )
    assert len(config.PURE_BACKGROUND_COLORS) == 17
    assert len(config.SEMI_POINT_COLORS) == 7
    assert len(config.SEMI_POINT_BASE_COLORS) == 6
    assert len(config.PURE_ACCENT_COLORS) == 13
    assert len(config.ACCENT_COLORS) == 14
    assert len(tiers) == len(set(tiers)) == 37
    assert set(tiers) == names_37
    assert set(config.ACCENT_COLORS) == set(config.PURE_ACCENT_COLORS) | {"버건디"}

    raw = [oklch.hex_to_oklch(c["name"], c["hex"], c["group"]) for c in colors_json]
    by_name = {c.name: c for c in oklch.normalize_palette(raw)}

    # 기존 14색 대표 도전 판정은 추천으로 깨뜨리지 않는다
    assert oklch.predict_grade(by_name["검정"], by_name["네이비"])[0] == "도전"
    assert oklch.predict_grade(by_name["차콜"], by_name["네이비"])[0] == "도전"
    assert oklch.predict_grade(by_name["라이트그레이"], by_name["그레이"])[0] == "도전"

    # 다크·무채색 톤온톤 & 신규 3색(크림 · 중청 · 다크그린) 추천 확인
    for a, b in (("차콜", "검정"), ("다크그레이", "검정"), ("네이비", "흑청"),
                 ("다크브라운", "검정"), ("그레이", "차콜"), ("그레이", "다크그레이"),
                 ("중청", "베이지"), ("다크그린", "차콜")):
        assert oklch.predict_grade(by_name[a], by_name[b])[0] == "추천", (a, b)

    # 기존 보류 가드레일 유지
    for a, b in (("흰색", "아이보리"), ("흰색", "라이트그레이"), ("아이보리", "라이트그레이"),
                 ("크림", "오트밀"), ("크림", "아이보리")):
        assert oklch.predict_grade(by_name[a], by_name[b])[0] == "보류", (a, b)


def test_t90_hue_axes_and_harmony_table():
    """T-117: HUE_AXES 5축 합집합 == SEMI_POINT | PURE_ACCENT (20색, 중복 0) 및 호응 표 검증."""
    from engine import config

    assert set(config.HUE_AXES) == {"red_wine", "warm_earth", "green", "blue", "pink_purple"}
    axis_members = [c for cols in config.HUE_AXES.values() for c in cols]
    assert len(axis_members) == 20
    assert len(set(axis_members)) == 20
    expected_20 = set(config.SEMI_POINT_COLORS) | set(config.PURE_ACCENT_COLORS)
    assert set(axis_members) == expected_20
    assert len(config.COLOR_TO_HUE_AXIS) == 20
    assert set(config.AXIS_HARMONY_COLORS) == set(config.HUE_AXES)


def test_bottom_shoes_source_and_legacy(build):
    """T-92: 원본 표를 읽고 새 시트 없는 자료는 빈 표로 호환한다."""
    from convert.c02 import _bottom_shoes
    from openpyxl import load_workbook
    wb = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    assert _bottom_shoes(wb) == build['02_bottom_shoes']
    del wb['하의 × 신발']
    assert _bottom_shoes(wb)['rows'] == []


def test_additional_outfits_source_and_legacy(build):
    """T-93: 추가 코디·전용 여부가 원본에 있고 이전 시트는 빈 목록이다."""
    from openpyxl import load_workbook
    from convert.c02 import _additional_outfits
    wb = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    assert _additional_outfits(wb) == build['02_additional_outfits']
    assert build['02_additional_outfits']['rows']
    del wb['추가 코디']
    assert _additional_outfits(wb)['rows'] == []
    marked = {i['id'] for i in build['01_items']['items'].values() if i['recipe_only']}
    assert marked
    assert all(i['clo_source'].startswith('추정') for i in build['01_items']['items'].values()
               if i['id'] in marked)


def test_additional_outfits_reject_card_mismatch(build):
    """T-93: 표의 카드에 속하지 않는 아이템을 완성 코디로 확정하지 않는다."""
    from copy import deepcopy
    from convert.checks import _check_names
    import pytest
    invalid = deepcopy(build)
    row = invalid['02_additional_outfits']['rows'][0]
    row['card'] = next(c for c in invalid['02_style_groups']['groups']
                       if c not in ('러블리', '깔끔', '스트릿'))
    with pytest.raises(ValueError, match='태그가 없다'):
        _check_names(invalid, lambda *args: None)


def test_base_tee_columns_are_optional_and_preserve_source(build):
    """T-97: 새 열은 원본대로 읽고 이전 자료에서는 속티 보완을 하지 않는다."""
    from openpyxl import load_workbook
    from convert.c01 import _items
    source = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    actual = _items(source)['items']
    assert actual == build['01_items']['items']
    assert any(i['base_tee'] for i in actual.values())
    ws = source['아이템 속성']
    column = next(c.column for c in ws[2] if c.value == '기본 속티')
    ws.delete_cols(column, 4)
    legacy = _items(source)['items']
    assert all(not i['base_tee'] and not i['keep_as_base_tee'] for i in legacy.values())
    keys = {'base_tee', 'base_tee_when', 'base_tee_color', 'keep_as_base_tee'}
    assert {k: {f: v for f, v in row.items() if f not in keys} for k, row in actual.items()} == {
        k: {f: v for f, v in row.items() if f not in keys} for k, row in legacy.items()}
    source.close()


def test_hood_column_preserves_source_and_legacy_input(build):
    """T-98: 후드 열은 원본대로 읽고 열이 없는 자료에서는 미분류로 남긴다."""
    from openpyxl import load_workbook
    from convert.c01 import _items

    wb = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    ws = wb['아이템 속성']
    column = next(c.column for c in ws[2] if c.value == '후드 형태')
    actual = _items(wb)['items']
    assert actual == build['01_items']['items']
    assert {row[0]: row[column - 1] for row in ws.iter_rows(min_row=4, values_only=True)
            if row[0] in actual} == {key: row['hood_type'] for key, row in actual.items()}
    ws.delete_cols(column)
    legacy = _items(wb)['items']
    assert all(row['hood_type'] is None for row in legacy.values())
    assert {key: {k: v for k, v in row.items() if k != 'hood_type'} for key, row in actual.items()} == {
        key: {k: v for k, v in row.items() if k != 'hood_type'} for key, row in legacy.items()}
    wb.close()


def test_invalid_hood_type_fails_conversion(build):
    """T-98: 후드 속성 오기로 조용히 필터를 빠져나가지 못하게 한다."""
    from copy import deepcopy
    from convert.checks import _check_hood_types
    import pytest

    invalid = deepcopy(build)
    next(iter(invalid['01_items']['items'].values()))['hood_type'] = '고정 오기'
    with pytest.raises(ValueError, match='후드 형태'):
        _check_hood_types(invalid)


def test_post_shoe_columns_and_selection_sheet_are_backward_compatible(build):
    """T-99: 새 열/시트가 없는 이전 표는 기존 신발 추천 경로를 유지한다."""
    from openpyxl import load_workbook
    from convert.c01 import _items
    from convert.c02 import _shoe_refinements

    wb = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    assert _items(wb)['items'] == build['01_items']['items']
    ws = wb['아이템 속성']
    column = next(c.column for c in ws[2] if c.value == '기준 신발')
    ws.delete_cols(column, 6)
    assert all(not i['post_shoe_only'] and i['shoe_parent'] is None for i in _items(wb)['items'].values())
    wb.close()
    wb = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    assert _shoe_refinements(wb) == build['02_shoe_refinements']
    del wb['신발 세분화']
    assert _shoe_refinements(wb)['rows'] == []
    wb.close()


def test_final_shoe_choice_source_and_legacy_sheet(build):
    """T-108: 후보/선호는 원본 행 순서를 지키고 새 시트 없는 자료도 읽힌다."""
    from openpyxl import load_workbook
    from convert.c02 import _shoe_choices

    wb = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    actual = _shoe_choices(wb)
    assert actual == build['02_shoe_choices']
    source = [r for r in wb['신발 세부 선택'].iter_rows(min_row=5, values_only=True) if r[0]]
    assert [r['id'] for r in actual['candidates']] == [r[0] for r in source if r[1] == '후보']
    assert [r['id'] for r in actual['preferences']] == [r[0] for r in source if r[1] == '선호']
    del wb['신발 세부 선택']
    assert _shoe_choices(wb) == dict(_sheet=actual['_sheet'], candidates=[], preferences=[])
    wb.close()


def test_final_shoe_choices_reject_bad_references(build):
    """T-108: 선호 조건 오기/후보 중복/일반 신발 공급 우회를 변환에서 막는다."""
    from copy import deepcopy
    from convert.checks import _check_shoe_choices
    import pytest

    for kind in ('condition', 'duplicate', 'parent', 'non_dedicated', 'card'):
        wrong = deepcopy(build)
        choices = wrong['02_shoe_choices']
        if kind == 'condition':
            choices['preferences'][0]['items'] = ['없는 묶음']
        elif kind == 'duplicate':
            choices['candidates'].append(dict(choices['candidates'][0], id='새 ID'))
        elif kind == 'parent':
            choices['candidates'][0]['parent'] = choices['candidates'][0]['target']
        elif kind == 'non_dedicated':
            choices['candidates'][0].update(target='로퍼', card='프레피')
        else:
            choices['candidates'][0]['card'] = '러블리'
        with pytest.raises(ValueError, match='신발 세부'):
            _check_shoe_choices(wrong)


def test_post_shoe_selection_rejects_unknown_parent_and_wrong_card(build):
    """T-99: 잘못된 참조·원형 연결·카드로 신발을 바꾸지 못하게 변환 때 잡는다."""
    from copy import deepcopy
    from convert.checks import _check_shoe_refinements
    import pytest

    wrong = deepcopy(build)
    wrong['02_shoe_refinements']['rows'][0]['parent'] = '없는 신발'
    with pytest.raises(ValueError, match='원형'):
        _check_shoe_refinements(wrong)
    wrong = deepcopy(build)
    wrong['02_shoe_refinements']['rows'][0]['card'] = '러블리'
    with pytest.raises(ValueError, match='카드 태그'):
        _check_shoe_refinements(wrong)


def test_alternative_card_source_and_legacy_column(build):
    """T-105: 전용 카드와 일반 공급 차단을 원본에서 읽으며 이전 열 없는 자료도 호환한다."""
    from openpyxl import load_workbook
    from convert.c01 import _items
    from convert.checks import _check_alternative_cards
    from copy import deepcopy
    import pytest

    wb = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    ws = wb['아이템 속성']
    column = next(c.column for c in ws[2] if c.value == '대안 전용 카드')
    actual = _items(wb)['items']
    assert actual == build['01_items']['items']
    marked = [i for i in actual.values() if i['alternative_card']]
    assert marked and all(i['recipe_only'] and (i['separate_budget'] or i['slot']=='아우터') for i in marked)
    _check_alternative_cards(build)
    for field, value in [('alternative_card', '없는 카드'), ('recipe_only', False),
                         ('separate_budget', False), ('slot', '신발')]:
        invalid = deepcopy(build)
        invalid['01_items']['items'][marked[0]['id']][field] = value
        with pytest.raises(ValueError, match='대안 전용 카드'):
            _check_alternative_cards(invalid)
    ws.delete_cols(column)
    assert not any(i['alternative_card'] for i in _items(wb)['items'].values())
    wb.close()


def test_pair_avoided_outer_column_source_validation_and_legacy(build):
    """T-106: 행별 아우터 목록을 원본대로 읽고 이전 열 없는 자료/잘못된 참조를 구분한다."""
    from copy import deepcopy
    import pytest
    from openpyxl import load_workbook
    from convert.c02 import _pairs
    from convert.checks import _check_pair_outers, _check_base_tees

    wb = load_workbook(ROOT / 'data/source/02_outfit_combos.xlsx', data_only=True)
    ws = wb['상하의 조합']
    column = next(c.column for c in ws[4] if c.value == '피할 아우터')
    actual = _pairs(wb)['pairs']
    assert actual == build['02_pairs']['pairs']
    assert any(row['avoid_outers'] for row in actual.values())
    _check_pair_outers(build)
    _check_base_tees(build)
    for invalid_name in ('없는 아우터', '반소매 티셔츠'):
        invalid = deepcopy(build)
        next(row for row in invalid['02_pairs']['pairs'].values() if row['avoid_outers'])['avoid_outers'] = [invalid_name]
        with pytest.raises(ValueError, match='피할 아우터'):
            _check_pair_outers(invalid)
    ws.delete_cols(column)
    legacy = _pairs(wb)['pairs']
    assert not any(row['avoid_outers'] for row in legacy.values())
    assert {k:{f:v for f,v in row.items() if f!='avoid_outers'} for k,row in actual.items()} == {
        k:{f:v for f,v in row.items() if f!='avoid_outers'} for k,row in legacy.items()}
    wb.close()


def test_outer_main_card_and_pair_priority_references_are_validated(build):
    """T-107: 대표 보강 카드/짝별 아우터 우선의 잘못된 참조를 변환 단계에서 막는다."""
    from copy import deepcopy
    from convert.checks import _check_alternative_cards, _check_pair_outers
    import pytest
    item=next(i for i in build['01_items']['items'].values() if i.get('main_outer_card'))
    for field,value in [('main_outer_card','없는 카드'),('slot','상의'),('recipe_only',False)]:
        wrong=deepcopy(build);wrong['01_items']['items'][item['id']][field]=value
        with pytest.raises(ValueError):_check_alternative_cards(wrong)
    row=next(r for r in build['02_pairs']['pairs'].values() if r.get('priority_outers'))
    for field,value in [('priority_outers',['없는 아우터']),('priority_outers',[]),('outer_priority_cards',['없는 카드'])]:
        wrong=deepcopy(build);wrong['02_pairs']['pairs'][row['id']][field]=value
        with pytest.raises(ValueError):_check_pair_outers(wrong)


def test_summer_top_connections_validate_source_and_legacy_columns(build):
    """T-109: 상의 대표 범위와 약한 다양성을 원본에서 읽고 잘못된 조건을 거부한다."""
    from copy import deepcopy
    from openpyxl import load_workbook
    from convert.c01 import _items
    from convert.checks import _check_alternative_cards
    import pytest

    wb = load_workbook(ROOT / 'data/source/01_weather_items.xlsx', data_only=True)
    actual = _items(wb)['items']
    assert actual == build['01_items']['items']
    marked = [i for i in actual.values() if i['main_top_card']]
    assert marked and all(i['main_top_card'] == i['alternative_card'] for i in marked)
    key = marked[0]['id']
    for field, value in [('main_top_card', '없는 카드'), ('main_top_min_temp', None),
                         ('main_top_min_temp', '더운 날'), ('slot', '하의'),
                         ('alternative_diversity_slots', ['상의', '상의']),
                         ('alternative_diversity_slots', ['색'])]:
        wrong = deepcopy(build)
        wrong['01_items']['items'][key][field] = value
        with pytest.raises(ValueError):
            _check_alternative_cards(wrong)
    ws = wb['아이템 속성']
    names = {'대표 상의 보강 카드', '대표 적용 낮 최고 하한', '대안 다양성 칸'}
    columns = [c.column for c in ws[2] if c.value in names]
    for column in sorted(columns, reverse=True):
        ws.delete_cols(column)
    assert all(not i['main_top_card'] and i['main_top_min_temp'] is None
               and not i['alternative_diversity_slots'] for i in _items(wb)['items'].values())
    wb.close()


# ------------------------------------------------- 01 ↔ 05 세분화 아이템 계획 (T-124 · T-125)

def test_split_item_plan_edits_01_and_05_together():
    """T-125: `plan_split_items.py`가 01과 05를 **같은 ID로 같이** 고치는 계획을 내나.

    아이템을 묶음별로 나눠 넣으므로 계획에는 **아직 01에 없는 것만** 들어온다 — 그 수를
    표에서 읽어 맞춘다 (T-124). 한쪽에만 줄이 생기면 `_check_item_colors`가 변환을 멈춘다.
    """
    import re
    import plan_split_items as plan
    built = json.loads((ROOT / 'data/build/01_items.json').read_text(encoding='utf-8'))
    have = {v['name'] for v in built['items'].values()}
    todo = [s for s in plan.NEW_ITEMS if s['cells']['종류'] not in have]

    out = subprocess.run([sys.executable, str(ROOT / 'scripts/plan_split_items.py')],
                         capture_output=True, text=True, check=True).stdout
    files = {entry['file']: entry['ops'] for entry in json.loads(out)}
    assert set(files) == {'data/source/01_weather_items.xlsx',
                          'data/source/05_item_colors.xlsx'}

    def values(ops):
        return [op['value'] for op in ops if op['op'] == 'set']

    ids = {}
    for name, ops in files.items():
        assert sum(op['op'] == 'copy_row' for op in ops) == len(todo), name
        ids[name] = sorted(v for v in values(ops) if re.fullmatch(r'I\d+', str(v)))
        assert len(ids[name]) == len(todo), name
    assert ids['data/source/01_weather_items.xlsx'] == ids['data/source/05_item_colors.xlsx']

    colors = values(files['data/source/05_item_colors.xlsx'])
    for spec in todo:
        assert spec['cells']['종류'] in colors, spec['cells']['종류']


def test_pair_plan_refreshes_only_existing_fleece_cells(monkeypatch):
    """T-135: 새 기모가 있을 때만 기존 하의의 기모 참조를 고치며 빈칸·기모 상의를 보존한다."""
    from openpyxl import load_workbook
    from openpyxl.utils.cell import coordinate_from_string
    import plan_pair_rows as plan

    wb = load_workbook(plan.BOOK, data_only=True)
    ws = wb['상하의 조합']
    _, head, col, last = plan._sheet(ws)
    last_rows = {sheet: plan._sheet(wb[sheet])[3] for sheet, _, _ in plan.PAIR_SHEETS}
    families = {spec['prototype']: [spec['cells']['종류']]
                for spec in plan.NEW_ITEMS
                if spec['cells']['종류'] in ('와이드 슬랙스', '코듀로이 팬츠')}
    origins = {name: proto for proto, names in families.items() for name in names}
    ids = plan._item_ids()
    expected = {}
    for row in range(head + 1, last + 1):
        bottom = ws.cell(row, col['하의']).value
        if bottom not in origins:
            continue
        cell = ws.cell(row, col[plan.FLEECE_COL])
        if not cell.value:
            continue
        old, new = plan.FLEECE[origins[bottom]], plan.FLEECE[bottom]
        # 이미 적용된 표에서도 당시의 잘못된 참조를 메모리에만 되살려 재현한다.
        cell.value = cell.value.replace(new, old)
        expected[cell.coordinate] = cell.value.replace(old, new)
    assert expected
    before = {cell.coordinate: cell.value for row in ws for cell in row}
    monkeypatch.setattr(plan, 'load_workbook', lambda *args, **kwargs: wb)
    for name in origins:
        ids.pop(plan.FLEECE[name], None)
    monkeypatch.setattr(plan, '_item_ids', lambda: ids)

    def existing_writes():
        """기존 행의 변경만 검사하고 T-124의 새 짝 복제는 별도 테스트에 맡긴다."""
        writes = []
        for op in plan.plan(families):
            last_row = last_rows[op['sheet']]
            if op['op'] == 'insert_rows':
                assert op['at'] > last_row
            elif op['op'] == 'copy_row':
                assert op['dst'] > last_row
            else:
                assert op['op'] == 'set'
                if coordinate_from_string(op['cell'])[1] <= last_row:
                    writes.append(op)
        return writes

    assert existing_writes() == []

    for name in origins:
        ids[plan.FLEECE[name]] = f'I{max(int(v[1:]) for v in ids.values()) + 1}'
    ops = existing_writes()
    assert len(ops) == len(expected)
    assert all(op['sheet'] == ws.title for op in ops)
    assert {op['cell']: op['value'] for op in ops} == expected
    for op in ops:
        ws[op['cell']] = op['value']
    assert {cell.coordinate for row in ws for cell in row
            if before.get(cell.coordinate) != cell.value} == set(expected)
    assert existing_writes() == []
    wb.close()


def test_pair_plan_new_rows_use_the_split_fleece(monkeypatch):
    """T-135: T-124의 새 행 복제도 새 기모를 가리키며 기모 상의와 빈칸은 그대로 둔다."""
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    import plan_pair_rows as plan

    wb = load_workbook(plan.BOOK, data_only=True)
    ws = wb['상하의 조합']
    grid, head, col, last = plan._sheet(ws)
    families = {spec['prototype']: [spec['cells']['종류']]
                for spec in plan.NEW_ITEMS
                if spec['cells']['종류'] in ('와이드 슬랙스', '코듀로이 팬츠')}
    split = {name for names in families.values() for name in names}
    for row in range(last, head, -1):
        if ws.cell(row, col['하의']).value in split:
            ws.delete_rows(row)
    ids = plan._item_ids()
    for name in split:
        ids.setdefault(plan.FLEECE[name], f'I{max(int(v[1:]) for v in ids.values()) + 1}')
    monkeypatch.setattr(plan, '_item_ids', lambda: ids)
    monkeypatch.setattr(plan, 'load_workbook', lambda *args, **kwargs: wb)
    ops = [op for op in plan.plan(families) if op['sheet'] == ws.title]
    values = {op['cell']: op['value'] for op in ops if op['op'] == 'set'}
    copies = [op for op in ops if op['op'] == 'copy_row']
    assert copies
    for op in copies:
        src, dst = op['src'], op['dst']
        old = ws.cell(src, col['하의']).value
        bottom = values[f'{get_column_letter(col["하의"])}{dst}']
        original = ws.cell(src, col[plan.FLEECE_COL]).value
        cell = f'{get_column_letter(col[plan.FLEECE_COL])}{dst}'
        expected = original.replace(plan.FLEECE[old], plan.FLEECE[bottom]) if original else original
        assert values.get(cell, original) == expected
    wb.close()
