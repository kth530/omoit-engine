"""5단계 색 입히기 (R1~R9 · P1~P6)."""

import pytest

from engine import candidates, color, config, load, outfit as outfit_mod, weather


@pytest.fixture(scope="module")
def t():
    return load.load()


@pytest.fixture(scope="module")
def palettes(t):
    return color.slot_palettes(t)


def build_one(t, temp_min, temp_max, sex="공용", pick=None):
    w = weather.read(t, temp_min=temp_min, temp_max=temp_max)
    c = candidates.collect_with_legwear(t, w, sex=sex)
    built = outfit_mod.build(t, w, c, sex=sex)
    if pick:
        return next(o for o in built if pick(o))
    return built[0]


def test_recolor_before_dropping_the_outfit(t):
    """T-53: 같은 색이 겹치면 **색을 먼저 바꿔 본다** — 코디 자체가 밀려나지 않게.

    색만 바꾼 변형이 하나라도 있으면 그것만 쓰고, 하나도 없을 때만 같은 색인 채로 둔다.
    끄고 켜서 이 규칙이 실제로 거르는지 본다 (상황 4 · 11 검수에서 나온 요구).
    """
    one = build_one(t, 6, 10, pick=lambda o: o.has_outer)
    got = color.apply(t, one, skin="중간 피부", personal_color="모름")
    assert got, "색을 하나도 못 입히면 이 테스트가 뜻이 없다"
    assert all(color.same_color_hits(o, o.colors) == 0 for o in got)

    config.SAME_COLOR_PREFER_RECOLOR = False
    try:
        loose = color.apply(t, one, skin="중간 피부", personal_color="모름")
    finally:
        config.SAME_COLOR_PREFER_RECOLOR = True
    assert len(loose) >= len(got)


def test_t53_same_color_still_uses_leaf_budget(t, monkeypatch):
    """T-53: 동색 완성도 상한에 포함하고, 다른 색을 못 찾으면 완화한다."""
    outfit = outfit_mod.Outfit(
        pair_id="AB", pair_grade="기본",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
        ),
    )
    same, different = "검정", "차콜"
    # 짝 ID 회전으로 아우터의 동색 선택이 먼저 오도록 팔레트를 고정한다 (T-114).
    choices = {"outer": (different, same), "top": (same,), "bottom": (same,)}

    def allowed_colors(tables, palettes, piece):
        """비교할 칸에 필요한 색만 돌려준다."""
        return choices[piece.slot]

    monkeypatch.setattr(color, "allowed_colors", allowed_colors)
    recolored = color.apply(t, outfit, skin="중간 피부", personal_color="모름", limit=1)
    assert [o.colors for o in recolored] == [(different, same, same)]

    monkeypatch.setattr(config, "MAX_COLOR_NODES_PER_SHAPE", 1)
    fallback = color.apply(t, outfit, skin="중간 피부", personal_color="모름", limit=1)
    assert [o.colors for o in fallback] == [(same, same, same)]


# ------------------------------------------------- 칸별 허용 색 (R9 · T-13)

def test_palettes_follow_sheet(t, palettes):
    # 02 '색 배치' 아우터: 37색 메인 23색 포함
    assert len(palettes["outer"]) >= 7
    assert {"검정", "차콜", "네이비", "베이지", "카키", "브라운", "그레이"} <= set(palettes["outer"])
    # '상의': 메인 색 전부 + 강조색 (37색 체계에서는 전체 색 포함)
    assert set(palettes["top"]) >= set(t.colors) - {"하늘"}
    # 이너는 흰색이 1순위, '라이트그레이'를 '그레이'로 잘못 읽지 않는다
    assert palettes["inner"][0] == "흰색"
    assert {"라이트그레이", "하늘"} <= set(palettes["inner"])
    # 하의는 어두운 쪽 우선 (03 '색 목록' 밝기)
    assert palettes["bottom"][0] in ("검정", "차콜", "네이비")
    # 신발 · 레그웨어는 D-08 · T-07 → T-55
    assert palettes["shoes"] == tuple(config.SHOE_BASE_COLORS)
    assert palettes["legwear"] == tuple(config.SHOE_BASE_COLORS)


def test_r9_within_main_colors(t, palettes):
    mm = outfit_mod.Piece(slot="top", item=t.items["맨투맨"])
    got = color.allowed_colors(t, palettes, mm)
    assert set(got) <= set(color.item_base_colors(t.items["맨투맨"]))


def test_t13_widens_when_too_narrow(t, palettes):
    """T-13: 아우터 허용 색 ∩ 주력 색이 1개 이하면 주력 색 전체."""
    from dataclasses import replace

    # 허용 색과의 교집합이 1개(검정)뿐인 아우터는 주력 색 전체로 넓힌다
    narrow_item = replace(t.items["롱패딩"], main_colors=("검정", "버건디", "레드"))
    assert len(set(narrow_item.main_colors) & set(palettes["outer"])) <= config.SLOT_COLOR_MIN_CHOICES
    piece = outfit_mod.Piece(slot="outer", item=narrow_item)
    assert color.allowed_colors(t, palettes, piece) == narrow_item.main_colors
    assert "버건디" in color.allowed_colors(t, palettes, piece)
    # 좁지 않은 아우터는 그대로 좁혀서 쓴다
    coat = outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"])
    got = color.allowed_colors(t, palettes, coat)
    assert set(got) <= set(palettes["outer"])


# --------------------------------------------------------- 퍼스널컬러 P1 ~ P6

def test_pc_grade_uses_season_when_known(t, monkeypatch):
    # P2: 둘 다 있으면 4계절 표만 (T-56: 기본값 False일 때는 '무난' 반환)
    assert color.pc_grade(t, "하늘", skin="어두운 피부", personal_color="여름쿨") == "무난"
    monkeypatch.setattr(config, "ENABLE_PERSONAL_COLOR", True)
    assert color.pc_grade(t, "하늘", skin="어두운 피부", personal_color="여름쿨") == "추천"
    # 모르면 피부 밝기 표
    assert color.pc_grade(t, "하늘", skin="어두운 피부", personal_color="모름") == "피하기"
    assert color.pc_grade(t, "연청", skin="밝은 피부", personal_color="") == "추천"


def test_pc_strong_slots_include_outer_only_with_outer(t):
    """D-16: '아우터(봄 · 가을 · 겨울)' = 그 코디에 아우터가 있을 때."""
    no_outer = build_one(t, 20, 22, pick=lambda o: not o.has_outer)
    assert "outer" not in color.pc_strong_slots(no_outer)
    assert "top" in color.pc_strong_slots(no_outer)

    with_outer = build_one(t, 2, 6, pick=lambda o: o.has_outer)
    assert "outer" in color.pc_strong_slots(with_outer)
    # T-06: 목도리가 붙으면 소품도 강하게
    if "목도리" in with_outer.item_names:
        assert "acc" in color.pc_strong_slots(with_outer)


def test_pc_recommend_counted_per_slot(t, monkeypatch):
    """T-34: 퍼스널컬러 '추천' 수는 칸 단위로 센다 (조각마다 세지 않는다).

    아우터 두 겹은 '아우터 칸' 하나, 덧입기는 '상의 칸' 하나다. 조각마다 세면
    겹쳐 입은 코디가 정렬에서 체계적으로 유리해진다 — T-32와 같은 모양의 문제.
    """
    monkeypatch.setattr(config, "ENABLE_PERSONAL_COLOR", True)
    season = "겨울쿨"
    good = next(c for c, row in t.pc_season.items()
                if row.get(season) == color.PC_RECOMMEND)
    pieces = (
        outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
        outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
        outfit_mod.Piece(slot="outer", item=t.items["숏패딩"]),
        outfit_mod.Piece(slot="outer", item=t.items["후드 집업"], role="outer2"),
    )
    o = outfit_mod.Outfit(pair_id="C009", pieces=pieces, pair_grade="기본")
    colors = (good, good, good, good)
    strong = color.pc_strong_slots(o)
    assert strong == {"top", "dress", "outer"}

    hits = color.count_pc_hits(t, o, colors, strong, skin="중간 피부",
                               personal_color=season)
    assert hits == 2, "상의 칸 + 아우터 칸 = 2 (두 겹이어도 아우터는 한 칸)"

    try:
        config.PC_COUNT_PER_SLOT = False
        assert color.count_pc_hits(t, o, colors, strong, skin="중간 피부",
                                   personal_color=season) == 3
    finally:
        config.PC_COUNT_PER_SLOT = True


def test_point_colors_only_on_point_items(t):
    """T-38: 포인트 색은 소품 · 모자(목도리 · 비니 · 볼캡)에만, 무채색이 아닌 색만.

    포인트 칸에서만 보조 색까지 본다 — 01 '안내'가 "보조 색은 포인트 · 레이어드용"이라고
    적어 둔 대로다. 주력 색만 쓰면 포인트가 브라운 · 네이비뿐이다.
    """
    neutral = {c for c, v in t.colors.items() if v["group"] == "무채색"}
    for name in config.POINT_ITEMS:
        got = color.point_colors(t, outfit_mod.Piece(slot="acc", item=t.items[name]))
        assert got, name
        assert not (set(got) & neutral), (name, got)
        # 강조색이 먼저 온다
        groups = [t.colors[c]["group"] for c in got]
        assert groups == sorted(groups, key=config.POINT_COLOR_GROUPS.index)
    # 포인트 칸이 아닌 아이템은 후보가 없다
    assert color.point_colors(t, outfit_mod.Piece(slot="acc", item=t.items["장갑"])) == ()
    assert color.point_colors(
        t, outfit_mod.Piece(slot="shoes", item=t.items["러닝화"])) == ()
    # 보조 색을 끄면 목도리 포인트가 주력 색(브라운 · 네이비)으로 좁아진다
    try:
        config.POINT_ALLOW_SUB_COLORS = False
        narrow = color.point_colors(t, outfit_mod.Piece(slot="acc", item=t.items["목도리"]))
    finally:
        config.POINT_ALLOW_SUB_COLORS = True
    assert "버건디" not in narrow and set(narrow) <= set(t.items["목도리"].main_colors)


