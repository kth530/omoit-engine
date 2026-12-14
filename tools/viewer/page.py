"""look_template.html을 뷰어용으로 고쳐 쓰는 곳.

그림(SVG 착장) 코드는 look_template.html을 **그대로** 재사용한다. 여기서는 네 군데만 뗀다:
1. 결과 버전 선택 (뷰어는 결과 하나만 보여준다)
2. data.json · data_v2.json · data_before.json fetch → 엔진 결과를 페이지에 직접 넣는다
3. 페이지 안 localStorage 메모 · 복사 버튼 → app.py가 review/notes.csv에 저장한다
4. 카드 이름 '1순위' → 그 자리가 맡은 스타일 (T-59)

떼어낼 자리를 못 찾으면 바로 멈춘다 (템플릿이 바뀌었는데 조용히 엉뚱하게
그려지는 것보다, 어디가 달라졌는지 알고 고치는 쪽이 낫다).
"""

from __future__ import annotations

import json
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "look_template.html"


class TemplateChanged(RuntimeError):
    """look_template.html에서 고칠 자리를 못 찾았다."""


def _cut(html: str, needle: str, replacement: str = "", *, what: str) -> str:
    """템플릿에서 한 군데를 바꿔 끼운다. 자리를 못 찾으면 TemplateChanged.

    조용히 건너뛰지 않고 멈추는 이유: 템플릿이 바뀌면 뷰어가 빈 화면이 되는데,
    그걸 검수 중에 알아차리기 어렵다.
    """
    if needle not in html:
        raise TemplateChanged(
            f"look_template.html에서 '{what}' 자리를 못 찾았다. "
            f"템플릿이 바뀌었으면 tools/viewer/page.py도 같이 고친다.\n  찾던 것: {needle[:90]}…")
    return html.replace(needle, replacement, 1)


