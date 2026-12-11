"""HashGuard's desktop palette, transitions, and interactive controls."""

from itertools import count
import math
import time
import tkinter as tk
from tkinter import font as tkfont, ttk


BG = "#0c111a"
PANEL = "#141c29"
LAYER = "#1b2636"
EDGE = "#304056"
TEXT = "#eff4ff"
SOFT = "#b1bed0"
MUTED = "#90a1b8"
MINT = "#67e5c0"
VIOLET = "#b6a8ff"
STATUS = {
    "all": MINT, "added": "#85e2ac", "modified": "#ffca81",
    "deleted": "#ff9eab", "unchanged": "#a0bde7", "unverified": "#c9a5fa",
}
_button_ids = count()


def mix(first, second, amount):
    """Interpolate two #rrggbb colours."""
    channels = []
    for index in (1, 3, 5):
        a = int(first[index:index + 2], 16)
        b = int(second[index:index + 2], 16)
        channels.append(round(a + (b - a) * amount))
    return "#{:02x}{:02x}{:02x}".format(*channels)


def rounded(canvas, x, y, right, bottom, radius, **options):
    r = max(0, min(radius, (right - x) / 2, (bottom - y) / 2))
    points = (x+r, y, right-r, y, right, y, right, y+r, right, bottom-r,
              right, bottom, right-r, bottom, x+r, bottom, x, bottom,
              x, bottom-r, x, y+r, x, y, x+r, y)
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **options)


def shield(canvas, x, y, scale=1.0, color=MINT):
    """Draw the split shield used by the header and the scan indicator."""
    def points(coords):
        return [(x if i % 2 == 0 else y) + value * scale for i, value in enumerate(coords)]
    canvas.create_polygon(points((-12,-11, 0,-15, 12,-11, 11,3, 7,10, 0,15, -7,10, -11,3)),
                          fill=mix(BG, color, .16), outline=color, width=max(1, round(1.6*scale)))
    for line in ((-4,-5,-4,5), (4,-5,4,5), (-4,0,4,0)):
        canvas.create_line(points(line), fill=color, width=max(1, round(2*scale)), capstyle="round")


