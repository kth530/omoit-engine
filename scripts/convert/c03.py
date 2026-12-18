"""03_color_pairs.xlsx → 색 목록 · 색 짝 · 조건 · 색 역할 · 레이어드

구 버전(14색 '최종 판정' 전쌍)과 신 버전(37색 '예외 조합표' + OKLCH 공식, T-112)을
모두 지원한다. 어느 쪽이든 동일한 스키마의 03_color_pairs.json을 출력한다.
"""

from __future__ import annotations

import re

from . import oklch, sheet

SRC = "data/source/03_color_pairs.xlsx"

# '상의일 때만' 처럼 한쪽만 말해도 방향이 분명한 말투
_ONE_SIDE_CLEAR = ("상의일 때만", "상의 쪽", "상의 +")


def convert(warn=None) -> dict[str, dict]:
    """03 엑셀 → 색 목록 · 색 짝 · 조건 · 색 역할. 시트를 그대로 옮긴다 (D-17 · T-112).

    v0에서 안 쓰는 조건(진하기 · 레이어드 · 아이템)도 버리지 않고 담고 `warn`으로
    몇 줄인지 알린다 — 나중에 살릴지 정해야 해서다 (T-12 · OQ-11 ~ OQ-13).
    """
    wb = sheet.load(SRC)
    warn = warn or (lambda *a, **k: None)
    colors = _colors(wb)
    names = [c["name"] for c in colors["colors"]]
    return {
        "03_colors": colors,
        "03_color_pairs": _color_pairs(wb, colors),
        "03_conditions": _conditions(wb, names, warn),
        "03_roles": _roles(wb, names, warn),
    }


# ----------------------------------------------------------------- 색 목록

def _colors(wb) -> dict:
    """'색 목록' → 색의 그룹 · 계열 · 밝기 · (선택) 웜/쿨 · OKLCH 정규화 좌표."""
    table = sheet.rows(wb, "색 목록")
    head, idx = sheet.find_header(table, "색")
    raw_rows = []
    parsed_oklch: list[oklch.ColorOKLCH] = []
    for row in table[head + 1:]:
        name = sheet.pick_text(row, idx, "색")
        if not name:
            continue
        hex_code = sheet.pick(row, idx, "HEX")
        group = sheet.pick(row, idx, "그룹")
        entry = {
            "name": name,
            "hex": hex_code,
            "group": group,
            "family": sheet.pick(row, idx, "계열"),
            "lightness": sheet.pick(row, idx, "밝기"),
        }
        if "웜/쿨" in idx:
            entry["warm_cool"] = sheet.pick(row, idx, "웜/쿨")
        if "역할" in idx:
            entry["role"] = sheet.pick(row, idx, "역할")
        raw_rows.append(entry)
        if oklch.is_valid_hex(hex_code):
            parsed_oklch.append(oklch.hex_to_oklch(name, hex_code, group or ""))

    normalized = {c.name: c for c in oklch.normalize_palette(parsed_oklch)}
    for entry in raw_rows:
        c = normalized.get(entry["name"])
        if c is not None:
            entry["oklch"] = {
                "L": round(c.L, 4),
                "C": round(c.C, 4),
                "H": round(c.H, 1),
                "L_norm": round(c.L_norm, 4),
            }
    return {"_sheet": "색 목록", "colors": raw_rows}


# ---------------------------------------------------------------- 색 짝 전개

def _read_exceptions(wb) -> list[dict]:
    """신규 '예외 조합표' 시트를 읽는다 (T-55)."""
    table = sheet.rows(wb, "예외 조합표")
    head, idx = sheet.find_header(table, "색 1")
    out = []
    for row in table[head + 1:]:
        a = sheet.pick(row, idx, "색 1")
        b = sheet.pick(row, idx, "색 2")
        if not a or not b:
            continue
        grade = sheet.pick(row, idx, "판정") or sheet.pick(row, idx, "최종 판정")
        reason = (sheet.pick(row, idx, "이유")
                  or sheet.pick(row, idx, "근거")
                  or sheet.pick(row, idx, "합의 메모"))
        out.append({
            "color_a": a,
            "color_b": b,
            "grade": grade,
            "reason": reason,
            "source": sheet.pick(row, idx, "출처") or sheet.pick(row, idx, "합의"),
        })
    return out


