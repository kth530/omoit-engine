"""6단계 — 따뜻함 검사와 소재 교체."""

from dataclasses import replace

from engine import warmth, weather
from engine.outfit import Outfit, Piece


def _wear(tables, *names, color="색-나"):
    pieces = tuple(Piece(tables.items[n], 1) for n in names)
    return Outfit("P00", "좋음", pieces, colors=(color,) * len(pieces))


def _day(tables, low, high):
    """목표를 직접 정한 날."""
    return replace(weather.read(tables, temp_min=14, temp_max=20),
                   target_clo=(low, high), indoor_clo_max=None)


def test_too_cold_swaps_to_warm_twin(tables):
    one = _wear(tables, "상의-B")
    day = _day(tables, one.clo() + .05, one.clo() + 1)
    changed, result = warmth.adjust(tables, day, one)
    assert changed.names == ("상의-B 따뜻한 소재",) and result.ok
    assert changed.colors == one.colors


def test_no_swap_when_twin_lacks_the_color(tables):
    one = _wear(tables, "상의-B", color="색-마")
    changed, result = warmth.adjust(tables, _day(tables, one.clo() + .05, one.clo() + 1), one)
    assert changed is one and result.outdoor == warmth.COLD


def test_too_hot_swaps_to_cool_material(tables):
    one = _wear(tables, "상의-A")
    changed, result = warmth.adjust(tables, _day(tables, 0, one.clo() - .01), one)
    assert changed.pieces[0].cool and result.ok


def test_far_off_is_not_wearable(tables):
    one = _wear(tables, "상의-A")
    gap = tables.settings["warmth_allowed_gap"]
    near = warmth.judge(_day(tables, one.clo() + gap / 2, 9), one)
    far = warmth.judge(_day(tables, one.clo() + gap * 2, 9), one)
    assert warmth.wearable(tables, near) and not warmth.wearable(tables, far)


def test_no_swap_into_an_excluded_pair(tables):
    """바꾼 옷이 같이 못 입는 쌍이 되면 바꾸지 않는다."""
    one = _wear(tables, "상의-B", "신발-C")
    day = _day(tables, one.clo() + .05, one.clo() + 1)
    assert warmth.adjust(tables, day, one)[0] is not one
    blocked = replace(tables, exclusions=frozenset({frozenset({"상의-B 따뜻한 소재", "신발-C"})}))
    changed, result = warmth.adjust(blocked, day, one)
    assert changed is one and result.outdoor == warmth.COLD


def test_inner_is_counted_but_not_listed(tables):
    """소재 교체로도 모자랄 때만 내의를 계산에 더하고, 옷 목록은 그대로 둔다."""
    inner = next(b["inner_clo"] for b in tables.bands if b["inner_clo"])
    one = _wear(tables, "상의-C")
    day = replace(_day(tables, one.clo() + inner / 2, 9), inner_clo=inner)
    changed, result = warmth.adjust(tables, day, one)
    assert result.ok and result.needs_inner and changed.pieces == one.pieces
    # 내의를 보지 않는 날이거나, 더해도 실내에서 넘치면 원래 판정을 그대로 둔다
    assert not warmth.adjust(tables, replace(day, inner_clo=None), one)[1].needs_inner
    stuffy = warmth.adjust(tables, replace(day, indoor_clo_max=one.clo()), one)[1]
    assert not stuffy.needs_inner and stuffy.outdoor == warmth.COLD


def test_warm_material_comes_before_inner(tables):
    one = _wear(tables, "상의-B")
    day = replace(_day(tables, one.clo() + .05, 9), inner_clo=.1)
    changed, result = warmth.adjust(tables, day, one)
    assert changed is not one and result.ok and not result.needs_inner
