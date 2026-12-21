"""02 '옷 조합표'에 세분화 아이템의 짝을 원형에서 복제하는 계획을 낸다 (T-124).

`plan_split_items.py`가 01 · 05에 아이템을 넣고 나면, **02에 짝이 없는 동안은 후보로 올라오지
못한다** — 12/18 회의 2번대로 7종은 '일반' 후보라 `대안 전용 카드`를 쓰지 않기 때문이다
(T-105가 쓴 우회로가 없다). 그래서 상하의 · 상의 두 겹 · 아우터 × 상의 · 하의 × 신발 ·
아이템 스타일의 줄을 **원형 줄에서 통째로 복사해** 이름만 바꾼다.

원형 줄에서 **이름 칸을 하나씩 바꿔 끼운 모든 경우**를 만든다. 원형이 두 칸에 걸친 줄
(예: '라운드넥 니트 × 데님 팬츠')에서는 새 상의 × 새 하의 짝도 같이 나온다 — 한쪽씩만
만들면 새 아이템끼리는 영영 못 만난다.

쓰는 법 (표 이름 · 아이템 목록은 `plan_split_items.py`가 원본이다):
    python scripts/plan_pair_rows.py > /tmp/pairs.json
    python scripts/edit_excel.py /tmp/pairs.json --dry-run

**이미 있는 짝은 중복 추가하지 않는다.** 다만 원형의 기모 이름을 물려받은 기존 행은
새 기모 아이템이 01에 들어온 뒤 `기모 짝`만 갱신한다 (T-135). 빈칸은 유지한다.

등급 · 궁합 · 따뜻함은 **원형 값을 그대로 승계**하고 `근거` 칸에 그 사실을 적는다
(T-105가 '얇은 니트 원형 판정 승계'라고 적어 둔 방식과 같다). 실측이 아니므로 검수에서
이상하면 줄 단위로 고치면 된다.
"""

from __future__ import annotations

import json
import re
import sys
from itertools import product
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan_split_items import NEW_ITEMS, RENAMES                         # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "data" / "source" / "02_outfit_combos.xlsx"

#: 시트 → (아이템 이름이 들어가는 열, 근거를 적을 열 · 없으면 None)
PAIR_SHEETS: tuple[tuple[str, tuple[str, ...], str | None], ...] = (
    ("아이템 스타일", ("아이템",), None),
    ("상하의 조합", ("상의 (원피스)", "하의"), None),
    ("상의 두 겹", ("속 상의 (안)", "겉 상의 (밖)"), "근거"),
    ("아우터 × 상의", ("아우터", "상의"), "근거"),
    ("하의 × 신발", ("하의", "신발"), "근거"),
)

#: 기모 짝 (01 '기모 짝'과 같은 뜻). 하의를 바꿔 끼우면 02 '상하의 조합'의 `기모 짝` 칸도
#: 같이 바꿔야 6단계에서 기모로 갈아입을 수 있다.
FLEECE = {
    "데님 팬츠": "기모 데님 팬츠",
    "와이드 데님 팬츠": "기모 와이드 데님 팬츠",
    "코튼 팬츠 · 치노": "기모 코튼 팬츠 · 치노",
    "긴 카고 팬츠": "기모 카고 팬츠",
    "슬랙스": "기모 슬랙스",
    "와이드 슬랙스": "기모 와이드 슬랙스",
    "코듀로이 팬츠": "기모 코듀로이 팬츠",
}
FLEECE_COL = "기모 짝"
#: '아이템 스타일'은 줄 ID가 아이템 ID다 — 01에서 읽어 와야 한다.
STYLE_SHEET = "아이템 스타일"
ID_SHEET_COL = "ID"


def _fail(msg: str) -> None:
    """계획을 만들 수 없는 이유를 알리고 중단한다."""
    sys.exit(f"plan_pair_rows: {msg}\n  02가 바뀌었으면 이 스크립트를 지금 표에 맞춘다.")


def _fleece_cell(cell: object, old: str, new: str, ids: dict[str, str]) -> object:
    """기모 짝 목록의 원형 하의만 새 하의의 기모로 바꾸고 다른 토큰·공백은 보존한다."""
    # T-135: 01에 없는 기모를 참조하거나 기모 상의·빈칸까지 바꾸면 안 된다.
    if not isinstance(cell, str) or old not in FLEECE or new not in FLEECE:
        return cell
    before, after = FLEECE[old], FLEECE[new]
    if after not in ids:
        return cell
    return ",".join(part.replace(before, after) if part.strip() == before else part
                    for part in cell.split(","))


