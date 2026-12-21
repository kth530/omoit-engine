"""01_weather_items.xlsx → 01_items · 01_temp_bands · 01_params · 01_messages

**주력 색 · 보조 색은 여기 없다** — 2026-12-18 회의 B안(T-125)에서 05_item_colors.xlsx로
갈라냈다. 아이템 ID로 연결하며, 읽는 곳은 `convert/c05.py`다.

변환하지 않는 시트와 이유:
- 목록       : '코디 계산기' 드롭다운용이고 불완전하다 (뷔스티에 · 니트 베스트 누락,
               상의와 원피스가 한 열, 신발 · 모자 · 레그웨어 열 없음). 아이템 목록은 '아이템 속성'이 원본.
- 코디 계산기 : 사람이 손으로 돌려보는 시식용.
- 계산        : '기온별 후보'를 만드는 중간 수식 시트.
- 무신사 근거 : 05의 주력 · 보조 색과 이 표의 기모 · 린넨·쿨 버전을 정한 판매 데이터 (근거 자료).
"""

from __future__ import annotations

from . import sheet

SRC = "data/source/01_weather_items.xlsx"


def convert(warn=None) -> dict[str, dict]:
    """01 엑셀 → {파일 이름: 내용} (data/build에 그대로 쓰인다).

    시트를 **있는 그대로** 옮긴다 (D-17) — 엑셀과 다른 결정은 engine/config.py에서
    적용한다. `warn`은 01에서 쓸 일이 없어 받기만 한다 (다른 변환과 모양을 맞춤).
    """
    wb = sheet.load(SRC)
    return {
        "01_items": _items(wb),
        "01_params": _params(wb),
        "01_temp_bands": _temp_bands(wb),
        "01_messages": _messages(wb),
    }


# ---------------------------------------------------------------- 아이템 속성

def _items(wb) -> dict:
    """'아이템 속성' 시트 → 아이템 109개 (기온 · clo · 성별 · 검색어 — 색은 05에 있다)."""
    table = sheet.rows(wb, "아이템 속성")
    head, idx = sheet.find_header(table, "ID")
    idx = sheet.drop_review(idx)

    items: dict[str, dict] = {}
    order: list[str] = []
    for row in table[head + 1:]:
        item_id = sheet.pick_text(row, idx, "ID")
        if not item_id.startswith("I"):
            continue
        items[item_id] = {
            "id": item_id,
            "slot": sheet.pick(row, idx, "칸"),
            "name": sheet.pick(row, idx, "종류"),
            "display_label": sheet.pick(row, idx, "표시 이름"),
            "thickness": sheet.pick(row, idx, "두께"),
            "temp_min": sheet.pick(row, idx, "최저℃"),
            "temp_max": sheet.pick(row, idx, "최고℃"),
            "tier2_range_text": sheet.pick(row, idx, "2순위까지 포함하면"),
            "layer": sheet.pick(row, idx, "겹쳐 입기"),
            "clo": sheet.pick(row, idx, "따뜻함 점수(clo)"),
            "clo_level": sheet.pick(row, idx, "따뜻함 단계"),
            "cool_delta": sheet.pick(row, idx, "린넨·쿨 버전"),
            "basic": sheet.pick(row, idx, "기본템"),
            "drop_when_wet": sheet.pick(row, idx, "비·눈 오는 날 빼기"),
            "sex": sheet.pick(row, idx, "성별"),
            "search": sheet.pick(row, idx, "검색어"),
            "search_variants": sheet.split_list(sheet.pick(row, idx, "검색어 변형")),
            "cool_search": sheet.pick(row, idx, "쿨 버전 검색어"),
            "cool_label": sheet.pick(row, idx, "쿨 버전 표기"),
            "clo_source": sheet.pick(row, idx, "점수 출처"),
            "memo": sheet.pick(row, idx, "메모"),
            # X면 추천 후보에서 뺀다 (표에는 남겨 둔다 — T-58 ⑫). 빈 칸은 O로 본다.
            "use": (sheet.pick_text(row, idx, "추천에 쓰기") or "O").upper() != "X",
            # OQ-20 · T-66: 비슷해서 같이 막아야 하는 아이템 묶음 (빈칸 = 없음)
            "bundle": sheet.pick(row, idx, "묶음"),
            # T-86: 열이 없는 이전 자료·빈칸은 일반 후보 경로를 유지한다.
            "separate_budget": sheet.pick_text(row, idx, "별도 후보 예산").upper() == "O",
            "recipe_only": sheet.pick_text(row, idx, "추가 코디 전용").upper() == "O",
            "alternative_card": sheet.pick(row, idx, "대안 전용 카드"),
            "main_outer_card": sheet.pick(row, idx, "대표 보강 카드"),
            "main_top_card": sheet.pick(row, idx, "대표 상의 보강 카드"),
            "main_top_min_temp": sheet.pick(row, idx, "대표 적용 낮 최고 하한"),
            "alternative_diversity_slots": sheet.split_list(sheet.pick(row, idx, "대안 다양성 칸")),
            "base_tee": sheet.pick(row, idx, "기본 속티"),
            "base_tee_when": sheet.pick(row, idx, "속티 적용 조건"),
            "base_tee_color": sheet.pick(row, idx, "기본 속티 색"),
            "keep_as_base_tee": sheet.pick_text(row, idx, "기본 속티로 유지").upper() == "O",
            "hood_type": sheet.pick(row, idx, "후드 형태"),
            # T-128: 같은 옷을 모양별로 나눈 것이면 원형의 **아이템 ID**. 빈칸이거나
            # 열이 없는 이전 자료는 가문이 없다 (동점 순서가 지금과 같다).
            "split_parent": sheet.pick(row, idx, "세분화 원형"),
            "shoe_parent": sheet.pick(row, idx, "기준 신발"),
            "post_shoe_only": sheet.pick_text(row, idx, "선택 후 신발 전용").upper() == "O",
            "shoe_use": sheet.pick(row, idx, "신발 용도"),
            "shoe_height": sheet.pick(row, idx, "신발 높이"),
            "shoe_form": sheet.pick(row, idx, "신발 형태"),
            "shoe_material": sheet.pick(row, idx, "신발 소재"),
        }
        order.append(item_id)

    return {"_sheet": "아이템 속성", "order": order, "items": items}


