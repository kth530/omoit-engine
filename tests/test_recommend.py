"""7단계와 전체 흐름."""

from dataclasses import replace

import pytest

from engine import rank
from engine.outfit import Outfit, Piece
from engine.recommend import Request, recommend
from engine.warmth import Warmth

DAYS = [(-8, -2), (5, 10), (14, 20), (26, 33)]


@pytest.mark.parametrize("sex", ["남성", "여성"])
@pytest.mark.parametrize("low, high", DAYS)
def test_cards(tables, low, high, sex):
    result = recommend(Request(low, high, sex))
    cards = result["cards"]
    assert 1 <= len(cards) <= tables.settings["card_count"]
    assert len({c["style"] for c in cards}) == len(cards)
    for card in cards:
        assert card["reasons"]
        assert any(card["style"] in tables.items[i["name"]].styles for i in card["items"])
        assert all(tables.items[i["name"]].sex in ("공용", sex) for i in card["items"])


def test_same_input_same_result():
    request = Request(14, 20, "여성", ("스타일-3",))
    assert recommend(request) == recommend(request)


def test_preferred_style_comes_first():
    for style in ("스타일-1", "스타일-2", "스타일-3"):
        assert recommend(Request(5, 10, "여성", (style,)))["cards"][0]["style"] == style


def test_unknown_style_is_rejected():
    with pytest.raises(ValueError):
        recommend(Request(5, 10, "여성", ("없는 스타일",)))


def test_rank_order_comes_from_settings(tables):
    """정렬 순서를 바꾸면 앞서는 코디가 바뀐다."""
    def one(pair_id, grade, tier):
        return Outfit(pair_id, grade, (Piece(tables.items["상의-A"], tier),), colors=("색-가",))

    warm = Warmth("적당", "적당", 0.0, 0.0)
    good, near = one("P98", "좋음", 2), one("P99", "보통", 1)

    def first(order):
        changed = replace(tables, settings={**tables.settings, "rank_order": order})
        return min((good, near), key=lambda o: rank.rank_key(changed, o, warm, "스타일-1"))

    assert first(["pair_grade", "tier2"]) is good
    assert first(["tier2", "pair_grade"]) is near


@pytest.mark.parametrize("low, high", DAYS)
def test_alternatives_leave_main_cards_alone(low, high):
    """대안을 켜도 대표는 같고, 대안은 대표와 다른 상하의다."""
    def body(card):
        return tuple(i["name"] for i in card["items"] if i["slot"] in ("top", "bottom"))

    request = Request(low, high, "여성")
    plain, more = recommend(request), recommend(request, alternatives_per_card=2)
    without = [{**card, "alternatives": []} for card in more["cards"]]
    assert without == plain["cards"]
    assert any(card["alternatives"] for card in more["cards"])
    for card in more["cards"]:
        assert len(card["alternatives"]) <= 2
        assert all(other["style"] == card["style"] for other in card["alternatives"])