def _color_pairs_from_formula(wb, colors_data: dict) -> dict:
    """'색 목록'의 OKLCH 정규화 공식으로 전쌍을 생성하고 '예외 조합표'로 덮어쓴다 (T-55)."""
    exceptions = _read_exceptions(wb)
    exc_map = {frozenset({e["color_a"], e["color_b"]}): e for e in exceptions}

    palette = [
        oklch.hex_to_oklch(c["name"], c["hex"], c.get("group") or "")
        for c in colors_data["colors"]
        if oklch.is_valid_hex(c.get("hex"))
    ]
    by_name = {c.name: c for c in oklch.normalize_palette(palette)}
    ordered_names = [c["name"] for c in colors_data["colors"] if c["name"] in by_name]

    pairs = []
    no = 1
    for i, a in enumerate(ordered_names):
        for b in ordered_names[i + 1:]:
            exc = exc_map.get(frozenset({a, b}))
            if exc is not None:
                grade = exc["grade"]
                decided_by = "예외 표"
                memo = exc["reason"]
            else:
                grade, memo = oklch.predict_grade(by_name[a], by_name[b])
                decided_by = "공식 (OKLCH)"
            pairs.append({
                "no": no,
                "color_a": a,
                "color_b": b,
                "grade": grade,
                "decided_by": decided_by,
                "conditions_text": None,
                "agreement_memo": memo,
            })
            no += 1

    by_pair = {}
    for p in pairs:
        for key in (f"{p['color_a']}|{p['color_b']}", f"{p['color_b']}|{p['color_a']}"):
            by_pair[key] = p["grade"]

    # T-56: (성별 × 계절) 6개 문맥별 전쌍 판정 (예외 조합표 반영)
    by_context: dict[str, dict[str, str]] = {}
    for sex in ("남성", "여성"):
        for season in ("봄·가을", "여름", "겨울"):
            ctx_map: dict[str, str] = {}
            for i, a in enumerate(ordered_names):
                for b in ordered_names[i + 1:]:
                    exc = exc_map.get(frozenset({a, b}))
                    if exc is not None:
                        grade = exc["grade"]
                    else:
                        grade, _memo = oklch.predict_grade(
                            by_name[a], by_name[b], sex=sex, season=season
                        )
                    ctx_map[f"{a}|{b}"] = grade
                    ctx_map[f"{b}|{a}"] = grade
            by_context[f"{sex}|{season}"] = ctx_map

    return {
        "_sheet": "예외 조합표 + OKLCH 공식",
        "_by_pair_note": "'색1|색2' 두 방향 모두 같은 판정 (표가 대칭). 방향 조건은 03_conditions에 있다.",
        "pairs": pairs,
        "by_pair": by_pair,
        "by_context": by_context,
        "_exceptions": exceptions,
    }


def _color_pairs(wb, colors_data: dict) -> dict:
    """신규 '예외 조합표'가 있으면 OKLCH 공식 + 예외표로 전개하고, 없으면 구 '최종 판정'을 읽는다."""
    if "예외 조합표" in wb.sheetnames:
        return _color_pairs_from_formula(wb, colors_data)

    table = sheet.rows(wb, "최종 판정")
    head, idx = sheet.find_header(table, "No")
    pairs = []
    for row in table[head + 1:]:
        no = sheet.pick(row, idx, "No")
        if not isinstance(no, (int, float)):
            continue
        pairs.append({
            "no": int(no),
            "color_a": sheet.pick(row, idx, "색 1"),
            "color_b": sheet.pick(row, idx, "색 2"),
            "grade": sheet.pick(row, idx, "최종 판정"),
            "decided_by": sheet.pick(row, idx, "정해진 방식"),
            "conditions_text": sheet.pick(row, idx, "붙는 조건"),
            "agreement_memo": sheet.pick(row, idx, "합의 메모"),
        })

    by_pair = {}
    for p in pairs:
        for key in (f"{p['color_a']}|{p['color_b']}", f"{p['color_b']}|{p['color_a']}"):
            by_pair[key] = p["grade"]

    return {
        "_sheet": "최종 판정",
        "_by_pair_note": "'색1|색2' 두 방향 모두 같은 판정 (표가 대칭). 방향 조건은 03_conditions에 있다.",
        "pairs": pairs,
        "by_pair": by_pair,
    }


