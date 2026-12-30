"""2~4단계 — 한 벌 만들기. 상하의 → 아우터 → 신발 순서로 붙인다.

색은 아직 입히지 않는다. 형태를 먼저 줄이고 색은 5단계에서 입혀야 경우의 수가 터지지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import config
from .candidates import Candidate
from .load import Item, Tables
from .weather import Weather


@dataclass(frozen=True)
class Piece:
    """한 벌 안의 한 자리."""

    item: Item
    tier: int
    cool: bool = False      # 시원한 소재 버전으로 입는가

    @property
    def clo(self) -> float:
        """이 자리의 따뜻함."""
        return self.item.clo + (self.item.cool_delta or 0.0 if self.cool else 0.0)


@dataclass(frozen=True)
class Outfit:
    """한 벌. 색은 `pieces`와 같은 순서로 들고 다닌다."""

    pair_id: str
    pair_grade: str
    pieces: tuple[Piece, ...]
    colors: tuple[str, ...] = ()
    color_score: float = 0.0
    reasons: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        """아이템 이름 (칸 순서)."""
        return tuple(p.item.name for p in self.pieces)

    def piece(self, slot: str) -> Piece | None:
        """그 칸의 조각. 없으면 None."""
        return next((p for p in self.pieces if p.item.slot == slot), None)

    def clo(self, *, indoors: bool = False) -> float:
        """따뜻함 합계. 실내면 벗는 칸을 뺀다."""
        return round(sum(p.clo for p in self.pieces
                         if not (indoors and p.item.slot in config.OFF_INDOORS)), 4)

    def with_piece(self, index: int, piece: Piece, reason: str) -> "Outfit":
        """한 자리만 바꾼 새 한 벌. 색은 자리로 남는다."""
        pieces = list(self.pieces)
        pieces[index] = piece
        return replace(self, pieces=tuple(pieces), reasons=self.reasons + (reason,))


def _pair_reason(row: dict) -> str:
    """조합 줄이 들어온 이유. 물려받은 줄이면 어디서 왔는지도 적는다."""
    source = f" ({row['inherited_from']}에서 물려받음)" if "inherited_from" in row else ""
    return f"조합 {row['id']} · {row['grade']}{source}"


def build_pairs(tables: Tables, cands: dict[str, list[Candidate]]) -> list[Outfit]:
    """2단계 — 조합 표에 있는 상의 × 하의만 만든다."""
    by_name = {c.item.name: c for slot in ("top", "bottom") for c in cands[slot]}
    out = []
    for row in tables.pairs:
        top, bottom = by_name.get(row["top"]), by_name.get(row["bottom"])
        if top and bottom:
            out.append(Outfit(
                pair_id=row["id"], pair_grade=row["grade"],
                pieces=(Piece(top.item, top.tier), Piece(bottom.item, bottom.tier)),
                reasons=(_pair_reason(row), top.reason, bottom.reason)))
    return out


def choose_outers(tables: Tables, cands: list[Candidate], outfit: Outfit) -> list[tuple[Candidate, str]]:
    """이 상하의에 붙일 아우터와 그 이유.

    앞에서부터 설정한 수만큼 고르고, 상하의가 함께 가진 스타일인데 고른 아우터에 없으면
    그 스타일의 첫 아우터를 따로 남긴다. 여기서 빠지면 7단계에서 그 스타일 카드를 채울 수 없다.
    """
    fitting = [c for c in cands if not tables.excluded((c.item.name, *outfit.names))]
    limit = tables.settings["max_outers_per_pair"]
    kept = [(c, c.reason) for c in fitting[:limit]]
    shared = set.intersection(*(set(p.item.styles) for p in outfit.pieces))
    for style in tables.styles:
        if style not in shared or any(style in c.item.styles for c, _why in kept):
            continue
        extra = next((c for c in fitting[limit:] if style in c.item.styles), None)
        if extra:
            kept.append((extra, f"{extra.reason} · {style} 몫으로 남김"))
    return kept


def add_outers(tables: Tables, weather: Weather, cands: dict[str, list[Candidate]],
               outfits: list[Outfit]) -> list[Outfit]:
    """3단계 — 구간의 아우터 필요도에 따라 붙인다."""
    if weather.outer_need == "none":
        return outfits
    out = [] if weather.outer_need == "required" else list(outfits)
    for outfit in outfits:
        for cand, why in choose_outers(tables, cands["outer"], outfit):
            out.append(replace(outfit,
                               pieces=(Piece(cand.item, cand.tier), *outfit.pieces),
                               reasons=outfit.reasons + (why,)))
    return out


def add_shoes(tables: Tables, cands: dict[str, list[Candidate]],
              outfits: list[Outfit]) -> list[Outfit]:
    """4단계 — 신발을 붙인다. 상하의와 겹치는 스타일이 있는 것만."""
    out = []
    for outfit in outfits:
        base = {s for p in outfit.pieces if p.item.slot in ("top", "bottom")
                for s in p.item.styles}
        for cand in cands["shoes"]:
            if base & set(cand.item.styles) and not tables.excluded((cand.item.name, *outfit.names)):
                out.append(replace(outfit, pieces=(*outfit.pieces, Piece(cand.item, cand.tier)),
                                   reasons=outfit.reasons + (cand.reason,)))
    return out


def build(tables: Tables, weather: Weather,
          cands: dict[str, list[Candidate]]) -> list[Outfit]:
    """2~4단계를 이어 색을 입히기 전의 한 벌 목록을 만든다."""
    return add_shoes(tables, cands, add_outers(tables, weather, cands, build_pairs(tables, cands)))
