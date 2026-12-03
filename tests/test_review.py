"""검수 시트 — 대표 상황이 실제로 전 구간을 덮나, 시트가 같게 나오나."""

import subprocess
import sys
from pathlib import Path

import pytest

from engine import load
from engine.recommend import Request, recommend

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from make_review_sheet import OUT, SITUATIONS, _request  # noqa: E402


@pytest.fixture(scope="module")
def t():
    return load.load()


def test_thirty_situations():
    assert len(SITUATIONS) == 30


def test_covers_all_bands(t):
    """기온 구간 11개 전부가 한 번 이상 나온다."""
    bands = {t.band_for(s[0])["label"] for s in SITUATIONS}
    assert bands == {b["label"] for b in t.bands}


def test_covers_sex_skin_personal_color_styles(t):
    assert {s[2] for s in SITUATIONS} == {"남성", "여성"}
    assert {s[3] for s in SITUATIONS} == {"밝은 피부", "중간 피부", "어두운 피부"}
    assert {s[4] for s in SITUATIONS} == {"모름", "봄웜", "여름쿨", "가을웜", "겨울쿨"}
    used_styles = {style for s in SITUATIONS for style in s[5]}
    assert len(used_styles) >= 10
    assert used_styles <= set(t.styles)
    assert any(s[6] for s in SITUATIONS)                       # 비 · 눈
    assert any(s[1] - s[0] >= 10 for s in SITUATIONS)          # 일교차 큰 날


def test_every_situation_yields_three_outfits(t):
    for situation in SITUATIONS:
        got = recommend(_request(situation), t)
        assert len(got["outfits"]) == 3, situation
        for outfit in got["outfits"]:
            assert outfit["items"] and outfit["reasons"]


def test_sheet_is_reproducible():
    """같은 엑셀 · 같은 코드면 같은 시트 (AGENTS 7번)."""
    run = lambda: subprocess.run(
        [sys.executable, "scripts/make_review_sheet.py"],
        cwd=ROOT, check=True, capture_output=True, text=True)
    first = run().stdout
    assert "상황 30개 · 코디 90개" in first
    assert OUT.exists()

    from openpyxl import load_workbook
    before = _snapshot(load_workbook(OUT))
    run()
    after = _snapshot(load_workbook(OUT))
    assert before == after


def _snapshot(book):
    return {name: [[c.value for c in row] for row in book[name].iter_rows()]
            for name in book.sheetnames}
