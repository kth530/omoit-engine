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
