"""02_outfit_combos.xlsx → 스타일 궁합 · 아이템 스타일 · 상하의 조합 · 아우터 · 신발 · 소품 · 색 배치

이 변환은 엑셀을 **있는 그대로** 옮긴다. 엑셀과 다른 결정(DECISIONS D-08 ~ D-11)은
여기서 지우거나 덮어쓰지 않고 engine/config.py에서 적용한다:
- D-08 R8 신발 색 추가       → '색 배치' R8 문구 그대로 둔다
- D-09 반바지 + 부츠 무시     → '같이 못 입는 조합' 줄과 '신발 · 소품' 부츠 예외를 그대로 둔다
- D-10 스타킹 자동 붙임 안 함 → '신발 · 소품' 스타킹 규칙 문구 그대로 둔다
- D-11 장갑 · 볼캡 · 히트텍    → 규칙 문구 그대로 둔다

변환하지 않는 시트:
- 스타일 궁합 검수 : 85쌍 검수 기록. '방향 조건' 메모 14건만 _direction_memo로 남긴다 (엔진 미사용).
"""

from __future__ import annotations

from engine.outfit import ACC_TEMP_FORMS, acc_temp_readable

from . import sheet

SRC = "data/source/02_outfit_combos.xlsx"


def convert(warn=None) -> dict[str, dict]:
    """02를 읽어 JSON으로. 붙이는 기온 문구를 엔진이 읽을 수 있는지만 경고한다."""
    wb = sheet.load(SRC)
    out = {
        "02_style_fit": _style_fit(wb),
        "02_style_groups": _style_groups(wb),
        "02_item_styles": _item_styles(wb),
        "02_pairs": _pairs(wb),
        "02_exclusions": _exclusions(wb),
        "02_outer_fit": _outer_fit(wb),
        "02_outer_layer": _outer_layer(wb),
        "02_top_layer": _top_layer(wb),
        "02_outer_top": _outer_top(wb, warn),
        "02_shoes": _shoes(wb),
        "02_acc_rules": _acc_rules(wb),
        "02_color_slots": _color_slots(wb),
        "02_bottom_shoes": _bottom_shoes(wb),
        "02_additional_outfits": _additional_outfits(wb),
        "02_shoe_refinements": _shoe_refinements(wb),
        "02_shoe_choices": _shoe_choices(wb),
    }
    _check_acc_temp(out["02_acc_rules"]["entries"], warn)
    return out


def _check_acc_temp(entries: dict, warn=None) -> None:
    """붙이는 기온 문구를 엔진이 못 읽으면 경고한다.

    못 읽는 문구는 그 소품이 **아무 말 없이 안 붙는다** — 결과만 봐서는 이유를 알 수 없어
    여기서 드러낸다 (12/7). 읽는 꼴은 engine/outfit.py의 ACC_TEMP_FORMS.
    """
    if warn is None:
        return
    odd = [f"{name}: {row['temp_rule']!r}" for name, row in entries.items()
           if row.get("temp_rule") and not acc_temp_readable(row["temp_rule"])]
    if odd:
        warn("B4", "02 '신발 · 소품' 붙이는 기온을 엔진이 못 읽는다 "
                   f"(그 소품은 안 붙는다) — {' / '.join(odd)}. "
                   f"쓸 수 있는 꼴: {' · '.join(ACC_TEMP_FORMS)}")


def _style_cols(idx: dict[str, int]) -> dict[str, int]:
    """'상하의가 캐주얼' 꼴 열 → {스타일 이름: 열 번호}."""
    out = {}
    for name, col in idx.items():
        if name.startswith("상하의가 "):
            out[name[len("상하의가 "):]] = col
    return out


# ------------------------------------------------------------- 스타일 궁합