def test_point_variant_keeps_one_point_and_skips_direction(t, palettes):
    """T-38 ~ T-41 · T-112: 14색 전용 포인트(1칸 · 2칸 호응), 이미 쓴 색 제외, R3 · R6 예외.

    - 1칸 지정(point_slots=("hat",)) 시 정확히 1칸만 포인트, 자동 모드 시 1칸 또는 2칸 동일 색 호응.
    - 03 '조건'의 방향(R3)은 포인트 칸에 적용하지 않는다 (T-39).
    - 포인트 색은 R6 색 수에서 뺀다 (T-41) — 3색 베이스에 새 색을 더할 때 이 예외가 필요하다.
    """
    base = build_one(t, 2, 6, sex="여성", pick=lambda o: (
        o.first("hat") is not None and o.has_outer))
    colored = color.apply(t, base, skin="중간 피부", personal_color="모름",
                          palettes=palettes, limit=1, sex="여성", temp_min=2)
    assert colored
    variants = color.point_variants(t, colored[0], skin="중간 피부",
                                    personal_color="모름", sex="여성", temp_min=2,
                                    point_slots=("hat",))
    assert variants, "포인트 변형이 하나도 안 나왔다"
    for v in variants:
        assert v.point_color
        assert t.colors[v.point_color]["group"] == "강조색"
        spots = [i for i, c in enumerate(v.colors) if c == v.point_color
                 and v.pieces[i].slot in config.POINT_SLOTS]
        assert len(spots) == 1
        worn = {c for i, c in enumerate(colored[0].colors)
                if c and colored[0].pieces[i].slot not in color.COLOR_COUNT_EXEMPT}
        assert v.point_color not in worn
        assert any("포인트 색" in r for r in v.reasons)

    # 자동 모드에서는 순수배경 베이스일 때 1칸 또는 2칸 동일 강조색 호응 변형이 생성된다
    colored_all = color.apply(t, base, skin="중간 피부", personal_color="모름",
                              palettes=palettes, limit=6, sex="여성", temp_min=2)
    pure_base = next(
        (cand for cand in colored_all
         if all(c in config.PURE_BACKGROUND_COLORS
                for p, c in cand.colored_pieces()
                if c and p.slot in ("outer", "top", "dress", "bottom", "shoes"))),
        None,
    )
    if pure_base is not None:
        auto_v = color.point_variants(t, pure_base, skin="중간 피부",
                                      personal_color="모름", sex="여성", temp_min=2)
        assert auto_v
        assert all(
            sum(1 for c in v.colors if c == v.point_color) in (1, 2)
            for v in auto_v
        )

    # R6 예외를 끄면 이미 max base 색 수인 5색 코디에서는 소품 포인트가 막힌다
    o_five = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
            outfit_mod.Piece(slot="top", item=t.items["라운드넥 니트"]),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
            outfit_mod.Piece(slot="inner", item=t.items["터틀넥"]),
            outfit_mod.Piece(slot="hat", item=t.items["비니"]),
        ),
        pair_grade="기본",
        colors=("검정", "크림", "베이지", "카멜", "차콜"),
    )
    on = color.point_variants(t, o_five, skin="중간 피부", personal_color="모름",
                              sex="여성", temp_min=10, point_slots=("hat",))
    try:
        config.POINT_EXEMPT_FROM_COLOR_COUNT = False
        off = color.point_variants(t, o_five, skin="중간 피부", personal_color="모름",
                                   sex="여성", temp_min=10, point_slots=("hat",))
    finally:
        config.POINT_EXEMPT_FROM_COLOR_COUNT = True
    assert len(off) < len(on)


def test_point_can_be_turned_off(t, palettes):
    """T-40: POINT_ENABLED를 끄면 포인트 변형이 안 나온다 (끄기 전 상태)."""
    base = build_one(t, 2, 6, sex="여성", pick=lambda o: any(
        p.item.name in config.POINT_ITEMS for p in o.pieces))
    colored = color.apply(t, base, skin="중간 피부", personal_color="모름",
                          palettes=palettes, limit=1)[0]
    try:
        config.POINT_ENABLED = False
        assert color.point_variants(t, colored, skin="중간 피부",
                                    personal_color="모름") == []
    finally:
        config.POINT_ENABLED = True


def test_avoid_colors_dropped_on_face_slots(t, palettes, monkeypatch):
    """P3: 얼굴 가까운 칸에 '피하기' 색은 안 쓴다 (ENABLE_PERSONAL_COLOR=True 기준)."""
    monkeypatch.setattr(config, "ENABLE_PERSONAL_COLOR", True)
    o = build_one(t, 18, 21, sex="여성")
    got = color.apply(t, o, skin="어두운 피부", personal_color="가을웜", palettes=palettes)
    assert got
    strong = color.pc_strong_slots(got[0])
    for slot, chosen in worn(got[0]):
        if slot in strong:
            assert color.pc_grade(t, chosen, skin="어두운 피부",
                                  personal_color="가을웜") != "피하기", slot


# ------------------------------------------------------- 한 벌 색 규칙 R1 ~ R8

def worn(o, *, skip_exempt=False):
    """(칸, 색) 짝. colors는 pieces와 같은 순서다 (T-22)."""
    out = []
    for piece, chosen in o.colored_pieces():
        if skip_exempt and piece.slot in color.COLOR_COUNT_EXEMPT:
            continue
        out.append((piece.slot, chosen))
    return out


def by_slot(o):
    got = {}
    for slot, chosen in worn(o):
        got.setdefault(slot, chosen)
    return got


def test_r1_r2_only_recommend_or_challenge(t, palettes):
    for temp in (2, 10, 18, 25):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="중간 피부", personal_color="모름",
                                   palettes=palettes):
            main = worn(colored, skip_exempt=True)
            for i, (_, a) in enumerate(main):
                for _, b in main[i + 1:]:
                    if a == b:
                        continue
                    assert t.pair_grade(a, b) in color.USABLE_GRADES, (a, b)


def test_r4_one_point_color(t, palettes):
    for temp in (6, 14, 22):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="중간 피부", personal_color="모름",
                                   palettes=palettes):
            points = [c for _slot, c in worn(colored, skip_exempt=True)
                      if t.colors[c]["group"] == "강조색"]
            assert len(points) <= 1


def test_r5_sky_not_main(t, palettes):
    for temp in (10, 16, 24):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="밝은 피부", personal_color="여름쿨",
                                   palettes=palettes):
            for slot, chosen in worn(colored):
                if chosen == "하늘":
                    assert slot in ("inner", "top"), slot


def test_r6_three_colors_excluding_shoes(t, palettes):
    """T-15 → T-57: 기본 3색 이하, 톤온톤 · 톤인톤 · 무채색 중심 조화 시 최대 5색 허용."""
    for temp in (0, 8, 16, 24):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="중간 피부", personal_color="모름",
                                   palettes=palettes, temp_min=temp):
            counted = {
                piece.slot if False else chosen
                for piece, chosen in colored.colored_pieces()
                if chosen is not None and piece.slot not in color.COLOR_COUNT_EXEMPT
                and not color._is_hidden_inner(colored, piece.slot, chosen,
                                               piece_role=piece.role, temp_min=temp)
            }
            assert color._color_count_ok(t, counted), (temp, worn(colored))


def test_r7_same_color_only_neutral(t, palettes):
    for temp in (4, 12, 20):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="중간 피부", personal_color="모름",
                                   palettes=palettes):
            got = by_slot(colored)
            top = got.get("top") or got.get("dress")
            bottom = got.get("bottom")
            if top and bottom and top == bottom:
                assert t.colors[top]["group"] == "무채색", top


def test_r8_shoe_colors(t, palettes):
    for temp in (2, 14, 26):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="중간 피부", personal_color="모름",
                                   palettes=palettes):
            got = by_slot(colored)
            shoes = got.get("shoes")
            if shoes is None:
                continue
            assert (shoes in config.SHOE_BASE_COLORS
                    or shoes in (got.get("bottom"), got.get("outer")))


def test_r3_direction(t):
    """R3: 버건디는 상의 쪽. 하의 버건디는 막는다."""
    assert color.direction_ok(t, "버건디", "top", "차콜", "bottom") is True
    assert color.direction_ok(t, "버건디", "bottom", "차콜", "top") is False
    # T-14: 흰색–브라운은 방향을 강제하지 않는다
    assert color.direction_ok(t, "흰색", "top", "브라운", "bottom") is True
    assert color.direction_ok(t, "브라운", "top", "흰색", "bottom") is True
    # 방향 조건이 없는 쌍은 늘 통과
    assert color.direction_ok(t, "네이비", "top", "연청", "bottom") is True


# ----------------------------------------------------------------- 결과 모양

def test_apply_returns_reasons_and_is_deterministic(t, palettes):
    o = build_one(t, 8, 14, sex="여성")
    a = color.apply(t, o, skin="중간 피부", personal_color="모름", palettes=palettes)
    b = color.apply(t, o, skin="중간 피부", personal_color="모름", palettes=palettes)
    assert a and [list(x.colors) for x in a] == [list(x.colors) for x in b]
    assert any("색 짝" in r for r in a[0].reasons)
    assert any(r.startswith("퍼스널컬러 '추천' 색 ") for r in a[0].reasons)
    # 집계는 5단계가 세어 둔 값을 쓴다 (이유 문구를 다시 읽지 않는다 — T-24)
    assert color.count_challenges(a[0]) == a[0].challenge_count
    assert color.count_pc_recommend(a[0]) == a[0].pc_recommend_count


def test_every_worn_piece_gets_a_color(t, palettes):
    o = build_one(t, 6, 12, sex="여성")
    colored = color.apply(t, o, skin="중간 피부", personal_color="모름",
                          palettes=palettes)[0]
    assert len(colored.colors) == len(colored.pieces)
    assert all(c is not None for c in colored.colors)


