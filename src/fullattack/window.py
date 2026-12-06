"""A one-window table for a character's attacks, buffs, and damage.

Open it from the REPL with `g = gui(al)`: the window stays live while you
keep typing, and `g.attacks` and `g.character` hand its state back.

Every die is rolled up front (see `rolled`), so toggling a buff, a hit, or
a damage type never rerolls anything; only Roll does.
"""

import sys
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, replace
from math import cos, radians, sin
from tkinter import ttk

from .attack import AttackOutcome, AttackSequence
from .character import Buff, Character
from .config import load
from .dice import Damage, Term
from .rolled import RolledEntry, enabled, evaluate, preroll

ANGLE = 60  # Rotation of column headers, in degrees counterclockwise.
ROW = 20  # Row height in pixels.
BUFF_W = 20  # Width of a buff column.
DMG_W = 30  # Width of a damage-type column.
PAD = 6

COLORS = {
    "bg": "#ffffff",
    "stripe": "#f2f4f7",
    "grid": "#d5d9df",
    "text": "#1f2328",
    "dim": "#a0a6ad",
    "buff": "#2f6fdf",
    "condition": "#d9534f",
    "nat20": "#c9efc9",
    "nat1": "#f7cccc",
    "threat": "#f8e2a6",
    "H": "#3a9a4a",
    "C": "#d49a00",
    "M": "#8a9099",
    "crit": "#a86f00",
}

RESULTS = ("H", "C", "M")
ZOOMS = (0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)


def _term_text(t: Term) -> str:
    dice = f"{abs(t.count)}d{t.die}" if t.die else str(abs(t.count))
    return f"{'-' if t.count < 0 else '+'}{'~' if t.extra else ''}{dice} {t.label}"


def _describe(buff: Buff, weapon: str) -> str:
    """What a buff does to one weapon, e.g. "-5 attack, +10 power attack"."""
    parts = []
    if buff.attack.get(weapon):
        parts.append(f"{buff.attack[weapon]:+d} attack")
    parts += [_term_text(t) for t in buff.damage.get(weapon, ())]
    parts += [f"{_term_text(t)} (crit only)" for t in buff.crit_damage.get(weapon, ())]
    if buff.advantage.get(weapon):
        parts.append("advantage")
    if buff.disadvantage.get(weapon):
        parts.append("disadvantage")
    return ", ".join(parts) or f"no effect on {weapon}"


def _by_label(damage: Damage) -> dict[str, int]:
    return {t.label: t.value for t in damage.terms}


def _drop(damage: Damage, labels: set[str]) -> Damage:
    return Damage(tuple(t for t in damage.terms if t.label not in labels))


@dataclass
class _Row:
    """One routine entry: its rolls, its buffs, and the GM's ruling on it."""

    rolled: RolledEntry
    active: frozenset[str]
    result: str | None = None  # "H", "C", "M", or None before the GM rules


