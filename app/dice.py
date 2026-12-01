"""Safe dice expressions and weighted selection.

Only `N`, `NdM`, `NdM + K` and `NdM - K` are accepted. Nothing is ever evaluated
as Python. Every function that rolls takes an explicit `random.Random`, so callers
and tests control seeding.
"""

import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")

DENOMINATIONS = ("cp", "sp", "ep", "gp", "pp")
MAX_DICE = 100
MAX_SIDES = 1000

_DICE_PATTERN = re.compile(r"^(\d+)[dD](\d+)(?:\s*([+-])\s*(\d+))?$")
_INT_PATTERN = re.compile(r"^\d+$")


@dataclass(frozen=True)
class DiceExpr:
    count: int
    sides: int
    modifier: int = 0

    @property
    def minimum(self) -> int:
        return self.count + self.modifier

    def roll(self, rng: random.Random) -> int:
        return sum(rng.randint(1, self.sides) for _ in range(self.count)) + self.modifier


def parse_dice(expression: str) -> DiceExpr:
    """Parse a dice expression or plain non-negative integer. Raises ValueError."""
    if not isinstance(expression, str):
        raise ValueError(f"Invalid dice expression: {expression!r}")

    text = expression.strip()

    if _INT_PATTERN.match(text):
        return DiceExpr(count=0, sides=1, modifier=int(text))

    match = _DICE_PATTERN.match(text)
    if not match:
        raise ValueError(f"Invalid dice expression: {expression!r}")

    count, sides, sign, modifier = match.groups()
    count, sides = int(count), int(sides)

    if not 0 <= count <= MAX_DICE:
        raise ValueError(f"Dice count must be 0-{MAX_DICE}: {expression!r}")
    if not 1 <= sides <= MAX_SIDES:
        raise ValueError(f"Dice sides must be 1-{MAX_SIDES}: {expression!r}")

    mod = int(modifier) if modifier else 0
    return DiceExpr(count=count, sides=sides, modifier=-mod if sign == "-" else mod)


def roll_dice(expression: str, rng: random.Random) -> int:
    return parse_dice(expression).roll(rng)


def resolve_quantity(value: int | str, rng: random.Random) -> int:
    """Resolve `3`, `"3"` or `"1d4"` to a non-negative integer."""
    if isinstance(value, bool):
        raise ValueError(f"Invalid quantity: {value!r}")
    if isinstance(value, int):
        if value < 0:
            raise ValueError(f"Quantity cannot be negative: {value}")
        return value
    return max(0, roll_dice(value, rng))


def parse_amount(amount: str) -> tuple[str, str]:
    """Split `"1d6 sp"` into `("1d6", "sp")`. The dice part is validated."""
    if not isinstance(amount, str):
        raise ValueError(f"Invalid coin amount: {amount!r}")

    dice, _, denomination = amount.strip().rpartition(" ")
    denomination = denomination.lower()

    if denomination not in DENOMINATIONS:
        raise ValueError(f"Unknown coin denomination in {amount!r}; use one of {', '.join(DENOMINATIONS)}")

    parse_dice(dice)
    return dice.strip(), denomination


def weighted_choice(
    entries: Sequence[T],
    rng: random.Random,
    weight: Callable[[T], Any] = lambda entry: entry.weight,
) -> T:
    """Pick one entry with probability proportional to its weight."""
    if not entries:
        raise ValueError("Cannot choose from an empty list")

    weights = [weight(entry) for entry in entries]
    for entry, w in zip(entries, weights):
        if isinstance(w, bool) or not isinstance(w, int) or w <= 0:
            raise ValueError(f"Weight must be a positive integer, got {w!r} for {entry!r}")

    roll = rng.randint(1, sum(weights))
    running_total = 0
    for entry, w in zip(entries, weights):
        running_total += w
        if roll <= running_total:
            return entry

    raise AssertionError("unreachable")