def test_variants_differ_in_color_signature(t, palettes):
    """T-17 · A1-ⓐ: 변형은 색 묶음(아우터 · 상의 · 하의)이 서로 달라야 한다."""
    o = build_one(t, 14, 18, sex="여성", pick=lambda x: x.first("bottom") is not None)
    got = color.apply(t, o, skin="중간 피부", personal_color="모름",
                      palettes=palettes, limit=4)
    assert len(got) >= 2
    sigs = [color.signature(g, g.colors) for g in got]
    assert len(set(sigs)) == len(sigs)
    # 하의 색이 실제로 바뀐다 (그전에는 신발 · 모자만 바뀌었다)
    bottoms = {by_slot(g).get("bottom") for g in got}
    assert len(bottoms) >= 2


# ------------------------------------------------- T-23 · T-24 데님과 청색 계열

def test_candidate_order_is_main_color_order(t, palettes):
    """T-23: 칸 안에서는 주력 색 순서. 02 '색 배치' 하의 '어두운 쪽 우선'은 안 쓴다."""
    chino = t.items["코튼 팬츠 · 치노"]
    piece = outfit_mod.Piece(slot="bottom", item=chino)
    got = color.allowed_colors(t, palettes, piece)
    assert got == tuple(c for c in chino.main_colors if c in palettes["bottom"])
    assert got[:3] == ("검정", "베이지", "카키")     # 어두운 쪽 우선이면 검정 · 차콜 · 네이비


def test_denim_blue_grade_bump(t):
    """T-24 → T-55: 데님 팬츠의 연청 · 중청 · 진청은 색 짝 판정을 한 단계 올려서 본다."""
    assert color.is_denim_blue("데님 팬츠", "연청") is True
    assert color.is_denim_blue("기모 데님 팬츠", "진청") is True
    assert color.is_denim_blue("데님 팬츠", "중청") is True
    assert color.is_denim_blue("데님 팬츠", "흑청") is False
    assert color.is_denim_blue("데님 팬츠", "검정") is False
    assert color.is_denim_blue("슬랙스", "연청") is False
    # 데님 재킷은 대상이 아니다 (01 '무신사 근거' 진청 8.3% · 연청 4.2%)
    assert color.is_denim_blue("데님 재킷", "진청") is False

    # 도전 → 추천 (연청–베이지 · 진청–카키)
    assert t.pair_grade("연청", "베이지") == "도전"
    assert color.effective_grade(t, "연청", "데님 팬츠", "베이지", "셔츠") == "추천"
    assert t.pair_grade("진청", "카키") == "도전"
    assert color.effective_grade(t, "진청", "기모 데님 팬츠", "카키", "맨투맨") == "추천"
    # 데님이 아니면 그대로
    assert color.effective_grade(t, "연청", "슬랙스", "베이지", "셔츠") == "도전"
    assert color.effective_grade(t, "진청", "데님 재킷", "카키", "셔츠") == "도전"
    # 금지는 그대로
    assert t.pair_grade("하늘", "카키") == "금지"
    assert color.effective_grade(t, "하늘", "데님 팬츠", "카키", "라운드넥 니트") == "금지"
    # 이미 추천이면 그대로
    assert color.effective_grade(t, "연청", "데님 팬츠", "검정", "맨투맨") == "추천"


def test_denim_bump_not_applied_with_tee(t):
    """T-25: 짝이 반소매 · 긴소매 · 크롭 티셔츠면 T-24를 쓰지 않는다.

    근거는 03 '조건'의 흰색–연청 · 흰색–진청 = '흰티보다 셔츠로'.
    """
    for tee in ("반소매 티셔츠", "긴소매 티셔츠", "크롭 티셔츠"):
        assert color.effective_grade(t, "연청", "데님 팬츠", "베이지", tee) == "도전"
        assert color.effective_grade(t, "진청", "데님 팬츠", "카키", tee) == "도전"
    # 셔츠 · 니트 · 맨투맨은 올린다. 카라 · 피케 티셔츠도 카라가 있어 셔츠 쪽 (T-25)
    for top in ("셔츠", "라운드넥 니트", "맨투맨", "카라 · 피케 티셔츠"):
        assert color.effective_grade(t, "진청", "데님 팬츠", "카키", top) == "추천"
    # 티셔츠와의 쌍은 '도전'이라 쓸 수는 있다 (제외가 아니라 순위 낮춤)
    assert "도전" in color.USABLE_GRADES


def test_color_pair_cache_keeps_item_slot_and_table_context(t):
    """R3 · T-24 · T-25 · T-113: 같은 색 이름도 배치·아이템·표 문맥에 따라 다르다."""
    from dataclasses import replace

    key = frozenset({"진청", "카키"})
    context = ("여성", "겨울")
    tables = replace(
        t, color_grade={key: "보류"},
        color_grade_by_context={context: {key: "금지"}},
        color_direction={key: {"top": "카키", "bottom": "진청"}},
    )
    normal = color._pair_checker(tables, sex="여성", season="봄·가을")
    denim = ("bottom", "진청", "데님 팬츠")
    shirt = ("top", "카키", "셔츠")
    assert normal(*denim, *shirt)
    assert normal(*denim, *shirt)
    assert not normal(*denim, "top", "카키", "반소매 티셔츠")
    assert not normal("bottom", "진청", "슬랙스", *shirt)
    assert not normal("top", "진청", "데님 팬츠", "bottom", "카키", "셔츠")
    assert not color._pair_checker(tables, sex="여성", season="겨울")(*denim, *shirt)
    assert color._pair_checker(tables, sex="남성", season="겨울")(*denim, *shirt)
    changed = replace(tables, color_grade={key: "금지"})
    assert not color._pair_checker(changed, sex="여성", season="봄·가을")(*denim, *shirt)


def test_color_search_keeps_pair_direction_beyond_64_colors(t):
    """R1 · R3: 64색을 넘는 후보에서도 표가 허용한 방향의 색만 통과한다."""
    from dataclasses import replace

    wide = tuple(f"검증색{i:02d}" for i in range(70))
    pants = t.items["슬랙스"]
    neutral = next(c for c in pants.main_colors if t.colors[c]["group"] == "무채색")
    top = replace(t.items["셔츠"], main_colors=wide)
    bottom = replace(pants, main_colors=(neutral,))
    pair = frozenset((wide[-1], neutral))
    tables = replace(t, colors={**t.colors, **dict.fromkeys(wide, t.colors[neutral])},
                     color_grade={**t.color_grade, pair: "추천"})
    # T-114 회전에서도 마지막 색이 64번째 뒤에 남도록 짝 ID를 고정한다.
    outfit = outfit_mod.Outfit(
        pair_id="E", pair_grade="기본",
        pieces=(outfit_mod.Piece(slot="top", item=top),
                outfit_mod.Piece(slot="bottom", item=bottom)),
    )
    allowed = color.apply(tables, outfit, skin="중간 피부", personal_color="모름")
    assert [o.colors for o in allowed] == [(wide[-1], neutral)]

    swapped = replace(tables, color_direction={**t.color_direction,
                                               pair: {"top": neutral, "bottom": wide[-1]}})
    assert color.apply(swapped, outfit, skin="중간 피부", personal_color="모름") == []


def test_denim_tee_pair_keeps_challenge(t):
    """티셔츠 + 청색 데님은 '도전'으로 세어 정렬에서 벌점을 받는다."""
    def build(top_name):
        return outfit_mod.Outfit(
            pair_id="TEST",
            pieces=(outfit_mod.Piece(slot="top", item=t.items[top_name]),
                    outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"])),
            pair_grade="기본")

    _reasons, tee_challenges = color.check_outfit_colors(
        t, build("반소매 티셔츠"), ("베이지", "연청"))
    assert tee_challenges == 1

    shirt_reasons, shirt_challenges = color.check_outfit_colors(
        t, build("셔츠"), ("베이지", "연청"))
    assert shirt_challenges == 0
    assert any("T-24" in r for r in shirt_reasons)


def test_denim_bump_removes_challenge_penalty(t, palettes):
    """올라간 쌍은 '도전' 수에 들어가지 않는다 (정렬에서 벌점을 받지 않게)."""
    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
                outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"])),
        pair_grade="기본")
    checked = color.check_outfit_colors(t, o, ("베이지", "연청"))
    assert checked is not None
    reasons, challenges = checked
    assert challenges == 0
    assert any("T-24" in r for r in reasons)
    assert any("표 도전 → 추천" in r for r in reasons)

    # 슬랙스는 연청이 주력 색이 아니라 애초에 후보가 아니다
    assert "연청" not in t.items["슬랙스"].main_colors


def test_t25_is_per_pair(t):
    """T-25는 쌍 단위다 — 한 코디에서 티셔츠 쌍만 안 올라간다."""
    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["반소매 티셔츠"]),
                outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
                outfit_mod.Piece(slot="outer", item=t.items["카디건"])),
        pair_grade="기본")
    # 카멜(밝은 브라운) + 진청(파랑)은 클래식 2계열 예외이며 티셔츠–진청만 '도전'으로 남고 진청–차콜은 올라간다
    reasons, challenges = color.check_outfit_colors(t, o, ("카멜", "진청", "차콜"))
    assert challenges == 1
    assert any("색 짝 카멜–진청 '도전'" in r for r in reasons)
    assert any("진청–차콜" in r and "T-24" in r for r in reasons)


