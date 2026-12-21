"""원본 look_template.html을 읽어 검수 뷰어 페이지를 만든다.

결과 선택·데이터 주입·메모·카드 이름을 뷰어에 맞추고, 필요한 아이템 그림을 확장한다
(T-86~T-105). 원본 템플릿은 보존하며, 신발·니트류·플리츠는 단품과 착장에 공통 SVG를 쓴다.
떼어낼 자리를 못 찾으면 TemplateChanged로 멈춰 템플릿 변경을 알린다.
"""

from __future__ import annotations

import json
from pathlib import Path

try:
    from .shoes import SCRIPT as SHOE_SCRIPT
except ImportError:
    from shoes import SCRIPT as SHOE_SCRIPT

TEMPLATE = Path(__file__).resolve().parent / "look_template.html"

# T-103: 단품과 착장에서 같은 니트 조끼를 그린다. 추천/색 판정에는 관여하지 않는다.
KNIT_VEST_SCRIPT = r'''
// T-103: 넓은 어깨·V넥·암홀·시보리와 작은 편직선으로 니트 조끼를 구분한다.
function knitVest(c){
 const s=st(c);
 let g=P("M64 66 L83 58 L100 94 L117 58 L136 66 Q125 96 132 116 L137 204 Q100 210 63 204 L68 116 Q75 96 64 66 Z",c,s);
 g+=P("M80 59 L100 98 L120 59 L116 58 L100 87 L84 58 Z",shade(c,.92),s);
 g+=L("M67 68 Q79 96 71 116 M133 68 Q121 96 129 116",s,2);
 g+=P("M63 194 L137 194 L137 204 Q100 210 63 204 Z",shade(c,.94),s);
 for(let x=68;x<=132;x+=4)g+=L(`M${x} 196 L${x} 204`,s,.8);
 for(let i=1;i<=6;i++){
  const x=82+18*i/7,y=61+34*i/7;
  g+=L(`M${x-1} ${y+1} L${x+2} ${y-1} M${201-x} ${y+1} L${198-x} ${y-1}`,s,.8);
 }
 for(let y=118;y<185;y+=13)for(let x=78;x<128;x+=11)
  g+=L(`M${x-2} ${y} L${x} ${y+3} L${x+2} ${y}`,s,.65,'opacity=".45"');
 return `<g data-garment="knit-vest">${g}</g>`;
}
'''

# T-105: 승인 시안과 같은 V넥 목선/짧은 주름을 단품·착장에 함께 사용한다.
PREPPY_ITEM_SCRIPT = r'''
// T-107: 단색 바시티의 시보리 칼라/소매·스냅을 단품과 착장에 같이 쓴다.
function varsityJacket(c,alpha=1){
 const s=st(c);let g=SHAPES.outer("bomber",c,alpha);
 g+=P("M79 60 Q100 47 121 60 L116 67 Q100 58 84 67 Z",shade(c,.9),s);
 g+=L("M81 58 Q100 51 119 58 M83 62 Q100 55 117 62",s,1);
 g+=P("M32 201 L51 203 L50 214 L32 212 Z M149 203 L168 201 L168 212 L150 214 Z",shade(c,.9),s);
 g+=L("M35 204 L49 206 M35 208 L49 210 M151 206 L165 204 M151 210 L165 208",s,1);
 for(let y=86;y<=192;y+=22)g+=`<circle cx="92" cy="${y}" r="2" fill="${s}"/>`;
 g+=L("M66 165 L80 156 M120 156 L134 165",s,1.7);
 return `<g data-garment="varsity">${g}</g>`;
}
// T-105: 기존 라운드 니트/민무늬 미니와 형태를 구별한다.
function vneckKnit(c){
 const s=st(c);
 const g=P("M64 66 L46 86 L42 206 L56 208 L64 110 Z M136 66 L154 86 L158 206 L144 208 L136 110 Z",shade(c,.94),s)
  +P("M64 66 L84 58 L100 90 L116 58 L136 66 L138 206 L62 206 Z",c,s)
  +L("M84 58 L100 90 L116 58",s,2.6)+L("M63 196 L137 196 M63 201 L137 201",s,1);
 return `<g data-garment="vneck-knit">${g}</g>`;
}
function pleatedMini(c){
 const s=st(c);
 let g=P("M66 204 L134 204 L150 272 L50 272 Z",c,s)+L("M66 212 L134 212",s,1.4);
 for(let n=0;n<7;n++){const x=70+n*10;g+=L(`M${x} 214 L${56+n*15} 270`,s,1.3);}
 return `<g data-garment="pleated-mini">${g}</g>`;
}
'''

