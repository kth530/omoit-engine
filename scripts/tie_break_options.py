"""동점 규칙 선택지를 **메모리에서만** 바꿔 재 본다 (T-124 6-G ㉡ 후속 · 12/19).

세분화 아이템은 원형에서 값을 통째로 복사해 **판정이 늘 동점**이고, 동점은 마지막에
`RANK_KEYS`의 `id`(= 02 '상하의 조합'의 짝 ID)로 갈린다. 새 짝은 늘 뒤 번호라 영영 진다.
어떤 규칙으로 바꾸면 얼마나 달라지는지 안마다 잰다.

**읽기 전용이다.** 엑셀 · `data/build/` · 엔진 파일을 고치지 않고 불러온 표와 함수를
메모리에서만 바꾼다. 바꿀 자리를 못 찾으면 조용히 넘어가지 않고 멈춘다 — 엔진이 바뀌면
그때 이 파일의 실험 정의를 지금 코드에 맞춘다 (`d22_heat_paths.py`와 같은 방식).

    python scripts/tie_break_options.py            # 안 전체
    python scripts/tie_break_options.py E2 E5      # 고른 것만
"""

from __future__ import annotations

import sys
import time
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from engine import candidates as cand_mod, config, load, outfit as outfit_mod, rank  # noqa: E402
from engine.recommend import recommend                                              # noqa: E402
from make_review_sheet import situations, _request                                  # noqa: E402

#: T-124로 넣은 7종과, 열어 두었지만 한 번도 안 나오는 부츠 계열 (6-G ㉢)
NEW_ITEMS = ("헨리넥 니트", "하프집업 니트", "카라 니트", "와이드 데님 팬츠",
             "기모 와이드 데님 팬츠", "긴 카고 팬츠", "기모 카고 팬츠")
BOOTS = ("부츠", "첼시 부츠", "워커 부츠")
SLOTS = ("top", "bottom", "outer", "shoes")

#: `main()`이 담아 두는 표 — 안을 만들 때 표 값을 확인하는 데만 쓴다
_TABLES = None


def _band(q) -> str:
    """검수 상황을 기온대 넷으로 묶는다 (6-G ㉣와 같은 기준)."""
    if q.temp_max <= 8:
        return "추위"
    if q.temp_max <= 18:
        return "선선"
    return "더위" if q.temp_min >= 22 else "중간"


def measure(tables) -> dict:
    """상황 30개를 돌려 비교할 값들을 모은다."""
    started = time.perf_counter()
    lines: list[str] = []
    first: list[str] = []
    seen: defaultdict[tuple, set] = defaultdict(set)
    used = Counter()
    layered = top_layered = 0
    outers: set[str] = set()
    warmth = Counter()
    for q in (_request(s) for s in situations(no_pc=True)):
        result = recommend(q, tables, alternatives_per_card=2)
        band = _band(q)
        for o in result["outfits"]:
            line = " | ".join(f"{i['slot']}:{i['item']}:{i['color']}" for i in o["items"])
            lines.append(line)
            if o["rank"] == 1:
                first.append(line)
            if sum(1 for i in o["items"] if i["slot"] == "top") > 1:
                layered += 1
                if o["rank"] == 1:
                    top_layered += 1
            warmth[o["warmth"]["outdoor"]] += 1
            for i in o["items"]:
                used[i["item"]] += 1
                if i["slot"] in SLOTS:
                    seen[(o["style"], band, i["slot"])].add(i["item"])
                if i["slot"] == "outer":
                    outers.add(i["item"])
        for group in result.get("alternatives", ()):
            for o in group["outfits"]:
                for i in o["items"]:
                    if i["slot"] in SLOTS:
                        seen[(group["style"], band, i["slot"])].add(i["item"])
    return {
        "lines": lines, "first": first,
        "new": sum(1 for n in NEW_ITEMS if used[n]),
        "new_lines": sum(used[n] for n in NEW_ITEMS),
        "boots": sum(used[n] for n in BOOTS),
        "cells": len(seen),
        "ge5": sum(1 for v in seen.values() if len(v) >= 5),
        "ge3": sum(1 for v in seen.values() if len(v) >= 3),
        "secs": time.perf_counter() - started,
        "layered": layered, "top_layered": top_layered,
        "outers": len(outers), "ok": warmth.get("적당", 0),
    }


def report(name: str, base: dict, got: dict) -> None:
    changed = sum(1 for a, b in zip(base["lines"], got["lines"]) if a != b)
    first = sum(1 for a, b in zip(base["first"], got["first"]) if a != b)
    print(f"{name:34} {changed:3}/90 {first:3}/30 | 새 아이템 {got['new']}종 {got['new_lines']:2}줄 "
          f"| 부츠 {got['boots']:2}줄 | 5종 {got['ge5']:2}/{got['cells']} 3종 {got['ge3']:2} "
          f"| 두 겹 {got['layered']:2} | 적당 {got['ok']:2} | 아우터 {got['outers']:2} "
          f"| {got['secs']:5.1f}초")


