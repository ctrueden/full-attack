from .base import Check, GameSystem
from .d20_3x import ThirdEdition
from .dnd5e import FifthEdition

SYSTEMS: dict[str, GameSystem] = {
    s.name: s
    for s in (
        ThirdEdition("3.0"),
        ThirdEdition("3.5"),
        ThirdEdition("pf1"),
        FifthEdition("5e-2014"),
        FifthEdition("5e-2024"),
    )
}

# Names that could mean more than one system, and the systems they could mean.
AMBIGUOUS = {"5e": ("5e-2014", "5e-2024")}


def get_system(system: GameSystem | str) -> GameSystem:
    """Look up a game system by name (e.g. "pf1"), passing systems through."""
    if not isinstance(system, str):
        return system
    if system.lower() in AMBIGUOUS:
        choices = " or ".join(f'"{s}"' for s in AMBIGUOUS[system.lower()])
        raise ValueError(f"Ambiguous game system {system!r}: use {choices}")
    try:
        return SYSTEMS[system.lower()]
    except KeyError:
        known = ", ".join(SYSTEMS)
        raise ValueError(f"Unknown game system {system!r} (known: {known})") from None
