"""twai_watchdog.py - WDG1 (20.12.): Python side of the bridge heartbeat watchdog.

Problem (a player: the siege attacker "did nothing, kept at the starting position, 20 minutes fast forward"): units
that TWAI controls keep their last order for ever when Python stops (crash, stall, a step that raises every tick and
is logged as E901 while the main loop goes on). The orders file only changes when orders change, so the bridge could
not tell a calm phase from a dead Python.

Fix: every step that ends without an exception writes `hb=<bridge tick of the state it answered>` into
twai_orders.txt (line 2, after `seq=`), also when there are no new orders. A step without orders rewrites the file
with the SAME seq and the SAME lines of the last real write, so the bridge (which ignores an unchanged seq) never
applies an order twice and never misses one. The bridge (twai_battle4f.lua, WDG1) counts bridge ticks without a new
hb value; after 30 it gives the units back to the game AI and writes `wd=<n>` into the state. Here `Memo.resync`
sees the counter go up and forgets what was sent, so every order goes out again (a calm unit with an unchanged order
would otherwise never be taken again). Old bridges ignore both lines. Switch: WDG1_ON (False = no hb line, no
resync; the bridge then never arms its watchdog, it needs a heartbeat that changed).
"""

WDG1_ON = True   # WDG1 (owner go 20.12.): heartbeat line hb= in twai_orders.txt and the resync after a watchdog release


def hb(st):
    """The heartbeat value of this step: the bridge tick of the state it answered. None = switch off or no tick."""
    if not WDG1_ON or not st or st.get("tick") is None:
        return None
    return int(st["tick"])


class Memo:
    """What the last real orders file said (seq and lines) and how often the bridge watchdog had released the units."""

    def __init__(self):
        self.seq = None
        self.lines = []
        self.wd = None

    def reset(self):
        """New battle: the old seq and lines are never written again."""
        self.seq, self.lines, self.wd = None, [], None

    def sent(self, seq, lines):
        """Call after a real orders file was written."""
        self.seq, self.lines = seq, list(lines)

    def idle(self, X, path, seq, st):
        """A step without orders: same seq and lines, new heartbeat. True when the file was written. A failed write
        is not an error (the bridge waits 30 ticks), it must never touch the orders logic."""
        h = hb(st)
        if h is None:
            return False
        s, ls = (self.seq, self.lines) if self.seq is not None else (seq, [])
        try:
            X.write_orders(path, s, ls, hb=h)
        except OSError:
            return False
        return True

    def resync(self, ex, st, log):
        """The bridge gave the units back to the game AI (state line wd=<n> went up): forget the sent orders so that
        every order goes out again. The first value seen is only remembered (a restarted Python has no memory).
        Returns the number of forgotten orders."""
        if not WDG1_ON:
            return 0
        w = st.get("wd") if st else None
        if w is None:
            return 0
        if self.wd is None or w <= self.wd:
            self.wd = w
            return 0
        self.wd = w
        try:
            n = len(ex.last)
            ex.last.clear()
            ex.drift.clear()
            ex.sent.clear()
        except AttributeError:
            return 0
        log("WDG1: the bridge gave the units back to the game AI (release %d), %d orders go out again" % (w, n))
        return n
