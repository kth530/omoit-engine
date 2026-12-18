"""표끼리 이름 검사 · 기온별 후보 재계산 대조.

data/AGENTS.md 요구: 아이템 이름(01 ↔ 02) · 색 이름(01 · 02 · 03 · 04) · 스타일 13개(02).

재계산 대조는 회귀 감시다. 01 '기온별 후보'는 수식 결과 시트인데
23~27℃ 아우터 후보에서 볼레로(17~27℃)가 빠져 있다. 엔진은 '아이템 속성'에서
다시 계산하므로 영향이 없고, 여기서 차이를 경고로 드러내 엑셀을 고칠 거리를 남긴다.
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import oklch, sheet

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from engine import config as _engine_config  # noqa: E402

# 01 '아이템 속성'의 칸 → 01 '기온별 후보'의 1순위 후보 열
SLOT_TO_LISTED = {
    "아우터": "outer",
    "상의": "top",
    "원피스": "dress",
    "하의": "bottom",
    "레그웨어": "legwear",
    "신발": "shoes",
}


def run(data: dict[str, dict], warn) -> dict:
    """경고는 warn(code, message)로. 반환값은 _meta.json에 담을 요약."""
    summary = {}
    summary["names"] = _check_names(data, warn)
    _check_item_colors(data)
    _check_base_tees(data)
    _check_hood_types(data)
    _check_shoe_refinements(data)
    _check_shoe_choices(data)
    _check_alternative_cards(data)
    _check_pair_outers(data)
    summary["temp_bands"] = _check_temp_bands(data, warn)
    summary["color_matrix"] = _check_color_matrix(data, warn)
    return summary


def _check_item_colors(data: dict) -> None:
    """T-125: 01 '아이템 속성' ↔ 05 '아이템 색'이 ID · 이름 · 색으로 맞나.

    색 칸을 따로 빼면 한쪽만 고쳐 어긋날 수 있다. 엔진이 색 없는 아이템을 조용히
    들고 가지 않도록 변환할 때 멈춘다.
    """
    items = data['01_items']['items']
    colors = data['05_item_colors']['items']

    only_01 = sorted(set(items) - set(colors))
    only_05 = sorted(set(colors) - set(items))
    if only_01:
        raise ValueError(f"05 '아이템 색'에 줄이 없는 아이템: {only_01} "
                         f"(01과 05를 같이 고치세요)")
    if only_05:
        raise ValueError(f"01 '아이템 속성'에 없는 ID가 05에 있다: {only_05}")

    for item_id, item in items.items():
        if colors[item_id]['name'] != item['name']:
            raise ValueError(f"05 '종류'가 01과 다르다 ({item_id}): "
                             f"01 {item['name']!r} ↔ 05 {colors[item_id]['name']!r} "
                             f"(이름의 원본은 01이다)")
        if not colors[item_id]['main_colors']:
            raise ValueError(f"05에 주력 색이 비어 있다 ({item_id} {item['name']})")


def _check_pair_outers(data: dict) -> None:
    """T-106/107: 짝별 제외/우선 아우터와 연결 카드의 참조를 확인한다."""
    items = {i['name']: i for i in data['01_items']['items'].values()}
    for pair in data['02_pairs']['pairs'].values():
        for name in pair.get('avoid_outers', ()):
            if name not in items or items[name]['slot'] != '아우터':
                raise ValueError(f"피할 아우터 {pair['id']}: 01 아우터 이름을 확인하세요 ({name})")
        outers = pair.get('priority_outers', ())
        cards = pair.get('outer_priority_cards', ())
        if bool(outers) != bool(cards):
            raise ValueError(f"동점 우선 아우터 {pair['id']}: 아우터와 카드를 함께 지정하세요")
        for name in outers:
            if name not in items or items[name]['slot'] != '아우터':
                raise ValueError(f"동점 우선 아우터 {pair['id']}: 아우터 이름을 확인하세요 ({name})")
        if any(card not in data['02_style_groups']['groups'] for card in cards):
            raise ValueError(f"아우터 우선 카드 {pair['id']}: 카드 이름을 확인하세요")


def _check_alternative_cards(data: dict) -> None:
    """T-105: 대안 전용 아이템의 카드/일반 공급 차단/태그를 원본끼리 대조한다."""
    groups = data['02_style_groups']
    styled = data['02_item_styles']['items']
    for item_id, item in data['01_items']['items'].items():
        card = item.get('alternative_card')
        main_card = item.get('main_outer_card')
        top_card = item.get('main_top_card')
        minimum = item.get('main_top_min_temp')
        diversity = item.get('alternative_diversity_slots', [])
        if (bool(top_card) != (minimum is not None)
                or (top_card and (top_card != card or item['slot'] != '상의'
                                 or isinstance(minimum, bool)
                                 or not isinstance(minimum, (int, float))))):
            raise ValueError(f"대표 상의 보강 {item_id}: 같은 대안 카드·상의·숫자 기온 하한이 필요합니다")
        if diversity and (not card or len(set(diversity)) != len(diversity)
                          or any(s not in ('상의', '하의') for s in diversity)):
            raise ValueError(f"대안 다양성 칸 {item_id}: 연결 카드와 중복 없는 상의/하의 칸이 필요합니다")
        if main_card and (main_card != card or item['slot'] != '아우터'):
            raise ValueError(f"대표 보강 카드 {item_id}: 같은 대안 카드가 있는 전용 아우터여야 합니다")
        if not card:
            continue
        styles = styled.get(item_id, {}).get('styles', [])
        cards = {groups['group_of'].get(style, style) for style in styles}
        if (card not in groups['groups'] or card not in cards
                or not item['recipe_only']
                or (item['slot'] in ('상의', '하의') and not item['separate_budget'])
                or item['slot'] not in ('상의', '하의', '아우터')):
            raise ValueError(f"대안 전용 카드 {item_id}: 카드·태그·전용/별도 예산·상의/하의를 확인하세요")


# -------------------------------------------------------------- 이름 검사

def _check_names(data: dict, warn) -> dict:
    """표끼리 이름이 맞나 — 01 아이템 · 02 스타일 · 03 색 · 스타일 13개.

    이름이 어긋나면 엔진이 조용히 조합을 못 찾으니(빈 추천) 변환 때 잡는다.
    히트텍 · 발열 내의는 코디에 안 넣어서 02에 없는 것이 맞다 (D-11).
    """
    items = data["01_items"]["items"]
    styled = data["02_item_styles"]["items"]

    only_01 = sorted(set(items) - set(styled))
    only_02 = sorted(set(styled) - set(items))
    # I76 히트텍 · 발열 내의는 코디에 안 넣어서 02에 없는 것이 맞다
    only_01 = [i for i in only_01 if items[i]["slot"] != "내의"]
    if only_01:
        warn("NAME", f"01에만 있는 아이템 ID: {only_01}")
    if only_02:
        warn("NAME", f"02에만 있는 아이템 ID: {only_02}")

    for item_id in sorted(set(items) & set(styled)):
        a, b = items[item_id], styled[item_id]
        for field, label in (("name", "이름"), ("slot", "칸"), ("sex", "성별")):
            if a[field] != b[field]:
                warn("NAME", f"{item_id} {label}이 01 {a[field]!r} ≠ 02 {b[field]!r}")

    names = {v["name"] for v in items.values()}
    # T-66: 02는 **묶음 이름**으로도 짝을 적을 수 있다 (01 '아이템 속성'의 '묶음' 칸)
    names |= {v["bundle"] for v in items.values() if v.get("bundle")}

    # 02의 다른 시트가 쓰는 아이템 이름이 01에 다 있나
    used: dict[str, set[str]] = {}
    for pair in data["02_pairs"]["pairs"].values():
        used.setdefault("상하의 조합", set()).update(
            n for n in (pair["top"], pair["bottom"]) if n and n != "(없음)")
        used["상하의 조합"].update(pair["fleece_pairs"])
    used["아우터 붙이기"] = set(data["02_outer_fit"]["entries"])
    used["아우터 두 겹"] = {n for row in data["02_outer_layer"]["rows"]
                            for n in (row["inner"], row["outer"]) if n}
    used["신발"] = set(data["02_shoes"]["entries"])
    used["소품 · 레그웨어"] = set(data["02_acc_rules"]["entries"])
    used["같이 못 입는 조합"] = {n for p in data["02_exclusions"]["pairs"]
                                 for n in (p["item_a"], p["item_b"])}
    used["하의 × 신발"] = {n for p in data.get("02_bottom_shoes", {}).get("rows", [])
                            for n in (p['bottom'], p['shoes']) if n}
    recipes = data.get("02_additional_outfits", {}).get("rows", [])
    used["추가 코디"] = {n for p in recipes for n in (p['outer'], p['shoes']) if n}
    seen_recipes = set()
    cards = set(data['02_style_groups']['groups'])
    for recipe in recipes:
        if (recipe['pair_id'] not in data['02_pairs']['pairs']
                or recipe['card'] not in cards or recipe['id'] in seen_recipes):
            raise ValueError(f"추가 코디 {recipe['id']}: 조합·카드·고유 ID를 확인하세요")
        pair = data['02_pairs']['pairs'][recipe['pair_id']]
        styled_names = {v['name']: v for v in styled.values()}
        group_of = data['02_style_groups']['group_of']
        for name in (pair['top'], pair['bottom'], recipe['outer'], recipe['shoes']):
            item_cards = {group_of.get(s, s) for s in styled_names.get(name, {}).get('styles', [])}
            if recipe['card'] not in item_cards:
                raise ValueError(f"추가 코디 {recipe['id']}: {name}에 {recipe['card']} 태그가 없다")
        seen_recipes.add(recipe['id'])
    for where, used_names in used.items():
        unknown = sorted(used_names - names)
        if unknown:
            warn("NAME", f"02 '{where}'의 이름이 01 '아이템 속성'에 없다: {unknown}")

    # 색 목록 유효성 및 표끼리 색 이름 교차 검증
    colors_raw = data["03_colors"]["colors"]
    colors = [c["name"] for c in colors_raw]
    color_set = set(colors)
    if not colors:
        warn("NAME", "03 '색 목록'이 비어 있다")
    if len(colors) != len(color_set):
        seen_c: set[str] = set()
        dups = sorted({c for c in colors if c in seen_c or seen_c.add(c)})
        warn("NAME", f"03 '색 목록'에 중복 색 이름: {dups}")
    bad_hex = [c["name"] for c in colors_raw if not oklch.is_valid_hex(c.get("hex"))]
    if bad_hex:
        warn("NAME", f"03 '색 목록' HEX 형식이 잘못된 색: {bad_hex}")

    # T-113: 37색 팔레트일 때 config.COLOR_CLUSTERS 및 MUSINSA_COLOR_MAP 1:1 커버리지 검증
    if len(color_set) == 37:
        cluster_all: list[str] = []
        for members in _engine_config.COLOR_CLUSTERS.values():
            cluster_all.extend(members)
        if len(cluster_all) != len(set(cluster_all)):
            seen_cl: set[str] = set()
            dups_cl = sorted({c for c in cluster_all if c in seen_cl or seen_cl.add(c)})
            warn("NAME", f"COLOR_CLUSTERS에 중복 색이 있다: {dups_cl}")
        cluster_set = set(cluster_all)
        if cluster_set != color_set:
            missing_cl = sorted(color_set - cluster_set)
            extra_cl = sorted(cluster_set - color_set)
            warn("NAME", f"COLOR_CLUSTERS가 37색과 1:1 일치하지 않는다: 누락={missing_cl} 초과={extra_cl}")
        map_set = set(_engine_config.MUSINSA_COLOR_MAP)
        if map_set != color_set:
            warn("NAME", f"MUSINSA_COLOR_MAP이 37색과 1:1 일치하지 않는다: 차이={sorted(map_set ^ color_set)}")

    # T-125: 주력 · 보조 색은 05 '아이템 색'이 원본이다 (01에서 갈라냈다)
    in_05 = set()
    for v in data["05_item_colors"]["items"].values():
        in_05.update(v["main_colors"])
        in_05.update(v["sub_colors"])
    if in_05 - color_set:
        warn("NAME", f"05 주력 · 보조 색에 색 목록 밖 이름: {sorted(in_05 - color_set)}")

    pair_colors = {c for p in data["03_color_pairs"]["pairs"]
                   for c in (p["color_a"], p["color_b"])}
    if pair_colors != color_set:
        warn("NAME", f"03 '색 짝' 색이 '색 목록'과 다르다: {sorted(pair_colors ^ color_set)}")

    for exc in data["03_color_pairs"].get("_exceptions", []):
        unknown_exc = sorted({exc["color_a"], exc["color_b"]} - color_set)
        if unknown_exc:
            warn("NAME", f"03 '예외 조합표'에 색 목록 밖 이름: {unknown_exc}")

    cond_colors = {
        c for row in data["03_conditions"]["rows"]
        for c in (
            row["color_a"],
            row["color_b"],
            (row.get("side") or {}).get("top"),
            (row.get("side") or {}).get("bottom"),
        )
        if c
    }
    if cond_colors - color_set:
        warn("NAME", f"03 '조건'에 색 목록 밖 이름: {sorted(cond_colors - color_set)}")

    role_colors = {r["color"] for r in data["03_roles"]["roles"] if r.get("color")}
    if role_colors - color_set:
        warn("NAME", f"03 '색 역할' A표에 색 목록 밖 이름: {sorted(role_colors - color_set)}")

    # 02 '색 배치'의 칸별 텍스트 안에 색 목록에 없는 토큰(예: 오타)은 없는지 확인
    slot_tokens: set[str] = set()
    for s in data["02_color_slots"]["slots"]:
        text = s.get("colors_text") or ""
        # '메인 색 전부 + 버건디 · 카키 (상의 쪽 색)' 등에서 ' · ' 구분 색 토큰 검사
        for part in text.split("·"):
            token = part.split("(")[0].split("+")[-1].strip()
            if token and token in color_set:
                slot_tokens.add(token)
    if not slot_tokens and color_set:
        warn("NAME", "02 '색 배치'에서 색 목록의 색 이름을 하나도 찾지 못했다")

    for key, name in (("04_season", "퍼스널컬러 4계절"), ("04_skin", "피부 밝기 3단계")):
        grid_colors = set(data[key]["grid"])
        if grid_colors != color_set:
            warn("NAME", f"04 '{name}' 색이 색 목록과 다르다: {sorted(grid_colors ^ color_set)}")

    # 스타일 13개
    styles = data["02_style_fit"]["styles"]
    style_set = set(styles)
    if len(styles) != 13:
        warn("NAME", f"02 '스타일 궁합'이 13개가 아니다: {len(styles)}개")
    used_styles = {s for v in styled.values() for s in v["styles"]}
    if used_styles - style_set:
        warn("NAME", f"02 '아이템 스타일'에 궁합 표 밖 스타일: {sorted(used_styles - style_set)}")
    # T-82: 동점 우선은 스타일 13개가 아니라 표의 카드 묶음 이름으로 적는다.
    cards = set(data["02_style_groups"]["groups"])
    for pair in data["02_pairs"]["pairs"].values():
        unknown = set(pair["tie_priority_cards"]) - cards
        if unknown:
            warn("NAME", f"02 '상하의 조합' {pair['id']}의 동점 우선 카드가 목록에 없다: {sorted(unknown)}")
    for where, key in (("아우터 붙이기", "02_outer_fit"), ("신발", "02_shoes")):
        for name, entry in data[key]["entries"].items():
            unknown = set(entry["fit"]) - style_set
            if unknown:
                warn("NAME", f"02 '{where}' {name}에 궁합 표 밖 스타일: {sorted(unknown)}")

    return {
        "items_01": len(items),
        "items_02": len(styled),
        "colors": len(colors),
        "styles": len(styles),
    }


# ------------------------------------------------- 기온별 후보 재계산 대조

# 2순위 열에 들어가는 칸 (레그웨어 · 신발 · 소품 · 모자 · 이너 · 내의는 2순위를 안 적는다)
TIER2_SLOTS = ("아우터", "상의", "원피스", "하의")

# 1순위 후보가 될 수 있는 칸. 이너 · 모자 · 소품 · 내의는 제 열이 없다
# (이너는 '안에 받쳐 입기'로, 모자 · 소품은 규칙으로 붙인다 — 01에 모자 열이 아예 없다)
TIER1_SLOTS = ("아우터", "상의", "원피스", "하의", "레그웨어", "신발")


def _recompute(items: dict, params: dict, band: dict) -> dict[str, set[str]]:
    """'아이템 속성' + 설정 값으로 그 기온 구간의 1 · 2순위 후보를 다시 만든다.

    - 1순위: 아이템의 적정 기온 범위가 구간과 겹치면.
    - 2순위: 적정 기온을 양쪽으로 설정 값만큼 넓힌 범위가 구간과 겹치는데 1순위는 아닌 것.
      칸은 아우터 · 상의 · 원피스 · 하의만 (01 '기온별 후보'의 2순위 열이 그 네 칸만 적는다).
    """
    lo, hi = band["temp_min"], band["temp_max"]
    colder = params["tier2_colder"]
    hotter = params["tier2_hotter"]

    tier1, tier2 = set(), set()
    for v in items.values():
        # T-99: 선택 후에만 쓰는 신발은 기온별 일반 후보표의 대조 대상이 아니다.
        if v.get('post_shoe_only'):
            continue
        overlaps = v["temp_min"] <= hi and v["temp_max"] >= lo
        if overlaps:
            if v["slot"] in TIER1_SLOTS:
                tier1.add(v["name"])
        elif (v["slot"] in TIER2_SLOTS
                and v["temp_min"] - colder <= hi and v["temp_max"] + hotter >= lo):
            tier2.add(v["name"])
    return {"tier1": tier1, "tier2": tier2}


def _check_temp_bands(data: dict, warn) -> dict:
    """재계산한 후보가 시트에 다 들어 있나.

    '어느 열에 적혀 있나'는 따지지 않는다. 시트는 겹쳐 입기 아이템을 제 칸 열과
    '안에 받쳐 입기' · '위에 겹쳐 입기' 열에 섞어 두고, 이너는 기온과 상관없이
    '안에' 열에 늘 적어 둔다 (01 '아이템 속성' 메모). 엔진은 '겹쳐 입기' 열을 보고
    직접 정하므로, 여기서는 **엔진이 후보로 삼을 아이템이 시트에서 빠졌는지**만 본다.
    시트에만 있는 아이템(이너 등)은 정상이라 경고하지 않는다.
    """
    items = data["01_items"]["items"]
    params = {k: v["value"] for k, v in data["01_params"]["params"].items()}

    diffs = []
    for band in data["01_temp_bands"]["bands"]:
        exp = _recompute(items, params, band)
        listed = band["_listed"]
        in_sheet_tier1 = set().union(*(set(listed.get(k, []))
                                       for k in ("outer", "top", "dress", "bottom",
                                                 "legwear", "shoes", "inner", "over")))
        in_sheet_tier2 = set(listed.get("tier2", []))
        for name in sorted(exp["tier1"] - in_sheet_tier1):
            diffs.append(f"{band['label']} 1순위: 시트에 없음 — {name}")
        for name in sorted(exp["tier2"] - in_sheet_tier2 - in_sheet_tier1):
            diffs.append(f"{band['label']} 2순위: 시트에 없음 — {name}")

    for line in diffs:
        warn("B3", f"01 '기온별 후보' 재계산 대조: {line}")

    return {"bands": len(data["01_temp_bands"]["bands"]), "diffs": len(diffs)}


# ------------------------------------- 03 색 짝 검증 (매트릭스 또는 예외 조합표)

VALID_PAIR_GRADES = ("추천", "도전", "보류", "금지")


def _check_color_matrix(data: dict, warn) -> dict:
    """03 색 짝 검증: 구형은 '최종 조합표' 14×14 대조, 신형은 N*(N-1)//2 및 '예외 조합표' 검증."""
    from . import c03

    pairs = data["03_color_pairs"]["pairs"]
    by_pair = data["03_color_pairs"]["by_pair"]
    n_colors = len(data["03_colors"]["colors"])
    wb = sheet.load(c03.SRC)

    if "예외 조합표" in wb.sheetnames or "최종 조합표" not in wb.sheetnames:
        bad = 0
        expected_count = n_colors * (n_colors - 1) // 2
        if len(pairs) != expected_count:
            warn("COLOR", f"03 색 짝 수가 N*(N-1)//2와 다르다: {len(pairs)} ≠ {expected_count}")
            bad += 1
        seen_exc: set[frozenset[str]] = set()
        for exc in data["03_color_pairs"].get("_exceptions", []):
            a, b, grade = exc["color_a"], exc["color_b"], exc["grade"]
            if a == b:
                warn("COLOR", f"03 '예외 조합표'에 같은 색 쌍이 있다: {a}")
                bad += 1
                continue
            key = frozenset({a, b})
            if key in seen_exc:
                warn("COLOR", f"03 '예외 조합표'에 중복 쌍이 있다: {a}–{b}")
                bad += 1
            seen_exc.add(key)
            if grade not in VALID_PAIR_GRADES:
                warn("COLOR", f"03 '예외 조합표' {a}–{b} 판정이 올바르지 않다: {grade!r}")
                bad += 1
            actual = by_pair.get(f"{a}|{b}")
            if actual != grade:
                warn("COLOR", f"03 '예외 조합표' {a}–{b}가 반영되지 않았다: {actual!r} ≠ {grade!r}")
                bad += 1
        by_context = data["03_color_pairs"].get("by_context")
        if by_context is not None:
            expected_ctxs = {f"{sex}|{season}" for sex in ("남성", "여성")
                             for season in ("봄·가을", "여름", "겨울")}
            if set(by_context) != expected_ctxs:
                warn("COLOR", f"03 'by_context' 키가 6개 문맥과 다르다: {sorted(set(by_context) ^ expected_ctxs)}")
                bad += 1
            for ctx_key, ctx_map in sorted(by_context.items()):
                if len(ctx_map) != expected_count * 2:
                    warn("COLOR", f"03 'by_context[{ctx_key}]' 쌍 수가 {expected_count * 2}와 다르다: {len(ctx_map)}")
                    bad += 1
        return {"pairs": len(pairs), "mismatches": bad}

    table = sheet.rows(wb, "최종 조합표")
    head, idx = sheet.find_header(table, "흰색")
    cols = [c for c, _ in sorted(idx.items(), key=lambda kv: kv[1])]

    matrix = {}
    for row in table[head + 1:]:
        a = sheet.text(row[0])
        if a not in idx:
            break
        for c in cols:
            v = sheet.pick(row, idx, c)
            if v and v != "—":
                matrix[(a, c)] = v.replace("*", "").strip()

    bad = 0
    for p in pairs:
        a, b, grade = p["color_a"], p["color_b"], p["grade"]
        seen = matrix.get((a, b)) or matrix.get((b, a))
        if seen != grade:
            warn("COLOR", f"03 {a}–{b}: '최종 판정' {grade!r} ≠ '최종 조합표' {seen!r}")
            bad += 1

    return {"pairs": len(pairs), "mismatches": bad}

