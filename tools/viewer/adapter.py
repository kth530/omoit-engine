"""엔진 결과 → look_template.html이 받는 모양 (scen · outs · items).

템플릿이 쓰는 키 이름을 그대로 맞춘다 (검수 시트 열 이름과 같다).
"""

from __future__ import annotations

from engine import config
from engine.load import Tables

# 엔진 칸 코드 → 엑셀 · 템플릿의 칸 이름
SLOT_LABEL = {code: label for label, code in config.SLOT_CODE.items()}


def scen_row(no: int, request, weather: dict, tables: Tables) -> dict:
    band = tables.band_for(request.temp_min)
    return {
        "번호": no,
        "아침 최저℃": request.temp_min,
        "낮 최고℃": request.temp_max,
        "일교차": request.temp_max - request.temp_min,
        "기온 구간": weather["band"],
        "비 · 눈": "예" if request.wet else "아니오",
        "성별": request.sex,
        "피부 밝기": request.skin,
        "퍼스널컬러": request.personal_color,
        "선호 스타일": " · ".join(request.styles) or "없음",
        "목표 따뜻함": f"{band['target_clo_min']:.2f} ~ {band['target_clo_max']:.2f}",
        "아우터": weather["outer_need"],
    }


def out_rows(no: int, result: dict) -> list[dict]:
    rows = []
    for outfit in result["outfits"]:
        warmth = outfit["warmth"]
        rows.append({
            "번호": no,
            "순위": outfit["rank"],
            "조합 ID": outfit["pair_id"],
            "따뜻함 (야외)": warmth["outdoor"],
            "따뜻함 (실내)": warmth["indoor"],
            "합계 clo": warmth["outdoor_clo"],
            "목표 clo": f"{warmth['target'][0]:.2f} ~ {warmth['target'][1]:.2f}",
            "안내 메시지": " / ".join(outfit["message_texts"]),
            "추천 이유": "\n".join(outfit["reasons"]),
        })
    return rows


def item_rows(no: int, result: dict) -> list[dict]:
    rows = []
    for outfit in result["outfits"]:
        for item in outfit["items"]:
            row = {
                "n": no,
                "rank": outfit["rank"],
                "slot": SLOT_LABEL.get(item["slot"], item["slot"]),
                "item": item["display"],
                "color": item["color"],
                "q": item["search"],
            }
            if item.get("optional"):
                row["opt"] = True
            if item.get("role"):
                row["layer"] = item["role"]     # outer2 = 속 아우터 · over = 덧입기
            rows.append(row)
    return rows


def to_page_data(entries: list[tuple[int, object, dict]], tables: Tables) -> dict:
    """[(상황 번호, Request, recommend 결과)] → {'scen', 'outs', 'items'}"""
    data: dict[str, list] = {"scen": [], "outs": [], "items": []}
    for no, request, result in entries:
        data["scen"].append(scen_row(no, request, result["weather"], tables))
        data["outs"].extend(out_rows(no, result))
        data["items"].extend(item_rows(no, result))
    return data


def summary(result_outfit: dict) -> str:
    """notes.csv에 넣을 '아이템 · 색' 한 줄 요약."""
    parts = []
    for item in result_outfit["items"]:
        text = f"{item['color']} {item['display']}"
        if item.get("optional"):
            text += "(선택)"
        parts.append(text)
    return " + ".join(parts)