# T-109: 새 여름 상의를 반팔 퍼프/비크롭 셔링으로 단품·착장에서 동일하게 구별한다.
SUMMER_LOVELY_SCRIPT = r'''
function summerLovelyTop(k,c){
 const s=st(c);let g="";
 if(k==="puffblouse"){
  g+=P("M65 66 Q46 62 41 82 Q38 97 53 108 L67 100 Z M135 66 Q154 62 159 82 Q162 97 147 108 L133 100 Z",shade(c,.94),s);
  g+=P("M65 66 L82 61 Q100 83 118 61 L135 66 L133 128 L140 204 L60 204 L67 128 Z",c,s);
  g+=L("M82 61 Q100 83 118 61 M48 100 L63 96 M137 96 L152 100 M100 77 L100 202",s,1.3);
  for(let y=96;y<=182;y+=24)g+=`<circle cx="100" cy="${y}" r="1.6" fill="${s}"/>`;
 }else{
  g+=P("M64 66 L44 84 L52 104 L64 96 Z M136 66 L156 84 L148 104 L136 96 Z",shade(c,.94),s);
  // T-110: 양쪽 옆선에 주름을 모으되 중앙 끈/몸통 전체 줄무늬는 넣지 않는다.
  g+=P("M64 66 Q82 58 88 58 Q100 70 112 58 Q118 58 136 66 L136 124 Q129 149 133 170 L138 201 Q100 211 62 201 L67 170 Q71 149 64 124 Z",c,s);
  g+=L("M88 58 Q100 73 112 58",s,1.8);
  const gathers=P("M134 125 Q129 149 133 170 L136 188 Q126 169 126 151 Q126 136 134 125 Z",shade(c,.94),"none",'opacity=".45"')
   +L("M126 129 Q132 132 135 125 M117 143 Q126 147 132 137 M111 155 Q122 161 131 149 M114 168 Q125 174 132 161 M120 181 Q130 185 134 174",s,1.2,'opacity=".82"');
  g+=gathers+`<g transform="translate(200 0) scale(-1 1)">${gathers}</g>`;
 }
 return `<g data-garment="${k==='puffblouse'?'puff-short-blouse':'shirred-short-tee'}">${g}</g>`;
}
'''

# T-110: 같은 하의 SVG를 단품과 착장에서 사용한다. 색·보온 판정은 표를 따른다.
SPORTY_BOTTOM_SCRIPT = r'''
function cargoShorts(c){
 const s=st(c);let g=SHAPES.bottom("shorts",c);
 g+=P("M61 237 L79 237 L80 262 L60 262 Z M121 237 L139 237 L140 262 L120 262 Z",shade(c,.96),s);
 g+=P("M60 236 L80 236 L78 244 L62 244 Z M120 236 L140 236 L138 244 L122 244 Z",c,s);
 g+=L("M65 255 L75 255 M125 255 L135 255",s,.8,'opacity=".55"');
 return `<g data-garment="cargo-shorts">${g}</g>`;
}
function tennisSkirt(c){
 const s=st(c);
 let g=P("M74 252 L126 252 L128 277 L105 277 L100 266 L95 277 L72 277 Z",shade(c,.9),s);
 g+=P("M66 204 L134 204 L150 270 Q100 279 50 270 Z",c,s);
 g+=P("M66 204 L134 204 L136 216 L64 216 Z",shade(c,.96),s);
 for(let n=0;n<5;n++){const x=72+n*14;g+=L(`M${x} 219 L${56+n*22} 269`,s,1);}
 g+=L("M54 266 Q100 274 146 266",s,.8,'opacity=".6"');
 return `<g data-garment="tennis-skirt">${g}</g>`;
}
'''

