"""엔진 결과 → look_template.html이 받는 모양 (scen · outs · items).

템플릿이 쓰는 키 이름을 그대로 맞춘다 (검수 시트 열 이름과 같다).
"""

from __future__ import annotations

from engine import config
from engine.load import Tables

# 엔진 칸 코드 → 엑셀 · 템플릿의 칸 이름
SLOT_LABEL = {code: label for label, code in config.SLOT_CODE.items()}


def scen_row(no: int, request, weather: dict, tables: Tables) -> dict:
    """상황 한 줄 (템플릿 위쪽 조건 표에 들어가는 값)."""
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
    """코디 3개를 템플릿 카드가 읽는 줄로 (따뜻함 · 안내 · 추천 이유)."""
    rows = []
    for outfit in result["outfits"]:
        warmth = outfit["warmth"]
        rows.append({
            "번호": no,
            "순위": outfit["rank"],          # 자리 번호 (템플릿이 이 이름으로 정렬한다)
            "스타일": outfit.get("style") or "",   # T-59: 자리가 맡은 스타일
            "조합 ID": outfit["pair_id"],
            "따뜻함 (야외)": warmth["outdoor"],
            "따뜻함 (실내)": warmth["indoor"],
            "합계 clo": warmth["outdoor_clo"],
            "목표 clo": f"{warmth['target'][0]:.2f} ~ {warmth['target'][1]:.2f}",
            "안내 메시지": " / ".join(outfit["message_texts"]),
            "추천 이유": "\n".join(outfit["reasons"]),
        })
    return rows


def item_rows(no: int, result: dict, tables: Tables | None = None) -> list[dict]:
    """조각마다 한 줄 (그림 · 아이템 목록 · 무신사 링크에 쓰인다).

    `layer`는 겹쳐 입는 자리 표시다 — outer2 = 속 아우터, over = 덧입기.
    템플릿이 속 아우터를 먼저 그리고 겉 아우터를 위에 겹친다.
    tables가 있으면 신발의 원본 형태를 form으로 함께 넘긴다(T-101).
    """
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
            if tables is not None and item['slot'] == 'shoes':
                # T-101: 그림은 표의 형태로 구분하고 추천 결과/메모 식별자는 바꾸지 않는다.
                source = tables.items.get(item['item'])
                if source is not None and source.shoe_form:
                    row['form'] = source.shoe_form
            rows.append(row)
    return rows


def hex_map(tables: Tables) -> dict[str, str]:
    """tables.colors에서 색 이름 → 원단 톤 HEX 맵을 뽑는다 (T-112 뷰어 동적 주입용)."""
    return {
        name: info["hex"]
        for name, info in tables.colors.items()
        if isinstance(info.get("hex"), str) and info["hex"]
    }


def to_page_data(entries: list[tuple[int, object, dict]], tables: Tables) -> dict:
    """[(상황 번호, Request, recommend 결과)] → {'scen', 'outs', 'items', 'hex'}"""
    data: dict[str, object] = {
        "scen": [],
        "outs": [],
        "items": [],
        "hex": hex_map(tables),
    }
    for no, request, result in entries:
        data["scen"].append(scen_row(no, request, result["weather"], tables))
        data["outs"].extend(out_rows(no, result))
        data["items"].extend(item_rows(no, result, tables))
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


def option_name(outfit: dict) -> str:
    """검수 화면·메모에서 대표와 다른 조합을 구분하는 이름 (T-87)."""
    index = outfit.get("alternative_index", 0)
    return f"다른 조합 {index}" if index else "대표 코디"


def note_key(outfit: dict) -> str:
    """다른 조합으로 바꿀 때 메모가 옮겨 붙지 않게 코디 전체를 식별한다 (T-87)."""
    import hashlib
    import json

    identity = (outfit["rank"], outfit.get("alternative_index", 0),
                outfit["pair_id"], outfit["items"])
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False,
                                     sort_keys=True).encode("utf-8")).hexdigest()


def select_outfits(result: dict, choices: dict[int, int]) -> dict:
    """카드별 0=대표/1부터=대안을 선택한 표시용 복사본. 추천 원본은 바꾸지 않는다 (T-87)."""
    groups = {g["rank"]: g["outfits"] for g in result.get("alternatives", ())}
    shown = []
    for main in result["outfits"]:
        options = [main] + groups.get(main["rank"], [])
        choice = choices.get(main["rank"], 0)
        if type(choice) is not int or not 0 <= choice < len(options):
            raise ValueError("해당 카드에 없는 조합 번호다")
        shown.append(options[choice])
    return dict(result, outfits=shown)


def outfit_options(result: dict, rank: int) -> list[dict]:
    """한 카드의 대표·대안을 원래 자리 번호와 메모 식별자를 유지해 돌려준다."""
    main = next((o for o in result['outfits'] if o['rank'] == rank), None)
    if main is None:
        raise ValueError('해당 카드가 없다')
    alternatives = next((g['outfits'] for g in result.get('alternatives', ())
                         if g['rank'] == rank), [])
    return [main] + list(alternatives)


def comparison_result(result: dict, rank: int) -> dict:
    """한 카드의 코디를 나란히 그리는 표시용 사본. 저장에는 원래 코디를 쓴다."""
    options = outfit_options(result, rank)
    displayed = [dict(o, rank=index,
                      style=f"{o.get('style') or str(rank) + '순위'} · "
                            + ('대표' if not o.get('alternative_index')
                               else f"대안 {o['alternative_index']}"))
                 for index, o in enumerate(options, 1)]
    return dict(result, outfits=displayed)