def _item_ids() -> dict[str, str]:
    """01에서 '종류 → ID'를 읽는다 ('아이템 스타일'의 줄 ID로 쓴다)."""
    ws = load_workbook(ROOT / "data" / "source" / "01_weather_items.xlsx",
                       read_only=True, data_only=True)["아이템 속성"]
    out = {}
    for row in list(ws.iter_rows(values_only=True))[3:]:
        if not row[0]:
            break
        out[str(row[2])] = str(row[0])
    if len(out) < 100:
        _fail(f"01에서 아이템을 {len(out)}개만 읽었다")
    return out


def _families() -> dict[str, list[str]]:
    """원형 이름 → 그 원형에서 복제한 새 이름들 (01에 실제로 들어간 것만)."""
    ids = _item_ids()
    # 개명한 원형은 새 이름으로 찾아야 한다 ('얇은 니트' → '라운드넥 니트')
    renamed = {spec["prototype"]: spec["cells"]["종류"] for spec in RENAMES}
    fam: dict[str, list[str]] = {}
    for spec in NEW_ITEMS:
        name = spec["cells"]["종류"]
        proto = renamed.get(spec["prototype"], spec["prototype"])
        if proto not in ids:
            _fail(f"원형 '{proto}'가 01에 없다 — plan_split_items.py의 원형 이름을 맞춘다")
        if name in ids:                      # 01에 아직 안 넣은 묶음은 02도 건너뛴다
            fam.setdefault(proto, []).append(name)
    if not fam:
        _fail("01에 들어간 세분화 아이템이 없다 — 먼저 plan_split_items.py를 적용한다")
    return fam


def _sheet(ws) -> tuple[list[list], int, dict[str, int], int]:
    """(칸 격자, 머리글 줄, 열 이름 → 열 번호, 마지막 데이터 줄)."""
    grid = [list(r) for r in ws.iter_rows(values_only=True)]
    head = next((i for i, r in enumerate(grid, 1)
                 if r and str(r[0]).strip() == ID_SHEET_COL), 0)
    if not head:
        _fail(f"'{ws.title}'에서 'ID' 머리글 줄을 못 찾았다")
    col = {str(v).replace("\n", " ").strip(): j
           for j, v in enumerate(grid[head - 1], 1) if v}
    last = head
    for i, row in enumerate(grid[head:], start=head + 1):
        if isinstance(row[0], str) and re.fullmatch(r"[A-Z]+\d+", row[0].strip()):
            last = i
    return grid, head, col, last


def _next_id(wb, grid: list[list], head: int, last: int) -> tuple[str, int, int]:
    """(ID 앞글자, 자릿수, 다음 번호).

    **번호는 책 전체에서 센다** — `O`는 '아우터 × 상의'와 '아우터 × 하의'가 번호를 나눠 쓴다.
    시트 안에서만 세면 같은 ID가 두 번 생기고 `test_outer_top_sheets`가 잡는다.
    """
    ids = [str(grid[i - 1][0]).strip() for i in range(head + 1, last + 1)
           if isinstance(grid[i - 1][0], str)]
    ids = [x for x in ids if re.fullmatch(r"[A-Z]+\d+", x)]
    prefix = re.match(r"[A-Z]+", ids[-1]).group()
    width = len(re.search(r"\d+", ids[-1]).group())
    nums = [0]
    for sheet in wb.sheetnames:
        for row in wb[sheet].iter_rows(values_only=True):
            v = row[0]
            if isinstance(v, str) and re.fullmatch(rf"{prefix}\d+", v.strip()):
                nums.append(int(v.strip()[len(prefix):]))
    return prefix, width, max(nums) + 1