# -------------------------------------------------------------------- 조건

def _parse_direction(text: str, color_a: str, color_b: str) -> tuple[dict | None, str]:
    """'버건디 상의 + 차콜 하의' → ({'top': '버건디', 'bottom': '차콜'}, 'ok')

    확실하지 않으면 (None, 이유)를 돌려준다.
    """
    pair = (color_a, color_b)
    # '하늘 셔츠 상의' 처럼 색과 상의 · 하의 사이에 아이템 이름이 한 마디 끼기도 한다
    def says(color: str, side: str) -> bool:
        """문장이 '<색> (아이템) <상의|하의>'라고 말하고 있나."""
        return re.search(rf"{re.escape(color)}(?:\s*\S{{1,4}})?\s*{side}", text) is not None

    tops = [c for c in pair if says(c, "상의")]
    bottoms = [c for c in pair if says(c, "하의")]

    if len(tops) == 1 and len(bottoms) == 1 and tops[0] != bottoms[0]:
        return {"top": tops[0], "bottom": bottoms[0]}, "ok"

    if len(tops) == 1 and not bottoms:
        if any(mark in text for mark in _ONE_SIDE_CLEAR):
            other = color_b if tops[0] == color_a else color_a
            return {"top": tops[0], "bottom": other}, "ok"
        return None, "한쪽만 말하고 말투가 분명하지 않음"

    if not tops and not bottoms:
        return None, "문장에 '색 + 상의/하의' 꼴이 없음"
    return None, "상의 · 하의가 겹치거나 둘 다 잡힘"


def _conditions(wb, names: list[str], warn) -> dict:
    """'조건' 시트 → 색 쌍에 붙은 조건. v0은 '방향'만 쓴다 (T-12).

    방향을 문장에서 못 읽은 줄은 경고(C5)로 남기고 engine/config.py의
    COLOR_DIRECTION_OVERRIDE가 손으로 정한 값을 쓴다 (T-14).
    """
    table = sheet.rows(wb, "조건")
    head, idx = sheet.find_header(table, "종류")

    rows_out = []
    unparsed = []
    for row in table[head + 1:]:
        kind = sheet.pick_text(row, idx, "종류")
        a = sheet.pick(row, idx, "색 1")
        b = sheet.pick(row, idx, "색 2")
        if kind not in ("방향", "레이어드", "진하기", "아이템") or not a or not b:
            continue  # 표 아래 출처 메모 줄
        text = sheet.pick_text(row, idx, "조건")
        entry = {
            "kind": kind,
            "color_a": a,
            "color_b": b,
            "text": text,
            "source": sheet.pick(row, idx, "출처"),
            "grade": sheet.pick(row, idx, "최종 판정"),
        }
        if kind == "방향":
            side, why = _parse_direction(text, a, b)
            entry["side"] = side
            if side is None:
                entry["confirm_needed"] = why
                unparsed.append(f"{a}–{b}: {text!r} ({why})")
        rows_out.append(entry)

    if unparsed:
        warn("C5", f"03 '조건' 방향 {len(unparsed)}줄에서 상의 · 하의를 못 읽었다 "
                   f"→ docs/color_direction_draft.md에서 확인 필요: " + " / ".join(unparsed))

    deferred = [e for e in rows_out if e["kind"] in ("진하기", "아이템", "레이어드")]
    if deferred:
        from collections import Counter
        counts = Counter(e["kind"] for e in deferred)
        warn("C4", "03 '조건' 중 v0에서 쓰지 않는 종류: "
                   + " · ".join(f"{k} {v}줄" for k, v in counts.items())
                   + " (OPEN_QUESTIONS OQ-11 ~ OQ-13)")

    return {
        "_sheet": "조건",
        "_note": "한 색 쌍에 여러 줄이 있을 수 있다. 같은 쌍에 둘 다 있으면 출처 '합의'가 우선 (시트 맨 아래).",
        "source_priority": ["합의", "태현·장원", "태현", "장원", "장원 (충돌 확인)"],
        "rows": rows_out,
    }


