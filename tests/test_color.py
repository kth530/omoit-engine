"""5단계 — 색 입히기 (샘플 식)."""

from itertools import product

from engine import candidates, color, outfit, weather


def test_pair_score_is_symmetric(tables):
    for a, b in product(tables.colors, repeat=2):
        assert color.pair_score(tables, a, b) == color.pair_score(tables, b, a)


def test_best_colors_come_from_the_items(tables):
    day = weather.read(tables, temp_min=5, temp_max=10)
    kept, _dropped = candidates.collect(tables, day, sex="여성")
    shape = outfit.build(tables, day, kept)[0]
    done = color.apply(tables, shape)
    assert len(done.colors) == len(done.pieces)
    assert all(c in p.item.colors for p, c in zip(done.pieces, done.colors))
    every = product(*(p.item.colors for p in shape.pieces))
    assert done.color_score == max(color.outfit_score(tables, c) for c in every)