# ------------------------------------------------------------------ 안마다 바꾸는 것

def e1_table_priority(tables):
    """안 1 — 02 '동점 우선 카드'(T-82)를 세분화 짝에 채운다. **엔진은 그대로다.**

    지금도 있는 칸이라 표만 고치면 된다. 그 짝의 스타일을 그대로 우선 카드로 준다.
    """
    names = set(NEW_ITEMS)
    pairs = {}
    hit = 0
    for pid, row in tables.pairs.items():
        row = dict(row)
        if row.get("top") in names or row.get("bottom") in names:
            cards = tuple(row.get("styles") or ())
            if cards:
                row["tie_priority_cards"] = tuple(
                    dict.fromkeys(tuple(row.get("tie_priority_cards", ())) + cards))
                hit += 1
        pairs[pid] = row
    if not hit:
        sys.exit("tie_break_options: 세분화 짝을 02에서 못 찾았다 — 실험 정의를 지금 표에 맞춘다")
    return replace(tables, pairs=pairs), None


def e3_distinct_values(tables):
    """안 3 — 세분화 아이템의 **스타일 태그를 원형과 다르게** 한다 (근거가 있을 때만).

    와이드 핏은 품이 커서 깔끔 · 포멀 쪽이 아니고 캐주얼 · 스트릿 쪽이다. 니트 넥은
    여밈이 보이는 만큼 댄디 · 프레피 쪽이 는다. **근거 없는 값은 건드리지 않는다**
    (기온 · clo는 그대로 둔다 — 실측이 없다).
    """
    tweak = {
        "와이드 데님 팬츠": ("캐주얼", "스트릿"),
        "기모 와이드 데님 팬츠": ("캐주얼", "스트릿"),
        "긴 카고 팬츠": ("스트릿", "아메카지"),
        "기모 카고 팬츠": ("스트릿", "아메카지"),
        "헨리넥 니트": ("댄디", "아메카지"),
        "하프집업 니트": ("캐주얼", "스포티"),
        "카라 니트": ("프레피", "댄디"),
    }
    items = dict(tables.items)
    for name, styles in tweak.items():
        if name not in items:
            sys.exit(f"tie_break_options: '{name}'이 01에 없다 — 실험 정의를 지금 표에 맞춘다")
        items[name] = replace(items[name], styles=styles)
    return replace(tables, items=items,
                   items_by_id={i.id: i for i in items.values()}), None


# ---- pick() 안에서 카드마다 훑는 목록의 순서를 바꾸는 안들 (E2 · E5)

def _patch_pool(rule):
    """동점 기준 **맨 뒤(`id`)의 바로 앞**에 `rule`이 매긴 값을 끼운다.

    `pick`이 받은 목록을 제 `sort_key`로 다시 줄 세우므로, 목록 순서를 바꿔 봐야 소용이
    없다. 그래서 `Scored.key['id']`를 `(규칙 값, 원래 짝 ID)` 꼴로 바꿔 **다른 기준이 모두
    같을 때만** 갈리게 한다 — `RANK_KEYS`는 건드리지 않는다.

    `rule(scored, used, card)`에서 `used`는 **한 번 그냥 골라 본 결과**의 아이템 쓰임이다
    (같은 입력이면 같은 결과다 — 두 번 고를 뿐 무작위가 아니다).
    """
    original = rank.pick

    def wrap(s, value):
        return replace(s, key={**s.key, "id": (value, s.key["id"])})

    def patched(scored, weather=None, *, count=None, slot_styles=None,
                claim_order=None, card_pools=None):
        if not slot_styles:
            return original(scored, weather, count=count, slot_styles=slot_styles,
                            claim_order=claim_order, card_pools=card_pools)
        flat = [wrap(s, 0) for s in scored]
        pools = {k: [wrap(s, 0) for s in v] for k, v in (card_pools or {}).items()}
        first = original(flat, weather, count=count, slot_styles=slot_styles,
                         claim_order=claim_order, card_pools=pools or None)
        used = Counter(p.item.name for s in first for p in s.outfit.pieces)
        again = {style: [wrap(s, rule(s, used, n))
                         for s in (card_pools or {}).get(style, scored)]
                 for n, style in enumerate(slot_styles)}
        return original(flat, weather, count=count, slot_styles=slot_styles,
                        claim_order=claim_order, card_pools=again) or first

    rank.pick = patched
    return lambda: setattr(rank, "pick", original)


