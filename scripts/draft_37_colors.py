#!/usr/bin/env python3
"""37색 표준 팔레트 합의 문서 → 엑셀 마이그레이션 검수용 초안 생성 (T-55).

원본 엑셀(data/source/01~04_*.xlsx)을 건드리지 않고, 사람이 검수할 수 있도록
review/color37_draft/ 아래에 3개 초안 엑셀을 만든다:
1. 03_color_pairs_draft.xlsx  : 색 목록 37줄 · 예외 조합표 · 공식↔기존14색 대조 · 색 역할 A표
2. 01_items_colors_draft.xlsx : 76개 아이템 주력·보조 색 37색 계보 확장 초안
3. 04_personal_color_draft.xlsx : 4계절 × 37색 · 피부 밝기 3단계 × 37색 1차 초안

쓰는 법:
    python scripts/draft_37_colors.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from convert import oklch  # noqa: E402

DOC_XLSX = ROOT / "data" / "source" / "37색-표준-팔레트-합의-문서.xlsx"
BUILD = ROOT / "data" / "build"
OUT_DIR = ROOT / "review" / "color37_draft"

HEAD_FILL = PatternFill("solid", fgColor="D9E1F2")
NEW_FILL = PatternFill("solid", fgColor="FFF2CC")
WARN_FILL = PatternFill("solid", fgColor="FCE4D6")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# 37색의 계열 라벨 (기존 03 '색 목록' 계열 표기 유지 + 파스텔/포인트 보강)
FAMILY_BY_COLOR = {
    "흰색": "무채색",
    "아이보리": "무채색",
    "오트밀": "무채색",
    "라이트그레이": "무채색",
    "그레이": "무채색",
    "다크그레이": "무채색",
    "차콜": "무채색",
    "검정": "무채색",
    "크림": "브라운 계열",
    "베이지": "브라운 계열",
    "카멜": "브라운 계열",
    "모카": "브라운 계열",
    "브라운": "브라운 계열",
    "다크브라운": "브라운 계열",
    "올리브": "그린 계열",
    "카키": "그린 계열",
    "다크그린": "그린 계열",
    "네이비": "파랑 계열",
    "더스티블루": "파랑 계열",
    "연청": "파랑 계열",
    "중청": "파랑 계열",
    "진청": "파랑 계열",
    "흑청": "파랑 계열",
    "하늘": "파랑 계열",
    "버터옐로우": "옐로우 계열",
    "골드옐로우": "옐로우 계열",
    "라임그린": "그린 계열",
    "라이트핑크": "핑크 · 퍼플 계열",
    "로즈핑크": "핑크 · 퍼플 계열",
    "라벤더": "핑크 · 퍼플 계열",
    "머스타드": "옐로우 계열",
    "테라코타": "오렌지 · 레드 계열",
    "브릭": "오렌지 · 레드 계열",
    "레드": "빨강 계열",
    "세룰리안블루": "파랑 계열",
    "코발트블루": "파랑 계열",
    "버건디": "빨강 계열",
}


def _read_palette() -> list[dict]:
    """'37색 팔레트' 시트를 읽어 정규화된 OKLCH 좌표까지 계산한다."""
    wb = load_workbook(DOC_XLSX, data_only=True)
    ws = wb["37색 팔레트"]
    raw = []
    parsed = []
    for row in ws.iter_rows(min_row=7, values_only=True):
        name, status, hex_code, group, lightness, warm_cool, role, note = row[2:10]
        if not name or not isinstance(hex_code, str) or not hex_code.strip().startswith("#"):
            continue
        name = str(name).strip()
        hex_code = hex_code.strip().upper()
        group = str(group).strip()
        raw.append({
            "name": name,
            "status": str(status).strip(),
            "hex": hex_code,
            "group": group,
            "family": FAMILY_BY_COLOR.get(name, "기타"),
            "lightness": str(lightness).strip(),
            "warm_cool": str(warm_cool).strip(),
            "role": str(role).strip(),
            "note": str(note or "").strip(),
        })
        parsed.append(oklch.hex_to_oklch(name, hex_code, group))

    by_name = {c.name: c for c in oklch.normalize_palette(parsed)}
    for entry in raw:
        c = by_name[entry["name"]]
        entry["oklch"] = c
    return raw


def _read_build(name: str) -> dict:
    return json.loads((BUILD / f"{name}.json").read_text(encoding="utf-8"))


def _write_sheet(ws, headers: list[str], rows: list[list], *,
                 widths: list[int] | None = None,
                 highlight_col: int | None = None,
                 highlight_val: str = "신규") -> None:
    for col, title in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.font = Font(bold=True)
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.freeze_panes = "A2"

    for r_idx, row in enumerate(rows, start=2):
        is_new = highlight_col is not None and row[highlight_col - 1] == highlight_val
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if is_new:
                cell.fill = NEW_FILL

    if widths:
        for col, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(col)].width = width


# ------------------------------------------------ 1. 03_color_pairs_draft.xlsx

def build_03_draft(palette: list[dict], out_path: Path) -> None:
    """03 색조합표 개편 초안: 색 목록 37줄 · 예외 조합표 · 공식↔기존14색 대조 · 색 역할 A표."""
    old_pairs = _read_build("03_color_pairs")
    old_roles = {r["color"]: r for r in _read_build("03_roles")["roles"]}
    by_name = {c["name"]: c for c in palette}

    wb = Workbook()

    # 시트 1: 색 목록
    ws_colors = wb.active
    ws_colors.title = "색 목록"
    color_headers = ["색", "구분", "HEX", "그룹", "계열", "밝기", "웜/쿨", "역할",
                     "OKLCH L_norm", "OKLCH C", "OKLCH H", "비고"]
    color_rows = [
        [c["name"], c["status"], c["hex"], c["group"], c["family"], c["lightness"],
         c["warm_cool"], c["role"], round(c["oklch"].L_norm, 3),
         round(c["oklch"].C, 3), round(c["oklch"].H, 1), c["note"]]
        for c in palette
    ]
    _write_sheet(ws_colors, color_headers, color_rows,
                 widths=[14, 7, 10, 9, 16, 8, 9, 16, 12, 10, 10, 42],
                 highlight_col=2)

    # 시트 2: 예외 조합표 (확정된 청청 + 기존 14색 중 공식과 2단계 이상 또는 주요 예외 후보)
    ws_exc = wb.create_sheet("예외 조합표")
    exc_headers = ["색 1", "색 2", "판정", "이유", "출처"]
    exc_rows: list[list[str]] = [
        ["연청", "진청", "도전", "청청 조합 — 명도 차가 커서 공식상 '추천'이나 초보에게 어려움 (T-55)", "합의 (확정)"],
        ["연청", "흑청", "도전", "청청 조합 — 명도 차가 커서 공식상 '추천'이나 데님 톤 매칭 주의 (T-55)", "합의 (확정)"],
    ]
    # 기존 14색 중 '금지'이거나 공식과 차이 나는 대표 후보 참고 행 추가
    for p in old_pairs["pairs"]:
        a, b, old_g = p["color_a"], p["color_b"], p["grade"]
        if a not in by_name or b not in by_name:
            continue
        pred_g, pred_reason = oklch.predict_grade(by_name[a]["oklch"], by_name[b]["oklch"])
        if old_g == "금지" and pred_g != "금지":
            exc_rows.append([a, b, old_g, f"기존 14색 '금지' 유지 검토 (공식: {pred_g} — {pred_reason})", "검수 후보"])
    _write_sheet(ws_exc, exc_headers, exc_rows, widths=[14, 14, 10, 52, 14])

    # 시트 3: 공식 ↔ 기존 14색 91쌍 대조 (검수 참고용)
    ws_cmp = wb.create_sheet("공식↔기존14색 대조")
    cmp_headers = ["색 1", "색 2", "기존 판정(14색)", "공식 판정(37색 HEX)", "일치 여부", "공식 근거"]
    cmp_rows = []
    order = {"추천": 0, "도전": 1, "보류": 2, "금지": 3}
    for p in old_pairs["pairs"]:
        a, b, old_g = p["color_a"], p["color_b"], p["grade"]
        pred_g, reason = oklch.predict_grade(by_name[a]["oklch"], by_name[b]["oklch"])
        gap = abs(order[old_g] - order[pred_g])
        status = "일치" if gap == 0 else ("1단계 차이" if gap == 1 else "2단계 이상 차이")
        cmp_rows.append([a, b, old_g, pred_g, status, reason])
    _write_sheet(ws_cmp, cmp_headers, cmp_rows, widths=[14, 14, 14, 18, 16, 44])
    for r_idx, row in enumerate(cmp_rows, start=2):
        if row[4] == "2단계 이상 차이":
            for c_idx in range(1, 7):
                ws_cmp.cell(row=r_idx, column=c_idx).fill = WARN_FILL

    # 시트 4: 색 역할 · 레이어드 A표 (37색 확장)
    ws_roles = wb.create_sheet("색 역할 A표(37색)")
    role_headers = ["색", "스냅 메인", "스냅 이너·레이어", "스냅 신발", "스냅 모자", "역할", "근거"]
    role_rows = []
    for c in palette:
        old = old_roles.get(c["name"])
        if old:
            role_name = old["role"]
            if c["group"] == "강조색" and "레이어드" not in (role_name or ""):
                role_name = "레이어드·포인트 위주"
            role_rows.append([
                c["name"], old["snap_main"], old["snap_inner"], old["snap_shoes"],
                old["snap_hat"], role_name, old["source"] or "",
            ])
        else:
            role_name = "레이어드·포인트 위주" if c["group"] == "강조색" else "메인"
            role_rows.append([c["name"], "", "", "", "", role_name, c["note"]])
    _write_sheet(ws_roles, role_headers, role_rows, widths=[14, 11, 16, 11, 11, 20, 48])

    wb.save(out_path)


# ------------------------------------------------ 2. 01_items_colors_draft.xlsx

# 계보 매핑 (확정 체크리스트 1번 · 계보 매핑 시트 기반)
def _expand_main_colors(item: dict) -> tuple[list[str], str]:
    """기존 14색 주력 색을 아이템 특성에 맞춰 23개 메인 색 범위로 확장한다(목표 5~8색)."""
    name = item["name"]
    slot = item["slot"]
    old_main = list(item["main_colors"])
    expanded: list[str] = []
    notes: list[str] = []

    is_knit_sweat = any(k in name for k in ("니트", "맨투맨", "후드", "가디건", "플리스", "터틀넥", "비니", "목도리"))
    is_chino_casual_bottom = any(k in name for k in ("치노", "코튼", "카고", "반바지", "스커트", "원피스", "슬랙스"))
    is_cargo_field = any(k in name for k in ("야상", "카고", "워크", "아노락", "바람막이"))
    is_shirt_outer = any(k in name for k in ("셔츠", "블라우스", "바람막이", "아노락", "블루종", "해링턴", "트렌치"))
    is_denim = "데님" in name
    is_coat_leather_shoe = any(k in name for k in ("코트", "무스탕", "가죽", "로퍼", "더비", "부츠", "스니커즈"))

    def add(color: str) -> None:
        if color not in expanded:
            expanded.append(color)

    for c in old_main:
        add(c)
        if c == "아이보리":
            if is_knit_sweat:
                add("오트밀")
                notes.append("아이보리→오트밀(니트/스웨트)")
            if is_chino_casual_bottom or slot in ("아우터", "신발"):
                add("크림")
                notes.append("아이보리→크림")
        elif c == "라이트그레이":
            if is_knit_sweat:
                add("오트밀")
        elif c == "그레이":
            add("다크그레이")
            notes.append("그레이→다크그레이")
        elif c == "차콜":
            add("다크그레이")
        elif c == "베이지":
            add("크림")
            if is_coat_leather_shoe or slot == "아우터":
                add("카멜")
                notes.append("베이지→크림·카멜")
        elif c == "브라운":
            add("모카")
            if is_coat_leather_shoe or slot in ("아우터", "하의", "신발"):
                add("다크브라운")
            if is_knit_sweat or slot == "아우터":
                add("카멜")
            notes.append("브라운→모카·다크브라운")
        elif c == "카키":
            if is_cargo_field or slot in ("상의", "하의", "아우터"):
                add("올리브")
                notes.append("카키→올리브")
            if slot in ("아우터", "상의", "모자") or is_knit_sweat:
                add("다크그린")
        elif c == "네이비":
            if is_shirt_outer:
                add("더스티블루")
                notes.append("네이비→더스티블루")
        elif c == "연청":
            add("중청")
            if is_denim and slot == "하의":
                add("흑청")
            notes.append("연청→중청")
        elif c == "진청":
            add("중청")
            if is_denim and slot == "하의":
                add("흑청")
            notes.append("진청→중청" + ("·흑청" if (is_denim and slot == "하의") else ""))

    # 아이템당 최대 8색 권장 상한으로 정리 (기존 색 우선 유지 후 신규 색 채움)
    trimmed = list(old_main)
    for c in expanded:
        if c not in trimmed and len(trimmed) < 8:
            trimmed.append(c)
    return trimmed, " / ".join(dict.fromkeys(notes)) or "기존 색 유지"


def _expand_sub_colors(item: dict, main_colors: list[str], palette_by_name: dict[str, dict]) -> list[str]:
    """기존 보조 색을 유지하면서 아이템 성격에 맞는 강조색(14종) 중 일부를 제안한다."""
    name = item["name"]
    slot = item["slot"]
    out = [c for c in item["sub_colors"] if c not in main_colors]

    def add(color: str) -> None:
        if color not in main_colors and color not in out and color in palette_by_name:
            out.append(color)

    if any(k in name for k in ("셔츠", "블라우스")):
        for c in ("하늘", "버터옐로우", "라이트핑크", "세룰리안블루"):
            add(c)
    elif any(k in name for k in ("니트", "가디건")):
        for c in ("로즈핑크", "라벤더", "머스타드", "테라코타", "브릭", "버건디"):
            add(c)
    elif any(k in name for k in ("맨투맨", "후드")):
        for c in ("테라코타", "브릭", "세룰리안블루", "버건디"):
            add(c)
    elif name in ("목도리", "비니", "볼캡"):
        for c in ("버건디", "레드", "하늘", "골드옐로우", "라임그린", "테라코타", "머스타드", "코발트블루"):
            add(c)
    elif "스니커즈" in name:
        for c in ("레드", "골드옐로우", "라임그린", "버건디"):
            add(c)
    elif slot == "하의":
        # 하의는 무난한 메인 확장색 중심(과한 강조색 지양)
        pass

    return out[:6]


def build_01_draft(palette: list[dict], out_path: Path) -> None:
    """76개 아이템의 주력·보조 색 37색 계보 확장 초안을 생성한다."""
    raw = _read_build("01_items")
    # T-125: 주력 · 보조 색은 05_item_colors로 갈라졌다. 아이템 ID로 붙여 읽는다
    colors = _read_build("05_item_colors")["items"]
    palette_by_name = {c["name"]: c for c in palette}

    wb = Workbook()
    ws = wb.active
    ws.title = "아이템 색 확장 초안"
    headers = ["ID", "칸", "종류", "성별", "기존 주력 색", "확장 주력 색 (초안 · 5~8색)",
               "기존 보조 색", "확장 보조 색 (초안)", "적용 기준 메모"]
    rows = []
    for item_id in raw["order"]:
        item = dict(raw["items"][item_id], **{
            "main_colors": colors.get(item_id, {}).get("main_colors", []),
            "sub_colors": colors.get(item_id, {}).get("sub_colors", []),
        })
        new_main, note = _expand_main_colors(item)
        new_sub = _expand_sub_colors(item, new_main, palette_by_name)
        rows.append([
            item_id, item["slot"], item["name"], item["sex"],
            ", ".join(item["main_colors"]),
            ", ".join(new_main),
            ", ".join(item["sub_colors"]),
            ", ".join(new_sub),
            note,
        ])
    _write_sheet(ws, headers, rows, widths=[7, 10, 22, 7, 30, 42, 26, 36, 36])
    wb.save(out_path)


# ------------------------------------------------ 3. 04_personal_color_draft.xlsx

def _draft_season_grades(entry: dict) -> tuple[dict[str, str], str]:
    """웜/쿨 + OKLCH(L_norm, C, H) 기반 4계절 1차 초안 (검수용)."""
    wc = entry["warm_cool"]
    group = entry["group"]
    c = entry["oklch"]
    ln, ch = c.L_norm, c.C

    if group == "무채색":
        if wc == "웜":
            return {"봄웜": "추천", "여름쿨": "피하기", "가을웜": "추천", "겨울쿨": "무난"}, "웜 미색 무채색 (오트밀/아이보리)"
        if wc == "쿨":
            if ln >= 0.70:
                return {"봄웜": "피하기", "여름쿨": "추천", "가을웜": "피하기", "겨울쿨": "추천"}, "밝은 쿨 그레이"
            return {"봄웜": "피하기", "여름쿨": "추천", "가을웜": "무난", "겨울쿨": "추천"}, "중·저명도 쿨 그레이"
        return {"봄웜": "무난", "여름쿨": "무난", "가을웜": "무난", "겨울쿨": "추천"}, "뉴트럴 무채색"

    if wc == "웜":
        if ln >= 0.62:
            # 밝고 따뜻한 톤 → 봄웜 추천, 가을웜 무난/추천, 겨울쿨 피하기
            return {
                "봄웜": "추천",
                "여름쿨": "피하기",
                "가을웜": "추천" if ch <= 0.14 else "무난",
                "겨울쿨": "피하기",
            }, f"웜 + 고명도 (L_norm={ln:.2f}, C={ch:.3f})"
        # 중·저명도 웜톤 → 가을웜 대표색
        return {
            "봄웜": "무난" if ln >= 0.40 else "피하기",
            "여름쿨": "피하기",
            "가을웜": "추천",
            "겨울쿨": "피하기",
        }, f"웜 + 중·저명도 (L_norm={ln:.2f}, C={ch:.3f})"

    if wc == "쿨":
        if ln >= 0.58 and ch <= 0.13:
            # 밝고 부드러운 쿨 → 여름쿨 대표색
            return {
                "봄웜": "피하기" if ch <= 0.08 else "무난",
                "여름쿨": "추천",
                "가을웜": "피하기",
                "겨울쿨": "무난" if ln < 0.85 else "추천",
            }, f"쿨 + 고명도·소프트 (L_norm={ln:.2f}, C={ch:.3f})"
        if ch >= 0.12 or ln < 0.35:
            # 선명하거나 딥한 쿨 → 겨울쿨 대표색
            return {
                "봄웜": "피하기",
                "여름쿨": "무난" if ln >= 0.35 else "피하기",
                "가을웜": "피하기",
                "겨울쿨": "추천",
            }, f"쿨 + 선명/딥 (L_norm={ln:.2f}, C={ch:.3f})"
        return {
            "봄웜": "무난",
            "여름쿨": "추천",
            "가을웜": "무난",
            "겨울쿨": "무난",
        }, f"쿨 + 중명도·뮤트 (L_norm={ln:.2f}, C={ch:.3f})"

    # 뉴트럴 (모카, 다크그린, 레드 등)
    if ln < 0.35:
        return {"봄웜": "피하기", "여름쿨": "무난", "가을웜": "추천", "겨울쿨": "추천"}, "뉴트럴 딥 톤"
    if ch >= 0.14:
        return {"봄웜": "무난", "여름쿨": "피하기", "가을웜": "추천", "겨울쿨": "추천"}, "뉴트럴 선명 톤"
    return {"봄웜": "무난", "여름쿨": "추천", "가을웜": "추천", "겨울쿨": "무난"}, "뉴트럴 뮤트 톤"


def _draft_skin_grades(entry: dict) -> tuple[dict[str, str], str]:
    """L_norm · C · 그룹 기반 피부 밝기 3단계 1차 초안 (기존 04_skin.json 패턴 연장)."""
    ln, ch = entry["oklch"].L_norm, entry["oklch"].C
    group = entry["group"]
    if group == "강조색" and ln >= 0.65 and ch <= 0.11:
        return {"밝은 피부": "추천", "중간 피부": "추천", "어두운 피부": "피하기"}, "고명도 파스텔 (어두운 피부 대비 주의)"
    if ln >= 0.62:
        return {"밝은 피부": "추천", "중간 피부": "무난", "어두운 피부": "무난"}, f"밝은 톤 (L_norm={ln:.2f})"
    if ln <= 0.35:
        return {"밝은 피부": "무난", "중간 피부": "추천", "어두운 피부": "추천"}, f"어두운/딥 톤 (L_norm={ln:.2f})"
    return {"밝은 피부": "무난", "중간 피부": "추천", "어두운 피부": "추천"}, f"중간 톤 (L_norm={ln:.2f})"


def build_04_draft(palette: list[dict], out_path: Path) -> None:
    """4계절 × 37색 · 피부 밝기 3단계 × 37색 1차 초안을 생성한다."""
    old_season = _read_build("04_season")
    old_skin = _read_build("04_skin")

    wb = Workbook()

    # 시트 1: 퍼스널컬러 4계절
    ws_season = wb.active
    ws_season.title = "퍼스널컬러 4계절"
    s_headers = ["색", "구분", "그룹", "웜/쿨", "L_norm", "C",
                 "봄웜", "여름쿨", "가을웜", "겨울쿨", "근거 / 기존 메모"]
    s_rows = []
    for c in palette:
        name = c["name"]
        if name in old_season["grid"]:
            g = old_season["grid"][name]
            memo = old_season["memos"].get(name, "기존 14색 확정 판정 유지")
        else:
            g, why = _draft_season_grades(c)
            memo = f"[초안] {why}"
        s_rows.append([
            name, c["status"], c["group"], c["warm_cool"],
            round(c["oklch"].L_norm, 3), round(c["oklch"].C, 3),
            g["봄웜"], g["여름쿨"], g["가을웜"], g["겨울쿨"], memo,
        ])
    _write_sheet(ws_season, s_headers, s_rows,
                 widths=[14, 7, 9, 9, 9, 9, 9, 9, 9, 9, 54],
                 highlight_col=2)

    # 시트 2: 피부 밝기 3단계
    ws_skin = wb.create_sheet("피부 밝기 3단계")
    k_headers = ["색", "구분", "그룹", "L_norm", "C",
                 "밝은 피부", "중간 피부", "어두운 피부", "근거 / 기존 메모"]
    k_rows = []
    for c in palette:
        name = c["name"]
        if name in old_skin["grid"]:
            g = old_skin["grid"][name]
            memo = old_skin["memos"].get(name, "기존 14색 확정 판정 유지")
        else:
            g, why = _draft_skin_grades(c)
            memo = f"[초안] {why}"
        k_rows.append([
            name, c["status"], c["group"],
            round(c["oklch"].L_norm, 3), round(c["oklch"].C, 3),
            g["밝은 피부"], g["중간 피부"], g["어두운 피부"], memo,
        ])
    _write_sheet(ws_skin, k_headers, k_rows,
                 widths=[14, 7, 9, 9, 9, 10, 10, 12, 50],
                 highlight_col=2)

    wb.save(out_path)


def main() -> int:
    """37색 합의 문서를 읽어 review/color37_draft/ 아래에 초안 엑셀 3종을 생성한다."""
    if not DOC_XLSX.exists():
        print(f"합의 문서가 없다: {DOC_XLSX}")
        return 1
    palette = _read_palette()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    out_03 = OUT_DIR / "03_color_pairs_draft.xlsx"
    out_01 = OUT_DIR / "01_items_colors_draft.xlsx"
    out_04 = OUT_DIR / "04_personal_color_draft.xlsx"

    build_03_draft(palette, out_03)
    build_01_draft(palette, out_01)
    build_04_draft(palette, out_04)

    # 요약 출력
    by_name = {c["name"]: c["oklch"] for c in palette}
    pair_grades = Counter()
    for i, c1 in enumerate(palette):
        for c2 in palette[i + 1:]:
            if frozenset({c1["name"], c2["name"]}) in (
                frozenset({"연청", "진청"}),
                frozenset({"연청", "흑청"}),
            ):
                pair_grades["도전"] += 1
            else:
                g, _ = oklch.predict_grade(by_name[c1["name"]], by_name[c2["name"]])
                pair_grades[g] += 1

    print(f"37색 초안 생성 완료 → {OUT_DIR.relative_to(ROOT)}/")
    print(f"  - {out_03.name} (666쌍 예상 분포: {dict(pair_grades)})")
    print(f"  - {out_01.name} (아이템 76개)")
    print(f"  - {out_04.name} (4계절 · 피부 밝기 37색)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
