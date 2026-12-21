# full-attack 🎲

Speed up D&D combat: roll an entire attack routine at once, then narrow it
down as the GM calls hits and misses.

Every die is rolled up front: to-hit, crit confirmations, normal damage, and
critical damage. You read off the attack totals, the GM says which ones hit,
and full-attack adds up the damage, broken down by type, so you can
also drop whatever the target is immune to.

You drive it from the Python REPL, with an optional
[window](#the-window) for clicking through a fight.

Supported game systems: D&D 3.0 (`"3.0"`), D&D 3.5 (`"3.5"`), Pathfinder
1E (`"pf1"`), and D&D 5E with the 2014 (`"5e-2014"`) or 2024 (`"5e-2024"`)
rules. See [Game systems](#game-systems) for how each one handles crits and
extra attacks.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then
try the bundled example character, Allister:

```sh
uvx full-attack allister
```

This starts a Python REPL with full-attack imported and each character you
name loaded into a variable named after it. This README calls Allister `al`
for short:

```python
>>> al = allister
>>> al
Allister (pf1)
Weapons:    strike +35, shield +32
Routines:   full (9)
Active:     merciful, power attack, haste, good hope
Buffs:      flanking, outflanking, held ground, combat expertise, defensive
            crane, housing spirit, corrupted outsider, death mark, challenge,
            sanctified heroism, greater heroism, smite, tiger style, charging,
            fighting defensively, higher ground, target blinded, target
            cowering, target helpless, target kneeling, target pinned, target
            prone, target squeezing, target stunned
Conditions: entangled, dazzled, exhausted, fatigued, frightened, grappled,
            invisible, prone, shaken, sickened, squeezing
```

To make a character of your own, start from an example:

```sh
uvx full-attack --init allister    # copies it to ~/.config/full-attack/
```

Edit `~/.config/full-attack/allister.toml` (see
[Writing a character file](#writing-a-character-file)), and
`uvx full-attack allister` loads your copy from then on. You can also pass a
file path, like `uvx full-attack path/to/grog.toml`, or load characters
from inside the REPL with `load(...)`. `uvx full-attack --list` shows the
characters available, and `--help` shows other options.

The weapon bonuses shown include the active buffs and conditions.

Type `cheat()` in the REPL for a one-screen cheat sheet of the most common
commands, with examples using your character's own routines, weapons, and
buffs. With several characters loaded, pick one with `cheat(brynn)`.

## A combat round

### 1. Roll the routine

```python
>>> fa = al.full()
>>> fa
#1 First unarmed strike: d20(11) + 33 = 44
Damage:
 10  monk
  7  holy
 25  sneak attack
  2  strength
  2  martial training
  5  magic
  4  merciful
 10  power attack
  2  good hope
--------------------
 67  Total

#2 First shield bash: d20(8) + 32 = 40
...

#6 Third shield bash: d20(20) + 22 = 42 (auto-hit)
Damage:
...
--------------------
 46  Total
Crit confirm: d20(3) + 22 = 25
Critical damage (x2):
...
--------------------
 62  Total
...
```

Attacks are numbered from 1. Call out the attack totals to the GM. A
threat also shows its confirmation roll and its full critical damage.
A natural 20 is flagged `(auto-hit)` and a natural 1 is flagged
`(auto-miss)`.

Keep `fa` around: everything below reuses the same rolls. Calling
`al.full()` again rolls a new routine.

To look at a single attack again, use `fa[6]` (`fa[-1]` is the last one).

### 2. Tell it which attacks landed

```python
>>> fa.hit(1, 2, 4).crit(6)
#1 First unarmed strike: 67
#2 First shield bash: 50
#4 Second shield bash: 52
#6 Third shield bash (crit x2): 62
====================
 10  monk
  7  holy
129  sneak attack
  6  strength
  2  martial training
 25  magic
  4  merciful
 30  power attack
 10  good hope
  8  weapon
--------------------
231  Total
```

- `crit(...)` marks confirmed crits. A crit counts as a hit, so there's no
  need to repeat it in `hit(...)`.
- Numbers that don't match an attack raise an error, so a typo like
  `fa.hit(10)` won't quietly drop damage.
- Each call to `hit(...)` or `crit(...)` *replaces* the previous one rather
  than adding to it. If the GM corrects you, just call it again with the
  full list.
- full-attack doesn't police the rules: you can `crit` an attack that
  didn't threaten, and it will happily show you its critical damage.

### 3. Remove damage the target ignores

```python
>>> fa.hit(1, 2, 4).crit(6).without("sneak")
```

`without(...)` drops every damage term whose label contains any of the
given strings (case-insensitive), keeping the same rolls. It works anywhere
in the chain, on a single attack too (`fa[2].without("sneak", "holy")`),
and you can call it as many times as you like.

Common uses: a target that is immune to precision damage (`"sneak"`), not
evil (`"holy"`), or a creature for which merciful should be off
(`"merciful"`).

## The window

For a whole fight, a window is often quicker than typing: it shows the
routine as a table, with every buff and condition as a column you can
click.

```python
>>> g = gui(al)
```

![The full-attack graphical user interface](https://raw.githubusercontent.com/ctrueden/full-attack/0.1.0/docs/window.png)

Or start with one open: `uvx full-attack --gui allister` opens a window for
each character named, as `allister_gui`. The REPL keeps working while the
window is open. `gui(al, "full", zoom=1.25)` picks the routine and the size.

As in the REPL, every die is rolled up front: switching buffs, calling
hits, and dropping damage types never rerolls anything. Only **Roll** does.

**Toolbar.** Pick the routine or weapon to roll, roll again (or press
`r`), adjust every attack's bonus, clear the hits you've
called (or press `Esc`), and zoom (or press `Ctrl` with `+`, `-`, or `0`).

**One row per attack:**

- **d20**: green for a natural 20, red for a natural 1, and yellow for a
  threat. With advantage or disadvantage, the roll kept comes first and
  the other is struck through.
- **Bonus** and **Hit**, the attack total to call out.
- **Conf**: in 3.x, a threat's confirmation total; in 5E, just `crit`.
- **H**, **C**, **M**: click when the GM rules it a hit, crit, or miss.
  Keys `1` to `9` cycle that attack through hit, crit, miss, and undecided.
- **Dmg** and **Crit**: the attack's normal and critical damage.

An attack that needs a buff, like Allister's haste attack, is grayed out
while the buff is off. It keeps its row number, so the window's numbers
can run ahead of the REPL's, which skip such attacks.

**Buff and condition columns** (buffs in blue, conditions in red): click
a cell to switch that buff for one attack only, say when only the first
attack is a charge. Click the column header to switch it for every attack.
A header's box is filled when every attack has the buff, and half-filled
when only some do. Hover over a cell to see what it does to that attack.

**Damage columns** break each attack's damage down by type. Click a
type's header to drop it everywhere, as with `without(...)`.

**The bottom row** totals the damage of the attacks you've called as hits
and crits, by type.

Back in the REPL, `g.attacks` gives the attacks as shown, with your calls
applied, so `g.attacks.without("holy")` works as usual. `g.character` gives
the character with the buffs you switched from column headers, so
`al = g.character` keeps them. `g.roll()` rolls again.

The window needs tkinter. Pythons from uv include it; on Linux, a system
Python may need a package such as `python3-tk`.

## Other rolls

Attack with a single weapon (a standard action, attack of opportunity, ...):

```python
>>> al.strike()
>>> al.shield()
```

The result works the same as a routine: `al.strike().hit(1)`.

Roll a damage expression on its own:

```python
>>> roll("2d6 fire - 1 weak")
  9  fire
 -1  weak
--------------------
  8  Total
```

Labels are optional here, so `roll("1d20 + 5")` works too. Terms without
one are labeled `die`, `dice`, `bonus`, or `penalty`. A bare `roll()` rolls
a d20, and `roll(5)` is short for `roll("1d20 + 5")`.

An ad-hoc attack, without a character file. Arguments after the damage are
the crit range and multiplier:

```python
>>> one_attack(18, "1d12 greataxe + 7 strength", 20, 3)
```

## Buffs, conditions, and circumstances

Buffs and conditions are named sets of modifiers you can switch on and off:
to attack bonuses, to damage, and to damage on a crit only. The character
summary lists which ones are active.

Each game system comes with standard ones that every character has, such
as `flanking`, `charging`, `shaken` and `sickened` in 3.x, or `poisoned`
and `invisible` in 5E (see [Standard buffs and conditions](#standard-buffs-and-conditions)).
The rest come from the character file.

For one roll only:

```python
>>> al.full(buffs="-power attack")
>>> al.full(buffs=["smite", "flanking", "shaken"])
```

For the rest of the fight, until you change it back:

```python
>>> al += "held ground"
>>> al -= "haste", "power attack"
>>> al = al.buff("smite", "-held ground")   # several changes, both ways
```

In `buffs=...` and `buff(...)`, a name on its own (or with `+`) switches a
buff on, and a leading `-` switches it off. Conditions toggle exactly the
same way: `al += "shaken"`.

Rolls you've already made keep their numbers: changing `al` never changes an
existing `fa`.

Switching off haste also drops the haste attack from the routine.

For a one-off circumstance that isn't worth a buff, adjust the attack bonus
for one roll, either for every weapon or per weapon:

```python
>>> al.full(bonus=2)
>>> al.full(bonus={"shield": -2})
```

### Advantage and disadvantage

Roll two d20s and keep the higher (advantage) or lower (disadvantage):

```python
>>> brynn.attack("attack", buffs="advantage")
#1 Attack 1: adv(15, 18) + 9 = 27
...
```

In 5E, `advantage` and `disadvantage` are standard conditions, so they
switch on and off like any other: for one roll, for the rest of the fight
(`brynn += "disadvantage"`), or for a single attack in the window.
Other buffs and conditions can grant either one too (`advantage = true` or
`disadvantage = true`), so `poisoned` gives disadvantage. As in 5E, any
advantage plus any disadvantage cancel out, leaving a normal roll.

In any system, `adv=True` or `dis=True` gives advantage or disadvantage for
one roll, e.g. for 3.x effects that roll twice and keep the better result.

### Alternatives and stacking

Buffs that are alternatives to each other, like `flanking` and
`outflanking`, share a `group`: switching one on switches the others off.
Beyond that, full-attack doesn't know the stacking rules: if two buffs
don't stack (say, two morale bonuses), don't switch both on.

## Writing a character file

Character files are [TOML](https://toml.io/). Put them in
`~/.config/full-attack/` to load them by name (`load("allister")` reads
`allister.toml`, or else the bundled example of that name), or load any
file directly with `load("path/to/grog.toml")` (the `.toml` is optional
when the path has a `/`). `characters()` lists the names available.
(If `$XDG_CONFIG_HOME` is set, that is used instead of `~/.config`.)

See [allister.toml](https://github.com/ctrueden/full-attack/blob/main/src/fullattack/examples/allister.toml) for a complete
one, or copy it with `full-attack --init allister`.

```toml
name = "Grog"        # optional; defaults to the file name
system = "pf1"       # "3.0", "3.5", "pf1", "5e-2014" or "5e-2024"

[weapons.axe]
bonus = 18           # attack bonus, before buffs and conditions
damage = "1d12 greataxe + ~1d6 flaming + 7 strength"
crit_range = 20      # threatens on 20 (the default)
crit_mult = 3        # x3 damage on a crit (default x2)

[weapons.bite]
bonus = 13
damage = "1d6 bite + 3 strength"

[weapons.javelin]
bonus = 12
damage = "1d6 javelin + 7 strength"
ranged = true        # gets buffs' ranged values (default: melee)

[routines]
full = [
  { weapon = "axe", label = "Greataxe" },
  { weapon = "axe", step = 1, label = "Greataxe (iterative)" },
  { weapon = "axe", step = 2 },
  { weapon = "bite", bonus = -5 },  # secondary natural attack
  { weapon = "axe", label = "Haste", buff = "haste" },
]

[buffs.rage]
active = true                      # on when the character loads
attack = 2                         # a value for every weapon...
damage = { axe = "3 rage", bite = "1 rage" }  # ...or one per weapon

[buffs.haste]
attack = 1

[buffs."vicious strikes"]
crit_damage = { axe = "1d6 bleed" }  # added on a crit only

[buffs.flanking]
group = "flanking"                 # alternatives: one at a time
attack = 2

[buffs.outflanking]
group = "flanking"
attack = 4

[conditions.shaken]
attack = -2
```

**Weapons.** Each one needs a `bonus` and a `damage` expression. In 3.x,
`crit_range` and `crit_mult` set the critical threat range and multiplier;
in 5E, `crit_range` sets the lowest natural roll that crits.
Mark ranged weapons with `ranged = true`.
The weapon's name (`axe`) doubles as a method: `grog.axe()`.

**Routines.** A list of attacks, each naming a `weapon`. `step` is the
iterative attack number, counting from 0: in 3.x each step takes another
−5 (step 1 is −5, step 2 is −10, and so on), and step defaults to 0. 5E
has no iterative penalty, so `step` makes no difference there. `bonus`
adjusts that attack's bonus alone, on top of the weapon's, such as for
two-weapon fighting (`bonus = -2`) or a secondary natural attack. `label`
names the attack in the output (it defaults to the weapon name). Each
routine is also a method: `grog.full()`. A routine and a weapon can't share
a name. An entry with a `buff` is only rolled while that buff is active.

**Buffs and conditions** can set `attack` (a number), `damage` and
`crit_damage` (expressions), `advantage` and `disadvantage` (true or
false), `active`, and `group`. Each of these except `active` and `group`
can be a single value for every weapon or a table of values per weapon.
In a table, the keys `melee` and `ranged` stand for every weapon of that
kind that the table doesn't name, e.g. `attack = { melee = 4, ranged = -4 }`
(so no weapon can be named `melee` or `ranged`).
Switching on a buff switches off the others in its `group`, and at most one buff per group can start out `active`.
`crit_damage` is added to critical damage as is, without being multiplied.
Conditions go in `[conditions.NAME]` and work the same way as buffs; they
are just listed separately. Each name must be unique across both.
A buff or condition with the same name as a standard one replaces it.

### Standard buffs and conditions

Every character also has its game system's standard buffs and conditions,
listed after its own. Ability score penalties (like fatigued's −2 Str and
Dex) count against attack rolls only; how they change damage depends on the
weapon, so add that to your own version if you need it.

| | Buffs | Conditions |
|---|---|---|
| 3.0, 3.5, PF1 | `charging` +2 melee, `flanking` +2 melee, `fighting defensively` −4, `higher ground` +1 melee; target buffs below | `dazzled` −1, `entangled` −2, `exhausted` −3, `fatigued` −1, `frightened` −2, `invisible` +2, `prone` −4 melee, `shaken` −2; 3.5 and PF1 also have `sickened` −2 and −2 damage and `squeezing` −4, and PF1 has `grappled` −2 |
| 5E | target buffs below | `advantage`, `invisible` (advantage); `disadvantage`, `blinded`, `frightened`, `poisoned`, `prone`, `restrained` (disadvantage); 2014 also has `exhaustion 3+` (disadvantage), and 2024 has `grappled` (disadvantage) and `exhaustion 1` to `exhaustion 5` (−2 per level, in an `exhaustion` group) |

The "target …" buffs are the state of the creature you're attacking, as it
changes your attack roll:

| Target is | 3.0 | 3.5, PF1 | 5E |
|---|---|---|---|
| `target blinded` | +2 | +2 | advantage |
| `target climbing` | +2 | | |
| `target cowering` | +2 | +2 | |
| `target helpless` | +4 melee | +4 melee | |
| `target invisible` | | | disadvantage |
| `target kneeling` (or sitting) | +2 melee, −2 ranged | +2 melee, −2 ranged | |
| `target off balance` | +2 | | |
| `target paralyzed` | | | advantage |
| `target petrified` | | | advantage |
| `target pinned` | +4 melee, −4 ranged | +4 melee | |
| `target prone` | +4 melee, −4 ranged | +4 melee, −4 ranged | advantage melee, disadvantage ranged |
| `target restrained` | | | advantage |
| `target running` | −2 ranged | | |
| `target squeezing` | | +4 | |
| `target stunned` | +2 | +2 | advantage |
| `target unconscious` | | | advantage |

In 5E, a prone target really gives advantage within 5 feet and
disadvantage beyond, which full-attack reads as melee and ranged.

`flanking` and `fighting defensively` are each in a group of the same name,
`exhausted` and `fatigued` in `fatigue`, `frightened` and `shaken` in
`fear`, and `target kneeling` and `target prone` in `target posture`, so
your own alternatives can join them: Allister's `defensive crane` is in the
`fighting defensively` group.

To change one, define it in the character file: your version replaces the
standard one outright, so repeat its `group` if you want to keep it.
Allister's `flanking` is +3 thanks to a ring, and his `entangled` is −4
because he attacks with Dex. The definitions are in
[systems/standard](https://github.com/ctrueden/full-attack/tree/main/src/fullattack/systems/standard).

Mistakes are reported with their location, e.g.
`grog.toml: weapons.axe.damage: Could not parse term: 'oops'`.
After editing a file, `load` it again to pick up the changes.

### Damage expressions

An expression is a list of terms joined by `+` or `-`:

```
2d10 monk + ~2d6 holy + ~10d6 sneak attack + 7 strength - 2 enfeebled
```

- `NdM label` rolls N dice with M sides; `N label` is a flat amount.
- Every term needs a label. Labels can contain spaces and hyphens
  (`two-weapon fighting`), and terms with the same label are combined in
  totals.
- Mark **extra** damage with `~`: any dice beyond the weapon's own, such as
  sneak attack, flaming, holy, or merciful. In 3.x and Pathfinder 1E, a
  critical hit multiplies the weapon's dice and flat bonuses, but never
  extra damage. In 5E, `~` makes no difference.
- A `-` term subtracts.

## Game systems

| | Crit threat | Confirm roll | Crit damage | Extra attacks |
|---|---|---|---|---|
| 3.0, 3.5, PF1 | natural `crit_range`–20 | yes | weapon dice and flat bonuses ×`crit_mult`; `~` extra damage not multiplied | −5 per `step` |
| 5E | natural `crit_range`–20 | no | every damage die rolled twice, `~` included; flat bonuses not | no penalty |

In every system, a natural 20 is flagged `(auto-hit)` and a natural 1
`(auto-miss)`. [brynn.toml](https://github.com/ctrueden/full-attack/blob/main/src/fullattack/examples/brynn.toml) is a 5E
(2014) character, a Champion fighter with Extra Attack and Action Surge.

## Colors

Every other attack gets a shaded background, and inactive buffs and
conditions are shown in gray. Choose a theme to match your terminal:

```python
>>> set_theme("light")   # or "dark", or "plain" for no colors
```

Or launch with `full-attack --theme light`, or set `FULL_ATTACK_THEME=light`
in your environment. Otherwise
full-attack guesses: it uses `$COLORFGBG` if your terminal sets it, and
dark if not. Colors are switched off when `$NO_COLOR` is set, or when output
isn't going to a terminal.

## Tips

- **Reproducible rolls:** `import random; random.seed(42)` before rolling.
- **Rolling your own dice:** every rolling function accepts `dice=`, a
  function that takes a number of sides and returns the result. For
  example, to always roll the maximum:
  `al.full(dice=lambda sides: sides)`.

## Development

To work from a clone of this repository, use `uv run full-attack allister`
(or `uv run python -m fullattack allister`).

```sh
make test   # run the tests
make lint   # format and lint
```
