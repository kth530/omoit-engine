"""표끼리 이름 검사 · 기온별 후보 재계산 대조.

data/AGENTS.md 요구: 아이템 이름(01 ↔ 02) · 색 14개(01 · 02 · 03 · 04) · 스타일 13개(02).

재계산 대조는 회귀 감시다. 01 '기온별 후보'는 수식 결과 시트인데
23~27℃ 아우터 후보에서 볼레로(17~27℃)가 빠져 있다. 엔진은 '아이템 속성'에서
다시 계산하므로 영향이 없고, 여기서 차이를 경고로 드러내 엑셀을 고칠 거리를 남긴다.
"""

from __future__ import annotations

from . import sheet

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
    summary["temp_bands"] = _check_temp_bands(data, warn)
    summary["color_matrix"] = _check_color_matrix(data, warn)
    return summary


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
    for where, used_names in used.items():
        unknown = sorted(used_names - names)
        if unknown:
            warn("NAME", f"02 '{where}'의 이름이 01 '아이템 속성'에 없다: {unknown}")

    # 색 14개
    colors = [c["name"] for c in data["03_colors"]["colors"]]
    color_set = set(colors)
    if len(colors) != 14:
        warn("NAME", f"03 '색 목록'이 14색이 아니다: {len(colors)}개")

    in_01 = set()
    for v in items.values():
        in_01.update(v["main_colors"])
        in_01.update(v["sub_colors"])
    if in_01 - color_set:
        warn("NAME", f"01 주력 · 보조 색에 14색 밖 이름: {sorted(in_01 - color_set)}")

    pair_colors = {c for p in data["03_color_pairs"]["pairs"]
                   for c in (p["color_a"], p["color_b"])}
    if pair_colors != color_set:
        warn("NAME", f"03 '최종 판정' 색이 '색 목록'과 다르다: {sorted(pair_colors ^ color_set)}")

    for key, name in (("04_season", "퍼스널컬러 4계절"), ("04_skin", "피부 밝기 3단계")):
        grid_colors = set(data[key]["grid"])
        if grid_colors != color_set:
            warn("NAME", f"04 '{name}' 색이 14색과 다르다: {sorted(grid_colors ^ color_set)}")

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


# ------------------------------------- 03 최종 조합표 ↔ 최종 판정 대조

def _check_color_matrix(data: dict, warn) -> dict:
    """보기용 14×14 표와 91쌍 목록이 같은지. (조합표는 변환하지 않는다)"""
    from . import c03

    wb = sheet.load(c03.SRC)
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
    for p in data["03_color_pairs"]["pairs"]:
        a, b, grade = p["color_a"], p["color_b"], p["grade"]
        seen = matrix.get((a, b)) or matrix.get((b, a))
        if seen != grade:
            warn("COLOR", f"03 {a}–{b}: '최종 판정' {grade!r} ≠ '최종 조합표' {seen!r}")
            bad += 1

    return {"pairs": len(data["03_color_pairs"]["pairs"]), "mismatches": bad}
