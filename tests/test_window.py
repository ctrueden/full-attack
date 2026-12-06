import random

import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture
def root():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    yield root
    root.destroy()


def test_table(root):
    from fullattack import load
    from fullattack.window import AttackTable

    random.seed(3)
    t = AttackTable(root, load("allister"), None)
    assert len(t.attacks) == 8  # The slam needs held ground.
    d20s = [o.d20 for o in t.attacks]

    t.toggle_all("held ground")
    assert len(t.attacks) == 9
    assert "held ground" in t.character.active

    t.toggle_row(0, "flanking")
    t.toggle_row(0, "outflanking")  # Same group: replaces flanking.
    assert {"outflanking"} <= t.rows[0].active
    assert "flanking" not in t.rows[0].active
    assert "flanking" not in t.character.active

    t.set_result(0, "H")
    t.set_result(1, "C")
    t.toggle_omit("sneak attack")
    seq = t.attacks
    assert seq.hits == {1} and seq.crits == {2}
    assert "sneak attack" not in {term.label for term in seq.damage.terms}
    assert [o.d20 for o in seq][:2] == d20s[:2]  # Nothing was rerolled.

    t.set_result(0, "H")  # Clicking again clears it.
    assert t.rows[0].result is None


def test_zoom(root):
    from fullattack import load
    from fullattack.window import AttackTable

    t = AttackTable(root, load("brynn"), None)
    t.window.update()
    width = t.canvas.winfo_reqwidth()
    size = t.font.cget("size")

    t.set_zoom(1.5)
    assert t.zoom_var.get() == "150%"
    assert t.font.cget("size") > size
    assert t.canvas.winfo_reqwidth() > width * 1.3

    t._step_zoom(1)
    assert t.zoom == 1.75
    t._step_zoom(-1)
    t._step_zoom(-1)
    assert t.zoom == 1.25
    t._step_zoom(0)
    assert t.zoom == 1.0
    assert t.font.cget("size") == size
