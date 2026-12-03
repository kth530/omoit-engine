"""0~7단계를 잇는 함수. 입력(날씨 + 사용자) → 코디 3개.

같은 입력이면 항상 같은 결과다 (AGENTS 7번) — 네트워크 · 랜덤 · 현재 시각을 쓰지 않는다.
결과에는 추천 이유와 rank_key를 함께 담아, 왜 그 순서인지 검수에서 바로 볼 수 있게 한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import candidates, color as color_mod, config, outfit as outfit_mod, rank, warmth as warmth_mod, weather as weather_mod
from .load import Tables, load


@dataclass(frozen=True)
class Request:
    temp_min: float
    temp_max: float
    sex: str                      # 남성 · 여성
    skin: str                     # 밝은 피부 · 중간 피부 · 어두운 피부
    personal_color: str = "모름"   # 봄웜 · 여름쿨 · 가을웜 · 겨울쿨 · 모름
    styles: tuple[str, ...] = ()  # 선호 스타일 (가점, T-02)
    wet: bool = False

    def snapshot(self) -> dict:
        return {
            "temp_min": self.temp_min,
            "temp_max": self.temp_max,
            "precip": "wet" if self.wet else "none",
            "sex": self.sex,
            "skin": self.skin,
            "personal_color": self.personal_color,
            "styles": list(self.styles),
        }


def recommend(request: Request, tables: Tables | None = None) -> dict:
    """추천 1회 = 코디 3개 묶음 (engine-design 2장의 출력 모양)."""
    tables = tables or load()
    weather = weather_mod.read(
        tables, temp_min=request.temp_min, temp_max=request.temp_max, wet=request.wet)
    base_messages = weather_mod.messages(tables, weather)
    extra_texts: list[str] = []
    if weather.temp_min <= config.COLD_WAVE_TEMP:
        # 롱패딩은 코디 후보에서 뺐으니 (T-27) 추위를 많이 타는 사람에게는 안내로 알린다
        extra_texts.append(config.COLD_WAVE_OUTER_MESSAGE["text"])

    cands = candidates.collect_with_legwear(tables, weather, sex=request.sex)
    shapes = outfit_mod.build(tables, weather, cands, sex=request.sex)

    palettes = color_mod.slot_palettes(tables)
    scored: list[rank.Scored] = []
    for shape in shapes:
        for colored in color_mod.apply(
                tables, shape, skin=request.skin,
                personal_color=request.personal_color, palettes=palettes,
                limit=config.MAX_COLORINGS_PER_SHAPE):
            fixed, warmth = warmth_mod.adjust(tables, weather, colored)
            # T-28: 따뜻함은 정렬 기준이 아니라 거르는 조건이다
            if not warmth_mod.wearable(warmth, weather):
                continue
            scored.append(rank.score(tables, fixed, warmth,
                                     wet=request.wet, pref_styles=request.styles))

    chosen = rank.pick(scored, weather)
    return {
        "algo_version": config.ALGO_VERSION,
        "input": request.snapshot(),
        "weather": {
            "band": weather.band_label,
            "target_clo": [weather.target_clo_min, weather.target_clo_max],
            "indoor_clo_max": weather.indoor_clo_max,
            "outer_need": weather.outer_need,
        },
        "messages": base_messages,
        "message_texts": [tables.messages[code]["text"] for code in base_messages
                          if code in tables.messages] + extra_texts,
        "outfits": [_as_dict(tables, s, index, base_messages, extra_texts)
                    for index, s in enumerate(chosen, start=1)],
    }


def _as_dict(tables: Tables, scored: rank.Scored, index: int, base_messages,
             extra_texts=()) -> dict:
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
                          if code in tables.messages] + list(extra_texts),
        "reasons": list(scored.reasons),
        "rank_key": scored.key,
    }
