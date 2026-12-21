import tomllib
from pathlib import Path

import pytest

from fullattack import load, parse_character
from fullattack.config import standard
from fullattack.systems import SYSTEMS

EXAMPLE = (
    Path(__file__).parent.parent / "src" / "fullattack" / "examples" / "allister.toml"
)

CHARACTER = tomllib.loads("""
system = "pf1"

[weapons.axe]
bonus = 10
damage = "1d8 axe + ~1d6 frost"
crit_range = 20
crit_mult = 3

[weapons.dagger]
bonus = 8
damage = "1d4 dagger"

[routines]
full = [
  { weapon = "axe" },
  { weapon = "dagger", step = 1, bonus = -2, label = "Off hand" },
  { weapon = "axe", label = "Haste", buff = "haste" },
]

[buffs.rage]
active = true
damage = "2 rage"

[buffs.bless]
damage = { axe = "1 bless" }

[buffs.focus]
attack = { dagger = 3 }
crit_damage = "1d4 bleed"

[buffs.haste]
attack = 1

[buffs.flanking]
group = "flanking"
attack = 2

[buffs.outflanking]
group = "flanking"
attack = 4

[conditions.shaken]
attack = -2
""")


def test_routine(script):
    c = parse_character(CHARACTER, "Grog")
    # axe: d20, 1d8, 1d6, 2 rage, crit extra 2x 1d8; dagger: d20, 1d4, crit 1d4
    fa = c.full(dice=script(12, 5, 4, 3, 2, 9, 3, 4))
    assert fa[1].label == "axe" and fa[1].bonus == 10
    assert fa[1].damage.total == 5 + 4 + 2
    assert fa[1].crit_note == "x3"
    assert fa[2].label == "Off hand" and fa[2].bonus == 8 - 5 - 2
    assert fa[2].damage.total == 3 + 2


def test_buff_toggles(script):
    c = parse_character(CHARACTER)
    assert c.active == {"rage"}
    assert c.buff("bless", "-rage").active == {"bless"}
    o = c.attack("axe", buffs=("+bless",), dice=script(12, 5, 4, 1, 1))[1]
    assert [t.label for t in o.damage.terms] == ["axe", "frost", "rage", "bless"]
    o = c.attack("axe", buffs="-rage", dice=script(12, 5, 4, 1, 1))[1]
    assert [t.label for t in o.damage.terms] == ["axe", "frost"]
    with pytest.raises(ValueError, match="Unknown buff"):
        c.buff("bardsong")


def test_single_weapon_attack(script):
    c = parse_character(CHARACTER)
    fa = c.dagger(dice=script(20, 2, 3, 1))
    assert len(fa) == 1 and fa[1].check.auto_hit


def test_unknown_name():
    c = parse_character(CHARACTER)
    with pytest.raises(AttributeError):
        c.flurry()
    with pytest.raises(ValueError, match="Unknown routine or weapon"):
        c.attack("flurry")


@pytest.mark.parametrize(
    "change, error",
    [
        ({"system": "gurps"}, "Unknown game system"),
        ({"weapons": {"axe": {"damage": "1d8 axe + oops"}}}, r"weapons\.axe\.damage"),
        ({"weapons": {"axe": {"keen": True}}}, "invalid pf1 weapon rules"),
        ({"routines": {"full": [{"weapon": "bow"}]}}, "unknown weapon 'bow'"),
        ({"buffs": {"bless": {"damage": {"bow": "1 bless"}}}}, "unknown weapon"),
        ({"buffs": {"bless": {"attack": {"bow": 1}}}}, "unknown weapon"),
        ({"routines": {"full": [{"weapon": "axe", "buff": "x"}]}}, "unknown buff"),
        ({"conditions": {"rage": {}}}, "already defined"),
        ({"buffs": {"x": {"advantage": {"bow": True}}}}, "unknown weapon"),
        (
            {
                "buffs": {
                    "a": {"group": "g", "active": True},
                    "b": {"group": "g", "active": True},
                }
            },
            "both active",
        ),
    ],
)
def test_config_errors(change, error):
    with pytest.raises(ValueError, match=error):
        parse_character({**CHARACTER, **change})