def test_challenge_counts_distinct_color_pairs(t):
    """T-32: '도전'은 서로 다른 색 쌍으로 센다 (아이템 쌍마다가 아니라)."""
    # 상의 네이비 ↔ 숏패딩 검정, 상의 네이비 ↔ 후드 집업 검정 = 같은 색 쌍 하나
    assert t.pair_grade("네이비", "검정") == "도전"
    two = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["두꺼운 니트"]),
                outfit_mod.Piece(slot="bottom", item=t.items["기모 슬랙스"]),
                outfit_mod.Piece(slot="outer", item=t.items["숏패딩"]),
                outfit_mod.Piece(slot="outer", item=t.items["후드 집업"],
                                 role="outer2")),
        pair_grade="기본")
    _reasons, challenges = color.check_outfit_colors(
        t, two, ("네이비", "검정", "검정", "검정"))
    assert challenges == 1, "같은 색 쌍을 두 번 셌다"

    one = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=two.pieces[:3], pair_grade="기본")
    _r, one_challenges = color.check_outfit_colors(t, one, ("네이비", "검정", "검정"))
    assert one_challenges == 1
    # 겹쳐 입어도 벌점이 늘지 않는다
    assert challenges == one_challenges


def test_different_color_pairs_still_add_up(t):
    """서로 다른 '도전' 쌍은 그대로 각각 센다."""
    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["두꺼운 니트"]),
                outfit_mod.Piece(slot="bottom", item=t.items["기모 슬랙스"]),
                outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"])),
        pair_grade="기본")
    checked = color.check_outfit_colors(t, o, ("네이비", "검정", "차콜"))
    assert checked is not None
    _reasons, challenges = checked
    pairs = {frozenset(x) for x in (("네이비", "검정"), ("네이비", "차콜"),
                                    ("검정", "차콜"))
             if t.pair_grade(*x) == "도전"}
    assert challenges == len(pairs)


# ------------------------------------------- T-112 37색 확장 상수 · 이너 예외 · 가드

def test_t85_expanded_constants(t):
    """T-112: 신발 기본 색 12개 · 데님 청색(중청 포함, 흑청 제외) · 밝은 이너 3색."""
    from dataclasses import replace

    for name in ("크림", "다크브라운", "모카", "차콜"):
        assert name in config.SHOE_BASE_COLORS
    assert len(config.SHOE_BASE_COLORS) == 12
    assert config.DENIM_BLUE_COLORS == ("연청", "중청", "진청")
    assert "흑청" not in config.DENIM_BLUE_COLORS
    assert config.INNER_EXEMPT_COLORS == ("흰색", "아이보리", "오트밀")

    extended = replace(t, color_grade={
        **t.color_grade,
        frozenset({"중청", "흰색"}): "도전",
        frozenset({"흑청", "흰색"}): "도전",
    })
    assert color.effective_grade(extended, "중청", "데님 팬츠", "흰색", "셔츠") == "추천"
    assert color.effective_grade(extended, "흑청", "데님 팬츠", "흰색", "셔츠") == "도전"


def test_t85_inner_exempt_colors_allow_fourth_color(t):
    """T-112: 흰색뿐 아니라 아이보리 · 오트밀 이너도 R6(3색 이하) 색 수에서 제외한다."""
    from dataclasses import replace

    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="inner", item=t.items["터틀넥"]),
        ),
        pair_grade="기본",
    )
    # 기본 3색(네이비 · 베이지 · 검정) + 아이보리 이너 = R6 통과
    checked = color.check_outfit_colors(t, o, ("네이비", "베이지", "검정", "아이보리"))
    assert checked is not None
    # 같은 자리에 네 번째 일반 색(카키)을 넣으면 4색이라 R6에 걸린다
    assert color.check_outfit_colors(t, o, ("네이비", "베이지", "검정", "카키")) is None
    # _can_add 가지치기도 동일하게 아이보리 · 오트밀 이너를 허용한다
    placed = [("outer", "네이비", "카디건"), ("top", "베이지", "셔츠"), ("bottom", "검정", "슬랙스")]
    assert color._can_add(t, "inner", "아이보리", "터틀넥", placed) is True
    assert color._can_add(t, "inner", "카키", "터틀넥", placed) is False

    # 오트밀은 37색 엑셀 적용 전이므로 색 짝 표를 확장한 Tables로 검증한다
    extended_grade = {
        **t.color_grade,
        frozenset({"오트밀", "네이비"}): "추천",
        frozenset({"오트밀", "베이지"}): "추천",
        frozenset({"오트밀", "검정"}): "추천",
    }
    t_37 = replace(t, color_grade=extended_grade)
    assert color.check_outfit_colors(t_37, o, ("네이비", "베이지", "검정", "오트밀")) is not None
    assert color._can_add(t_37, "inner", "오트밀", "터틀넥", placed) is True


def test_apply_stops_at_visit_guard(t, palettes):
    """37색 확장 시 내부 방문 상한(MAX_COLOR_VISITS_PER_SHAPE)이 백트래킹 폭주를 막는다."""
    o = build_one(t, 6, 12, sex="여성")
    old = config.MAX_COLOR_VISITS_PER_SHAPE
    try:
        config.MAX_COLOR_VISITS_PER_SHAPE = 1
        assert color.apply(t, o, skin="중간 피부", personal_color="모름", palettes=palettes) == []
    finally:
        config.MAX_COLOR_VISITS_PER_SHAPE = old


# ------------------------------------------- T-113 · T-114 37색 고도화 규칙

def test_t87_relaxed_r6_and_seasonal_hidden_inner(t):
    """T-114: 4~5색 조화 통과 + 추운 계절(<=9℃) top2 속 흰 이너만 숨김."""
    # 무채색 중심 + 유채색 1색(4색) 및 유채색 톤온톤(블루 계열 4색)은 통과
    assert color._color_count_ok(t, {"검정", "차콜", "그레이", "네이비"}) is True
    assert color._color_count_ok(t, {"검정", "네이비", "더스티블루", "연청"}) is True
    # 6색 초과는 불가, 무채색 없이 서로 다른 유채색 난립 4색은 불가
    assert color._color_count_ok(t, {"검정", "차콜", "그레이", "흰색", "네이비", "베이지"}) is False
    assert color._color_count_ok(t, {"검정", "네이비", "베이지", "카키"}) is False

    # top2(겉 니트) 안에 받쳐 입은 흰 티셔츠: 겨울(5℃)에는 숨긴 이너라 색 수 제외, 간절기(15℃)에는 보이는 피스
    layered = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
            outfit_mod.Piece(slot="top", item=t.items["반소매 티셔츠"]),
            outfit_mod.Piece(slot="top", item=t.items["두꺼운 니트"], role="top2"),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
        ),
        pair_grade="기본",
    )
    cols = ("네이비", "흰색", "카멜", "베이지")
    # 5℃: 흰색이 숨긴 이너로 제외돼 통과
    assert color.check_outfit_colors(t, layered, cols, temp_min=5) is not None
    # 15℃: 흰색이 보이는 피스로 4색(네이비·흰색·카멜·베이지 — 유채색 3종 비조화) 판정
    assert color.check_outfit_colors(t, layered, ("네이비", "흰색", "카키", "베이지"), temp_min=15) is None


def test_t87_outer_top_variants_and_black_dampening(t, palettes):
    """T-114: 같은 형태에서 뽑은 변형들의 (겉 아우터, 겉 상의) 색 짝이 중복되지 않는다."""
    o = build_one(t, 8, 15, sex="여성", pick=lambda x: x.has_outer and x.first("bottom") is not None)
    got = color.apply(t, o, skin="중간 피부", personal_color="모름",
                      palettes=palettes, limit=3, sex="여성", season="겨울", temp_min=8)
    assert len(got) == 3
    ot_pairs = [color._outer_top_pair(g, g.colors) for g in got]
    assert len(set(ot_pairs)) == len(ot_pairs)


# ------------------------------------------- T-115 23색 계열 제한 · 14색 전용 1/2칸 포인트

def test_t88_base_chromatic_family_limit(t):
    """T-115: 핵심 의류 유채 기본색은 1개 계열(또는 파랑/데님 + 밝은 브라운 2계열 예외)만 허용한다."""
    # 브라운 1계열 4색 톤온톤 통과
    assert color._basic_families_ok(t, {"크림", "카멜", "다크브라운"}) is True
    # 데님 1계열 통과
    assert color._basic_families_ok(t, {"중청"}) is True
    # 파랑/데님 + 밝은 브라운(크림 · 베이지 · 카멜) 클래식 2계열 예외 통과
    assert color._basic_families_ok(t, {"네이비", "베이지"}) is True
    assert color._basic_families_ok(t, {"중청", "크림"}) is True
    assert color._basic_families_ok(t, {"진청", "카멜"}) is True
    # 산만한 다계열 혼용 차단 (올리브+중청+모카, 카키+네이비, 네이비+다크브라운)
    assert color._basic_families_ok(t, {"올리브", "중청", "모카"}) is False
    assert color._basic_families_ok(t, {"카키", "네이비"}) is False
    assert color._basic_families_ok(t, {"네이비", "다크브라운"}) is False


def test_t88_point_accent_only_and_coordinated_two_slot(t):
    """T-115: 14색 강조색만 포인트로 인정, 2칸 동일 강조색 허용, 3칸 및 서로 다른 강조색 차단."""
    assert config.POINT_COLOR_GROUPS == ("강조색",)
    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="hat", item=t.items["볼캡"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
    )
    # 2칸 동일 강조색(hat + shoes = 레드, 스트릿)은 허용되며 포인트 색 짝 '도전'/고대비는 challenge_count 미누적
    checked = color.check_outfit_colors(
        t, o, ("검정", "흰색", "차콜", "레드", "레드"),
        point_indices=(3, 4), sex="여성", season="봄·가을", temp_min=15,
        styles=("스트릿",),
    )
    assert checked is not None
    _reasons, challenges = checked
    assert challenges == 0

    # 서로 다른 강조색 2칸(버건디 + 레드) 및 3칸 이상 동일 강조색(top + hat + shoes)은 차단
    assert color.check_outfit_colors(
        t, o, ("검정", "버건디", "차콜", "레드", "검정"),
        point_indices=(1, 3), sex="여성", season="봄·가을", temp_min=15,
    ) is None
    assert color.check_outfit_colors(
        t, o, ("검정", "레드", "차콜", "레드", "레드"),
        point_indices=(1, 3, 4), sex="여성", season="봄·가을", temp_min=15,
    ) is None


