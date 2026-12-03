"""04_personal_color.xlsx → 퍼스널컬러 4계절 · 피부 밝기 3단계 · 적용 규칙

변환하지 않는 시트: 근거 세부 · 출처 · 유튜브 조사 (판정의 출처 자료).
P3의 '아우터(봄 · 가을 · 겨울)'는 실제 계절(= 아우터를 입는 계절)을 뜻한다
→ 엔진은 '그 코디에 아우터가 있으면'으로 판단한다 (DECISIONS.md).
"""

from __future__ import annotations

from . import sheet

SRC = "data/source/04_personal_color.xlsx"

SEASONS = ("봄웜", "여름쿨", "가을웜", "겨울쿨")
SKINS = ("밝은 피부", "중간 피부", "어두운 피부")


def convert(warn=None) -> dict[str, dict]:
    wb = sheet.load(SRC)
    return {
        "04_season": _grid(wb, "퍼스널컬러 4계절", SEASONS),
        "04_skin": _grid(wb, "피부 밝기 3단계", SKINS),
        "04_rules": _rules(wb),
    }


def _grid(wb, sheet_name: str, groups: tuple[str, ...]) -> dict:
    table = sheet.rows(wb, sheet_name)
    head, idx = sheet.find_header(table, groups[0])
    missing = [g for g in groups if g not in idx]
    if missing:
        raise KeyError(f"04 '{sheet_name}'에서 열을 못 찾았다: {missing}")

    grid: dict[str, dict[str, str]] = {}
    memos: dict[str, str] = {}
    for row in table[head + 1:]:
        color = sheet.pick_text(row, idx, "색")
        if not color or color == "요약":
            break
        grid[color] = {g: sheet.pick(row, idx, g) for g in groups}
        memo = sheet.pick(row, idx, "메모 (근거 세부에서)")
        if memo:
            memos[color] = memo

    return {
        "_sheet": sheet_name,
        "groups": list(groups),
        "grades": ["추천", "무난", "피하기"],
        "grid": grid,
        "memos": memos,
    }


def _rules(wb) -> dict:
    table = sheet.rows(wb, "적용 규칙")
    head, idx = sheet.find_header(table, "규칙")
    idx = sheet.drop_review(idx)
    out = []
    for row in table[head + 1:]:
        code = sheet.pick_text(row, idx, "규칙")
        if not code.startswith("P"):
            continue
        out.append({
            "code": code,
            "text": sheet.pick(row, idx, "내용"),
            "source": sheet.pick(row, idx, "근거"),
        })
    return {"_sheet": "적용 규칙", "rules": out}
