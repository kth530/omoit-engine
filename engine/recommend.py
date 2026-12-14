"""0~7단계를 잇는 함수. 입력(날씨 + 사용자) → 자리 3개 (스타일 하나씩).

같은 입력이면 항상 같은 결과다 (AGENTS 7번) — 네트워크 · 랜덤 · 현재 시각을 쓰지 않는다.
결과에는 추천 이유와 rank_key를 함께 담아, 왜 그 순서인지 검수에서 바로 볼 수 있게 한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import candidates, color as color_mod, config, outfit as outfit_mod, rank, warmth as warmth_mod, weather as weather_mod
from .load import Tables, load


@dataclass(frozen=True)
class Request:
    """엔진 입력 한 번 — 날씨와 사용자 정보 (engine-design 2장).

    피부 밝기는 필수, 퍼스널컬러는 모르면 '모름'이다 (D-05 · P1 · P2).
    스타일은 **자리에 앉힐 스타일**이다 (T-59) — 비워 두면 엔진이 그날 후보가 많고
    서로 먼 스타일 3개를 고른다. 필터가 아니라 정렬 가점이라 그 스타일 옷이 적은
    날에도 코디는 나온다 (T-02).
    모자 · 목도리는 사용자가 끌 수 있다 (T-59 · 12/08 회의).
    """

    temp_min: float
    temp_max: float
    sex: str                      # 남성 · 여성
    skin: str                     # 밝은 피부 · 중간 피부 · 어두운 피부
    personal_color: str = "모름"   # 봄웜 · 여름쿨 · 가을웜 · 겨울쿨 · 모름
    styles: tuple[str, ...] = ()  # 자리에 앉힐 스타일 (가점, T-02 · T-59)
    wet: bool = False
    wear_hat: bool = config.WEAR_HAT_DEFAULT      # T-59: 모자를 쓸까
    wear_scarf: bool = config.WEAR_SCARF_DEFAULT  # T-59: 목도리를 할까

    def snapshot(self) -> dict:
        """로그 · 검수에 그대로 담을 수 있는 입력 스냅샷 (PRODUCT 6장 '로그 설계')."""
        return {
            "temp_min": self.temp_min,
            "temp_max": self.temp_max,
            "precip": "wet" if self.wet else "none",
            "sex": self.sex,
            "skin": self.skin,
            "personal_color": self.personal_color,
            "styles": list(self.styles),
            "wear_hat": self.wear_hat,
            "wear_scarf": self.wear_scarf,
        }


def recommend(request: Request, tables: Tables | None = None) -> dict:
    """추천 1회 = 자리 3개 묶음 (engine-design 2장의 출력 모양).

    자리마다 스타일 하나를 맡는다 (T-59). 사용자가 고른 스타일이 앞자리에 앉고,
    남은 자리는 그날 후보가 많고 서로 먼 스타일로 채운다.
    """
    tables = tables or load()
    weather = weather_mod.read(
        tables, temp_min=request.temp_min, temp_max=request.temp_max, wet=request.wet)
    # 한파면 M9(롱패딩 안내)가 여기 들어 있다 — 롱패딩을 코디 후보에서 뺐기 때문 (T-27)
    base_messages = weather_mod.messages(tables, weather)

    cands = candidates.collect_with_legwear(tables, weather, sex=request.sex)
    shapes = outfit_mod.build(tables, weather, cands, sex=request.sex,
                              wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)

    # T-59: 자리에 앉힐 스타일. 끄면 예전처럼 한 줄 정렬의 1 · 2 · 3위가 된다
    slot_styles = (rank.choose_slot_styles(tables, cands, sex=request.sex,
                                           picked=request.styles, weather=weather)
                   if config.STYLE_SLOTS else ())

    palettes = color_mod.slot_palettes(tables)
    scored: list[rank.Scored] = []
    for shape in shapes:
        for colored in color_mod.apply(
                tables, shape, skin=request.skin,
                personal_color=request.personal_color, palettes=palettes,
                limit=config.MAX_COLORINGS_PER_SHAPE):
            # 포인트 색 변형(T-38)은 기본 코디를 밀어내지 않게 따로 더한다 (T-35)
            for variant in [colored] + color_mod.point_variants(
                    tables, colored, skin=request.skin,
                    personal_color=request.personal_color):
                fixed, warmth = warmth_mod.adjust(tables, weather, variant)
                # T-28: 따뜻함은 정렬 기준이 아니라 거르는 조건이다
                if not warmth_mod.wearable(warmth, weather):
                    continue
                scored.append(rank.score(
                    tables, fixed, warmth, wet=request.wet,
                    pref_styles=request.styles, outer_need=weather.outer_need,
                    sex=request.sex, day_high=weather.temp_max))

    # T-63: 쓸 아우터 · 신발이 적은 스타일 카드가 먼저 고른다 (화면 순서는 그대로)
    order = (rank.claim_order(tables, cands, slot_styles) if slot_styles else None)
    chosen = rank.pick(scored, weather, slot_styles=slot_styles or None,
                       claim_order=order)
    return {
        "algo_version": config.ALGO_VERSION,
        "input": request.snapshot(),
        "weather": {
            "band": weather.band_label,
            "target_clo": [weather.target_clo_min, weather.target_clo_max],
            "indoor_clo_max": weather.indoor_clo_max,
            "outer_need": weather.outer_need,
        },
        "slot_styles": list(slot_styles),
        "messages": base_messages,
        "message_texts": [tables.messages[code]["text"] for code in base_messages
                          if code in tables.messages],
        "outfits": [_as_dict(tables, s, index, base_messages)
                    for index, s in enumerate(chosen, start=1)],
    }


def _as_dict(tables: Tables, scored: rank.Scored, index: int, base_messages) -> dict:
    """코디 하나를 출력 모양(JSON으로 바로 쓰는 dict)으로 (engine-design 2장).

    추천 이유와 정렬 값(rank_key)을 함께 담는다 — 검수에서 "왜 이게 1순위인지"를
    그대로 볼 수 있어야 한다 (AGENTS 8번).
    """
    outfit = scored.outfit
    items = []
    for piece, chosen in outfit.colored_pieces():
        entry = {
            "slot": piece.slot,
            "item": piece.item.name,
            "display": piece.item.display_name,
            "color": chosen,
            "search": piece.item.search_text(chosen, cool=piece.cool) if chosen else None,
            "clo": piece.clo,
            "tier": piece.tier,
        }
        if piece.optional:
            entry["optional"] = True
        if piece.role:
            entry["role"] = piece.role
        items.append(entry)

    messages = list(dict.fromkeys(list(base_messages) + list(scored.warmth.messages)))
    return {
        "rank": index,
        # T-59: 이 자리가 맡은 스타일 ('1 · 2 · 3순위' 대신 화면에 쓰는 이름)
        "style": scored.slot_style,
        "style_hits": scored.style_hits,
        "pair_id": outfit.pair_id,
        "items": items,
        "warmth": {
            "outdoor": scored.warmth.outdoor,
            "indoor": scored.warmth.indoor,
            "outdoor_clo": scored.warmth.outdoor_clo,
            "indoor_clo": scored.warmth.indoor_clo,
            "target": list(scored.warmth.target),
            "indoor_max": scored.warmth.indoor_max,
        },
        "messages": messages,
        "message_texts": [tables.messages[code]["text"] for code in messages
                          if code in tables.messages],
        "reasons": list(scored.reasons),
        "rank_key": scored.key,
    }
