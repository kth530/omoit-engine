#!/usr/bin/env python3
"""엑셀(xlsx)의 '고칠 셀만' LibreOffice로 고치고 재계산해 저장한다.

**사용자가 요청할 때만 쓴다** (AGENTS.md 1번). 엑셀은 표의 원본이라 기본은 사람이
직접 고치는 것이고, 코드로 고치는 건 셀이 많거나 줄을 나눌 때처럼 손으로 하기 번거로운
작업을 요청받은 경우다.

**openpyxl로 저장하지 않는 이유**: 드롭다운(데이터 유효성) · 조건부 서식이 날아갈 수 있고
**수식 계산값 캐시가 지워진다** — 재계산 전까지 변환 스크립트가 빈 값을 읽는다.
LibreOffice는 문서를 그대로 들고 있다가 `calculateAll()` 뒤 원래 형식으로 저장한다.

쓰는 법
-------
    python scripts/edit_excel.py <계획.json>          # 고치고 전후 서식 비교까지
    python scripts/edit_excel.py <계획.json> --dry-run  # 계획만 확인 (파일은 안 건드림)

계획 파일 (JSON): 파일마다 할 일을 순서대로 적는다.

    [
      {
        "file": "data/source/01_weather_items.xlsx",
        "ops": [
          {"op": "set",  "sheet": "안내",      "cell": "B1", "value": "… v1.3"},
          {"op": "set",  "sheet": "기온별 후보", "cell": "F18",
           "kind": "f", "value": "=계산.CS77"},
          {"op": "insert_rows", "sheet": "아우터 두 겹", "at": 28, "count": 1},
          {"op": "delete_rows", "sheet": "아우터 두 겹", "at": 28, "count": 1},
          {"op": "copy_row",    "sheet": "아우터 두 겹", "src": 27, "dst": 28,
           "last_col": 10}
        ]
      }
    ]

`delete_cols`는 열을 지운다 (`{"op": "delete_cols", "sheet": "아이템 속성", "at": 15,
"count": 2}` — `at`은 엑셀처럼 1부터 센 열 번호, O열이면 15). `delete_sheet` ·
`rename_sheet`는 시트를 통째로 지우거나 이름을 바꾼다
(`{"op": "rename_sheet", "name": "아이템 속성", "to": "아이템 색"}`).
**열을 지우면 뒤쪽 열의 드롭다운 · 조건부 서식 범위도 같이 당겨진다** — 지우려는 열을
참조하는 수식이 다른 시트에 없는지 먼저 확인한다 (있으면 `#REF!`가 된다).

`add_sheet`는 시트를 새로 만든다 (`{"op": "add_sheet", "name": "아우터 × 상의", "at": 9}` —
`at`은 0부터 세는 자리). 이미 있으면 아무 일도 하지 않는다.

`copy_cells`는 기존 셀의 값·서식을 새 열에 이어 쓸 때 쓴다
(`{"op": "copy_cells", "sheet": "아이템 속성", "src": "R2:R87", "dst": "AB2",
"copy_width": true}`). T-88: 새 소재 열도 기존 검색어 열의 서식·열 너비를 따른다.
`wrap_text`는 지정 셀의 줄바꿈 서식을 유지할 때 쓴다 (`cell`: "B2", `value`: false).

`sheet`는 이름(권장) 또는 0부터 세는 번호. `kind`는 `s`(글자, 기본) · `f`(수식) ·
`n`(숫자) · `clear`(비우기). 줄 번호 · 열 번호는 **엑셀처럼 1부터**, `insert_rows`의
`at`은 "그 줄 앞에 넣는다"는 뜻이다.

주의할 점 (12/4에 쓰면서 걸린 것)
--------------------------------
- **수식은 Calc 문법으로 쓴다** — 시트 구분이 `!`가 아니라 `.`다 (`=계산.CS77`).
  xlsx로 저장될 때 `=계산!CS77`로 바뀐다. `!`로 쓰면 `#NAME?`가 된다.
- **줄을 넣은 뒤에는 `copy_row`로 짝 줄을 복사하고 값만 덮어쓴다.** 줄마다 배경색 ·
  글자색이 다른 표(02 '아우터 두 겹'의 등급 색)에서 그냥 넣으면 아래 줄 서식을 물려받는다.
- 왕복하면 **혼자 병합된 1칸이 풀리고** 빈 drawing · `sharedStrings.xml` ·
  `docProps/custom.xml`이 생긴다. 값 · 서식에는 영향이 없다.
- 고친 뒤 이 스크립트가 유효성 · 조건부 서식 · 병합 · 수식 수를 전후로 비교해 보여준다.
  **엑셀을 고쳤으면 `python scripts/convert_tables.py`를 다시 돌리고 커밋한다**
  (`tests/test_convert.py::test_source_excel_untouched`가 커밋 전까지 실패한다).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
SOFFICE = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
KINDS = ("s", "f", "n", "clear")

# LibreOffice 프로필에 넣는 Basic 모듈. 한글은 넣지 않고 UTF-8 파일로 읽는다
# (매크로 소스 인코딩에 기대지 않기 위해). 줄바꿈은 {{LF}}로 주고받는다.
MODULE = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE script:module PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "module.dtd">
<script:module xmlns:script="http://openoffice.org/2000/script" script:name="Module1" script:language="StarBasic">
Sub ApplyEdits
  Dim sfa As Object, inp As Object, tis As Object
  Dim sLine As String, parts() As String
  Dim oDoc As Object, oSheet As Object, oCell As Object
  Dim srcAddr As New com.sun.star.table.CellRangeAddress
  Dim dstAddr As New com.sun.star.table.CellAddress
  sfa = createUnoService("com.sun.star.ucb.SimpleFileAccess")
  inp = sfa.openFileRead("%PLAN_URL%")
  tis = createUnoService("com.sun.star.io.TextInputStream")
  tis.setInputStream(inp)
  tis.setEncoding("UTF-8")
  Do While Not tis.isEOF()
    sLine = tis.readLine()
    If Len(sLine) &gt; 0 Then
      parts = Split(sLine, Chr(9))
      Select Case parts(0)
      Case "OPEN"
        oDoc = StarDesktop.loadComponentFromURL(ConvertToURL(parts(1)), "_blank", 0, Array())
      Case "SHEET"
        If IsNumeric(parts(1)) Then
          oSheet = oDoc.Sheets.getByIndex(CInt(parts(1)))
        Else
          oSheet = oDoc.Sheets.getByName(parts(1))
        End If
      Case "SET"
        oCell = oSheet.getCellRangeByName(parts(1))
        If parts(2) = "f" Then
          oCell.setFormula(Join(Split(parts(3), "{{LF}}"), Chr(10)))
        ElseIf parts(2) = "n" Then
          oCell.setValue(CDbl(parts(3)))
        ElseIf parts(2) = "clear" Then
          oCell.setString("")
        Else
          oCell.setString(Join(Split(parts(3), "{{LF}}"), Chr(10)))
        End If
      Case "ADDSHEET"
        If Not oDoc.Sheets.hasByName(parts(1)) Then
          oDoc.Sheets.insertNewByName(parts(1), CInt(parts(2)))
        End If
      Case "INSROW"
        oSheet.Rows.insertByIndex(CInt(parts(1)) - 1, CInt(parts(2)))
      Case "DELROW"
        oSheet.Rows.removeByIndex(CInt(parts(1)) - 1, CInt(parts(2)))
      Case "COPYROW"
        srcAddr.Sheet = oSheet.RangeAddress.Sheet
        srcAddr.StartRow = CInt(parts(1)) - 1
        srcAddr.EndRow = CInt(parts(1)) - 1
        srcAddr.StartColumn = 0
        srcAddr.EndColumn = CInt(parts(3)) - 1
        dstAddr.Sheet = srcAddr.Sheet
        dstAddr.Row = CInt(parts(2)) - 1
        dstAddr.Column = 0
        oSheet.copyRange(dstAddr, srcAddr)
      Case "SAVE"
        oDoc.calculateAll()
        oDoc.store()
        oDoc.close(False)
      Case "DELCOL"
        oSheet.Columns.removeByIndex(CInt(parts(1)) - 1, CInt(parts(2)))
      Case "DELSHEET"
        If oDoc.Sheets.hasByName(parts(1)) Then
          oDoc.Sheets.removeByName(parts(1))
        End If
      Case "RENSHEET"
        oDoc.Sheets.getByName(parts(1)).Name = parts(2)
      Case "COPYCELLS"
        srcAddr = oSheet.getCellRangeByName(parts(1)).getRangeAddress()
        dstAddr.Sheet = oSheet.RangeAddress.Sheet
        dstAddr.Column = oSheet.getCellRangeByName(parts(2)).RangeAddress.StartColumn
        dstAddr.Row = oSheet.getCellRangeByName(parts(2)).RangeAddress.StartRow
        oSheet.copyRange(dstAddr, srcAddr)
        If parts(3) = "1" Then
          oSheet.Columns.getByIndex(dstAddr.Column).Width = oSheet.Columns.getByIndex(srcAddr.StartColumn).Width
        End If
      Case "WRAP"
        oSheet.getCellRangeByName(parts(1)).IsTextWrapped = (parts(2) = "1")
      End Select
    End If
  Loop
  tis.closeInput()
  StarDesktop.terminate()
End Sub
</script:module>
'''

LIB_INDEX = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:libraries PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "libraries.dtd">
<library:libraries xmlns:library="http://openoffice.org/2000/library" xmlns:xlink="http://www.w3.org/1999/xlink">
 <library:library library:name="Standard" library:link="false"/>
</library:libraries>
'''

LIB_STANDARD = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:library PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "library.dtd">
<library:library xmlns:library="http://openoffice.org/2000/library" library:name="Standard" library:readonly="false" library:passwordprotected="false">
 <library:element library:name="Module1"/>
</library:library>
'''


# ----------------------------------------------------------------- 계획 읽기

def plan_lines(jobs: list[dict]) -> list[str]:
    """계획(JSON) → 매크로가 읽는 TSV 줄. 여기서 값도 함께 검사한다."""
    lines: list[str] = []
    for job in jobs:
        path = (ROOT / job["file"]).resolve() if not Path(job["file"]).is_absolute() \
            else Path(job["file"])
        if not path.exists():
            raise SystemExit(f"파일이 없다: {path}")
        lines.append(f"OPEN\t{path}")
        sheet = object()
        for op in job["ops"]:
            kind = op.get("op", "set")
            if "sheet" in op and op["sheet"] != sheet:
                sheet = op["sheet"]
                lines.append(f"SHEET\t{sheet}")
            if kind == "set":
                value = op.get("value", "")
                how = op.get("kind", "s")
                if how not in KINDS:
                    raise SystemExit(f"모르는 kind: {how} (쓸 수 있는 것: {KINDS})")
                text = str(value).replace("\n", "{{LF}}")
                if "\t" in text:
                    raise SystemExit(f"값에 탭을 넣을 수 없다: {op['cell']}")
                lines.append(f"SET\t{op['cell']}\t{how}\t{text}")
            elif kind == "add_sheet":
                # 새 시트는 이름만 만든다 (값은 뒤따르는 set들이 채운다)
                lines.append(f"ADDSHEET\t{op['name']}\t{op.get('at', 0)}")
                sheet = object()
            elif kind == "insert_rows":
                lines.append(f"INSROW\t{op['at']}\t{op.get('count', 1)}")
            elif kind == "delete_rows":
                lines.append(f"DELROW\t{op['at']}\t{op.get('count', 1)}")
            elif kind == "delete_cols":
                lines.append(f"DELCOL\t{op['at']}\t{op.get('count', 1)}")
            elif kind == "delete_sheet":
                lines.append(f"DELSHEET\t{op['name']}")
                sheet = object()
            elif kind == "rename_sheet":
                lines.append(f"RENSHEET\t{op['name']}\t{op['to']}")
                sheet = object()
            elif kind == "copy_row":
                lines.append(f"COPYROW\t{op['src']}\t{op['dst']}\t{op.get('last_col', 30)}")
            elif kind == "copy_cells":
                lines.append(f"COPYCELLS\t{op['src']}\t{op['dst']}\t{int(bool(op.get('copy_width')))}")
            elif kind == "wrap_text":
                lines.append(f"WRAP\t{op['cell']}\t{int(bool(op['value']))}")
            else:
                raise SystemExit(f"모르는 op: {kind}")
        lines.append("SAVE")
    return lines


# -------------------------------------------------------------- 서식 세어 보기

def inventory(path: Path) -> dict:
    """유효성 · 조건부 서식 · 병합 · 수식 수 — 고치기 전후로 비교한다."""
    wb = load_workbook(path, data_only=False)
    out: dict = {}
    for name in wb.sheetnames:
        ws = wb[name]
        formulas = filled = 0
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                filled += 1
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formulas += 1
        out[name] = {
            "칸": f"{ws.max_row}x{ws.max_column}",
            "채운 칸": filled,
            "수식": formulas,
            "드롭다운": len(ws.data_validations.dataValidation),
            "조건부 서식": len(ws.conditional_formatting._cf_rules),
            "병합": len(ws.merged_cells.ranges),
            "그림": len(getattr(ws, "_images", [])),
        }
    with zipfile.ZipFile(path) as zf:
        out["_파일 수"] = len(zf.namelist())
    return out


def report_diff(before: dict, after: dict) -> None:
    """고치기 전후 inventory를 대조해 달라진 것만 출력한다 (서식이 날아갔는지 확인)."""
    gone = [s for s in before if s not in after]
    if gone:
        print(f"  !! 시트가 사라졌다: {gone}")
    for name, was in before.items():
        now = after.get(name)
        if not isinstance(was, dict) or now is None:
            continue
        diffs = {k: (v, now[k]) for k, v in was.items() if v != now[k]}
        if diffs:
            print(f"  {name}: " + " · ".join(
                f"{k} {a} → {b}" for k, (a, b) in diffs.items()))


# ----------------------------------------------------------------- 실행

def apply(jobs: list[dict], *, backup_dir: Path | None = None) -> None:
    """계획대로 엑셀을 고친다 — 전후 서식 비교 · 저장 뒤 값 확인까지 한다."""
    lines = plan_lines(jobs)
    if not SOFFICE.exists():
        raise SystemExit(f"LibreOffice가 없다: {SOFFICE}")

    paths = [Path(job["file"]) if Path(job["file"]).is_absolute()
             else (ROOT / job["file"]) for job in jobs]
    before = {p: inventory(p) for p in paths}
    if backup_dir:
        backup_dir.mkdir(parents=True, exist_ok=True)
        for p in paths:
            shutil.copy2(p, backup_dir / p.name)
        print(f"고치기 전 사본: {backup_dir}")

    with tempfile.TemporaryDirectory(prefix="omoit-lo-") as tmp:
        work = Path(tmp)
        profile = work / "profile"
        plan = work / "plan.tsv"
        plan.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # LibreOffice가 프로필을 먼저 만들게 한다 — 빈 폴더에 매크로만 넣으면
        # 첫 실행이 Basic 목록(script.xlc)을 새로 써서 매크로가 조용히 무시된다.
        subprocess.run(
            [str(SOFFICE), "--headless", "--norestore", "--nolockcheck",
             "--terminate_after_init", f"-env:UserInstallation={profile.as_uri()}"],
            capture_output=True, text=True, env=dict(os.environ), timeout=300)
        basic = profile / "user" / "basic" / "Standard"
        basic.mkdir(parents=True, exist_ok=True)
        (basic.parent / "script.xlc").write_text(LIB_INDEX, encoding="utf-8")
        (basic / "script.xlb").write_text(LIB_STANDARD, encoding="utf-8")
        (basic / "Module1.xba").write_text(
            MODULE.replace("%PLAN_URL%", plan.as_uri()), encoding="utf-8")

        done = subprocess.run(
            [str(SOFFICE), "--headless", "--norestore", "--nolockcheck",
             f"-env:UserInstallation={profile.as_uri()}",
             "macro:///Standard.Module1.ApplyEdits"],
            capture_output=True, text=True, env=dict(os.environ), timeout=900)
    noise = ("Fontconfig", "cachedir")
    chatter = [l for l in (done.stdout + done.stderr).splitlines()
               if l.strip() and not any(n in l for n in noise)]
    if chatter:
        print("\n".join(chatter))
    if done.returncode != 0:
        raise SystemExit(f"LibreOffice가 실패했다 (exit {done.returncode})")

    verify(jobs)
    for p in paths:
        print(f"\n{p.relative_to(ROOT) if p.is_relative_to(ROOT) else p} — 전후 차이")
        report_diff(before[p], inventory(p))
    print("\n다음: python scripts/convert_tables.py → pytest → 검수 시트 재생성")


def verify(jobs: list[dict]) -> None:
    """저장된 파일을 다시 읽어 `set`이 실제로 들어갔는지 확인한다.

    매크로가 등록되지 않으면 LibreOffice는 **아무 일도 하지 않고 조용히 성공으로**
    끝난다 (12/4에 겪음 — 빈 프로필에 매크로만 넣었을 때). 그걸 모르고 지나가면
    "고쳤다"는 보고가 거짓이 되므로 여기서 다시 읽어 대조한다.
    """
    problems = []
    for job in jobs:
        path = Path(job["file"]) if Path(job["file"]).is_absolute() else ROOT / job["file"]
        wb = load_workbook(path, data_only=False)
        sheet = None
        for op in job["ops"]:
            if "sheet" in op:
                sheet = op["sheet"]
            if op.get("op", "set") != "set":
                continue          # 줄 넣기 · 복사는 값으로 확인할 수 없다
            ws = wb.worksheets[sheet] if isinstance(sheet, int) else wb[sheet]
            got = ws[op["cell"]].value
            want, how = op.get("value", ""), op.get("kind", "s")
            if how == "clear":
                ok = got in (None, "")
            elif how == "n":
                ok = got is not None and abs(float(got) - float(want)) < 1e-9
            elif how == "f":
                ok = isinstance(got, str) and got.startswith("=")
            else:
                ok = str(got) == str(want)
            if not ok:
                problems.append(f"{path.name} {sheet}!{op['cell']}: "
                                f"넣으려던 값이 안 들어갔다 (지금 {got!r})")
    if problems:
        raise SystemExit("저장은 됐지만 값이 안 맞다 — 매크로가 안 돌았을 수 있다:\n  "
                         + "\n  ".join(problems))
    print("확인: set 지시가 파일에 모두 들어갔다")


def main(argv: list[str]) -> int:
    """계획 파일(JSON)을 읽어 지시를 보여주고, --dry-run이 아니면 적용한다."""
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 1
    jobs = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    if isinstance(jobs, dict):
        jobs = [jobs]
    lines = plan_lines(jobs)
    print(f"계획: 파일 {len(jobs)}개 · 지시 {len(lines)}줄")
    for line in lines:
        print("  " + line.replace("\t", " | ")[:160])
    if "--dry-run" in argv:
        print("\n--dry-run이라 파일은 고치지 않았다")
        return 0
    apply(jobs, backup_dir=Path(args[1]) if len(args) > 1 else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
