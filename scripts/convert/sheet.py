"""엑셀 읽기 공용 헬퍼.

규칙 (AGENTS.md · data/CLAUDE.md):
- 수식 칸은 계산된 값으로 읽는다 (openpyxl data_only=True).
- 검수용 칸(태현 확인 · 장원 확인 · 고칠 내용)은 엔진 데이터에 넣지 않는다.
- 이름은 엑셀 표기 그대로 쓴다 (' · '의 가운뎃점과 공백까지).
"""

from __future__ import annotations

import unicodedata

import openpyxl

# 엔진 데이터에서 빼는 검수용 열
REVIEW_HEADERS = ("태현 확인", "장원 확인", "고칠 내용")

# 빈칸과 같이 취급하는 값 (엑셀에서 '없음'을 뜻하는 표기)
EMPTY_MARKS = ("", "—", "-", "–", "직접 입력", "?")


def load(path: str) -> openpyxl.Workbook:
    """읽기 전용 · 수식은 계산된 값으로."""
    return openpyxl.load_workbook(path, data_only=True, read_only=False)


def rows(wb: openpyxl.Workbook, sheet: str) -> list[tuple]:
    """시트 전체를 값 튜플 목록으로. 1-based 행 번호 = 인덱스 + 1."""
    return list(wb[sheet].iter_rows(values_only=True))


def text(value) -> str:
    """셀 값을 이름으로 쓸 문자열로. 줄바꿈만 공백으로 바꾸고 나머지는 그대로."""
    if value is None:
        return ""
    s = str(value) if not isinstance(value, str) else value
    s = s.replace("\n", " ").replace("\r", " ")
    s = unicodedata.normalize("NFC", s)
    return " ".join(s.split())


def cell(value):
    """빈칸 표기를 None으로 통일. 숫자는 숫자 그대로."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    s = text(value)
    return None if s in EMPTY_MARKS else s


def header_index(row: tuple) -> dict[str, int]:
    """머리글 행 하나를 {이름: 열 번호}로. 같은 이름이 둘이면 앞쪽을 쓴다."""
    out: dict[str, int] = {}
    for i, v in enumerate(row):
        name = text(v)
        if name and name not in out:
            out[name] = i
    return out


def find_header(table: list[tuple], must_have: str, limit: int = 8) -> tuple[int, dict[str, int]]:
    """머리글 행을 찾는다. 반환: (행 인덱스, {이름: 열 번호}).

    must_have 열 이름이 들어 있는 첫 행을 머리글로 본다
    (시트마다 제목 · 설명이 1~3행씩 앞에 붙어 있어서 고정 번호를 못 쓴다).
    """
    for i, row in enumerate(table[:limit]):
        idx = header_index(row)
        if must_have in idx:
            return i, idx
    raise KeyError(f"머리글을 찾지 못했다: {must_have!r} (앞 {limit}행 안에 없음)")


def pick(row: tuple, idx: dict[str, int], name: str):
    """머리글 이름으로 셀 하나. 열이 없거나 행이 짧으면 None."""
    i = idx.get(name)
    if i is None or i >= len(row):
        return None
    return cell(row[i])


def pick_text(row: tuple, idx: dict[str, int], name: str) -> str:
    """pick과 같지만 없으면 빈 문자열 (문구 칸을 읽을 때 쓴다)."""
    v = pick(row, idx, name)
    return "" if v is None else text(v)


def split_list(value) -> list[str]:
    """'검정, 흰색, 아이보리' → ['검정', '흰색', '아이보리'].

    아이템 · 색 이름 안의 ' · '는 이름의 일부이므로 쉼표로만 나눈다.
    """
    v = cell(value)
    if v is None:
        return []
    return [p for p in (text(x) for x in str(v).split(",")) if p and p not in EMPTY_MARKS]


def drop_review(idx: dict[str, int]) -> dict[str, int]:
    """검수용 열을 머리글 색인에서 뺀다."""
    return {k: v for k, v in idx.items() if k not in REVIEW_HEADERS}