# ------------------------------------------------------- 기온별 후보 좌상단 값

# 좌상단 설정 칸: (A열 라벨, 내보낼 키)
_PARAM_LABELS = {
    "2순위: 최저보다 추운 날까지 (℃)": "tier2_colder",
    "2순위: 최고보다 더운 날까지 (℃)": "tier2_hotter",
    "따뜻함 여유: 추운 쪽 (clo)": "target_margin_cold",
    "따뜻함 여유: 더운 쪽 (clo)": "target_margin_hot",
    "기모 버전 후보 추가 범위 (℃)": "fleece_extra_colder",
    "린넨·쿨 버전 후보 추가 범위 (℃)": "cool_extra_hotter",
    "기모를 같이 보여줄 기온 (℃ 이하)": "fleece_show_at_or_below",
    "린넨·쿨을 같이 보여줄 기온 (℃ 이상)": "cool_show_at_or_above",
}


def _params(wb) -> dict:
    """'기온별 후보' 왼쪽 위 설정값 → 2순위 폭 · 기모 · 린넨 추가 범위 등.

    1단계가 후보를 거를 때 쓰는 숫자다. 코드에 적지 않고 여기서 읽는다 (AGENTS 3번).
    """
    table = sheet.rows(wb, "기온별 후보")
    out: dict[str, dict] = {}
    for row in table[:8]:
        label = sheet.text(row[0]) if row else ""
        key = _PARAM_LABELS.get(label)
        if key is None:
            continue
        out[key] = {"value": sheet.cell(row[2]), "label": label, "note": sheet.cell(row[3])}
    missing = sorted(set(_PARAM_LABELS.values()) - set(out))
    if missing:
        raise KeyError(f"01 '기온별 후보' 좌상단 설정 칸을 못 찾았다: {missing}")
    return {"_sheet": "기온별 후보 (좌상단 설정 칸)", "params": out}


# ------------------------------------------------------------- 기온별 후보 표

