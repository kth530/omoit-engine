"""0~7단계를 잇는 함수. 입력(날씨 + 사용자) → 자리 3개 (스타일 하나씩).

같은 입력이면 항상 같은 결과다 (AGENTS 7번) — 네트워크 · 랜덤 · 현재 시각을 쓰지 않는다.
결과에는 추천 이유와 rank_key를 함께 담아, 왜 그 순서인지 검수에서 바로 볼 수 있게 한다.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, replace
from itertools import product

from . import candidates, color as color_mod, config, outfit as outfit_mod, rank, warmth as warmth_mod, weather as weather_mod
from .load import Item, Tables, load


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
    enable_point: bool = config.POINT_DEFAULT_ENABLED  # T-116: 기본 포인트 OFF (23색 베이스 룩)
    point_slots: tuple[str, ...] | None = None  # T-115 · T-116: None=자동(ON시), ()=없음, ("hat",)/("hat","shoes") 등 지정
    wear_hat: bool = config.WEAR_HAT_DEFAULT      # T-59: 모자를 쓸까
    wear_scarf: bool = config.WEAR_SCARF_DEFAULT  # T-59: 목도리를 할까
    season: str | None = None                     # 선택 계절 명시 ("봄" · "여름" · "가을" · "겨울", T-122)

    def snapshot(self) -> dict:
        """로그 · 검수에 그대로 담을 수 있는 입력 스냅샷 (PRODUCT 6장 '로그 설계')."""
        snap = {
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
        if self.season is not None:
            snap["season"] = self.season
        return snap


_UNSET = object()


def recommend(request: Request, tables: Tables | None = None, *,
              enable_point: bool | object = _UNSET,
              point_slots: tuple[str, ...] | None | object = _UNSET,
              alternatives_per_card: int = 0) -> dict:
    """추천 1회 = 자리 3개 묶음 (engine-design 2장의 출력 모양).

    자리마다 스타일 하나를 맡는다 (T-59). 사용자가 고른 스타일이 앞자리에 앉고,
    남은 자리는 그날 후보가 많고 서로 먼 스타일로 채운다.
    기본은 포인트 OFF(`enable_point=False`)이며, `enable_point=True` 또는 비어 있지 않은
    `point_slots`를 주면 기본 룩 3장을 먼저 확정한 뒤 대상 슬롯에만 포인트 색을 덮어쓴다 (T-115 · T-116 · T-118).
    T-87: alternatives_per_card를 주면 대표를 유지하고 카드별 대안 묶음을 추가한다.
    """
    eff_enable_point = request.enable_point if enable_point is _UNSET else bool(enable_point)
    eff_point_slots = request.point_slots if point_slots is _UNSET else point_slots
    slots = eff_point_slots if eff_enable_point or eff_point_slots else ()
    return recommend_point_variants(
        request, tables, point_slots=(slots,), alternatives_per_card=alternatives_per_card,
    )[0]


def recommend_point_variants(request: Request, tables: Tables | None = None, *,
                             point_slots: tuple[tuple[str, ...] | None, ...],
                             alternatives_per_card: int = 0) -> list[dict]:
    """같은 기본 코디·대안에서 포인트 옵션별 독립 응답을 입력 순서대로 돌려준다.

    각 옵션은 ()면 OFF, None이면 자동 ON, 슬롯 튜플이면 수동 지정이다 (T-115 · T-118).
    """
    if (type(alternatives_per_card) is not int
            or not 0 <= alternatives_per_card <= config.MAX_ALTERNATIVES_PER_CARD):
        raise ValueError(f"alternatives_per_card는 0~{config.MAX_ALTERNATIVES_PER_CARD} 정수여야 한다")
    if not point_slots:
        return []
    tables = tables or load()
    weather = weather_mod.read(
        tables, temp_min=request.temp_min, temp_max=request.temp_max, wet=request.wet)
    # 한파면 M9(롱패딩 안내)가 여기 들어 있다 — 롱패딩을 코디 후보에서 뺐기 때문 (T-27)
    base_messages = weather_mod.messages(tables, weather)

    all_cands = candidates.collect_with_legwear(tables, weather, sex=request.sex,
                                              include_recipe_only=True)
    # T-93: 새 겨울 아이템이 기존 대표·자동 카드의 후보 공급량을 바꾸지 않는다.
    cands = {slot: [c for c in rows if not c.item.recipe_only]
             for slot, rows in all_cands.items()}
    shapes = outfit_mod.build(tables, weather, cands, sex=request.sex,
                              wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)

    # T-59: 자리에 앉힐 스타일. 끄면 예전처럼 한 줄 정렬의 1 · 2 · 3위가 된다
    slot_styles = (rank.choose_slot_styles(tables, cands, sex=request.sex,
                                           picked=request.styles, weather=weather)
                   if config.STYLE_SLOTS else ())

    scored = _score_shapes(tables, request, weather, shapes)

    chosen, extra = _pick_style_cards(tables, request, weather, cands, shapes,
                                      scored, slot_styles)
    additional = []
    if alternatives_per_card or request.styles:
        additions = outfit_mod.build_additional(
            tables, weather, all_cands, sex=request.sex,
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        additional = _score_shapes(tables, request, weather, additions)
        cold_pools = _cold_requested_pools(tables, request, weather, additional)
        if cold_pools:
            cold_styles = list(slot_styles)
            requested = list(dict.fromkeys(tables.card_of(s) for s in request.styles))
            if len(requested) == 1:
                cold_styles[0] = requested[0]
            else:
                preferred = [s for s in requested if s in cold_pools or s in slot_styles]
                cold_styles = (preferred + [s for s in slot_styles if s not in preferred])[:config.OUTFIT_COUNT]
            cold_styles = tuple(cold_styles)
            # T-93: 겨울 카드 외에는 이미 선택·검수한 대표를 고정한다.
            pools = {s.slot_style: [s] for s in chosen if s.slot_style not in cold_pools}
            pools.update(cold_pools)
            proposed = rank.pick(scored, weather, slot_styles=cold_styles,
                                 claim_order=rank.claim_order(tables, cands, cold_styles),
                                 card_pools=pools)
            if (len(proposed) == config.OUTFIT_COUNT
                    and all(s.warmth.outdoor == s.warmth.indoor == warmth_mod.OK
                            for s in proposed)
                    and all(s.outfit.winter_recipe for s in proposed
                            if s.slot_style in cold_pools)):
                chosen = [replace(s, reasons=s.reasons + (
                    "선호 겨울 카드: 검증된 겨울 코디로 조건부 허용 (T-93)",))
                          if s.slot_style in cold_pools else s for s in proposed]
                slot_styles = cold_styles
    selection_reasons = []
    # T-89: 기존 세 장을 품질 기준으로 삼고 표 순서대로 마지막 카드만 검토한다.
    if not request.styles and config.STYLE_SLOTS and tables.default_card_candidates:
        baseline = chosen
        for proposed_styles in rank.default_slot_options(
                tables, slot_styles, sex=request.sex, weather=weather):
            proposed, proposed_extra = _pick_style_cards(
                tables, request, weather, cands, shapes, scored, proposed_styles)
            rejected = rank.default_card_rejections(tables, proposed, baseline)
            card = proposed_styles[-1]
            if rejected:
                selection_reasons.append(
                    f"02 스타일 묶음 기본 후보 {card} 탈락 (T-89): " + " / ".join(rejected))
                continue
            chosen, extra, slot_styles = proposed, proposed_extra, proposed_styles
            selection_reasons.append(f"02 스타일 묶음 기본 후보 {card} 채택 (T-89)")
            break
        else:
            selection_reasons.append("기본 후보를 채택하지 못해 기존 카드·코디 유지 (T-89)")
        chosen = [replace(s, reasons=s.reasons + tuple(selection_reasons)) for s in chosen]
    # T-107: 카드 결정은 고정하고 표가 지정한 대표 아우터 후보만 뒤에서 보강한다.
    if config.CARD_OUTER_REFINEMENT_ENABLED:
        chosen = _refine_card_outers(tables, request, weather, all_cands, scored, chosen, slot_styles)
    if config.CARD_TOP_REFINEMENT_ENABLED:
        chosen = _refine_card_tops(tables, request, weather, all_cands, scored, chosen, slot_styles)
    # T-97: 기존 대표·대안을 먼저 고르고 출력 직전에만 기본 속티를 보완한다.
    completed_chosen = [_complete_base_tee(tables, request, weather, s) for s in chosen]
    # T-102: 대안 비교용 대표는 유지하고 출력할 대표 신발만 따로 검토한다.
    display_chosen = _diversify_shoes(tables, request, weather, [
        _complete_shoes(tables, request, weather, s) for s in completed_chosen])
    display_chosen = _choose_shoe_details(tables, request, weather, display_chosen)
    shared = {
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
    }
    eff_pc = request.personal_color if config.ENABLE_PERSONAL_COLOR else "모름"
    season = color_mod.season_for_temp(weather.temp_min)
    variants: list[dict] = []
    for slots in point_slots:
        displayed = display_chosen
        # T-118 · T-121: 같은 기본 룩에서 옵션마다 대표의 포인트 색만 덮어쓴다.
        if slots != () and displayed:
            displayed = color_mod.apply_point_overlay(
                tables, displayed,
                skin=request.skin, personal_color=eff_pc,
                sex=request.sex, season=season, temp_min=weather.temp_min,
                styles=request.styles,
                request_season=request.season,
                point_slots=slots,
            )
        result = {
            **shared,
            "outfits": [_as_dict(tables, s, index, base_messages)
                        for index, s in enumerate(displayed, start=1)],
        }
        if selection_reasons:
            result["card_selection_reasons"] = selection_reasons
        variants.append(result)
    if alternatives_per_card:
        # T-94: 대표 선택이 끝난 뒤 별도 생성하여 일반 후보·신발·대표를 보존한다.
        overlays = outfit_mod.build_overlay_alternatives(
            tables, weather, cands, sex=request.sex,
            selected={s.slot_style: s.outfit for s in chosen if s.slot_style},
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        overlay_scored = _score_shapes(tables, request, weather, overlays)
        alternative_pool = scored + extra + additional + overlay_scored
        alternatives = rank.pick_alternatives(tables, alternative_pool, chosen,
                                              limit=alternatives_per_card)
        # T-104·T-136: 기존 대안 뒤 전용 후보를 고르고 T-127로 자리를 확보한다.
        if (config.PREPPY_LAYER_ALTERNATIVES_ENABLED
                and any(s.slot_style == config.PREPPY_LAYER_CARD for s in chosen)):
            layers = outfit_mod.build_card_layer_alternatives(
                tables, weather, cands, card=config.PREPPY_LAYER_CARD, sex=request.sex,
                wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
            layer_scored = _score_shapes(tables, request, weather, layers)
            alternatives = rank.extend_card_alternatives(
                tables, layer_scored, chosen, alternatives,
                card=config.PREPPY_LAYER_CARD, limit=alternatives_per_card)
        completed_alternatives = []
        for old_main, new_main, rows in zip(chosen, completed_chosen, alternatives):
            kept = []
            for previous in rows:
                completed = _complete_base_tee(tables, request, weather, previous)
                preserved = _preserve_completed_alternative(previous, old_main, completed, new_main)
                if preserved is not None:
                    kept.append(preserved)
            completed_alternatives.append(kept)
        if config.ITEM_ALTERNATIVES_ENABLED:
            completed_alternatives = _extend_item_alternatives(
                tables, request, weather, all_cands, chosen, completed_chosen,
                completed_alternatives, limit=alternatives_per_card)
            completed_alternatives = _extend_outer_alternatives(
                tables, request, weather, all_cands, chosen, completed_chosen,
                completed_alternatives, limit=alternatives_per_card)
        alternative_rows = [
            {"rank": index, "style": main.slot_style,
             "outfits": [dict(_as_dict(tables, _choose_shoe_details(tables, request, weather, [
                                  _complete_shoes(tables, request, weather, s)])[0], index, base_messages),
                              alternative_index=alternative_index,
                              # T-127: 전용 자리로 들어온 줄이면 그 결정 번호 (일반은 None)
                              reserved_slot=s.reserved_slot)
                         for alternative_index, s in enumerate(rows, start=1)]}
            for index, (main, rows) in enumerate(zip(completed_chosen, completed_alternatives), start=1)]
        for result in variants:
            result["alternatives"] = alternative_rows
    # 한 옵션의 수정이 다른 옵션의 메시지·정렬 값·대안에 전파되지 않는다.
    return [deepcopy(result) for result in variants] if len(variants) > 1 else variants


def _refine_card_outers(tables: Tables, request: Request, weather: weather_mod.Weather,
                       cands: dict, scored: list[rank.Scored], chosen: list[rank.Scored],
                       styles: tuple[str, ...]) -> list[rank.Scored]:
    """T-107: 확정된 카드와 다른 대표를 보존하며 연결 아우터만 기존 품질로 비교한다."""
    current = chosen
    for main in chosen:
        card = main.slot_style
        if not card:
            continue
        shapes = outfit_mod.build_card_outer_outfits(
            tables, weather, cands, card=card, sex=request.sex, for_main=True,
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        fresh = [s for s in _score_shapes(tables, request, weather, shapes)
                 if s.warmth.outdoor == s.warmth.indoor == warmth_mod.OK
                 and not s.outer_top_blocked
                 and all(s.slot_fits(card, slot) for slot in ('top', 'bottom', 'outer', 'shoes'))
                 and not rank.alternative_quality_rejections(s.with_style(card), main)]
        if not fresh:
            continue
        pools = {s.slot_style: ([s] + fresh if s.slot_style == card else [s]) for s in current}
        # 일반 공급량으로 계산한 순서를 유지한다. 전용 아우터는 그 공급량에 참여하지 않는다.
        regular = {slot: [c for c in rows if not c.item.recipe_only] for slot, rows in cands.items()}
        proposed = rank.pick(scored + fresh, weather, slot_styles=styles,
                             claim_order=rank.claim_order(tables, regular, styles), card_pools=pools)
        if (len(proposed) != len(current)
                or any(a.outfit != b.outfit for a, b in zip(proposed, current)
                       if b.slot_style != card)):
            continue
        current = [replace(s, reasons=s.reasons + (
            f"01 대표 보강 카드 {card}: 기존 카드 결정·다른 대표 유지, 아우터 후보 재검토 (T-107)",))
                   if s.slot_style == card else s for s in proposed]
    return current


def _refine_card_tops(tables: Tables, request: Request, weather: weather_mod.Weather,
                     cands: dict, scored: list[rank.Scored], chosen: list[rank.Scored],
                     styles: tuple[str, ...]) -> list[rank.Scored]:
    """T-109: 표의 입력 기온 하한을 지키며 연결 카드의 새 상의만 대표와 비교한다."""
    current = chosen
    for index, main in enumerate(chosen):
        card = main.slot_style
        names = {i.name for i in tables.items.values()
                 if i.main_top_card == card and i.main_top_min_temp is not None
                 and weather.raw_max >= i.main_top_min_temp}
        if not card or not names:
            continue
        shapes = outfit_mod.build_item_alternatives(
            tables, weather, cands, card=card, sex=request.sex,
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        fresh = [s for s in _score_shapes(tables, request, weather, shapes)
                 if any(p.item.name in names for p in s.outfit.pieces)
                 and rank._alternative_allowed(tables, s.with_style(card), main, first=index == 0)]
        if not fresh:
            continue
        pools = {s.slot_style: ([s] + fresh if s.slot_style == card else [s]) for s in current}
        regular = {slot: [c for c in rows if not c.item.recipe_only] for slot, rows in cands.items()}
        proposed = rank.pick(scored + fresh, weather, slot_styles=styles,
                             claim_order=rank.claim_order(tables, regular, styles), card_pools=pools)
        if (len(proposed) != len(current)
                or any(a.outfit != b.outfit for a, b in zip(proposed, current)
                       if b.slot_style != card)):
            continue
        current = [replace(s, reasons=s.reasons + (
            f"01 대표 상의 보강 카드 {card}: 입력 낮 최고 하한 충족, 카드·다른 대표 유지 (T-109)",))
                   if s.slot_style == card else s for s in proposed]
    return current


def _extend_outer_alternatives(tables: Tables, request: Request, weather: weather_mod.Weather,
                               cands: dict, chosen: list[rank.Scored],
                               completed_chosen: list[rank.Scored],
                               groups: list[list[rank.Scored]], *, limit: int) -> list[list[rank.Scored]]:
    """T-107: 기존 대안 완성 뒤 연결 아우터의 새 본체를 빈 자리에만 추가한다."""
    result = [list(rows) for rows in groups]
    for index, (main, completed_main) in enumerate(zip(chosen, completed_chosen)):
        card = main.slot_style
        if not card:
            continue
        shapes = outfit_mod.build_card_outer_outfits(
            tables, weather, cands, card=card, sex=request.sex,
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        scored = _score_shapes(tables, request, weather, shapes)
        proposed = rank.pick_alternatives(tables, scored, chosen, limit=limit)[index]
        seen = {rank.body_key(tables, s.outfit) for s in result[index] + [main]}
        for candidate in proposed:
            key = rank.body_key(tables, candidate.outfit)
            if key in seen:
                continue
            completed = _complete_base_tee(tables, request, weather, candidate)
            kept = _preserve_completed_alternative(candidate, main, completed, completed_main)
            if kept is not None:
                if not rank.make_room(result[index], limit):    # T-127: 전용이 먼저다
                    break
                seen.add(key)
                result[index].append(replace(kept, reserved_slot="T-107",
                                             reasons=kept.reasons + (
                    f"01 대안 전용 카드 {card}: 연결 아우터로 대안 자리를 잡음 (T-107 · T-127)",)))
    return result


def _extend_item_alternatives(tables: Tables, request: Request, weather: weather_mod.Weather,
                              cands: dict, chosen: list[rank.Scored],
                              completed_chosen: list[rank.Scored],
                              groups: list[list[rank.Scored]], *, limit: int) -> list[list[rank.Scored]]:
    """T-105: 완성된 기존 대안은 보존하고 표의 새 아이템으로 연결 카드 빈 자리만 채운다."""
    result = [list(rows) for rows in groups]
    cards = {i.alternative_card for i in tables.items.values() if i.alternative_card}
    for index, (main, completed_main) in enumerate(zip(chosen, completed_chosen)):
        if main.slot_style not in cards:
            continue
        shapes = outfit_mod.build_item_alternatives(
            tables, weather, cands, card=main.slot_style, sex=request.sex,
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        scored = _score_shapes(tables, request, weather, shapes)
        diversity = next((i.alternative_diversity_slots for i in tables.items.values()
                          if i.alternative_card == main.slot_style and i.alternative_diversity_slots), ())
        if diversity:
            result[index] = _varied_item_alternatives(
                tables, request, weather, scored, main, completed_main,
                result[index], diversity, first=index == 0, limit=limit)
            continue
        proposed = rank.pick_alternatives(tables, scored, chosen, limit=limit)[index]
        seen = {rank.body_key(tables, s.outfit) for s in result[index] + [main]}
        for candidate in proposed:
            key = rank.body_key(tables, candidate.outfit)
            if key in seen:
                continue
            completed = _complete_base_tee(tables, request, weather, candidate)
            kept = _preserve_completed_alternative(candidate, main, completed, completed_main)
            if kept is None:
                continue
            if not rank.make_room(result[index], limit):        # T-127: 전용이 먼저다
                break
            seen.add(key)
            result[index].append(replace(kept, reserved_slot="T-105",
                                         reasons=kept.reasons + (
                f"대표를 보존하고 {main.slot_style}의 대안 자리를 새 아이템으로 잡음 (T-105 · T-127)",)))
    return result


def _varied_item_alternatives(tables: Tables, request: Request, weather: weather_mod.Weather,
                              scored: list[rank.Scored], main: rank.Scored,
                              completed_main: rank.Scored, kept: list[rank.Scored],
                              slots: tuple[str, ...], *, first: bool, limit: int) -> list[rank.Scored]:
    """T-109: 기존 대안을 남기고 적격 새 후보의 표 지정 칸 반복을 약하게 줄인다."""
    result = list(kept)
    seen = {rank.body_key(tables, s.outfit) for s in result + [main]}
    eligible = []
    for candidate in sorted((s.with_style(main.slot_style) for s in scored), key=lambda s: s.sort_key):
        if not rank._alternative_allowed(tables, candidate, main, first=first):
            continue
        done = _complete_base_tee(tables, request, weather, candidate)
        done = _preserve_completed_alternative(candidate, main, done, completed_main)
        if done is not None:
            eligible.append(done)

    def signature(candidate: rank.Scored, slot: str) -> tuple[str, ...]:
        """기본 속티를 제외한 비교 칸의 아이템 이름을 돌려준다."""
        return tuple(p.item.name for p in candidate.outfit.by_slot(slot)
                     if p.role != config.BASE_TEE_ROLE)

    while True:
        options = [s for s in eligible if rank.body_key(tables, s.outfit) not in seen]
        if not options or not rank.make_room(result, limit):    # T-127: 전용이 먼저다
            break
        used = [{signature(s, slot) for s in [main] + result} for slot in slots]

        def diversity_key(candidate: rank.Scored) -> tuple[int, int]:
            """표 칸의 전체 반복 수, 첫 칸 반복 순으로 비교한다(T-109)."""
            repeated = [int(signature(candidate, slot) in names) for slot, names in zip(slots, used)]
            return sum(repeated), repeated[0]

        selected = min(options, key=diversity_key)
        result.append(replace(selected, reserved_slot="T-109", reasons=selected.reasons + (
            f"01 대안 다양성 칸: 대표 보존 후 칸 반복을 약하게 줄임 (T-109 · T-127)",)))
        seen.add(rank.body_key(tables, selected.outfit))
    return result


def _cold_requested_pools(tables: Tables, request: Request, weather: weather_mod.Weather,
                          additional: list[rank.Scored]) -> dict[str, list[rank.Scored]]:
    """T-93: 아침 0~7℃의 선호 카드에 적당한 승인 겨울 코디만 공급한다."""
    pools: dict[str, list[rank.Scored]] = {}
    if weather.raw_min < config.COLD_REQUESTED_CARD_FLOOR:
        return pools
    requested = {tables.card_of(style) for style in request.styles}
    for card in requested:
        if weather.temp_min >= config.CARD_MIN_MORNING.get(card, -99):
            continue
        for scored in additional:
            o = scored.outfit
            if (o.recipe_card != card or not o.winter_recipe or scored.outer_top_blocked
                    or scored.warmth.outdoor != warmth_mod.OK
                    or scored.warmth.indoor != warmth_mod.OK):
                continue
            if not any(p.slot == 'bottom' and p.item.recipe_only for p in o.pieces):
                continue
            if not all(card in tables.cards_of_item(p.item) for p in o.pieces
                       if p.slot in ('top', 'bottom', 'outer', 'shoes')):
                continue
            pools.setdefault(card, []).append(scored.with_style(card))
    return pools


def _pick_style_cards(tables: Tables, request: Request, weather: weather_mod.Weather,
                      cands: dict, shapes: list[outfit_mod.Outfit],
                      scored: list[rank.Scored], styles: tuple[str, ...]
                      ) -> tuple[list[rank.Scored], list[rank.Scored]]:
    """주어진 카드 스타일로 기존 선택·T-85 속 아우터 복구를 적용한다."""
    order = rank.claim_order(tables, cands, styles) if styles else None
    chosen = rank.pick(scored, weather, slot_styles=styles or None, claim_order=order)
    extra = []
    if config.INNER_LAYER_RECOVERY and styles:
        recovered = outfit_mod.recover_inner_layers(
            tables, weather, cands, sex=request.sex,
            selected={s.slot_style: s.outfit for s in chosen}, existing=shapes,
            wear_hat=request.wear_hat, wear_scarf=request.wear_scarf)
        if recovered:
            extra = _score_shapes(tables, request, weather, recovered)
            chosen = _refine_inner_layers(tables, weather, scored, extra,
                                          chosen, styles, order)
    return chosen, extra


def _score_shapes(tables: Tables, request: Request, weather: weather_mod.Weather,
                  shapes: list[outfit_mod.Outfit]) -> list[rank.Scored]:
    """5~7단계 — 형태에 기존 색·따뜻함 규칙을 적용하고 비교 값을 돌려준다."""
    palettes = color_mod.slot_palettes(tables)
    eff_pc = request.personal_color if config.ENABLE_PERSONAL_COLOR else "모름"
    season = color_mod.season_for_temp(weather.temp_min)
    pair_allows = color_mod._pair_checker(tables, sex=request.sex, season=season)
    scored: list[rank.Scored] = []
    for shape in shapes:
        # T-98: 일반·속 아우터 복구·추가 코디가 공유하는 입구에서 확정 후드 둘을 막는다.
        if outfit_mod.fixed_hoods_conflict(shape):
            continue
        for colored in color_mod.apply(
                tables, shape, skin=request.skin,
                personal_color=eff_pc, palettes=palettes,
                limit=config.MAX_COLORINGS_PER_SHAPE,
                sex=request.sex, season=season, temp_min=weather.temp_min,
                _pair_allows_cached=pair_allows):
            fixed, warmth = warmth_mod.adjust(tables, weather, colored)
            if not warmth_mod.wearable(warmth, weather):
                continue
            scored.append(rank.score(
                tables, fixed, warmth, wet=request.wet,
                pref_styles=request.styles, outer_need=weather.outer_need,
                sex=request.sex, day_high=weather.temp_max))
    return scored


def _refine_inner_layers(tables: Tables, weather: weather_mod.Weather,
                         scored: list[rank.Scored], extra: list[rank.Scored],
                         chosen: list[rank.Scored], styles: tuple[str, ...],
                         order: tuple[int, ...] | None) -> list[rank.Scored]:
    """T-85: 옷 구성을 고정하고 복구 대상 카드만 기존 선택 규칙으로 다시 고른다."""
    pools: dict[str, list[rank.Scored]] = {}
    changed = False
    for selected in chosen:
        card = selected.slot_style
        anchor = outfit_mod.layer_anchor(selected.outfit)
        needs_repair = any(p.role == "outer2" and card not in tables.cards_of_item(p.item)
                           for p in selected.outfit.pieces)
        fresh = [s for s in extra
                 if needs_repair and outfit_mod.layer_anchor(s.outfit) == anchor
                 and not s.outer_top_blocked
                 and s.warmth.outdoor == warmth_mod.OK
                 and s.warmth.indoor == warmth_mod.OK
                 and all(card in tables.cards_of_item(p.item)
                         for p in s.outfit.pieces if p.role == "outer2")]
        selected_ok = (selected.warmth.outdoor == warmth_mod.OK
                       and selected.warmth.indoor == warmth_mod.OK)
        pools[card] = ([s for s in scored
                        if outfit_mod.layer_anchor(s.outfit) == anchor
                        and (not selected_ok
                             or (s.warmth.outdoor == warmth_mod.OK
                                 and s.warmth.indoor == warmth_mod.OK))] + fresh
                       if fresh else [selected])
        changed = changed or bool(fresh)
    if not changed:
        return chosen
    refined = rank.pick(scored + extra, weather, slot_styles=styles,
                        claim_order=order, card_pools=pools)
    return refined if len(refined) == len(chosen) else chosen


def _as_dict(tables: Tables, scored: rank.Scored, index: int, base_messages) -> dict:
    """코디 하나를 출력 모양(JSON으로 바로 쓰는 dict)으로 (engine-design 2장).

    추천 이유와 정렬 값(rank_key)을 함께 담는다 — 검수에서 "왜 이게 1순위인지"를
    그대로 볼 수 있어야 한다 (AGENTS 8번).
    """
    outfit = scored.outfit
    items = []
    for piece, chosen in outfit.colored_pieces():
        entry = {
            "slot": "top" if piece.role == config.BASE_TEE_ROLE else piece.slot,
            "item": piece.item.name,
            "display": piece.item.display_for(cool=piece.cool),
            "color": chosen,
            "search": piece.item.search_text(chosen, cool=piece.cool) if chosen else None,
            "clo": piece.clo,
            "tier": piece.tier,
        }
        if piece.optional:
            entry["optional"] = True
        if piece.cool:
            entry["cool"] = True
        if piece.role:
            entry["role"] = piece.role
        items.append(entry)

    hood_targets = outfit_mod.hood_overlap_targets(outfit)
    hood_messages = [config.HOOD_OVERLAP_MESSAGE] if hood_targets else []
    messages = list(dict.fromkeys(list(base_messages) + list(scored.warmth.messages) + hood_messages))
    reasons = list(scored.reasons)
    if hood_targets:
        reasons.append('01 후드 형태 상품별: ' + ' · '.join(hood_targets)
                       + ' — 코디 유지·탈착 여부는 상품 확인 (T-98)')
    elif outfit_mod.hood_parts(outfit)[0]:
        reasons.append('01 후드 형태: 고정 후드 두 벌 겹침 없음 (T-98)')
    return {
        "rank": index,
        # T-59: 이 자리가 맡은 스타일 ('1 · 2 · 3순위' 대신 화면에 쓰는 이름)
        "style": scored.slot_style,
        "style_hits": scored.style_hits,
        "pair_id": outfit.pair_id,
        **({"additional_outfit": outfit.recipe_id} if outfit.recipe_id else {}),
        "items": items,
        **({"base_tee_completion": scored.base_tee_completion}
           if scored.base_tee_completion is not None else {}),
        **({"shoe_completion": scored.shoe_completion}
           if scored.shoe_completion is not None else {}),
        **({"shoe_diversity": scored.shoe_diversity}
           if scored.shoe_diversity is not None else {}),
        **({"shoe_detail_selection": scored.shoe_detail_selection}
           if scored.shoe_detail_selection is not None else {}),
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
        "reasons": reasons,
        "rank_key": scored.key,
    }


def _complete_base_tee(tables: Tables, request: Request, weather: weather_mod.Weather,
                       scored: rank.Scored) -> rank.Scored:
    """T-97: 선택된 코디만 보완하고 원래 선택 값과 실제 최종 판정을 함께 기록한다."""
    if not config.BASE_TEE_ENABLED or scored.base_tee_completion is not None:
        return scored
    completed, added_clo = outfit_mod.add_base_tee(tables, weather, scored.outfit, sex=request.sex)
    if completed is scored.outfit:
        return scored
    season = color_mod.season_for_temp(weather.temp_min)
    checked = color_mod.check_base_tee_colors(
        tables, completed, sex=request.sex, season=season, temp_min=weather.temp_min,
        styles=request.styles, slot_style=scored.slot_style, request_season=request.season,
    )
    if checked is None:
        raise ValueError('기본 속티 외 색 구성이 기존 색 규칙을 충족하지 않는다')
    after = warmth_mod.judge(tables, weather, completed)
    allowed = warmth_mod.base_tee_heat_allowed(scored.warmth, after, added_clo)
    # D-22: 표가 요구한 속티는 빼지 않는다. 그래서 더워지면 코디를 유지하고 **실제 판정과
    # 안내**를 남긴다. 전에는 여기서 ValueError를 올려 추천 한 벌 때문에 요청 전체가 죽었다
    # (`docs/d22-investigation.md` 실험 P8에서 재현). 추가분 이내의 좁은 예외(T-97)와는
    # 구분해 기록한다 — 이쪽은 **속티 전에 이미 벗어나 있던 양까지 더해진** 경우다.
    beyond_added = not allowed and not warmth_mod.wearable(after, weather)
    messages = after.messages
    if allowed:
        messages = tuple(m for m in messages if m != config.BASE_TEE_REPLACED_HEAT_MESSAGE)
        messages += (config.BASE_TEE_HEAT_MESSAGE,)
        after = replace(after, messages=messages)
    elif beyond_added and config.BASE_TEE_HEAT_MESSAGE not in messages:
        # 실제 더움 · 실내 더움 안내(M3 · M4)는 지우지 않고 속티 때문임을 덧붙인다.
        after = replace(after, messages=messages + (config.BASE_TEE_HEAT_MESSAGE,))
    selection_key = dict(scored.key)
    key = dict(scored.key, color_challenge=checked[1],
               warmth=warmth_mod.warmth_rank(after, heattech_gap=tables.very_cold_gap_clo),
               warmth_fit=warmth_mod.warmth_fit(after))
    data = {
        'selection_rank_key': selection_key, 'added_clo': added_clo,
        'heat_allowance': allowed or beyond_added,
        'excess_clo': after.off_by if allowed or beyond_added else 0.0,
        # T-97의 추가분 이내 예외인지, 그 범위를 넘어 유지한 것인지 (D-22)
        'beyond_added_clo': beyond_added,
        'color_pc_exception': True,
    }
    reasons = tuple(r for r in scored.reasons if not r.startswith((
        "야외 · 실내 따뜻함 모두", "따뜻함이 목표에서", "따뜻함이 목표 한가운데에서")))
    reasons += ('기본 속티만 색·퍼컬 예외, 실제 clo 합산·기존 선택 순서 유지 (T-97)',)
    if after.outdoor == after.indoor == warmth_mod.OK:
        reasons += ("기본 속티 포함 야외 · 실내 따뜻함 모두 '적당' (T-97)",)
    if allowed:
        reasons += ('기본 속티 추가분 때문에만 야외 상한 초과: 실제 더움 판정·M13 안내로 보존 (T-97)',)
    elif beyond_added:
        reasons += ('표가 요구한 기본 속티를 유지하되 추가분 이내를 넘어섰다: '
                    '실제 따뜻함 판정·안내를 그대로 남긴다 (D-22)',)
    return replace(scored, outfit=completed, warmth=after, key=key,
                   reasons=reasons, base_tee_completion=data)


def _preserve_completed_alternative(previous: rank.Scored, old_main: rank.Scored,
                                 completed: rank.Scored, new_main: rank.Scored) -> rank.Scored | None:
    """T-97: 기존 합격 대안의 속티로 생긴 상대 색 차이만 보존하고 다른 품질은 지킨다."""
    allowance = (completed.base_tee_completion or {}).get('heat_allowance', False)
    if completed.warmth.indoor != warmth_mod.OK:
        return None
    if completed.warmth.outdoor != warmth_mod.OK and not allowance:
        return None
    rejected = list(rank.alternative_quality_rejections(completed, new_main))
    if 'color_challenge' in rejected and can_preserve_base_tee_color_quality(
            was_selected=True, body_unchanged=True,
            old_alt=previous.key['color_challenge'], old_main=old_main.key['color_challenge'],
            new_alt=completed.key['color_challenge'], new_main=new_main.key['color_challenge']):
        # 이 함수의 입력은 기존 선택과 속티만 보완한 그 사본으로 한정된다.
        rejected.remove('color_challenge')
        data = dict(completed.base_tee_completion or {})
        data['color_quality_preserved'] = True
        completed = replace(completed, base_tee_completion=data,
                            reasons=completed.reasons + (
                                '기본 속티 예외 전 합격한 기존 대안: 상대 색 점수 차이만 보존 (T-97)',))
    return completed if not rejected else None


def can_preserve_base_tee_color_quality(*, was_selected: bool, body_unchanged: bool,
                                       old_alt: int, old_main: int,
                                       new_alt: int, new_main: int) -> bool:
    """기본 속티 보완 전 합격한 같은 대안이 대표의 색 점수 감소로만 불리해졌나."""
    return (was_selected and body_unchanged and old_alt <= old_main
            and new_alt <= old_alt and new_main <= old_main)


def _complete_shoes(tables: Tables, request: Request, weather: weather_mod.Weather,
                    scored: rank.Scored) -> rank.Scored:
    """T-99: 선택 후 신발만 원형 범주 안에서 바꾸고 실패하면 기존 코디를 돌려준다."""
    if scored.shoe_completion is not None:
        return scored
    outfit = scored.outfit
    previous = outfit.first('shoes')
    if previous is None:
        return scored
    rules = [r for r in tables.shoe_refinements
             if r['parent'] == previous.item.name and r['card'] == scored.slot_style]
    if not rules:
        return scored
    rejected = []
    old_entry = tables.shoes[previous.item.name]
    old_fit = outfit_mod._fit_for(tables, old_entry, outfit.styles, request.sex)
    for rule in rules:
        item = tables.items[rule['target']]
        why = candidates.wearable(item, sex=request.sex, wet=weather.wet)
        tier = candidates.tier_of(item, candidates.reference_temp(item, weather), tables.params)
        if tier is None or tier > previous.tier:
            why = why or '기온 순위가 나빠짐'
        if scored.slot_style not in tables.cards_of_item(item):
            why = why or '카드 태그 불일치'
        if not item.post_shoe_only or item.shoe_parent != previous.item.name:
            why = why or '전용 신발/원형 연결 불일치'
        if why:
            rejected.append(f"{rule['id']}: {why}")
            continue
        pieces = tuple(replace(p, item=item, tier=tier) if p is previous else p for p in outfit.pieces)
        proposed = replace(outfit, pieces=pieces)
        entry = tables.shoes[item.name]
        fit = outfit_mod._fit_for(tables, entry, proposed.styles, request.sex)
        if fit not in config.SHOE_FIT_ORDER or old_fit not in config.SHOE_FIT_ORDER:
            why = '신발 스타일 궁합 없음/X'
        elif config.SHOE_FIT_ORDER.index(fit) > config.SHOE_FIT_ORDER.index(old_fit):
            why = '신발 스타일 궁합 악화'
        if tables.excluded_together(proposed.item_names) == 'X':
            why = '기준 묶음을 포함한 X'
        if any(outfit_mod._exception_blocks(e, set(proposed.item_names)) == 'X'
               for e in (old_entry, entry)):
            why = '기준/세부 신발 예외 X'
        bottom = proposed.first('bottom')
        if bottom and any(r['grade'] == '빼기'
                          for r in tables.bottom_shoe_rows(bottom.item.name, item.name)):
            why = '하의 × 신발 빼기'
        shoe_index = outfit.pieces.index(previous)
        if outfit.color_at(shoe_index) not in item.main_colors + item.sub_colors:
            why = '원래 신발 색을 새 아이템에서 쓸 수 없음'
        if (proposed.outdoor_clo(), proposed.indoor_clo()) != (outfit.outdoor_clo(), outfit.indoor_clo()):
            why = '기존 clo를 유지할 수 없음'
        if why:
            rejected.append(f"{rule['id']}: {why}")
            continue
        season = color_mod.season_for_temp(weather.temp_min)
        if any(p.role == config.BASE_TEE_ROLE for p in proposed.pieces):
            checked = color_mod.check_base_tee_colors(
                tables, proposed, sex=request.sex, season=season, temp_min=weather.temp_min,
                styles=request.styles, slot_style=scored.slot_style, request_season=request.season,
            )
        else:
            point_index = next((i for i, p in enumerate(proposed.pieces)
                                if p.slot in config.POINT_SLOTS
                                and proposed.color_at(i) == proposed.point_color), None) if proposed.point_color else None
            checked = color_mod.check_outfit_colors(
                tables, proposed, proposed.colors,
                point_index=point_index, sex=request.sex, season=season, temp_min=weather.temp_min,
                styles=request.styles, slot_style=scored.slot_style, request_season=request.season,
            )
        if checked is None or checked[1] > scored.key['color_challenge']:
            rejected.append(f"{rule['id']}: 색 판정 부적합/악화")
            continue
        # T-97의 속티 보완 값을 유지하면서 신발 변경분만 최종 정렬 메타데이터에 반영한다.
        card_delta = int(scored.slot_style in tables.cards_of_item(item)) - int(
            scored.slot_style in tables.cards_of_item(previous.item))
        key = dict(scored.key, color_challenge=checked[1],
                   style_spread=scored.key['style_spread'] + rank._style_spread(proposed) - rank._style_spread(outfit),
                   pref_style=scored.key['pref_style'] - card_delta,
                   style_slot=scored.key['style_slot'] - card_delta if config.STYLE_SLOT_FIT else scored.key['style_slot'],
                   tier2=scored.key['tier2'] + proposed.tier2_count - outfit.tier2_count,
                   basic=scored.key['basic'] - int(item.basic) + int(previous.item.basic))
        cards = list(scored.piece_cards)
        if shoe_index < len(cards):
            cards[shoe_index] = frozenset(tables.cards_of_item(item))
        data = {'rule': rule['id'], 'parent': previous.item.name, 'target': item.name,
                'selection_rank_key': dict(scored.key)}
        reasons = scored.reasons + tuple('신발 세분화 보류 (T-99): ' + r for r in rejected) + (
            f"02 신발 세분화 {rule['id']}: {previous.item.name} → {item.name} (T-99)",
            '기존 옷·색·카드/대안 순서 유지, 선택 후 신발만 구체화 (T-99)')
        return replace(scored, outfit=replace(proposed, challenge_count=checked[1]), key=key,
                       piece_cards=tuple(cards), reasons=reasons, shoe_completion=data)
    return replace(scored, reasons=scored.reasons + tuple('신발 세분화 보류 (T-99): ' + r for r in rejected))


def _diversity_shoe_candidate(tables: Tables, request: Request, weather: weather_mod.Weather,
                              scored: rank.Scored, item: Item, tier: int, *,
                              require_card: bool = True) -> rank.Scored | None:
    """T-102: 선택된 옷·색·clo를 보존하는 신발 후보와 실제 점수 차이를 돌려준다."""
    outfit = scored.outfit
    previous = outfit.first('shoes')
    if previous is None or candidates.wearable(item, sex=request.sex, wet=weather.wet):
        return None
    if require_card and scored.slot_style not in tables.cards_of_item(item):
        return None
    if tier > previous.tier:
        return None
    index = outfit.pieces.index(previous)
    if outfit.color_at(index) not in item.main_colors + item.sub_colors:
        return None
    proposed = replace(outfit, pieces=tuple(
        replace(p, item=item, tier=tier) if i == index else p
        for i, p in enumerate(outfit.pieces)))
    old_entry = tables.shoes.get(previous.item.name)
    entry = tables.shoes.get(item.name)
    if old_entry is None or entry is None:
        return None
    old_fit = outfit_mod._fit_for(tables, old_entry, outfit.styles, request.sex)
    fit = outfit_mod._fit_for(tables, entry, proposed.styles, request.sex)
    if fit not in config.SHOE_FIT_ORDER or old_fit not in config.SHOE_FIT_ORDER:
        return None
    if config.SHOE_FIT_ORDER.index(fit) > config.SHOE_FIT_ORDER.index(old_fit):
        return None
    if tables.excluded_together(proposed.item_names) == 'X':
        return None
    if any(outfit_mod._exception_blocks(e, set(proposed.item_names)) == 'X'
           for e in (old_entry, entry)):
        return None
    bottom = proposed.first('bottom')
    if bottom and any(r['grade'] == '빼기'
                      for r in tables.bottom_shoe_rows(bottom.item.name, item.name)):
        return None
    if (proposed.outdoor_clo(), proposed.indoor_clo()) != (outfit.outdoor_clo(), outfit.indoor_clo()):
        return None
    season = color_mod.season_for_temp(weather.temp_min)
    if any(p.role == config.BASE_TEE_ROLE for p in proposed.pieces):
        checked = color_mod.check_base_tee_colors(
            tables, proposed, sex=request.sex, season=season, temp_min=weather.temp_min,
            styles=request.styles, slot_style=scored.slot_style, request_season=request.season,
        )
    else:
        point_index = next((i for i, p in enumerate(proposed.pieces)
                            if p.slot in config.POINT_SLOTS
                            and proposed.color_at(i) == proposed.point_color), None) if proposed.point_color else None
        checked = color_mod.check_outfit_colors(
            tables, proposed, proposed.colors,
            point_index=point_index, sex=request.sex, season=season, temp_min=weather.temp_min,
            styles=request.styles, slot_style=scored.slot_style, request_season=request.season,
        )
    if checked is None or checked[1] > scored.key['color_challenge']:
        return None
    proposed = replace(proposed, challenge_count=checked[1],
                       style_caution=outfit.style_caution + int(fit == '주의') - int(old_fit == '주의'))
    # T-97 선택 기록을 보존하고, 신발로 바뀐 항목만 다시 계산한 차이를 적용한다.
    options = dict(wet=request.wet, pref_styles=(scored.slot_style,), outer_need=weather.outer_need,
                   sex=request.sex, day_high=weather.temp_max)
    before = rank.score(tables, outfit, scored.warmth, **options).with_style(scored.slot_style)
    after = rank.score(tables, proposed, scored.warmth, **options).with_style(scored.slot_style)
    key = {k: value + after.key[k] - before.key[k] if isinstance(value, (int, float)) else value
           for k, value in scored.key.items()}
    # 속티 예외 적용 전 challenge_count가 남아 있어도 실제 검사 값을 기록한다 (T-97·T-102).
    key['color_challenge'] = checked[1]
    cards = list(scored.piece_cards)
    cards[index] = frozenset(tables.cards_of_item(item))
    return replace(scored, outfit=proposed, key=key, piece_cards=tuple(cards), shoe_completion=None)


def _shoe_detail_preference(tables: Tables, scored: rank.Scored) -> dict | None:
    """T-108: 카드/조건 칸/아이템·묶음이 처음 맞는 표의 선호 행을 돌려준다."""
    for row in tables.shoe_preferences:
        if row['card'] != scored.slot_style:
            continue
        names = {name for piece in scored.outfit.pieces if piece.slot in row['slots']
                 for name in tables.bundle_names(piece.item.name)}
        if names.intersection(row['items']):
            return row
    return None


def _shoe_detail_pool(tables: Tables, request: Request, weather: weather_mod.Weather,
                       scored: rank.Scored) -> tuple[list, list, bool]:
    """T-108: 최종 기준 신발의 명시 후보와 안전/품질 탈락 기록을 돌려준다."""
    previous = scored.outfit.first('shoes')
    rows = [r for r in tables.shoe_choices if previous and r['parent'] == previous.item.name
            and r['card'] == scored.slot_style]
    choices, rejected = [], []
    for order, row in enumerate(rows):
        item = tables.items[row['target']]
        tier = candidates.tier_of(item, candidates.reference_temp(item, weather), tables.params)
        if item.name == previous.item.name:
            proposed = scored
        else:
            proposed = (_diversity_shoe_candidate(tables, request, weather, scored, item, tier)
                        if tier is not None and item.post_shoe_only else None)
        if proposed is None:
            rejected.append({'rule': row['id'], 'target': item.name, 'reason': '안전 검사 탈락'})
        elif any(proposed.key[k] > scored.key[k] for k in config.SHOE_DIVERSITY_QUALITY_KEYS):
            rejected.append({'rule': row['id'], 'target': item.name, 'reason': '기존 품질 악화'})
        else:
            choices.append((proposed, order, row['id']))
    return choices or [(scored, 0, None)], rejected, bool(rows)


def _choose_shoe_details(tables: Tables, request: Request, weather: weather_mod.Weather,
                         chosen: list[rank.Scored]) -> list[rank.Scored]:
    """T-108: 옷/선택을 보존하고 코디 선호·현재 중복·표 순서로 신발을 완성한다."""
    if not chosen or not tables.shoe_choices:
        return chosen

    def name(scored: rank.Scored) -> str | None:
        """코디의 현재 신발 이름을 돌려준다."""
        piece = scored.outfit.first('shoes')
        return piece.item.name if piece else None

    def repeats(names) -> int:
        """신발이 있는 카드끼리의 중복 수를 돌려준다."""
        values = [n for n in names if n is not None]
        return len(values) - len(set(values))

    preferences = [_shoe_detail_preference(tables, s) for s in chosen]
    pools = [_shoe_detail_pool(tables, request, weather, s) for s in chosen]
    if not any(active for _, _, active in pools):
        return chosen

    def selection_key(rows) -> tuple:
        """표 선호 불일치·화면 중복·앞 카드 후보 순서로 비교한다(T-108)."""
        mismatch = sum(int(pref is not None and name(s) != pref['target'])
                       for (s, _, _), pref in zip(rows, preferences))
        return mismatch, repeats(name(s) for s, _, _ in rows), tuple(order for _, order, _ in rows)

    selected = min(product(*(choices for choices, _, _ in pools)), key=selection_key)
    before = repeats(map(name, chosen))
    after = repeats(name(s) for s, _, _ in selected)
    result = []
    for old, (new, _, rule), (choices, rejected, active), pref in zip(
            chosen, selected, pools, preferences):
        if not active:
            result.append(old)
            continue
        data = {'previous': name(old), 'target': name(new), 'rule': rule,
                'candidates': [{'rule': r, 'target': name(s)} for s, _, r in choices],
                'rejected': rejected, 'preference_rule': pref['id'] if pref else None,
                'preferred': pref['target'] if pref else None,
                'duplicates_before': before, 'duplicates_after': after,
                'selection_rank_key': dict(old.key)}
        reasons = new.reasons + (
            f"02 신발 세부 선택 {rule or '기존 유지'}: {name(old)} → {name(new)} (T-108)",
            f"코디 선호 {pref['id'] if pref else '없음'} → 현재 중복 {before}/{after} → 표 순서 (T-108)",)
        result.append(replace(new, shoe_detail_selection=data, reasons=reasons))
    return result


def _diversity_shoe_pool(tables: Tables, request: Request, weather: weather_mod.Weather,
                         scored: rank.Scored) -> list[rank.Scored]:
    """T-102: 기존 신발과 표에서 허용한 후보를 기본템 외 품질을 지켜 돌려준다."""
    previous = scored.outfit.first('shoes')
    if previous is None:
        return [scored]
    choices = {previous.item.name: scored}
    for candidate in candidates.collect(tables, weather, sex=request.sex).get('shoes', ()):
        if candidate.item.name == previous.item.name:
            continue
        # 원형에 카드 태그가 없어도 표의 하위 연결에는 있을 수 있다 (T-99·T-102).
        root = _diversity_shoe_candidate(tables, request, weather, scored,
                                        candidate.item, candidate.tier, require_card=False)
        if root is None:
            continue
        refined = _complete_shoes(tables, request, weather, root)
        target = refined.outfit.first('shoes')
        rules = [r for r in tables.shoe_refinements
                 if r['parent'] == candidate.item.name and r['card'] == scored.slot_style]
        # 구체 부츠의 긴바지 금지로 실패하면 넓은 원형으로 우회하지 않는다 (T-101).
        if rules and target.item.name == candidate.item.name:
            continue
        final = _diversity_shoe_candidate(tables, request, weather, scored, target.item, target.tier)
        if final is None or any(final.key[k] > scored.key[k] for k in config.SHOE_DIVERSITY_QUALITY_KEYS):
            continue
        choices[target.item.name] = replace(final, shoe_completion=refined.shoe_completion)
    return list(choices.values())


def _diversify_shoes(tables: Tables, request: Request, weather: weather_mod.Weather,
                      chosen: list[rank.Scored]) -> list[rank.Scored]:
    """T-102: 같은 입력의 대표끼리 신발 중복을 줄이고 옷·카드 순서는 보존한다."""
    if not config.SHOE_DIVERSITY_ENABLED or not chosen:
        return chosen

    def name(scored: rank.Scored) -> str | None:
        """대표 코디의 신발 이름을 돌려준다."""
        piece = scored.outfit.first('shoes')
        return piece.item.name if piece else None

    def repeats(rows) -> int:
        """신발 없는 칸을 제외하고 현재 대표 안의 중복 개수를 센다."""
        names = [name(s) for s in rows if name(s) is not None]
        return len(names) - len(set(names))

    if not repeats(chosen):
        return chosen
    pools = [_diversity_shoe_pool(tables, request, weather, s) for s in chosen]

    def selection_key(rows) -> tuple:
        """중복·변경 수·앞 카드 보존·표 ID 순으로 결과를 고정한다 (T-102)."""
        changed = tuple(name(a) != name(b) for a, b in zip(rows, chosen))
        ids = tuple(s.outfit.first('shoes').item.id if name(s) is not None else '' for s in rows)
        return repeats(rows), sum(changed), changed, ids

    selected = min(product(*pools), key=selection_key)
    result = []
    for old, new in zip(chosen, selected):
        if name(old) == name(new):
            result.append(old)
            continue
        data = {'previous': name(old), 'target': name(new), 'selection_rank_key': dict(old.key),
                'duplicates_before': repeats(chosen), 'duplicates_after': repeats(selected)}
        reasons = old.reasons + (
            f"대표 신발 중복 회피: {name(old)} → {name(new)} (T-102)",
            '신발 기본템 우선만 완화; 옷·색·카드/대안·clo 및 다른 품질 조건 유지 (T-102)')
        if new.shoe_completion:
            reasons += (f"02 신발 세분화 {new.shoe_completion['rule']}: "
                        f"{new.shoe_completion['parent']} → {new.shoe_completion['target']} (T-99·T-102)",)
        result.append(replace(new, reasons=reasons, shoe_diversity=data))
    return result
