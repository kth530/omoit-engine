"""7단계 — 정렬하고 자리 3개 고르기.

자리마다 **스타일 하나**를 맡긴다 (T-59 · 12/08 회의). 자리의 스타일을 가점으로 넣어
다시 줄 세우고 맨 앞을 가져온다 — '1 · 2 · 3순위'가 아니라 '캐주얼 · 미니멀 · 걸리시'다.
스타일을 안 받았으면 choose_slot_styles()가 그날 후보가 많고 서로 먼 스타일을 고른다.

점수를 더하지 않고 **우선순위 순서대로 비교**한다 (engine-design 4장 · T-01).
앞 기준이 같을 때만 다음 기준을 본다. 작을수록 앞이다.

기준 순서는 config.RANK_KEYS에 있다. 바꾸면 이 파일의 score()와
docs/DECISIONS.md의 T-01을 같이 고친다. 따뜻함은 먼저 거르는 조건이고(T-28),
통과한 것끼리는 맨 뒤에서 한 번 더 본다 (T-30).

3개를 고를 때 지키는 것:
- T-04 같은 상하의 조합 ID는 한 번만
- T-17 색 묶음(아우터 · 상의 · 하의)이 서로 같으면 안 됨
- T-19 신발은 가능하면 서로 다르게 (못 채우면 겹쳐도 됨)
- T-26 아우터는 서로 다르게 (아우터가 없는 구간은 상의 기준)
- T-57 겉 상의도 서로 다르게 (못 채우면 겹쳐도 된다)
- T-52 아우터와 상의가 같은 색이면 뒤로 (세 칸이 다 같으면 더 뒤로)
- T-59 카드마다 스타일 하나 (그 스타일 가점으로 다시 줄 세운다)
- T-63 카드 스타일에 맞는 아우터 · 신발이 있으면 안 맞는 것은 그 카드에서 쓰지 않는다
- T-63 아우터가 '필수 · 권장'인 구간에서 아우터 없는 코디는 뒤로
- T-55 02 '아우터 × 상의 · 하의'가 '빼기'인 짝은 모든 순위에서 빼고, '기본'은 앞세운다
- T-33 '멋 레이어드'(따뜻함이 아니라 멋으로 입는 두 겹)는 1순위에 올리지 않음
- T-40 포인트 색이 든 코디는 첫 자리에 올리지 않음 (config.POINT_WHERE = "tail"일 때)
- T-48 상의 두 겹은 첫 자리에 '기본' 등급만 ('가능'은 둘째 · 셋째 자리에서)
세 벌을 못 채우면 제약을 풀어서라도 채운다 — 빈칸으로 내보내지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import color as color_mod
from . import config
from .load import Tables
from . import outfit as outfit_mod
from .outfit import Outfit
from .warmth import OK, Warmth, warmth_fit, warmth_rank
from .weather import Weather


@dataclass(frozen=True)
class Scored:
    """정렬 값까지 매긴 코디 하나 — 7단계가 줄 세우고 3개를 고르는 단위."""

    outfit: Outfit
    warmth: Warmth
    key: dict
    reasons: tuple[str, ...]
    # T-55: 02 '아우터 × 상의 · 하의' 등급 (없으면 None). 정렬 키가 아니라 pick이 보는 값이다
    outer_top: str | None = None
    # T-59: 이 코디가 맡은 카드의 스타일 (스타일 카드가 아니면 None)
    slot_style: str | None = None
    # T-66: 조각마다 속한 **카드 묶음**들 (pieces와 같은 순서). score()가 표에서 만든다
    piece_cards: tuple[frozenset, ...] = ()
    priority_cards: tuple[str, ...] = ()  # T-82: 02 '상하의 조합'의 동점 우선 카드

    def card_hits(self, card: str) -> int:
        """그 카드 묶음에 속한 조각 수 (T-66)."""
        return sum(1 for cards in self.piece_cards if card in cards)

    def with_style(self, style: str) -> "Scored":
        """자리 스타일을 넣어 **가점만 다시 매긴** 같은 코디 (T-59).

        코디 · 색 · 따뜻함은 그대로고 pref_style 값만 바뀐다 — 자리마다 전체를 다시
        만들지 않고 정렬 키만 갈아 끼우려는 것이다 (한 상황에 코디가 수천 개다).
        """
        hits = self.card_hits(style)
        key = dict(self.key, pref_style=-hits,
                   style_slot=self._slot_miss(style),
                   pair_priority=-int(style in self.priority_cards))
        reason = (f"이 자리는 '{style}' — 그 스타일이 {hits}칸에 붙음 (T-59)" if hits
                  else f"이 자리는 '{style}' — 그 스타일이 붙은 칸은 없음 (T-59)")
        reasons = tuple(r for r in self.reasons
                        if "(T-02)" not in r and "(T-82)" not in r) + (reason,)
        if style in self.priority_cards:
            reasons += (f"{style} 카드: 상하의 조합 {self.outfit.pair_id} 표의 동점 우선 (T-82)",)
        return replace(self, key=key, reasons=reasons, slot_style=style)

    def slot_fits(self, style: str, slot: str) -> bool:
        """그 칸이 이 카드 묶음에 붙어 있나 (T-63 · T-66 · T-75).

        **겉에 보이는 것만 본다** — 아우터는 속 아우터(`outer2`)를, 상의는 두 겹일 때
        안쪽(`top`)을 뺀다. 속까지 요구하면 겹쳐 입을 길이 막히고, 안쪽은 깃 · 소매만
        보인다 (T-65). 그 칸이 아예 없으면 True — 막을 이유가 없다.
        """
        # T-80: 원피스는 상의를 대신한다. 상의가 없다는 이유로 스타일 검사를 통과시키지 않는다.
        if slot == "top" and any(p.slot == "dress" for p in self.outfit.pieces):
            slot = "dress"
        pairs = [(cards, p) for cards, p in zip(self.piece_cards, self.outfit.pieces)
                 if p.slot == slot]
        if slot == "outer":
            pairs = [(c, p) for c, p in pairs if p.role != "outer2"]
        elif slot == "top" and any(p.role == "top2" for _c, p in pairs):
            pairs = [(c, p) for c, p in pairs if p.role == "top2"]
        return all(style in cards for cards, _p in pairs)

    def _slot_miss(self, style: str) -> int:
        """T-63: 카드 묶음이 **안 붙은** 아우터 · 신발 칸 수 (작을수록 앞)."""
        if not config.STYLE_SLOT_FIT:
            return 0
        return sum(1 for cards, p in zip(self.piece_cards, self.outfit.pieces)
                   if p.slot in config.STYLE_SLOT_FIT_SLOTS and style not in cards)

    @property
    def style_hits(self) -> int:
        """자리 스타일(또는 선호 스타일)이 붙은 칸 수 — 검수에서 보는 값."""
        return -self.key["pref_style"]

    @property
    def sort_key(self) -> tuple:
        """config.RANK_KEYS 순서대로 늘어놓은 비교 키 (작을수록 앞, T-01)."""
        return tuple(self.key[name] for name in config.RANK_KEYS)

    @property
    def outer_key(self) -> tuple:
        """T-26: 아우터 묶음. 아우터가 없는 구간은 상의(원피스) 기준."""
        outer = [p.item.name for p in self.outfit.pieces
                 if p.slot == "outer" and p.role != "outer2"]
        if outer:
            return ("outer", *sorted(outer))
        top = [p.item.name for p in self.outfit.pieces if p.slot in ("top", "dress")]
        return ("top", top[0]) if top else ("none",)

    @property
    def style_layered(self) -> bool:
        """T-33: 멋으로 입는 두 겹인가 (3단계가 값으로 표시해 둔다)."""
        return self.outfit.style_layered

    @property
    def point_color(self) -> str | None:
        """T-38: 소품 한 칸에 넣은 포인트 색 (5단계가 값으로 표시해 둔다)."""
        return self.outfit.point_color

    @property
    def outer_top_blocked(self) -> bool:
        """T-55: 02 '아우터 × 상의 · 하의'가 '빼기'로 적어 둔 짝인가."""
        return self.outer_top == "빼기"

    @property
    def top_layer_grade(self) -> str | None:
        """T-48: 상의 두 겹이면 그 줄의 등급 (아니면 None)."""
        return self.outfit.top_layer_grade

    @property
    def top_key(self) -> str | None:
        """T-57: 세 벌이 겹치지 않게 보는 '겉 상의' 이름 (원피스는 원피스, 없으면 None).

        상의가 두 겹이면 밖에 보이는 쪽이다 (색 묶음 T-43과 같은 기준).
        """
        tops = [p for p in self.outfit.pieces if p.slot in ("top", "dress")]
        if not tops:
            return None
        outer_top = [p for p in tops if p.role == "top2"]
        return (outer_top or tops)[-1].item.name

    @property
    def shoe(self) -> str | None:
        """신은 신발 이름 (T-19로 세 벌이 겹치지 않게 보는 값). 없으면 None."""
        for piece in self.outfit.pieces:
            if piece.slot == "shoes":
                return piece.item.name
        return None

    @property
    def color_signature(self) -> tuple:
        """색 묶음 (아우터 · 상의 · 하의). 세 벌이 같으면 안 된다 (T-17)."""
        return color_mod.signature(self.outfit, self.outfit.colors)


def _light_bottom(tables: Tables, outfit: Outfit) -> int:
    """T-09: 비 · 눈이면 밝은 색 하의는 순위를 낮춘다 (제외하지 않는다)."""
    for piece, chosen in outfit.colored_pieces():
        if piece.slot != "bottom" or chosen is None:
            continue
        if tables.colors.get(chosen, {}).get("lightness") == "밝음":
            return 1
    return 0


def _point_rank(tables: Tables, outfit: Outfit) -> int:
    """T-40: 포인트 색이 없으면 0, 기본색 포인트 -1, 강조색 포인트 -2 (작을수록 앞)."""
    if not outfit.point_color:
        return 0
    group = tables.colors.get(outfit.point_color, {}).get("group")
    return -2 if group == "강조색" else -1


def _basic_count(outfit: Outfit) -> int:
    """기본템 조각 수 (정렬 7기준). '있으면 좋다' 칸은 세지 않는다.

    후보를 자를 때는 신발 · 아우터를 빼고 세지만(T-18 · T-26), **최종 정렬에서는
    아우터도 그대로 센다** — 1순위는 기본템 위주로 무난하게 가고, 2 · 3순위에서
    다양성 규칙이 다른 아우터를 올린다.
    """
    return sum(1 for p in outfit.pieces if p.item.basic and not p.optional)


def _style_spread(outfit: Outfit) -> int:
    """D-18: 여러 스타일에 걸친 '무난한' 조각 수 (작을수록 앞).

    02 '아이템 스타일'의 태그 수를 그대로 쓴다 — 넓게 붙은 옷(가죽 스니커즈 7 · 셔츠 7 ·
    카디건 6)은 어느 카드에서나 1위로 올라와 카드마다 비슷한 룩이 됐다
    (2차 · 3차 검수 #124 · #125 · #136). '있으면 좋다' 칸(선택)은 세지 않는다.
    """
    if not config.STYLE_SPREAD_PENALTY:
        return 0
    return sum(1 for p in outfit.pieces
               if not p.optional and len(p.item.styles) > config.STYLE_SPREAD_WIDE)


def _piece_cards(tables: Tables, outfit: Outfit) -> tuple[frozenset, ...]:
    """조각마다 속한 카드 묶음 (T-66) — 02 '스타일 묶음'으로 13개를 7개로 바꾼다."""
    return tuple(frozenset(tables.cards_of_item(p.item)) for p in outfit.pieces)


def _pref_style_count(piece_cards, cards) -> int:
    """T-02: 고른 카드 묶음에 속한 조각 수 (필터가 아니라 가점)."""
    if not cards:
        return 0
    wanted = set(cards)
    return sum(1 for got in piece_cards if wanted & got)


def _men_shorts(tables: Tables, outfit: Outfit, sex: str | None,
                day_high: float | None) -> int:
    """T-77: 남성 자리에서 반바지가 든 코디인가 (1이면 뒤로).

    01 '묶음'이 '반바지류'인 하의를 본다. `MEN_LONG_BOTTOM_HEAT_OFF`가 있으면
    낮 최고가 그 값 이상인 날에는 벌점을 끈다 ((나) 안).
    """
    if not config.MEN_LONG_BOTTOM_FIRST or sex != "남성":
        return 0
    off = config.MEN_LONG_BOTTOM_HEAT_OFF
    if off is not None and day_high is not None and day_high >= off:
        return 0
    return int(any(p.item.bundle == "반바지류"
                   for p in outfit.pieces if p.slot == "bottom"))


def score(tables: Tables, outfit: Outfit, warmth: Warmth, *,
          wet: bool, pref_styles=(), outer_need: str | None = None,
          sex: str | None = None, day_high: float | None = None) -> Scored:
    """색까지 입힌 코디 + 따뜻함 판정 → 정렬 값과 이유를 붙인 Scored.

    outer_need는 01 '기온별 후보'의 아우터 필요도다 (T-63) — '필수 · 권장'이면
    아우터 없는 코디를 뒤로 보낸다. 안 주면 그 기준을 쓰지 않는다.

    점수를 더하지 않고 기준을 순서대로 비교한다 (T-01). 값은 모두 **작을수록 앞**이라
    '많을수록 좋은' 기준(퍼스널컬러 '추천' 수 · 기본템 수 · 선호 스타일)은 음수로 넣는다.
    """
    outer_top = outfit_mod.outer_top_grade(tables, outfit)
    piece_cards = _piece_cards(tables, outfit)
    key = {
        "pair_grade": 0 if outfit.pair_grade == "기본" else 1,
        # T-55: 02 '아우터 × 상의' · '아우터 × 하의' — '기본'이 앞 ('빼기'는 pick이 막는다)
        "outer_top": 0 if outer_top == "기본" else 1,
        # T-59(A-1b): 자리 스타일 가점은 등급 바로 뒤 (순서의 원본은 config.RANK_KEYS)
        "pref_style": -_pref_style_count(piece_cards, pref_styles),
        # T-63: 아우터가 '필수 · 권장'인 구간에서 아우터 없는 코디는 뒤로
        "no_outer": int(not outfit.has_outer
                        and outer_need in config.OUTER_NEED_WANTS_OUTER),
        # T-77: 남성 자리에서는 반바지를 뒤로 (폭염은 예외)
        "men_shorts": _men_shorts(tables, outfit, sex, day_high),
        # D-18: 여러 스타일에 걸친 '무난한' 조각 수 (적을수록 앞)
        "style_spread": _style_spread(outfit),
        # T-63: 카드 스타일이 정해진 뒤에 with_style()이 채운다 (여기서는 0)
        "style_slot": 0,
        "tier2": outfit.tier2_count,          # T-01: 2순위 아이템이 적은 쪽
        "style_caution": outfit.style_caution,
        "wet_light_bottom": _light_bottom(tables, outfit) if wet else 0,
        # T-52: 아우터와 상의가 같은 색이면 뒤로 (빼지는 않는다 — 쓸 옷이 적은 날이 있다)
        "same_color": color_mod.same_color_hits(outfit, outfit.colors),
        "color_challenge": color_mod.count_challenges(outfit),
        "pc_recommend": -color_mod.count_pc_recommend(outfit),
        "basic": -_basic_count(outfit),
        # T-40: 같은 조건이면 포인트가 있는 쪽을 앞으로 (1순위 제외는 pick이 한다).
        # 강조색(03 '색 목록')을 기본색보다 앞세운다 — R4가 '포인트 색'이라 부르는 색이다.
        "point": _point_rank(tables, outfit),
        # T-30: 다른 기준이 다 같을 때만 보는 마지막 기준 (적당 > 조금 벗어남)
        "warmth": warmth_rank(warmth),
        # T-50: 그래도 같으면 목표 한가운데에 더 가까운 쪽 (표 ID로 정해지지 않게)
        "warmth_fit": warmth_fit(warmth),
        "pair_priority": 0,  # T-82: 자리 카드가 정해진 뒤 with_style()이 표의 값을 적용한다
        "id": outfit.pair_id,
    }

    reasons = list(outfit.reasons)
    if warmth.outdoor == OK and warmth.indoor == OK:
        reasons.append("야외 · 실내 따뜻함 모두 '적당'")
    elif key["warmth"] == 1:
        reasons.append(f"따뜻함이 목표에서 {warmth.off_by:.2f} 벗어남 "
                       f"({warmth.outdoor}) → 같은 조건이면 뒤로 (T-30)")
    if key["pair_grade"] == 0:
        reasons.append("상하의가 '기본' 조합")
    if outer_top:
        reasons.append(f"아우터 × 상의 · 하의가 '{outer_top}' 조합 (T-55)")
    reasons.append(f"따뜻함이 목표 한가운데에서 {key['warmth_fit']:.2f} 떨어짐 "
                   f"→ 같은 조건이면 가까운 쪽이 앞 (T-50)")
    if key["tier2"]:
        reasons.append(f"적정 기온을 조금 벗어난 2순위 아이템 {key['tier2']}개 → 순위 낮춤 (T-01)")
    if key["color_challenge"] == 0:
        reasons.append("색 짝이 모두 '추천'")
    if key["same_color"] == 1:
        reasons.append("아우터와 상의가 같은 색 → 순위 낮춤 (T-52)")
    elif key["same_color"] == 2:
        reasons.append("아우터 · 상의 · 하의가 모두 같은 색 → 순위 더 낮춤 (T-52)")
    if key["pref_style"] < 0:
        reasons.append(f"선호 스타일이 {-key['pref_style']}칸에 붙음 (T-02)")
    if wet and key["wet_light_bottom"]:
        reasons.append("비 · 눈인데 밝은 색 하의 → 순위 낮춤 (T-09)")
    if outfit.point_color:
        reasons.append(f"포인트 색 {outfit.point_color} → 같은 조건이면 앞으로 (T-40)")
    if outfit.top_layer_grade == "가능":
        reasons.append("상의 두 겹이 '가능' 등급 → 1순위에는 올리지 않는다 (T-48)")

    return Scored(outfit=outfit, warmth=warmth, key=key, outer_top=outer_top,
                  piece_cards=piece_cards, reasons=tuple(dict.fromkeys(reasons)),
                  priority_cards=tuple(tables.pairs.get(outfit.pair_id, {}).get("tie_priority_cards", ())))


# 세 벌을 못 채울 때 푸는 순서. 앞쪽을 먼저 풀고, 그래도 못 채우면 다음을 푼다.
# 형태 중복(같은 아이템 묶음)은 어느 단계에서도 풀지 않는다 — 같은 코디를 두 번 보여줄 일은 없다.
# 멋 레이어드 금지(T-33)를 가장 먼저 푸는 이유: 1순위 자리에서는 다른 제약이 아직
# 아무것도 안 걸려 있어(쓴 것이 없다) 이것만이 그 자리를 막을 수 있다. 1순위를 채운
# 뒤에는 푸나 마나 결과가 같다 — 2 · 3순위에는 애초에 안 걸리는 제약이다.
# 아우터를 그다음에 푸는 이유: 한파처럼 쓸 수 있는 아우터가 두세 개뿐인 날이 있다.
# '빼기'(T-55)는 **맨 마지막**에 푼다 — 사람이 "이 조합은 아니다"라고 적어 둔 것이라
# 다양성 규칙(상의 · 아우터 · 색 묶음 · 조합 ID)을 다 포기한 뒤에야 쓴다.
# T-71: **카드 스타일에 맞는 아우터 · 신발(style_outer · style_shoe)은 거의 맨 뒤에서 푼다.**
# 전에는 네 · 다섯 번째라 색 · 상의 다양성 · 조합보다 먼저 버려졌고, 맞는 아우터가 후보에
# 아홉 개나 있는데도 카디건이 스트릿 카드에 들어갔다 (D-19: 룩이 스타일다운 것이 먼저다).
RELAX_ORDER = ("style_layer", "point", "top_layer",
               "outer", "top", "shoes", "color_signature", "pair",
               "style_shoe", "style_bottom", "style_top", "style_outer", "outer_top")


def pick(scored: list[Scored], weather: Weather | None = None, *,
         count: int | None = None,
         slot_styles: tuple[str, ...] | None = None,
         claim_order: tuple[int, ...] | None = None) -> list[Scored]:
    """줄 세우고 자리 N개. 자리마다 후보 전체를 다시 훑는다.

    한 번만 훑으면 '막힌 후보'가 목록에서 어디 있었는지에 따라 결과가 달라진다.
    제약을 다 지켜 못 채우면 RELAX_ORDER 순서로 하나씩 풀어 채운다.

    slot_styles를 받으면 **카드마다 그 스타일로 다시 줄 세운다** (T-59). 카드 수는
    스타일 수가 된다. 다양성 규칙은 카드가 달라도 그대로 지킨다 (12/09 결정).
    claim_order는 **고르는 순서**다 (T-63) — 화면 순서는 그대로 두고, 쓸 아우터가 적은
    카드가 먼저 고르게 한다.
    """
    count = (config.OUTFIT_COUNT if count is None else count) if not slot_styles \
        else len(slot_styles)
    ordered = sorted(scored, key=lambda s: s.sort_key)
    # T-59: 자리마다 가점만 갈아 끼운 목록. 코디를 다시 만들지는 않는다.
    by_slot = ([sorted((x.with_style(style) for x in scored),
                       key=lambda s: s.sort_key) for style in slot_styles]
               if slot_styles else None)

    def pool(slot: int) -> list[Scored]:
        """이 카드에서 훑을 목록 (카드 스타일이 있으면 그 스타일로 줄 세운 것)."""
        if by_slot is None:
            return ordered
        return by_slot[min(slot, len(by_slot) - 1)]

    fit_cache: dict[tuple[int, str], bool] = {}

    def has_fit(slot: int, piece_slot: str) -> bool:
        """이 카드 스타일에 맞는 아우터 · 신발이 후보에 **있나** (OQ-21 ①-d).

        없으면 거르지 않는다 — 그 기온에 그 스타일 아우터가 아예 없는 날이 있다
        (스포티 8℃ 이하 · 프레피 12℃ 이하 · 걸리시 16℃ 이하).
        """
        key = (slot, piece_slot)
        if key not in fit_cache:
            style = slot_styles[slot] if slot_styles else None
            fit_cache[key] = bool(style) and any(
                s.slot_fits(style, piece_slot) for s in pool(slot))
        return fit_cache[key]

    chosen: list[Scored] = []
    used_pairs: set[str] = set()
    used_shapes: set[tuple] = set()
    used_signatures: set[tuple] = set()
    used_shoes: set[str] = set()
    used_tops: set[str] = set()
    used_outers: set[tuple] = set()
    relaxed: list[str] = []

    def admissible(s: Scored, *, slot: int) -> bool:
        """이 자리에 이 코디를 넣어도 되나 (앞서 고른 것들과의 다양성 규칙)."""
        if s.outfit.item_names in used_shapes:
            return False
        if slot == 0 and "style_layer" not in relaxed and config.STYLE_LAYER_NOT_FIRST:
            if s.style_layered:
                return False                                # T-33
        if slot == 0 and "point" not in relaxed and config.POINT_WHERE == "tail":
            if s.point_color:
                return False                                # T-40
        if slot == 0 and "top_layer" not in relaxed and s.top_layer_grade is not None:
            if s.top_layer_grade not in config.TOP_LAYER_FIRST_GRADES:
                return False                                # T-48
        if "outer_top" not in relaxed and config.OUTER_TOP_BLOCK_ALL_RANKS:
            if s.outer_top_blocked:
                return False                                # T-55: 모든 순위에서
        if "pair" not in relaxed and config.UNIQUE_PAIR_PER_RESULT:
            if s.outfit.pair_id in used_pairs:
                return False                                # T-04
        if "color_signature" not in relaxed and config.UNIQUE_COLOR_SIGNATURE:
            if s.color_signature in used_signatures:
                return False                                # T-17
        if "shoes" not in relaxed and config.PREFER_UNIQUE_SHOES:
            if s.shoe is not None and s.shoe in used_shoes:
                return False                                # T-19
        if "outer" not in relaxed and config.PREFER_UNIQUE_OUTER:
            if s.outer_key in used_outers:
                return False                                # T-26
        if "top" not in relaxed and config.PREFER_UNIQUE_TOP:
            if s.top_key is not None and s.top_key in used_tops:
                return False                                # T-57
        # OQ-21 ①-d: 그 카드 스타일에 맞는 옷이 풀에 있을 때만 거른다
        if s.slot_style is not None:
            # 하의는 카드 하나(러블리)를 뺀다 — 그 카드 하의가 스커트뿐이다 (T-76)
            bottom_on = (config.STYLE_SLOT_BOTTOM_FILTER
                         and s.slot_style not in config.STYLE_SLOT_BOTTOM_FILTER_SKIP)
            for name, piece_slot, on in (
                    ("style_outer", "outer", config.STYLE_SLOT_OUTER_FILTER),
                    ("style_shoe", "shoes", config.STYLE_SLOT_SHOE_FILTER),
                    ("style_top", "top", config.STYLE_SLOT_TOP_FILTER),
                    ("style_bottom", "bottom", bottom_on)):
                if (on and name not in relaxed and has_fit(slot, piece_slot)
                        and not s.slot_fits(s.slot_style, piece_slot)):
                    return False
        return True

    def take(s: Scored) -> None:
        """고른 코디를 기록하고, 다음 카드에서 겹치지 않게 쓴 값들을 남긴다."""
        chosen.append(s)
        used_pairs.add(s.outfit.pair_id)
        used_shapes.add(s.outfit.item_names)
        used_signatures.add(s.color_signature)
        used_outers.add(s.outer_key)
        if s.top_key:
            used_tops.add(s.top_key)                        # T-57
        if s.shoe:
            used_shoes.add(s.shoe)

    def warm_rescue(slot: int) -> Scored | None:
        """T-55: 이 자리를 '적당'으로 채울 길을 따뜻한 쪽부터 찾는다.

        한파에서 '아우터 × 상의'를 막으면 겹쳐 입을 길이 사라져 세 벌이 다 '조금 추움'이
        된다 (상황 1 · 2). 따뜻함이 먼저지만, **막아 둔 짝은 마지막 수단**이다. 순서는

        1. 그냥 고른 것이 '적당'이면 그대로 둔다 (여기서는 아무 일도 안 한다)
        2. **막지 않은 코디 중 '적당'** 이 있으면 그것을 쓴다 (다른 조합으로 따뜻함을 낸다)
        2-b. 그래도 없으면 **다양성 규칙을 하나씩 풀어** 막지 않은 '적당'을 찾는다
             (세 벌이 조금 비슷해지는 쪽이 '빼기' 조합을 보여 주는 것보다 낫다)
        3. 그것도 없을 때만 **막아 둔 짝 중 '적당'** 을 쓴다
        """
        if not config.OUTER_TOP_ALLOW_WHEN_COLD:
            return None
        if not any(s.outer_top_blocked and s.warmth.outdoor == OK for s in pool(slot)):
            return None            # 막아 둔 '적당'이 아예 없다 — 이 길은 쓸 일이 없다
        strict = next((s for s in pool(slot) if admissible(s, slot=slot)), None)
        if strict is not None and strict.warmth.outdoor == OK:
            return None                                     # 1
        warm = next((s for s in pool(slot)
                     if admissible(s, slot=slot) and s.warmth.outdoor == OK), None)
        if warm is not None:
            return warm                                     # 2
        # 2-b. 다양성 규칙(상의 · 아우터 · 색 묶음 · 조합 ID)을 하나씩 풀어 가며
        #      **막지 않은** '적당'을 찾는다. 사람이 "이 조합은 아니다"라고 적어 둔 것보다
        #      세 벌이 조금 비슷해지는 쪽이 낫다.
        loosened: list[str] = []
        try:
            for name in RELAX_ORDER:
                if name in relaxed or name == "outer_top":
                    continue
                relaxed.append(name)
                loosened.append(name)
                warm = next((s for s in pool(slot)
                             if admissible(s, slot=slot) and s.warmth.outdoor == OK), None)
                if warm is not None:
                    return warm
        finally:
            for name in loosened:
                relaxed.remove(name)
        relaxed.append("outer_top")
        try:
            return next((s for s in pool(slot)              # 3
                         if admissible(s, slot=slot) and s.warmth.outdoor == OK), None)
        finally:
            relaxed.remove("outer_top")

    # T-63: 고르는 **순서**는 claim_order가 정하고, 화면 순서는 그대로다 (카드 번호 유지).
    # 쓸 아우터가 적은 스타일 카드가 먼저 고르지 않으면, 앞 카드가 그 아우터를 먼저 가져가
    # 아우터 다양성(T-26) 때문에 포멀 카드에 후드 집업이 남는다 (2차 검수 #121).
    picked: dict[int, Scored] = {}
    for slot in (list(claim_order) if claim_order else list(range(count))):
        while True:
            best = warm_rescue(slot) or next(
                (s for s in pool(slot) if admissible(s, slot=slot)), None)
            if best is not None:
                take(best)
                picked[slot] = best
                break
            # 이 카드를 채울 후보가 없다 → **막고 있는 제약**을 하나 푼다.
            # 순서대로 눈감아 보고 **그것만 풀어도 카드가 채워지는** 첫 번째를 고른다.
            # 고정 순서로 풀면 안 막고 있던 규칙까지 같이 버린다 — 한파처럼 쓸 아우터가
            # 하나뿐인 날 상의 다양성(T-57)이 먼저 날아갔다.
            nxt = None
            for name in RELAX_ORDER:
                if name in relaxed:
                    continue
                relaxed.append(name)
                try:
                    if any(admissible(s, slot=slot) for s in pool(slot)):
                        nxt = name
                        break
                finally:
                    relaxed.remove(name)
            if nxt is None:  # 하나만 풀어서는 안 된다 → 순서대로 하나 더 푼다
                nxt = next((name for name in RELAX_ORDER if name not in relaxed), None)
            if nxt is None:
                break
            relaxed.append(nxt)
    return [picked[slot] for slot in sorted(picked)]


# ------------------------------------------- T-59: 자리에 넣을 스타일 고르기

def _style_distance(tables: Tables, a: str, b: str) -> int:
    """두 카드 묶음이 얼마나 먼가 (02 '묶음 궁합' → config.STYLE_DISTANCE, T-66).

    표가 한쪽만 적혀 있을 수 있어 **가까운 쪽으로** 읽는다 — 비슷한 둘을
    실수로 '먼 것'으로 뽑지 않게.
    """
    if a == b:
        return 0
    seen = []
    for first, second in ((a, b), (b, a)):
        grade = (tables.card_fit(first, second)
                 or tables.style_fit.get(first, {}).get(second))
        if grade in config.STYLE_DISTANCE:
            seen.append(config.STYLE_DISTANCE[grade])
    return min(seen) if seen else config.STYLE_DISTANCE_UNKNOWN


def _style_supply(tables: Tables, cands: dict) -> dict:
    """스타일마다 그날 입을 수 있는 아이템이 몇 개인가 ('나' — 후보가 많은 순).

    1단계를 통과한 후보만 센다. 아이템 하나는 한 번만 센다 (칸마다 또 세지 않는다).
    """
    names: set[str] = set()
    items = {}
    for group in cands.values():
        for cand in group:
            if cand.item.name in names:
                continue
            names.add(cand.item.name)
            items[cand.item.name] = cand.item
    supply = {card: 0 for card in tables.card_styles}
    for item in items.values():
        for card in tables.cards_of_item(item):
            if card in supply:
                supply[card] += 1
    return supply


def choose_slot_styles(tables: Tables, cands: dict, *, sex: str,
                       picked: tuple[str, ...] = (),
                       count: int | None = None,
                       weather: Weather | None = None) -> tuple[str, ...]:
    """자리에 넣을 스타일을 고른다 (T-59 · 12/09 결정: '나'+'다' 섞기).

    ① 사용자가 고른 스타일을 먼저 앉힌다 ② 남은 자리는 **그날 후보가 많고**
    ③ **이미 앉은 스타일과 먼** 스타일로 채운다. 같으면 표 순서 (결과 고정).
    성별 전용 스타일은 빠진다 (남성 10개 · 여성 11개, D-03).

    T-72: `config.CARD_MIN_MORNING`에 적힌 카드는 그보다 추운 날 아예 안 앉힌다 —
    **사용자가 골랐어도 빠진다** (겨울 러블리는 억지로 채우지 않는다, 12/11 회의).
    """
    count = config.OUTFIT_COUNT if count is None else count
    allowed = [card for card in tables.cards_for_sex(sex)
               if weather is None
               or weather.temp_min >= config.CARD_MIN_MORNING.get(card, -99)]
    order = {style: index for index, style in enumerate(allowed)}
    supply = _style_supply(tables, cands)

    # 사용자가 13개 스타일 이름을 줬으면 카드 묶음 이름으로 바꾼다 (T-66).
    # 같은 묶음으로 들어오는 둘(미니멀 · 포멀 → '깔끔')은 하나로 합친다
    picked = list(dict.fromkeys(tables.card_of(style) for style in picked))
    chosen = [style for style in picked if style in order][:count]
    # '나': 그날 후보가 많은 스타일만 본다 (상위 STYLE_SUPPLY_POOL개)
    pool = sorted(allowed, key=lambda style: (-supply.get(style, 0), order[style]))
    pool = pool[:max(config.STYLE_SUPPLY_POOL, count)]
    while len(chosen) < count:
        # '다': 그 안에서 이미 앉은 스타일과 가장 먼 것. 다 쓰면 나머지 스타일로 넓힌다
        rest = ([s for s in pool if s not in chosen]
                or [s for s in allowed if s not in chosen])
        if not rest:
            break
        chosen.append(min(rest, key=lambda style: (
            -min((_style_distance(tables, style, done) for done in chosen), default=0),
            -supply.get(style, 0),
            order[style])))
    return tuple(chosen)


def claim_order(tables: Tables, cands: dict, styles: tuple[str, ...]) -> tuple[int, ...]:
    """스타일 카드가 **고를 순서** (T-63) — 쓸 아우터 · 신발이 적은 카드부터.

    화면 순서는 바꾸지 않는다. 늦게 고르는 카드는 앞 카드가 쓴 아우터를 못 쓰므로
    (T-26), 선택지가 적은 스타일(포멀 · 걸리시 · 프레피)이 먼저 골라야 한다.
    """
    if not config.STYLE_SCARCE_FIRST:
        return tuple(range(len(styles)))

    def supply(style: str, slot: str) -> int:
        return sum(1 for c in cands.get(slot, [])
                   if style in tables.cards_of_item(c.item))

    return tuple(sorted(range(len(styles)),
                        key=lambda i: (supply(styles[i], "outer"),
                                       supply(styles[i], "shoes"), i)))