def _style_fit(wb) -> dict:
    """'스타일 궁합' 13 × 13 → 스타일 쌍 판정 (OK · 주의 · X · 남녀라 '—')."""
    table = sheet.rows(wb, "스타일 궁합")
    head, idx = sheet.find_header(table, "캐주얼")
    styles = [s for s, _ in sorted(idx.items(), key=lambda kv: kv[1])]

    matrix: dict[str, dict[str, str]] = {}
    for row in table[head + 1:]:
        name = sheet.text(row[0])
        if name not in idx:
            break  # 궁합 표 끝 (아래는 읽는 법 메모 + 스타일 목록)
        matrix[name] = {s: sheet.pick(row, idx, s) for s in styles}

    # 스타일 목록 (이름 · 공용/남성/여성 · 근거)
    head2, idx2 = sheet.find_header(table[head:], "스타일", limit=len(table))
    head2 += head
    listed = []
    for row in table[head2 + 1:]:
        name = sheet.pick_text(row, idx2, "스타일")
        if name not in idx:
            continue
        listed.append({
            "name": name,
            "group": sheet.pick(row, idx2, "구분"),
            "source": sheet.pick(row, idx2, "근거"),
        })

    return {
        "_sheet": "스타일 궁합",
        "styles": styles,
        "style_list": listed,
        "matrix": matrix,
    }


# ------------------------------------------------------- 스타일 묶음 (T-66)

def _style_groups(wb) -> dict:
    """'스타일 묶음'(13 → 7) + '묶음 궁합'(7 × 7).

    T-89: 성별별 기본 순서 열도 읽는다. 열이 없는 이전 자료는 우선 후보가 없다.
    카드에 쓰는 스타일은 묶음이고, 아이템에 붙은 스타일은 13개 그대로다 —
    아이템끼리의 궁합은 '스타일 궁합' 13 × 13으로 본다 (D-02 · D-03).
    """
    table = sheet.rows(wb, "스타일 묶음")
    head, idx = sheet.find_header(table, "묶음")
    rows, order, sexes = {}, [], {}
    for row in table[head + 1:]:
        group = sheet.pick_text(row, idx, "묶음")
        style = sheet.pick_text(row, idx, "스타일")
        if not group or not style:
            continue
        rows[style] = group
        if group not in order:
            order.append(group)
            sexes[group] = sheet.pick(row, idx, "묶음 성별")

    fit_table = sheet.rows(wb, "묶음 궁합")
    head2, idx2 = sheet.find_header(fit_table, order[0])
    names = [s for s, _ in sorted(idx2.items(), key=lambda kv: kv[1])]
    matrix: dict[str, dict[str, str]] = {}
    for row in fit_table[head2 + 1:]:
        name = sheet.text(row[0])
        if name not in idx2:
            break                      # 7 × 7 끝 (아래는 '가장 나쁜 판정' 참고 표)
        matrix[name] = {s: sheet.pick(row, idx2, s) for s in names}

    defaults = {}
    for sex in ("여성", "남성"):
        column = f"{sex} 기본 순서"
        priorities = {}
        for row in table[head + 1:]:
            value = sheet.pick(row, idx, column)
            if value is None:
                continue
            group = sheet.pick_text(row, idx, "묶음")
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or value <= 0 or int(value) != value or group not in order):
                raise ValueError(f"02 스타일 묶음 {column}: 양의 정수와 묶음이 필요하다")
            if group in priorities or value in priorities.values():
                raise ValueError(f"02 스타일 묶음 {column}: 묶음·순서는 중복할 수 없다")
            if sexes[group] not in ("공용", sex):
                raise ValueError(f"02 스타일 묶음 {column}: {group} 성별이 맞지 않는다")
            priorities[group] = int(value)
        defaults[sex] = sorted(priorities, key=priorities.get)

    return {"_sheet": "스타일 묶음 · 묶음 궁합", "groups": order,
            "group_of": rows, "group_sex": sexes, "matrix": matrix,
            "default_card_candidates": defaults}


# ------------------------------------------------------------ 아이템 스타일

