import random
from collections import Counter
from types import SimpleNamespace

import pytest

from app.dice import (
    DiceExpr,
    parse_amount,
    parse_dice,
    resolve_quantity,
    roll_dice,
    weighted_choice,
)


@pytest.fixture
def rng():
    return random.Random(42)


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2d6", DiceExpr(2, 6, 0)),
        ("2d6 + 3", DiceExpr(2, 6, 3)),
        ("2d6 - 1", DiceExpr(2, 6, -1)),
        ("4d10+25", DiceExpr(4, 10, 25)),
        ("  1D3  ", DiceExpr(1, 3, 0)),
        ("7", DiceExpr(0, 1, 7)),
        ("0", DiceExpr(0, 1, 0)),
        ("0d6 + 1", DiceExpr(0, 6, 1)),
    ],
)
def test_parse_dice_valid(expression, expected):
    assert parse_dice(expression) == expected


@pytest.mark.parametrize(
    "expression",
    ["", "abc", "d6", "1d0", "-1d6", "-3", "1d6 * 2", "1d6 + 1d4", "__import__('os')", "101d6", "1d1001", None, 3],
)
def test_parse_dice_rejects_invalid(expression):
    with pytest.raises(ValueError):
        parse_dice(expression)


@pytest.mark.parametrize(("expression", "low", "high"), [("2d6", 2, 12), ("2d6 + 3", 5, 15), ("2d6 - 1", 1, 11), ("5", 5, 5)])
def test_roll_dice_stays_in_range(rng, expression, low, high):
    results = {roll_dice(expression, rng) for _ in range(500)}

    assert min(results) == low
    assert max(results) == high


@pytest.mark.parametrize(("expression", "minimum"), [("1d4", 1), ("0d6 + 1", 1), ("0d6", 0), ("1d4 - 2", -1), ("3d6 + 2", 5), ("4", 4)])
def test_dice_minimum(expression, minimum):
    assert parse_dice(expression).minimum == minimum


def test_roll_dice_is_reproducible_with_seed():
    first = [roll_dice("4d10 + 25", random.Random(7)) for _ in range(3)]
    second = [roll_dice("4d10 + 25", random.Random(7)) for _ in range(3)]

    assert first == second


@pytest.mark.parametrize(("value", "expected"), [(3, 3), ("3", 3), (0, 0)])
def test_resolve_quantity_plain(rng, value, expected):
    assert resolve_quantity(value, rng) == expected


def test_resolve_quantity_dice(rng):
    assert all(1 <= resolve_quantity("1d4", rng) <= 4 for _ in range(100))


def test_resolve_quantity_clamps_negative_rolls_to_zero(rng):
    assert resolve_quantity("1d2 - 5", rng) == 0


@pytest.mark.parametrize("value", [-1, True, "x", 1.5])
def test_resolve_quantity_rejects_invalid(rng, value):
    with pytest.raises(ValueError):
        resolve_quantity(value, rng)


@pytest.mark.parametrize(
    ("amount", "expected"),
    [("1d6 sp", ("1d6", "sp")), ("4d10 + 25 gp", ("4d10 + 25", "gp")), ("10 GP", ("10", "gp"))],
)
def test_parse_amount_valid(amount, expected):
    assert parse_amount(amount) == expected


@pytest.mark.parametrize("amount", ["1d6", "1d6 dollars", "gp", "abc gp", "1d0 sp", None])
def test_parse_amount_rejects_invalid(amount):
    with pytest.raises(ValueError):
        parse_amount(amount)


def entry(name, weight):
    return SimpleNamespace(name=name, weight=weight)


def test_weighted_choice_follows_weights():
    entries = [entry("common", 75), entry("rare", 25)]
    rng = random.Random(1)

    counts = Counter(weighted_choice(entries, rng).name for _ in range(4000))

    assert 0.70 < counts["common"] / 4000 < 0.80


def test_weighted_choice_single_entry(rng):
    only = entry("only", 1)

    assert weighted_choice([only], rng) is only


def test_weighted_choice_custom_weight_key(rng):
    entries = [{"id": "a", "weight": 1}, {"id": "b", "weight": 1}]

    assert weighted_choice(entries, rng, weight=lambda e: e["weight"]) in entries


def test_weighted_choice_rejects_empty(rng):
    with pytest.raises(ValueError):
        weighted_choice([], rng)


@pytest.mark.parametrize("bad_weight", [0, -5, 1.5, True, "3"])
def test_weighted_choice_rejects_bad_weights(rng, bad_weight):
    with pytest.raises(ValueError):
        weighted_choice([entry("ok", 10), entry("bad", bad_weight)], rng)
