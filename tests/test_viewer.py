"""검수 뷰어 — 템플릿을 고쳐 쓴 결과가 브라우저에서 실제로 돌아갈 모양인가.

기본 검사는 **페이지가 죽는 두 가지**를 본다. node가 있으면 신발 SVG도 실행한다:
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


def test_halfzip_tops_have_collar_zip_and_distinct_sleeves(data):
    """T-86 · T-138: 하프집업을 반만 열고, 반팔 아노락은 짧은 소매를 유지한다."""
    html = build(data, nav=False, stats=False)
    assert 'if(n==="하프집업 맨투맨")return"halfzip";' in html
    assert 'if(n==="반팔 아노락")return"anorakS";' in html
    assert '(k==="anorakS"||k==="teeS"' in html
    assert 'M87 60 L87 47 L113 47 L113 60 L100 86 Z' in html
    assert 'M100 86 L100 124' in html
    assert 'M100 50 L100 112' in html   # 아노락의 별도 지퍼


def test_new_wardrobe_drawings_are_installed(t):
    """T-138: 추가 아이템과 쿨 검색 표기가 같은 단품·착장 SVG로 이어진다."""
    html = page.build({"scen": [], "outs": [], "items": []}, start_no=1,
                      show_nav=True, show_stats=False, subtitle="옷 그림")
    for item_id in range(121, 136):
        item = t.items_by_id[f"I{item_id}"]
        assert f'"{item.display_name}":' in html
    assert 'const extra=expansionOuter(k,c,alpha)' in html
    assert 'const extra=expansionTop(k,c,baseColor)' in html
    assert 'const extra=expansionBottom(k,c)' in html
    assert r'n.replace(/\s+\([^)]*\)$/,"")' in html


def test_selecting_an_alternative_keeps_picture_search_and_note_in_sync(t):
    """T-87: 선택한 실제 대안이 그림·검색 링크·이슈 본문 모두에 같은 코디로 전달된다."""
    import copy
    import app
    from scripts.make_review_sheet import SITUATIONS, _request

    request = _request(SITUATIONS[23])
    result = recommend(request, t, alternatives_per_card=2)
    before = copy.deepcopy(result)
    group = next(g for g in result['alternatives'] if g['outfits'])
    candidate = group['outfits'][0]
    shown = adapter.select_outfits(result, {group['rank']: candidate['alternative_index']})
    assert result == before
    assert adapter.select_outfits(result, {})['outfits'] == result['outfits']
    selected = next(o for o in shown['outfits'] if o['rank'] == group['rank'])
    assert selected == candidate
    data = adapter.to_page_data([(24, request, shown)], t)
    out = next(o for o in data['outs'] if o['순위'] == group['rank'])
    assert out['조합 ID'] == candidate['pair_id']
    items = [p for p in data['items'] if p['rank'] == group['rank']]
    assert [(p['item'], p['color'], p['q']) for p in items] == [
        (p['display'], p['color'], p['search']) for p in candidate['items']]
    body = app.issue_body(request, [(selected, '대안 검수')], situation=24, note_mode='테스트')
    assert adapter.option_name(candidate) in body and candidate['pair_id'] in body
    assert adapter.summary(candidate) in body
    main = next(o for o in result['outfits'] if o['rank'] == group['rank'])
    assert adapter.note_key(main) != adapter.note_key(candidate)
    recolored = copy.deepcopy(candidate)
    recolored['items'][0]['color'] = next(c for c in t.colors if c != candidate['items'][0]['color'])
    assert adapter.note_key(recolored) != adapter.note_key(candidate)
    with pytest.raises(ValueError):
        adapter.select_outfits(result, {group['rank']: len(group['outfits']) + 1})


def test_cool_material_is_visible_and_searches_the_matching_version(t):
    """T-88: 같은 아이템이어도 얇은 여름용을 골라야 하는 사실이 화면·검색·메모에 남는다."""
    from scripts.make_review_sheet import SITUATIONS, _request

    request = _request(SITUATIONS[18])
    result = recommend(request, t)
    page_data = adapter.to_page_data([(19, request, result)], t)
    cool_pieces = [(o, p) for o in result['outfits'] for p in o['items'] if p.get('cool')]
    assert cool_pieces
    for o, piece in cool_pieces:
        source = t.items[piece['item']]
        assert piece['item'] == source.name
        assert source.cool_label in piece['display']
        row = next(r for r in page_data['items'] if r['rank'] == o['rank']
                   and r['item'] == piece['display'] and r['slot'] == adapter.SLOT_LABEL[piece['slot']])
        assert row['q'].endswith(source.cool_search)
        assert piece['display'] in adapter.summary(o)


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
        assert row.get("layer") in (None, "top2", "outer2", "base_tee")
    # 칸 이름은 엑셀 · 템플릿 표기 그대로 (영어 코드가 새어 나오면 그림이 안 그려진다)
    slots = {row["slot"] for row in rows}
    assert slots <= {"아우터", "상의", "이너", "하의", "원피스", "신발",
                     "레그웨어", "소품", "모자"}, slots


def test_thirty_situations_fit_the_page(t, baseline_recommend):
    """상황 30개 모드: 30 · 90 · 아이템 전부가 한 페이지에 들어간다."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from make_review_sheet import SITUATIONS, _request

    entries = [(i, _request(s), baseline_recommend(_request(s)))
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


def test_dynamic_hex_injected_and_accessory_fallback(data):
    """T-55: tables.colors HEX가 const HEX에 동적 주입되고 소품 폴백이 들어간다."""
    payload = dict(data[0])
    payload["hex"] = {**payload["hex"], "오트밀": "#DDD7CA", "코발트블루": "#294CB2"}
    html = page.build(payload, start_no=1, show_nav=False, show_stats=False, subtitle="테스트")
    assert '"오트밀": "#DDD7CA"' in html
    assert '"코발트블루": "#294CB2"' in html
    assert '"검정": "#000000"' in html or '"검정": "#1B1C1E"' in html
    assert 'SHAPES.scarf(HEX[x.color]||"#888",a)' in html
    assert 'background:${HEX[k]||"#888"}' in html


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


def test_viewer_pc_flag_and_musinsa_display_split(t):
    """T-113 · T-115: ENABLE_PERSONAL_COLOR 분기, item_rows 원본 색명+매핑 검색어, point_slots UI."""
    from engine import config

    assert config.ENABLE_PERSONAL_COLOR is False
    src = (ROOT / "tools" / "viewer" / "app.py").read_text(encoding="utf-8")
    assert "ENABLE_PERSONAL_COLOR" in src

    # adapter.item_rows는 원본 색명과 검색어를 각각 그대로 전달한다
    sample = {
        "outfits": [{
            "rank": 1,
            "items": [{
                "slot": "top",
                "display": "니트",
                "color": "오트밀",
                "search": t.items["라운드넥 니트"].search_text("오트밀"),
            }],
        }],
    }
    rows = adapter.item_rows(1, sample)
    assert rows[0]["color"] == "오트밀"
    # 검색어 뒤에 붙는 이름은 01 '검색어' 칸이 원본이다 (T-124로 바뀔 수 있다)
    assert rows[0]["q"] == f"아이보리 {t.items['라운드넥 니트'].search}"
    # T-115 · T-116: 포인트 OFF 기본 토글 · 자동 1칸 예산 1 · point_slots UI 확인
    assert "point_slots" in src
    assert "enable_point" in src
    assert "포인트 컬러 사용" in src
    assert "자동 1칸 (포인트 예산 1)" in src
    assert "포인트 색 위치 선택" in src


def test_comparison_preserves_original_ranks_search_and_note_identity(t):
    """비교용 자리 번호가 그림에만 적용되고 저장할 실제 코디의 식별자는 유지된다."""
    import copy
    import app
    from scripts.make_review_sheet import SITUATIONS, _request
    request = _request(SITUATIONS[23])
    result = recommend(request, t, alternatives_per_card=2)
    before = copy.deepcopy(result)
    group = next(g for g in result['alternatives'] if g['rank'] != 1 and g['outfits'])
    rank = group['rank']
    options = adapter.outfit_options(result, rank)
    keys = [adapter.note_key(o) for o in options]
    display = adapter.comparison_result(result, rank)
    assert [o['rank'] for o in display['outfits']] == list(range(1, len(options) + 1))
    assert all(o['rank'] == rank for o in options)
    data = adapter.to_page_data([(24, request, display)], t)
    assert len(data['outs']) == len(options)
    for index, original in enumerate(options, 1):
        shown = [i for i in data['items'] if i['rank'] == index]
        assert [(i['item'], i['color'], i['q']) for i in shown] == [
            (i['display'], i['color'], i['search']) for i in original['items']]
    body = app.issue_body(request, [(o, '비교 메모') for o in options],
                          situation=24, note_mode='비교')
    assert '세 자리 모두' not in body
    assert all(adapter.option_name(o) in body for o in options if o.get('alternative_index'))
    assert keys == [adapter.note_key(o) for o in adapter.outfit_options(result, rank)]
    assert result == before


def test_comparison_without_alternatives_and_invalid_card(data):
    """대안 없는 카드는 대표 하나만 표시하고 없는 카드 번호는 명확히 거절한다."""
    result = {'outfits': [{'rank': 2, 'style': '깔끔', 'pair_id': 'C019', 'items': []}]}
    display = adapter.comparison_result(result, 2)
    assert len(display['outfits']) == 1
    assert display['outfits'][0]['rank'] == 1
    assert result['outfits'][0]['rank'] == 2
    with pytest.raises(ValueError):
        adapter.comparison_result(result, 99)


def test_refined_sandals_have_open_shapes_without_editing_template():
    """T-99: 새 샌들/슬라이드 분류와 열린 신발 그림은 뷰어 가공에만 둔다."""
    from tools.viewer import page

    html = page.build({'scen': [], 'outs': [], 'items': []}, start_no=1, show_nav=False,
                      show_stats=False, subtitle='신발 검수')
    assert 'n==="스트랩 샌들")return"strapsandal"' in html
    assert 'n==="슬라이드")return"slide"' in html
    assert 'if(k==="strapsandal"||k==="slide")' in html
    assert 'strapsandal' not in page.TEMPLATE.read_text()


def test_shoe_forms_are_table_data_and_do_not_change_note_identity(t):
    """T-101: 실제 원본 형태를 그림에 전달하고 검색/메모의 코디 원본은 보존한다."""
    import copy

    items = [{'slot':'shoes', 'item':i.name, 'display':i.display_name,
              'color':'검정', 'search':i.search_text('검정')}
             for i in t.items.values() if i.slot == '신발']
    outfit = {'rank':2, 'pair_id':'C001', 'items':items, 'alternative_index':1}
    result = {'outfits':[outfit]}
    before = copy.deepcopy(result)
    key = adapter.note_key(outfit)
    rows = adapter.item_rows(21, result, t)
    for item,row in zip(items,rows):
        assert row['form'] == t.items[item['item']].shoe_form
        assert row['item'] == item['display'] and row['q'] == item['search']
    assert adapter.note_key(outfit) == key and result == before
    assert all('form' not in r for r in adapter.item_rows(21, result))


def test_shoe_shapes_match_piece_and_outfit_svg_when_node_available(t, tmp_path):
    """T-101/108: 기존/복수 후보 형태가 다르고 단품·착장에 같은 SVG/색을 쓴다."""
    import shutil
    import subprocess

    node = shutil.which('node')
    if not node:
        pytest.skip('선택적인 SVG 실행 검사는 node가 있을 때 실행한다')
    html = page.build({'scen':[], 'outs':[], 'items':[]}, start_no=1,
                      show_nav=False, show_stats=False, subtitle='신발')
    forms = ['첼시','레이스업 워커','기본 지퍼형','발레 플랫','메리제인',
             '펌프스','뮬','슬링백','낮은 굽 뒤 스트랩']
    forms += list(dict.fromkeys(t.items[r['target']].shoe_form for r in t.shoe_choices
                               if t.items[r['target']].post_shoe_only))
    assert set(forms) <= {i.shoe_form for i in t.items.values()}
    script = html[html.index('const HEX='):html.index('const musinsa=')]
    script += '\nconst forms=' + json.dumps(forms, ensure_ascii=False) + ';\n'
    script += r'''
const assert=require('node:assert/strict');
const drawn=[];
for(const form of forms){
 const it={slot:'신발',item:'이름에 의존하지 않는 검사',form,color:'검정'};
 const k=kind(it.slot,it.item,it.form),g=SHAPES.shoes(k,HEX[it.color]);
 assert.equal(piece(it).match(/>([\s\S]*)<\/svg>/)[1],g);
 assert.equal(draw([it]).match(/>([\s\S]*)<\/svg>/)[1],g);
 assert(!/undefined|NaN/.test(g));assert(g.includes(HEX[it.color]));drawn.push(g);
}
assert.equal(new Set(drawn).size,forms.length);
const filled=g=>(g.match(/fill="#141414"/g)||[]).length;
assert(filled(SHAPES.shoes('sling',HEX['검정']))>filled(SHAPES.shoes('mule',HEX['검정'])));
assert.equal(shoeKind('미분류'),null);
assert.equal(kind('신발','러닝 스니커즈','미분류'),kind('신발','러닝 스니커즈'));
'''
    path = tmp_path/'shoes.js'
    path.write_text(script)
    subprocess.run([node,str(path)], check=True, capture_output=True, text=True)


def test_knit_vest_is_distinct_from_bustier_in_piece_and_layered_outfit(t, tmp_path):
    """T-103: 니트 조끼를 뷔스티에와 분리하고 이전 over/현재 top2 모두 같은 SVG를 쓴다."""
    import shutil
    import subprocess

    node = shutil.which('node')
    if not node:
        pytest.skip('선택적인 SVG 실행 검사는 node가 있을 때 실행한다')
    vest = t.items['니트 베스트'].display_name
    bustier = t.items['뷔스티에'].display_name
    html = page.build({'scen': [], 'outs': [], 'items': []}, start_no=1,
                      show_nav=False, show_stats=False, subtitle='니트 베스트')
    script = html[html.index('const HEX='):html.index('const musinsa=')]
    script += '\nconst names=' + json.dumps([vest, bustier], ensure_ascii=False) + ';\n'
    script += r'''
const assert=require('node:assert/strict');
const contents=svg=>svg.match(/>([\s\S]*)<\/svg>/)[1];
assert.notEqual(kind('상의',names[0]),kind('상의',names[1]));
const oldBustier=SHAPES.top(kind('상의',names[1]),HEX['검정']);
assert(!oldBustier.includes('data-garment="knit-vest"'));
for(const color of ['검정','베이지'])for(const layer of [undefined,'top2','over']){
 const vest={slot:'상의',item:names[0],color,layer};
 const shirt={slot:'상의',item:'셔츠',color:'흰색'};
 const g=SHAPES.top(kind(vest.slot,vest.item),HEX[color]);
 assert(g.includes('data-garment="knit-vest"'));
 assert(!/undefined|NaN/.test(g));
 assert.equal(contents(piece(vest)),g);
 assert.equal(contents(draw([vest])),g);
 assert.equal(contents(draw([shirt,vest])),SHAPES.top(kind(shirt.slot,shirt.item),HEX['흰색'])+g);
 const bustier={slot:'상의',item:names[1],color,layer};
 assert.equal(contents(piece(bustier)),SHAPES.top('bustier',HEX[color]));
 assert.equal(contents(draw([bustier])),SHAPES.top('bustier',HEX[color]));
}
'''
    path = tmp_path / 'knit-vest.js'
    path.write_text(script)
    subprocess.run([node, str(path)], check=True, capture_output=True, text=True)


def test_vneck_and_pleated_mini_use_distinct_shared_svg(t, tmp_path):
    """T-105: 새 목선/미니 주름을 단품·착장에 같이 쓰며 기존 니트/미니는 보존한다."""
    import shutil
    import subprocess

    node = shutil.which('node')
    if not node:
        pytest.skip('선택적인 SVG 실행 검사는 node가 있을 때 실행한다')
    from engine import config

    names = [i.display_name for i in t.items.values() if i.alternative_card == config.PREPPY_LAYER_CARD and i.slot != '아우터']
    html = page.build({'scen': [], 'outs': [], 'items': []}, start_no=1,
                      show_nav=False, show_stats=False, subtitle='프레피 새 아이템')
    script = html[html.index('const HEX='):html.index('const musinsa=')]
    script += '\nconst names=' + json.dumps(names, ensure_ascii=False) + ';\n'
    script += r'''
const assert=require('node:assert/strict');
const contents=svg=>svg.match(/>([\s\S]*)<\/svg>/)[1];
for(const name of names)for(const color of ['검정','베이지']){
 const slot=name.includes('스커트')?'하의':'상의';
 const it={slot,item:name,color};const k=kind(slot,name);
 const g=slot==='하의'?SHAPES.bottom(k,HEX[color]):SHAPES.top(k,HEX[color]);
 assert(g.includes(slot==='하의'?'data-garment="pleated-mini"':'data-garment="vneck-knit"'));
 assert(!/undefined|NaN/.test(g));assert.equal(contents(piece(it)),g);assert.equal(contents(draw([it])),g);
 assert.notEqual(g,slot==='하의'?SHAPES.bottom('mini',HEX[color]):SHAPES.top('knitT',HEX[color]));
 if(slot==='상의'){
  const shirt={slot:'상의',item:'셔츠',color:'흰색'};
  assert.equal(contents(draw([shirt,{...it,layer:'top2'}])),SHAPES.top('shirt',HEX['흰색'])+g);
 }
}
assert.equal(kind('상의','라운드넥 니트'),'knitT');assert.equal(kind('하의','미니 스커트'),'mini');
'''
    path = tmp_path / 'preppy-items.js'
    path.write_text(script)
    subprocess.run([node, str(path)], check=True, capture_output=True, text=True)


def test_varsity_has_shared_distinct_svg_for_piece_and_outfit(t,tmp_path):
    """T-107: 바시티를 블레이저와 구분하며 단품과 착장에 같은 그림을 쓴다."""
    import shutil,subprocess
    node=shutil.which('node')
    if not node:pytest.skip('선택적 SVG 실행 검사에 node가 필요하다')
    item=next(i for i in t.items.values() if i.main_outer_card)
    html=page.build({'scen':[],'outs':[],'items':[]},start_no=1,show_nav=False,show_stats=False,subtitle='바시티')
    script=html[html.index('const HEX='):html.index('const musinsa=')]
    script+='\nconst name='+json.dumps(item.display_name,ensure_ascii=False)+';\n'
    script+='''
const assert=require('node:assert/strict');
const contents=svg=>svg.match(/>([\\s\\S]*)<\\/svg>/)[1];
assert.equal(kind('아우터',name),'varsity');
for(const color of ['차콜','브라운']){
 const it={slot:'아우터',item:name,color};const g=SHAPES.outer(kind(it.slot,it.item),HEX[color]);
 assert(g.includes('data-garment="varsity"'));assert(!/undefined|NaN/.test(g));
 assert.equal(contents(piece(it)),g);assert.equal(contents(draw([it])),g);
 assert.notEqual(g,SHAPES.outer('blazer',HEX[color]));
}
'''
    path=tmp_path/'varsity.js';path.write_text(script)
    subprocess.run([node,str(path)],check=True,capture_output=True,text=True)


def test_summer_lovely_shared_short_sleeve_svg_and_search(t, tmp_path):
    """T-109: 퍼프/셔링은 단품과 착장에서 같은 반팔 그림이며 원본 검색어로 연결한다."""
    import shutil
    import subprocess

    node = shutil.which('node')
    if not node:
        pytest.skip('선택적 SVG 실행 검사에 node가 필요하다')
    items = [i for i in t.items.values() if i.main_top_card]
    assert items
    for item in items:
        assert item.search in item.search_text(item.main_colors[0])
    html = page.build({'scen': [], 'outs': [], 'items': []}, start_no=1,
                      show_nav=False, show_stats=False, subtitle='여름 러블리')
    script = html[html.index('const HEX='):html.index('const musinsa=')]
    script += '\nconst names=' + json.dumps([i.display_name for i in items], ensure_ascii=False) + ';\n'
    script += r'''
const assert=require('node:assert/strict');
const contents=svg=>svg.match(/>([\s\S]*)<\/svg>/)[1];
const seen=new Set();
for(const name of names)for(const color of ['흰색','네이비']){
 const it={slot:'상의',item:name,color};const k=kind(it.slot,it.item);seen.add(k);
 const g=SHAPES.top(k,HEX[color]);assert(g.includes('data-garment='));
 assert(!/undefined|NaN/.test(g));assert.equal(contents(piece(it)),g);assert.equal(contents(draw([it])),g);
 assert.notEqual(g,SHAPES.top('shirt',HEX[color]));assert.notEqual(g,SHAPES.top('teeS',HEX[color]));
}
assert.equal(seen.size,names.length);
'''
    path = tmp_path / 'summer-lovely.js'
    path.write_text(script)
    subprocess.run([node, str(path)], check=True, capture_output=True, text=True)


def test_sporty_bottoms_have_shared_distinct_svg_and_source_search(t, tmp_path):
    """T-110: 카고 주머니/테니스 내장 쇼츠를 단품·착장에 함께 그리고 원본 검색어를 쓴다."""
    import shutil
    import subprocess

    node = shutil.which('node')
    if not node:
        pytest.skip('선택적 SVG 실행 검사에 node가 필요하다')
    items = [i for i in t.items.values() if i.slot == '하의' and i.alternative_card == t.card_of('스포티')]
    assert items
    for item in items:
        assert item.search in item.search_text(item.main_colors[0])
    html = page.build({'scen': [], 'outs': [], 'items': []}, start_no=1,
                      show_nav=False, show_stats=False, subtitle='스포티 하의')
    script = html[html.index('const HEX='):html.index('const musinsa=')]
    script += '\nconst names=' + json.dumps([i.display_name for i in items], ensure_ascii=False) + ';\n'
    script += r'''
const assert=require('node:assert/strict');
const contents=svg=>svg.match(/>([\s\S]*)<\/svg>/)[1];
const seen=new Set();
for(const name of names)for(const color of ['검정','베이지']){
 const it={slot:'하의',item:name,color};const k=kind(it.slot,it.item);seen.add(k);
 const g=SHAPES.bottom(k,HEX[color]);assert(g.includes('data-garment='));
 assert(!/undefined|NaN/.test(g));assert.equal(contents(piece(it)),g);assert.equal(contents(draw([it])),g);
 assert(piece(it).includes('30 196 140 96'));
 assert.notEqual(g,SHAPES.bottom('shorts',HEX[color]));assert.notEqual(g,SHAPES.bottom('pleatedmini',HEX[color]));
}
assert.equal(seen.size,names.length);
'''
    path = tmp_path / 'sporty-bottoms.js'
    path.write_text(script)
    subprocess.run([node, str(path)], check=True, capture_output=True, text=True)


# ---------------------------------------------------- T-124: 세분화 아이템 그림

#: T-124 확정안의 이름 → (칸, 그림 종류, `data-garment`, 원래 떨어지던 기본 그림).
#: **01에 아직 없는 아이템이다** (엑셀 반영 대기). 이름은
#: `docs/clothing-split-design.md` 6-A · 6-C의 확정안 표기 그대로다 (AGENTS 4번).
#: `카라 니트`는 템플릿의 `/카라|피케/` 가지가 이미 깃 있는 상의로 그려 따로 넣지 않았다.
SPLIT_ITEMS = {
    "헨리넥 니트": ("상의", "henleyknit", "henley-knit", "knitT"),
    "하프집업 니트": ("상의", "halfzipknit", "halfzip-knit", "knitT"),
    "와이드 데님 팬츠": ("하의", "widedenim", "wide-denim", "jeans"),
    "기모 와이드 데님 팬츠": ("하의", "widedenim", "wide-denim", "jeans"),
    "긴 카고 팬츠": ("하의", "cargopants", "cargo-pants", "chino"),
    "기모 카고 팬츠": ("하의", "cargopants", "cargo-pants", "chino"),
}

#: 12/18 회의 6번 — 헨리넥 · 하프집업은 앞을 연 모양이다. 여밈이 끝나는 y를 읽어
#: 몸통(`SHAPES.top`의 58~206)의 1/4~1/2 사이인지 본다. 숫자를 손으로 적지 않는다.
OPEN_FRONT = {"henleyKnit": "henley-knit", "halfZipKnit": "halfzip-knit"}
TORSO_TOP, TORSO_BOTTOM = 58, 206


def _kind_of(html, slot, name):
    """page.py가 끼운 `kind()` 가지를 **순서대로** 흉내 내 분류 결과를 돌려준다.

    node 없이 도는 검사다. 가지가 `if(n==="X")` · `if(/A|B/.test(n))`(앞에 `!`와
    `&&`가 붙기도 한다) 두 모양이라 그대로 읽는다. 삼항 연산자로 끝나는 가지
    (스커트의 `/미니/` 등)는 건너뛰므로 이 묶음의 이름에만 쓴다.
    """
    head = f'if(slot==="{slot}"'
    block = html[html.index(head):]
    block = block[:block.index("}")]
    for cond, kind_key in re.findall(r'if\(([^)]*(?:\([^)]*\))?[^)]*)\)return"(\w+)"', block):
        ok = True
        for part in cond.split("&&"):
            part = part.strip()
            negate = part.startswith("!")
            part = part.lstrip("!")
            exact = re.fullmatch(r'n==="([^"]+)"', part)
            regex = re.fullmatch(r'/([^/]+)/\.test\(n\)', part)
            if exact:
                hit = name == exact.group(1)
            elif regex:
                hit = re.search(regex.group(1), name) is not None
            else:
                ok = False
                break
            ok = ok and (not hit if negate else hit)
            if not ok:
                break
        if ok:
            return kind_key
    return None


def test_split_item_shapes_are_wired():
    """T-124: 세분화 아이템의 분류 · 그림 가지가 페이지에 다 들어갔나.

    `page.build()`가 `TemplateChanged`로 멈추지 않고, **이름이 실제로 그 그림으로
    분류되는지**까지 본다 (기본 `knitT` · `jeans` · `chino`로 떨어지면 실패).
    """
    html = page.build({"scen": [], "outs": [], "items": []}, start_no=1,
                      show_nav=False, show_stats=False, subtitle="세분화")
    for name, (slot, kind_key, garment, fallback) in SPLIT_ITEMS.items():
        got = _kind_of(html, slot, name)
        assert got == kind_key, f"{name}이 {got}로 분류된다 (기대 {kind_key})"
        assert got != fallback, f"{name}이 기본 그림 {fallback}으로 떨어진다"
        assert f'data-garment="{garment}"' in html, f"{name} 그리는 함수가 없다"


def test_open_front_knits_show_a_v(request):
    """12/18 회의 6번: 헨리넥 · 하프집업은 **앞을 연 모양**으로 그린다.

    여민 그림과 가르는 두 가지를 본다 — ① 안쪽이 보이도록 더 어두운 면
    (`shade(c, 1 미만)`)을 덧그리고 ② 그 면이 몸통 위에서 1/4~1/2쯤 내려온다.
    좌표는 `page.py`에서 읽어 비교한다 (기대값을 손으로 적지 않는다).
    """
    source = (request.config.rootpath / "tools/viewer/page.py").read_text(encoding="utf-8")
    for func, garment in OPEN_FRONT.items():
        body = source[source.index(f"function {func}(c){{"):]
        body = body[:body.index("\n}")]
        assert f'data-garment="{garment}"' in body
        opening = re.search(r'P\("([^"]+)",shade\(c,\.\d+\)', body)
        assert opening, f"{func}에 안쪽이 보이는 면이 없다 (여민 그림이다)"
        depth = max(float(y) for y in re.findall(r'[ML]\s*[\d.]+\s+([\d.]+)', opening.group(1)))
        torso = TORSO_BOTTOM - TORSO_TOP
        share = (depth - TORSO_TOP) / torso
        assert 0.25 <= share <= 0.5, f"{func}의 여밈이 몸통의 {share:.0%}다 (1/4~1/2이어야 한다)"


def test_split_item_names_match_table(t):
    """T-124: 01에 아이템이 들어오면 **뷰어가 쓰는 이름과 같아야** 한다 (AGENTS 4번).

    아직 표에 없으면 건너뛴다 — **아이템을 묶음별로 나눠 넣기 때문에** 한 번에 다 들어오지는
    않는다. 표에 들어왔는데 표기가 다르면 뷰어가 조용히 기본 그림(`knitT` · `jeans` ·
    `chino`)으로 되돌아가므로, 그때 여기서 잡는다.
    """
    by_name = {i.display_name for i in t.items.values()}
    present = [n for n in SPLIT_ITEMS if n in by_name]
    if not present:
        pytest.skip("세분화 아이템이 아직 01에 없다 (엑셀 반영 대기)")
    for name in present:
        slot = SPLIT_ITEMS[name][0]
        item = next(i for i in t.items.values() if i.display_name == name)
        assert item.slot == slot, f"{name}의 칸이 {item.slot}이다 (뷰어는 {slot}로 그린다)"