class Motion:
    """One Tk timer runs active transitions. Switching motion off finishes them immediately."""

    def __init__(self, root):
        self.root = root
        self.enabled = True
        self.jobs = {}
        self.timer = None
        root.bind("<Destroy>", self._destroyed, add="+")

    def animate(self, owner, name, draw, seconds=.16, repeat=False):
        key = (owner, name)
        self.jobs.pop(key, None)
        if not self.enabled and not repeat:
            draw(1.0)
            return
        self.jobs[key] = (time.monotonic(), seconds, draw, repeat)
        draw(0.0 if self.enabled else .25)
        self._schedule()

    def stop(self, owner, name):
        self.jobs.pop((owner, name), None)
        if not self.jobs:
            self._cancel_timer()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self._cancel_timer()
        now = time.monotonic()
        for key, (_, seconds, draw, repeat) in tuple(self.jobs.items()):
            if not key[0].winfo_exists():
                self.jobs.pop(key, None)
            elif repeat:
                self.jobs[key] = (now, seconds, draw, True)
                draw(0.0 if self.enabled else .25)
            else:
                self.jobs.pop(key, None)
                draw(1.0)
        self._schedule()

    def _schedule(self):
        if self.enabled and self.jobs and self.timer is None:
            self.timer = self.root.after(16, self._frame)

    def _frame(self):
        self.timer = None
        now = time.monotonic()
        for key, (start, seconds, draw, repeat) in tuple(self.jobs.items()):
            if not key[0].winfo_exists():
                self.jobs.pop(key, None)
                continue
            t = (now - start) / seconds
            if repeat:
                draw(t % 1.0)
            else:
                progress = min(1.0, t)
                if progress == 1.0:
                    self.jobs.pop(key, None)
                draw(1 - (1 - progress) ** 3)
        self._schedule()

    def _cancel_timer(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def _destroyed(self, event):
        if event.widget is self.root:
            self._cancel_timer()
            self.jobs.clear()


class Theme:
    def __init__(self, root):
        self.motion = Motion(root)
        self.style = style = ttk.Style(root)
        style.theme_use("clam")
        installed = set(tkfont.families(root))
        self.family = "Inter" if "Inter" in installed else tkfont.nametofont("TkDefaultFont").actual("family")
        self.mono = next((f for f in ("IBM Plex Mono", "Consolas") if f in installed),
                         tkfont.nametofont("TkFixedFont").actual("family"))
        style.configure(".", background=BG, foreground=TEXT, font=(self.family, 10))
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Panel.TLabel", background=PANEL)
        style.configure("Title.TLabel", font=(self.family, 20, "bold"))
        style.configure("PanelTitle.TLabel", background=PANEL, font=(self.family, 15, "bold"))
        style.configure("Muted.TLabel", foreground=MUTED, font=(self.family, 9))
        style.configure("Note.TLabel", background=PANEL, foreground=SOFT, font=(self.family, 9))
        style.configure("TSeparator", background=EDGE)
        style.configure("TEntry", fieldbackground=BG, foreground=TEXT, insertcolor=MINT,
                        bordercolor=EDGE, lightcolor=BG, darkcolor=BG, padding=(7, 4))
        style.map("TEntry", fieldbackground=[("readonly", BG), ("disabled", PANEL)],
                  foreground=[("disabled", MUTED)], bordercolor=[("focus", MINT)])
        style.configure("Interval.TSpinbox", fieldbackground=BG, foreground=TEXT, background=LAYER,
                        arrowcolor=SOFT, bordercolor=EDGE, lightcolor=LAYER, darkcolor=LAYER,
                        insertcolor=MINT, padding=(4, 2))
        style.map("Interval.TSpinbox", fieldbackground=[("disabled", PANEL)],
                  foreground=[("disabled", MUTED)], bordercolor=[("focus", MINT)])
        style.configure("Hidden.TNotebook", borderwidth=0, tabmargins=0, background=BG,
                        bordercolor=BG, lightcolor=BG, darkcolor=BG)
        style.layout("Hidden.TNotebook", [("Notebook.client", {"sticky": "nswe"})])
        style.layout("Hidden.TNotebook.Tab", [])
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        bordercolor=EDGE, lightcolor=PANEL, darkcolor=PANEL,
                        borderwidth=0, relief="flat", font=(self.family, 10),
                        rowheight=tkfont.nametofont("TkDefaultFont").metrics("linespace") + 13)
        style.map("Treeview", background=[("selected", "#2b4353")], foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", font=(self.family, 9, "bold"), foreground=SOFT,
                        background=LAYER, lightcolor=LAYER, darkcolor=LAYER, borderwidth=0,
                        bordercolor=LAYER, relief="flat", padding=(9, 5))
        style.map("Treeview.Heading", background=[("active", LAYER)])
        style.configure("Vertical.TScrollbar", background=EDGE, troughcolor=PANEL,
                        bordercolor=PANEL, lightcolor=EDGE, darkcolor=EDGE,
                        arrowcolor=SOFT, arrowsize=11)
        style.map("Vertical.TScrollbar", background=[("active", "#4d617a")])
        root.option_add("*Text.selectBackground", "#405b76")
        root.option_add("*Text.selectForeground", "#ffffff")


def theme_for(widget):
    root = widget
    while root.master is not None:
        root = root.master
    if not hasattr(root, "_hashguard_theme"):
        root._hashguard_theme = Theme(root)
    return root._hashguard_theme


