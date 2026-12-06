from .attack import AttackOutcome, AttackSequence, attack, one_attack
from .character import Buff, Character, RoutineEntry, Weapon
from .cheat import cheat
from .config import characters, config_dir, examples_dir, find, load, parse_character
from .dice import (
    Damage,
    Dice,
    Term,
    TermRoll,
    default_dice,
    parse_terms,
    roll,
    roll_damage,
    roll_term,
)
from .rolled import RolledEntry, RolledTerm, enabled, evaluate, preroll
from .style import THEMES, Theme, set_theme, theme
from .systems import SYSTEMS, Check, GameSystem, get_system


def gui(*args, **kwargs):
    """Open a window to toggle buffs and call hits, e.g. `g = gui(al)`.

    See `fullattack.window.gui`. Tkinter is imported only when this is
    called, so the rest of full-attack works without it.
    """
    try:
        from .window import gui as _gui
    except ImportError as e:
        raise ImportError(
            f"The full-attack window needs tkinter, which this Python lacks ({e}). "
            "Install your system's python3-tk package, or use a Python "
            "managed by uv, which includes it."
        ) from e
    return _gui(*args, **kwargs)