def _item_styles(wb) -> dict:
    """'아이템 스타일' → 아이템마다 붙은 스타일 목록 (D-02의 13개)."""
    table = sheet.rows(wb, "아이템 스타일")
    head, idx = sheet.find_header(table, "ID")
    idx = sheet.drop_review(idx)

    out = {}
    for row in table[head + 1:]:
        item_id = sheet.pick_text(row, idx, "ID")
        if not item_id.startswith("I"):
            continue
        out[item_id] = {
            "id": item_id,
            "slot": sheet.pick(row, idx, "칸"),
            "name": sheet.pick(row, idx, "아이템"),
            "sex": sheet.pick(row, idx, "성별"),
            "styles": sheet.split_list(sheet.pick(row, idx, "전체 스타일 (엔진이 씀)")),
            "open_memo": sheet.pick(row, idx, "논의 (반영 안 함)"),
        }
    return {"_sheet": "아이템 스타일", "items": out}


# ------------------------------------------------------------- 상하의 조합

def _pairs(wb) -> dict:
    """'상하의 조합' → 조합 ID별 상의 · 하의 · 등급(기본 · 가능 · 빼기) · 기모 짝."""
    table = sheet.rows(wb, "상하의 조합")
    head, idx = sheet.find_header(table, "ID")
    idx = sheet.drop_review(idx)

    out = {}
    order = []
    for row in table[head + 1:]:
        pair_id = sheet.pick_text(row, idx, "ID")
        if not pair_id.startswith("C"):
            continue
        out[pair_id] = {
            "id": pair_id,
            "kind": sheet.pick(row, idx, "구분"),
            "top": sheet.pick(row, idx, "상의 (원피스)"),
            "bottom": sheet.pick(row, idx, "하의"),
            "sex": sheet.pick(row, idx, "성별"),
            "styles": sheet.split_list(sheet.pick(row, idx, "스타일")),
            "style_fit": sheet.pick(row, idx, "스타일 궁합"),
            "clo_ref": sheet.pick(row, idx, "한 벌 따뜻함 (참고)"),
            "fleece_pairs": sheet.split_list(sheet.pick(row, idx, "기모 짝")),
            "grade": sheet.pick(row, idx, "등급 (기본/가능/빼기)"),
            "tie_priority_cards": sheet.split_list(sheet.pick(row, idx, "동점 우선 카드")),
            "avoid_outers": sheet.split_list(sheet.pick(row, idx, "피할 아우터")),
            "priority_outers": sheet.split_list(sheet.pick(row, idx, "동점 우선 아우터")),
            "outer_priority_cards": sheet.split_list(sheet.pick(row, idx, "아우터 우선 카드")),
            "reason": sheet.pick(row, idx, "근거 · 예외"),
        }
        order.append(pair_id)
    return {"_sheet": "상하의 조합", "order": order, "pairs": out}


# ---------------------------------------------------- 같이 못 입는 조합

def _exclusions(wb) -> dict:
    """판정이 있는 줄만. 빈 줄은 OPEN_QUESTIONS OQ-07대로 엔진이 무시한다."""
    table = sheet.rows(wb, "같이 못 입는 조합")
    head, idx = sheet.find_header(table, "아이템 1")

    kept, skipped = [], []
    for row in table[head + 1:]:
        a = sheet.pick(row, idx, "아이템 1")
        b = sheet.pick(row, idx, "아이템 2")
        if not a or not b:
            continue
        verdict = sheet.pick(row, idx, "판정")
        entry = {"item_a": a, "item_b": b, "verdict": verdict,
                 "reason": sheet.pick(row, idx, "이유")}
        (kept if verdict else skipped).append(entry)

    return {
        "_sheet": "같이 못 입는 조합",
        "_skipped_note": "판정이 빈 줄 (OQ-07: 엔진은 무시). 대부분 우리 아이템 목록에 없는 옷.",
        "pairs": kept,
        "_skipped": skipped,
    }


# ------------------------------------------------------------ 아우터 붙이기