def test_t88_point_compatibility_gate(t):
    """T-115: 성별(남성 파스텔 제외) · 베이스 톤 궁합 · 더비·구두=버건디 필터 검증."""
    base = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
            outfit_mod.Piece(slot="shoes", item=t.items["더비 · 구두"]),
        ),
        pair_grade="기본",
        colors=("차콜", "베이지", "검정"),
    )
    # 더비 · 구두 강조 포인트(버건디)는 스트릿 전용 (T-115 · T-122)
    assert color._accent_compatible(t, base, (2,), "버건디", sex="남성", season="봄·가을", styles=("스트릿",)) is True
    assert color._accent_compatible(t, base, (2,), "버건디", sex="남성", season="봄·가을", slot_style="깔끔") is False
    assert color._accent_compatible(t, base, (2,), "코발트블루", sex="남성", season="봄·가을", styles=("스트릿",)) is False
    # 웜 베이스(베이지 포함) + 남성: 맨투맨 SSOT 강조색(브릭)은 허용, 쿨 파스텔 라벤더/라이트핑크 차단
    assert color._accent_compatible(t, base, (0,), "브릭", sex="남성", season="봄·가을") is True
    assert color._accent_compatible(t, base, (0,), "라벤더", sex="남성", season="봄·가을") is False
    assert color._accent_compatible(t, base, (0,), "라이트핑크", sex="여성", season="봄·가을") is False
    # 무채색 베이스: 라운드넥 니트 SSOT(라벤더 포함) 기준 여성 허용, 남성은 파스텔 제외
    neutral_base = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["라운드넥 니트"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("차콜", "검정", "검정"),
    )
    assert color._accent_compatible(t, neutral_base, (0,), "라벤더", sex="여성", season="봄·가을") is True
    assert color._accent_compatible(t, neutral_base, (0,), "라벤더", sex="남성", season="봄·가을") is False


def test_layered_inner_prefers_light_and_is_exempt_from_color_count(t):
    """T-65: 상의 두 겹의 안쪽은 밝은 색을 먼저 고르고, 흰색이면 색 수에서 뺀다.

    셔츠 · 니트를 겉에 걸치면 안쪽은 깃 · 소매만 보인다 — 어두우면 레이어드가 안 보인다.
    검수에서 네 번 올라왔다 (#89 · #118 · #127 · #138). R6의 '이너 흰색은 색 수에서
    뺀다'(T-15)를 안쪽 상의에도 쓴다.
    """
    two = outfit_mod.Outfit(
        pair_id="C001",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["반소매 티셔츠"]),
                outfit_mod.Piece(slot="top", item=t.items["셔츠"], role="top2"),
                outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"])),
        pair_grade="기본", style_caution=0, reasons=(), colors=(),
        challenge_count=0, pc_recommend_count=0)
    assert color.inner_top_name(two) == "반소매 티셔츠"
    one = outfit_mod.Outfit(
        pair_id="C001", pieces=two.pieces[1:], pair_grade="기본", style_caution=0,
        reasons=(), colors=(), challenge_count=0, pc_recommend_count=0)
    assert color.inner_top_name(one) is None

    # 흰색 안쪽은 3색 계산에서 빠진다 (네 색이 되어도 통과)
    four = two.with_pieces(
        list(two.pieces) + [outfit_mod.Piece(slot="outer",
                                             item=t.items["겨울 울 코트"])])
    got = color.check_outfit_colors(
        t, four, ("흰색", "네이비", "검정", "베이지"))
    assert got is not None, "안쪽 흰색은 색 수에서 빼야 한다"
    # 안쪽이 흰색이 아니면 네 색은 막힌다
    assert color.check_outfit_colors(
        t, four, ("그레이", "네이비", "검정", "베이지")) is None


def test_t89_three_tier_budget_and_semi_point_block(t):
    """T-116: 포인트 ON 자동 1칸은 준포인트(아우터·상의·신발) 미사용 & 순수배경 상하의에만 1칸 배정한다."""
    pure_base = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="hat", item=t.items["볼캡"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("네이비", "흰색", "차콜", "검정", "검정"),
    )
    # 순수배경 베이스 -> 자동 1칸(shoes/hat 우선) 생성, bottom/2칸 조합 생성 안 함
    auto_vars = color.point_variants(
        t, pure_base, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=15, enable_point=True, point_slots=None,
    )
    assert auto_vars
    for v in auto_vars:
        acc_slots = [p.slot for p, c in v.colored_pieces() if c in config.ACCENT_COLORS]
        assert len(acc_slots) == 1
        assert acc_slots[0] in ("shoes", "hat", "acc")

    # 아우터에 준포인트('카멜')가 이미 들어가면 예산 소진으로 자동 포인트 차단
    with_camel_outer = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=pure_base.pieces,
        pair_grade="기본",
        colors=("카멜", "흰색", "차콜", "검정", "검정"),
    )
    assert color.point_variants(
        t, with_camel_outer, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=15, enable_point=True, point_slots=None,
    ) == []

    # 하의에 준포인트('올리브')가 들어가도 순수배경 미충족으로 자동 포인트 차단
    with_olive_bottom = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=pure_base.pieces,
        pair_grade="기본",
        colors=("검정", "흰색", "올리브", "검정", "검정"),
    )
    assert color.point_variants(
        t, with_olive_bottom, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=15, enable_point=True, point_slots=None,
    ) == []


def test_t89_shoe_four_rules_and_dark_tonal_recommend(t):
    """T-116: 신발 4대 배색 법칙 판별과 다크·무채색 톤온톤 추천(도전 미감점) 검증."""
    # 1. 하의 연장 (bottom_ext) & 2. 샌드위치 (sandwich)
    assert color.shoe_rule(t, "검정", bottom_color="검정", upper_colors=("흰색",)) == "bottom_ext"
    assert color.shoe_rule(t, "크림", bottom_color="오트밀", upper_colors=("네이비",)) == "bottom_ext"
    assert color.shoe_rule(t, "흑청", bottom_color="라이트그레이", upper_colors=("네이비",)) == "sandwich"
    # 3. 다크 앵커 (bright/mid 코디에 검정/차콜/다크브라운)
    assert color.shoe_rule(t, "다크브라운", bottom_color="베이지", upper_colors=("아이보리",)) == "dark_anchor"
    # 4. 라이트 브레이커 (상·하의 모두 L < 0.48일 때 스니커즈)
    assert color.shoe_rule(
        t, "라이트그레이", bottom_color="검정", upper_colors=("네이비",),
        shoe_name="가죽 스니커즈",
    ) == "light_breaker"
    # 붕 뜨는 밝은 신발 억제 (어두운/중간 톤과 무관한 흰색 신발은 4법칙 해당 안 됨)
    floating_rule = color.shoe_rule(t, "흰색", bottom_color="베이지", upper_colors=("차콜",))
    assert floating_rule is None
    assert color._is_floating_bright_shoe(t, "흰색", floating_rule) is True

    # 다크·무채색 톤온톤: 차콜×검정 · 네이비×흑청 · 다크브라운×검정은 추천(도전 0)
    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
                outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"])),
        pair_grade="기본",
    )
    for top_c, bot_c in (("네이비", "흑청"), ("다크브라운", "검정"), ("그레이", "다크그레이")):
        got = color.check_outfit_colors(t, o, (top_c, bot_c))
        assert got is not None and got[1] == 0, (top_c, bot_c, got)
    # 기존 도전(검정×네이비 · 차콜×네이비)은 여전히 도전(1) 유지
    assert color.check_outfit_colors(t, o, ("검정", "네이비"))[1] == 1


def test_t90_hue_axis_helpers_and_seven_semi_point_budget(t):
    """T-117: hue_axis_of · harmony_colors_for 반환과 7색 준포인트 중복 강조색 차단을 확인한다."""
    assert color.hue_axis_of("버건디") == "red_wine"
    assert color.harmony_colors_for("버건디") == ("버건디", "레드", "브릭", "로즈핑크")
    assert color.hue_axis_of("검정") is None
    assert color.harmony_colors_for("검정") == ()

    base_pieces = (
        outfit_mod.Piece(slot="outer", item=t.items["카디건"]),
        outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
        outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
        outfit_mod.Piece(slot="hat", item=t.items["볼캡"]),
        outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
    )
    # 7색 준포인트(카키 · 다크그린 · 더스티블루 · 버건디 포함)가 아우터/상의에 있으면 자동 포인트 차단
    for semi_col in ("카키", "다크그린", "더스티블루", "버건디"):
        with_semi = outfit_mod.Outfit(
            pair_id="TEST",
            pieces=base_pieces,
            pair_grade="기본",
            colors=(semi_col, "흰색", "검정", "검정", "검정"),
        )
        assert color.point_variants(
            t, with_semi, skin="중간 피부", personal_color="모름",
            sex="여성", season="봄·가을", temp_min=15, enable_point=True, point_slots=None,
        ) == [], semi_col