def e2_least_used(tables):
    """안 2 — 한 요청 안에서 **덜 쓰인 아이템**을 앞세운다 (카드 3장 사이).

    한 번 골라 본 결과에서 많이 쓰인 아이템일수록 뒤로 민다. 세분화 아이템만이 아니라
    **모든 아이템**에 걸린다.
    """
    return tables, _patch_pool(
        lambda s, used, card: sum(used[p.item.name] for p in s.outfit.pieces))


def e5_family_rotation(tables):
    """안 5(추천) — **가문 돌려쓰기**: 앞서 쓴 원형의 형제를 앞세운다.

    안 2는 모든 아이템을 흔들지만 이것은 **세분화한 가문 안에서만** 순서를 바꾼다.
    한 요청에서 그 가문이 이미 쓰였으면, 그 가문에서 **이미 쓴 식구**를 뒤로 민다 —
    가문 밖 코디는 값이 늘 0이라 그대로다.
    """
    family: dict[str, str] = {}
    for proto, kids in (("라운드넥 니트", ("헨리넥 니트", "하프집업 니트", "카라 니트")),
                        ("데님 팬츠", ("와이드 데님 팬츠",)),
                        ("기모 데님 팬츠", ("기모 와이드 데님 팬츠",)),
                        ("코튼 팬츠 · 치노", ("긴 카고 팬츠",)),
                        ("기모 코튼 팬츠 · 치노", ("기모 카고 팬츠",)),
                        ("부츠", ("첼시 부츠", "워커 부츠"))):
        if proto not in tables.items:
            sys.exit(f"tie_break_options: 원형 '{proto}'이 01에 없다 — 실험 정의를 맞춘다")
        for name in (proto,) + kids:
            family[name] = proto

    def rule(s, used, card):
        return sum(used[p.item.name] for p in s.outfit.pieces if p.item.name in family)

    return tables, _patch_pool(rule)


def _e4(shoe_budget: int | None, shape_budget: int | None, boot_lane: bool):
    """안 4 — 부츠가 잘리는 **가지 예산**을 손본다 (6-G ㉢의 진짜 길목).

    `add_shoes`는 부츠를 잘 내놓고(상황 4에서 720번) `_prefer`도 안 버린다(960/960).
    자르는 것은 **`_round_robin_by_outer(shapes, MAX_SHAPES_PER_PAIR)`** 다 — 아우터마다
    돌아가며 1등 신발만 남긴다. 부츠는 `_prefer`의 **기본템 수**에서 먼저 져서 1등이 될 수
    없으므로 영영 안 나온다.

    `boot_lane`이면 **T-35 방식**으로 부츠 계열 한 짝을 예산 밖에 따로 남긴다 — 추울 때만
    (`COLD_SHOE_MAX` 이하), 목이 있는 신발(01 '신발 목 높이')을 한 켤레. 예산을 늘리는
    안과 견주려고 둘을 한 함수로 뒀다.
    """
    from engine import weather as weather_mod
    order = {h: n for n, h in enumerate(("무릎 아래", "발목", "발목 아래"))}
    if not set(order) >= {i.shoe_height for i in _TABLES.items.values()
                          if i.slot == "신발" and i.shoe_height}:
        sys.exit("tie_break_options: 01의 '신발 목 높이' 값이 늘었다 — 실험 정의를 맞춘다")
    seen_read = weather_mod.read
    seen_rr = outfit_mod._round_robin_by_outer
    seen_shoes = config.MAX_SHOES_PER_PAIR
    seen_shapes = config.MAX_SHAPES_PER_PAIR
    here: dict[str, object] = {}

    def read(tables_, **kw):
        got = seen_read(tables_, **kw)
        here["w"] = got
        return got

    def booted(o):
        shoe = o.first("shoes")
        return bool(shoe) and order.get(shoe.item.shoe_height, 9) < order["발목 아래"]

    def round_robin(outfits, limit, *, key=None):
        got = seen_rr(outfits, limit, key=key) if key else seen_rr(outfits, limit)
        w = here.get("w")
        if not boot_lane or w is None or w.temp_max > COLD_SHOE_MAX:
            return got
        if any(booted(o) for o in got):
            return got
        # T-35: 예산 밖에 **한 켤레만** 따로 남긴다 (기존 줄을 밀어내지 않는다)
        extra = next((o for o in outfits if booted(o)), None)
        return got + [extra] if extra is not None else got

    if shoe_budget:
        config.MAX_SHOES_PER_PAIR = shoe_budget
    if shape_budget:
        config.MAX_SHAPES_PER_PAIR = shape_budget
    weather_mod.read = read
    outfit_mod._round_robin_by_outer = round_robin

    def undo():
        config.MAX_SHOES_PER_PAIR = seen_shoes
        config.MAX_SHAPES_PER_PAIR = seen_shapes
        weather_mod.read = seen_read
        outfit_mod._round_robin_by_outer = seen_rr

    return undo