def _outer_fit(wb) -> dict:
    """'아우터 붙이기' → 아우터마다 스타일 궁합 · 칸 종류 · 같이 못 입는 예외.

    칸 종류(`slot_kind`)로 겉 아우터 · 속 아우터 · 덧입기 · 이너를 구분한다 — 3단계가
    이 값으로 어디에 넣을지 정한다.
    """
    table = sheet.rows(wb, "아우터 붙이기")
    head, idx = sheet.find_header(table, "아우터 · 덧입기")
    idx = sheet.drop_review(idx)
    style_cols = _style_cols(idx)

    out = {}
    for row in table[head + 1:]:
        name = sheet.pick_text(row, idx, "아우터 · 덧입기")
        if not name:
            continue
        out[name] = {
            "name": name,
            "slot_kind": sheet.pick(row, idx, "칸"),
            "styles": sheet.split_list(sheet.pick(row, idx, "아우터 스타일")),
            "fit": {s: sheet.pick(row, idx, f"상하의가 {s}") for s in style_cols},
            "exceptions": _exception_text(sheet.pick(row, idx, "예외 (같이 못 입는 조합)")),
        }
    return {"_sheet": "아우터 붙이기", "entries": out}


def _exception_text(value) -> list[dict]:
    """'블레이저 = X; 슬랙스 = 주의' → [{item, verdict}, ...]"""
    if not value:
        return []
    out = []
    for part in str(value).split(";"):
        part = sheet.text(part)
        if not part:
            continue
        if "=" in part:
            item, verdict = part.split("=", 1)
            out.append({"item": sheet.text(item), "verdict": sheet.text(verdict)})
        else:
            out.append({"item": part, "verdict": None})
    return out


# ------------------------------------------------------------- 아우터 두 겹

def _outer_layer(wb) -> dict:
    """'아우터 두 겹' → (속 아우터, 겉 아우터) 쌍과 등급.

    02 v1.1부터 '후드 집업'과 '기모 후드 집업'이 표에서 따로 적혀 있다 (L23~L33 ·
    L23F~L33F) — v1까지는 한 줄이 둘을 가리켜 변환이 펼쳤다.
    """
    table = sheet.rows(wb, "아우터 두 겹")
    head, idx = sheet.find_header(table, "ID")
    idx = sheet.drop_review(idx)

    out = []
    for row in table[head + 1:]:
        layer_id = sheet.pick_text(row, idx, "ID")
        if not layer_id.startswith("L"):
            continue
        out.append({
            "id": layer_id,
            "inner": sheet.pick(row, idx, "속 아우터 (안)"),
            "outer": sheet.pick(row, idx, "겉 아우터 (밖)"),
            "clo_ref": sheet.pick(row, idx, "두 겹 따뜻함 (참고)"),
            "style_fit": sheet.pick(row, idx, "스타일 궁합 (자동)"),
            "grade": sheet.pick(row, idx, "등급 (기본/가능/빼기)"),
            "reason": sheet.pick(row, idx, "근거"),
        })

    return {"_sheet": "아우터 두 겹", "rows": out}


# ------------------------------------------------------------- 상의 두 겹

# 01에 없는 이름 — 카디건을 '잠가 입어' 상의로 쓰는 경우다 (02 v1.3 S48~S51).
# 아이템은 카디건 그대로 쓰고 `worn_as`로 상의로 입었다는 것만 남긴다.
TOP_LAYER_ALIAS = {"카디건 (잠가 입기)": ("카디건", "상의로 입음")}