def _check_shoe_refinements(data: dict) -> None:
    """T-99: 세분화 전용 신발의 원형·묶음·선택표 참조와 카드 태그를 확인한다."""
    items = {i['name']: i for i in data['01_items']['items'].values()}
    styled = data['02_item_styles']['items']
    shoes = data['02_shoes']['entries']
    group_of = data['02_style_groups']['group_of']
    for item in items.values():
        if not item.get('post_shoe_only'):
            continue
        parent = items.get(item.get('shoe_parent'))
        if (item['slot'] != '신발' or not parent or parent['slot'] != '신발'
                or parent.get('post_shoe_only') or item.get('bundle') != parent['name']):
            raise ValueError(f"신발 세분화 원형·묶음 참조 오류: {item['name']}")
        if item['name'] not in shoes:
            raise ValueError(f"신발 세분화 궁합 행 누락: {item['name']}")
    seen = set()
    for row in data.get('02_shoe_refinements', {}).get('rows', []):
        target = items.get(row['target'])
        if row['id'] in seen or not target or not target.get('post_shoe_only'):
            raise ValueError('신발 세분화 선택표 ID 중복·대상 참조 오류')
        seen.add(row['id'])
        if target.get('shoe_parent') != row['parent']:
            raise ValueError('신발 세분화 선택표의 원형이 아이템과 다르다')
        cards = {group_of[s] for s in styled[target['id']]['styles']}
        if row['card'] not in cards:
            raise ValueError('신발 세분화 선택표의 카드 태그가 없다')


