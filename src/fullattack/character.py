import textwrap
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any

from .attack import AttackSequence, one_attack
from .dice import Dice, Term, default_dice
from .style import paint, theme
from .systems import GameSystem


@dataclass(frozen=True)
class Weapon:
    """A weapon's base attack bonus, base damage, and game-system rules.

    A `ranged` weapon gets a buff's ranged modifiers instead of its melee ones.
    """

    name: str
    bonus: int
    damage: tuple[Term, ...]
    rules: Any
    ranged: bool = False


@dataclass(frozen=True)
class RoutineEntry:
    """One attack in a routine: which weapon, at which iterative step.

    `bonus` adjusts this attack only, such as for two-weapon fighting.
    An entry with a `buff` is only rolled while that buff is active.
    """

    weapon: str
    step: int = 0
    bonus: int = 0
    label: str | None = None
    buff: str | None = None


@dataclass(frozen=True)
class Buff:
    """A named set of modifiers that can be switched on and off.

    Each field maps a weapon name to what the buff adds to that weapon:
    to its attack bonus, its damage, its damage on a critical hit only, and
    whether it grants advantage or disadvantage on the attack roll.
    A condition (like shaken) works the same way as a buff. Buffs in the
    same `group` are alternatives: switching one on switches the rest off.
    """

    name: str
    attack: dict[str, int] = field(default_factory=dict)
    damage: dict[str, tuple[Term, ...]] = field(default_factory=dict)
    crit_damage: dict[str, tuple[Term, ...]] = field(default_factory=dict)
    advantage: dict[str, bool] = field(default_factory=dict)
    disadvantage: dict[str, bool] = field(default_factory=dict)
    condition: bool = False
    group: str | None = None


