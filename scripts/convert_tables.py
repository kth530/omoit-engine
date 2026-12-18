#!/usr/bin/env python3
"""data/source의 엑셀 5개 → data/build/*.json (+ 표끼리 검사).

쓰는 법:
    python scripts/convert_tables.py

엑셀은 읽기만 한다 (AGENTS.md 1번). data/build는 이 스크립트로만 만든다 (data/AGENTS.md).
같은 엑셀이면 같은 바이트가 나온다 — 키 순서를 고정하고 시각 · 랜덤을 쓰지 않는다.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))      # 변환이 엔진의 '붙이는 기온' 해석을 그대로 쓴다

from convert import c01, c02, c03, c04, c05, checks  # noqa: E402

BUILD = ROOT / "data" / "build"
SOURCES = {
    "01_weather_items.xlsx": "옷 · 날씨표",
    "02_outfit_combos.xlsx": "옷 조합표",
    "03_color_pairs.xlsx": "색조합표",
    "04_personal_color.xlsx": "퍼스널컬러표",
    # T-125: 01에 있던 주력 · 보조 색 칸을 따로 뺀 파일 (2026-12-18 회의 B안)
    "05_item_colors.xlsx": "아이템 색표",
}


def main() -> int:
    """엑셀 5개를 읽어 data/build의 JSON을 쓰고, 검사 결과 · 경고를 출력한다.

    경고는 코드(B1 · C3 …)와 문구로 모아 `_meta.json`에도 남긴다 — 엑셀을 고쳐야
    풀리는 것(B)과 v0에서 안 쓰기로 한 것(C)을 구분해 보기 위함이다.
    """
    # Windows cp949 콘솔/서브프로세스에서 UnicodeEncodeError('–' 등)가 나지 않게 UTF-8로 맞춘다 (T-118).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    warnings: list[tuple[str, str]] = []

    def warn(code: str, message: str) -> None:
        """변환 중 발견한 것을 경고로 모은다 (출력 + _meta.json)."""
        warnings.append((code, message))

    data: dict[str, dict] = {}
    for module in (c01, c02, c03, c04, c05):
        data.update(module.convert(warn))

    summary = checks.run(data, warn)

    BUILD.mkdir(parents=True, exist_ok=True)
    data["_meta"] = _meta(summary, warnings)

    written = []
    for name in sorted(data):
        path = BUILD / f"{name}.json"
        text = json.dumps(data[name], ensure_ascii=False, indent=2, sort_keys=False) + "\n"
        path.write_text(text, encoding="utf-8")
        written.append(path.name)

    _report(written, summary, warnings)
    return 0


def _meta(summary: dict, warnings: list[tuple[str, str]]) -> dict:
    """data/build/_meta.json 내용 — 데이터 버전 · 엑셀 해시 · 검사 요약 · 경고."""
    return {
        "_note": "변환 스크립트가 만든다. 손으로 고치지 않는다.",
        "generated_by": "scripts/convert_tables.py",
        "data_versions": _data_versions(),
        "sources": [
            {
                "file": f"data/source/{name}",
                "table": label,
                "sha256": _sha256(ROOT / "data" / "source" / name),
            }
            for name, label in SOURCES.items()
        ],
        "checks": summary,
        "warnings": [{"code": code, "message": message} for code, message in warnings],
    }


def _data_versions() -> dict[str, str]:
    """docs/DECISIONS.md의 '데이터 버전' 표를 읽는다 (버전의 원본은 그 문서)."""
    text = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    out = {}
    for line in text.splitlines():
        match = re.match(r"\|\s*`data/source/([^`]+)`\s*\|\s*(.+?)\s*\|\s*$", line)
        if match:
            out[match.group(1)] = match.group(2)
    return out


def _sha256(path: Path) -> str:
    """엑셀 파일 해시 — 어느 엑셀로 만든 JSON인지 _meta.json에 남긴다."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _report(written: list[str], summary: dict, warnings: list[tuple[str, str]]) -> None:
    """사람이 보는 요약을 출력한다 (쓴 파일 수 · 이름 검사 · 재계산 대조 · 경고)."""
    print(f"data/build/ 에 JSON {len(written)}개를 썼다")
    names = summary["names"]
    print(f"  이름 검사  : 아이템 01 {names['items_01']}개 · 02 {names['items_02']}개 / "
          f"색 {names['colors']}개 / 스타일 {names['styles']}개")
    print(f"  기온 구간  : {summary['temp_bands']['bands']}개, "
          f"재계산 대조 차이 {summary['temp_bands']['diffs']}건")
    print(f"  색 짝      : {summary['color_matrix']['pairs']}쌍, "
          f"조합표 대조 차이 {summary['color_matrix']['mismatches']}건")

    if not warnings:
        print("\n경고 없음")
        return
    print(f"\n경고 {len(warnings)}건")
    for code, message in warnings:
        print(f"  [{code}] {message}")


if __name__ == "__main__":
    raise SystemExit(main())