def _check_shoe_choices(data: dict) -> None:
    """T-108: 최종 후보/선호의 신발·카드·조건 묶음 참조와 중복을 검사한다."""
    items = {i['name']: i for i in data['01_items']['items'].values()}
    styled = data['02_item_styles']['items']
    groups = data['02_style_groups']['group_of']
    known = set(items) | {i['bundle'] for i in items.values() if i.get('bundle')}
    rows = data.get('02_shoe_choices', {})
    seen, choices = set(), set()
    for row in rows.get('candidates', []) + rows.get('preferences', []):
        target = items.get(row['target'])
        if row['id'] in seen or not target or target['slot'] != '신발':
            raise ValueError('신발 세부 선택 ID 중복·신발 참조 오류')
        seen.add(row['id'])
        cards = {groups[s] for s in styled[target['id']]['styles']}
        if row['card'] not in cards or row['target'] not in data['02_shoes']['entries']:
            raise ValueError('신발 세부 선택 카드 태그·궁합 오류')
    for row in rows.get('candidates', []):
        parent = items.get(row['parent'])
        key = (row['parent'], row['card'], row['target'])
        if (not parent or parent['slot'] != '신발' or parent.get('post_shoe_only')
                or (row['target'] != row['parent'] and not items[row['target']].get('post_shoe_only'))
                or key in choices):
            raise ValueError('신발 세부 선택 기준 신발·전용 후보·중복 오류')
        choices.add(key)
    for row in rows.get('preferences', []):
        if (row['parent'] or not row['items'] or set(row['items']) - known
                or not any(card == row['card'] and target == row['target']
                           for _, card, target in choices)):
            raise ValueError('신발 세부 선호 조건·후보 연결 오류')