# T-124: 니트 넥 3종과 와이드 데님을 단품 · 착장에서 구별한다.
# 헨리넥 · 하프집업은 **앞을 연 모양**으로 그린다 (2026-12-18 회의 6번) — 여밈을 몸통 길이의
# 1/3~2/5쯤(y 58 → 112 · 118) 내리고 젖혀진 플래킷과 안쪽 V를 함께 그려 닫힌 니트와 가른다.
# 01에 아이템이 들어오기 전에는 이름이 안 맞아 아무 가지도 타지 않는다 (추천 판정과 무관).
SPLIT_ITEM_SCRIPT = r"""
function henleyKnit(c){
 const s=st(c);let g=SHAPES.top("knitT",c);
 g+=P("M90 60 Q100 68 110 60 L104 112 L96 112 Z",shade(c,.74),s);
 g+=P("M90 60 L96 112 L87 110 L81 62 Z",shade(c,.92),s);
 g+=P("M110 60 L104 112 L113 110 L119 62 Z",shade(c,.92),s);
 g+=L("M100 112 L100 136",s,1.4);
 for(let y=120;y<=132;y+=12)g+=`<circle cx="100" cy="${y}" r="2.2" fill="${s}"/>`;
 g+=L("M64 198 L138 198",s,1);
 return `<g data-garment="henley-knit">${g}</g>`;
}
function halfZipKnit(c){
 const s=st(c);let g=SHAPES.top("knitT",c);
 g+=P("M88 60 Q100 68 112 60 L100 106 Z",shade(c,.74),s);
 g+=P("M88 60 L100 106 L85 101 L80 57 Z",shade(c,.88),s);
 g+=P("M112 60 L100 106 L115 101 L120 57 Z",shade(c,.88),s);
 g+=L("M100 106 L100 152",s,2.2);
 g+=`<rect x="97" y="105" width="6" height="10" rx="2" fill="${s}"/>`;
 g+=L("M64 198 L138 198",s,1);
 return `<g data-garment="halfzip-knit">${g}</g>`;
}
function cargoPants(c){
 const s=st(c);let g=SHAPES.bottom("chino",c);
 g+=P("M66 268 L88 268 L89 306 L65 306 Z M112 268 L134 268 L135 306 L111 306 Z",shade(c,.96),s);
 g+=P("M65 267 L89 267 L87 276 L67 276 Z M111 267 L135 267 L133 276 L113 276 Z",c,s);
 g+=L("M71 298 L83 298 M117 298 L129 298",s,.8,'opacity=".55"');
 return `<g data-garment="cargo-pants">${g}</g>`;
}
function wideDenim(c){
 const s=st(c);
 let g=P("M64 204 L136 204 L158 396 L104 398 L100 250 L96 398 L42 396 Z",c,s);
 g+=L("M66 214 L134 214",s,1);
 g+=L("M70 216 Q78 232 90 224 M130 216 Q122 232 110 224",s,1);
 g+=L("M56 300 L50 396 M144 300 L150 396",s,.8,'opacity=".6"');
 return `<g data-garment="wide-denim">${g}</g>`;
}
"""