class HoverButton(ttk.Button):
    """A native keyboard-operable button with a short per-button hover transition."""

    def __init__(self, parent, text, command, kind="secondary", **options):
        self.theme = theme_for(parent)
        self.normal, self.over, self.ink = {
            "primary": (MINT, "#a3f8da", "#0b2a23"),
            "secondary": ("#223045", "#344761", TEXT),
            "quiet": (PANEL, "#26354b", SOFT),
        }[kind]
        self.level = 0.0
        self.stylename = f"HG{next(_button_ids)}.TButton"
        style = self.theme.style
        style.configure(self.stylename, foreground=self.ink, font=(self.theme.family, 9, "bold"),
                        borderwidth=1, relief="flat", focuscolor=VIOLET, padding=(10, 5))
        style.map(self.stylename, background=[("disabled", "#192230"), ("pressed", self.over)],
                  foreground=[("disabled", "#718199")], bordercolor=[("focus", VIOLET), ("disabled", "#273345")],
                  lightcolor=[("disabled", "#192230")], darkcolor=[("disabled", "#192230")])
        super().__init__(parent, text=text, command=command, style=self.stylename, **options)
        self._paint(0.0)
        self.bind("<Enter>", lambda _e: self._hover(1.0), add="+")
        self.bind("<Leave>", lambda _e: self._hover(0.0), add="+")
        self.configure(cursor="hand2")

    def _paint(self, level):
        self.level = level
        color = mix(self.normal, self.over, level)
        self.theme.style.configure(self.stylename, background=color, lightcolor=color,
                                   darkcolor=color, bordercolor=mix(self.normal, self.ink, .18 + level*.22))

    def _hover(self, target):
        if self.instate(["disabled"]):
            return
        start = self.level
        self.theme.motion.animate(self, "hover", lambda t: self._paint(start + (target-start)*t))

    def state(self, statespec=None):
        changes = super().state(statespec)
        if statespec is not None:
            disabled = self.instate(["disabled"])
            self.configure(cursor="" if disabled else "hand2")
            if disabled:
                self.theme.motion.stop(self, "hover")
                self._paint(0.0)
        return changes


class StatusTile(tk.Canvas):
    """An actionable count with an animated share of the complete result set."""

    def __init__(self, parent, key, label, action):
        super().__init__(parent, width=56, height=78, bg=BG, highlightthickness=0, bd=0, takefocus=0)
        self.theme = theme_for(parent)
        self.key, self.label, self.action = key, label, action
        self.color = STATUS[key]
        self.count = None
        self.selected = False
        self.focused = False
        self.level = self.share = 0.0
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Enter>", lambda _e: self.hover(1.0))
        self.bind("<Leave>", lambda _e: self.hover(0.0))
        self.bind("<FocusIn>", lambda _e: self.mark_focus(True))
        self.bind("<FocusOut>", lambda _e: self.mark_focus(False))
        self.bind("<Button-1>", lambda _e: self.invoke())
        self.bind("<space>", self._key)
        self.bind("<Return>", self._key)

    def _key(self, _event):
        self.invoke()
        return "break"

    def mark_focus(self, focused):
        self.focused = focused
        self.draw()

    def invoke(self):
        if self.count is not None:
            self.focus_set()
            self.action(self.key)

    def hover(self, target):
        if self.count is not None:
            start = self.level
            def paint(t):
                self.level = start + (target-start)*t
                self.draw()
            self.theme.motion.animate(self, "hover", paint)

    def populate(self, count, total):
        self.count = count
        self.configure(takefocus=int(count is not None), cursor="hand2" if count is not None else "")
        if count is None:
            self.theme.motion.stop(self, "share")
            self.theme.motion.stop(self, "hover")
            self.share = self.level = 0.0
            self.draw()
            return
        start = self.share
        target = count / total if total else 0
        def fill(t):
            self.share = start + (target - start)*t
            self.draw()
        if start == target:
            self.theme.motion.stop(self, "share")
            fill(1.0)
        else:
            self.theme.motion.animate(self, "share", fill, .36)

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 12:
            return
        ink = self.color if self.count is not None else MUTED
        y = 4 - 3*self.level
        edge = mix(EDGE, ink, .78 if self.selected else .05 + self.level*.60)
        if self.focused:
            edge = VIOLET
        face = mix(PANEL, ink, (.13 if self.selected else .025) + self.level*.08)
        rounded(self, 1, y, w-2, h-3, 9, fill=face, outline=edge, width=2 if self.selected else 1)
        pad = 9
        value = "—" if self.count is None else f"{self.count:,}"
        size = max(9, min(19, int((w - 2*pad) / max(1, len(value)) * .95)))
        self.create_text(pad, y+10, anchor="nw", text=value, fill=TEXT, font=(self.theme.family, size, "bold"))
        self.create_text(pad, h-29, anchor="w", text=self.label, fill=ink, font=(self.theme.family, 9))
        self.create_line(pad, h-13, w-pad, h-13, fill=mix(face, ink, .2), width=2)
        if self.share > 0:
            self.create_line(pad, h-13, pad+(w-2*pad)*self.share, h-13, fill=ink, width=2)