def _check_hood_types(data: dict) -> None:
    """T-98: 후드 속성의 오기를 잡고 이전 자료의 빈 속성은 허용한다."""
    from engine import config

    for item in data['01_items']['items'].values():
        if item.get('hood_type') not in (None, '', config.HOOD_FIXED, config.HOOD_VARIABLE):
            raise ValueError(f"01 후드 형태를 해석할 수 없다: {item['name']}")
        if item.get('hood_type') and item['slot'] not in ('상의', '아우터'):
            raise ValueError(f"01 후드 형태는 상의·아우터만 지정한다: {item['name']}")


def _check_base_tees(data: dict) -> None:
    """T-97: 기본 속티 참조·조건·색의 오기를 변환할 때 잡는다."""
    from engine import config
    items = data['01_items']['items']
    colors = data['05_item_colors']['items']
    by_name = {i['name']: i for i in items.values()}
    # T-125: 속티의 주력 색은 05에 있다 (아이템 ID로 연결)
    main_by_name = {i['name']: colors.get(i['id'], {}).get('main_colors', [])
                    for i in items.values()}
    for item in items.values():
        name = item.get('base_tee')
        if not name:
            if item.get('base_tee_when') or item.get('base_tee_color'):
                raise ValueError('기본 속티 조건·색에 아이템 참조가 없다')
            continue
        if name not in by_name or by_name[name]['slot'] != '상의':
            raise ValueError('기본 속티가 01 상의 아이템을 참조하지 않는다')
        if item.get('base_tee_when') not in (config.BASE_TEE_ALWAYS, config.BASE_TEE_LAYERED,
                                             config.BASE_TEE_SINGLE):
            raise ValueError('기본 속티 적용 조건을 해석할 수 없다')
        if not item.get('base_tee_color') or item['base_tee_color'] not in main_by_name[name]:
            raise ValueError('기본 속티 색이 속티의 주력 색에 없다')
