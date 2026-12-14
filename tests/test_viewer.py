"""검수 뷰어 — 템플릿을 고쳐 쓴 결과가 브라우저에서 실제로 돌아갈 모양인가.

JS를 여기서 실행하지는 못하니(node · playwright 없음), **페이지가 죽는 두 가지**를
대신 본다:
  1. 템플릿 스크립트가 찾는 id가 HTML에 다 있나
     — 안 쓰는 칸을 지워 버렸더니 getElementById(...).onclick 이 null에서 터져
       스크립트가 통째로 멈추고 "데이터를 불러오는 중…"에서 안 넘어갔다.
  2. 어댑터가 템플릿이 읽는 키를 다 채우나
"""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "viewer"))

import adapter      # noqa: E402
import page         # noqa: E402
from engine import load                              # noqa: E402
from engine.recommend import Request, recommend      # noqa: E402

MODES = [
    pytest.param(False, False, id="직접 입력"),
    pytest.param(True, True, id="검수 시트 상황 30개"),
]


@pytest.fixture(scope="module")
def t():
    return load.load()


@pytest.fixture(scope="module")
def data(t):
    request = Request(temp_min=2, temp_max=13, sex="남성", skin="밝은 피부",
                      personal_color="모름", styles=("캐주얼",))
    return adapter.to_page_data([(1, request, recommend(request, t))], t), t


def build(data, *, nav, stats, start=1):
    return page.build(data[0], start_no=start, show_nav=nav, show_stats=stats,
                      subtitle="테스트")


@pytest.mark.parametrize("nav,stats", MODES)
def test_every_element_the_script_touches_exists(data, nav, stats):
    """안 쓰는 칸은 지우지 말고 숨긴다 — 지우면 스크립트가 null에서 멈춘다."""
    html = build(data, nav=nav, stats=stats)
    wanted = set(re.findall(r'getElementById\("([^"]+)"\)', html))
    present = set(re.findall(r'id="([^"]+)"', html))
    assert wanted, "템플릿이 getElementById를 안 쓴다 — 패치 대상이 바뀌었나?"
    assert wanted <= present, f"HTML에 없는 id: {sorted(wanted - present)}"


@pytest.mark.parametrize("nav,stats", MODES)
def test_version_picker_and_fetch_are_gone(data, nav, stats):
    html = build(data, nav=nav, stats=stats)
    for gone in ('id="ver"', "data.json", "data_v2.json", "data_before.json",
                 "Promise.all", "fetch(", "localStorage", 'id="copy"',
                 'class="review"'):
        assert gone not in html, f"{gone} 가 남아 있다"


@pytest.mark.parametrize("nav,stats", MODES)
def test_data_is_injected_and_rendered(data, nav, stats):
    html = build(data, nav=nav, stats=stats, start=1)
    assert 'D={"scen"' in html
    assert "render(1);" in html
    assert ("stats();" in html) is stats


def test_template_change_is_loud(monkeypatch, tmp_path, data):
    """템플릿에서 고칠 자리가 사라지면 조용히 넘어가지 않고 멈춘다."""
    broken = tmp_path / "look_template.html"
    broken.write_text(
        page.TEMPLATE.read_text(encoding="utf-8").replace('id="ver"', 'id="x"', 1),
        encoding="utf-8")
    monkeypatch.setattr(page, "TEMPLATE", broken)
    with pytest.raises(page.TemplateChanged):
        build(data, nav=False, stats=False)


# ------------------------------------------------- 어댑터가 템플릿 키를 채우나

def template_keys(pattern: str) -> set[str]:
    return set(re.findall(pattern, page.TEMPLATE.read_text(encoding="utf-8")))


def test_scen_keys_cover_template(data):
    wanted = template_keys(r'sc\["([^"]+)"\]')
    assert wanted <= set(data[0]["scen"][0]), sorted(wanted - set(data[0]["scen"][0]))


def test_outs_keys_cover_template(data):
    wanted = template_keys(r'o\["([^"]+)"\]')
    assert wanted <= set(data[0]["outs"][0]), sorted(wanted - set(data[0]["outs"][0]))