# T-138: 단품과 착장 그림을 같은 SVG로 그린다. 추천과 색 판정은 표와 엔진에서 한다.
EXPANSION_SCRIPT = r"""
const expansionKind={
 "숏 발마칸 코트":"shortbalmacaan","피코트":"peacoat","퀼팅 재킷":"quilted",
 "오버핏 반팔 티셔츠":"oversizetee","슬림핏 반팔 티셔츠":"slimtee","헨리넥 긴팔 티셔츠":"henleytee",
 "슬림 스쿱넥 긴팔 티셔츠":"scooptee","크롭 긴팔 티셔츠":"croplstee",
 "데님 셔츠":"denimshirt","샴브레이 셔츠":"chambrayshirt","옥스포드 버튼다운 셔츠":"oxfordshirt",
 "체크 플란넬 셔츠":"flannelshirt","오픈카라 반팔 셔츠":"opencollar",
 "플레어 미디 스커트":"flaremidi","스트레이트 트랙 팬츠":"trackpants"
};
function expansionOuter(k,c,a){
 if(!["shortbalmacaan","peacoat","quilted"].includes(k))return null;
 const s=st(c), y=k==="quilted"?221:k==="peacoat"?244:249;
 const body=`M64 62 Q80 55 90 58 L110 58 Q120 55 136 62 L148 ${y} L52 ${y} Z`;
 let g=P("M65 63 L43 84 L34 213 L55 215 L64 113 Z M135 63 L157 84 L166 213 L145 215 L136 113 Z",shade(c,.93),s);
 g+=P(body,c,s);
 if(k==="shortbalmacaan"){
  g+=P("M89 57 Q100 55 111 57 L114 79 L100 73 L86 79 Z",shade(c,.87),s);
  g+=L("M100 73 V242 M64 175 L81 160 M136 175 L119 160",s,1.4);
  g+=`<circle cx="100" cy="82" r="2.4" fill="${s}"/>`;
 }else if(k==="peacoat"){
  g+=P("M91 58 L72 81 L88 91 L82 106 L102 142 L106 82 Z M109 58 L128 81 L112 91 L118 106 L104 126 L99 82 Z",shade(c,.86),s);
  g+=L("M105 140 L107 239 M63 158 L81 150 M137 158 L119 150",s,1.2);
  for(const x of [87,113])for(const cy of [139,165,192])g+=`<circle cx="${x}" cy="${cy}" r="2.6" fill="${s}"/>`;
 }else{
  g+=P("M89 58 Q100 74 111 58 L112 65 Q100 82 88 65 Z",shade(c,.91),s);
  for(let y=84;y<207;y+=24){
   g+=L(`M66 ${y} L81 ${y+12} L98 ${y} M102 ${y} L119 ${y+12} L134 ${y}`,s,.8,'opacity=".64"');
   g+=L(`M66 ${y+24} L81 ${y+12} L98 ${y+24} M102 ${y+24} L119 ${y+12} L134 ${y+24}`,s,.8,'opacity=".64"');
  }
  g+=L("M100 73 V218 M66 169 L84 163 M134 169 L116 163",s,1.7);
 }
 return `<g data-garment="${k}" opacity="${a}">${g}</g>`;
}
function expansionTop(k,c,baseColor){
 const tees=["oversizetee","slimtee","henleytee","scooptee","croplstee"];
 const shirts=["denimshirt","chambrayshirt","oxfordshirt","flannelshirt","opencollar"];
 if(!tees.includes(k)&&!shirts.includes(k))return null;
 const s=st(c), short=["oversizetee","slimtee","opencollar"].includes(k);
 const width=k==="oversizetee"?50:["slimtee","scooptee","croplstee"].includes(k)?32:37;
 const left=100-width,right=100+width,end=k==="croplstee"?174:k==="oversizetee"?211:204;
 const slit=k==="opencollar"?89:k==="scooptee"?89:71;
 const body=`M${left} 64 L88 58 Q100 ${slit} 112 58 L${right} 64 L${right-2} ${end} Q100 ${end+3} ${left+2} ${end} Z`;
 const sleeves=short?`M${left} 65 L${left-22} 82 L${left-15} 119 L${left+3} 108 Z M${right} 65 L${right+22} 82 L${right+15} 119 L${right-3} 108 Z`
  :`M${left} 64 L${left-15} 88 L${left-27} 191 L${left-11} 194 L${left+7} 109 Z M${right} 64 L${right+15} 88 L${right+27} 191 L${right+11} 194 L${right-7} 109 Z`;
 let g=P(sleeves,shade(c,.94),s)+P(body,c,s)+L(`M88 58 Q100 ${slit} 112 58`,s,1.7);
 if(k==="henleytee"){
  g+=P("M94 64 L106 64 L104 106 L96 106 Z",shade(c,.88),s);
  for(const y of [82,92,102])g+=`<circle cx="100" cy="${y}" r="1.7" fill="${s}"/>`;
 }
 if(shirts.includes(k)){
  if(k==="opencollar"){
   if(baseColor)g+=P("M91 66 L109 66 L103 105 L97 105 Z",baseColor,s);
   g+=P("M88 57 L79 74 L91 81 L86 94 L101 106 Z M112 57 L121 74 L109 81 L114 94 L101 106 Z",shade(c,.92),s);
  }else{
   g+=P("M90 57 L84 68 L93 87 L100 73 Z M110 57 L116 68 L107 87 L100 73 Z",shade(c,.91),s);
  }
  g+=L(`M100 ${k==="opencollar"?105:75} V198`,s,1);
  for(const y of [112,134,156,178])g+=`<circle cx="100" cy="${y}" r="1.6" fill="${s}"/>`;
  if(k==="denimshirt"||k==="chambrayshirt"){
   for(const x of [71,112]){
    g+=P(`M${x} 95 H${x+16} V111 L${x+8} 116 L${x} 111 Z`,shade(c,.92),s);
    if(k==="denimshirt")g+=L(`M${x} 98 H${x+16}`,s,1.2);
   }
   if(k==="denimshirt")g+=L("M65 76 L86 86 M114 86 L135 76",shade(c,1.24),1.5);
  }
  if(k==="oxfordshirt")for(const x of [93,107])g+=`<circle cx="${x}" cy="82" r="1.8" fill="${s}"/>`;
  if(k==="flannelshirt"){
   for(const x of [76,89,112,125])g+=L(`M${x} 91 V195`,s,2,'opacity=".36"');
   for(const y of [98,117,136,155,174,193])g+=L(`M66 ${y} H134`,s,2,'opacity=".36"');
  }
 }
 return `<g data-garment="${k}">${g}</g>`;
}
function expansionBottom(k,c){
 const s=st(c);
 if(k==="flaremidi")return `<g data-garment="${k}">${P("M66 204 H134 Q146 259 161 283 Q100 303 39 283 Q54 259 66 204 Z",c,s)+L("M66 213 H134 M76 232 Q74 257 67 281 M124 232 Q126 257 133 281",s,1,'opacity=".58"')}</g>`;
 if(k==="trackpants")return `<g data-garment="${k}">${P("M65 204 H135 L148 397 H111 L100 247 L89 397 H52 Z",c,s)+L("M64 214 H136 M62 224 L55 395 M138 224 L145 395",shade(c,1.32),1.5)}</g>`;
 return null;
}
"""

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
          subtitle: str, comparison: bool = False) -> str:
    """엔진 결과(scen · outs · items)와 동적 HEX 맵을 넣은 완성 페이지."""
    html = TEMPLATE.read_text(encoding="utf-8")
    payload = dict(data)
    hex_map = payload.pop("hex", None)

    # 0. tables.colors 기반 원단 톤 HEX 동적 주입 + 소품/통계 미등록 색 폴백 (T-112)
    if hex_map:
        html = _cut(
            html,
            'const HEX={"흰색":"#FFFFFF","아이보리":"#F5F0E1","라이트그레이":"#C8C8C8",'
            '"그레이":"#8C8C8C","차콜":"#3C3C3C","검정":"#141414","네이비":"#1F2A44",'
            '"베이지":"#D8C3A5","카키":"#5E5B3C","브라운":"#6B4423","연청":"#8FAACC",'
            '"진청":"#2E4A7A","버건디":"#6D1A2B","하늘":"#9CCBEA"};',
            f"const HEX={json.dumps(hex_map, ensure_ascii=False)};",
            what="색상 HEX 표")
    html = _cut(
        html,
        'g+=k==="gloves"?SHAPES.gloves(HEX[x.color],a):SHAPES.scarf(HEX[x.color],a)',
        'g+=k==="gloves"?SHAPES.gloves(HEX[x.color]||"#888",a):SHAPES.scarf(HEX[x.color]||"#888",a)',
        what="소품 HEX 폴백")
    html = _cut(
        html,
        'style="width:${v/mx*100}%;${col?`background:${HEX[k]};opacity:1;border:1px solid #0002`:""}"',
        'style="width:${v/mx*100}%;${col?`background:${HEX[k]||"#888"};opacity:1;border:1px solid #0002`:""}"',
        what="통계 막대 HEX 폴백")

    # T-101: 표의 형태를 단품과 착장에 함께 전달하고 이전 자료는 기존 분류로 돌린다.
    html = _cut(html, 'function kind(slot,name){const n=name||"";',
                SHOE_SCRIPT + KNIT_VEST_SCRIPT + PREPPY_ITEM_SCRIPT + SUMMER_LOVELY_SCRIPT + SPORTY_BOTTOM_SCRIPT + SPLIT_ITEM_SCRIPT + '\nfunction kind(slot,name,form){const n=name||"";'
                'if(slot==="신발"){const k=shoeKind(form);if(k)return k;}',
                what="신발 형태 분류")
    html = _cut(html, 'kind("신발",x.item)', 'kind("신발",x.item,x.form)', what="착장 신발 형태")
    html = _cut(html, 'kind(it.slot,it.item)', 'kind(it.slot,it.item,it.form)', what="단품 신발 형태")

    # T-103: 기존 베스트/뷔스티에 공통 분류에서 니트 베스트만 분리한다.
    html = _cut(html, 'if(slot==="상의"||slot==="이너"){',
                'if(slot==="상의"||slot==="이너"){if(n==="퍼프 반팔 블라우스")return"puffblouse";'
                'if(n==="셔링 반팔 티셔츠")return"shirredtee";if(n==="브이넥 니트")return"vneckknit";'
                'if(n==="니트 베스트")return"knitvest";',
                what="니트 베스트 분류")
    html = _cut(html, 'top(k,c){const s=st(c);',
                'top(k,c){const s=st(c);if(k==="puffblouse"||k==="shirredtee")return summerLovelyTop(k,c);'
                'if(k==="vneckknit")return vneckKnit(c);'
                'if(k==="knitvest")return knitVest(c);',
                what="니트 베스트 공통 그림")
    html = _cut(html, 'SHAPES.top("bustier",HEX[t.color]||"#888")',
                'SHAPES.top(kind("상의",t.item)==="knitvest"?"knitvest":"bustier",HEX[t.color]||"#888")',
                what="이전 덧입기 착장의 니트 베스트")
    html = _cut(html, 'it.layer==="over"?"bustier":k',
                'it.layer==="over"&&k!=="knitvest"?"bustier":k',
                what="이전 덧입기 단품의 니트 베스트")

    # T-105: 일반/겨울 플리츠의 짧은 주름은 보온값과 독립적인 같은 실루엣이다.
    html = _cut(html, 'if(slot==="하의"){',
                'if(slot==="하의"){if(n==="카고 반바지")return"cargoshorts";'
                'if(n==="테니스 스커트")return"tennismini";if(n==="플리츠 미니 스커트"||n==="겨울 플리츠 미니 스커트")'
                'return"pleatedmini";', what="플리츠 미니 분류")
    html = _cut(html, 'bottom(k,c){const s=st(c);',
                'bottom(k,c){const s=st(c);if(k==="cargoshorts")return cargoShorts(c);'
                'if(k==="tennismini")return tennisSkirt(c);if(k==="pleatedmini")return pleatedMini(c);',
                what="플리츠 미니 공통 그림")

    # T-124: 니트 넥은 `/니트/` 한 가지로 뭉뚱그려 그려져 헨리넥 · 하프집업이 구별되지 않았다.
    # 이름 가지를 일반 `/니트/`보다 앞에 둔다 (여는 괄호 바로 뒤에 끼운다).
    html = _cut(html, 'if(slot==="상의"||slot==="이너"){',
                'if(slot==="상의"||slot==="이너"){if(n==="헨리넥 니트")return"henleyknit";'
                'if(n==="하프집업 니트")return"halfzipknit";',
                what="니트 넥 세분화 분류")
    html = _cut(html, 'top(k,c){const s=st(c);',
                'top(k,c){const s=st(c);if(k==="henleyknit")return henleyKnit(c);'
                'if(k==="halfzipknit")return halfZipKnit(c);',
                what="니트 넥 세분화 그림")
    # T-124: 와이드 데님은 밑단이 넓은 것이, 카고는 허벅지 주머니가 핵심이라 기본
    # `jeans` · `chino` 그림으로는 서로 구별되지 않는다. 기모 짝도 같은 그림을 쓴다
    # (이름으로 걸러 `기모 와이드 데님 팬츠` · `기모 카고 팬츠`까지 받는다).
    html = _cut(html, 'if(slot==="하의"){',
                'if(slot==="하의"){if(/와이드 데님 팬츠/.test(n))return"widedenim";'
                'if(/카고 팬츠/.test(n))return"cargopants";',
                what="와이드 데님 · 긴 카고 분류")
    html = _cut(html, 'bottom(k,c){const s=st(c);',
                'bottom(k,c){const s=st(c);if(k==="widedenim")return wideDenim(c);'
                'if(k==="cargopants")return cargoPants(c);',
                what="와이드 데님 · 긴 카고 그림")

    # T-99: 세분화된 여름 신발을 운동화 그림으로 보이지 않게 한다. 원본 템플릿은 보존한다.
    html = _cut(html, 'if(slot==="원피스")return"dress";',
                'if(slot==="신발"&&n==="스트랩 샌들")return"strapsandal";'
                'if(slot==="신발"&&n==="슬라이드")return"slide";'
                'if(slot==="원피스")return"dress";', what="세분화 샌들 분류")
    html = _cut(html, 'shoes(k,c){const s=st(c);',
                'shoes(k,c){const s=st(c);'
                'if(k==="strapsandal"||k==="slide"){'
                'let one=x=>P(`M${x-2} 412 Q${x+18} 408 ${x+36} 412 L${x+38} 420 L${x-4} 420 Z`,c,s)+'
                '(k==="strapsandal"?'
                'P(`M${x} 398 L${x+7} 396 L${x+27} 412 L${x+20} 414 Z`,c,s)+'
                'P(`M${x+24} 396 L${x+31} 399 L${x+10} 414 L${x+3} 411 Z`,c,s):'
                'P(`M${x+4} 398 Q${x+18} 394 ${x+30} 400 L${x+31} 411 L${x+3} 411 Z`,c,s));'
                'return one(56)+one(104);}', what="세분화 샌들 그림")

    html = _cut(html, 'shoes(k,c){const s=st(c);',
                'shoes(k,c){const s=st(c);const refined=detailedShoes(k,c);'
                'if(refined!==null)return refined;', what="신발 공통 그림")

    # T-93: 숏 더플의 짧은 기장·후드·토글과 롱부츠의 높이를 구별한다.
    html = _cut(html, 'if(slot==="아우터"){',
                'if(slot==="아우터"){if(n==="바시티 재킷")return"varsity";'
                'if(n==="숏 더플 코트")return"shortduffle";',
                what="숏 더플 분류")
    html = _cut(html, 'outer(k,c,alpha=1){const s=st(c);',
                'outer(k,c,alpha=1){if(k==="varsity")return varsityJacket(c,alpha);const s=st(c);',
                what="바시티 공통 그림")
    html = _cut(html, '{longpad:372,coat:340,',
                '{shortduffle:214,longpad:372,coat:340,', what="숏 더플 기장")
    html = _cut(html, '  if(k==="hoodzip")det+=',
                '  if(k==="shortduffle"){det+='
                'P("M80 60 Q100 30 120 60 Q100 54 80 60 Z",shade(c,.8),s);'
                'for(const y of [98,132,166])det+=L("M88 "+y+" L112 "+y,s,3);}\n'
                '  if(k==="hoodzip")det+=', what="숏 더플 후드와 토글")
    html = _cut(html, 'if(slot==="원피스")return"dress";',
                'if(slot==="신발"&&/롱부츠/.test(n))return"longboots";'
                'if(slot==="원피스")return"dress";', what="롱부츠 분류")
    html = _cut(html, 'let one=x=>k==="boots"?P(`M${x} 380 L${x+22} 380',
                'const bootTop=k==="longboots"?320:380;'
                'let one=x=>(k==="boots"||k==="longboots")?P(`M${x} ${bootTop} L${x+22} ${bootTop}',
                what="롱부츠 높이")
    html = _cut(html, 'v="44 374 112 50"',
                'v=k==="longboots"?"44 314 112 110":"44 374 112 50"',
                what="롱부츠 단품 그림 범위")

    # T-96: 트랙 재킷은 라펠·후드 없이 스탠드 칼라와 끝까지 열린 지퍼로 그린다.
    html = _cut(html, 'if(slot==="아우터"){',
                'if(slot==="아우터"){if(n==="트랙 재킷")return"trackzip";',
                what="트랙 재킷 분류")
    html = _cut(html, '{shortduffle:214,longpad:372,coat:340,',
                '{trackzip:232,shortduffle:214,longpad:372,coat:340,',
                what="트랙 재킷 기장")
    html = _cut(html, '  if(k==="hoodzip")det+=',
                '  if(k==="trackzip")det+='
                'P("M90 58 L88 44 L96 46 L96 64 Z",c,s)+'
                'P("M110 58 L112 44 L104 46 L104 64 Z",c,s)+'
                'L("M96 48 L96 230 M104 48 L104 230",s,1.5)+'
                'L("M56 226 L95 226 M105 226 L144 226",s,2);\n'
                '  if(k==="hoodzip")det+=', what="트랙 재킷 칼라와 풀지퍼")

    # T-86: 새 반지퍼 상의를 소매 길이·스탠드 칼라·지퍼로 구분한다.
    html = _cut(html, 'if(slot==="상의"||slot==="이너"){',
                'if(slot==="상의"||slot==="이너"){'
                'if(n==="하프집업 맨투맨")return"halfzip";'
                'if(n==="반팔 아노락")return"anorakS";', what="반지퍼 상의 분류")
    html = _cut(html, 'k==="teeS"||k==="shirtS"',
                'k==="anorakS"||k==="teeS"||k==="shirtS"', what="반팔 아노락 소매")
    html = _cut(html, '  return(sl?P(sl,shade(c,.94),s):"")+P(body,c,s)+det},',
                '  if(k==="halfzip")det+='
                'P("M87 60 L87 47 L113 47 L113 60 L100 86 Z",shade(c,.77),s)+'
                'P("M87 47 L100 86 L87 70 L81 60 Z M113 47 L100 86 L113 70 L119 60 Z",c,s)+'
                'L("M100 86 L100 124",s,2)+P("M97 85 H103 V94 H97 Z",s,s);'
                'if(k==="anorakS")det+='
                'P("M88 60 L88 48 L112 48 L112 60 L104 68 L100 60 L96 68 Z",c,s)+'
                'L("M100 50 L100 112",s,1.8)+L("M98 110 L102 110",s,2);'
                'if(k==="halfzip")det+=L("M62 196 L138 196",s,1);'
                'if(k==="anorakS")det+=L("M78 138 L122 138 L122 160 L78 160 Z",s,1);\n'
                '  return(sl?P(sl,shade(c,.94),s):"")+P(body,c,s)+det},',
                what="반지퍼 상의 그림")

    # T-97: 기본 속티를 먼저 그리고 반지퍼의 목·밑단과 오픈 셔츠 안쪽에 드러낸다.
    html = _cut(html, 'top(k,c){const s=st(c);',
                'top(k,c,baseColor=null){const s=st(c);', what="기본 속티 색 인자")
    html = _cut(html, '  let det="";if(k==="shirt"||k==="shirtS"||k==="polo")',
                '  if(baseColor&&(k==="shirt"||k==="shirtS"))body='
                '"M64 66 L88 58 L94 206 L62 206 Z M112 58 L136 66 L138 206 L106 206 Z";'
                'let det="";if(k==="shirt"||k==="shirtS"||k==="polo")',
                what="오픈 셔츠 앞판")
    html = _cut(html, '  return(sl?P(sl,shade(c,.94),s):"")+P(body,c,s)+det},',
                '  if(baseColor&&k==="halfzip")det+='
                'P("M92 58 L108 58 L100 84 Z",baseColor,s)+L("M64 208 L136 208",baseColor,3);'
                'if(baseColor&&k==="anorakS")det+='
                'P("M94 60 L106 60 L100 102 Z",baseColor,s)+'
                'L("M64 208 L136 208",baseColor,3);'
                'if(baseColor&&(k==="shirt"||k==="shirtS"))det+='
                'P("M95 78 L105 78 L108 206 L92 206 Z",baseColor,baseColor);'
                'return(sl?P(sl,shade(c,.94),s):"")+P(body,c,s)+det},',
                what="기본 속티 노출")
    html = _cut(html, 'tops=by("상의"),o=',
                'tops=by("상의").filter(t=>t.layer!=="base_tee"),'
                'base=by("상의").find(t=>t.layer==="base_tee"),o=',
                what="기본 속티와 겉 상의 분리")
    html = _cut(html, ' for(const t of tops.filter(t=>t.layer!=="over"))',
                ' if(base)g+=SHAPES.top(kind("상의",base.item),HEX[base.color]||"#888");'
                'for(const t of tops.filter(t=>t.layer!=="over"))',
                what="기본 속티 먼저 그리기")
    html = _cut(html, 'SHAPES.top(tk,tc)}',
                'SHAPES.top(tk,tc,base?(HEX[base.color]||"#fff"):null)}',
                what="겉 상의 안쪽 기본 속티 색")

    # 검수 #170: 큐롯은 치마처럼 보이는 하의다. 템플릿의 기본 치노 그림 대신 스커트를 쓴다.
    html = _cut(html, 'if(slot==="하의"){',
                'if(slot==="하의"){if(n==="큐롯 · 치마바지")return"skirt";',
                what="큐롯 그림 분류")

    # T-138: 검색용 쿨 표기가 붙더라도 단품과 착장의 그림은 같은 계열을 쓴다.
    html = _cut(html, 'function kind(slot,name,form){const n=name||"";',
                EXPANSION_SCRIPT + '\nfunction kind(slot,name,form){const n=name||"";'
                r'const expansion=expansionKind[n.replace(/\s+\([^)]*\)$/,"")];if(expansion)return expansion;',
                what="15종 그림 분류")
    html = _cut(html, 'top(k,c,baseColor=null){const s=st(c);',
                'top(k,c,baseColor=null){const extra=expansionTop(k,c,baseColor);'
                'if(extra!==null)return extra;const s=st(c);', what="15종 상의 그림")
    html = _cut(html, 'outer(k,c,alpha=1){',
                'outer(k,c,alpha=1){const extra=expansionOuter(k,c,alpha);'
                'if(extra!==null)return extra;', what="15종 아우터 그림")
    html = _cut(html, 'bottom(k,c){const s=st(c);',
                'bottom(k,c){const extra=expansionBottom(k,c);'
                'if(extra!==null)return extra;const s=st(c);', what="15종 하의 그림")
    html = _cut(html, 'g=SHAPES.outer(k,c);v=',
                'g=SHAPES.outer(k,c);v=["shortbalmacaan","peacoat","quilted"].includes(k)?'
                '"20 35 160 225":', what="숏코트 단품 그림 범위")
    html = _cut(html, 'v=/shorts|mini/.test(k)?',
                'v=k==="flaremidi"?"30 196 140 112":/shorts|mini/.test(k)?',
                what="플레어 단품 그림 범위")
    html = _cut(html, 'v="30 46 140 170"',
                'v=k==="oversizetee"?"22 46 156 174":"30 46 140 170"',
                what="오버핏 반팔 단품 그림 범위")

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
    boot = ("D=" + json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c") + ";\n"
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
    if comparison:
        columns = max(1, len(data.get('outs', ())))
        # 비교 모드는 캐러셀 대신 같은 크기의 착장을 한 줄에 둔다. 템플릿은 보존한다.
        css = (f'<style>#looks{{display:grid;grid-template-columns:repeat({columns},minmax(0,1fr));'
               'overflow:visible;scroll-snap-type:none;gap:12px;margin-top:0}'
               'header.band{display:none}main.band{padding:0 4px}'
               '.look{flex:none;min-width:0}'
               '.studio{grid-template-columns:30% minmax(0,1fr);height:420px;min-height:420px;'
               'box-sizing:border-box;padding:36px 6px 12px}'
               '.parts{height:100%;min-height:0;justify-content:center}'
               '.parts svg{flex:0 1 64px;min-height:0;width:88%;max-width:80px;max-height:64px}'
               '.parts .plus{flex-shrink:0}'
               '.fig svg{width:100%;height:330px;display:block}'
               '.info{padding:12px}.items li{grid-template-columns:14px minmax(0,1fr);font-size:13px}'
               '.items a{grid-column:2}.sw{width:14px;height:14px}</style>')
        html = _cut(html, '</head>', css + '</head>', what='나란히 비교 배치')
    return html
