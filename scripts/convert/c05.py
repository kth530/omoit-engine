"""05_item_colors.xlsx → 05_item_colors

01에 있던 '주력 색' · '보조 색' 칸을 따로 뺀 파일이다 (2026-12-18 회의 B안 · T-125).
아이템을 고치는 사람과 색을 고치는 사람이 같은 파일을 동시에 건드려 서로의 변경이
덮이는 것을 막으려고 나눴다. 연결 키는 아이템 ID다.

변환하지 않는 시트와 이유:
- 안내 : 사람이 읽는 설명.
"""

from __future__ import annotations

from . import sheet

SRC = "data/source/05_item_colors.xlsx"


def convert(warn=None) -> dict[str, dict]:
    """05 엑셀 → {파일 이름: 내용} (data/build에 그대로 쓰인다).

    시트를 **있는 그대로** 옮긴다 (D-17). 01과 맞물리는 검사(ID · 이름 대조)는
    표끼리 검사(`checks.py`)에서 한다 — 여기서는 한 시트만 읽는다.
    """
    wb = sheet.load(SRC)
    return {"05_item_colors": _colors(wb)}


def _colors(wb) -> dict:
    """'아이템 색' 시트 → 아이템 ID별 주력 색 · 보조 색."""
    table = sheet.rows(wb, "아이템 색")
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
            # 01이 원본인 참고용 이름이다. 엔진은 쓰지 않고, 어긋나면 checks가 멈춘다
            "name": sheet.pick(row, idx, "종류"),
            "main_colors": sheet.split_list(sheet.pick(row, idx, "주력 색")),
            "sub_colors": sheet.split_list(sheet.pick(row, idx, "보조 색")),
        }
        order.append(item_id)

    return {"_sheet": "아이템 색", "order": order, "items": items}
