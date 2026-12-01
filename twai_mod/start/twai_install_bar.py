"""twai_install_bar.py - INST3: console progress bar for the installer, standard library only.

One line per step: `[#######.............] 35%  Step 4 of 9: Building unit data / Einheitendaten werden gebaut`.
On a console it is redrawn in place with \r (spinner and elapsed seconds while a long step runs); in a pipe, a file or
with TWAI_NO_BAR=1 / --no-bar it prints plain lines, one per step. No ANSI codes. Switch INST3_ON.
"""
import os
import shutil
import sys
import threading
import time

INST3_ON = True
WIDTH = 20
# (key, weight, English, German); the weights follow the typical time and sum to 100 (pip and the unit build are long)
STEPS = [
    ("python", 2, "Checking Python and the requirement list", "Python und Anforderungsliste werden geprueft"),
    ("pip", 20, "Installing Python packages", "Python-Pakete werden installiert"),
    ("game", 2, "Looking for the Rome 2 folder", "Rome-2-Ordner wird gesucht"),
    ("pack", 3, "Copying the TWAI pack", "TWAI-Pack wird kopiert"),
    ("maps", 25, "Pulling map data and wall models from your game", "Kartendaten und Mauermodelle werden aus deinem Spiel gelesen"),
    ("units", 30, "Building unit data from your game and mods", "Einheitendaten werden gebaut"),
    ("claude", 8, "Claude Code (optional)", "Claude Code (optional)"),
    ("icons", 5, "Logo and desktop icon (optional)", "Logo und Desktop-Symbol (optional)"),
    ("checks", 5, "Final check", "Abschlusspruefung"),
]
SPIN = "|/-\\"


def total_weight(steps=STEPS):
    return sum(s[1] for s in steps)


def bar_text(pct, width=WIDTH):
    pct = max(0, min(100, int(pct)))
    n = pct * width // 100
    return "[" + "#" * n + "." * (width - n) + "] %d%%" % pct


def lang(env=None, ui=None):
    """'de' or 'en' for the bar text: env TWAI_LANG=de|en first, then the Windows UI language (German = primary 0x07)."""
    env = os.environ if env is None else env
    v = str(env.get("TWAI_LANG", "")).strip().lower()[:2]
    if v in ("de", "en"):
        return v
    try:
        if ui is None:
            import ctypes
            ui = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "de" if (int(ui) & 0x3FF) == 0x07 else "en"
    except Exception:   # noqa: BLE001 (no Windows, no ctypes: English)
        return "en"


def line_text(pct, idx, count, text, extra="", cols=None, lg="en"):
    """One bar line. With cols the line is cut to cols characters: the bar and the percent stay, the text is shortened."""
    head = "%s  %s %d %s %d: " % (bar_text(pct), "Schritt" if lg == "de" else "Step", idx, "von" if lg == "de" else "of", count)
    t = head + text + (("  " + extra) if extra else "")
    if cols is not None and len(t) > cols:
        room = cols - len(head) - (len(extra) + 2 if extra else 0)
        t = (head + text[:max(0, room)] + (("  " + extra) if extra and room >= 0 else ""))[:cols]
    return t


def bar_enabled(env=None, argv=()):
    """False with TWAI_NO_BAR set (not 0 or empty) or the flag --no-bar."""
    env = os.environ if env is None else env
    v = str(env.get("TWAI_NO_BAR", "")).strip().lower()
    return INST3_ON and "--no-bar" not in argv and v in ("", "0", "no", "false")


