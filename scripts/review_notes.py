#!/usr/bin/env python3
"""케이스별 검수 메모를 `review/case_notes.csv` 한 곳에 모은다.

검수 시트(`review/*.xlsx`)는 **자동 생성 파일**이라 엔진이나 표를 고치면 통째로 다시
만들어진다 — 노란 칸에 적어 둔 메모가 그때 날아간다. 그래서 메모의 원본은 이 CSV에 두고,
`make_review_sheet.py`가 시트를 만들 때 **CSV를 읽어 노란 칸을 채운다.**

쓰는 법
-------
    python scripts/review_notes.py --from-sheet                 # 채워 넣은 검수 시트 → CSV
    python scripts/review_notes.py --from-sheet <경로.xlsx>
    python scripts/review_notes.py --from-viewer                # 뷰어 메모(notes.csv) → CSV
    python scripts/review_notes.py --list                        # 지금 쌓인 메모 보기

**흐름**: 시트나 뷰어에 적는다 → 이 스크립트로 CSV에 모은다 → 커밋한다 →
그다음부터는 시트를 다시 뽑아도 메모가 그 줄에 그대로 붙는다.

케이스 하나 = (상황 번호, 자리). 자리는 1 · 2 · 3이고 자리마다 스타일 하나를 맡는다
(T-59). 1차 검수 메모는 '순위'로 적혀 있어 `review/case_notes_round1.csv`에 보관만 하고
이어 쓰지 않는다 — 자리의 뜻이 달라져 그대로 옮기면 틀린 메모가 된다 (12/09 결정).
메모를 적을 때의 코디도 함께 저장해서, 나중에 그 줄의
코디가 바뀌면 시트에 "메모를 적을 때의 코디"를 같이 보여 준다 — 메모가 지금 코디에 대한
것인지 사람이 판단할 수 있게.
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
# 메모 원본. 테스트는 OMOIT_CASE_NOTES로 다른 파일을 가리켜 커밋된 메모를 건드리지 않는다.
NOTES = Path(os.environ["OMOIT_CASE_NOTES"]) if os.environ.get("OMOIT_CASE_NOTES") \
    else ROOT / "review" / "case_notes.csv"
VIEWER_NOTES = ROOT / "review" / "notes.csv"
SHEET = ROOT / "review" / "engine_v0_review.xlsx"

# CSV 열 — 앞 둘이 케이스 키, 그다음 다섯은 검수 시트의 노란 칸과 같은 이름이다.
FIELDS = ["상황 번호", "자리", "스타일", "이상함", "무엇이 이상한지",
          "고칠 곳 (엔진 / 표)", "태현", "장원", "메모를 적을 때의 코디", "적은 때"]
SHEET_COLUMNS = ["이상함", "무엇이 이상한지", "고칠 곳 (엔진 / 표)", "태현", "장원"]


def load_notes(path: Path | None = None) -> dict[tuple[int, int], dict]:
    """CSV → {(상황 번호, 자리): 메모 한 줄}. 파일이 없으면 빈 dict."""
    path = path or NOTES
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    out = {}
    for row in rows:
        try:
            key = (int(row["상황 번호"]), int(row["자리"]))
        except (KeyError, TypeError, ValueError):
            continue
        out[key] = row
    return out


def save_notes(notes: dict[tuple[int, int], dict], path: Path | None = None) -> None:
    """케이스 키 순서로 정렬해 쓴다 — 같은 내용이면 같은 바이트가 나오게."""
    path = path or NOTES
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for key in sorted(notes):
            row = notes[key]
            writer.writerow({name: row.get(name, "") for name in FIELDS})


def _merge(notes: dict, key: tuple[int, int], values: dict) -> bool:
    """빈 값은 덮어쓰지 않는다 (지우려면 CSV에서 직접 지운다). 바뀌면 True."""
    filled = {k: str(v).strip() for k, v in values.items() if str(v or "").strip()}
    if not filled:
        return False
    before = dict(notes.get(key, {}))
    row = {"상황 번호": key[0], "자리": key[1], **before, **filled}
    if row == before:
        return False
    notes[key] = row
    return True


def from_sheet(path: Path) -> int:
    """검수 시트의 노란 칸을 읽어 CSV에 모은다. 돌려주는 값은 바뀐 케이스 수."""
    book = load_workbook(path)
    sheet = book["코디"]
    head = [cell.value for cell in sheet[1]]
    idx = {name: head.index(name) for name in SHEET_COLUMNS if name in head}
    if len(idx) != len(SHEET_COLUMNS):
        raise SystemExit(f"{path.name}의 '코디' 시트에서 노란 칸을 못 찾았다: {head[-6:]}")
    no_col, rank_col = head.index("번호"), head.index("자리")
    style_col = head.index("스타일") if "스타일" in head else None
    slot_cols = [i for i, name in enumerate(head)
                 if name in ("아우터", "상의", "이너", "원피스", "하의")]

    notes = load_notes()
    changed = 0
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if row[no_col] is None:
            continue
        values = {name: row[i] for name, i in idx.items()}
        if not any(str(v or "").strip() for v in values.values()):
            continue                      # 아무것도 안 적힌 줄은 담지 않는다
        key = (int(row[no_col]), int(row[rank_col]))
        if style_col is not None and row[style_col]:
            values["스타일"] = row[style_col]
        values["메모를 적을 때의 코디"] = " + ".join(
            str(row[i]).replace("\n", " · ") for i in slot_cols if row[i])
        changed += _merge(notes, key, values)
    save_notes(notes)
    return changed


def from_viewer(path: Path | None = None) -> int:
    """뷰어가 쌓은 `review/notes.csv`의 대표 메모를 검수 시트용 CSV에 모은다.

    뷰어는 '이상함' · '메모'만 받는다 — '고칠 곳'은 시트나 CSV에서 적는다.
    T-87: 대안 메모는 원본 로그에 남기고 대표용 (상황, 자리) 기록을 덮지 않는다.
    """
    path = path or VIEWER_NOTES
    if not path.exists():
        raise SystemExit(f"{path}가 없다 — 뷰어에서 메모를 저장한 뒤에 쓴다")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    notes = load_notes()
    changed = 0
    alternatives = 0
    for row in rows:
        # T-87: 대표용 (상황, 자리) 키로 대안 메모를 합치면 기존 대표 메모를 덮는다.
        if str(row.get("모드", "")).endswith(" · 다른 조합"):
            alternatives += 1
            continue
        if not str(row.get("상황 번호") or "").strip():
            continue        # '직접 입력' 모드 메모는 케이스 키가 없다
        if not (str(row.get("이상함") or "").strip()
                or str(row.get("메모") or "").strip()):
            continue                      # 아무것도 안 적힌 줄은 담지 않는다
        key = (int(row["상황 번호"]), int(row["자리"]))
        changed += _merge(notes, key, {
            "스타일": row.get("스타일", ""),
            "이상함": row.get("이상함", ""),
            "무엇이 이상한지": row.get("메모", ""),
            "메모를 적을 때의 코디": row.get("아이템 · 색", ""),
            "적은 때": row.get("시각", ""),
        })
    save_notes(notes)
    if alternatives:
        print(f"다른 조합 메모 {alternatives}줄은 원본 {path.name}에 유지했다 "
              "— 대표 검수 시트용 메모에는 넣지 않았다")
    return changed


def main(argv: list[str]) -> int:
    """`--from-sheet` · `--from-viewer` · `--list` 중 하나를 한다."""
    args = [a for a in argv if not a.startswith("--")]
    if "--list" in argv:
        notes = load_notes()
        print(f"{NOTES.relative_to(ROOT)} — 케이스 {len(notes)}개")
        for (number, slot), row in sorted(notes.items()):
            mark = "O" if str(row.get("이상함", "")).strip() else " "
            print(f"  [{mark}] 상황 {number:>2} {slot}번 자리"
                  f"{(' · ' + row['스타일']) if row.get('스타일') else ''} · "
                  f"{row.get('무엇이 이상한지', '')[:60]}"
                  + (f" · 고칠 곳 {row['고칠 곳 (엔진 / 표)']}"
                     if row.get("고칠 곳 (엔진 / 표)") else ""))
        return 0
    if "--from-viewer" in argv:
        changed = from_viewer(Path(args[0]) if args else VIEWER_NOTES)
        print(f"뷰어 메모에서 {changed}개 케이스를 모았다 → {NOTES.relative_to(ROOT)}")
        return 0
    if "--from-sheet" in argv:
        changed = from_sheet(Path(args[0]) if args else SHEET)
        print(f"검수 시트에서 {changed}개 케이스를 모았다 → {NOTES.relative_to(ROOT)}")
        print("다음: 커밋하면 시트를 다시 뽑아도 메모가 그 줄에 남는다")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