class AttackTable:
    """The window: a toolbar over one canvas-drawn table."""

    def __init__(
        self,
        master: tk.Misc,
        character: Character,
        routine: str | None,
        zoom: float = 1.0,
    ):
        self.character = character
        self.zoom = zoom
        self.routine = routine or next(iter([*character.routines, *character.weapons]))
        self.rows: list[_Row] = []
        self.omitted: set[str] = set()
        self._targets: list[tuple[tuple[int, int, int, int], object, str]] = []

        self.window = tk.Toplevel(master)
        self.window.title(f"full-attack: {character.name}")
        style = ttk.Style(self.window)
        if "clam" in style.theme_names() and sys.platform.startswith("linux"):
            style.theme_use("clam")
        self._fonts()
        self._toolbar()
        self.canvas = tk.Canvas(
            self.window, background=COLORS["bg"], highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.status = ttk.Label(
            self.window, text="", anchor="w", padding=(PAD, 2), font=self.ui
        )
        self.status.pack(fill="x")
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", lambda e: self.status.configure(text=""))
        self.window.bind("<Key>", self._key)
        for keys, step in (
            (("plus", "equal", "KP_Add"), 1),
            (("minus", "KP_Subtract"), -1),
            (("0", "KP_0"), 0),
        ):
            for key in keys:
                self.window.bind(
                    f"<Control-{key}>", lambda e, step=step: self._step_zoom(step)
                )
        self.roll()

    # -- Setup --

    def _fonts(self) -> None:
        """Fonts for this window, at sizes `_scale_fonts` sets from the zoom."""
        ui = tkfont.nametofont("TkDefaultFont").actual()
        family = ui["family"]
        # Note: A negative size is in pixels rather than points.
        self._sizes = {"font": 9, "bold": 9, "struck": 9, "big": 12, "ui": ui["size"]}
        self.font = tkfont.Font(family=family)
        self.bold = tkfont.Font(family=family, weight="bold")
        self.struck = tkfont.Font(family=family, overstrike=True)
        self.big = tkfont.Font(family=family, weight="bold")
        self.ui = tkfont.Font(family=family)
        # The toolbar's ttk widgets take fonts through styles of their own.
        self._style = f"FullAttack{id(self)}"
        style = ttk.Style(self.window)
        for kind in ("TButton", "TCheckbutton", "TLabel"):
            style.configure(f"{self._style}.{kind}", font=self.ui)
        self._scale_fonts()

    def _scale_fonts(self) -> None:
        # Note: Widgets using these fonts update when they change.
        for name, size in self._sizes.items():
            zoomed = round(abs(size) * self.zoom) or 1
            getattr(self, name).configure(size=zoomed if size > 0 else -zoomed)

    def set_zoom(self, zoom: float) -> None:
        """Scale the whole window, e.g. 1.25 for 125%."""
        self.zoom = zoom
        self.zoom_var.set(f"{round(zoom * 100)}%")
        self._scale_fonts()
        self.redraw()

    def _step_zoom(self, step: int) -> None:
        """Zoom to the next level up or down, or back to 100% for a step of 0."""
        if step == 0:
            self.set_zoom(1.0)
            return
        levels = [z for z in ZOOMS if (z > self.zoom if step > 0 else z < self.zoom)]
        if levels:
            self.set_zoom(min(levels) if step > 0 else max(levels))

    def _toolbar(self) -> None:
        bar = ttk.Frame(self.window, padding=(PAD, PAD, PAD, 0))
        bar.pack(fill="x")
        ttk.Label(bar, text=self.character.name, font=self.big).pack(side="left")
        ttk.Label(
            bar, text=f"({self.character.system.name})", style=f"{self._style}.TLabel"
        ).pack(side="left", padx=(2, 12))
        names = [*self.character.routines, *self.character.weapons]
        self.routine_var = tk.StringVar(value=self.routine)
        box = ttk.Combobox(
            bar,
            textvariable=self.routine_var,
            values=names,
            state="readonly",
            width=max(map(len, names)) + 1,
            font=self.ui,
        )
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda e: self._set_routine())
        button = f"{self._style}.TButton"
        ttk.Button(bar, text="Roll (r)", command=self.roll, style=button).pack(
            side="left", padx=4
        )
        ttk.Label(bar, text="Bonus", style=f"{self._style}.TLabel").pack(
            side="left", padx=(12, 2)
        )
        self.bonus_var = tk.IntVar(value=0)
        ttk.Spinbox(
            bar,
            from_=-50,
            to=50,
            width=4,
            textvariable=self.bonus_var,
            command=self.redraw,
            font=self.ui,
        ).pack(side="left")
        self.bonus_var.trace_add("write", lambda *a: self.redraw())
        self.adv_var = tk.BooleanVar()
        self.dis_var = tk.BooleanVar()
        for text, var in (("Adv", self.adv_var), ("Dis", self.dis_var)):
            ttk.Checkbutton(
                bar,
                text=text,
                variable=var,
                command=self.redraw,
                style=f"{self._style}.TCheckbutton",
            ).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Clear hits (Esc)", command=self.clear, style=button).pack(
            side="left", padx=(12, 0)
        )
        # Zoom, at the far right.
        self.zoom_var = tk.StringVar(value=f"{round(self.zoom * 100)}%")
        zoom = ttk.Combobox(
            bar,
            textvariable=self.zoom_var,
            values=[f"{round(z * 100)}%" for z in ZOOMS],
            state="readonly",
            width=5,
            font=self.ui,
        )
        zoom.pack(side="right")
        zoom.bind(
            "<<ComboboxSelected>>",
            lambda e: self.set_zoom(int(self.zoom_var.get().rstrip("%")) / 100),
        )
        ttk.Label(bar, text="Zoom", style=f"{self._style}.TLabel").pack(
            side="right", padx=(12, 2)
        )

    # -- State changes --

    def _set_routine(self) -> None:
        self.routine = self.routine_var.get()
        self.roll()

    def roll(self) -> None:
        """Roll every die again, starting each attack from the character's buffs."""
        self.rows = [
            _Row(r, self.character.active)
            for r in preroll(self.character, self.routine)
        ]
        self.redraw()

    def clear(self) -> None:
        for row in self.rows:
            row.result = None
        self.redraw()

    def _toggled(self, active: frozenset[str], toggle: str) -> frozenset[str]:
        return replace(self.character, active=active).buff(toggle).active

    def toggle_row(self, i: int, name: str) -> None:
        row = self.rows[i]
        sign = "-" if name in row.active else "+"
        row.active = self._toggled(row.active, sign + name)
        self.redraw()

    def toggle_all(self, name: str) -> None:
        """Switch a buff on for the character and every attack, or off if all have it."""
        sign = "-" if all(name in r.active for r in self.rows) else "+"
        self.character = self.character.buff(sign + name)
        for row in self.rows:
            row.active = self._toggled(row.active, sign + name)
        self.redraw()

    def set_result(self, i: int, result: str) -> None:
        row = self.rows[i]
        row.result = None if row.result == result else result
        self.redraw()

    def toggle_omit(self, label: str) -> None:
        self.omitted ^= {label}
        self.redraw()

    def _key(self, event: tk.Event) -> None:
        control = event.state & 0x4
        if control or isinstance(event.widget, (tk.Entry, ttk.Entry)):
            return
        if event.char == "r":
            self.roll()
        elif event.keysym == "Escape":
            self.clear()
        elif event.char.isdigit() and event.char != "0":
            # Cycle an attack through hit, crit, miss, and back to undecided.
            i = int(event.char) - 1
            if i < len(self.rows):
                cycle = [None, *RESULTS]
                row = self.rows[i]
                row.result = cycle[(cycle.index(row.result) + 1) % len(cycle)]
                self.redraw()

    # -- Evaluation --

    def _bonus(self) -> int:
        try:
            return self.bonus_var.get()
        except tk.TclError:
            return 0

    def outcome(self, row: _Row, omit: bool = True) -> AttackOutcome | None:
        """The attack as it stands, with omitted damage types dropped if `omit`."""
        if not enabled(row.rolled, row.active):
            return None
        o = evaluate(
            self.character,
            row.rolled,
            row.active,
            self._bonus(),
            self.adv_var.get(),
            self.dis_var.get(),
        )
        if not omit:
            return o
        return replace(
            o,
            damage=_drop(o.damage, self.omitted),
            crit_damage=_drop(o.crit_damage, self.omitted),
        )

    @property
    def attacks(self) -> AttackSequence:
        """The attacks as they stand, numbered as in the window (skipping disabled ones)."""
        outcomes, hits, crits = [], set(), set()
        for row in self.rows:
            o = self.outcome(row)
            if o is None:
                continue
            outcomes.append(o)
            if row.result == "H":
                hits.add(len(outcomes))
            elif row.result == "C":
                crits.add(len(outcomes))
        ruled = any(r.result for r in self.rows)
        return AttackSequence(
            tuple(outcomes), frozenset(hits) if ruled else None, frozenset(crits)
        )

    # -- Drawing --

    def z(self, n: float) -> float:
        """A size in pixels at the current zoom."""
        return n * self.zoom

    def _metrics(self) -> tuple[float, float, float, float]:
        """Row height, buff and damage column widths, and padding, zoomed."""
        return self.z(ROW), self.z(BUFF_W), self.z(DMG_W), self.z(PAD)

    def _target(self, box, action, hint: str = "") -> None:
        self._targets.append((box, action, hint))

    def _find(self, x: int, y: int):
        for (x0, y0, x1, y1), action, hint in reversed(self._targets):
            if x0 <= x < x1 and y0 <= y < y1:
                return action, hint
        return None, ""

    def _click(self, event: tk.Event) -> None:
        action, _ = self._find(event.x, event.y)
        if action:
            action()

    def _hover(self, event: tk.Event) -> None:
        action, hint = self._find(event.x, event.y)
        self.status.configure(text=hint)
        self.canvas.configure(cursor="hand2" if action else "")

    def redraw(self) -> None:
        c = self.canvas
        row_h, buff_w, dmg_w, pad = self._metrics()
        c.delete("all")
        self._targets = []
        outcomes = [self.outcome(r) for r in self.rows]
        buffs = sorted(self.character.buffs.values(), key=lambda b: b.condition)
        # Damage types in order of appearance, keeping omitted ones in place.
        labels: list[str] = []
        for row in self.rows:
            o = self.outcome(row, omit=False)
            if o:
                labels += [
                    t.label for t in o.crit_damage.terms if t.label not in labels
                ]

        # Fixed columns: (title, width).
        text_w = self.font.measure
        label_w = max([text_w("Attack")] + [text_w(r.rolled.label) for r in self.rows])
        left = [
            ("#", text_w("00") + pad),
            ("Attack", label_w + pad * 2),
            ("d20", text_w("20 20") + pad * 3),
            ("Bonus", text_w("+00") + pad * 2),
            ("Hit", text_w("Hit00") + pad),
            ("Conf", text_w("Conf0") + pad),
            ("Result", 3 * self.z(18) + pad * 2),
        ]
        totals = [("Dmg", text_w("0000") + pad * 2), ("Crit", text_w("0000") + pad * 2)]

        # Rotated headers need room above and to the right.
        rotated = [b.name for b in buffs] + labels
        longest = max([text_w(s) for s in rotated] + [0])
        header_h = int(longest * sin(radians(ANGLE)) + row_h + self.z(8))
        x = pad
        xs = {}
        for title, w in left:
            xs[title] = (x, x + w)
            x += w
        buff_x0 = x + pad
        n_buffs = sum(not b.condition for b in buffs)
        buff_xs = [
            buff_x0 + j * buff_w + (pad if j >= n_buffs else 0)
            for j in range(len(buffs))
        ]
        x = buff_x0 + buff_w * len(buffs) + (pad if n_buffs < len(buffs) else 0)
        dmg_x0 = x + pad
        x = dmg_x0 + dmg_w * len(labels)
        for title, w in totals:
            xs[title] = (x + pad, x + pad + w)
            x += w + pad
        width = max(x, dmg_x0 + int(longest * cos(radians(ANGLE)))) + pad * 2
        top = header_h
        height = top + row_h * (len(self.rows) + 2) + pad

        # Row stripes and grid.
        for i in range(len(self.rows)):
            y = top + i * row_h
            if i % 2:
                c.create_rectangle(
                    0, y, width, y + row_h, fill=COLORS["stripe"], width=0
                )
        c.create_line(pad, top, width - pad, top, fill=COLORS["grid"])
        foot = top + row_h * len(self.rows)
        c.create_line(pad, foot, width - pad, foot, fill=COLORS["text"])
        for gx in (buff_x0 - pad / 2, dmg_x0 - pad / 2, xs["Dmg"][0] - pad / 2):
            c.create_line(gx, top - row_h, gx, foot + row_h, fill=COLORS["grid"])

        # Fixed column titles.
        for title, (x0, x1) in xs.items():
            anchor, tx = (
                ("w", x0 + 2) if title == "Attack" else ("center", (x0 + x1) / 2)
            )
            c.create_text(
                tx,
                top - row_h / 2,
                text=title,
                font=self.bold,
                anchor=anchor,
                fill=COLORS["text"],
            )

        # Buff headers: click to switch for every attack.
        for b, x0 in zip(buffs, buff_xs):
            cx = x0 + buff_w / 2
            n = sum(b.name in r.active for r in self.rows)
            color = COLORS["condition" if b.condition else "buff"]
            c.create_text(
                cx - 1,
                top - row_h - self.z(2),
                text=b.name,
                angle=ANGLE,
                anchor="w",
                font=self.font,
                fill=COLORS["text"] if n else COLORS["dim"],
            )
            self._box(cx, top - row_h / 2, color, n, len(self.rows))
            kind = "condition" if b.condition else "buff"
            group = f" [group: {b.group}]" if b.group else ""
            self._target(
                (x0, 0, x0 + buff_w, top),
                lambda name=b.name: self.toggle_all(name),
                f"{b.name} ({kind}){group}: click to switch for every attack",
            )

        # Damage-type headers: click to omit (e.g. for an immune target).
        for j, label in enumerate(labels):
            x0 = dmg_x0 + j * dmg_w
            cx = x0 + dmg_w / 2
            out = label in self.omitted
            c.create_text(
                cx - 1,
                top - row_h - self.z(2),
                text=label,
                angle=ANGLE,
                anchor="w",
                font=self.struck if out else self.font,
                fill=COLORS["dim"] if out else COLORS["text"],
            )
            if out:
                s, cy = self.z(4), top - row_h / 2
                for dy in (-s, s):
                    c.create_line(
                        cx - s,
                        cy - dy,
                        cx + s,
                        cy + dy,
                        width=self.z(2),
                        fill=COLORS["condition"],
                    )
            self._target(
                (x0, 0, x0 + dmg_w, top),
                lambda label=label: self.toggle_omit(label),
                f"{label}: click to {'include' if out else 'omit'} this damage",
            )

        # Attack rows.
        for i, (row, o) in enumerate(zip(self.rows, outcomes)):
            y = top + i * row_h + row_h / 2
            self._draw_row(i, row, o, y, xs, buffs, buff_xs, labels, dmg_x0)

        # Footer: damage of every hit, by type.
        seq = self.attacks
        landed = _by_label(seq.damage)
        y = foot + row_h / 2 + 2
        ruled = any(r.result for r in self.rows)
        n_hits = len(seq._landed())
        summary = f"{n_hits} hit{'s' * (n_hits != 1)}" if ruled else "no hits called"
        c.create_text(xs["Attack"][0] + 2, y, text="Total", font=self.bold, anchor="w")
        c.create_text(
            xs["Hit"][0],
            y,
            text=summary,
            font=self.font,
            anchor="w",
            fill=COLORS["dim"],
        )
        for j, label in enumerate(labels):
            if label in landed:
                c.create_text(
                    dmg_x0 + j * dmg_w + dmg_w - self.z(3),
                    y,
                    anchor="e",
                    text=landed[label],
                    font=self.bold,
                )
        x0, x1 = xs["Dmg"][0], xs["Crit"][1]
        c.create_text(
            (x0 + x1) / 2,
            y + 1,
            text=seq.damage.total if ruled else "—",
            font=self.big,
            fill=COLORS["text"],
        )

        c.configure(width=width, height=height)
        self.window.minsize(width, 0)

    def _box(self, cx: float, cy: float, color: str, on: int, of: int) -> None:
        """A checkbox: filled when on for every attack, half-filled when for some."""
        s = self.z(5)
        c = self.canvas
        c.create_rectangle(cx - s, cy - s, cx + s, cy + s, outline=color)
        if on == of:
            c.create_rectangle(
                cx - s, cy - s, cx + s, cy + s, fill=color, outline=color
            )
        elif on:
            c.create_rectangle(cx - s, cy, cx + s, cy + s, fill=color, outline=color)

    def _draw_row(self, i, row, o, y, xs, buffs, buff_xs, labels, dmg_x0) -> None:
        c = self.canvas
        row_h, buff_w, dmg_w, pad = self._metrics()
        z = self.z
        text = COLORS["text"] if o else COLORS["dim"]
        mid = lambda col: sum(xs[col]) / 2
        c.create_text(mid("#"), y, text=i + 1, font=self.font, fill=COLORS["dim"])
        c.create_text(
            xs["Attack"][0] + 2,
            y,
            text=row.rolled.label,
            anchor="w",
            font=self.font if o else self.struck,
            fill=text,
        )

        if o:
            # The d20: one roll, or the kept roll with the other beside it.
            x0, x1 = xs["d20"]
            nat = "nat20" if o.check.auto_hit else "nat1" if o.check.auto_miss else ""
            if nat or o.threatened:
                c.create_rectangle(
                    x0 + 2,
                    y - row_h / 2 + 2,
                    x1 - 2,
                    y + row_h / 2 - 2,
                    fill=COLORS[nat or "threat"],
                    width=0,
                )
            if o.mode:
                # The kept roll, then the other one dimmed.
                other = o.d20_rolls[1] if o.d20_rolls[0] == o.d20 else o.d20_rolls[0]
                c.create_text(mid("d20") + 1, y, text=o.d20, font=self.font, anchor="e")
                c.create_text(
                    mid("d20") + 3,
                    y,
                    text=other,
                    font=self.struck,
                    anchor="w",
                    fill=COLORS["dim"],
                )
                mode = "advantage" if o.mode == "adv" else "disadvantage"
                hint = f"#{i + 1}: {mode}, rolled {o.d20} and {other}, kept {o.d20}"
            else:
                c.create_text(mid("d20"), y, text=o.d20, font=self.font)
                hint = f"#{i + 1}: rolled {o.d20}"
            if o.threatened:
                hint += f", a threat ({o.crit_note} on a crit)"
            self._target((x0, y - row_h / 2, x1, y + row_h / 2), None, hint)
            c.create_text(
                mid("Bonus"),
                y,
                text=f"{o.bonus:+d}",
                font=self.font,
                fill=COLORS["dim"],
            )
            c.create_text(mid("Hit"), y, text=o.to_hit, font=self.bold)
            if o.confirm_total is not None:
                c.create_text(
                    mid("Conf"),
                    y,
                    text=o.confirm_total,
                    font=self.bold,
                    fill=COLORS["crit"],
                )
            elif o.threatened:
                c.create_text(
                    mid("Conf"), y, text="crit", font=self.font, fill=COLORS["crit"]
                )

            # Hit, crit, or miss.
            x = xs["Result"][0] + pad
            for r in RESULTS:
                on = row.result == r
                c.create_rectangle(
                    x + z(1),
                    y - z(7),
                    x + z(16),
                    y + z(7),
                    fill=COLORS[r] if on else "",
                    outline=COLORS[r] if on else COLORS["grid"],
                )
                c.create_text(
                    x + z(8.5),
                    y,
                    text=r,
                    font=self.bold if on else self.font,
                    fill="white" if on else COLORS["dim"],
                )
                name = {"H": "hit", "C": "crit", "M": "miss"}[r]
                self._target(
                    (x, y - row_h / 2, x + z(18), y + row_h / 2),
                    lambda r=r: self.set_result(i, r),
                    f"#{i + 1}: {name} (keys: {i + 1} cycles)",
                )
                x += z(18)
        elif row.rolled.entry.buff:
            c.create_text(
                xs["d20"][0] + 2,
                y,
                anchor="w",
                font=self.font,
                text=f"needs {row.rolled.entry.buff}",
                fill=COLORS["dim"],
            )

        # Buff cells: click to switch for this attack only.
        weapon = row.rolled.weapon.name
        for b, x0 in zip(buffs, buff_xs):
            cx = x0 + buff_w / 2
            color = COLORS["condition" if b.condition else "buff"]
            on = b.name in row.active
            s = z(5)
            c.create_rectangle(
                cx - s,
                y - s,
                cx + s,
                y + s,
                fill=color if on else "",
                outline=color if on else COLORS["grid"],
            )
            state = "on" if on else "off"
            self._target(
                (x0, y - row_h / 2, x0 + buff_w, y + row_h / 2),
                lambda name=b.name: self.toggle_row(i, name),
                f"#{i + 1} {b.name} ({state}): {_describe(b, weapon)}",
            )

        if not o:
            return

        # Damage cells, and the totals for a hit and for a crit.
        crit = row.result == "C"
        shown = _by_label(o.crit_damage if crit else o.damage)
        missed = row.result == "M"
        color = COLORS["dim"] if missed else COLORS["crit"] if crit else COLORS["text"]
        for j, label in enumerate(labels):
            if label in shown:
                c.create_text(
                    dmg_x0 + j * dmg_w + dmg_w - self.z(3),
                    y,
                    anchor="e",
                    text=shown[label],
                    font=self.font,
                    fill=color,
                )
        normal_color = COLORS["dim"] if missed or crit else COLORS["text"]
        c.create_text(
            xs["Dmg"][1] - pad,
            y,
            anchor="e",
            text=o.damage.total,
            font=self.bold if row.result == "H" else self.font,
            fill=normal_color,
        )
        if o.threatened or crit:
            c.create_text(
                xs["Crit"][1] - pad,
                y,
                anchor="e",
                text=o.crit_damage.total,
                font=self.bold if crit else self.font,
                fill=COLORS["dim"] if missed else COLORS["crit"],
            )