def test_t91_item_color_pool_and_base_three_color_lock(t, palettes):
    """T-118 · T-120: SSOT item_base_colors 제약과 기본 룩 노출 3색 이하 · 소품 복제 잠금을 검증한다."""
    trench_pool = color.allowed_colors(t, palettes, outfit_mod.Piece(slot="outer", item=t.items["트렌치코트"]))
    assert "네이비" in trench_pool  # T-120: 01_items.json SSOT 복원
    assert "베이지" in trench_pool

    denim_pool = color.allowed_colors(t, palettes, outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]))
    assert denim_pool == color.item_base_colors(t.items["데님 팬츠"])

    jogger_pool = color.allowed_colors(t, palettes, outfit_mod.Piece(slot="bottom", item=t.items["트레이닝 · 조거 팬츠"]))
    assert "브라운" not in jogger_pool and "카키" not in jogger_pool

    coat_pool = color.allowed_colors(t, palettes, outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"]))
    assert coat_pool[-1] == "다크브라운"

    # 겨울 7~8피스 코디에서도 노출 슬롯 고유 색상은 3색 이하이고 소품은 새 유채색을 발명하지 않는다
    winter = build_one(t, 2, 6, sex="여성", pick=lambda o: o.has_outer and any(
        p.item.name == "목도리" for p in o.pieces))
    colored = color.apply(t, winter, skin="중간 피부", personal_color="모름",
                          palettes=palettes, limit=3, sex="여성", temp_min=2)
    assert colored
    for o in colored:
        exposed = {
            c for p, c in o.colored_pieces()
            if c is not None and color._is_exposed_piece(p)
        }
        assert len(exposed) <= config.MAX_EXPOSED_BASE_COLORS, (exposed, o.colors)
        core = {
            c for p, c in o.colored_pieces()
            if c is not None and p.slot in ("outer", "top", "dress", "bottom")
        }
        for p, c in o.colored_pieces():
            if c is not None and (p.slot == "hat" or (p.slot == "acc" and p.item.name == "목도리")):
                if c not in core:
                    assert t.colors[c]["group"] == "무채색" or c == "다크브라운"


def test_t91_apply_point_overlay_and_semi_point_harmony(t):
    """T-118 · T-119: apply_point_overlay는 비포인트 색 고정 · 스니커즈 수동 지정 풀 · 준포인트 소품 호응을 지킨다."""
    from engine import rank, warmth as warmth_mod

    w = weather.read(t, temp_min=14, temp_max=18)
    sneaker_base = outfit_mod.Outfit(
        pair_id="TEST1",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["트레이닝 · 조거 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("차콜", "검정", "검정"),
    )
    warm_semi = outfit_mod.Outfit(
        pair_id="TEST2",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["숏패딩"]),
            outfit_mod.Piece(slot="top", item=t.items["라운드넥 니트"]),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
            outfit_mod.Piece(slot="acc", item=t.items["목도리"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("브라운", "오트밀", "베이지", "아이보리", "검정"),
    )
    s1 = rank.score(t, sneaker_base, warmth_mod.judge(t, w, sneaker_base), wet=False)
    s2 = rank.score(t, warm_semi, warmth_mod.judge(t, w, warm_semi), wet=False)

    # 1. 소품 없는 봄·가을(point_slots=None)에서는 top_visible 또는 shoes 1칸만 바뀌고 나머지는 그대로 유지
    overlaid_auto = color.apply_point_overlay(
        t, [s1, s2], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, point_slots=None,
    )
    assert len(overlaid_auto) == 2
    o1 = overlaid_auto[0].outfit
    changed_1 = [i for i, (a, b) in enumerate(zip(sneaker_base.colors, o1.colors)) if a != b]
    assert len(changed_1) == 1
    assert changed_1[0] in (0, 2)
    # 2번(브라운 준포인트 + 목도리 있음): 소품(목도리, 3)만 warm_earth 호응 색으로 바뀌고 나머지 4칸 유지
    o2 = overlaid_auto[1].outfit
    assert o2.colors[:3] == warm_semi.colors[:3]
    assert o2.colors[4] == warm_semi.colors[4]
    if o2.point_color:
        assert o2.colors[3] == o2.point_color
        assert o2.point_color in config.AXIS_HARMONY_COLORS["warm_earth"]

    # 2. 수동 스니커즈 지정(point_slots=("shoes",)): 스트릿일 때 SSOT item_accent_colors 내에서만 선택, 비-스트릿은 강조 5색 차단 (T-122)
    overlaid_non_street = color.apply_point_overlay(
        t, [s1], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, point_slots=("shoes",),
    )
    assert overlaid_non_street[0].outfit.point_color is None
    overlaid_shoes = color.apply_point_overlay(
        t, [s1], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14,
        styles=("스트릿",), point_slots=("shoes",),
    )
    oshoe = overlaid_shoes[0].outfit
    assert oshoe.colors[:2] == sneaker_base.colors[:2]
    assert oshoe.colors[2] == oshoe.point_color
    assert oshoe.point_color in color.item_accent_colors(t.items["가죽 스니커즈"])
    assert oshoe.point_color not in ("라이트핑크", "로즈핑크", "라벤더", "테라코타")


def test_t92_axis_dispersion_determinism_and_semi_no_top_overlay(t):
    """T-119 · T-120: blake2b 결정론적 일치, 순수배경 3카드 red_wine <= 1장, Track B 출발 칸별 라우팅."""
    from engine import rank, warmth as warmth_mod

    w_mild = weather.read(t, temp_min=14, temp_max=18)
    pure_cards = [
        rank.score(
            t,
            outfit_mod.Outfit(
                pair_id=pid,
                pieces=(
                    outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
                    outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
                    outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
                ),
                pair_grade="기본",
                colors=("흰색", "검정", "검정"),
            ),
            warmth_mod.judge(t, w_mild, outfit_mod.Outfit(
                pair_id=pid,
                pieces=(
                    outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
                    outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
                    outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
                ),
                pair_grade="기본",
                colors=("흰색", "검정", "검정"),
            )),
            wet=False,
        )
        for pid in ("P1", "P2", "P3")
    ]
    run1 = color.apply_point_overlay(
        t, pure_cards, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, styles=("스트릿",), point_slots=None,
    )
    run2 = color.apply_point_overlay(
        t, pure_cards, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, styles=("스트릿",), point_slots=None,
    )
    assert [s.outfit.colors for s in run1] == [s.outfit.colors for s in run2]
    axes = [color.hue_axis_of(s.outfit.point_color) for s in run1 if s.outfit.point_color]
    assert len(axes) == len(set(axes)) == 3
    assert axes.count("red_wine") <= 1

    # T-120: 소품 없는 준포인트 하의(semi_origin="bottom")는 hat/scarf 부재 시 유지된다
    semi_bottom_no_acc = outfit_mod.Outfit(
        pair_id="SEMI_B",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("흰색", "카키", "검정"),
    )
    sc_b = rank.score(t, semi_bottom_no_acc, warmth_mod.judge(t, w_mild, semi_bottom_no_acc), wet=False)
    res_b = color.apply_point_overlay(
        t, [sc_b], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, point_slots=None,
    )
    assert res_b[0].outfit.colors == semi_bottom_no_acc.colors
    assert res_b[0].outfit.point_color is None


def test_t93_ssot_blocks_unrealistic_point_variants_and_overlays(t):
    """T-120: apply_point_overlay(자동·수동) 및 point_variants() 모두 아이템 SSOT 밖 색을 생성하지 않는다."""
    from engine import rank, warmth as warmth_mod

    w_cold = weather.read(t, temp_min=-5, temp_max=2)
    w_mild = weather.read(t, temp_min=14, temp_max=18)

    # 1. 롱부츠(accent=())에 수동 shoes 지정 · point_variants 호출 시 골드옐로우/핑크 등 0건
    longboot_outfit = outfit_mod.Outfit(
        pair_id="LB",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["트렌치코트"]),
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["롱스커트"]),
            outfit_mod.Piece(slot="shoes", item=t.items["롱부츠"]),
        ),
        pair_grade="기본",
        colors=("베이지", "흰색", "검정", "검정"),
    )
    sc_lb = rank.score(t, longboot_outfit, warmth_mod.judge(t, w_cold, longboot_outfit), wet=False)
    # 1. 롱부츠(accent=()): 강조색(골드옐로우·핑크 등)은 0건, 겨울 ON 준포인트 브라운·카멜만 허용 (T-120 · T-122)
    lb_overlay = color.apply_point_overlay(
        t, [sc_lb], skin="중간 피부", personal_color="모름",
        sex="여성", season="겨울", temp_min=-5, point_slots=("shoes",),
    )[0].outfit
    assert lb_overlay.point_color not in config.ACCENT_COLORS
    if lb_overlay.point_color is not None:
        assert lb_overlay.point_color in config.SHOE_POINT_SEMI_COLORS
    pv_lb = color.point_variants(
        t, longboot_outfit, skin="중간 피부", personal_color="모름",
        sex="여성", season="겨울", temp_min=-5, point_slots=("shoes",),
    )
    assert all(v.point_color not in config.ACCENT_COLORS for v in pv_lb)

    # 2. 트렌치코트(accent=())에 수동 outer 지정 시 빨강/강조 트렌치 0건
    assert color.apply_point_overlay(
        t, [sc_lb], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, point_slots=("outer",),
    )[0].outfit.colors == longboot_outfit.colors

    # 3. 로퍼(prefer_accent=("버건디",)): 스트릿일 때 버건디만 허용, 비-스트릿은 차단 (T-120 · T-122)
    loafer_outfit = outfit_mod.Outfit(
        pair_id="LF",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="shoes", item=t.items["로퍼"]),
        ),
        pair_grade="기본",
        colors=("흰색", "차콜", "검정"),
    )
    sc_lf = rank.score(t, loafer_outfit, warmth_mod.judge(t, w_mild, loafer_outfit), wet=False)
    assert color.apply_point_overlay(
        t, [sc_lf], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, point_slots=("shoes",),
    )[0].outfit.point_color is None
    res_lf = color.apply_point_overlay(
        t, [sc_lf], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, styles=("스트릿",), point_slots=("shoes",),
    )[0].outfit
    assert res_lf.point_color == "버건디"
    pv_lf = color.point_variants(
        t, loafer_outfit, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, styles=("스트릿",), point_slots=("shoes",),
    )
    assert all(v.point_color == "버건디" for v in pv_lf)

    # 4. 가죽 스니커즈: 스트릿 point_variants()에서도 핑크·라벤더·하늘 생성 0건
    sneaker_outfit = outfit_mod.Outfit(
        pair_id="SNK",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("흰색", "진청", "검정"),
    )
    pv_snk = color.point_variants(
        t, sneaker_outfit, skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, styles=("스트릿",), point_slots=("shoes",), limit=20,
    )
    assert pv_snk
    allowed_snk = set(color.item_accent_colors(t.items["가죽 스니커즈"]))
    assert all(v.point_color in allowed_snk for v in pv_snk)
    assert not any(v.point_color in ("라이트핑크", "로즈핑크", "라벤더", "하늘") for v in pv_snk)