def _top_layer(wb) -> dict:
    """'상의 두 겹' → (속 상의, 겉 상의) 쌍과 등급 (02 v1.3에서 생긴 시트).

    v1.2까지는 니트 베스트 · 뷔스티에가 '아우터 붙이기'의 '덧입기' 줄이었는데,
    v1.3에서 이 표의 겉 상의로 옮겨졌다 (S39~S47). 카디건은 아우터로 남고
    '카디건 (잠가 입기)'가 겉 상의로 따로 들어왔다 (S48~S51) — 01에 없는 이름이라
    `TOP_LAYER_ALIAS`로 카디건에 이어 주고 `worn_as`에 '상의로 입음'을 남긴다.
    """
    table = sheet.rows(wb, "상의 두 겹")
    head, idx = sheet.find_header(table, "ID")
    idx = sheet.drop_review(idx)

    out = []
    for row in table[head + 1:]:
        layer_id = sheet.pick_text(row, idx, "ID")
        if not layer_id.startswith("S"):
            continue
        inner = sheet.pick(row, idx, "속 상의 (안)")
        outer = sheet.pick(row, idx, "겉 상의 (밖)")
        item, worn_as = TOP_LAYER_ALIAS.get(outer, (outer, None))
        out.append({
            "id": layer_id,
            "inner": inner,
            "outer": outer,              # 표에 적힌 이름 (그대로 보여 줄 때 쓴다)
            "outer_item": item,          # 01 '아이템 속성'의 아이템 이름
            "worn_as": worn_as,          # '상의로 입음' (잠근 카디건) · 없으면 None
            "clo_ref": sheet.pick(row, idx, "두 겹 따뜻함 (참고)"),
            "style_fit": sheet.pick(row, idx, "스타일 궁합 (자동)"),
            "grade": sheet.pick(row, idx, "등급 (기본/가능/빼기)"),
            "reason": sheet.pick(row, idx, "근거"),
        })

    return {"_sheet": "상의 두 겹", "rows": out}


# -------------------------------------------------- 아우터 × 상의 · 하의

def _outer_top(wb, warn=None) -> dict:
    """'아우터 × 상의' + '아우터 × 하의' → 아우터와 같이 입는 짝의 등급 (02 v1.6 · v1.7).

    두 시트를 한 묶음으로 읽는다 — 엔진은 아우터에 붙는 상대가 상의든 하의든 같은
    방식으로 본다 (T-55). 시트가 다른 건 사람이 적을 때 헷갈리지 않기 위함이다.
    """
    out = []
    for name, partner_col in (("아우터 × 상의", "상의"), ("아우터 × 하의", "하의")):
        if name not in wb.sheetnames:
            continue
        table = sheet.rows(wb, name)
        head, idx = sheet.find_header(table, "ID")
        idx = sheet.drop_review(idx)
        for row in table[head + 1:]:
            row_id = sheet.pick_text(row, idx, "ID")
            if not row_id.startswith("O"):
                continue
            out.append({
                "id": row_id,
                "sheet": name,
                "outer": sheet.pick(row, idx, "아우터"),
                "partner": sheet.pick(row, idx, partner_col),
                "slot": "하의" if partner_col == "하의" else "상의",
                "condition": sheet.pick(row, idx, "조건"),
                "grade": sheet.pick(row, idx, "등급 (기본/가능/빼기)"),
                "reason": sheet.pick(row, idx, "근거"),
            })
    if warn is not None:
        odd = [r for r in out if r["condition"]]
        if odd:
            warn("B5", f"02 '아우터 × 상의 · 하의'의 '조건' 칸은 아직 엔진이 읽지 않는다 "
                       f"({len(odd)}줄) — 비워 두거나 엔진에 넣을지 정한다")
    return {"_sheet": "아우터 × 상의 · 아우터 × 하의", "rows": out}


# ----------------------------------------------------------------- 신발

def _shoes(wb) -> dict:
    """'신발 · 소품' 위쪽 → 신발마다 스타일 궁합 · 예외. 기본템 열은 없다 (T-18)."""
    table = sheet.rows(wb, "신발 · 소품")
    head, idx = sheet.find_header(table, "신발")
    idx = sheet.drop_review(idx)
    style_cols = _style_cols(idx)

    out = {}
    for row in table[head + 1:]:
        name = sheet.pick_text(row, idx, "신발")
        if not name:
            break  # 신발 표 끝 (아래는 빈 줄 + 소품 표)
        out[name] = {
            "name": name,
            "styles": sheet.split_list(sheet.pick(row, idx, "신발 스타일")),
            "fit": {s: sheet.pick(row, idx, f"상하의가 {s}") for s in style_cols},
            "exceptions": _exception_text(sheet.pick(row, idx, "예외")),
        }
    return {"_sheet": "신발 · 소품 (신발 부분)", "entries": out}


# ------------------------------------------------------------ 소품 · 레그웨어