class GUI:
    """A handle on an open window, to read its state back in the REPL."""

    def __init__(self, table: AttackTable):
        self._table = table

    @property
    def character(self) -> Character:
        """The character, with buffs as last switched for every attack."""
        return self._table.character

    @property
    def attacks(self) -> AttackSequence:
        """The attacks as shown, with hits and crits as called."""
        return self._table.attacks

    def roll(self) -> "GUI":
        self._table.roll()
        return self

    def __repr__(self) -> str:
        return f"<full-attack window: {self.character.name}, {self._table.routine}>"


_root: tk.Tk | None = None


def _tk_root() -> tk.Tk:
    """A hidden root window, shared by every window this process opens."""
    global _root
    try:
        if _root is not None and _root.winfo_exists():
            return _root
    except tk.TclError:
        pass
    _root = tk.Tk()
    _root.withdraw()
    return _root


def gui(
    character: Character | str,
    routine: str | None = None,
    block: bool | None = None,
    zoom: float = 1.0,
) -> GUI:
    """Open a window for a character (or a character name to load).

    `zoom` scales the whole window, e.g. 1.25 for 125%.

    In the REPL the window runs alongside the prompt; otherwise, or with
    `block=True`, this waits until the window is closed.
    """
    if isinstance(character, str):
        character = load(character)
    table = AttackTable(_tk_root(), character, routine, zoom)
    if block is None:
        block = not (sys.flags.interactive or hasattr(sys, "ps1"))
    if block:
        table.window.wait_window()
    return GUI(table)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("Usage: python -m fullattack.window CHARACTER [ROUTINE]", file=sys.stderr)
        return 2
    gui(args[0], args[1] if len(args) > 1 else None, block=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
