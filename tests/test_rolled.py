import random

import pytest

from fullattack import enabled, evaluate, load, preroll


def _max(sides):
    return sides


@pytest.mark.parametrize("name,routine", [("allister", "full"), ("brynn", "attack")])
def test_matches_attack(name, routine):
    """With every die at its maximum, evaluating a preroll matches rolling."""
    c = load(name)
    rolled = [r for r in preroll(c, routine, _max) if enabled(r, c.active)]
    expected = c.attack(routine, dice=_max)
    assert len(rolled) == len(expected)
    for r, o in zip(rolled, expected):
        got = evaluate(c, r, c.active)
        assert got.label == o.label
        assert got.to_hit == o.to_hit
        assert got.confirm_total == o.confirm_total
        assert got.damage.total == o.damage.total
        assert got.crit_damage.total == o.crit_damage.total


def test_toggling_keeps_rolls():
    random.seed(1)
    c = load("allister")
    first = preroll(c, "full")[0]
    before = evaluate(c, first, c.active)
    after = evaluate(c, first, c.active | {"smite", "tiger style"})
    assert after.d20 == before.d20
    assert after.bonus == before.bonus + 6
    assert after.damage.total == before.damage.total + 20
    assert after.damage.without("smite").total == before.damage.total
    # On a x2 crit, smite doubles; tiger style adds unmultiplied bleed.
    bleed = after.crit_damage.total - before.crit_damage.total - 40
    assert 1 <= bleed <= 4


def test_gated_entries():
    c = load("allister")
    haste = preroll(c, "full", _max)[-1]
    assert enabled(haste, c.active)
    assert not enabled(haste, c.active - {"haste"})


def test_advantage_and_disadvantage():
    c = load("brynn")
    rolls = iter([5, 17] + [3] * 50)
    r = preroll(c, "greatsword", lambda sides: next(rolls))[0]
    assert r.d20s == (5, 17)
    assert evaluate(c, r, c.active).d20 == 5
    assert evaluate(c, r, {"invisible"}).d20 == 17
    assert evaluate(c, r, {"poisoned"}).d20 == 5
    both = evaluate(c, r, {"invisible", "poisoned"})
    assert (both.d20, both.mode) == (5, None)
    assert evaluate(c, r, c.active, adv=True).mode == "adv"
