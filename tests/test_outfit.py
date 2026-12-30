"""2~4단계 — 한 벌 만들기."""

from dataclasses import replace

import pytest

from engine import candidates, outfit, weather


def _build(tables, low, high, sex="여성"):
    day = weather.read(tables, temp_min=low, temp_max=high)
    kept, _dropped = candidates.collect(tables, day, sex=sex)
    return day, outfit.build(tables, day, kept)


@pytest.mark.parametrize("low, high", [(-8, -2), (5, 10), (14, 20), (26, 33)])
def test_only_listed_pairs_and_no_excluded(tables, low, high):
    listed = {(r["top"], r["bottom"]) for r in tables.pairs}
    _day, built = _build(tables, low, high)
    assert built
    for one in built:
        assert (one.piece("top").item.name, one.piece("bottom").item.name) in listed
        assert not tables.excluded(one.names)


def test_outer_need(tables):
    cold, built = _build(tables, -8, -2)
    assert cold.outer_need == "required" and all(o.piece("outer") for o in built)
    hot, built = _build(tables, 26, 33)
    assert hot.outer_need == "none" and not any(o.piece("outer") for o in built)


def test_shoes_share_a_style(tables):
    for one in _build(tables, 14, 20)[1]:
        base = {s for slot in ("top", "bottom") for s in one.piece(slot).item.styles}
        assert base & set(one.piece("shoes").item.styles)


def test_outer_kept_for_each_shared_style(tables):
    """수를 줄여도, 상하의가 함께 가진 스타일의 아우터는 하나씩 남는다."""
    tight = replace(tables, settings={**tables.settings, "max_outers_per_pair": 1})
    day = weather.read(tight, temp_min=5, temp_max=10)
    kept, _dropped = candidates.collect(tight, day, sex="여성")
    extras = 0
    for pair in outfit.build_pairs(tight, kept):
        fitting = [c for c in kept["outer"] if not tight.excluded((c.item.name, *pair.names))]
        chosen = [c for c, _why in outfit.choose_outers(tight, kept["outer"], pair)]
        shared = set.intersection(*(set(p.item.styles) for p in pair.pieces))
        for style in shared:
            if any(style in c.item.styles for c in fitting):
                assert any(style in c.item.styles for c in chosen)
        extras += len(chosen) - 1
    assert extras > 0
