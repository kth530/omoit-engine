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

from . import sheet

SRC = "data/source/02_outfit_combos.xlsx"

# 엑셀이 고쳐지면 지울 임시 정규화 (checks에서 경고로 알린다)
FIX_LAYER_INNER = "후드 집업 (+기모)"          # → 후드 집업 · 기모 후드 집업
FIX_LAYER_INNER_AS = ["후드 집업", "기모 후드 집업"]
FIX_ACC_NAME = {"히트텍": "히트텍 · 발열 내의"}  # 01 '아이템 속성'의 이름


def convert(warn=None) -> dict[str, dict]:
    wb = sheet.load(SRC)
    warn = warn or (lambda *a, **k: None)
    return {
        "02_style_fit": _style_fit(wb),
        "02_item_styles": _item_styles(wb),
        "02_pairs": _pairs(wb),
        "02_exclusions": _exclusions(wb),
        "02_outer_fit": _outer_fit(wb),
        "02_outer_layer": _outer_layer(wb, warn),
        "02_shoes": _shoes(wb),
        "02_acc_rules": _acc_rules(wb, warn),
        "02_color_slots": _color_slots(wb),
    }


def _style_cols(idx: dict[str, int]) -> dict[str, int]:
    """'상하의가 캐주얼' 꼴 열 → {스타일 이름: 열 번호}."""
    out = {}
    for name, col in idx.items():
        if name.startswith("상하의가 "):
            out[name[len("상하의가 "):]] = col
    return out


# ------------------------------------------------------------- 스타일 궁합

def _style_fit(wb) -> dict:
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


# ------------------------------------------------------------ 아이템 스타일

def _item_styles(wb) -> dict:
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

def _outer_layer(wb, warn) -> dict:
    table = sheet.rows(wb, "아우터 두 겹")
    head, idx = sheet.find_header(table, "ID")
    idx = sheet.drop_review(idx)

    out, normalized = [], []
    for row in table[head + 1:]:
        layer_id = sheet.pick_text(row, idx, "ID")
        if not layer_id.startswith("L"):
            continue
        inner = sheet.pick(row, idx, "속 아우터 (안)")
        base = {
            "id": layer_id,
            "outer": sheet.pick(row, idx, "겉 아우터 (밖)"),
            "clo_ref": sheet.pick(row, idx, "두 겹 따뜻함 (참고)"),
            "style_fit": sheet.pick(row, idx, "스타일 궁합 (자동)"),
            "grade": sheet.pick(row, idx, "등급 (기본/가능/빼기)"),
            "reason": sheet.pick(row, idx, "근거"),
        }
        if inner == FIX_LAYER_INNER:
            # 임시 정규화: 한 줄이 아이템 두 개를 가리킨다 (01에 '후드 집업 (+기모)'라는 이름은 없다)
            normalized.append(layer_id)
            for name in FIX_LAYER_INNER_AS:
                out.append({**base, "inner": name, "_normalized_from": inner})
        else:
            out.append({**base, "inner": inner})

    if normalized:
        warn("B1", f"02 '아우터 두 겹' {len(normalized)}줄({normalized[0]}~{normalized[-1]})의 "
                   f"속 아우터 {FIX_LAYER_INNER!r}를 {FIX_LAYER_INNER_AS}로 펼쳤다 "
                   f"— 엑셀을 고치면 이 코드를 지운다")

    return {"_sheet": "아우터 두 겹", "rows": out}


# ----------------------------------------------------------------- 신발

def _shoes(wb) -> dict:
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

def _acc_rules(wb, warn) -> dict:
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
        if name in FIX_ACC_NAME:
            warn("B2", f"02 '신발 · 소품': 소품 이름 {name!r} → {FIX_ACC_NAME[name]!r}로 "
                       f"맞췄다 (01 '아이템 속성' 이름) — 엑셀을 고치면 이 코드를 지운다")
            name = FIX_ACC_NAME[name]
        out[name] = {
            "name": name,
            "temp_rule": sheet.pick(row, idx, "붙이는 기온"),
            "rule": sheet.pick(row, idx, "규칙"),
        }
    return {"_sheet": "신발 · 소품 (소품 · 레그웨어 부분)", "entries": out}


# ---------------------------------------------------------------- 색 배치

def _color_slots(wb) -> dict:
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
