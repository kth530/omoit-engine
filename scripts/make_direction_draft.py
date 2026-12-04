#!/usr/bin/env python3
"""03 '조건'의 '방향' 18줄 → docs/color_direction_draft.md 초안.

쓰는 법 (변환을 먼저 돌린 뒤):
    python scripts/convert_tables.py
    python scripts/make_direction_draft.py

두 사람이 초안을 확인해 엑셀 '조건' 시트에 '상의 쪽 색' · '하의 쪽 색' 열을 넣으면,
scripts/convert/c03.py의 문장 파싱을 지우고 그 열을 읽는다. 그때 이 스크립트도 지운다.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "color_direction_draft.md"

# 스크립트가 문장에서 못 읽은 줄에 붙이는 설명 (사람이 판단할 거리)
NOTES = {
    ("흰색", "버건디"):
        "원문이 `하의 버건디`를 **하지 말라는** 쪽으로 말한다. 뜻을 그대로 옮기면 "
        "`상의 쪽 = 버건디 · 하의 쪽 = 흰색`이 되는데, 문장이 금지형이라 스크립트가 "
        "'버건디 상의'를 읽을 근거가 없다. 03 '색 역할'의 \"버건디 방향 조건 8건이 모두 "
        "'버건디 상의일 때'\"와도 맞으니 **버건디 = 상의**로 보면 될 듯하다 (확인만 필요).",
    ("흰색", "브라운"):
        "원문 `흰색 상의면 약해짐`은 **지시가 아니라 주의**다. '흰색을 상의로 두면 조합이 "
        "약해진다'로 읽으면 `상의 쪽 = 브라운`이고, '흰색 상의일 때의 조합이다'로 읽으면 "
        "반대가 된다. 이 쌍의 최종 판정은 `추천`이고 진하기 조건(`어두운 브라운일 때`)이 "
        "따로 붙어 있어, **방향을 아예 안 걸고 양쪽 다 허용**하는 선택도 가능하다.",
}

DEFER_WHY = {
    "진하기": "`다크 브라운` · `톤다운 버건디` · `짙은 카키`처럼 같은 색의 진하기를 가리는데, "
              "우리 색은 14개 플랫이고 아이템에 진하기 속성이 없다",
    "레이어드": "상하의로는 보류여도 레이어드로는 허용하는 쌍. 03 '색 역할 · 레이어드' B표의 "
                "상태(`근거 충분` 7 · `방향 확인 필요` 4 · `안 됨` 1 · `스냅만` 23)와 함께 정해야 한다",
    "아이템": "`흰티보다 셔츠로` 처럼 아이템 종류에 걸린 조건. 색 판정과 아이템 판정이 섞인다",
}


def main() -> int:
    """03 '조건'의 방향 줄을 모아 docs/color_direction_draft.md 초안을 쓴다.

    엑셀에 '상의 쪽 색' 열이 생기면 이 스크립트는 지운다 (T-14).
    """
    build = ROOT / "data" / "build" / "03_conditions.json"
    if not build.exists():
        print("data/build/03_conditions.json이 없다 — python scripts/convert_tables.py 먼저")
        return 1

    rows = json.loads(build.read_text(encoding="utf-8"))["rows"]
    direction = [r for r in rows if r["kind"] == "방향"]

    out: list[str] = []
    add = out.append
    add(f"# 색 조건 '방향' {len(direction)}줄 — 상의 쪽 · 하의 쪽 초안\n")
    add("> `data/source/03_color_pairs.xlsx` '조건' 시트의 `종류 = 방향` 줄을 "
        "`scripts/make_direction_draft.py`가 문장에서 읽은 결과다. 손으로 고치지 말고 "
        "확인 결과는 엑셀에 적는다.\n")
    add("> **두 사람이 확인한 뒤 엑셀 '조건' 시트에 `상의 쪽 색` · `하의 쪽 색` 열로 넣는다.** "
        "열이 생기면 `scripts/convert/c03.py`의 문장 파싱(`_parse_direction`)과 이 스크립트를 지운다.\n")
    add("왜 필요한가: 색 배치 규칙 R3이 '조건 시트의 방향을 지킴'이라 엔진이 "
        "'어느 색이 상의인가'를 알아야 하는데, 지금은 자유 서술이라 문장 꼴이 일곱 가지쯤 섞여 있다.\n")

    add("| 색 1 | 색 2 | 상의 쪽 색 | 하의 쪽 색 | 원문 (엑셀 '조건') | 최종 판정 |")
    add("|---|---|---|---|---|---|")
    need = []
    for r in direction:
        side = r.get("side")
        if side:
            top, bottom = side["top"], side["bottom"]
        else:
            top = bottom = "**확인 필요**"
            need.append(r)
        add(f"| {r['color_a']} | {r['color_b']} | {top} | {bottom} | {r['text']} | {r['grade']} |")
    add("")
    add(f"읽은 줄 {len(direction) - len(need)}개 · 확인 필요 {len(need)}개\n")

    add(f"## 확인 필요 {len(need)}줄 — 무엇이 애매한가\n")
    for r in need:
        add(f"### {r['color_a']}–{r['color_b']} (`{r['text']}`, 최종 판정 {r['grade']})\n")
        add(NOTES.get((r["color_a"], r["color_b"]),
                      f"스크립트가 못 읽은 이유: {r.get('confirm_needed', '')}") + "\n")

    add("## v0에서 쓰지 않는 조건 (OPEN_QUESTIONS OQ-11 ~ OQ-13)\n")
    counts = Counter(r["kind"] for r in rows if r["kind"] != "방향")
    add("| 종류 | 줄 수 | v0에서 못 쓰는 이유 |")
    add("|---|---|---|")
    for kind in ("진하기", "레이어드", "아이템"):
        add(f"| {kind} | {counts[kind]} | {DEFER_WHY[kind]} |")
    add("")

    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)} — 방향 {len(direction)}줄 (확인 필요 {len(need)}줄)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