def test_item_fields(data):
    rows = data[0]["items"]
    assert rows
    for row in rows:
        assert {"n", "rank", "slot", "item", "color", "q"} <= set(row)
        assert row["color"] and row["q"]
        # top2 = 겉 상의 (02 v1.3 '상의 두 겹') · outer2 = 속 아우터
        assert row.get("layer") in (None, "top2", "outer2")
    # 칸 이름은 엑셀 · 템플릿 표기 그대로 (영어 코드가 새어 나오면 그림이 안 그려진다)
    slots = {row["slot"] for row in rows}
    assert slots <= {"아우터", "상의", "이너", "하의", "원피스", "신발",
                     "레그웨어", "소품", "모자"}, slots


def test_thirty_situations_fit_the_page(t):
    """상황 30개 모드: 30 · 90 · 아이템 전부가 한 페이지에 들어간다."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from make_review_sheet import SITUATIONS, _request

    entries = [(i, _request(s), recommend(_request(s), t))
               for i, s in enumerate(SITUATIONS, start=1)]
    got = adapter.to_page_data(entries, t)
    assert len(got["scen"]) == 30
    assert len(got["outs"]) == 90
    assert got["items"]
    html = page.build(got, start_no=7, show_nav=True, show_stats=True, subtitle="x")
    assert "render(7);stats();" in html
    # 주입한 JSON이 그대로 다시 읽히나 (따옴표 · 한글 깨짐 없이)
    raw = html[html.index('D={"scen"') + 2:]
    raw = raw[:raw.index(";\n")]
    assert json.loads(raw)["scen"][0]["번호"] == 1


def test_issue_body_uses_template_fields():
    """토큰이 있으면 올리는 이슈 본문이 '검수 메모' 템플릿의 칸 이름을 쓴다.

    템플릿(.github/ISSUE_TEMPLATE/review-note.yml)과 머리글이 어긋나면 사람이 읽을 때
    칸이 섞인다 — 이름을 같이 맞춰 둔다. 상황 하나의 여러 자리가 한 본문에 들어간다.
    자리 이름은 '2순위'가 아니라 그 자리가 맡은 스타일이다 (T-59).
    """
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "tools" / "viewer"))
    import app

    class FakeRequest:
        temp_min, temp_max = 8, 17
        sex, skin, personal_color, wet = "여성", "중간 피부", "모름", False

    def outfit(rank, pair, style=None):
        return {"rank": rank, "style": style, "pair_id": pair,
                "items": [{"slot": "top", "item": "맨투맨", "display": "맨투맨",
                           "color": "네이비"}]}

    rows = [(outfit(2, "C009", "미니멀"), "어색하다"),
            (outfit(3, "C012", "스포티"), "이하 동문")]
    body = app.issue_body(FakeRequest(), rows, situation=7,
                          note_mode="검수 시트 상황 30개 · 퍼컬 끔")
    for head in ("### 상황", "### 자리 (스타일)", "### 코디", "### 무엇이 어색한지",
                 "### 고칠 곳", "### 어디서 봤는지"):
        assert head in body, head
    assert "상황 7" in body
    # 두 자리가 한 본문에 — "이하 동문"이 혼자 떨어지지 않는다
    assert "어색하다" in body and "이하 동문" in body
    assert "C009" in body and "C012" in body
    assert "미니멀" in body and "스포티" in body
    assert "2순위" not in body
    # '이상함'만 찍은 코디는 메모 자리가 비지 않는다
    only_flag = app.issue_body(FakeRequest(), [(outfit(1, "C001"), "")], situation=None,
                               note_mode="직접 입력")
    assert "직접 입력" in only_flag and "이상함" in only_flag
    assert app.issue_title(FakeRequest(), rows, situation=7).startswith(
        "[검수] 상황 7 미니멀 · 스포티 — 어색하다")
    # 스타일 자리를 끈 판(style=None)은 예전처럼 'N순위'로 적는다
    assert "1순위" in app.issue_body(FakeRequest(), [(outfit(1, "C001"), "")],
                                     situation=1, note_mode="직접 입력")