def _acc_rules(wb) -> dict:
    """'신발 · 소품' 아래쪽 → 소품 · 모자 · 레그웨어의 붙이는 기온 · 규칙."""
    table = sheet.rows(wb, "신발 · 소품")
    # 아래쪽 '소품 | 붙이는 기온 | 규칙' 머리글을 찾는다
    start = next(i for i, row in enumerate(table) if sheet.text(row[0]) == "소품"
                 and sheet.text(row[1]) == "붙이는 기온")
    idx = sheet.drop_review(sheet.header_index(table[start]))

    out = {}
    for row in table[start + 1:]:
        name = sheet.pick_text(row, idx, "소품")
        if not name:
            continue
        out[name] = {
            "name": name,
            "temp_rule": sheet.pick(row, idx, "붙이는 기온"),
            "rule": sheet.pick(row, idx, "규칙"),
        }
    return {"_sheet": "신발 · 소품 (소품 · 레그웨어 부분)", "entries": out}


# ---------------------------------------------------------------- 색 배치

def _color_slots(wb) -> dict:
    """'색 배치' → 칸마다 허용 색 · 색 역할, 그리고 한 벌 색 규칙 R1~R9."""
    table = sheet.rows(wb, "색 배치")
    head, idx = sheet.find_header(table, "칸")
    idx = sheet.drop_review(idx)

    slots = []
    for row in table[head + 1:]:
        name = sheet.pick_text(row, idx, "칸")
        if not name or name == "규칙":
            break
        slots.append({
            "slot": name,
            "color_role": sheet.pick(row, idx, "쓰는 색 역할"),
            "colors_text": sheet.pick(row, idx, "색"),
            "source": sheet.pick(row, idx, "근거"),
        })

    # 아래쪽 '규칙 | 내용' 표
    start = next(i for i, row in enumerate(table) if sheet.text(row[0]) == "규칙")
    idx2 = sheet.drop_review(sheet.header_index(table[start]))
    rules = []
    for row in table[start + 1:]:
        code = sheet.pick_text(row, idx2, "규칙")
        if not code.startswith("R"):
            continue
        rules.append({
            "code": code,
            "title": sheet.pick(row, idx2, "내용"),
            "detail": sheet.cell(row[idx2["내용"] + 1]) if idx2["내용"] + 1 < len(row) else None,
            "source": sheet.pick(row, idx2, "근거"),
        })

    return {"_sheet": "색 배치", "slots": slots, "rules": rules}


# ------------------------------------------- 스타일 궁합 검수의 방향 메모 (참고)

def direction_memos(wb=None) -> list[dict]:
    """엔진은 쓰지 않는다. 스타일 궁합 표는 대칭인데 검수 메모엔 방향 의견이 있다."""
    wb = wb or sheet.load(SRC)
    table = sheet.rows(wb, "스타일 궁합 검수")
    head, idx = sheet.find_header(table, "스타일 1")
    out = []
    for row in table[head + 1:]:
        memo = sheet.pick(row, idx, "방향 조건 (태현 메모)")
        if not memo:
            continue
        out.append({
            "style_a": sheet.pick(row, idx, "스타일 1"),
            "style_b": sheet.pick(row, idx, "스타일 2"),
            "final": sheet.pick(row, idx, "최종 (v5)"),
            "memo": memo,
        })
    return out


def _bottom_shoes(wb) -> dict:
    """T-92: 하의 × 신발 표를 그대로 옮기고 이전 자료는 빈 목록으로 읽는다."""
    if "하의 × 신발" not in wb.sheetnames:
        return {"_sheet": "하의 × 신발", "rows": []}
    table = sheet.rows(wb, "하의 × 신발")
    head, idx = sheet.find_header(table, "ID")
    rows = []
    for row in table[head + 1:]:
        identifier = sheet.pick_text(row, idx, "ID")
        if not identifier:
            continue
        grade = sheet.pick(row, idx, "등급")
        if grade not in (None, "기본", "가능", "빼기"):
            raise ValueError(f"하의 × 신발 {identifier}: 알 수 없는 등급 {grade}")
        rows.append({"id": identifier, "bottom": sheet.pick(row, idx, "하의"),
                     "shoes": sheet.pick(row, idx, "신발"), "grade": grade,
                     "fit_condition": sheet.pick(row, idx, "핏 조건"),
                     "reason": sheet.pick(row, idx, "근거")})
    return {"_sheet": "하의 × 신발", "rows": rows}


