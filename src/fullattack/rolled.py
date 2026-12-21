"""Rolls made before knowing which buffs apply, to evaluate under any of them.

`preroll` rolls every die an attack could need: both d20s for advantage or
disadvantage, crit confirmations, and the damage of the weapon and of every
buff and condition, active or not. `evaluate` then builds the outcome for a
given set of active buffs without rolling anything, so toggling a buff after
the fact keeps every other number the same.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from .attack import AttackOutcome
from .character import Character, RoutineEntry, Weapon
from .dice import Damage, Dice, default_dice, roll_damage
from .systems import Check


@dataclass(frozen=True)
class RolledTerm:
    """One damage term, rolled for both a normal hit and a crit.

    `source` is the buff or condition the term comes from, or None for the
    weapon's own damage. A `crit_only` term has no normal damage.
    """

    source: str | None
    normal: Damage
    crit: Damage
    crit_only: bool = False


@dataclass(frozen=True)
class RolledEntry:
    """Every roll one routine entry could need, before buffs are applied.

    Each of the two d20s has its own check, so whichever one counts brings
    its own crit confirmation.
    """

    entry: RoutineEntry
    weapon: Weapon
    d20s: tuple[int, int]
    checks: tuple[Check, Check]
    terms: tuple[RolledTerm, ...]

    @property
    def label(self) -> str:
        return self.entry.label or self.weapon.name


def preroll(
    character: Character, name: str, dice: Dice = default_dice
) -> tuple[RolledEntry, ...]:
    """Roll a routine (or one weapon) for every buff, active or not.

    Entries that only happen with a buff (like a haste attack) are rolled too.
    """
    system = character.system
    if name in character.routines:
        entries = character.routines[name]
    elif name in character.weapons:
        entries = (RoutineEntry(name),)
    else:
        known = ", ".join([*character.routines, *character.weapons])
        raise ValueError(f"Unknown routine or weapon {name!r} (known: {known})")
    rolled = []
    for entry in entries:
        weapon = character.weapons[entry.weapon]
        d20s = (dice(20), dice(20))
        checks = (
            system.check(d20s[0], weapon.rules, dice),
            system.check(d20s[1], weapon.rules, dice),
        )
        sources = [(None, weapon.damage)] + [
            (b.name, b.damage.get(weapon.name, ())) for b in character.buffs.values()
        ]
        terms = []
        for source, source_terms in sources:
            for t in source_terms:
                normal = roll_damage([t], dice)
                crit = system.crit_damage([t], normal, weapon.rules, dice)
                terms.append(RolledTerm(source, normal, crit))
        for b in character.buffs.values():
            for t in b.crit_damage.get(weapon.name, ()):
                crit = roll_damage([t], dice)
                terms.append(RolledTerm(b.name, Damage(()), crit, crit_only=True))
        rolled.append(RolledEntry(entry, weapon, d20s, checks, tuple(terms)))
    return tuple(rolled)


def enabled(rolled: RolledEntry, active: Iterable[str]) -> bool:
    """Whether an entry happens at all with these buffs (e.g. a haste attack)."""
    return rolled.entry.buff is None or rolled.entry.buff in set(active)


def evaluate(
    character: Character,
    rolled: RolledEntry,
    active: Iterable[str],
    bonus: int = 0,
    adv: bool = False,
    dis: bool = False,
) -> AttackOutcome:
    """The outcome of a prerolled entry with the given buffs active.

    `bonus`, `adv` and `dis` work as in `Character.attack`.
    """
    active = set(active)
    buffs = [b for b in character.buffs.values() if b.name in active]
    weapon = rolled.weapon
    has_adv = adv or any(b.advantage.get(weapon.name, False) for b in buffs)
    has_dis = dis or any(b.disadvantage.get(weapon.name, False) for b in buffs)
    mode = None if has_adv == has_dis else "adv" if has_adv else "dis"
    a, b = rolled.d20s
    if mode == "adv":
        pick = 0 if a >= b else 1
    elif mode == "dis":
        pick = 0 if a <= b else 1
    else:
        pick = 0
    damage = crit = Damage(())
    for term in rolled.terms:
        if term.source is None or term.source in active:
            damage = damage + term.normal
            crit = crit + term.crit
    system = character.system
    total_bonus = (
        weapon.bonus
        + sum(b.attack.get(weapon.name, 0) for b in buffs)
        + bonus
        + rolled.entry.bonus
        + system.penalty(rolled.entry.step, weapon.rules)
    )
    return AttackOutcome(
        rolled.label,
        total_bonus,
        rolled.d20s[pick],
        rolled.checks[pick],
        damage,
        crit,
        system.crit_note(weapon.rules),
        mode,
        rolled.d20s if mode else (),
    )
