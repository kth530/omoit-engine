"""검수 시트 — 대표 상황이 실제로 전 구간을 덮나, 시트가 같게 나오나."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from engine import load

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from make_review_sheet import (OUT, OUT_NO_PC, SITUATIONS,  # noqa: E402
                              _request, situations, write_review_sheet)


@pytest.fixture(scope="module")
def t():
    return load.load()


def test_thirty_situations():
    assert len(SITUATIONS) == 30


def test_importing_alternative_notes_does_not_overwrite_main_review(tmp_path, monkeypatch, capsys):
    """T-87: 대안 로그는 원본에 남기고 대표 검수 메모와 섞지 않는다."""
    import csv
    import review_notes

    target = tmp_path / 'case_notes.csv'
    monkeypatch.setattr(review_notes, 'NOTES', target)
    review_notes.save_notes({(24, 3): {
        '상황 번호': 24, '자리': 3, '스타일': '스포티 · 고프코어',
        '무엇이 이상한지': '대표 코디에 남긴 메모', '고칠 곳 (엔진 / 표)': '표'}})
    before = review_notes.load_notes()[(24, 3)]
    source = tmp_path / 'notes.csv'
    fields = ['상황 번호', '자리', '모드', '메모', '스타일', '아이템 · 색', '이상함']
    with source.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows([
            {'상황 번호': 24, '자리': 3, '모드': '검수 시트 상황 30개 · 퍼컬 끔 · 다른 조합',
             '메모': '[다른 조합 1] 아노락 메모', '아이템 · 색': '다른 조합을 검수할 때의 코디'},
            {'상황 번호': 22, '자리': 1, '모드': '검수 시트 상황 30개 · 퍼컬 끔',
             '메모': '새 대표 검수 메모'},
        ])
    original = source.read_bytes()
    assert review_notes.from_viewer(source) == 1
    assert review_notes.load_notes()[(24, 3)] == before
    assert review_notes.load_notes()[(22, 1)]['무엇이 이상한지'] == '새 대표 검수 메모'
    assert source.read_bytes() == original
    assert '다른 조합 메모 1줄은 원본 notes.csv에 유지' in capsys.readouterr().out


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


def test_every_situation_yields_three_outfits(t, baseline_recommend):
    for situation in SITUATIONS:
        got = baseline_recommend(_request(situation))
        assert len(got["outfits"]) == 3, situation
        for outfit in got["outfits"]:
            assert outfit["items"] and outfit["reasons"]


def test_every_piece_has_color_and_search_everywhere(t, baseline_recommend):
    """T-22 회귀 — 상황 30개 전체에서 조각마다 색 · 검색어가 있어야 한다.

    6단계에서 기모 아이템으로 바꾸면 이름이 달라져, 색을 이름으로 기록하던
    동안에는 그 자리 색이 사라졌다 (검수 시트에 빈 줄 1개).
    교체 자체가 색을 지키는지는 tests/test_warmth.py에서 따로 본다.
    """
    missing = []
    for index, situation in enumerate(SITUATIONS, start=1):
        got = baseline_recommend(_request(situation))
        for outfit in got["outfits"]:
            for item in outfit["items"]:
                if item["color"] is None or item["search"] is None:
                    missing.append((index, outfit["rank"], outfit["pair_id"],
                                    item["slot"], item["item"]))
    assert not missing, f"색 · 검색어가 빈 조각: {missing}"


def test_sheet_is_reproducible(tmp_path):
    """같은 엑셀 · 같은 코드면 같은 시트 — 값도 바이트도 (AGENTS 7번 · scripts/AGENTS).

    커밋된 review/engine_v0_review.xlsx는 건드리지 않는다. 테스트가 그 파일을 덮으면
    git이 바뀐 것으로 보기 때문이다.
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
    # 바이트까지 같아야 한다 — 만든 시각이 들어가면 다시 뽑을 때마다 git diff가 생긴다
    assert (tmp_path / "a.xlsx").read_bytes() == (tmp_path / "b.xlsx").read_bytes()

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


def test_case_notes_round_trip(tmp_path, t, baseline_recommend):
    """케이스 메모가 시트 → CSV → 시트로 돌아온다 (시트를 다시 뽑아도 남는다).

    검수 시트는 자동 생성이라 다시 뽑으면 손으로 적은 것이 날아간다. 그래서 메모의
    원본은 review/case_notes.csv에 두고 시트를 만들 때 거기서 채운다.
    """
    import review_notes
    from openpyxl import load_workbook

    sheet = tmp_path / "a.xlsx"
    # 첫 시트는 대표 검증에서 계산한 추천을 렌더링하고, CSV를 넣는 재생성은 독립 CLI로 돌린다.
    results = [(i, s, baseline_recommend(_request(s))) for i, s in enumerate(SITUATIONS, 1)]
    write_review_sheet(sheet, t, results)
    book = load_workbook(sheet)
    ws = book["코디"]
    head = [c.value for c in ws[1]]
    columns = {name: head.index(name) + 1 for name in
               ("번호", "자리", "이상함", "무엇이 이상한지", "고칠 곳 (엔진 / 표)")}
    target = next(r for r in range(2, ws.max_row + 1)
                  if (ws.cell(r, columns["번호"]).value,
                      ws.cell(r, columns["자리"]).value) == (3, 2))
    ws.cell(target, columns["이상함"], "O")
    ws.cell(target, columns["무엇이 이상한지"], "시험용 메모")
    ws.cell(target, columns["고칠 곳 (엔진 / 표)"], "엔진")
    book.save(sheet)

    notes_csv = tmp_path / "case_notes.csv"
    saved = review_notes.NOTES
    try:
        review_notes.NOTES = notes_csv
        assert review_notes.from_sheet(sheet) == 1
        notes = review_notes.load_notes(notes_csv)
        assert (3, 2) in notes and len(notes) == 1          # 적은 줄만 담는다
        assert notes[(3, 2)]["무엇이 이상한지"] == "시험용 메모"
        assert notes[(3, 2)]["메모를 적을 때의 코디"]        # 그때 코디도 같이
        # 다시 뽑아도 그 줄에 메모가 붙는다
        again = tmp_path / "b.xlsx"
        subprocess.run([sys.executable, "scripts/make_review_sheet.py", str(again)],
                       cwd=ROOT, check=True, capture_output=True,
                       env={**os.environ, "OMOIT_CASE_NOTES": str(notes_csv)})
        ws2 = load_workbook(again)["코디"]
        row = next(r for r in ws2.iter_rows(min_row=2, values_only=True)
                   if (r[columns["번호"] - 1], r[columns["자리"] - 1]) == (3, 2))
        assert row[-5] == "O" and "시험용 메모" in str(row[-4])
    finally:
        review_notes.NOTES = saved


# '코디' 시트 맨 오른쪽 노란 칸 — 사람이 적는 곳이라 대조에서 뺀다.
# 메모의 원본은 review/case_notes.csv이고, 시트에 손으로 적어도 테스트가 깨지지 않게 한다
# (적은 것은 `python scripts/review_notes.py --from-sheet`로 CSV에 모은다).
NOTE_COLUMNS = 5


def _snapshot(book):
    out = {}
    for name in book.sheetnames:
        rows = [[c.value for c in row] for row in book[name].iter_rows()]
        if name == "코디":
            rows = [row[:-NOTE_COLUMNS] for row in rows]
        out[name] = rows
    return out