class ScanSignal(tk.Canvas):
    """A static empty state becomes an indeterminate sweep only during a real job."""

    def __init__(self, parent):
        super().__init__(parent, bg=PANEL, bd=0, highlightthickness=0, takefocus=0)
        self.theme = theme_for(parent)
        self.mode, self.message, self.phase = "empty", "", .25
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Map>", lambda _e: self._run())
        self.bind("<Unmap>", lambda _e: self.theme.motion.stop(self, "sweep"))

    def show(self, mode, message):
        self.mode, self.message = mode, message
        self.place(x=1, y=32, relwidth=1, width=-14, relheight=1, height=-33)
        self._run()

    def hide(self):
        self.mode = "hidden"
        self.theme.motion.stop(self, "sweep")
        self.place_forget()

    def _run(self):
        self.theme.motion.stop(self, "sweep")
        if self.mode == "busy" and self.winfo_ismapped():
            self.theme.motion.animate(self, "sweep", self.draw, 1.7, repeat=True)
        else:
            self.draw(.25)

    def draw(self, phase=None):
        if phase is not None:
            self.phase = phase
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 14:
            return
        x, y = w/2, (h-24)/2
        r = min(38, (h-39)/2)
        busy = self.mode == "busy"
        color = VIOLET if busy else MINT
        if r >= 12:
            for radius in (r, r*.76):
                self.create_oval(x-radius, y-radius, x+radius, y+radius, outline=EDGE, width=1)
            for degrees in range(0, 360, 30):
                a = math.radians(degrees)
                self.create_line(x+(r-3)*math.cos(a), y+(r-3)*math.sin(a),
                                 x+r*math.cos(a), y+r*math.sin(a), fill=MUTED)
            self.create_arc(x-r, y-r, x+r, y+r, style="arc", start=90-self.phase*360,
                            extent=65, outline=color, width=3)
            shield(self, x, y, min(1.1,r/24), color)
        self.create_text(x, min(h-9, y+max(r,0)+14), text=self.message, fill=SOFT,
                         font=(self.theme.family, 10), width=max(40,w-24), justify="center")


class ActivityStrip(tk.Canvas):
    """Indeterminate progress that also has a static reduced-motion state."""

    def __init__(self, parent):
        super().__init__(parent, height=4, width=80, background=EDGE, bd=0, highlightthickness=0)
        self.motion = theme_for(parent).motion
        self.running = False
        self.bind("<Map>", lambda _e: self._animate())
        self.bind("<Unmap>", lambda _e: self.motion.stop(self, "activity"))

    def _paint(self, t):
        w = self.winfo_width()
        span = max(12, w*.23)
        left = (w-span)*(1 - math.cos(2*math.pi*t))/2
        self.delete("all")
        self.create_rectangle(left, 0, left+span, 4, fill=VIOLET, outline="")

    def _animate(self):
        if self.running and self.winfo_ismapped():
            self.motion.animate(self, "activity", self._paint, 1.35, repeat=True)

    def start(self):
        self.running = True
        self._paint(.25)
        self._animate()

    def stop(self):
        self.running = False
        self.motion.stop(self, "activity")
        self.delete("all")