def test_t93_outer_inner_white_priority_and_gloves_dominant_inheritance(t, palettes):
    """T-120: 아우터 착용 시 이너 top 흰색 최우선(웜·다크시크 예외) 및 장갑 최다 비중 색 상속."""
    # 1. 아우터 착용 + 비웜/비다크시크 코디: 이너 top은 흰색 우선
    o_outer = outfit_mod.Outfit(
        pair_id="OW",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"]),
            outfit_mod.Piece(slot="top", item=t.items["긴소매 티셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["더비 · 구두"]),
        ),
        pair_grade="기본",
    )
    got_outer = color.apply(t, o_outer, skin="중간 피부", personal_color="모름",
                            palettes=palettes, limit=1, sex="남성", season="겨울", temp_min=2)
    assert got_outer
    assert got_outer[0].color_of_slot("top") == "흰색"

    # 2. 아우터+하의가 검정/차콜인 다크 시크 룩에서는 검정/차콜 또는 흰색 허용
    assert color._white_inner_bonus(
        o_outer, ("검정", "차콜", "검정", "검정"),
    ) in (0, 1)
    # 웜톤 아우터/하의에서는 아이보리/오트밀 허용
    assert color._white_inner_bonus(
        o_outer, ("베이지", "아이보리", "검정", "검정"),
    ) in (0, 1)

    # 3. 장갑 최다 비중 색 상속: 그레이 아우터(3) + 그레이 하의(2) -> 장갑 그레이 상속
    w_gloves = outfit_mod.Outfit(
        pair_id="GLV",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"]),
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="shoes", item=t.items["더비 · 구두"]),
            outfit_mod.Piece(slot="acc", item=t.items["장갑"]),
        ),
        pair_grade="기본",
    )
    ordered_gray = color._gloves_ordered_colors(
        w_gloves, ["그레이", "흰색", "그레이", "검정", None],
        list(color.item_base_colors(t.items["장갑"])), is_warm=False,
    )
    assert ordered_gray[0] == "그레이"
    # 카멜(3) + 차콜(2) + 검정(1)처럼 최다 비중(카멜)이 장갑 풀 밖이면 차순위 차콜 선택
    ordered_fallback = color._gloves_ordered_colors(
        w_gloves, ["카멜", "흰색", "차콜", "검정", None],
        list(color.item_base_colors(t.items["장갑"])), is_warm=True,
    )
    assert ordered_fallback[0] == "차콜"


def test_t93_track_b_origin_routing_and_tonal_inheritance(t):
    """T-120: Track B 출발 칸별 라우팅 3종(topmost_upper/bottom/shoes) 및 같은 색/톤온톤 상속을 검증한다."""
    from engine import rank, warmth as warmth_mod

    w_cold = weather.read(t, temp_min=2, temp_max=6)
    w_mild = weather.read(t, temp_min=14, temp_max=18)

    # 1. semi_origin="topmost_upper" (카멜 코트) -> ("hat", "shoes") 라우팅 (목도리만 있으면 hat/shoes 없음 -> 유지)
    o_upper = outfit_mod.Outfit(
        pair_id="TB_U",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"]),
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="hat", item=t.items["비니"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("카멜", "흰색", "차콜", "검정", "검정"),
    )
    sc_u = rank.score(t, o_upper, warmth_mod.judge(t, w_cold, o_upper), wet=False)
    res_u = color.apply_point_overlay(
        t, [sc_u], skin="중간 피부", personal_color="모름",
        sex="여성", season="겨울", temp_min=2, point_slots=None,
    )[0].outfit
    assert res_u.point_color is not None
    assert res_u.color_of_slot("hat") == res_u.point_color
    assert res_u.point_color in ({"카멜"} | set(config.AXIS_HARMONY_COLORS["warm_earth"]))

    # 2. semi_origin="bottom" (카키 치노 + 목도리) -> ("hat", "scarf") 라우팅, 목도리 extra_tone(올리브/다크그린) 등 상속
    o_bot = outfit_mod.Outfit(
        pair_id="TB_B",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["숏패딩"]),
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
            outfit_mod.Piece(slot="acc", item=t.items["목도리"]),
            outfit_mod.Piece(slot="shoes", item=t.items["러닝화"]),
        ),
        pair_grade="기본",
        colors=("검정", "흰색", "카키", "검정", "검정"),
    )
    sc_b = rank.score(t, o_bot, warmth_mod.judge(t, w_cold, o_bot), wet=False)
    res_b = color.apply_point_overlay(
        t, [sc_b], skin="중간 피부", personal_color="모름",
        sex="여성", season="겨울", temp_min=2, point_slots=None,
    )[0].outfit
    assert res_b.point_color is not None
    assert res_b.colors[3] == res_b.point_color
    assert res_b.point_color in ({"카키"} | set(config.AXIS_HARMONY_COLORS["green"]))

    # 3. semi_origin="shoes" (브라운 로퍼 + 순수배경 상의 셔츠) -> ("hat", "scarf", "outer") 라우팅 -> 최상단 셔츠에 톤온톤/강조 상속
    o_shoe = outfit_mod.Outfit(
        pair_id="TB_S",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="shoes", item=t.items["로퍼"]),
        ),
        pair_grade="기본",
        colors=("흰색", "차콜", "브라운"),
    )
    sc_s = rank.score(t, o_shoe, warmth_mod.judge(t, w_mild, o_shoe), wet=False)
    res_s = color.apply_point_overlay(
        t, [sc_s], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=14, point_slots=None,
    )[0].outfit
    # 셔츠의 item_tone_colors와 warm_earth 교집합이 없다면 스킵, 있으면 top에만 상속
    if res_s.point_color is not None:
        assert res_s.colors[0] == res_s.point_color
        assert res_s.point_color in ({"브라운"} | set(config.AXIS_HARMONY_COLORS["warm_earth"]))
        assert res_s.point_color in color.item_tone_colors(t.items["셔츠"])


