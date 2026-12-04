"""검수 시트 — 대표 상황이 실제로 전 구간을 덮나, 시트가 같게 나오나."""

import subprocess
import sys
from pathlib import Path

import pytest

from engine import load
from engine.recommend import Request, recommend

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from make_review_sheet import (OUT, OUT_NO_PC, SITUATIONS,  # noqa: E402
                              _request, situations)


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


def test_every_piece_has_color_and_search_everywhere(t):
    """T-22 회귀 — 상황 30개 전체에서 조각마다 색 · 검색어가 있어야 한다.

    6단계에서 기모 아이템으로 바꾸면 이름이 달라져, 색을 이름으로 기록하던
    동안에는 그 자리 색이 사라졌다 (검수 시트에 빈 줄 1개).
    교체 자체가 색을 지키는지는 tests/test_warmth.py에서 따로 본다.
    """
    missing = []
    for index, situation in enumerate(SITUATIONS, start=1):
        got = recommend(_request(situation), t)
        for outfit in got["outfits"]:
            for item in outfit["items"]:
                if item["color"] is None or item["search"] is None:
                    missing.append((index, outfit["rank"], outfit["pair_id"],
                                    item["slot"], item["item"]))
    assert not missing, f"색 · 검색어가 빈 조각: {missing}"


def test_sheet_is_reproducible(tmp_path):
    """같은 엑셀 · 같은 코드면 같은 시트 (AGENTS 7번).

    커밋된 review/engine_v0_review.xlsx는 건드리지 않는다. openpyxl이 쓰는 zip은
    내용이 같아도 바이트가 달라서, 테스트가 그 파일을 덮으면 git이 매번 바뀐 것으로 본다.
    """
    from openpyxl import load_workbook

    def run(out):
        done = subprocess.run(
            [sys.executable, "scripts/make_review_sheet.py", str(out)],
            cwd=ROOT, check=True, capture_output=True, text=True)
        assert "상황 30개 · 코디 90개" in done.stdout
        return _snapshot(load_workbook(out))

    first = run(tmp_path / "a.xlsx")
    second = run(tmp_path / "b.xlsx")
    assert first == second

    # 커밋된 시트도 같은 값이어야 한다 (엔진을 고치면 다시 뽑아 커밋한다)
    assert OUT.exists()
    assert _snapshot(load_workbook(OUT)) == first


def test_no_pc_sheet(tmp_path):
    """--no-pc 시트: 상황 30개의 퍼컬이 모두 '모름'이고, 커밋된 것과 값이 같다.

    검수를 '퍼컬 없이 기본 코디 먼저, 그다음 퍼컬 켜고 바뀐 곳만'으로 나눠 보기 위한
    시트다. 퍼컬이 있는 시트(review/engine_v0_review.xlsx)는 그대로 둔다.
    """
    from openpyxl import load_workbook

    assert [s[4] for s in situations(no_pc=True)] == ["모름"] * len(SITUATIONS)
    # 퍼컬 말고는 그대로다
    for before, after in zip(SITUATIONS, situations(no_pc=True)):
        assert before[:4] == after[:4] and before[5:] == after[5:]

    out = tmp_path / "no_pc.xlsx"
    done = subprocess.run(
        [sys.executable, "scripts/make_review_sheet.py", str(out), "--no-pc"],
        cwd=ROOT, check=True, capture_output=True, text=True)
    assert "상황 30개 · 코디 90개" in done.stdout
    fresh = load_workbook(out)
    head = [c.value for c in fresh["상황 30개"][1]]
    column = head.index("퍼스널컬러")
    values = {row[column] for row in fresh["상황 30개"].iter_rows(min_row=2,
                                                                 values_only=True)}
    assert values == {"모름"}
    assert "퍼스널컬러 없음" in fresh["안내"]["A1"].value

    assert OUT_NO_PC.exists(), "python scripts/make_review_sheet.py --no-pc 를 돌려 커밋한다"
    assert _snapshot(load_workbook(OUT_NO_PC)) == _snapshot(fresh)
    # 퍼컬 있는 시트와는 달라야 한다 (안 다르면 퍼컬이 아무 영향이 없다는 뜻)
    assert _snapshot(load_workbook(OUT)) != _snapshot(fresh)


def _snapshot(book):
    return {name: [[c.value for c in row] for row in book[name].iter_rows()]
            for name in book.sheetnames}
