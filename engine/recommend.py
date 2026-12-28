"""0~7단계를 잇는 입구. 입력(날씨 + 사용자) → 코디 카드 묶음.

순수 함수다 — 네트워크 · 랜덤 · 현재 시각을 쓰지 않아 같은 입력이면 늘 같은 결과가 나온다.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from . import candidates, color, outfit, rank, warmth, weather
from .load import Tables, load


@dataclass(frozen=True)
class Request:
    """엔진 입력 한 번."""

    temp_min: float
    temp_max: float
    sex: str                        # 남성 · 여성
    styles: tuple[str, ...] = ()    # 먼저 보고 싶은 스타일
    wet: bool = False


def recommend(request: Request, tables: Tables | None = None) -> dict:
    """추천 한 번. 카드마다 아이템 · 색 · 이유 · 정렬 값을 담는다."""
    tables = tables or load()
    unknown = [s for s in request.styles if s not in tables.styles]
    if unknown:
        raise ValueError(f"스타일 표에 없는 스타일: {', '.join(unknown)}")

    day = weather.read(tables, temp_min=request.temp_min,                   # 0단계
                       temp_max=request.temp_max, wet=request.wet)
    cands, dropped = candidates.collect(tables, day, sex=request.sex)       # 1단계
    rows = []
    for shape in outfit.build(tables, day, cands):                          # 2~4단계
        colored = color.apply(tables, shape)                                # 5단계
        final, result = warmth.adjust(tables, day, colored)                 # 6단계
        if warmth.wearable(tables, result):
            rows.append((final, result))
    cards = rank.pick(tables, rows, request.styles)                         # 7단계

    return {
        "request": asdict(request),
        "band": day.band,
        "cards": [{
            "style": card["style"],
            "items": [{"slot": p.item.slot, "name": p.item.name, "color": c, "cool": p.cool}
                      for p, c in zip(card["outfit"].pieces, card["outfit"].colors)],
            "warmth": card["warmth"].outdoor,
            "reasons": list(card["outfit"].reasons),
            "rank": card["rank"],
        } for card in cards],
        "dropped": dropped,
    }
