"""검수 뷰어와 같은 UI에서 30상황의 대표·대안을 보는 단일 HTML을 만든다."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from engine import load
from engine.recommend import recommend
from make_review_sheet import SITUATIONS, _request
from tools.viewer import adapter, page


def _inline(value) -> str:
    """문서의 script 요소를 닫지 않는 인라인 JSON을 쓴다."""
    return json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")


def build_share(results: list[dict], tables: load.Tables, *, start_no=1,
                gallery_ids: tuple[str, ...] = ()) -> str:
    """상황별 정상 응답을 뷰어 페이지에 넣고 카드별 대안 선택과 단품 미리보기를 붙인다."""
    if len(results) != len(SITUATIONS) or not 1 <= start_no <= len(results):
        raise ValueError("검수 상황 30개의 결과와 유효한 시작 번호가 필요합니다")
    entries = [(no, _request(s), result) for no, (s, result) in
               enumerate(zip(SITUATIONS, results, strict=True), 1)]
    data = adapter.to_page_data(entries, tables)
    alternatives = {}
    for no, _, result in entries:
        alternatives[no] = {}
        for group in result.get("alternatives", []):
            alternatives[no][group["rank"]] = [
                {"out": adapter.out_rows(no, {"outfits": [row]})[0],
                 "items": adapter.item_rows(no, {"outfits": [row]}, tables)}
                for row in group["outfits"]
            ]
    gallery = []
    for item_id in dict.fromkeys(gallery_ids):
        item = tables.items_by_id[item_id]
        color = next((c for c in item.main_colors if c in tables.colors), "")
        gallery.append(dict(slot=item.slot, item=item.display_name, color=color))

    html = page.build(data, start_no=start_no, show_nav=True, show_stats=False,
                      subtitle="검수 30상황의 대표·대안과 무신사 검색어를 볼 수 있습니다.")
    html = page._cut(html, '메모는 왼쪽에서 적으면 review/notes.csv에 쌓여요.',
                     '이 파일에는 생성 시점의 추천이 담겨 있어요.', what="공유용 안내")
    html = page._cut(html, 'let D;',
                     'let D;\nconst choices=' + _inline(alternatives) +
                     ';\nconst selection=new Map();', what="공유용 대안 자료")
    html = page._cut(
        html, 'outs.map(o=>{const its=D.items.filter(i=>i.n==n&&i.rank==o["순위"]).sort((a,b)=>ORDER.indexOf(a.slot)-ORDER.indexOf(b.slot));',
        '''outs.map(main=>{const rank=main["순위"], key=n+":"+rank;
 const options=choices[n]?.[rank]||[], index=selection.get(key)||0;
 const choice=options[index-1], o=choice?.out||main;
 const its=(choice?.items||D.items.filter(i=>i.n==n&&i.rank==rank)).sort((a,b)=>ORDER.indexOf(a.slot)-ORDER.indexOf(b.slot));
 const select=options.length?`<select class="outfit-choice" data-choice="${key}" aria-label="${esc(main["스타일"]||rank+"번")} 코디 선택">
 <option value="0" ${index===0?"selected":""}>대표 코디</option>
 ${options.map((_,i)=>`<option value="${i+1}" ${i+1===index?"selected":""}>다른 조합 ${i+1}</option>`).join("")}</select>`:"";''',
        what="공유용 카드 대안 선택")
    html = page._cut(html, '<div class="info">\n    <ul class="items">',
                     '<div class="info">${select}\n    <ul class="items">', what="공유용 선택 위치")
    html = page._cut(html, 'pick.onchange=()=>render(pick.value);',
                     '''pick.onchange=()=>render(pick.value);
document.getElementById("looks").addEventListener("change",e=>{
 if(!e.target.matches("select.outfit-choice"))return;
 selection.set(e.target.dataset.choice,Number(e.target.value));render(Number(pick.value));
});''', what="공유용 대안 전환")
    html = page._cut(html, f'render({start_no});',
                     f'const initial=Number(location.hash.replace("#s",""));'
                     f'render(D.scen.some(s=>s["번호"]===initial)?initial:{start_no});',
                     what="공유용 상황 링크")
    if gallery:
        html = page._cut(html, '</head>', '''<style>
.outfit-choice{margin-bottom:10px}.share-gallery{margin:24px 0}.share-gallery h2{margin:0 0 12px}
#share-items{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:10px}
#share-items figure{margin:0;padding:10px;border:1px solid var(--line);border-radius:12px;background:var(--card);text-align:center}
#share-items svg{display:block;width:100%;height:90px;margin:auto}
#share-items figcaption{font-size:.82rem;margin-top:5px;word-break:keep-all;overflow-wrap:anywhere}
</style></head>''', what="공유용 단품 배치")
        html = page._cut(html, '</main>', '''<section class="share-gallery">
<details><summary>단품 그림 확인</summary><div id="share-items"></div></details></section></main>''',
                         what="공유용 단품 확인")
        script = ('\nconst gallery=' + _inline(gallery) + ';\n' +
                  'document.getElementById("share-items").innerHTML=gallery.map(i=>'
                  '`<figure>${piece(i)}<figcaption>${esc(i.item)}</figcaption></figure>`).join("");\n')
        html = page._cut(html, '\n}\n</script>', script + '}\n</script>', what="공유용 단품 그리기")
    return html


def main() -> None:
    """현재 표 또는 저장한 30상황의 응답으로 공유 파일을 만든다."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--results", type=Path, help="이미 계산한 30상황의 응답 JSON 배열")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--gallery", nargs="*", default=[])
    args = parser.parse_args()
    tables = load.load()
    results = (json.loads(args.results.read_text(encoding="utf-8")) if args.results else
               [recommend(_request(s), tables, alternatives_per_card=2) for s in SITUATIONS])
    html = build_share(results, tables, start_no=args.start, gallery_ids=tuple(args.gallery))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