# ------------------------------------------------------- 색 역할 · 레이어드

def _roles(wb, names: list[str], warn) -> dict:
    """'색 역할 · 레이어드' → 칸별 색 역할(A표)과 레이어드 짝(B표).

    B표는 상태가 '근거 충분'인 7줄만 v0에서 쓴다 (03 '안내' · OQ-12). 나머지는
    담아만 두고 경고(C1 ~ C3)로 몇 줄인지 알린다.
    """
    table = sheet.rows(wb, "색 역할 · 레이어드")

    # A. 색 역할
    head_a, idx_a = sheet.find_header(table, "스냅 메인")
    roles = []
    for row in table[head_a + 1:]:
        name = sheet.pick_text(row, idx_a, "색")
        if not name:
            break
        roles.append({
            "color": name,
            "snap_main": sheet.pick(row, idx_a, "스냅 메인"),
            "snap_inner": sheet.pick(row, idx_a, "스냅 이너·레이어"),
            "snap_shoes": sheet.pick(row, idx_a, "스냅 신발"),
            "snap_hat": sheet.pick(row, idx_a, "스냅 모자"),
            "role": sheet.pick(row, idx_a, "역할"),
            "source": sheet.pick(row, idx_a, "근거"),
        })

    # B. 레이어드 조합
    start = next(i for i, row in enumerate(table)
                 if sheet.text(row[0]) == "메인 색" and i > head_a)
    idx_b = sheet.header_index(table[start])
    layering = []
    odd_main, odd_over = [], []
    for row in table[start + 1:]:
        main = sheet.pick_text(row, idx_b, "메인 색")
        if not main:
            continue
        over = sheet.pick(row, idx_b, "겹치는 색")
        entry = {
            "main": main,
            "over": over,
            "status": sheet.pick(row, idx_b, "상태"),
            "source": sheet.pick(row, idx_b, "근거"),
        }
        if main not in names:
            entry["main_is_plain_color"] = False
            odd_main.append(main)
        if over is not None and over not in names:
            entry["over_is_plain_color"] = False
            odd_over.append(over)
        layering.append(entry)

    if odd_main:
        warn("C2", f"03 '색 역할 · 레이어드' B표 메인 색 {len(odd_main)}줄이 색 목록에 없는 이름이다: "
                   + " · ".join(sorted(set(odd_main))))
    if odd_over:
        warn("C3", f"03 '색 역할 · 레이어드' B표 겹치는 색 {len(odd_over)}줄이 색 목록에 없는 이름이다: "
                   + " · ".join(sorted(set(odd_over))))

    from collections import Counter
    status = Counter(e["status"] for e in layering)
    warn("C1", "03 '색 역할 · 레이어드' B표 상태: "
               + " · ".join(f"{k} {v}줄" for k, v in status.items())
               + " — 03 '안내'대로 v0은 '근거 충분'만 쓴다")

    return {
        "_sheet": "색 역할 · 레이어드",
        "_note": "B표 상태: 근거 충분 / 방향 확인 필요 / 안 됨 / 스냅만. "
                 "03 '안내'의 '칸별 규칙'대로 메인 + 이너·레이어는 '근거 충분'만 허용.",
        "roles": roles,
        "layering": layering,
    }
