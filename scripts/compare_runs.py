#!/usr/bin/env python3
"""기준 커밋과 지금 코드로 대표 상황 30개를 돌려 결과를 표로 비교한다.

쓰는 법:
    python scripts/compare_runs.py                  # develop ↔ 지금 코드
    python scripts/compare_runs.py <기준>            # <기준> ↔ 지금 코드 (커밋 · 브랜치 · 태그)
    python scripts/compare_runs.py <기준> --rows     # 바뀐 줄 전부 보기
    python scripts/compare_runs.py --pc-off         # 퍼컬 있음 ↔ 없음 (같은 코드, 입력만 다르게)

엔진을 고쳤을 때 "무엇이 몇 줄 바뀌었는지"를 수치로 먼저 보기 위한 도구다
(`docs/NEXT.md` '일하는 방식': 원인을 수치로 보고 → 선택지 제시 → 두 사람이 결정).

- 기준 커밋은 `git worktree`로 임시 폴더에 꺼내 돌린다. 작업 중인 파일은 건드리지 않는다.
- 상황 30개는 **지금 코드의 목록**(`scripts/make_review_sheet.py`의 `SITUATIONS`)을
  양쪽에 똑같이 넣는다. 기준 커밋의 목록과 다르면 그 사실을 적어 준다.
- 엔진은 순수 함수라(AGENTS 7번) 같은 입력이면 같은 결과다. 실행 시간만 환경에 따라 다르다.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.make_review_sheet import SITUATIONS      # noqa: E402

DEFAULT_REF = "develop"

# 기준 커밋 안에서도 돌아가야 해서 이 파일을 import하지 않고 소스를 넘겨 실행한다.
DUMPER = r'''
import json, sys, time
sys.path.insert(0, ".")
from engine import load
from engine.recommend import Request, recommend

situations = json.load(sys.stdin)
tables = load.load()
started = time.perf_counter()
rows = []
for index, s in enumerate(situations, start=1):
    result = recommend(Request(temp_min=s[0], temp_max=s[1], sex=s[2], skin=s[3],
                               personal_color=s[4], styles=tuple(s[5]), wet=s[6]),
                       tables)
    for outfit in result["outfits"]:
        outers = [i for i in outfit["items"] if i["slot"] == "outer"]
        rows.append({
            "situation": index,
            "temp": f"{s[0]}~{s[1]}",
            "rank": outfit["rank"],
            "items": [f"{i['slot']}:{i['item']}:{i['color']}" for i in outfit["items"]],
            "outers": [i["item"] for i in outers],
            "outer_pair": " + ".join(
                [i["item"] for i in outers if i.get("role") != "outer2"]
                + [i["item"] for i in outers if i.get("role") == "outer2"]),
            "warmth": outfit["warmth"]["outdoor"],
        })
sys.stdout.write(json.dumps(
    {"elapsed": round(time.perf_counter() - started, 2), "rows": rows},
    ensure_ascii=False))
'''


def git(*args: str, cwd: Path = ROOT) -> str:
    """git 명령 하나를 돌려 표준출력을 돌려준다. 실패하면 메시지와 함께 멈춘다."""
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 실패:\n{done.stderr.strip()}")
    return done.stdout.strip()


def run_engine(cwd: Path, situations) -> dict:
    """그 폴더의 엔진으로 상황 목록을 돌린다."""
    done = subprocess.run([sys.executable, "-c", DUMPER], cwd=cwd,
                          input=json.dumps(situations), capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"{cwd} 엔진 실행 실패:\n{done.stderr.strip()[-2000:]}")
    return json.loads(done.stdout)


def summarize(rows: list[dict]) -> dict:
    """90줄 → 비교에 쓰는 요약 (두 겹 수 · 1순위 두 겹 · 따뜻함 · 두 겹 쌍 · 아우터 종류)."""
    two = [r for r in rows if len(r["outers"]) >= 2]
    rank1 = [r for r in rows if r["rank"] == 1]
    return {
        "rows": len(rows),
        "two_layer": len(two),
        "rank1_two_layer": len([r for r in rank1 if len(r["outers"]) >= 2]),
        "warmth": Counter(r["warmth"] for r in rows),
        "pairs": Counter(r["outer_pair"] for r in two),
        "outer_kinds": len({r["outers"][0] for r in rows if r["outers"]}),
    }


def table(rows: list[list[str]]) -> str:
    """왼쪽 맞춤 첫 열 + 오른쪽 맞춤 숫자 열."""
    widths = [max(_width(r[i]) for r in rows) for i in range(len(rows[0]))]
    out = []
    for index, row in enumerate(rows):
        cells = [_pad(row[0], widths[0])]
        cells += [_pad(c, widths[i + 1], right=True) for i, c in enumerate(row[1:])]
        out.append("  ".join(cells).rstrip())
        if index == 0:
            out.append("  ".join("-" * w for w in widths))
    return "\n".join(out)


def _width(text: str) -> int:
    """한글은 두 칸으로 센다 (터미널 폭 맞추기)."""
    return sum(2 if ord(c) > 0x1100 else 1 for c in text)


def _pad(text: str, width: int, *, right: bool = False) -> str:
    """_width 기준으로 칸을 채운다 (한글 폭을 두 칸으로 세기 때문)."""
    gap = " " * max(0, width - _width(text))
    return gap + text if right else text + gap


def warmth_text(counts: Counter) -> str:
    """따뜻함 분포를 '적당 80 · 추움 7 · 더움 3'처럼 한 줄로."""
    return " · ".join(f"{k} {counts[k]}" for k in ("적당", "추움", "더움") if counts[k])


def main(argv: list[str]) -> int:
    """기준(커밋) ↔ 지금 코드, 또는 --pc-off면 퍼컬 있음 ↔ 없음을 표로 비교한다."""
    args = [a for a in argv if not a.startswith("--")]
    show_rows = "--rows" in argv
    situations = [list(s[:5]) + [list(s[5]), s[6]] for s in SITUATIONS]

    if "--pc-off" in argv:
        # 같은 코드로 입력만 바꿔 돌린다 — 퍼스널컬러를 모두 '모름'으로.
        # '모름'은 색 규칙이 없다는 뜻이 아니라 04의 4계절 표 대신 피부 밝기 표를 쓴다
        # (P1 · P2 · D-05). 검수를 '기본 코디 먼저, 퍼컬은 나중에'로 나눠 보기 위한 모드다.
        off = [s[:4] + ["모름"] + s[5:] for s in situations]
        seasons = sum(1 for s in situations if s[4] != "모름")
        print(f"퍼컬 있음 ↔ 없음(모두 '모름') · 같은 코드 · 상황 {len(situations)}개"
              f" (그중 퍼컬이 있는 상황 {seasons}개)")
        base, now = run_engine(ROOT, situations), run_engine(ROOT, off)
        labels = ("퍼컬 있음", "퍼컬 없음")
    else:
        ref = args[0] if args else DEFAULT_REF
        base_sha = git("rev-parse", "--short", ref)
        print(f"기준 {ref} ({base_sha}) ↔ 지금 코드 · 상황 {len(situations)}개")
        tmp = Path(tempfile.mkdtemp(prefix="omoit-compare-"))
        worktree = tmp / "base"
        try:
            git("worktree", "add", "--detach", "--quiet", str(worktree), ref)
            base_situations = _situations_in(worktree)
            if base_situations is not None and base_situations != len(situations):
                print(f"※ 기준 커밋의 상황 목록은 {base_situations}개다 "
                      f"— 지금 목록으로 양쪽을 돌린다")
            base = run_engine(worktree, situations)
            now = run_engine(ROOT, situations)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(worktree)],
                           cwd=ROOT, capture_output=True, text=True)
            subprocess.run(["rm", "-rf", str(tmp)], capture_output=True, text=True)
        labels = ("기준", "지금")

    a, b = summarize(base["rows"]), summarize(now["rows"])
    changed = [(x, y) for x, y in zip(base["rows"], now["rows"]) if x["items"] != y["items"]]
    rank1_changed = [(x, y) for x, y in changed if x["rank"] == 1]
    if len(base["rows"]) != len(now["rows"]):
        print(f"※ 줄 수가 다르다: 기준 {len(base['rows'])} · 지금 {len(now['rows'])}")

    print("\n" + table([
        ["", labels[0], labels[1]],
        ["두 겹 코디", f"{a['two_layer']}/{a['rows']}", f"{b['two_layer']}/{b['rows']}"],
        ["1순위 중 두 겹", f"{a['rank1_two_layer']}/30", f"{b['rank1_two_layer']}/30"],
        ["따뜻함", warmth_text(a["warmth"]), warmth_text(b["warmth"])],
        ["아우터 종류", f"{a['outer_kinds']}가지", f"{b['outer_kinds']}가지"],
        ["실행 시간", f"{base['elapsed']}초", f"{now['elapsed']}초"],
        ["바뀐 줄", "—", f"{len(changed)}/{len(now['rows'])}"],
        ["그중 1순위", "—", f"{len(rank1_changed)}/30"],
    ]))

    names = sorted(set(a["pairs"]) | set(b["pairs"]))
    if names:
        print("\n두 겹 쌍 (겉 + 속)")
        print(table([["", labels[0], labels[1]]]
                    + [[n, str(a["pairs"].get(n, 0)), str(b["pairs"].get(n, 0))]
                       for n in names]))

    if rank1_changed:
        print("\n1순위가 바뀐 줄")
        for x, y in rank1_changed:
            print(f"  상황 {x['situation']} ({x['temp']}℃)")
            print(f"    {labels[0]}: {' | '.join(x['items'])}")
            print(f"    {labels[1]}: {' | '.join(y['items'])}")
    else:
        print("\n1순위가 바뀐 줄 없음")

    if show_rows and changed:
        print(f"\n바뀐 줄 전부 ({len(changed)})")
        for x, y in changed:
            print(f"  상황 {x['situation']} ({x['temp']}℃) {x['rank']}순위")
            print(f"    {labels[0]}: {' | '.join(x['items'])}")
            print(f"    {labels[1]}: {' | '.join(y['items'])}")
    elif changed and not show_rows:
        print(f"\n(1순위 밖까지 보려면 --rows — 바뀐 줄 {len(changed)}개)")
    return 0


def _situations_in(worktree: Path) -> int | None:
    """기준 커밋의 상황 개수 (목록이 바뀌었는지 알려 주기 위함)."""
    source = worktree / "scripts" / "make_review_sheet.py"
    if not source.exists():
        return None
    done = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.path.insert(0, '.');"
         "from scripts.make_review_sheet import SITUATIONS; print(len(SITUATIONS))"],
        cwd=worktree, capture_output=True, text=True)
    return int(done.stdout.strip()) if done.returncode == 0 else None


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
