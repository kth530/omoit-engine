"""2~4단계 — 한 벌 만들기 (색은 아직 안 입힌다).

2단계 상하의 → 3단계 아우터 · 덧입기 · 이너 → 4단계 신발 · 레그웨어 · 모자 · 소품.
02 '안내'의 "한 벌을 만드는 순서" ①~④를 그대로 옮긴 것이다.

형태를 먼저 줄이고 색은 5단계에서 입힌다 (engine-design 3장 '경우의 수 관리').
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import config
from . import candidates
from .candidates import Candidate
from .load import Item, Tables
from .weather import Weather


@dataclass(frozen=True)
class Piece:
    """한 벌 안의 한 자리."""

    slot: str                  # outer · top · inner · bottom · dress · shoes · legwear · acc · hat
    item: Item
    cool: bool = False
    optional: bool = False     # '있으면 좋다' 칸 (장갑 · 볼캡 · 스타킹 …)
    role: str = ""             # outer2 = 속 아우터, over = 덧입기
    tier: int = 1              # 1순위 · 2순위 (01 '안내': 2순위는 뒤쪽 순위로, T-01)

    @property
    def clo(self) -> float:
        """이 자리의 따뜻함. 린넨 · 쿨로 입는 자리면 그만큼 시원하게 센다."""
        if self.cool and self.item.cool_delta is not None:
            return round(self.item.clo + self.item.cool_delta, 4)
        return self.item.clo


@dataclass(frozen=True)
class Outfit:
    """색을 입히기 전의 한 벌."""

    pair_id: str
    pieces: tuple[Piece, ...]
    pair_grade: str
    style_caution: int = 0
    reasons: tuple[str, ...] = ()
    # 색은 pieces와 같은 순서의 목록으로 둔다 (T-22). 아이템 이름을 키로 쓰면
    # 6단계에서 기모 아이템으로 바꿀 때 이름이 달라져 색을 잃는다.
    colors: tuple[str | None, ...] = ()
    # 5단계가 세어 둔 값. 이유 문구를 다시 읽어 세면 T-24처럼 문구가 바뀔 때 틀린다.
    challenge_count: int = 0
    pc_recommend_count: int = 0
    # T-33: 따뜻함이 아니라 멋으로 입는 두 겹인가 (1순위에 올리지 않는다).
    # 7단계가 보는 값이라 이유 문구가 아니라 값으로 들고 다닌다.
    style_layered: bool = False
    # T-38: 소품 한 칸에 넣은 포인트 색 (없으면 None). 5단계가 넣고 7단계가 본다.
    point_color: str | None = None
    # T-48: 상의 두 겹이면 그 줄의 등급 (기본 · 가능). 7단계가 1순위를 가를 때 본다.
    top_layer_grade: str | None = None
    recipe_id: str | None = None
    recipe_card: str | None = None
    recipe_outer_grade: str | None = None
    winter_recipe: bool = False

    def by_slot(self, slot: str) -> list[Piece]:
        return [p for p in self.pieces if p.slot == slot]

    def color_at(self, index: int) -> str | None:
        """그 자리(pieces의 index)에 입힌 색. 아직 색이 없으면 None.

        색을 아이템 이름이 아니라 **자리**로 보는 이유는 T-22다 — 6단계가 기모
        아이템으로 바꾸면 이름이 달라져 이름을 키로 쓰면 색을 잃는다.
        """
        return self.colors[index] if index < len(self.colors) else None

    def colored_pieces(self):
        """(조각, 색) 짝. 색이 아직 없으면 None."""
        for i, piece in enumerate(self.pieces):
            yield piece, self.color_at(i)

    def color_of_slot(self, slot: str) -> str | None:
        """그 칸의 색 (한 칸에 여러 조각이면 첫 조각). 없으면 None."""
        for piece, chosen in self.colored_pieces():
            if piece.slot == slot:
                return chosen
        return None

    @property
    def tier2_count(self) -> int:
        """2순위 아이템 수 (T-01 정렬 3기준). 선택 칸은 세지 않는다."""
        return sum(1 for p in self.pieces if p.tier == 2 and not p.optional)

    def first(self, slot: str) -> Piece | None:
        got = self.by_slot(slot)
        return got[0] if got else None

    @property
    def has_outer(self) -> bool:
        return bool(self.by_slot("outer"))

    @property
    def item_names(self) -> tuple[str, ...]:
        return tuple(p.item.name for p in self.pieces)

    @property
    def styles(self) -> tuple[str, ...]:
        """상하의(또는 원피스) 스타일 — 아우터 · 신발을 붙일 때 기준이 되는 값."""
        base = []
        for slot in ("top", "bottom", "dress"):
            for piece in self.by_slot(slot):
                base.extend(piece.item.styles)
        return tuple(dict.fromkeys(base))

    def outdoor_clo(self) -> float:
        """밖에 나갈 때의 따뜻함 합계. 기본 0.08(속옷 · 양말 · 신발)을 더한다.

        '있으면 좋다' 칸(장갑 · 볼캡 · 스타킹)은 세지 않는다 — 안 쓸 수도 있는 칸으로
        목표를 채우면 실제보다 따뜻하다고 판정된다 (01 '안내' 2단계 · D-11).
        """
        return round(sum(p.clo for p in self.pieces if not p.optional) + config.BASE_CLO, 4)

    def indoor_clo(self) -> float:
        """아우터 · 소품을 벗은 합계 (01 '안내' 3단계)."""
        off = ("outer", "acc", "hat")
        return round(
            sum(p.clo for p in self.pieces if p.slot not in off and not p.optional)
            + config.BASE_CLO, 4)

    def with_pieces(self, pieces, *, reasons=()) -> "Outfit":
        """조각 목록만 바꾼 새 코디 (이유는 뒤에 덧붙인다). 원래 코디는 그대로 둔다."""
        return replace(self, pieces=tuple(pieces), reasons=self.reasons + tuple(reasons))


# ------------------------------------------------------------ 2단계 상하의

def _pair_candidates(tables: Tables, cands: dict[str, list[Candidate]]):
    """후보 상의 · 하의 · 원피스를 이름으로 찾을 수 있게."""
    by_name: dict[str, Candidate] = {}
    for slot in ("top", "bottom", "dress"):
        for cand in cands.get(slot, []):
            by_name[cand.item.name] = cand
    return by_name


def _fleece_swaps(tables: Tables, pair: dict, by_name: dict[str, Candidate]):
    """'기모 짝' 칸: 기모 아이템은 원래 옷의 조합을 그대로 따라간다 (02 '안내')."""
    out = []
    for name in pair["fleece_pairs"]:
        cand = by_name.get(name)
        if cand is None:
            continue
        item = cand.item
        target = "top" if item.slot == "상의" else "bottom" if item.slot == "하의" else None
        if target:
            out.append((target, cand))
    return out


def _fleece_stand_in(pair: dict, by_name: dict[str, Candidate], slot: str):
    """원래 옷이 그 기온 후보가 아닐 때 **대신 설 기모 짝** (T-56).

    02 '안내'의 "기모 아이템은 원래 옷 조합을 따라간다"를 한파까지 넓힌 것이다.
    그전에는 조합의 상의(예: 맨투맨 9~19℃)가 후보가 아니면 그 줄이 통째로 빠져서,
    기모 맨투맨(-15~12℃)을 입을 수 있는 날에도 그 조합이 아예 안 나왔다.
    """
    for name in pair["fleece_pairs"]:
        cand = by_name.get(name)
        if cand is not None and cand.item.slot == slot:
            return cand
    return None


def build_pairs(tables: Tables, weather: Weather, cands: dict[str, list[Candidate]], *,
                sex: str) -> list[Outfit]:
    """02 '상하의 조합'에서 등급 기본 · 가능만. 원피스는 하의 없이."""
    by_name = _pair_candidates(tables, cands)
    out: list[Outfit] = []

    for pair_id, pair in tables.pairs.items():
        if pair["grade"] == "빼기":
            continue
        if pair["sex"] != "공용" and pair["sex"] != sex:
            continue

        top = by_name.get(pair["top"]) or _fleece_stand_in(pair, by_name, "상의")
        if top is None:
            continue
        if pair["kind"] == "원피스":
            pieces = [Piece(slot="dress", item=top.item, cool=top.cool, tier=top.tier)]
            bottom = None
        else:
            bottom = (by_name.get(pair["bottom"])
                      or _fleece_stand_in(pair, by_name, "하의"))
            if bottom is None:
                continue
            pieces = [Piece(slot="top", item=top.item, cool=top.cool, tier=top.tier),
                      Piece(slot="bottom", item=bottom.item, cool=bottom.cool,
                            tier=bottom.tier)]

        base = Outfit(
            pair_id=pair_id,
            pieces=tuple(pieces),
            pair_grade=pair["grade"],
            reasons=(f"상하의 조합 {pair_id} '{pair['grade']}'",),
        )
        out.append(base)

        # 기모 짝: 같은 조합 ID로 상의 · 하의를 기모 아이템으로 바꾼 변형
        for target, cand in _fleece_swaps(tables, pair, by_name):
            if any(p.slot == target and p.item.name == cand.item.name for p in pieces):
                continue                      # 기모 짝이 이미 자리에 서 있다 (T-56)
            swapped = [p for p in pieces if p.slot != target]
            swapped.append(Piece(slot=target, item=cand.item, cool=cand.cool,
                                 tier=cand.tier))
            swapped.sort(key=lambda p: ("top", "bottom", "dress").index(p.slot))
            out.append(Outfit(
                pair_id=pair_id,
                pieces=tuple(swapped),
                pair_grade=pair["grade"],
                reasons=(f"상하의 조합 {pair_id} '{pair['grade']}' (기모 짝 {cand.item.name})",),
            ))

    out.sort(key=lambda o: (o.pair_grade != "기본", o.pair_id, o.item_names))
    # T-86: 새 기본 등급이 기존 가능 등급의 가지를 밀어내지 않게 한다.
    regular = [o for o in out if not _uses_separate_budget(o)]
    separate = [o for o in out if _uses_separate_budget(o)]
    return (regular[:config.MAX_PAIRS_PER_RUN]
            + separate[:config.SEPARATE_ITEM_MAX_PAIRS_PER_RUN])


def _uses_separate_budget(outfit: Outfit) -> bool:
    """01 '별도 후보 예산'이 O인 아이템을 쓰는 상하의 형태인가."""
    return any(p.item.separate_budget for p in outfit.pieces)


# ----------------------------------------------- 3단계 아우터 · 덧입기 · 이너

def _fit_for(tables: Tables, entry: dict, styles, sex: str) -> str | None:
    """'아우터 붙이기' · '신발' 표의 스타일 칸을 읽어 OK · 주의 · X."""
    usable = tables.styles_for_sex(styles, sex)
    seen = [entry["fit"].get(s) for s in usable]
    seen = [v for v in seen if v]
    if "OK" in seen:
        return "OK"
    if "주의" in seen:
        return "주의"
    return "X" if seen else None


def _exception_blocks(entry: dict, names) -> str | None:
    """표의 '예외' 열. D-09로 무시하는 쌍은 건너뛴다."""
    worst = None
    for exc in entry["exceptions"]:
        if exc["item"] not in names:
            continue
        if frozenset({exc["item"], entry["name"]}) in config.IGNORED_EXCLUSION_PAIRS:
            continue
        if exc["verdict"] == "X":
            return "X"
        if exc["verdict"] == "주의":
            worst = "주의"
    return worst


def _shortfall(clo: float, weather: Weather) -> float:
    """목표 최저에서 얼마나 모자란가 (넘치면 0)."""
    return max(0.0, round(weather.target_clo_min - clo, 4))


def _in_target(clo: float, weather: Weather) -> bool:
    """목표 따뜻함 범위 안인가 ('적당' — T-33이 멋 레이어드를 만들 기준)."""
    return weather.target_clo_min <= clo <= weather.target_clo_max


def add_outers(tables: Tables, weather: Weather, outfit: Outfit,
               cands: dict[str, list[Candidate]], *, sex: str) -> list[Outfit]:
    """T-106: 기존 아우터 형태에서 02 상하의 행의 피할 아우터만 가지 컷 전에 뺀다."""
    shapes = _add_outers(tables, weather, outfit, cands, sex=sex)
    avoided = tables.pairs.get(outfit.pair_id, {}).get('avoid_outers', ())
    if not avoided:
        return shapes
    return [shape.with_pieces(shape.pieces, reasons=(
                f"02 상하의 조합 {outfit.pair_id} 피할 아우터 검사 통과 (T-106)",))
            for shape in shapes if not any(p.item.name in avoided for p in shape.by_slot('outer'))]


def _add_outers(tables: Tables, weather: Weather, outfit: Outfit,
                cands: dict[str, list[Candidate]], *, sex: str) -> list[Outfit]:
    """따뜻함이 모자라면 아우터를 붙인다. 모자라지 않으면 아우터 없는 벌도 남긴다.

    두 겹은 두 가지 이유로 만든다.

    ① **따뜻함** — 같은 상하의에 한 겹 아우터로는 '입고 나갈 수 있음'이 안 될 때
       (T-31 — 부족분이 0.2 초과). 그전에는 아우터마다 따로 따져서 다른 아우터 한 겹으로
       충분한데도 두 겹이 생겼고(10~13℃ 블루종 + 경량 패딩), 목표 최저만 보던 동안에는
       0.0085 모자란 것까지 두 겹을 만들어 상한을 넘겼다(-11~-1℃).
    ② **멋** — 두 겹 합계가 목표 범위 안('적당')일 때 (T-33). ①만 쓰면 두 겹이 한파에서만
       나온다. ②로 만든 벌은 `style_layered`로 표시해 7단계가 1순위에 올리지 않는다.
    """
    results: list[Outfit] = []
    needs_outer = (weather.outer_required
                   or outfit.outdoor_clo() < weather.target_clo_min)
    if not needs_outer or not weather.outer_allowed:
        results.append(outfit)
    if not weather.outer_allowed:
        return results

    styles = outfit.styles
    names = set(outfit.item_names)

    singles: list[tuple[Outfit, Item]] = []
    for cand in cands.get("outer", []):
        entry = tables.outer_fit.get(cand.item.name)
        if entry is None or entry["slot_kind"].startswith("이너"):
            continue
        fit = _fit_for(tables, entry, styles, sex)
        if fit in (None, "X"):
            continue
        if _exception_blocks(entry, names) == "X":
            continue
        if tables.excluded_together(list(names) + [cand.item.name]) == "X":
            continue

        pieces = list(outfit.pieces) + [
            Piece(slot="outer", item=cand.item, cool=cand.cool, tier=cand.tier)]
        with_outer = outfit.with_pieces(
            pieces,
            reasons=(f"아우터 {cand.item.name}: 상하의 스타일과 {fit}",))
        with_outer = replace(
            with_outer,
            style_caution=outfit.style_caution + (1 if fit == "주의" else 0))
        results.append(with_outer)
        singles.append((with_outer, cand.item))

    # ① 따뜻함 때문에 필요한 두 겹 — **한 겹 아우터로는 '입고 나갈 수 있음'이 안 될 때만**
    # (01 '안내' "기본은 아우터 한 겹, 한 겹으로 따뜻함이 모자랄 때만 두 겹").
    # 기준선은 T-28과 같다 — 부족분이 WARMTH_ALLOWED_GAP을 넘을 때만.
    # 한 겹으로 '조금 추움'까지 되면 이 이유로는 두 겹을 만들지 않는다 (T-31).
    needs_warmth = bool(singles) and _shortfall(
        max(one.outdoor_clo() for one, _i in singles),
        weather) > config.WARMTH_ALLOWED_GAP

    # T-42: 상의가 두 겹이면 아우터는 한 겹까지 (상의 2 + 아우터 1 = 세 겹)
    if (len(outfit.by_slot("top")) > 1
            and config.TOP_LAYER_MAX_OUTER_LAYERS < config.MAX_OUTER_LAYERS):
        return results

    for one, item in singles:
        warmth_driven = needs_warmth and _shortfall(one.outdoor_clo(), weather) > 0
        if not warmth_driven and not config.STYLE_LAYER_IN_TARGET:
            continue
        for two in _add_second_layer(
                tables, one, cands, item, sex=sex, wet=weather.wet,
                outer_tier=max(p.tier for p in one.by_slot("outer"))):
            if warmth_driven:
                results.append(two)
            elif _in_target(two.outdoor_clo(), weather):
                # ② T-33 멋 레이어드 — 1순위에는 올리지 않는다 (7단계)
                results.append(replace(
                    two, style_layered=True,
                    reasons=two.reasons + ("두 겹 합계가 목표 따뜻함 안 → "
                                           "멋으로 입는 두 겹 (T-33)",)))

    if not results:
        results.append(outfit)
    return results


def _add_second_layer(tables: Tables, outfit: Outfit, cands, outer: Item, *,
                      sex: str, wet: bool, outer_tier: int) -> list[Outfit]:
    """02 '아우터 두 겹' — 등급 기본 · 가능만.

    **기온은 겉 아우터를 따른다** (01 '안내'). 그래서 속 아우터는 1단계 후보에서
    찾지 않고, 성별 · 비 · 눈만 따져 표에 적힌 짝을 그대로 쓴다.
    """
    out = []
    for row in tables.outer_layer:
        if row["outer"] != outer.name or row["grade"] == "빼기":
            continue
        cand = candidates.inner_layer(tables, row["inner"], sex=sex, wet=wet,
                                      tier=outer_tier)
        if cand is None:
            continue
        if len(outfit.by_slot("outer")) + 1 > config.MAX_OUTER_LAYERS:
            continue
        pieces = list(outfit.pieces) + [
            Piece(slot="outer", item=cand.item, cool=cand.cool, role="outer2",
                  tier=cand.tier)]
        out.append(outfit.with_pieces(
            pieces,
            reasons=(f"아우터 두 겹 {row['id']} '{row['grade']}': "
                     f"{row['inner']} 안에 + {row['outer']} 밖에",)))
    return out


def add_overlays(tables: Tables, outfit: Outfit, cands, *, sex: str) -> list[Outfit]:
    """이너(경량 패딩 베스트)를 안에 받쳐 입은 벌 — '아우터 붙이기' 표의 `칸` 열.

    02 v1.3부터 '덧입기'(니트 베스트 · 뷔스티에)는 이 표에서 빠져 '상의 두 겹'의
    겉 상의가 됐다 (S39~S47) → `add_top_layer()`가 맡는다.
    """
    results = [outfit]
    if outfit.first("dress") and outfit.first("dress").item.name in config.DRESS_WITHOUT_INNER:
        return results   # T-11: 뷔스티에 원피스는 이너 없이

    names = set(outfit.item_names)
    pool = {c.item.name: c for c in
            cands.get("top", []) + cands.get("inner", []) + cands.get("dress", [])}
    for name, entry in tables.outer_fit.items():
        if not entry["slot_kind"].startswith("이너"):
            continue
        cand = pool.get(name)
        if cand is None or name in names:
            continue
        fit = _fit_for(tables, entry, outfit.styles, sex)
        if fit in (None, "X"):
            continue
        pieces = list(outfit.pieces) + [
            Piece(slot="inner", item=cand.item, cool=cand.cool, tier=cand.tier)]
        results.append(replace(
            outfit.with_pieces(pieces, reasons=(f"{name}: 이너로 받쳐 입기 {fit}",)),
            style_caution=outfit.style_caution + (1 if fit == "주의" else 0)))
    return results


def _pair_top_names(tables: Tables) -> frozenset[str]:
    """02 '상하의 조합'에서 상의 자리에 올 수 있는 아이템 이름 (기모 짝 포함)."""
    names = set()
    for pair in tables.pairs.values():
        names.add(pair["top"])
        names.update(pair["fleece_pairs"])
    return frozenset(names)


def _with_inner_top(outfit: Outfit, inner: Piece) -> list[Piece]:
    """속 상의를 겉 상의 **앞에** 끼운 조각 목록.

    순서가 뜻을 갖는다 — 첫 상의 조각이 속 상의, `role="top2"`가 겉 상의다.
    뷰어도 이 순서로 속 상의를 먼저 그리고 겉 상의를 위에 겹친다.
    """
    pieces: list[Piece] = []
    placed = False
    for piece in outfit.pieces:
        if piece.slot == "top" and not placed:
            pieces.append(inner)
            pieces.append(replace(piece, role="top2"))
            placed = True
            continue
        pieces.append(piece)
    return pieces


def _overlay_stand_in(tables: Tables, name: str, inner: Item, weather: Weather, *,
                      sex: str):
    """덧입는 겉 상의(뷔스티에 · 니트 베스트)를 **속 상의 기준 기온**으로 올린다 (T-58).

    T-45는 "기온은 겉 상의를 따른다"였는데, 덧입는 옷은 혼자 입는 옷이 아니라 그 기준이
    맞지 않았다 — 뷔스티에(12℃부터)가 추운 날 빠지면서 봄 · 겨울에 블라우스 위에 덧입는
    코디가 아예 안 나왔다. 이 자리에서는 **최저는 속 상의를 따르고(속 상의가 이미 1단계를
    통과했다), 최고는 둘 중 낮은 쪽**을 지킨다.

    01 '겹쳐 입기'가 `위에`인 아이템에만 쓴다 — 혼자 입는 상의는 지금처럼 제 기온을 따른다.
    """
    if not config.OVERLAY_FOLLOWS_INNER_TEMP:
        return None
    item = next((i for i in tables.items.values() if i.name == name), None)
    if item is None or item.layer != "위에":
        return None
    if item.sex != "공용" and item.sex != sex:
        return None
    if weather.wet and item.drop_when_wet:
        return None
    temp = candidates.reference_temp(item, weather)
    if temp > min(item.temp_max, inner.temp_max) + tables.params["tier2_hotter"]:
        return None
    return candidates.Candidate(item=item, tier=candidates.TIER_MAIN,
                                reason="덧입기: 기온은 속 상의를 따름 (T-58)")


def add_top_layer(tables: Tables, weather: Weather, outfit: Outfit, cands, *,
                  sex: str) -> list[Outfit]:
    """02 '상의 두 겹'대로 상의 자리에 두 장을 넣은 벌들 (T-42 ~ T-45, 02 v1.3).

    **기온은 겉 상의를 따른다** (T-45 · 아우터 두 겹과 같은 방식). 다만 덧입는 겉 상의
    (01 '겹쳐 입기'가 `위에` — 뷔스티에 · 니트 베스트)는 **속 상의 기준**으로 본다 (T-58) — 속 상의는 성별 ·
    비 · 눈만 따지고 제 적정 기온은 보지 않는다. 그래서 셔츠 + 니트처럼 속 상의가
    추운 날 후보에서 빠지는 쌍도 코트 아래 조합으로 나올 수 있다. 따뜻함은 두 장을
    더해서 판정한다 (`outdoor_clo`가 조각을 다 더한다).

    만드는 방향이 둘이다.
    ① 이 조합의 상의가 **겉 상의**인 줄 → 속 상의를 아래에 끼운다. 상하의 등급은
       밖에서 보이는 겉 상의 × 하의로 판정된 값을 그대로 쓴다.
    ② 이 조합의 상의가 **속 상의**인 줄 → 겉 상의를 위에 올린다. 겉 상의가 상하의
       조합의 상의로 쓰일 수 없는 것(니트 베스트 · 뷔스티에 · 카디건)만 이 방향으로
       만든다 — 그러지 않으면 ①과 같은 코디를 두 번 만든다. 이때 겉 상의는 1단계
       후보여야 한다 (기온 기준이 겉 상의라서).

    등급 기본 · 가능만 쓴다 (`TOP_LAYER_GRADES`). 원피스 코디는 상의 칸이 없어 건너뛴다.
    '카디건 (잠가 입기)'는 01에 없는 이름이라 변환이 `outer_item`(카디건) ·
    `worn_as`('상의로 입음')로 풀어 두었고, 여기서는 **상의 칸에** 넣는다 — 실내에서도
    벗지 않는 옷으로 보기 때문이다 (T-42).
    """
    if not config.TOP_LAYER_ENABLED:
        return []
    top = outfit.first("top")
    if top is None or outfit.first("dress") or len(outfit.by_slot("top")) > 1:
        return []

    names = set(outfit.item_names)
    pool = {c.item.name: c for c in
            cands.get("top", []) + cands.get("outer", []) + cands.get("inner", [])}
    pair_tops = _pair_top_names(tables)
    seen: set[tuple[str, str]] = set()
    out: list[Outfit] = []

    def inner_ok(item: Item) -> bool:
        """속 상의로 쓸 수 있나 — **최고 기온 제한은 지키고 최저만 무시한다** (T-45).

        최저를 무시해야 셔츠 + 두꺼운 니트가 코트 아래로 나오고, 최고를 지켜야 긴팔
        속 상의가 폭염에 나오지 않는다. 폭은 1단계와 같은 2순위 값을 쓴다.
        """
        temp = candidates.reference_temp(item, weather)
        return temp <= item.temp_max + tables.params["tier2_hotter"]

    def keep(row, inner_piece: Piece, outer_name: str, pieces: list[Piece]) -> None:
        key = (inner_piece.item.name, outer_name)
        if key in seen:
            return
        # T-47: 두 겹 합계가 목표 최고를 넘으면 만들지 않는다 (T-31 · T-33과 같은 기준).
        # 추운 쪽 미달은 아우터가 채우니 **넘침만** 막는다 — 폭염에 두 장을 겹쳐 입는
        # 코디가 1순위로 올라오던 것을 막는다.
        if config.TOP_LAYER_SKIP_OVERSHOOT:
            total = round(sum(x.clo for x in pieces if not x.optional)
                          + config.BASE_CLO, 4)
            if total > weather.target_clo_max:
                return
        seen.add(key)
        worn = f" ({row['worn_as']})" if row["worn_as"] else ""
        out.append(replace(
            outfit.with_pieces(
                pieces,
                reasons=(f"상의 두 겹 {row['id']} '{row['grade']}': "
                         f"{row['inner']} 안에 + {row['outer']}{worn} 밖에",)),
            style_caution=outfit.style_caution
            + (1 if row["style_fit"] == "주의" else 0),
            top_layer_grade=row["grade"]))

    for row in tables.top_layer:
        if row["grade"] not in config.TOP_LAYER_GRADES:
            continue

        # ① 이 조합의 상의가 겉 상의 → 속 상의를 아래에 (기온은 겉 상의를 따른다)
        if row["outer_item"] == top.item.name and row["inner"] not in names:
            cand = candidates.inner_layer(
                tables, row["inner"], sex=sex, wet=weather.wet, tier=top.tier,
                label="속 상의", follows="겉 상의")
            if cand is not None and inner_ok(cand.item):
                inner = Piece(slot="top", item=cand.item, tier=cand.tier)
                keep(row, inner, top.item.name, _with_inner_top(outfit, inner))

        # ② 이 조합의 상의가 속 상의 → 겉 상의를 위에
        if (row["inner"] == top.item.name and row["outer_item"] not in names
                and row["outer_item"] not in pair_tops):
            cand = pool.get(row["outer_item"]) or _overlay_stand_in(
                tables, row["outer_item"], top.item, weather, sex=sex)
            if cand is None:
                continue
            if tables.excluded_together(list(names) + [row["outer_item"]]) == "X":
                continue
            outer_piece = Piece(slot="top", item=cand.item, cool=cand.cool,
                                tier=cand.tier, role="top2")
            keep(row, top, row["outer_item"], list(outfit.pieces) + [outer_piece])

    return out


# ------------------------------- 4단계 신발 · 레그웨어 · 모자 · 소품

def add_shoes(tables: Tables, outfit: Outfit, cands, *, sex: str) -> list[Outfit]:
    """상하의 스타일에 맞는 신발. 기온 · 비 · 눈은 1단계에서 이미 걸렀다.

    T-18: 기본템을 보지 않고 스타일 궁합(OK > 주의)으로만 고른다
    (02 '신발 · 소품': "신발 = 스타일만"). 같은 궁합이면 표의 ID 순.
    """
    scored: list[tuple[int, str, Outfit]] = []
    names = set(outfit.item_names)
    for cand in cands.get("shoes", []):
        entry = tables.shoes.get(cand.item.name)
        if entry is None:
            continue
        fit = _fit_for(tables, entry, outfit.styles, sex)
        if fit in (None, "X"):
            continue
        if _exception_blocks(entry, names) == "X":
            continue
        if tables.excluded_together(list(names) + [cand.item.name]) == "X":
            continue
        bottom = outfit.first("bottom")
        rules = tables.bottom_shoe_rows(bottom.item.name, cand.item.name) if bottom else ()
        if any(row["grade"] == "빼기" for row in rules):
            continue
        pieces = list(outfit.pieces) + [
            Piece(slot="shoes", item=cand.item, tier=cand.tier)]
        built = replace(
            outfit.with_pieces(pieces, reasons=(f"신발 {cand.item.name}: 스타일 {fit}",)
                                + tuple(f"하의 × 신발 {r['id']} {r['grade']} (T-92)"
                                        for r in rules)),
            style_caution=outfit.style_caution + (1 if fit == "주의" else 0))
        rank = config.SHOE_FIT_ORDER.index(fit) if fit in config.SHOE_FIT_ORDER else 9
        scored.append((rank, cand.item.id, built))

    scored.sort(key=lambda row: (row[0], row[1]))
    out = [row[2] for row in scored[:config.MAX_SHOES_PER_PAIR]]
    return out or [outfit]


# 02 '신발 · 소품' 붙이는 기온으로 쓸 수 있는 꼴 (사람이 엑셀에 적는 말)
ACC_TEMP_FORMS = ("모든 기온", "N℃ 이하", "N℃ 이상", "N~M℃")


def acc_temp_ok(rule: str | None, temp: float) -> bool:
    """02 '신발 · 소품'의 붙이는 기온 문구를 읽는다 (읽을 수 없으면 안 붙인다).

    읽는 꼴은 `ACC_TEMP_FORMS`에 적어 둔 네 가지다. **못 읽는 문구는 조용히 안 붙던 것을
    변환 단계에서 경고로 드러낸다** (`scripts/convert/c02.py`) — '20℃ 이상'처럼 적어 두면
    그 소품이 통째로 사라지는데 결과만 봐서는 이유를 알 수 없었다 (12/7).
    """
    if not rule:
        return False
    text = rule.replace(" ", "")
    if "모든기온" in text:
        return True
    if "이하" in text:
        return temp <= float(text.split("℃")[0])
    if "이상" in text:
        return temp >= float(text.split("℃")[0])
    if "~" in text:
        lo, hi = text.split("℃")[0].split("~")
        return float(lo) <= temp <= float(hi)
    return False


def acc_temp_readable(rule: str | None) -> bool:
    """이 문구를 `acc_temp_ok`가 읽을 수 있나 (변환 단계의 경고용)."""
    if not rule:
        return False
    text = rule.replace(" ", "")
    if "모든기온" in text:
        return True
    try:
        if "이하" in text or "이상" in text:
            float(text.split("℃")[0])
            return True
        if "~" in text:
            lo, hi = text.split("℃")[0].split("~")
            float(lo), float(hi)
            return True
    except ValueError:
        return False
    return False


def outer_top_grade(tables: Tables, outfit: Outfit) -> str | None:
    """이 코디의 아우터 × 상의 · 하의 등급 중 **가장 나쁜 것** (T-55).

    02 '아우터 × 상의' · '아우터 × 하의'를 본다. 아우터가 두 겹이면 두 아우터 다 보고,
    상의가 두 겹이면 두 상의 다 본다 — 1차 검수 #30('후드 집업 + 두꺼운 니트')의 후드 집업이
    속 아우터였기 때문이다. 표에 없는 짝은 **판정 없음**(None)이라 지금까지처럼 따뜻함과
    스타일 궁합만 보고 붙인다.
    """
    outers = [p.item.name for p in outfit.pieces if p.slot == "outer"]
    partners = [p.item.name for p in outfit.pieces
                if p.slot in ("top", "dress", "bottom")]
    worst = None
    for one in outers:
        for other in partners:
            grade = tables.outer_top_grade(one, other)
            if grade == "빼기":
                return "빼기"
            if grade and worst is None:
                worst = grade
            elif grade == "가능":
                worst = "가능"
    return worst or outfit.recipe_outer_grade


def add_accessories(tables: Tables, weather: Weather, outfit: Outfit, cands, *,
                    sex: str, wear_hat: bool = True, wear_scarf: bool = True) -> Outfit:
    """소품 · 모자 · 레그웨어를 규칙대로 붙인다 (D-10 · D-11 · T-05 · T-06).

    wear_hat · wear_scarf는 사용자가 끌 수 있는 칸이다 (T-59 · 뷰어 체크박스).
    끄면 그 칸을 아예 붙이지 않는다 — 기온 조건(T-54)과는 별개다.
    """
    pieces = list(outfit.pieces)
    reasons = []
    by_name = {c.item.name: c for c in
               cands.get("acc", []) + cands.get("hat", []) + cands.get("legwear", [])}
    hat_done = False

    # 모자는 한 개만 → 우선순위대로 보고, 붙으면 나머지는 건너뛴다
    names_in_order = sorted(
        tables.acc_rules,
        key=lambda n: (config.HAT_PRIORITY.index(n)
                       if n in config.HAT_PRIORITY else len(config.HAT_PRIORITY)))

    for name in names_in_order:
        rule = tables.acc_rules[name]
        if name not in by_name:
            continue
        if name.startswith("히트텍"):
            continue                                   # D-11: 메시지로만
        item = by_name[name].item
        temp = weather.temp_min
        if not acc_temp_ok(rule["temp_rule"], temp):
            continue

        if item.slot == "모자":
            if not wear_hat:
                continue                                   # T-59: 사용자가 모자를 껐다
            if hat_done and config.ONE_HAT_PER_OUTFIT:
                continue
            if not _hat_allowed(tables, outfit, name, sex):
                continue
            pieces.append(Piece(slot="hat", item=item, optional=True,
                                tier=by_name[name].tier))
            reasons.append(f"{name}: 기온 {rule['temp_rule']} · 스타일 맞음 (D-11)")
            hat_done = True
        elif item.slot == "레그웨어":
            if not _legwear_allowed(outfit, name):
                continue
            pieces.append(Piece(slot="legwear", item=item, tier=by_name[name].tier,
                                optional=config.LEGWEAR_OPTIONAL))
            reasons.append(f"{name}: 스커트 · 원피스에 선택으로 (D-10 · T-05)")
        else:
            optional = name not in config.ALWAYS_ON_ACC
            if name == "장갑" and not config.GLOVES_OPTIONAL:
                optional = False
            if name == config.SCARF_NAME and not wear_scarf:
                continue                               # T-59: 사용자가 목도리를 껐다
            if not outfit.has_outer and name == "목도리":
                continue                               # 02: 아우터를 붙인 한 벌에만
            pieces.append(Piece(slot="acc", item=item, optional=optional,
                                tier=by_name[name].tier))
            reasons.append(f"{name}: 기온 {rule['temp_rule']}"
                           + (" · 선택 (D-11)" if optional else ""))

    if not reasons:
        return outfit
    return outfit.with_pieces(pieces, reasons=reasons)


def _hat_allowed(tables: Tables, outfit: Outfit, name: str, sex: str) -> bool:
    """이 코디에 그 모자를 붙여도 되나.

    볼캡은 포멀 · 댄디에 안 붙이고(D-11), 비니는 02 '신발 · 소품'이 적어 둔
    캐주얼 · 스트릿 · 아메카지에만 붙인다.
    """
    styles = set(tables.styles_for_sex(outfit.styles, sex))
    if name == "볼캡":
        return not (styles & set(config.CAP_BLOCKED_STYLES))     # D-11
    if name == "비니":
        return bool(styles & {"캐주얼", "스트릿", "아메카지"})    # 02 '신발 · 소품'
    return True


def _legwear_allowed(outfit: Outfit, name: str) -> bool:
    """이 코디에 그 레그웨어를 붙여도 되나 (T-05 · D-10).

    스커트 · 원피스에만 붙이고 핫팬츠에는 붙이지 않는다. 니삭스는 미니 스커트에만
    (기장에 따라 어울림이 달라서 — OQ-08).
    """
    bottom = outfit.first("bottom")
    dress = outfit.first("dress")
    if name == "니삭스":
        return bool(bottom and bottom.item.name == "미니 스커트")
    if dress:
        return True
    if bottom is None:
        return False
    if bottom.item.name == "핫팬츠":
        return config.LEGWEAR_FOR_HOTPANTS                        # T-05
    return "스커트" in bottom.item.name


# ------------------------------------------------------------------ 전체

def prefer_outers(outfits: list[Outfit], limit: int) -> list[Outfit]:
    """아우터 가지를 자른다 — 스타일 궁합(OK > 주의) → 기온 1순위 → 표의 ID 순 (T-26).

    기본템은 보지 않는다. 아우터 없는 벌은 맨 앞에 둔다.
    """
    def key(o: Outfit):
        outer = [p for p in o.pieces if p.slot == "outer"]
        if not outer:
            return (0, 0, "")
        return (o.style_caution, max(p.tier for p in outer),
                min(p.item.id for p in outer))

    return sorted(outfits, key=key)[:limit]


def _outer_key(outfit: Outfit) -> tuple:
    """아우터 묶음. 아우터가 없으면 빈 묶음."""
    return tuple(p.item.name for p in outfit.pieces if p.slot == "outer")


def _outside_key(outfit: Outfit) -> tuple:
    """겉 아우터만. 멋 레이어드 가지를 겉 아우터별로 나눌 때 쓴다 (T-33).

    (겉, 속) 쌍으로 나누면 숏패딩 변형끼리 칸을 나눠 가져서 겉 아우터 종류가
    늘지 않는다 — 겨울 울 코트 두 겹이 숏패딩 변형들에 밀린다.
    """
    return tuple(p.item.name for p in outfit.pieces
                 if p.slot == "outer" and p.role != "outer2")


def _top_key(outfit: Outfit) -> tuple:
    """겉 상의 묶음 — 상의 두 겹 가지를 겉 상의별로 나눌 때 쓴다 (T-46)."""
    return tuple(p.item.name for p in outfit.pieces
                 if p.slot == "top" and p.role == "top2")


def _tall_shoe(outfit: Outfit) -> bool:
    """T-131: 목이 있는 신발인가 (01 '신발 목 높이' — 높이 값은 표가 원본이다)."""
    shoe = outfit.first("shoes")
    return bool(shoe) and shoe.item.shoe_height in config.BOOT_LANE_HEIGHTS


def _boot_lane(weather, shapes: list[Outfit], picked: list[Outfit]) -> list[Outfit]:
    """T-131: 추울 때 **목 있는 신발 한 켤레**를 따로 떼어 돌려준다 (0개나 1개).

    `_round_robin_by_outer`는 아우터마다 '1등 신발'만 남기는데, 부츠는 `_prefer`의
    **기본템 수**에서 먼저 져서 1등이 되지 못한다. 그래서 02의 첼시 · 워커 × 긴바지를
    열어도(T-126) 부츠 코디가 **아예 만들어지지 않았다** (6-G ㉢ · 12/19 실험).

    돌려준 줄은 독립 부츠 패스가 **자기 레인**에 쌓는다 — 한 겹 예산(`MAX_OUTFITS_PER_RUN`)을
    같이 쓰면 뒤쪽 조합을 밀어낸다 (멋 레이어드와 같은 T-35 방식).
    """
    if not config.BOOT_LANE_ENABLED or weather.temp_max > config.BOOT_LANE_MAX_TEMP:
        return []
    if any(_tall_shoe(o) for o in picked):
        return []
    extra = next((o for o in shapes if _tall_shoe(o)), None)
    return [extra] if extra is not None else []


def _round_robin_by_outer(outfits: list[Outfit], limit: int, *,
                          key=_outer_key) -> list[Outfit]:
    """조합 안에서 아우터별로 한 개씩 돌아가며 뽑는다 (T-26).

    그냥 자르면 신발 가지가 자리를 다 먹어 조합마다 아우터가 한두 가지만 남는다
    (2~6℃에서 아우터 후보 4개 중 2개만 형태로 만들어졌다).
    """
    buckets: dict[tuple, list[Outfit]] = {}
    for outfit in _prefer(outfits, len(outfits)):
        buckets.setdefault(key(outfit), []).append(outfit)

    out: list[Outfit] = []
    depth = 0
    while len(out) < limit and any(len(v) > depth for v in buckets.values()):
        for key in buckets:
            if len(out) >= limit:
                break
            if len(buckets[key]) > depth:
                out.append(buckets[key][depth])
        depth += 1
    return out


def _prefer(outfits: list[Outfit], limit: int) -> list[Outfit]:
    """'주의'가 적고 2순위가 적고 기본템이 많고 조각이 적은 쪽을 앞에 두고 잘라낸다.

    표에 없는 상한이라 config에 모아 두었다. 자르는 순서는 표의 뜻을 따른다
    (스타일 '주의'는 순위 낮춤 · 2순위는 뒤쪽 순위로 · 기본템은 초보에게 먼저).
    신발 · 아우터의 기본템은 세지 않는다 (T-18 · T-26) — 기본템은 상하의용 개념이고,
    02 '아우터 붙이기' · '신발 · 소품'은 스타일 궁합 표다. 최종 정렬의 'basic'에는
    아우터도 그대로 들어간다 (1순위는 기본템 위주, 2 · 3순위에서 다양성).
    """
    def basic_count(o: Outfit) -> int:
        skip = set()
        if not config.COUNT_BASIC_FOR_SHOES:
            skip.add("shoes")
        if not config.COUNT_BASIC_FOR_OUTER_WHEN_PRUNING:
            skip.add("outer")
        return sum(1 for p in o.pieces if p.item.basic and p.slot not in skip)

    ordered = sorted(outfits, key=lambda o: (
        o.style_caution,
        o.tier2_count,
        -basic_count(o),
        len(o.pieces),
        tuple(p.item.id for p in o.pieces),
    ))
    return ordered[:limit]


def layer_anchor(outfit: Outfit) -> tuple:
    """T-85: 복구 전후에 유지할 상의·하의·원피스와 겉 아우터 구성이다."""
    body = tuple((p.slot, p.role, p.item.name) for p in outfit.pieces
                 if p.slot in ("top", "bottom", "dress"))
    return body, _outside_key(outfit)


def _recovery_shape_key(outfit: Outfit) -> tuple:
    """T-85: 색 입히기 전 형태를 이유 문구와 무관하게 구분한다."""
    return (outfit.pair_id, outfit.style_layered, outfit.top_layer_grade,
            tuple((p.slot, p.role, p.item.id, p.cool, p.optional, p.tier)
                  for p in outfit.pieces))


def _recovery_group_key(outfit: Outfit) -> tuple:
    """T-85: 아우터·신발·소품을 붙이기 전 같은 상하의 가지를 묶는다."""
    return (outfit.pair_id,
            tuple((p.slot, p.role, p.item.id, p.cool, p.optional, p.tier)
                  for p in outfit.pieces
                  if p.slot not in ("outer", "shoes", "acc", "hat", "legwear")))


def _layer_fits_card(tables: Tables, outfit: Outfit, card: str) -> bool:
    """T-85: 표의 태그로 상하의·겉 아우터·속 아우터가 카드에 맞는지 본다."""
    tops = outfit.by_slot("dress") or outfit.by_slot("top")
    if any(p.role == "top2" for p in tops):
        tops = [p for p in tops if p.role == "top2"]
    checked = tops + outfit.by_slot("outer")
    if card not in config.STYLE_SLOT_BOTTOM_FILTER_SKIP:
        checked += outfit.by_slot("bottom")
    return all(card in tables.cards_of_item(p.item) for p in checked)


def recover_inner_layers(tables: Tables, weather: Weather,
                         cands: dict[str, list[Candidate]], *, sex: str,
                         selected: dict[str, Outfit], existing: list[Outfit],
                         wear_hat: bool = True,
                         wear_scarf: bool = True) -> list[Outfit]:
    """T-85: 임시 추천과 같은 옷 구성에서 잘린 속 아우터 후보를 별도 예산으로 복구한다."""
    targets = {card: o for card, o in selected.items()
               if any(p.role == "outer2" and card not in tables.cards_of_item(p.item)
                      for p in o.pieces)}
    if not targets:
        return []
    anchors = {card: layer_anchor(o) for card, o in targets.items()}
    bodies = {anchor[0] for anchor in anchors.values()}
    groups: dict[tuple, dict[tuple, Outfit]] = {}
    for pair in build_pairs(tables, weather, cands, sex=sex):
        variants = _prefer(add_top_layer(tables, weather, pair, cands, sex=sex),
                           config.MAX_TOP_LAYERS_PER_PAIR)
        variants += _prefer(add_overlays(tables, pair, cands, sex=sex),
                            config.MAX_OVERLAYS_PER_PAIR)
        for base in variants:
            if layer_anchor(base)[0] not in bodies:
                continue
            for outer in add_outers(tables, weather, base, cands, sex=sex):
                if not any(p.role == "outer2" for p in outer.pieces):
                    continue
                if tables.excluded_together(outer.item_names) == "X":
                    continue
                if not any(layer_anchor(outer) == anchor
                           and _layer_fits_card(tables, outer, card)
                           for card, anchor in anchors.items()):
                    continue
                groups.setdefault(_recovery_group_key(outer), {}).setdefault(
                    _recovery_shape_key(outer), outer)

    extras: list[Outfit] = []
    for rows in groups.values():
        buckets = [prefer_outers(
            [o for o in rows.values() if layer_anchor(o) == anchors[card]
             and _layer_fits_card(tables, o, card)], len(rows))
            for card in tables.cards_for_sex(sex) if card in anchors]
        outers: list[Outfit] = []
        seen: set[tuple] = set()
        for depth in range(max((len(b) for b in buckets), default=0)):
            for bucket in buckets:
                if depth >= len(bucket):
                    continue
                candidate = bucket[depth]
                identity = _recovery_shape_key(candidate)
                if identity not in seen:
                    seen.add(identity)
                    outers.append(candidate)
            if len(outers) >= config.INNER_LAYER_RECOVERY_MAX_OUTERS_PER_PAIR:
                break
        shapes: list[Outfit] = []
        for outer in outers[:config.INNER_LAYER_RECOVERY_MAX_OUTERS_PER_PAIR]:
            for shod in _prefer(add_shoes(tables, outer, cands, sex=sex),
                                config.MAX_SHOES_PER_PAIR):
                shapes.append(add_accessories(
                    tables, weather, shod, cands, sex=sex,
                    wear_hat=wear_hat, wear_scarf=wear_scarf))
        extras.extend(_round_robin_by_outer(
            shapes, config.INNER_LAYER_RECOVERY_MAX_SHAPES_PER_PAIR))
    extras = _round_robin_by_outer(
        extras, config.INNER_LAYER_RECOVERY_MAX_OUTFITS_PER_RUN,
        key=_recovery_group_key)
    known = {_recovery_shape_key(o) for o in existing}
    # 이미 살아남은 형태를 다시 평가하지 않고, 원래 멋 레이어드 표시도 유지한다.
    return [o.with_pieces(o.pieces, reasons=("카드에 맞는 속 아우터 후보 복구 (T-85)",))
            for o in extras if _recovery_shape_key(o) not in known]


def is_basic_overlay_without_outer(outfit: Outfit) -> bool:
    """아우터 없는 표의 기본 덧입기 전용 상의 조합인가 (T-94)."""
    return (not outfit.has_outer
            and outfit.top_layer_grade in config.TOP_LAYER_FIRST_GRADES
            and any(p.role == "top2" and p.item.layer == "위에" for p in outfit.pieces))


def build_overlay_alternatives(tables: Tables, weather: Weather,
                               cands: dict[str, list[Candidate]], *, sex: str,
                               selected: dict[str, Outfit], wear_hat: bool = True,
                               wear_scarf: bool = True) -> list[Outfit]:
    """대표의 속 상의·하의와 카드에 맞는 기본 덧입기·신발을 대안용으로 보존한다 (T-94)."""
    if weather.outer_need in config.OUTER_NEED_WANTS_OUTER:
        return []
    result = []
    seen = set()
    for card, main in selected.items():
        tops, bottoms = main.by_slot("top"), main.by_slot("bottom")
        if main.winter_recipe or len(tops) != 1 or len(bottoms) != 1:
            continue
        pair = tables.pairs.get(main.pair_id)
        if pair is None:
            continue
        partial = replace(tables, pairs={main.pair_id: pair})
        for body in build_pairs(partial, weather, cands, sex=sex):
            if ([p.item.name for p in body.by_slot("top")] != [tops[0].item.name]
                    or [p.item.name for p in body.by_slot("bottom")] != [bottoms[0].item.name]):
                continue
            for layered in add_top_layer(tables, weather, body, cands, sex=sex):
                if not is_basic_overlay_without_outer(layered):
                    continue
                overlay = next(p for p in layered.pieces if p.role == "top2")
                if card not in tables.cards_of_item(overlay.item):
                    continue
                restricted = dict(cands, shoes=[c for c in cands.get("shoes", ())
                                               if card in tables.cards_of_item(c.item)])
                for shod in add_shoes(tables, layered, restricted, sex=sex):
                    if not shod.by_slot("shoes"):
                        continue
                    shape = add_accessories(tables, weather, shod, cands, sex=sex,
                                            wear_hat=wear_hat, wear_scarf=wear_scarf)
                    key = _recovery_shape_key(shape)
                    if key in seen:
                        continue
                    seen.add(key)
                    result.append(shape.with_pieces(shape.pieces, reasons=(
                        "대표의 속 상의·하의를 유지한 기본 덧입기 대안 후보 보존 (T-94)",)))
                    if len(result) >= config.MAX_OVERLAY_ALTERNATIVE_OUTFITS:
                        return result
    return result


def build_card_layer_alternatives(tables: Tables, weather: Weather,
                                  cands: dict[str, list[Candidate]], *, card: str,
                                  sex: str, wear_hat: bool = True,
                                  wear_scarf: bool = True) -> list[Outfit]:
    """T-104: 기존 표의 카드에 맞는 기본 두 겹을 본선 밖 대안 후보로 보존한다."""
    restricted = dict(cands,
                      outer=[c for c in cands.get('outer', ()) if card in tables.cards_of_item(c.item)],
                      shoes=[c for c in cands.get('shoes', ()) if card in tables.cards_of_item(c.item)])
    result = []
    seen = set()
    for body in build_pairs(tables, weather, cands, sex=sex):
        if body.first('dress') or not body.first('bottom'):
            continue
        if not all(card in tables.cards_of_item(p.item) for p in body.pieces
                   if p.slot in ('top', 'bottom')):
            continue
        # T-104: 일반 두 겹 2개 컷을 거치지 않고 기본·카드 태그부터 확인한다.
        for layered in add_top_layer(tables, weather, body, cands, sex=sex):
            tops = layered.by_slot('top')
            if layered.top_layer_grade not in config.TOP_LAYER_FIRST_GRADES or len(tops) != 2:
                continue
            if not all(card in tables.cards_of_item(p.item) for p in tops):
                continue
            for outer in add_outers(tables, weather, layered, restricted, sex=sex):
                for shod in add_shoes(tables, outer, restricted, sex=sex):
                    shape = add_accessories(tables, weather, shod, restricted, sex=sex,
                                            wear_hat=wear_hat, wear_scarf=wear_scarf)
                    key = tuple((p.slot, p.item.name, p.role, p.cool, p.tier, p.optional)
                                for p in shape.pieces)
                    if key in seen:
                        continue
                    seen.add(key)
                    result.append(shape.with_pieces(shape.pieces, reasons=(
                        f"{card} 기본 상의 두 겹을 별도 대안 후보로 보존 (T-104)",)))

    def group_key(outfit: Outfit) -> tuple:
        """조합·겉 상의·겉 아우터가 별도 후보 예산을 나누어 쓰게 한다 (T-104)."""
        return outfit.pair_id, _top_key(outfit), _outside_key(outfit)

    return _round_robin_by_outer(result, config.MAX_PREPPY_LAYER_ALTERNATIVE_OUTFITS,
                                key=group_key)


def build_card_outer_outfits(tables: Tables, weather: Weather,
                             cands: dict[str, list[Candidate]], *, card: str,
                             sex: str, for_main: bool = False,
                             wear_hat: bool = True, wear_scarf: bool = True) -> list[Outfit]:
    """T-107: 표가 연결한 아우터를 카드별 별도 예산에 보존한다."""
    names = {i.name for i in tables.items.values() if i.slot == '아우터'
             and (i.main_outer_card == card if for_main else i.alternative_card == card)}
    if not names:
        return []
    pairs = {key: row for key, row in tables.pairs.items()
             if row['top'] in tables.items and row.get('bottom') in tables.items
             and all(card in tables.cards_of_item(tables.items[name])
                     for name in (row['top'], row['bottom']))}
    partial = replace(tables, pairs=pairs,
                      top_layer=tuple(r for r in tables.top_layer
                                      if r['grade'] in config.TOP_LAYER_FIRST_GRADES))
    restricted = {slot: [c for c in rows if not c.item.recipe_only or c.item.name in names
                         or (not for_main and c.item.alternative_card == card)]
                  for slot, rows in cands.items()}
    restricted['outer'] = [c for c in restricted.get('outer', ()) if c.item.name in names]
    restricted['shoes'] = [c for c in restricted.get('shoes', ())
                           if card in tables.cards_of_item(c.item)]
    if not restricted['outer']:
        return []
    shapes = _build_standard(partial, weather, restricted, sex=sex,
                             wear_hat=wear_hat, wear_scarf=wear_scarf)
    shapes += build_card_layer_alternatives(partial, weather, restricted, card=card, sex=sex,
                                            wear_hat=wear_hat, wear_scarf=wear_scarf)
    unique, seen = [], set()
    for shape in shapes:
        if not any(p.slot == 'outer' and p.item.name in names for p in shape.pieces):
            continue
        key = tuple((p.slot, p.item.name, p.role, p.cool, p.tier, p.optional)
                    for p in shape.pieces)
        if key in seen:
            continue
        seen.add(key)
        unique.append(shape.with_pieces(shape.pieces, reasons=(
            f"01 {card} 연결 아우터를 별도 후보로 보존 (T-107)",)))

    def group_key(outfit: Outfit) -> tuple:
        """짝·겉 상의·겉 아우터가 후보 예산을 나눈다(T-107)."""
        return outfit.pair_id, _top_key(outfit), _outside_key(outfit)

    return _round_robin_by_outer(unique, config.MAX_CARD_OUTER_OUTFITS, key=group_key)


def build_item_alternatives(tables: Tables, weather: Weather,
                            cands: dict[str, list[Candidate]], *, card: str,
                            sex: str, wear_hat: bool = True,
                            wear_scarf: bool = True) -> list[Outfit]:
    """T-105: 표가 카드에 연결한 전용 아이템의 새 짝을 별도 대안 예산으로 만든다."""
    names = {i.name for i in tables.items.values()
             if i.alternative_card == card and i.slot != '아우터'}
    if not names:
        return []
    pairs = {key: row for key, row in tables.pairs.items()
             if row['top'] in names or row['bottom'] in names}
    # T-106: 이 경로는 기본 두 겹만 보존한다. 일반 생성에서 가능한 두 겹을 섞지 않는다.
    partial = replace(tables, pairs=pairs,
                      top_layer=tuple(r for r in tables.top_layer
                                      if r['grade'] in config.TOP_LAYER_FIRST_GRADES))
    restricted = {slot: [c for c in rows if not c.item.recipe_only or c.item.name in names]
                  for slot, rows in cands.items()}
    for slot in ('outer', 'shoes'):
        restricted[slot] = [c for c in restricted.get(slot, ())
                            if card in tables.cards_of_item(c.item)]
    shapes = _build_standard(partial, weather, restricted, sex=sex,
                             wear_hat=wear_hat, wear_scarf=wear_scarf)
    shapes += build_card_layer_alternatives(partial, weather, restricted, card=card, sex=sex,
                                            wear_hat=wear_hat, wear_scarf=wear_scarf)
    unique = []
    seen = set()
    for shape in shapes:
        if not any(p.item.name in names for p in shape.pieces):
            continue
        key = tuple((p.slot, p.item.name, p.role, p.cool, p.tier, p.optional)
                    for p in shape.pieces)
        if key in seen:
            continue
        seen.add(key)
        unique.append(shape.with_pieces(shape.pieces, reasons=(
            f"01 대안 전용 카드 {card}: 새 아이템의 조합을 별도 후보로 보존 (T-105)",)))

    def group_key(outfit: Outfit) -> tuple:
        """새 조합·겉 상의·겉 아우터가 별도 후보 예산을 나눠 쓴다 (T-105)."""
        return outfit.pair_id, _top_key(outfit), _outside_key(outfit)

    return _round_robin_by_outer(unique, config.MAX_ITEM_ALTERNATIVE_OUTFITS, key=group_key)


def build_additional(tables: Tables, weather: Weather, cands: dict[str, list[Candidate]], *,
                     sex: str, wear_hat: bool = True, wear_scarf: bool = True) -> list[Outfit]:
    """T-93: 표에 명시된 완성 코디만 기존 후보 밖의 별도 목록으로 만든다."""
    result = []
    seen = set()
    for recipe in tables.additional_outfits:
        if recipe['pair_grade'] == '빼기' or recipe['outer_grade'] == '빼기':
            continue
        pair = tables.pairs.get(recipe['pair_id'])
        if pair is None:
            continue
        restricted = dict(cands)
        restricted['outer'] = [c for c in cands.get('outer', [])
                               if c.item.name == recipe['outer']]
        restricted['shoes'] = [c for c in cands.get('shoes', [])
                               if c.item.name == recipe['shoes']]
        if not restricted['outer'] or not restricted['shoes']:
            continue
        partial = replace(tables, pairs={recipe['pair_id']: pair})
        for body in build_pairs(partial, weather, restricted, sex=sex):
            for with_outer in add_outers(tables, weather, body, restricted, sex=sex):
                if len(with_outer.by_slot('outer')) != 1:
                    continue
                for shape in add_shoes(tables, with_outer, restricted, sex=sex):
                    if not shape.by_slot('shoes'):
                        continue
                    if not all(recipe['card'] in tables.cards_of_item(p.item)
                               for p in shape.pieces if p.slot in ('top', 'bottom', 'outer', 'shoes')):
                        continue
                    shape = replace(shape, pair_grade=recipe['pair_grade'],
                                    recipe_id=recipe['id'], recipe_card=recipe['card'],
                                    recipe_outer_grade=recipe['outer_grade'],
                                    winter_recipe=recipe['winter'],
                                    reasons=shape.reasons + (
                                        f"02 추가 코디 {recipe['id']}: {recipe['reason']} (T-93)",
                                        f"완성 코디 등급 {recipe['pair_grade']} · 아우터 {recipe['outer_grade']} (T-93)",))
                    if outer_top_grade(tables, shape) == '빼기':
                        continue
                    shape = add_accessories(tables, weather, shape, cands, sex=sex,
                                            wear_hat=wear_hat, wear_scarf=wear_scarf)
                    key = (recipe['card'], _recovery_shape_key(shape))
                    if key in seen:
                        continue
                    seen.add(key)
                    result.append(shape)
                    if len(result) >= config.MAX_ADDITIONAL_OUTFITS:
                        return result
    return result


def build(tables: Tables, weather: Weather, cands: dict[str, list[Candidate]], *,
          sex: str, wear_hat: bool = True, wear_scarf: bool = True) -> list[Outfit]:
    """일반 형태를 보존하고 01에 표시된 새 아이템 형태를 별도 예산으로 더한다 (T-86)."""
    marked = {i.name for i in tables.items.values() if i.separate_budget}
    if not marked:
        return _build_standard(tables, weather, cands, sex=sex,
                               wear_hat=wear_hat, wear_scarf=wear_scarf)
    regular_pairs = {key: row for key, row in tables.pairs.items()
                     if row['top'] not in marked and row.get('bottom') not in marked}
    extra_pairs = {key: row for key, row in tables.pairs.items() if key not in regular_pairs}
    regular_items = {name: item for name, item in tables.items.items() if name not in marked}
    regular_tables = replace(tables, pairs=regular_pairs, items=regular_items,
                             items_by_id={i.id: i for i in regular_items.values()})
    regular_cands = {slot: [c for c in rows if c.item.name not in marked]
                     for slot, rows in cands.items()}
    regular = _build_standard(regular_tables, weather, regular_cands, sex=sex,
                              wear_hat=wear_hat, wear_scarf=wear_scarf)
    extra = _build_standard(replace(tables, pairs=extra_pairs), weather, cands, sex=sex,
                            wear_hat=wear_hat, wear_scarf=wear_scarf, recover_boots=False)
    extra = _round_robin_by_outer(extra, config.SEPARATE_ITEM_MAX_OUTFITS_PER_RUN,
                                  key=lambda o: o.pair_id)
    return regular + [replace(o, reasons=o.reasons + ('01 별도 후보 예산 (T-86)',))
                      for o in extra]


@dataclass(frozen=True)
class _BootBranch:
    """T-137: 일반 순회에서 이미 만든 가지와 선택 결과를 부츠 패스에 전달한다."""

    pair: Outfit
    shapes: list[Outfit]
    picked: list[Outfit]
    outers: list[Outfit]


def _build_boot_lane(tables: Tables, weather: Weather,
                     cands: dict[str, list[Candidate]], *, pairs: list[Outfit],
                     visited: list[_BootBranch], existing: list[Outfit], sex: str,
                     recover_boots: bool, wear_hat: bool, wear_scarf: bool) -> list[Outfit]:
    """T-137: 기존 부츠 레인을 보존하고 남은 일반 경로 예산만 독립 순회로 채운다."""
    limit = config.BOOT_LANE_MAX_OUTFITS_PER_RUN
    if (not config.BOOT_LANE_ENABLED or weather.temp_max > config.BOOT_LANE_MAX_TEMP
            or limit <= 0):
        return []
    booted: list[Outfit] = []
    covered: set[tuple] = set()
    for branch in visited:
        legacy = _boot_lane(weather, branch.shapes, branch.picked)
        if legacy:
            booted.extend(legacy)
            covered.add(_recovery_group_key(branch.pair))
            if len(booted) >= limit:
                return booted[:limit]
    # T-86은 새 복구를 섞지 않아 기존 후보 목록과 200형태 분배를 유지한다.
    if not recover_boots:
        return booted
    boots = dict(cands, shoes=[c for c in cands.get("shoes", ())
                               if c.item.shoe_height in config.BOOT_LANE_HEIGHTS])
    if not boots["shoes"]:
        return booted
    cached = {_recovery_group_key(b.pair): b for b in visited}
    known = {_recovery_shape_key(o) for o in existing + booted}
    kept_boots = {_recovery_group_key(b.pair) for b in visited
                  if any(_tall_shoe(o) and _recovery_shape_key(o) in known
                         for o in b.picked)}
    for pair in pairs:
        key = _recovery_group_key(pair)
        if key in covered or key in kept_boots:
            continue
        branch = cached.get(key)
        if branch is not None:
            outers = branch.outers
        else:
            outers = []
            for overlay in _prefer(add_overlays(tables, pair, cands, sex=sex),
                                    config.MAX_OVERLAYS_PER_PAIR):
                got = add_outers(tables, weather, overlay, cands, sex=sex)
                outers.extend(prefer_outers([o for o in got if not o.style_layered],
                                            config.MAX_OUTERS_PER_PAIR))
        shapes = []
        for outer in outers:
            # 일반 신발 컷은 유지하고 부츠 후보 안에서도 같은 궁합·금지 검사를 거친다.
            for shod in _prefer(add_shoes(tables, outer, boots, sex=sex),
                                config.MAX_SHOES_PER_PAIR):
                if _tall_shoe(shod):
                    shape = add_accessories(tables, weather, shod, cands, sex=sex,
                                            wear_hat=wear_hat, wear_scarf=wear_scarf)
                    if _recovery_shape_key(shape) not in known:
                        shapes.append(shape)
        extra = _boot_lane(weather, shapes, [])
        if extra:
            shape = extra[0]
            known.add(_recovery_shape_key(shape))
            booted.append(shape.with_pieces(shape.pieces, reasons=(
                "일반 후보 밖에서 부츠 후보 보존 (T-131 · T-137)",)))
            if len(booted) >= limit:
                break
    return booted


def _build_standard(tables: Tables, weather: Weather, cands: dict[str, list[Candidate]], *,
                    sex: str, wear_hat: bool = True, wear_scarf: bool = True,
                    recover_boots: bool = True) -> list[Outfit]:
    """2~4단계를 이어 붙인 한 벌 목록 (색은 아직 없다).

    상하의 조합마다 형태를 같은 수만큼 만든다 — 한 조합이 가지를 다 써 버리면
    뒤쪽 조합이 추천에 아예 못 올라온다.

    **멋 레이어드(T-33)는 가지 예산을 따로 쓴다** (T-35). 한 겹과 같은 칸을 나눠 쓰면
    두 겹 후보가 `prefer_outers`(3) · `_round_robin_by_outer`(8) · `MAX_OUTFITS_PER_RUN`
    에서 자리를 다퉈, 살아남는 한 겹 · 덧입기 형태가 달라지고 1순위까지 바뀐다
    (상황 30개에서 1순위 4줄). 예산을 떼면 한 겹 쪽 형태 목록은 T-33을 끈 것과 같다.
    """
    plain: list[Outfit] = []
    visited: list[_BootBranch] = []
    cache_boots = (config.BOOT_LANE_ENABLED
                   and weather.temp_max <= config.BOOT_LANE_MAX_TEMP
                   and config.BOOT_LANE_MAX_OUTFITS_PER_RUN > 0)
    styled: list[Outfit] = []
    topped: list[Outfit] = []
    pairs = build_pairs(tables, weather, cands, sex=sex)
    for pair in pairs:
        overlays = _prefer(add_overlays(tables, pair, cands, sex=sex),
                           config.MAX_OVERLAYS_PER_PAIR)
        # T-46: 상의 두 겹도 가지 예산을 따로 쓴다 (한 장짜리를 밀어내지 않게)
        top_layers = _prefer(add_top_layer(tables, weather, pair, cands, sex=sex),
                             config.MAX_TOP_LAYERS_PER_PAIR)
        shapes: list[Outfit] = []
        styled_shapes: list[Outfit] = []
        topped_shapes: list[Outfit] = []
        plain_outers: list[Outfit] = []
        for with_overlay in top_layers:
            got = add_outers(tables, weather, with_overlay, cands, sex=sex)
            for with_outer in prefer_outers(got, config.MAX_OUTERS_PER_PAIR):
                for with_shoes in _prefer(
                        add_shoes(tables, with_outer, cands, sex=sex),
                        config.MAX_SHOES_PER_PAIR):
                    topped_shapes.append(
                        add_accessories(tables, weather, with_shoes, cands, sex=sex,
                                        wear_hat=wear_hat, wear_scarf=wear_scarf))
        for with_overlay in overlays:
            got = add_outers(tables, weather, with_overlay, cands, sex=sex)
            # 한 겹 · 따뜻함 때문에 필요한 두 겹: 지금 그대로 (상한 · 순서 안 바꿈)
            lanes = [(prefer_outers([o for o in got if not o.style_layered],
                                    config.MAX_OUTERS_PER_PAIR), shapes)]
            # 멋 레이어드: 따로 뗀 예산 안에서 겉 아우터별로 돌아가며 (T-35)
            lanes.append((_round_robin_by_outer(
                [o for o in got if o.style_layered],
                config.MAX_STYLE_LAYER_OUTERS_PER_PAIR,
                key=_outside_key), styled_shapes))
            for outers, into in lanes:
                if cache_boots and into is shapes:
                    plain_outers.extend(outers)
                for with_outer in outers:
                    for with_shoes in _prefer(
                            add_shoes(tables, with_outer, cands, sex=sex),
                            config.MAX_SHOES_PER_PAIR):
                        into.append(
                            add_accessories(tables, weather, with_shoes, cands, sex=sex,
                                        wear_hat=wear_hat, wear_scarf=wear_scarf))
        one_layer = _round_robin_by_outer(shapes, config.MAX_SHAPES_PER_PAIR)
        plain.extend(one_layer)
        if cache_boots:
            visited.append(_BootBranch(pair, shapes, one_layer, plain_outers))
        styled.extend(_round_robin_by_outer(
            styled_shapes, config.MAX_STYLE_LAYER_SHAPES_PER_PAIR,
            key=_outside_key))
        topped.extend(_round_robin_by_outer(
            topped_shapes, config.MAX_TOP_LAYER_SHAPES_PER_PAIR, key=_top_key))
        # 전체 상한도 한 겹 쪽으로만 센다 — 레이어드가 뒤쪽 조합을 밀어내지 않는다
        if len(plain) >= config.MAX_OUTFITS_PER_RUN:
            break
    plain = plain[:config.MAX_OUTFITS_PER_RUN]
    styled = styled[:config.MAX_STYLE_LAYER_OUTFITS_PER_RUN]
    topped = topped[:config.MAX_TOP_LAYER_OUTFITS_PER_RUN]
    booted = _build_boot_lane(tables, weather, cands, pairs=pairs, visited=visited,
                              existing=plain + styled + topped, sex=sex,
                              recover_boots=recover_boots,
                              wear_hat=wear_hat, wear_scarf=wear_scarf)
    return plain + booted + styled + topped


def hood_parts(outfit: Outfit) -> tuple[tuple[Piece, ...], tuple[Piece, ...]]:
    """T-98: 표로 확인한 고정 후드와 상품별 후드 조각을 각각 돌려준다."""
    clothes = [p for p in outfit.pieces if not p.optional and p.slot in ('top', 'outer')]
    return (tuple(p for p in clothes if p.item.hood_type == config.HOOD_FIXED),
            tuple(p for p in clothes if p.item.hood_type == config.HOOD_VARIABLE))


def fixed_hoods_conflict(outfit: Outfit) -> bool:
    """T-98: 분류된 고정 후드 두 벌이 겹치면 후보 부족과 무관하게 제외한다."""
    fixed, _ = hood_parts(outfit)
    return len(fixed) > 1


def hood_overlap_targets(outfit: Outfit) -> tuple[str, ...]:
    """T-98: 겹침 가능성이 있어 안내할 상품별 아이템을 돌려준다."""
    fixed, variable = hood_parts(outfit)
    if variable and (fixed or len(variable) > 1):
        return tuple(p.item.name for p in variable)
    return ()


def add_base_tee(tables: Tables, weather: Weather, outfit: Outfit, *,
                 sex: str) -> tuple[Outfit, float]:
    """T-97: 표의 기본 속티를 한 번 보완하고 실제 새로 추가한 clo를 돌려준다."""
    if any(p.role == config.BASE_TEE_ROLE for p in outfit.pieces):
        return outfit, 0.0
    tops = outfit.by_slot('top')
    target = next((p for p in tops if p.item.base_tee
                   and (p.item.base_tee_when == config.BASE_TEE_ALWAYS
                        or p.item.base_tee_when == config.BASE_TEE_LAYERED
                        and p.role == 'top2'
                        or p.item.base_tee_when == config.BASE_TEE_SINGLE
                        and len(tops) == 1)), None)
    if target is None:
        return outfit, 0.0
    base = tables.items[target.item.base_tee]
    if candidates.wearable(base, sex=sex, wet=weather.wet) is not None:
        raise ValueError('기본 속티가 성별·비·추천 사용 조건을 충족하지 않는다')
    if weather.temp_max > base.temp_max + tables.params['tier2_hotter']:
        raise ValueError('기본 속티의 최고 기온을 벗어났다')
    pieces = list(outfit.pieces)
    colors = list(outfit.colors)
    if len(colors) != len(pieces):
        raise ValueError('기본 속티 보완은 색 결정 뒤에 실행한다')
    inner_index = (next((i for i, p in enumerate(pieces)
                         if p.slot == 'top' and p.role != 'top2'), None)
                   if target.item.base_tee_when == config.BASE_TEE_LAYERED else None)
    added_clo = 0.0
    if inner_index is not None:
        previous = pieces[inner_index]
        item = previous.item if previous.item.keep_as_base_tee else base
        pieces[inner_index] = replace(previous, slot='inner', item=item,
                                     role=config.BASE_TEE_ROLE,
                                     cool=previous.cool if previous.item.keep_as_base_tee else False)
        colors[inner_index] = target.item.base_tee_color
    else:
        piece = Piece(slot='inner', item=base, role=config.BASE_TEE_ROLE)
        pieces.append(piece)
        colors.append(target.item.base_tee_color)
        added_clo = piece.clo
    completed = replace(outfit, pieces=tuple(pieces), colors=tuple(colors),
                        reasons=outfit.reasons + ('01 기본 속티: 선택 뒤 필수 이너 보완 (T-97)',))
    if tables.excluded_together(completed.item_names) == 'X':
        raise ValueError('기본 속티를 포함한 조합이 X다')
    return completed, added_clo
