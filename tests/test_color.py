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


# ------------------------------------------------- 칸별 허용 색 (R9 · T-13)

def test_palettes_follow_sheet(t, palettes):
    # 02 '색 배치' 아우터 줄 7색
    assert palettes["outer"] == ("검정", "차콜", "네이비", "베이지", "카키", "브라운", "그레이")
    # '메인 색 전부 + 버건디 · 카키' → 하늘만 빠진 13색
    assert set(palettes["top"]) == set(t.colors) - {"하늘"}
    # 이너는 흰색이 1순위, '라이트그레이'를 '그레이'로 잘못 읽지 않는다
    assert palettes["inner"] == ("흰색", "라이트그레이", "하늘")
    # 하의는 어두운 쪽 우선 (03 '색 목록' 밝기)
    assert palettes["bottom"][0] in ("검정", "차콜", "네이비")
    # 신발 · 레그웨어는 D-08 · T-07 · T-16
    assert palettes["shoes"] == tuple(config.SHOE_BASE_COLORS)
    assert palettes["legwear"] == tuple(config.SHOE_BASE_COLORS)


def test_r9_within_main_colors(t, palettes):
    mm = outfit_mod.Piece(slot="top", item=t.items["맨투맨"])
    got = color.allowed_colors(t, palettes, mm)
    assert set(got) <= set(t.items["맨투맨"].main_colors)


def test_t13_widens_when_too_narrow(t, palettes):
    """T-13: 아우터 허용 색 ∩ 주력 색이 1개 이하면 주력 색 전체."""
    long_padding = t.items["롱패딩"]
    assert set(long_padding.main_colors) & set(palettes["outer"]) == {"검정"}
    piece = outfit_mod.Piece(slot="outer", item=long_padding)
    assert color.allowed_colors(t, palettes, piece) == long_padding.main_colors
    assert "흰색" in color.allowed_colors(t, palettes, piece)
    # 좁지 않은 아우터는 그대로 좁혀서 쓴다
    coat = outfit_mod.Piece(slot="outer", item=t.items["겨울 울 코트"])
    got = color.allowed_colors(t, palettes, coat)
    assert set(got) <= set(palettes["outer"])


# --------------------------------------------------------- 퍼스널컬러 P1 ~ P6

def test_pc_grade_uses_season_when_known(t):
    # P2: 둘 다 있으면 4계절 표만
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


def test_pc_recommend_counted_per_slot(t):
    """T-34: 퍼스널컬러 '추천' 수는 칸 단위로 센다 (조각마다 세지 않는다).

    아우터 두 겹은 '아우터 칸' 하나, 덧입기는 '상의 칸' 하나다. 조각마다 세면
    겹쳐 입은 코디가 정렬에서 체계적으로 유리해진다 — T-32와 같은 모양의 문제.
    """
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
    """T-38 ~ T-41: 포인트는 한 칸, 이미 쓴 색은 포인트가 아니다, R3 · R6은 예외.

    - 포인트 색은 옷에 안 쓰인 색이어야 한다 (아우터와 같은 색이면 톤온톤이지 포인트가 아니다)
    - 03 '조건'의 방향(R3)은 포인트 칸에 적용하지 않는다 (T-39)
    - 포인트 색은 R6 '3색 이하'에서 뺀다 (T-41) — 안 빼면 이미 3색인 코디에 못 넣는다
    """
    base = build_one(t, 2, 6, sex="여성", pick=lambda o: any(
        p.item.name in config.POINT_ITEMS for p in o.pieces))
    colored = color.apply(t, base, skin="중간 피부", personal_color="모름",
                          palettes=palettes, limit=1)
    assert colored
    variants = color.point_variants(t, colored[0], skin="중간 피부",
                                    personal_color="모름")
    assert variants, "포인트 변형이 하나도 안 나왔다"
    for v in variants:
        assert v.point_color
        spots = [i for i, c in enumerate(v.colors) if c == v.point_color
                 and v.pieces[i].slot in config.POINT_SLOTS]
        assert len(spots) == 1                       # 포인트는 한 칸 (T-38)
        worn = {c for i, c in enumerate(colored[0].colors)
                if c and colored[0].pieces[i].slot not in color.COLOR_COUNT_EXEMPT}
        assert v.point_color not in worn             # 이미 쓴 색은 포인트가 아니다
        assert any("포인트 색" in r for r in v.reasons)
    # R6 예외를 끄면 포인트가 안 만들어진다 (이미 3색이라)
    try:
        config.POINT_EXEMPT_FROM_COLOR_COUNT = False
        off = color.point_variants(t, colored[0], skin="중간 피부", personal_color="모름")
    finally:
        config.POINT_EXEMPT_FROM_COLOR_COUNT = True
    assert len(off) < len(variants)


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