def test_load_example():
    allister = load(EXAMPLE)
    assert allister.name == "Allister"
    assert len(allister.routines["full"]) == 9
    # Base +37/+34, with power attack (-5), haste (+1), and good hope (+2),
    # and -2 for two-weapon fighting on the strikes.
    assert [o.bonus for o in allister.full()] == [33, 32, 28, 27, 23, 22, 18, 33]
    # The slam needs held ground (+2), and the haste attack needs haste.
    held = allister.full(buffs=["held ground", "-haste"])
    assert len(held) == 8 and held[-1].label == "Eternal defender slam"
    # power attack -5, good hope +2, held ground +2, iterative step 1 -5
    assert held[-1].bonus == 34 - 5 + 2 + 2 - 5


def test_load_by_name(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "full-attack").mkdir()
    (tmp_path / "full-attack" / "grog.toml").write_text('system = "3.5"\n')
    c = load("grog")
    assert c.name == "Grog" and c.system.name == "3.5"


def test_load_without_suffix():
    assert load(EXAMPLE.with_suffix("")).name == "Allister"


def test_attack_modifiers(script):
    c = parse_character(CHARACTER)
    assert [o.bonus for o in c.full(buffs="haste", dice=script(*[1] * 30))] == [
        11,
        2,
        11,
    ]
    fa = c.full(buffs=["focus", "shaken"], bonus={"axe": 5}, dice=script(*[1] * 30))
    assert [o.bonus for o in fa] == [13, 2]
    assert c.dagger(bonus=-1, dice=script(*[1] * 9))[1].bonus == 7


def test_crit_only_damage(script):
    c = parse_character(CHARACTER)
    # d20, 1d4 dagger, crit extra 1d4, then crit-only 1d4 bleed
    o = c.dagger(buffs=["focus", "-rage"], dice=script(5, 2, 3, 4))[1]
    assert [t.label for t in o.damage.terms] == ["dagger"]
    assert [(t.label, t.value) for t in o.crit_damage.terms] == [
        ("dagger", 5),
        ("bleed", 4),
    ]


def test_summary():
    text = str(parse_character(CHARACTER, "Grog").buff("haste"))
    assert "Weapons:    axe +11, dagger +9" in text
    assert "Active:     rage, haste" in text
    assert "Buffs:      bless, focus" in text
    assert "Conditions: shaken" in text


def test_buff_groups():
    c = parse_character(CHARACTER)
    assert c.buff("flanking").buff("outflanking").active == {"rage", "outflanking"}
    assert c.buff("outflanking", "flanking").active == {"rage", "flanking"}
    assert c.buff("flanking", "-flanking").active == {"rage"}
    assert c.buff("flanking", "haste").active == {"rage", "flanking", "haste"}


def test_buff_operators():
    c = parse_character(CHARACTER)
    original = c
    c += "haste"
    assert c.active == {"rage", "haste"}
    c -= "rage", "haste"
    assert c.active == set()
    c += ["flanking", "shaken"]
    c += "outflanking"
    assert c.active == {"outflanking", "shaken"}
    assert original.active == {"rage"}
    with pytest.raises(ValueError, match="plain name"):
        c -= "-shaken"
    with pytest.raises(TypeError):
        c + 3
    with pytest.raises(ValueError, match="Unknown buff or condition"):
        c += "bardsong"


def test_summary_dims_inactive():
    from fullattack import set_theme

    set_theme("dark")
    lines = str(parse_character(CHARACTER, "Grog")).split("\n")
    buffs = next(line for line in lines if line.startswith("Buffs:"))
    assert buffs.startswith("Buffs:      \x1b[38;5;242mbless, focus, haste, flanking,")
    assert buffs.endswith("\x1b[0m")
    assert "\x1b[" not in lines[3]  # Active


@pytest.mark.parametrize("system", list(SYSTEMS))
def test_standard_buffs_parse(system):
    """Every system's standard buffs and conditions load, with and without weapons."""
    standard_names = {name for section in standard(system).values() for name in section}
    assert standard_names
    for data in ({}, {"weapons": {"axe": {}}}):
        c = parse_character({"system": system, **data})
        assert set(c.buffs) == standard_names