def build(data: dict, *, start_no: int, show_nav: bool, show_stats: bool,
          subtitle: str) -> str:
    """엔진 결과(scen · outs · items)를 넣은 완성 페이지."""
    html = TEMPLATE.read_text(encoding="utf-8")

    # 검수 #170: 큐롯은 치마처럼 보이는 하의다. 템플릿의 기본 치노 그림 대신 스커트를 쓴다.
    html = _cut(html, 'if(slot==="하의"){',
                'if(slot==="하의"){if(n==="큐롯 · 치마바지")return"skirt";',
                what="큐롯 그림 분류")

    # 1. 결과 버전 선택
    html = _cut(
        html,
        '<select id="ver" aria-label="결과 버전"><option value="v3">3차: 데님 수정 후</option>'
        '<option value="after">2차: 쏠림 수정 후</option>'
        '<option value="before">1차: 처음 v0</option></select>',
        what="결과 버전 select")
    html = _cut(
        html,
        'document.getElementById("ver").onchange=e=>{ver=e.target.value;D=DS[ver];'
        'render(pick.value);stats()};',
        what="결과 버전 onchange")

    # 3. 페이지 안 메모 · 복사 버튼 (app.py가 review/notes.csv에 저장한다)
    html = _cut(html, '<button id="copy">표시한 메모 복사</button>', what="복사 버튼")
    html = _cut(html, '<span id="copyMsg" aria-live="polite"></span>', what="복사 안내")
    html = _cut(
        html,
        'let D,DS={},ver="v3",notes={};'
        'try{notes=JSON.parse(localStorage.getItem("omoit-review")||"{}")}catch(e){}\n'
        'const save=()=>{try{localStorage.setItem("omoit-review",JSON.stringify(notes))}catch(e){}};',
        "let D;",
        what="localStorage 메모 저장")
    html = _cut(html, 'const key=ver+"-"+n+"-"+o["순위"];', what="메모 키")
    # 자리 이름을 '1순위'에서 그 자리가 맡은 스타일로 (T-59). 템플릿은 안 고친다
    html = _cut(html, '<span class="rank">${o["순위"]}순위 · ',
                '<span class="rank">${esc(o["스타일"]||o["순위"]+"순위")} · ',
                what="자리 이름")
    # 겹쳐 입는 자리를 글자로 분명히 (2차 검수 #122 — "셔츠가 밖인건가?").
    # 템플릿은 속 아우터만 적어 줬고 상의 두 겹 · 덧입기는 표시가 없었다.
    html = _cut(html, '${i.layer==="outer2"?" · 속 아우터":""}',
                '${LAYER[i.layer]||""}', what="겹쳐 입기 표시")
    html = _cut(html, 'const ORDER=',
                'const LAYER={outer2:" · 안에 입는 아우터",top2:" · 겉(밖)",'
                'over:" · 덧입기(위에)"};\nconst ORDER=', what="겹쳐 입기 이름표")
    html = _cut(html, 'const nt=notes[key]||{};', what="메모 읽기")
    html = _cut(html, '<article class="look${nt.f?" flagged":""}" data-k="${key}">',
                '<article class="look">', what="카드 여는 태그")
    html = _cut(
        html,
        '''    <div class="review"><label><input type="checkbox" class="f" ${nt.f?"checked":""}> 이상함</label>
     <textarea class="m" placeholder="무엇이 이상한지 (예: 신발이 늘 스니커즈, 색이 너무 어두움)" aria-label="메모">${esc(nt.m||"")}</textarea></div>
''',
        what="카드 안 메모 칸")
    html = _cut(
        html,
        'document.getElementById("looks").addEventListener("change",e=>{'
        'const a=e.target.closest(".look");if(!a)return;const k=a.dataset.k;'
        'notes[k]=notes[k]||{};\n'
        ' if(e.target.classList.contains("f")){notes[k].f=e.target.checked;'
        'a.classList.toggle("flagged",e.target.checked)}save()});',
        what="메모 change 처리")
    html = _cut(
        html,
        'document.getElementById("looks").addEventListener("input",e=>{'
        'if(!e.target.classList.contains("m"))return;'
        'const k=e.target.closest(".look").dataset.k;notes[k]=notes[k]||{};'
        'notes[k].m=e.target.value;save()});',
        what="메모 input 처리")
    start = html.index('document.getElementById("copy").onclick=async()=>{')
    end = html.index('Promise.all([', start)
    html = html[:start] + html[end:]

    # 2. fetch → 엔진 결과를 직접 넣기
    boot_start = html.index('Promise.all(["data.json"')
    boot_end = html.index("document.getElementById(\"ver\")", boot_start) \
        if 'document.getElementById("ver")' in html[boot_start:] \
        else html.index('window.addEventListener("hashchange"', boot_start)
    options = ('pick.innerHTML=D.scen.map(s=>`<option value="${s["번호"]}">${s["번호"]}. '
               '${esc(s["성별"])} · 아침 ${s["아침 최저℃"]}℃/낮 ${s["낮 최고℃"]}℃ · '
               '${esc(s["피부 밝기"])} · ${esc(s["퍼스널컬러"])} · '
               '${esc(s["선호 스타일"])}</option>`).join("");\n'
               if show_nav else 'pick.innerHTML="";\n')
    boot = ("D=" + json.dumps(data, ensure_ascii=False) + ";\n"
            + options
            + f"render({int(start_no)});"
            + ("stats();" if show_stats else "")
            + "\n")
    html = html[:boot_start] + boot + html[boot_end:]

    # 모드에 맞춰 머리글 · 안내 문구와 안 쓰는 칸을 정리
    html = _cut(
        html,
        '검수 시트 상황 30개 × 코디 3개를 엔진이 고른 색으로 그린 착장. '
        '이상한 코디에 표시하고 메모를 남긴 뒤 복사해 엑셀에 붙이세요.',
        subtitle, what="머리글 설명")
    html = _cut(
        html,
        '그림은 아이템 종류별 단순 일러스트예요. 색은 03 색조합표의 HEX, 내용은 '
        'review/engine_v0_review.xlsx 세 버전(1차 처음 v0 · 2차 쏠림 수정 · '
        '3차 데님 수정) 그대로. 메모는 이 브라우저에만 저장돼요.',
        '그림은 아이템 종류별 단순 일러스트예요. 색은 03 색조합표의 HEX, 내용은 '
        '엔진(rule_v0)이 방금 돌린 결과 그대로. 메모는 왼쪽에서 적으면 '
        'review/notes.csv에 쌓여요.',
        what="아래쪽 안내 문구")
    # 안 쓰는 칸은 **지우지 말고 숨긴다**. 지우면 템플릿의
    # document.getElementById("prev").onclick=... 이 null에서 터지고
    # 그 뒤 스크립트가 통째로 멈춰 그림이 안 그려진다.
    if not show_nav:
        for needle, what in (
            ('<button id="prev" aria-label="이전 상황">', "이전 버튼"),
            ('<select id="pick" aria-label="상황 선택">', "상황 select"),
            ('<button id="next" aria-label="다음 상황">', "다음 버튼"),
        ):
            html = _cut(html, needle, needle[:-1] + ' hidden>', what=what)
    if not show_stats:
        html = _cut(html, '<section class="band" id="overview">',
                    '<section class="band" id="overview" hidden>', what="한눈에 보기")
    return html