def test_avoid_colors_dropped_on_face_slots(t, palettes):
    """P3: 얼굴 가까운 칸에 '피하기' 색은 안 쓴다."""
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
    """T-15: 신발 전부 + 이너 흰색을 빼고 3색 이하."""
    for temp in (0, 8, 16, 24):
        o = build_one(t, temp, temp + 4, sex="여성")
        for colored in color.apply(t, o, skin="중간 피부", personal_color="모름",
                                   palettes=palettes):
            counted = {c for slot, c in worn(colored, skip_exempt=True)
                       if not (slot == "inner" and c == "흰색")}
            assert len(counted) <= 3, worn(colored)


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
    denim = t.items["데님 팬츠"]
    piece = outfit_mod.Piece(slot="bottom", item=denim)
    got = color.allowed_colors(t, palettes, piece)
    assert got == tuple(c for c in denim.main_colors if c in palettes["bottom"])
    assert got[:3] == ("검정", "진청", "연청")      # 어두운 쪽 우선이면 검정 · 차콜 · 네이비


def test_denim_blue_grade_bump(t):
    """T-24: 데님 팬츠의 연청 · 진청은 색 짝 판정을 한 단계 올려서 본다."""
    assert color.is_denim_blue("데님 팬츠", "연청") is True
    assert color.is_denim_blue("기모 데님 팬츠", "진청") is True
    assert color.is_denim_blue("데님 팬츠", "검정") is False
    assert color.is_denim_blue("슬랙스", "연청") is False
    # 데님 재킷은 대상이 아니다 (01 '무신사 근거' 진청 8.3% · 연청 4.2%)
    assert color.is_denim_blue("데님 재킷", "진청") is False

    # 도전 → 추천
    assert t.pair_grade("연청", "흰색") == "도전"
    assert color.effective_grade(t, "연청", "데님 팬츠", "흰색", "셔츠") == "추천"
    assert t.pair_grade("진청", "검정") == "도전"
    assert color.effective_grade(t, "진청", "기모 데님 팬츠", "검정", "맨투맨") == "추천"
    # 데님이 아니면 그대로
    assert color.effective_grade(t, "연청", "슬랙스", "흰색", "셔츠") == "도전"
    assert color.effective_grade(t, "진청", "데님 재킷", "흰색", "셔츠") == "도전"
    # 금지는 그대로
    assert t.pair_grade("하늘", "카키") == "금지"
    assert color.effective_grade(t, "하늘", "데님 팬츠", "카키", "얇은 니트") == "금지"
    # 이미 추천이면 그대로
    assert color.effective_grade(t, "연청", "데님 팬츠", "검정", "맨투맨") == "추천"


def test_denim_bump_not_applied_with_tee(t):
    """T-25: 짝이 반소매 · 긴소매 · 크롭 티셔츠면 T-24를 쓰지 않는다.

    근거는 03 '조건'의 흰색–연청 · 흰색–진청 = '흰티보다 셔츠로'.
    """
    for tee in ("반소매 티셔츠", "긴소매 티셔츠", "크롭 티셔츠"):
        assert color.effective_grade(t, "연청", "데님 팬츠", "흰색", tee) == "도전"
        assert color.effective_grade(t, "진청", "데님 팬츠", "흰색", tee) == "도전"
    # 셔츠 · 니트 · 맨투맨은 올린다. 카라 · 피케 티셔츠도 카라가 있어 셔츠 쪽 (T-25)
    for top in ("셔츠", "얇은 니트", "맨투맨", "카라 · 피케 티셔츠"):
        assert color.effective_grade(t, "진청", "데님 팬츠", "흰색", top) == "추천"
    # 티셔츠와의 쌍은 '도전'이라 쓸 수는 있다 (제외가 아니라 순위 낮춤)
    assert "도전" in color.USABLE_GRADES


def test_denim_tee_pair_keeps_challenge(t):
    """티셔츠 + 청색 데님은 '도전'으로 세어 정렬에서 벌점을 받는다."""
    def build(top_name):
        return outfit_mod.Outfit(
            pair_id="TEST",
            pieces=(outfit_mod.Piece(slot="top", item=t.items[top_name]),
                    outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"])),
            pair_grade="기본")

    _reasons, tee_challenges = color.check_outfit_colors(
        t, build("반소매 티셔츠"), ("흰색", "진청"))
    assert tee_challenges == 1

    shirt_reasons, shirt_challenges = color.check_outfit_colors(
        t, build("셔츠"), ("흰색", "진청"))
    assert shirt_challenges == 0
    assert any("T-24" in r for r in shirt_reasons)


def test_denim_bump_removes_challenge_penalty(t, palettes):
    """올라간 쌍은 '도전' 수에 들어가지 않는다 (정렬에서 벌점을 받지 않게).

    상의는 셔츠로 둔다 — 티셔츠면 T-24를 안 쓴다 (03 '조건' '흰티보다 셔츠로').
    """
    o = outfit_mod.Outfit(
        pair_id="TEST",
        pieces=(outfit_mod.Piece(slot="top", item=t.items["셔츠"]),
                outfit_mod.Piece(slot="bottom", item=t.items["데님 팬츠"])),
        pair_grade="기본")
    checked = color.check_outfit_colors(t, o, ("흰색", "연청"))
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
    reasons, challenges = color.check_outfit_colors(t, o, ("흰색", "진청", "검정"))
    # 흰 티셔츠–진청은 '도전'으로 남고, 진청–검정(카디건)은 올라간다
    assert challenges == 1
    assert any("색 짝 흰색–진청 '도전'" in r for r in reasons)
    assert any("진청–검정" in r and "T-24" in r for r in reasons)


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