def test_standard_buffs(script):
    c = parse_character(CHARACTER)
    assert c.buffs["charging"].attack == {"axe": 2, "dagger": 2}
    assert c.buffs["sickened"].condition
    assert c.buff("exhausted", "fatigued").active == {"rage", "fatigued"}
    # d20, 1d8, 1d6, then two more 1d8 for a x3 crit
    o = c.axe(buffs=["sickened", "-rage"], dice=script(10, 5, 4, 1, 1))[1]
    assert o.bonus == 8
    assert [(t.label, t.value) for t in o.damage.terms] == [
        ("axe", 5),
        ("frost", 4),
        ("sickened", -2),
    ]


def test_own_buffs_replace_standard():
    c = parse_character(CHARACTER)
    # The character's own flanking and shaken replace the standard ones,
    # whole: its shaken has no group, so it no longer replaces frightened.
    assert c.buffs["flanking"].attack == {"axe": 2, "dagger": 2}
    assert c.buff("frightened", "shaken").active == {"rage", "frightened", "shaken"}
    # Its own come first, in order, then the standard ones.
    assert list(c.buffs)[:8] == [
        "rage",
        "bless",
        "focus",
        "haste",
        "flanking",
        "outflanking",
        "shaken",
        "charging",
    ]
    # One may even switch sections, e.g. to show a condition as a buff.
    c = parse_character(
        {**CHARACTER, "routines": {}, "buffs": {"invisible": {"attack": 4}}}
    )
    assert not c.buffs["invisible"].condition
    assert c.buffs["invisible"].attack == {"axe": 4, "dagger": 4}


def test_5e_advantage_conditions(script):
    c = parse_character({"system": "5e-2024", "weapons": {"sword": {"bonus": 5}}})
    assert c.buffs["advantage"].condition and c.buffs["disadvantage"].condition
    roll = script(4, 15)
    assert c.sword(buffs="advantage", dice=roll)[1].d20 == 15
    roll = script(4, 15)
    assert c.sword(buffs="disadvantage", dice=roll)[1].d20 == 4
    roll = script(4, 15)
    both = c.sword(buffs=["invisible", "disadvantage"], dice=roll)[1]
    assert both.mode is None and both.d20 == 4


def test_5e_editions():
    c14 = parse_character({"system": "5e-2014", "weapons": {"sword": {}}})
    c24 = parse_character({"system": "5e-2024", "weapons": {"sword": {}}})
    assert "grappled" not in c14.buffs
    assert c24.buffs["grappled"].disadvantage == {"sword": True}
    assert c14.buffs["exhaustion 3+"].disadvantage == {"sword": True}
    c24 = c24.buff("exhaustion 2", "exhaustion 4")
    assert c24.active == {"exhaustion 4"}
    assert c24.buffs["exhaustion 4"].attack == {"sword": -8}


RANGED = {
    "system": "3.5",
    "weapons": {
        "sword": {"bonus": 10},
        "bow": {"bonus": 8, "ranged": True},
        "sling": {"bonus": 6, "ranged": True},
    },
}


def test_melee_and_ranged_values():
    buff = {"attack": {"melee": 2, "ranged": -2, "sling": 1}}
    c = parse_character({**RANGED, "buffs": {"aim": buff}})
    assert not c.weapons["sword"].ranged and c.weapons["bow"].ranged
    # A weapon's own entry wins over its kind's.
    assert c.buffs["aim"].attack == {"sword": 2, "bow": -2, "sling": 1}
    c = parse_character({**RANGED, "buffs": {"aim": {"attack": {"ranged": 1}}}})
    assert c.buffs["aim"].attack == {"bow": 1, "sling": 1}


@pytest.mark.parametrize("kind", ["melee", "ranged"])
def test_weapon_kind_names_reserved(kind):
    with pytest.raises(ValueError, match="reserved"):
        parse_character({"system": "3.5", "weapons": {kind: {}}})


def test_standard_melee_and_ranged():
    c = parse_character(RANGED)
    assert c.buffs["prone"].attack == {"sword": -4}
    assert c.buffs["target prone"].attack == {"sword": 4, "bow": -4, "sling": -4}
    assert c.buff("target prone", "target kneeling").active == {"target kneeling"}
    c = parse_character({**RANGED, "system": "5e-2014"})
    assert c.buffs["target prone"].advantage == {"sword": True}
    assert c.buffs["target prone"].disadvantage == {"bow": True, "sling": True}
