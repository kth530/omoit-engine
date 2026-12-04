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

        top = by_name.get(pair["top"])
        if top is None:
            continue
        if pair["kind"] == "원피스":
            pieces = [Piece(slot="dress", item=top.item, cool=top.cool, tier=top.tier)]
            bottom = None
        else:
            bottom = by_name.get(pair["bottom"])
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
    return out[:config.MAX_PAIRS_PER_RUN]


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
    """덧입기(니트 베스트 · 뷔스티에)와 이너(경량 패딩 베스트) — '아우터 붙이기' 표의 칸 열."""
    results = [outfit]
    if outfit.first("dress") and outfit.first("dress").item.name in config.DRESS_WITHOUT_INNER:
        return results   # T-11: 뷔스티에 원피스는 이너 없이

    names = set(outfit.item_names)
    pool = {c.item.name: c for c in
            cands.get("top", []) + cands.get("inner", []) + cands.get("dress", [])}
    for name, entry in tables.outer_fit.items():
        kind = entry["slot_kind"]
        if not (kind.startswith("덧입기") or kind.startswith("이너")):
            continue
        cand = pool.get(name)
        if cand is None or name in names:
            continue
        fit = _fit_for(tables, entry, outfit.styles, sex)
        if fit in (None, "X"):
            continue
        slot = "inner" if kind.startswith("이너") else "top"
        if slot == "top" and outfit.first("dress"):
            continue
        pieces = list(outfit.pieces) + [
            Piece(slot=slot, item=cand.item, cool=cand.cool, tier=cand.tier,
                  role="over" if kind.startswith("덧입기") else "")]
        results.append(replace(
            outfit.with_pieces(pieces, reasons=(f"{name}: 덧입기 · 이너로 {fit}",)),
            style_caution=outfit.style_caution + (1 if fit == "주의" else 0)))
    return results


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
        pieces = list(outfit.pieces) + [
            Piece(slot="shoes", item=cand.item, tier=cand.tier)]
        built = replace(
            outfit.with_pieces(pieces, reasons=(f"신발 {cand.item.name}: 스타일 {fit}",)),
            style_caution=outfit.style_caution + (1 if fit == "주의" else 0))
        rank = config.SHOE_FIT_ORDER.index(fit) if fit in config.SHOE_FIT_ORDER else 9
        scored.append((rank, cand.item.id, built))

    scored.sort(key=lambda row: (row[0], row[1]))
    out = [row[2] for row in scored[:config.MAX_SHOES_PER_PAIR]]
    return out or [outfit]


def _acc_temp_ok(rule: str | None, temp: float) -> bool:
    """'8℃ 이하' · '4℃ 이하' · '11℃ 이하' · '9~19℃' · '모든 기온' 같은 문구를 읽는다."""
    if not rule:
        return False
    text = rule.replace(" ", "")
    if "모든기온" in text:
        return True
    if "이하" in text:
        return temp <= float(text.split("℃")[0])
    if "~" in text:
        lo, hi = text.split("℃")[0].split("~")
        return float(lo) <= temp <= float(hi)
    return False


def add_accessories(tables: Tables, weather: Weather, outfit: Outfit, cands, *,
                    sex: str) -> Outfit:
    """소품 · 모자 · 레그웨어를 규칙대로 붙인다 (D-10 · D-11 · T-05 · T-06)."""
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
        if not _acc_temp_ok(rule["temp_rule"], temp):
            continue

        if item.slot == "모자":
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


def build(tables: Tables, weather: Weather, cands: dict[str, list[Candidate]], *,
          sex: str) -> list[Outfit]:
    """2~4단계를 이어 붙인 한 벌 목록 (색은 아직 없다).

    상하의 조합마다 형태를 같은 수만큼 만든다 — 한 조합이 가지를 다 써 버리면
    뒤쪽 조합이 추천에 아예 못 올라온다.

    **멋 레이어드(T-33)는 가지 예산을 따로 쓴다** (T-35). 한 겹과 같은 칸을 나눠 쓰면
    두 겹 후보가 `prefer_outers`(3) · `_round_robin_by_outer`(8) · `MAX_OUTFITS_PER_RUN`
    에서 자리를 다퉈, 살아남는 한 겹 · 덧입기 형태가 달라지고 1순위까지 바뀐다
    (상황 30개에서 1순위 4줄). 예산을 떼면 한 겹 쪽 형태 목록은 T-33을 끈 것과 같다.
    """
    plain: list[Outfit] = []
    styled: list[Outfit] = []
    for pair in build_pairs(tables, weather, cands, sex=sex):
        overlays = _prefer(add_overlays(tables, pair, cands, sex=sex),
                           config.MAX_OVERLAYS_PER_PAIR)
        shapes: list[Outfit] = []
        styled_shapes: list[Outfit] = []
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
                for with_outer in outers:
                    for with_shoes in _prefer(
                            add_shoes(tables, with_outer, cands, sex=sex),
                            config.MAX_SHOES_PER_PAIR):
                        into.append(
                            add_accessories(tables, weather, with_shoes, cands, sex=sex))
        plain.extend(_round_robin_by_outer(shapes, config.MAX_SHAPES_PER_PAIR))
        styled.extend(_round_robin_by_outer(
            styled_shapes, config.MAX_STYLE_LAYER_SHAPES_PER_PAIR,
            key=_outside_key))
        # 전체 상한도 한 겹 쪽으로만 센다 — 멋 레이어드가 뒤쪽 조합을 밀어내지 않는다
        if len(plain) >= config.MAX_OUTFITS_PER_RUN:
            break
    return (plain[:config.MAX_OUTFITS_PER_RUN]
            + styled[:config.MAX_STYLE_LAYER_OUTFITS_PER_RUN])
