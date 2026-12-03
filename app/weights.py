"""The chances in quick items, read from data/weights.toml (see that file for what each setting does)."""

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

FILE = "weights.toml"
WEALTH = ("poor", "modest", "average", "wealthy", "rich")


@dataclass
class Weights:
    magic_kinds: dict[str, int] = field(default_factory=dict)  # kind folder -> weight
    other_magic_kinds: int = 1  # kinds not in magic_kinds
    origins: dict[str, int] = field(default_factory=dict)  # origin id -> percent; missing origins are 100
    variety_cap: int = 20
    wealth: dict[str, tuple[float, float]] = field(default_factory=lambda: {w: (0, math.inf) for w in WEALTH})
    any_wealth: set[str] = field(default_factory=set)
    flask_chance: int = 0  # percent of potions (and other liquids sold in flasks) that come in a flask
    flask_dice: dict[str, int] = field(default_factory=dict)  # flask die -> weight

    def origin(self, origin_id: str) -> int:
        return self.origins.get(origin_id, 100)


def load_weights(data_dir: Path) -> tuple[Weights, list[str]]:
    """The weights and the problems with the file (which leave defaults in place)."""
    path = data_dir / FILE
    if not path.exists():
        return Weights(), []
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return Weights(), [f"not valid TOML: {exc}"]
    weights, problems = Weights(), []

    def whole(value, where: str, minimum: int = 0) -> int | None:
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            problems.append(f"{where} must be a whole number of at least {minimum}, got {value!r}")
            return None
        return value

    magic = raw.pop("magic_kinds", {})
    if (other := whole(magic.pop("other", 1), "magic_kinds.other", 1)) is not None:
        weights.other_magic_kinds = other
    weights.magic_kinds = {k: v for k, w in magic.items() if (v := whole(w, f"magic_kinds.{k}")) is not None}
    weights.origins = {k: v for k, w in raw.pop("origins", {}).items() if (v := whole(w, f"origins.{k}")) is not None}
    variety = raw.pop("variety", {})
    if (cap := whole(variety.pop("cap", 20), "variety.cap", 1)) is not None:
        weights.variety_cap = cap
    mundane = raw.pop("mundane", {})
    weights.any_wealth = set(mundane.pop("any_wealth", []))
    for name, band in mundane.pop("wealth", {}).items():
        if name not in WEALTH:
            problems.append(f"mundane.wealth.{name}: wealth levels are {', '.join(WEALTH)}")
        elif (not isinstance(band, list) or len(band) != 2 or not all(isinstance(v, (int, float)) for v in band)
              or band[0] > band[1]):
            problems.append(f"mundane.wealth.{name} must be [lowest, highest] in gp, got {band!r}")
        else:
            weights.wealth[name] = (float(band[0]), float(band[1]))
    flasks = raw.pop("flasks", {})
    if (chance := whole(flasks.pop("chance", 0), "flasks.chance")) is not None:
        weights.flask_chance = min(chance, 100)
    weights.flask_dice = {k: v for k, w in flasks.pop("dice", {}).items()
                          if (v := whole(w, f"flasks.dice.{k}")) is not None and v > 0}
    for section, rest in (("", raw), ("variety.", variety), ("mundane.", mundane), ("flasks.", flasks)):
        problems += [f"unknown setting '{section}{k}'" for k in rest]
    return weights, problems
