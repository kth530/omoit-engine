"""0단계 — 구간은 아침 최저로 고른다."""

import pytest

from engine import weather


def test_band_follows_morning_low(tables):
    for band, following in zip(tables.bands, tables.bands[1:]):
        edge = band["below"]
        assert weather.read(tables, temp_min=edge - 1, temp_max=edge + 9).band == band["label"]
        assert weather.read(tables, temp_min=edge, temp_max=edge + 9).band == following["label"]


def test_reversed_temperatures_are_rejected(tables):
    with pytest.raises(ValueError):
        weather.read(tables, temp_min=10, temp_max=5)