# 시트가 적어 둔 후보 목록 → _listed 하위에 대조용으로만 담는다.
# 엔진은 '아이템 속성'에서 다시 계산한다 (01 '기온별 후보' 23~27℃ 아우터에서
# 볼레로(17~27℃)가 빠져 있어, 시트 목록을 그대로 믿으면 아이템이 조용히 사라진다).
_LISTED_COLS = {
    "아우터 후보": "outer",
    "상의 후보": "top",
    "원피스 후보": "dress",
    "하의 후보": "bottom",
    "레그웨어": "legwear",
    "신발 후보": "shoes",
    "안에 받쳐 입기": "inner",
    "위에 겹쳐 입기": "over",
    "소품": "acc",
    "2순위 후보 (조금 벗어나지만 입을 만함)": "tier2",
    "기모 버전 후보": "fleece",
    "린넨·쿨 버전 후보": "cool",
}


def _temp_bands(wb) -> dict:
    """'기온별 후보' 11줄 → 기온 구간 (목표 clo · 실내 상한 · 아우터 필요도).

    시트의 후보 목록(`_listed`)도 같이 담아 두는데, 엔진은 그 목록을 쓰지 않고
    '아이템 속성'에서 다시 계산해 **대조만** 한다 (engine-design 6장 · 경고 B3).
    """
    table = sheet.rows(wb, "기온별 후보")
    head, idx = sheet.find_header(table, "기온", limit=12)
    idx = sheet.drop_review(idx)

    bands = []
    for row in table[head + 1:]:
        label = sheet.pick_text(row, idx, "기온")
        lo = sheet.pick(row, idx, "최저℃")
        hi = sheet.pick(row, idx, "최고℃")
        if not label or not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
            continue  # 표 아래 메모 줄
        bands.append({
            "label": label,
            "temp_min": lo,
            "temp_max": hi,
            "outer_need": sheet.pick(row, idx, "아우터"),
            "layering_advised": sheet.pick(row, idx, "겹쳐 입기 권장"),
            "target_temp": sheet.pick(row, idx, "목표 계산용 기온"),
            "outdoor_need_clo": sheet.pick(row, idx, "밖에서 필요한 따뜻함"),
            "target_clo_min": sheet.pick(row, idx, "목표 따뜻함 최저"),
            "target_clo_max": sheet.pick(row, idx, "목표 따뜻함 최고"),
            "indoor_clo_max": sheet.pick(row, idx, "실내 최대 따뜻함"),
            "example_clo": sheet.pick(row, idx, "예시 코디 따뜻함"),
            "memo": sheet.pick(row, idx, "메모"),
            "_listed": {
                key: sheet.split_list(sheet.pick(row, idx, col))
                for col, key in _LISTED_COLS.items()
            },
        })

    return {
        "_sheet": "기온별 후보",
        "_listed_note": "_listed는 시트가 적어 둔 후보 목록. 엔진은 쓰지 않고 검사에서 대조만 한다.",
        "bands": bands,
    }


# --------------------------------------------------------------- 안내 메시지

def _messages(wb) -> dict:
    """'안내 메시지' 시트 → M1~M9와 '많이 추움' 기준값.

    기준값(히트텍 clo)은 표 아래에 따로 적혀 있어 M으로 시작하는 줄과 나눠 읽는다.
    """
    table = sheet.rows(wb, "안내 메시지")
    head, idx = sheet.find_header(table, "코드")
    idx = sheet.drop_review(idx)

    messages = []
    very_cold_gap = None
    for row in table[head + 1:]:
        code = sheet.pick_text(row, idx, "코드")
        if code.startswith("M"):
            messages.append({
                "code": code,
                "case": sheet.pick(row, idx, "상황"),
                "condition": sheet.pick(row, idx, "엔진 조건"),
                "text": sheet.pick(row, idx, "메시지 문구"),
                "note": sheet.pick(row, idx, "비고"),
            })
            continue
        # 표 아래 '많이 추움' 기준 줄: 값이 '엔진 조건' 다음 열에 있다
        if sheet.pick_text(row, idx, "상황") == "'많이 추움' 기준":
            for value in reversed(row):
                if isinstance(value, (int, float)):
                    very_cold_gap = value
                    break

    if very_cold_gap is None:
        raise KeyError("01 '안내 메시지'의 '많이 추움' 기준 값을 못 찾았다")

    return {
        "_sheet": "안내 메시지",
        "join": " / ",  # 여러 개가 겹치면 이 문자로 이어서 보여준다 (시트 2행)
        "very_cold_gap_clo": very_cold_gap,
        "messages": messages,
    }