def plan(fam: dict[str, list[str]]) -> list[dict]:
    """02의 다섯 시트에 복제할 줄과 기존 기모 짝의 갱신을 계획한다."""
    ids = _item_ids()
    wb = load_workbook(BOOK, read_only=True, data_only=True)
    ops: list[dict] = []
    summary: list[str] = []

    for sheet, name_cols, reason_col in PAIR_SHEETS:
        grid, head, col, last = _sheet(wb[sheet])
        cols = [col.get(c) or _fail(f"'{sheet}'에 '{c}' 열이 없다") for c in name_cols]
        have = {tuple(grid[i - 1][j - 1] for j in cols) for i in range(head + 1, last + 1)}
        prefix, width, nxt = _next_id(wb, grid, head, last)
        fleece_j = col.get(FLEECE_COL)
        refreshed = 0
        if fleece_j and "하의" in col:
            origins = {name: proto for proto, names in fam.items() for name in names}
            for i in range(head + 1, last + 1):
                bottom = grid[i - 1][col["하의"] - 1]
                if bottom not in origins:
                    continue
                cell = grid[i - 1][fleece_j - 1]
                new_cell = _fleece_cell(cell, origins[bottom], bottom, ids)
                if new_cell != cell:
                    ops.append({"op": "set", "sheet": sheet,
                                "cell": f"{get_column_letter(fleece_j)}{i}",
                                "value": new_cell})
                    refreshed += 1
        reason_j = col.get(reason_col) if reason_col else None
        if reason_col and not reason_j:
            _fail(f"'{sheet}'에 '{reason_col}' 열이 없다")

        rows: list[tuple[int, dict[int, str], str]] = []    # (원형 줄, 바꿀 칸, 승계 메모)
        for i in range(head + 1, last + 1):
            cur = [grid[i - 1][j - 1] for j in cols]
            # 칸마다 '그대로' + 그 원형의 새 이름들 중 하나를 고른다
            choices = [[v] + fam.get(v, []) if isinstance(v, str) else [v] for v in cur]
            for combo in product(*choices):
                if tuple(combo) == tuple(cur) or tuple(combo) in have:
                    continue
                have.add(tuple(combo))
                swap = {cols[k]: combo[k] for k in range(len(cols)) if combo[k] != cur[k]}
                born = " · ".join(f"{cur[k]} → {combo[k]}"
                                  for k in range(len(cols)) if combo[k] != cur[k])
                rows.append((i, swap, born))

        if not rows:
            summary.append(f"{sheet}: 더할 줄 없음 · 기모 짝 갱신 {refreshed}칸")
            continue

        ops.append({"op": "insert_rows", "sheet": sheet, "at": last + 1, "count": len(rows)})
        for n, (src, swap, born) in enumerate(rows):
            dst = last + 1 + n
            ops.append({"op": "copy_row", "sheet": sheet, "src": src, "dst": dst,
                        "cols": len(grid[src - 1])})
            # ID — '아이템 스타일'만 아이템 ID를 그대로 쓴다
            if sheet == STYLE_SHEET:
                new_id = ids[list(swap.values())[0]]
            else:
                new_id = f"{prefix}{nxt + n:0{width}d}"
            ops.append({"op": "set", "sheet": sheet,
                        "cell": f"{get_column_letter(col[ID_SHEET_COL])}{dst}", "value": new_id})
            for j, value in swap.items():
                ops.append({"op": "set", "sheet": sheet,
                            "cell": f"{get_column_letter(j)}{dst}", "value": value})
            if fleece_j:
                cell = grid[src - 1][fleece_j - 1]
                if isinstance(cell, str):
                    new_cell = cell
                    for j, value in swap.items():
                        old = grid[src - 1][j - 1]
                        new_cell = _fleece_cell(new_cell, old, value, ids)
                    if new_cell != cell:
                        ops.append({"op": "set", "sheet": sheet,
                                    "cell": f"{get_column_letter(fleece_j)}{dst}",
                                    "value": new_cell})
            if reason_j:
                was = grid[src - 1][reason_j - 1]
                note = f"T-124: {born} 원형 판정 승계"
                ops.append({"op": "set", "sheet": sheet,
                            "cell": f"{get_column_letter(reason_j)}{dst}",
                            "value": f"{note} — {was}" if was else note})
        summary.append(f"{sheet}: {len(rows)}줄 ({last + 1}~{last + len(rows)})")

    wb.close()
    print("# " + " · ".join(summary), file=sys.stderr)
    return ops


def main() -> None:
    ops = plan(_families())
    if not ops:
        sys.exit("plan_pair_rows: 더할 줄이 없다 — 02가 이미 01을 따라잡았다")
    json.dump([{"file": "data/source/02_outfit_combos.xlsx", "ops": ops}], sys.stdout,
              ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