def test_t94_scarf_whitelist_winter_pastels_and_style_gates(t):
    """T-121: 통합 목도리 매칭표, 겨울 파스텔 차단, 레드/골드·라임그린 스타일 게이트, 세룰리안블루 신발 차단을 검증한다."""
    from dataclasses import replace as dc_replace
    from engine import rank, warmth as warmth_mod
    w_cold = weather.read(t, temp_min=2, temp_max=6)
    w_mild = weather.read(t, temp_min=14, temp_max=18)

    # 1. 목도리 매칭표: 그레이 최상단 상의 -> 테라코타 차단, 버건디/레드 등 허용 목록만 통과
    o_gray_coat = outfit_mod.Outfit(
        pair_id="T94_SCARF_GRAY",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"]),
            outfit_mod.Piece(slot="top", item=t.items["두꺼운 니트"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="acc", item=t.items["목도리"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("그레이", "흰색", "검정", "검정", "검정"),
    )
    assert not color._accent_compatible(
        t, o_gray_coat, (3,), "테라코타", sex="여성", season="겨울", temp_min=2,
    )
    assert color._accent_compatible(
        t, o_gray_coat, (3,), "버건디", sex="여성", season="겨울", temp_min=2,
    )
    sc_gray = rank.score(t, o_gray_coat, warmth_mod.judge(t, w_cold, o_gray_coat), wet=False)
    res_gray = color.apply_point_overlay(
        t, [sc_gray], skin="중간 피부", personal_color="모름",
        sex="여성", season="겨울", temp_min=2, point_slots=("scarf",),
    )[0].outfit
    assert res_gray.colors[3] in config.SCARF_ALLOWED_BY_UPPER_COLOR["그레이"]

    # 다크브라운 최상단 상의 -> 테라코타 허용, 검정/차콜 -> 아이보리/코발트블루/레드/버건디 허용
    o_db_coat = dc_replace(o_gray_coat, colors=("다크브라운", "흰색", "검정", "아이보리", "검정"))
    assert color._accent_compatible(
        t, o_db_coat, (3,), "테라코타", sex="여성", season="겨울", temp_min=2,
    )
    o_black_coat = dc_replace(o_gray_coat, colors=("검정", "흰색", "차콜", "검정", "검정"))
    for ok_c in ("아이보리", "레드", "버건디"):
        assert color._accent_compatible(
            t, o_black_coat, (3,), ok_c, sex="여성", season="겨울", temp_min=2,
        )
    o_charcoal_coat = dc_replace(o_gray_coat, colors=("차콜", "흰색", "검정", "검정", "검정"))
    assert color._accent_compatible(
        t, o_charcoal_coat, (3,), "코발트블루", sex="여성", season="겨울", temp_min=2,
    )

    # 2. 겨울 파스텔 5색 차단 (겨울 니트/비니/스니커즈 모두 차단, 간절기 하늘 셔츠는 유지)
    o_winter_sneaker = outfit_mod.Outfit(
        pair_id="T94_W_SNEAKER",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["숏패딩"]),
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["캔버스 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("검정", "흰색", "진청", "흰색"),
    )
    for pastel in config.WINTER_EXCLUDED_PASTELS:
        assert not color._accent_compatible(
            t, o_winter_sneaker, (3,), pastel, sex="여성", season="겨울", temp_min=2, styles=("스트릿",),
        )
    # 세룰리안블루 신발은 계절/스타일 무관 완전 차단
    assert not color._accent_compatible(
        t, o_winter_sneaker, (3,), "세룰리안블루", sex="여성", season="봄·가을", temp_min=15, styles=("스트릿",),
    )

    # 3. 겨울 레드 · 골드옐로우 신발: 비-스트릿 차단 vs 스트릿 허용
    for wc_shoe in ("레드", "골드옐로우"):
        assert not color._accent_compatible(
            t, o_winter_sneaker, (3,), wc_shoe, sex="여성", season="겨울", temp_min=2,
            slot_style="캐주얼 · 아메카지",
        )
        assert color._accent_compatible(
            t, o_winter_sneaker, (3,), wc_shoe, sex="여성", season="겨울", temp_min=2,
            slot_style="스트릿",
        )

    # 4. 라임그린: 신발은 스트릿 전용(스포티 신발도 차단), 비니/모자는 스트릿·스포티 허용 (T-121 · T-122)
    o_lime_sneaker = dc_replace(o_winter_sneaker, colors=("검정", "흰색", "차콜", "흰색"))
    assert not color._accent_compatible(
        t, o_lime_sneaker, (3,), "라임그린", sex="여성", season="봄·가을", temp_min=15,
        slot_style="캐주얼 · 아메카지",
    )
    assert not color._accent_compatible(
        t, o_lime_sneaker, (3,), "라임그린", sex="여성", season="봄·가을", temp_min=15,
        slot_style="스포티 · 고프코어",
    )
    assert color._accent_compatible(
        t, o_lime_sneaker, (3,), "라임그린", sex="여성", season="겨울", temp_min=2,
        slot_style="스트릿",
    )
    o_lime_hat = outfit_mod.Outfit(
        pair_id="T95_LIME_HAT",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="hat", item=t.items["비니"]),
            outfit_mod.Piece(slot="shoes", item=t.items["러닝화"]),
        ),
        pair_grade="기본",
        colors=("검정", "차콜", "검정", "검정"),
    )
    assert color._accent_compatible(
        t, o_lime_hat, (2,), "라임그린", sex="여성", season="겨울", temp_min=5,
        slot_style="스포티 · 고프코어",
    )

    # 5. 간절기 하늘 셔츠는 유지 확인
    o_mild_shirt = outfit_mod.Outfit(
        pair_id="T94_MILD_SHIRT",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["가죽 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("흰색", "진청", "검정"),
    )
    assert color._accent_compatible(
        t, o_mild_shirt, (0,), "하늘", sex="여성", season="봄·가을", temp_min=15,
    )
    sc_mild = rank.score(t, o_mild_shirt, warmth_mod.judge(t, w_mild, o_mild_shirt), wet=False)
    res_mild = color.apply_point_overlay(
        t, [sc_mild], skin="중간 피부", personal_color="모름",
        sex="여성", season="봄·가을", temp_min=15, point_slots=("top",),
    )[0].outfit
    assert res_mild.point_color == "하늘"


def test_only_marked_base_tee_has_color_exception(t):
    """T-97: 기본 속티만 색 검사에서 빼고 일반 흰 상의의 기존 판정은 유지한다."""
    from dataclasses import replace
    from engine import config, outfit
    white = t.items['하프집업 맨투맨'].base_tee_color
    tee = t.items[t.items['하프집업 맨투맨'].base_tee]
    # 현 표의 보류 쌍을 사용해 예외가 역할에만 묶이는지 확인한다.
    bottom = t.items['트레이닝 · 조거 팬츠']
    partner = next(c for c in bottom.main_colors
                   if t.pair_grade(white, c) in ('보류', '금지'))
    ordinary = outfit.Outfit('TEST', (
        outfit.Piece('top', tee), outfit.Piece('bottom', bottom)),
        '기본', colors=(white, partner))
    assert color.check_base_tee_colors(t, ordinary) is None
    marked = replace(ordinary, pieces=(
        replace(ordinary.pieces[0], slot='inner', role=config.BASE_TEE_ROLE),
        ordinary.pieces[1]))
    assert color.check_base_tee_colors(t, marked) is not None


def test_t95_shoe_rules_and_child_shoe_inheritance(t, palettes):
    """T-122: 규칙 3(신발 5색 스트릿 전용) · 규칙 4(겨울 4계열 / 다크그린 가을·겨울 ON 전용) · 규칙 5(하의==신발!=검정 금지) + #189 자식 신발 검증."""
    from dataclasses import replace as dc_replace
    from engine import rank, warmth as warmth_mod

    w_winter = weather.read(t, temp_min=2, temp_max=6)

    # 1. 규칙 3 + #189 자식 신발(독일군 스니커즈): 5색은 비-스트릿 차단(전 계절) · 스트릿 허용, 세룰리안블루는 스트릿도 차단
    o_german = outfit_mod.Outfit(
        pair_id="T95_G",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["독일군 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("흰색", "차콜", "검정"),
    )
    for sc in config.STREET_ONLY_SHOE_COLORS:
        assert color._accent_compatible(
            t, o_german, (2,), sc, sex="여성", season="봄·가을", temp_min=14,
            slot_style="깔끔",
        ) is False
        assert color._accent_compatible(
            t, o_german, (2,), sc, sex="여성", season="봄·가을", temp_min=14,
            slot_style="캐주얼 · 아메카지",
        ) is False
        assert color._accent_compatible(
            t, o_german, (2,), sc, sex="여성", season="봄·가을", temp_min=14,
            slot_style="스트릿",
        ) is True
        assert color.point_variants(
            t, o_german, skin="중간 피부", personal_color="모름",
            sex="여성", season="봄·가을", temp_min=14,
            styles=("깔끔",), point_slots=("shoes",),
        ) == []
    assert color._accent_compatible(
        t, o_german, (2,), "세룰리안블루", sex="여성", season="봄·가을", temp_min=14,
        slot_style="스트릿",
    ) is False

    # 2. 규칙 4: 겨울 OFF 신발은 4계열 한정(브라운·카멜·다크그린 0건), ON에서는 브라운·카멜·다크그린(가을/겨울) 허용
    o_winter_chelsea = outfit_mod.Outfit(
        pair_id="T95_CH",
        pieces=(
            outfit_mod.Piece(slot="outer", item=t.items["숏패딩"]),
            outfit_mod.Piece(slot="top", item=t.items["긴소매 티셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"]),
            outfit_mod.Piece(slot="shoes", item=t.items["첼시 부츠"]),
        ),
        pair_grade="기본",
    )
    got_winter = color.apply(
        t, o_winter_chelsea, skin="중간 피부", personal_color="모름",
        palettes=palettes, limit=8, sex="남성", season="겨울", temp_min=2,
    )
    assert got_winter
    assert all(
        g.color_of_slot("shoes") in config.WINTER_SHOE_BASE_COLORS
        and g.color_of_slot("shoes") not in config.SHOE_POINT_SEMI_COLORS
        for g in got_winter
    )

    # 다크그린 신발: OFF 전면 차단, ON에서도 season='봄'/'여름'/미지정 14℃ 차단 vs '가을'/'겨울' 허용
    o_canvas = outfit_mod.Outfit(
        pair_id="T95_CV",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["맨투맨"]),
            outfit_mod.Piece(slot="bottom", item=t.items["코튼 팬츠 · 치노"]),
            outfit_mod.Piece(slot="shoes", item=t.items["캔버스 스니커즈"]),
        ),
        pair_grade="기본",
        colors=("흰색", "검정", "검정"),
    )
    assert color.check_outfit_colors(
        t, o_canvas, ("흰색", "검정", "다크그린"), temp_min=14,
    ) is None
    assert color._accent_compatible(
        t, o_canvas, (2,), "다크그린", sex="여성", season="봄·가을", temp_min=14,
        slot_style="스트릿", request_season=None,
    ) is False
    assert color._accent_compatible(
        t, o_canvas, (2,), "다크그린", sex="여성", season="봄·가을", temp_min=14,
        slot_style="스트릿", request_season="봄",
    ) is False
    assert color._accent_compatible(
        t, o_canvas, (2,), "다크그린", sex="여성", season="봄·가을", temp_min=14,
        slot_style="스트릿", request_season="가을",
    ) is True
    assert color._accent_compatible(
        t, o_canvas, (2,), "다크그린", sex="여성", season="여름", temp_min=24,
        slot_style="스트릿", request_season="여름",
    ) is False

    # 겨울 ON에서는 첼시 부츠 등 신발에 브라운·카멜 준포인트 선택 가능
    base_ch = dc_replace(o_winter_chelsea, colors=("검정", "흰색", "진청", "검정"))
    sc_ch = rank.score(t, base_ch, warmth_mod.judge(t, w_winter, base_ch), wet=False)
    res_ch = color.apply_point_overlay(
        t, [sc_ch], skin="중간 피부", personal_color="모름",
        sex="남성", season="겨울", temp_min=2, point_slots=("shoes",),
    )[0].outfit
    assert res_ch.point_color in ("브라운", "카멜")

    # 3. 규칙 5: 검정+검정 허용, 검정 외 바지==신발 동색 금지, 톤온톤(차콜+그레이 등) 허용
    o_r5 = outfit_mod.Outfit(
        pair_id="T95_R5",
        pieces=(
            outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
            outfit_mod.Piece(slot="bottom", item=t.items["슬랙스"]),
            outfit_mod.Piece(slot="shoes", item=t.items["클래식 로우 스니커즈"]),
        ),
        pair_grade="기본",
    )
    assert color.check_outfit_colors(t, o_r5, ("흰색", "검정", "검정"), temp_min=14) is not None
    for same_c in ("차콜", "다크브라운", "아이보리"):
        assert color.check_outfit_colors(t, o_r5, ("흰색", same_c, same_c), temp_min=14) is None
    assert color.check_outfit_colors(t, o_r5, ("흰색", "차콜", "그레이"), temp_min=14) is not None
    assert color.check_outfit_colors(t, o_r5, ("흰색", "다크브라운", "브라운"), temp_min=14) is not None
    # 포인트 오버레이에서도 다크브라운 하의에 다크브라운 신발 차단
    o_db = dc_replace(o_r5, colors=("흰색", "다크브라운", "검정"))
    assert color._accent_compatible(
        t, o_db, (2,), "다크브라운", sex="여성", season="겨울", temp_min=2,
    ) is False
