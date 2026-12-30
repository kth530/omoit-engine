"""7단계 — 정렬하고 고르기.

기준을 하나로 더하지 않고 순서대로 비교한다. 그래야 왜 그 순서인지 되짚을 수 있다.
기준의 순서는 설정 파일의 `rank_order`에서 읽는다 (저장소의 순서는 샘플이다).
"""

from __future__ import annotations

from .load import Tables
from .outfit import Outfit
from .warmth import Warmth


def style_hits(outfit: Outfit, style: str) -> int:
    """그 스타일이 붙은 조각 수."""
    return sum(style in p.item.styles for p in outfit.pieces)


def key_parts(tables: Tables, outfit: Outfit, warmth: Warmth, style: str) -> dict[str, float]:
    """기준별 값. 모두 작을수록 앞이다."""
    return {
        "pair_grade": tables.settings["pair_grades"].index(outfit.pair_grade),
        "style": -style_hits(outfit, style),
        "tier2": sum(p.tier == 2 for p in outfit.pieces),
        "color": -outfit.color_score,
        "warmth": warmth.distance,
    }


def rank_key(tables: Tables, outfit: Outfit, warmth: Warmth, style: str) -> tuple:
    """정렬 키. 끝에 이름을 붙여 동점에서도 결과가 늘 같게 한다."""
    parts = key_parts(tables, outfit, warmth, style)
    return (*(parts[name] for name in tables.settings["rank_order"]), outfit.pair_id, outfit.names)


def choose_styles(tables: Tables, rows, preferred: tuple[str, ...]) -> list[str]:
    """카드에 앉힐 스타일. 고른 스타일이 먼저, 남는 자리는 후보가 많은 순서."""
    supply = {s: sum(style_hits(o, s) > 0 for o, _w in rows) for s in tables.styles}
    rest = sorted((s for s in tables.styles if s not in preferred),
                  key=lambda s: (-supply[s], tables.styles.index(s)))
    seats = [s for s in (*dict.fromkeys(preferred), *rest) if supply.get(s)]
    return seats[:tables.settings["card_count"]]


def _card(tables: Tables, style: str, row) -> dict:
    """고른 한 벌을 카드 모양으로."""
    outfit, warmth = row
    return {"style": style, "outfit": outfit, "warmth": warmth,
            "rank": key_parts(tables, outfit, warmth, style)}


def _ranked(tables: Tables, rows, style: str) -> list:
    """그 스타일이 붙은 벌만 정렬 순서대로."""
    return sorted((row for row in rows if style_hits(row[0], style)),
                  key=lambda row: rank_key(tables, *row, style))


def pick(tables: Tables, rows, preferred: tuple[str, ...] = ()) -> list[dict]:
    """대표 — 스타일마다 한 벌씩. 앞 카드와 상하의가 같은 벌은 건너뛴다."""
    cards, used = [], set()
    for style in choose_styles(tables, rows, preferred):
        best = next((row for row in _ranked(tables, rows, style) if row[0].pair_id not in used), None)
        if best is None:
            continue
        used.add(best[0].pair_id)
        cards.append(_card(tables, style, best))
    return cards


def pick_alternatives(tables: Tables, rows, cards: list[dict], limit: int) -> list[list[dict]]:
    """카드마다 대안 `limit`벌까지. 대표가 모두 정해진 뒤에 골라서 대표를 바꾸지 않는다.

    대표로 나온 상하의와, 같은 카드에 이미 넣은 상하의는 건너뛴다.
    """
    shown = {card["outfit"].pair_id for card in cards}
    groups = []
    for card in cards:
        group, used = [], set(shown)
        for row in _ranked(tables, rows, card["style"]):
            if len(group) >= limit:
                break
            if row[0].pair_id not in used:
                used.add(row[0].pair_id)
                group.append(_card(tables, card["style"], row))
        groups.append(group)
    return groups