@dataclass(frozen=True, repr=False)
class Character:
    """A character's weapons, attack routines, buffs, and conditions.

    Each routine and weapon can be rolled by name, either via `attack`
    or as a method, e.g. `allister.full()` or `allister.strike()`.
    """

    name: str
    system: GameSystem
    weapons: dict[str, Weapon]
    routines: dict[str, tuple[RoutineEntry, ...]]
    buffs: dict[str, Buff] = field(default_factory=dict)
    active: frozenset[str] = frozenset()

    def _toggled(self, toggles: str | Iterable[str]) -> frozenset[str]:
        """Apply toggles like "bless" (on) or "-power attack" (off) to the active buffs."""
        if isinstance(toggles, str):
            toggles = (toggles,)
        active = set(self.active)
        for toggle in toggles:
            on = not toggle.startswith("-")
            name = toggle.lstrip("+-").strip()
            if name not in self.buffs:
                known = ", ".join(self.buffs) or "none"
                raise ValueError(f"Unknown buff or condition {name!r} (known: {known})")
            if on:
                group = self.buffs[name].group
                if group:
                    active -= {b for b in active if self.buffs[b].group == group}
                active.add(name)
            else:
                active.discard(name)
        return frozenset(active)

    def buff(self, *toggles: str) -> "Character":
        """Return a copy with buffs switched on ("bless") or off ("-bless").

        Switching a buff on switches off the others in its group.
        """
        return replace(self, active=self._toggled(toggles))

    def _operand(self, names: object, sign: str) -> tuple[str, ...] | None:
        """Turn the right side of `al + ...` or `al - ...` into toggles."""
        if isinstance(names, str):
            names = (names,)
        if not isinstance(names, (tuple, list)) or not all(
            isinstance(n, str) for n in names
        ):
            return None
        for name in names:
            if name.startswith(("+", "-")):
                raise ValueError(
                    f"Use a plain name with + and -, not {name!r}; "
                    "the operator says whether to switch it on or off"
                )
        return tuple(sign + n for n in names)

    def __add__(self, names: object) -> "Character":
        """`al += "haste"` or `al += "haste", "flanking"` switches buffs on."""
        toggles = self._operand(names, "+")
        return NotImplemented if toggles is None else self.buff(*toggles)

    def __sub__(self, names: object) -> "Character":
        """`al -= "haste"` or `al -= "haste", "flanking"` switches buffs off."""
        toggles = self._operand(names, "-")
        return NotImplemented if toggles is None else self.buff(*toggles)

    def _bonus(self, weapon: Weapon, active: list[Buff]) -> int:
        """A weapon's attack bonus with the given buffs, before iterative penalties."""
        return weapon.bonus + sum(b.attack.get(weapon.name, 0) for b in active)

    def attack(
        self,
        name: str,
        buffs: str | Iterable[str] = (),
        bonus: int | dict[str, int] = 0,
        adv: bool = False,
        dis: bool = False,
        dice: Dice = default_dice,
    ) -> AttackSequence:
        """Roll a routine, or a single attack with a weapon, by name.

        `buffs` toggles buffs for this roll only, as with `buff`.
        `bonus` adjusts every attack's bonus for this roll only, or just
        some weapons' bonuses, e.g. `{"shield": -2}`.
        `adv` and `dis` give advantage or disadvantage on this roll, on top
        of any from buffs; having both cancels out.
        """
        if name in self.routines:
            entries = self.routines[name]
        elif name in self.weapons:
            entries = (RoutineEntry(name),)
        else:
            known = ", ".join([*self.routines, *self.weapons])
            raise ValueError(f"Unknown routine or weapon {name!r} (known: {known})")
        if isinstance(bonus, int):
            bonus = dict.fromkeys(self.weapons, bonus)
        for weapon in bonus:
            if weapon not in self.weapons:
                raise ValueError(f"Unknown weapon {weapon!r} in bonus")
        toggled = self._toggled(buffs)
        active = [b for b in self.buffs.values() if b.name in toggled]
        outcomes = []
        for entry in entries:
            if entry.buff and entry.buff not in toggled:
                continue
            weapon = self.weapons[entry.weapon]
            terms = list(weapon.damage)
            crit_terms = []
            has_adv, has_dis = adv, dis
            for b in active:
                terms.extend(b.damage.get(weapon.name, ()))
                crit_terms.extend(b.crit_damage.get(weapon.name, ()))
                has_adv = has_adv or b.advantage.get(weapon.name, False)
                has_dis = has_dis or b.disadvantage.get(weapon.name, False)
            mode = None if has_adv == has_dis else "adv" if has_adv else "dis"
            outcomes.append(
                one_attack(
                    self._bonus(weapon, active)
                    + bonus.get(weapon.name, 0)
                    + entry.bonus
                    + self.system.penalty(entry.step, weapon.rules),
                    terms,
                    label=entry.label or weapon.name,
                    system=self.system,
                    rules=weapon.rules,
                    crit_only=crit_terms,
                    mode=mode,
                    dice=dice,
                )
            )
        return AttackSequence(tuple(outcomes))

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self.__dict__.get("routines", {}) or name in self.__dict__.get(
            "weapons", {}
        ):
            return partial(self.attack, name)
        raise AttributeError(
            f"{type(self).__name__!r} object has no attribute {name!r}"
        )

    def __dir__(self):
        return [*super().__dir__(), *self.routines, *self.weapons]

    def __str__(self) -> str:
        active = [b for b in self.buffs.values() if b.name in self.active]
        weapons = ", ".join(
            f"{w.name} {self._bonus(w, active):+d}" for w in self.weapons.values()
        )
        routines = ", ".join(f"{n} ({len(r)})" for n, r in self.routines.items())
        inactive = [b for b in self.buffs.values() if b.name not in self.active]
        dim = theme().dim
        rows = [
            ("Weapons", weapons, ""),
            ("Routines", routines, ""),
            ("Active", ", ".join(b.name for b in active), ""),
            ("Buffs", ", ".join(b.name for b in inactive if not b.condition), dim),
            ("Conditions", ", ".join(b.name for b in inactive if b.condition), dim),
        ]
        lines = [f"{self.name} ({self.system.name})"]
        for heading, text, sgr in rows:
            if text:
                wrapped = textwrap.wrap(text, width=79 - 12)
                for i, line in enumerate(wrapped):
                    indent = f"{heading + ':':12}" if i == 0 else " " * 12
                    lines.append(indent + paint(line, sgr))
        return "\n".join(lines)

    __repr__ = __str__