def e4a_more_shoes(tables):
    """안 4-a — 형태 예산을 8 → 12로 늘린다 (뒤쪽 신발까지 살아남게)."""
    return tables, _e4(None, 12, False)


def e4a2_more_shapes_10(tables):
    """안 4-a′ — 형태 예산을 8 → 10까지만 (12는 따뜻함 '적당'을 하나 깎는다)."""
    return tables, _e4(None, 10, False)


def e4b_boot_lane(tables):
    """안 4-b(T-35 방식) — 추울 때 **부츠 계열 한 짝을 예산 밖에** 따로 남긴다."""
    return tables, _e4(None, None, True)


def e4c_boots_as_basic(tables):
    """안 4-c — **01에서 부츠를 '기본템'으로 표시**한다 (표만 고치는 안).

    6-G ㉢을 더 파 보니 진짜 길목은 동점이 아니라 `_prefer`의 **기본템 수**였다.
    `부츠`는 `기본템 = 아니오`인데 같이 오르는 `가죽 · 캔버스 · 러닝화`는 '예'라서,
    ID를 보기도 전에 진다. 겨울에 부츠가 무난하다고 보면 **표의 값이 틀린 것**이다.
    """
    items = dict(tables.items)
    changed = 0
    for name, item in list(items.items()):
        if item.slot == "신발" and item.shoe_height in ("발목", "무릎 아래") and not item.basic:
            items[name] = replace(item, basic=True)
            changed += 1
    if not changed:
        sys.exit("tie_break_options: 목 있는 신발을 01에서 못 찾았다 — 실험 정의를 맞춘다")
    return replace(tables, items=items,
                   items_by_id={i.id: i for i in items.values()}), None


def e4d_boots_combined(tables):
    """안 4-d — 안 4-c(기본템 표시) + 추울 때 목 높이 우선을 **같이**.

    따로 하면 둘 다 0줄이다: 기본템만 맞추면 `가죽 스니커즈`(I62)에 ID로 지고, 높이만
    앞세우면 기본템 수에서 먼저 진다. **한 벌 안에서 신발은 한 짝만 살아남는다**
    (`_round_robin_by_outer`가 아우터마다 돌아가며 1등 신발만 남긴다) — 그래서 부츠는
    '1등'이 되지 않으면 영영 안 나온다.
    """
    changed, _ = e4c_boots_as_basic(tables)
    return changed, _e4(None, None, True)


def e6_table_and_rotation(tables):
    """안 6 — 안 1(표에 우선) + 안 5(가문 돌려쓰기)를 같이."""
    changed, _ = e1_table_priority(tables)
    return e5_family_rotation(changed)


#: 안 4에서 '목 있는 신발'을 앞세우는 기온 — 6-G ㉣의 '추위' 묶음과 같게 두었다
COLD_SHOE_MAX = 8

OPTIONS = {
    "E1": ("안1 표에 동점 우선 적기(T-82)", e1_table_priority),
    "E2": ("안2 덜 쓰인 아이템 우선", e2_least_used),
    "E3": ("안3 값을 원형과 다르게", e3_distinct_values),
    "E4a": ("안4-a 형태 예산 8 → 12", e4a_more_shoes),
    "E4a2": ("안4-a′ 형태 예산 8 → 10", e4a2_more_shapes_10),
    "E4b": ("안4-b 부츠 전용 한 짝(T-35)", e4b_boot_lane),
    "E4c": ("안4-c 목 있는 신발을 기본템으로", e4c_boots_as_basic),
    "E4d": ("안4-d 4-c + 추울 때 목 높이", e4d_boots_combined),
    "E5": ("안5 가문 돌려쓰기(추천)", e5_family_rotation),
    "E6": ("안6 안1+안5 같이", e6_table_and_rotation),
}


def main() -> None:
    want = [a for a in sys.argv[1:] if a in OPTIONS] or list(OPTIONS)
    tables = load.load()
    globals()["_TABLES"] = tables
    base = measure(tables)
    print("안                                  바뀐줄  1순위 | 새 아이템      | 부츠    "
          "| 카드×칸          | 두 겹 | 적당 | 아우터 | 시간")
    report("E0 지금", base, base)
    for code in want:
        title, build = OPTIONS[code]
        changed, undo = build(tables)
        try:
            report(f"{code} {title}", base, measure(changed))
        finally:
            if undo:
                undo()


if __name__ == "__main__":
    main()