def _additional_outfits(wb) -> dict:
    """T-93: 승인된 완성 코디의 구성과 적용 등급을 옮긴다."""
    if "추가 코디" not in wb.sheetnames:
        return {"_sheet": "추가 코디", "rows": []}
    table = sheet.rows(wb, "추가 코디")
    head, idx = sheet.find_header(table, "ID")
    rows = []
    for row in table[head + 1:]:
        identifier = sheet.pick_text(row, idx, "ID")
        if not identifier:
            continue
        item = {"id": identifier}
        for key, column in (("pair_id", "상하의 조합"), ("outer", "아우터"),
                            ("shoes", "신발"), ("card", "카드"),
                            ("pair_grade", "상하의 등급"), ("outer_grade", "아우터 등급"),
                            ("reason", "근거")):
            item[key] = sheet.pick(row, idx, column)
        for key in ("pair_grade", "outer_grade"):
            if item[key] not in ("기본", "가능", "빼기"):
                raise ValueError(f"추가 코디 {identifier}: {key} 등급이 필요하다")
        item["winter"] = sheet.pick_text(row, idx, "겨울 코디").upper() == "O"
        rows.append(item)
    return {"_sheet": "추가 코디", "rows": rows}


def _shoe_refinements(wb) -> dict:
    """T-99: 기준 신발＋카드별 선택 후 세분화 표를 순서대로 옮긴다."""
    if '신발 세분화' not in wb.sheetnames:
        return {'_sheet': '신발 세분화', 'rows': []}
    table = sheet.rows(wb, '신발 세분화')
    head, idx = sheet.find_header(table, 'ID')
    rows = []
    for row in table[head + 1:]:
        identifier = sheet.pick_text(row, idx, 'ID')
        if identifier:
            rows.append({'id': identifier, 'parent': sheet.pick(row, idx, '기준 신발'),
                         'card': sheet.pick(row, idx, '카드'), 'target': sheet.pick(row, idx, '세부 신발'),
                         'reason': sheet.pick(row, idx, '근거')})
    return {'_sheet': '신발 세분화', 'rows': rows}


def _shoe_choices(wb) -> dict:
    """T-108: 최종 신발 후보/코디 선호 행을 표 순서와 이름 그대로 옮긴다."""
    from engine import config

    out = {'_sheet': '신발 세부 선택', 'candidates': [], 'preferences': []}
    if out['_sheet'] not in wb.sheetnames:
        return out
    table = sheet.rows(wb, out['_sheet'])
    head, idx = sheet.find_header(table, 'ID')
    for row in table[head + 1:]:
        identifier = sheet.pick_text(row, idx, 'ID')
        if not identifier:
            continue
        item = {key: sheet.pick(row, idx, column) for key, column in (
            ('id', 'ID'), ('parent', '기준 신발'), ('card', '카드'),
            ('target', '후보 신발'), ('reason', '근거'))}
        kind = sheet.pick(row, idx, '행 구분')
        if kind == '후보':
            out['candidates'].append(item)
        elif kind == '선호':
            slots = sheet.split_list(sheet.pick(row, idx, '조건 칸'))
            if not slots or any(s not in config.SLOT_CODE for s in slots):
                raise ValueError(f'신발 세부 선택 {identifier}: 조건 칸 오류')
            item['slots'] = [config.SLOT_CODE[s] for s in slots]
            item['items'] = sheet.split_list(sheet.pick(row, idx, '조건 아이템·묶음'))
            out['preferences'].append(item)
        else:
            raise ValueError(f'신발 세부 선택 {identifier}: 행 구분 오류')
    return out