class Progress:
    def __init__(self, steps=STEPS, out=None, live=None, enabled=True, spin_delay=0.5, cols=None, lg=None, log=None):
        self.steps = list(steps)
        self.out = out or sys.stdout
        if live is None:
            try:
                live = bool(self.out.isatty())
            except Exception:   # noqa: BLE001
                live = False
        self.live = live and enabled
        self.enabled = enabled
        self.spin_delay = spin_delay
        self._cols = cols
        self.lg = lg or lang()
        self.log = log        # path of the install log: info messages go there while the bar is live
        self.idx = 0              # 1-based number of the running step, 0 = none yet
        self.done_w = 0
        self.open = False         # a bar line without newline is on the screen
        self.animate = False
        self._stop = None
        self._thread = None
        self._t0 = 0.0
        self._lock = threading.RLock()
        self._tick = 0

    # percent of the finished steps
    def percent(self):
        tw = total_weight(self.steps) or 1
        return self.done_w * 100 // tw

    def _write(self, s):
        try:
            self.out.write(s)
            self.out.flush()
        except Exception:   # noqa: BLE001 (a console that cannot take the text never stops the installer)
            pass

    def cols(self):
        """Usable width: window width minus 1, so a line never wraps (a wrapped line cannot be redrawn in place)."""
        if self._cols:
            return self._cols
        try:
            return max(20, shutil.get_terminal_size(fallback=(80, 24)).columns - 1)
        except Exception:   # noqa: BLE001
            return 79

    def _text(self):
        step = self.steps[self.idx - 1]
        extra = ""
        if self.animate and self.live:
            extra = "%s %ds" % (SPIN[self._tick % len(SPIN)], int(time.time() - self._t0))
        return line_text(self.percent(), self.idx, len(self.steps), step[3] if self.lg == "de" else step[2], extra,
                         self.cols(), self.lg)

    def _draw(self):
        if not self.live or not self.idx or self.idx > len(self.steps):
            return
        c = self.cols()
        self._write("\r" + self._text()[:c].ljust(c))
        self.open = True

    def _spin(self):
        while not self._stop.wait(self.spin_delay):
            with self._lock:
                self._tick += 1
                self._draw()

    def _stop_spin(self):
        if self._stop is not None:
            self._stop.set()
            if self._thread is not None:
                self._thread.join(timeout=2)
        self._stop = self._thread = None

    def finish_line(self):
        """Ends the bar line with a newline, so other text or a question starts on a clean line."""
        with self._lock:
            if self.open:
                self._write("\n")
                self.open = False

    def start(self, idx, animate=False):
        """Step idx (1-based) begins. animate: spinner and seconds on the line while it runs (console only)."""
        if not self.enabled:
            return
        with self._lock:
            self._stop_spin()
            self.idx = idx
            self.animate = animate
            self._t0 = time.time()
            self._tick = 0
            if self.live:
                self._draw()
                if animate:
                    self._stop = threading.Event()
                    self._thread = threading.Thread(target=self._spin, daemon=True)
                    self._thread.start()
            else:
                self._write(self._text() + "\n")

    def finish(self, idx=None):
        """The running step is done: its weight counts."""
        if not self.enabled or not self.idx:
            return
        with self._lock:
            self._stop_spin()
            self.animate = False
            self.done_w += self.steps[self.idx - 1][1]
            if self.live:
                self._draw()   # the one line stays; no newline

    def info(self, text=""):
        """A plain info message: with the live bar it only goes to the install log (no new line); else printed."""
        if self.live:
            if self.log:
                try:
                    with open(self.log, "a", encoding="utf-8") as f:
                        f.write(str(text) + "\n")
                except Exception:   # noqa: BLE001
                    pass
            return
        self.say(text)

    def say(self, text=""):
        """Prints a message without breaking the bar: the bar line is ended, the text printed, the bar redrawn."""
        with self._lock:
            was = self.open
            self.finish_line()
            self._write(str(text) + "\n")
            if was and self.live:
                self._draw()

    def ask(self, text, reader=input):
        """A question: the bar line is finished first (never overwritten), the bar is redrawn after the answer."""
        with self._lock:
            self._stop_spin()
            self.finish_line()
        try:
            return reader(text)
        finally:
            if self.live and self.idx:
                with self._lock:
                    self._draw()
                    if self.animate:
                        self._restart_spin()

    def _restart_spin(self):
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def done(self):
        """End: 100 percent, drawn over the one line; the only newline of a run without questions."""
        if not self.enabled:
            return
        with self._lock:
            self._stop_spin()
            c = self.cols()
            end = "%s  %s" % (bar_text(100), "Fertig" if self.lg == "de" else "Done")
            self._write(("\r" + end.ljust(c) if self.open else end) + "\n")
            self.open = False
