"""1단계 — 기온 · 성별 · 비로 거르기."""

from engine import candidates, weather


def _names(kept):
    return {c.item.name for group in kept.values() for c in group}


def test_tiers(tables):
    item, margin = tables.items["상의-B"], tables.settings["tier2_margin"]
    assert candidates.tier_of(item, item.temp_max, margin) == 1
    assert candidates.tier_of(item, item.temp_max + margin, margin) == 2
    assert candidates.tier_of(item, item.temp_max + margin + 1, margin) is None


def test_sex_and_rain_filter_with_reason(tables):
    day = weather.read(tables, temp_min=26, temp_max=33, wet=True)
    kept, dropped = candidates.collect(tables, day, sex="남성")
    for item in tables.items.values():
        if item.sex == "여성" or item.drop_when_wet:
            assert item.name not in _names(kept)
            assert dropped[item.name]


def test_every_item_is_kept_or_explained(tables):
    day = weather.read(tables, temp_min=5, temp_max=10)
    kept, dropped = candidates.collect(tables, day, sex="여성")
    assert _names(kept) | set(dropped) == set(tables.items)
    assert not _names(kept) & set(dropped)
