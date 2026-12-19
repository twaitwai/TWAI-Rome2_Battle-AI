"""twai_overlay.py - small display in the top right corner above Rome 2 (borderless window mode required).

Reads twai_feed.json in the game folder (written by the brain or later by the Claude commander) and shows:
  Header line: source, role, battle kind
  Time in the battle and response time of the last plan
  Intent of the plan and the groups with their tasks
  Usage of the Claude subscription (5 hours, week), as soon as known
Outside a battle it shrinks to one status line. On a new plan the border lights up briefly.
The window is always on top, semi-transparent and lets mouse clicks through.

Start:  pythonw twai_overlay.py --dir "C:\\...\\Total War Rome II"
Options: --width 340  --right 16  --top 90  --alpha 0.62  --scale 1.0
Test without the game: python twai_overlay.py --demo
"""

import argparse
import json
import os
import sys
import time
import tkinter as tk

BG = "#1b1a17"
FG = "#ece6d4"
DIM = "#a59f8c"
GOLD = "#d4a93c"
BAR_BG = "#3a382f"
STALE_S = 20.0      # feed older than this: no battle
FLASH_S = 4.0       # the border lights up this long after a new plan
CALM_AFTER_S = 12.0  # after that the display becomes a little more transparent

DEMO = {
    "phase": "battle", "source": "claude-sonnet-5-5", "role": "Defense", "kind": "Field battle",
    "battle_time": 37, "latency": 5.4,
    "intent": "The Germans advance on a broad front. The line holds at the hill, the cavalry waits hidden "
              "on the left and hits their flank as soon as the lines are fighting.",
    "groups": [{"name": "Infantry line", "task": "hold"}, {"name": "Slingers", "task": "skirmish"},
               {"name": "Cavalry left", "task": "ambush"}, {"name": "General", "task": "move"}],
    "usage": {"session_pct": 13, "session_reset": "18:20", "week_pct": 74, "week_reset": "Sat 05:00"},
}


def make_click_through(root):
    """Windows: the window lets mouse clicks through and does not appear in the taskbar."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        GWL_EXSTYLE = -20
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000  # LAYERED, TRANSPARENT, TOOLWINDOW, NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception as e:  # the display still runs, just not click-through
        log("click-through not possible: %s" % e)


def keep_on_top(root):
    if sys.platform != "win32":
        root.attributes("-topmost", True)
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        # HWND_TOPMOST, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception as e:
        log("keep_on_top: %s" % e)


LOG_PATH = None


def log(msg):
    """pythonw shows no errors, so everything goes to twai_overlay_log.txt in the game folder."""
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line)
    if LOG_PATH:
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass


def dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


# GU1b: battle kind and side (feed key "giveup" from twai_giveup.profile), English for the display (owner 12.11.)
KIND_DE = {"field": "Field", "settlement": "Settlement", "city": "City", "naval": "Naval"}
SIDE_DE = {"attack": "Attacker", "defend": "Defender"}
AFTER_DE = {"withdraw": "withdraw", "hold": "hold"}


def battle_text(d):
    """'Settlement · Defender', with '?' after each word when the profile is unknown; '' for old feeds."""
    g = d.get("giveup") if isinstance(d, dict) else None
    if not isinstance(g, dict):
        return ""
    q = "" if g.get("known", True) else "?"
    words = [KIND_DE.get(g.get("kind")), SIDE_DE.get(g.get("side"))]
    return "  ·  ".join(w + q for w in words if w)


def giveup_text(d):
    """'give up at balance 20 % / losses 50 %: hold'; '' for old feeds or when the switch GIVEUP_ON is off."""
    g = d.get("giveup") if isinstance(d, dict) else None
    if not isinstance(g, dict) or not g.get("on") or g.get("bal_max") is None or g.get("loss_min") is None:
        return ""
    return "give up at balance %d %% / losses %d %%: %s" % (round(g["bal_max"]), round(g["loss_min"]),
                                                              AFTER_DE.get(g.get("after"), g.get("after") or "?"))


def head_text(d):
    """Header line of a battle feed, e.g. 'TWAI · Tactician + Sonnet · Settlement · Defender' (upper case)."""
    parts = ["TWAI", d.get("source") or "TWAI"] + [p for p in (d.get("role"), d.get("kind"), battle_text(d)) if p]
    return "  ·  ".join(parts).upper()


class Overlay:
    def __init__(self, args):
        self.args = args
        self.path = os.path.join(args.dir, "twai_feed.json")
        self.sig = None
        self.full_sig = None
        self.look = None
        self.top_at = 0.0
        self.changed_at = 0.0
        s = args.scale
        self.f_head = ("Georgia", int(8 * s), "bold")
        self.f_small = ("Georgia", int(8 * s))
        self.f_text = ("Georgia", int(10 * s))
        self.f_grp = ("Georgia", int(9 * s), "bold")
        self.f_task = ("Georgia", int(9 * s))
        self.wrap = args.width - int(28 * s)

        r = self.root = tk.Tk()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", args.alpha)
        r.configure(bg=GOLD)  # border
        self.inner = tk.Frame(r, bg=BG, padx=int(10 * s), pady=int(7 * s))
        self.inner.pack(fill="both", expand=True, padx=(int(3 * s), 0), pady=0)

        self.head = tk.Label(self.inner, bg=BG, fg=GOLD, font=self.f_head, anchor="w", justify="left",
                             wraplength=self.wrap)   # GU1b: longer header wraps instead of being cut off
        self.head.pack(fill="x")
        self.timeline = tk.Frame(self.inner, bg=BG)
        self.t_left = tk.Label(self.timeline, bg=BG, fg=GOLD, font=self.f_small, anchor="w")
        self.t_right = tk.Label(self.timeline, bg=BG, fg=GOLD, font=self.f_small, anchor="e")
        self.t_left.pack(side="left")
        self.t_right.pack(side="right")
        self.intent = tk.Label(self.inner, bg=BG, fg=FG, font=self.f_text, anchor="w", justify="left",
                               wraplength=self.wrap)
        self.groups = tk.Frame(self.inner, bg=BG)
        self.usage = tk.Frame(self.inner, bg=BG)
        r.update_idletasks()
        make_click_through(r)
        self.render({})
        self.tick()

    # --- Data -----------------------------------------------------------------------
    def load(self):
        if self.args.demo:
            d = dict(DEMO)
            d["battle_time"] = int(time.time()) % 600
            d["updated"] = time.time()
            return d
        try:
            age = time.time() - os.path.getmtime(self.path)
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {}
        if age > STALE_S and d.get("phase") == "battle":
            d["phase"] = "waiting"
        return d

    # --- Display ---------------------------------------------------------------------
    def render(self, d):
        for w in (self.timeline, self.intent, self.groups, self.usage):
            w.pack_forget()
        battle = d.get("phase") == "battle"
        if battle:
            self.head.config(text=head_text(d))   # GU1b: includes battle kind and side
            bt = d.get("battle_time")
            self.t_left.config(text=("%d:%02d" % (bt // 60, bt % 60)) if isinstance(bt, (int, float)) else "")
            lat = d.get("latency")
            self.t_right.config(text=("%.1f s" % lat) if isinstance(lat, (int, float)) else "")
            self.timeline.pack(fill="x", pady=(4, 0))
            text = "\n".join(t for t in (d.get("intent"), giveup_text(d)) if t)   # GU1b: give-up rule below
            if text:
                self.intent.config(text=text)
                self.intent.pack(fill="x", pady=(2, 4))
            for c in self.groups.winfo_children():
                c.destroy()
            for g in (d.get("groups") or [])[:10]:
                row = tk.Frame(self.groups, bg=BG)
                tk.Label(row, text=group_label(d, g), bg=BG, fg=FG, font=self.f_grp).pack(side="left")
                tk.Label(row, text=" " + str(g.get("task", "")), bg=BG, fg=GOLD, font=self.f_task).pack(side="left")
                row.pack(fill="x")
            if d.get("groups"):
                self.groups.pack(fill="x")
        else:
            msg = d.get("status") or "waiting for battle"
            self.head.config(text=("TWAI  ·  " + msg).upper())
        self.render_usage(d.get("usage"))
        self.place()

    def render_usage(self, u):
        for c in self.usage.winfo_children():
            c.destroy()
        if not isinstance(u, dict):
            return
        rows = [("5 h", u.get("session_pct"), u.get("session_reset")),
                ("Week", u.get("week_pct"), u.get("week_reset"))]
        rows = [r for r in rows if isinstance(r[1], (int, float))]
        if not rows:
            return
        bar_w = self.args.width - int(40 * self.args.scale)
        for name, pct, reset in rows:
            line = tk.Frame(self.usage, bg=BG)
            tk.Label(line, text=name, bg=BG, fg=DIM, font=self.f_small).pack(side="left")
            tk.Label(line, text="%d %%%s" % (pct, ("  ·  until " + reset) if reset else ""), bg=BG, fg=DIM,
                     font=self.f_small).pack(side="right")
            line.pack(fill="x")
            c = tk.Canvas(self.usage, width=bar_w, height=4, bg=BAR_BG, highlightthickness=0)
            c.create_rectangle(0, 0, int(bar_w * max(0, min(100, pct)) / 100), 4, fill=GOLD, width=0)
            c.pack(anchor="w", pady=(1, 3))
        self.usage.pack(fill="x", pady=(6, 0))

    def place(self):
        r = self.root
        r.update_idletasks()
        h = self.inner.winfo_reqheight()
        x = r.winfo_screenwidth() - self.args.width - self.args.right
        r.geometry("%dx%d+%d+%d" % (self.args.width, h, x, self.args.top))

    def tick(self):
        d = self.load()
        sig = json.dumps({k: d.get(k) for k in ("phase", "intent", "groups", "status")}, sort_keys=True)
        now = time.time()
        if sig != self.sig:
            if self.sig is not None and d.get("phase") == "battle":
                self.changed_at = now
            self.sig = sig
        full = json.dumps({k: v for k, v in d.items() if k not in ("battle_time", "updated")}, sort_keys=True)
        if full != self.full_sig:  # rebuild only when something changed (no flicker)
            self.full_sig = full
            self.render(d)
        elif d.get("phase") == "battle":
            bt = d.get("battle_time")
            self.t_left.config(text=("%d:%02d" % (bt // 60, bt % 60)) if isinstance(bt, (int, float)) else "")
        flash = now - self.changed_at < FLASH_S
        calm = d.get("phase") != "battle" or now - self.changed_at > CALM_AFTER_S
        # only change what really changes: every set forces Windows to redraw
        look = (GOLD if flash else "#5a4a20", round(self.args.alpha * (0.8 if calm else 1.0), 2))
        if look != self.look:
            self.look = look
            self.root.configure(bg=look[0])
            self.root.attributes("-alpha", look[1])
        if now - self.top_at > 5.0:  # bring to the front every 5 s without taking the focus from the game
            self.top_at = now
            keep_on_top(self.root)
        self.root.after(500, self.tick)


CLAUDE_WORDS = ("claude", "sonnet", "opus", "haiku", "fable")   # a feed source with one of these: Claude was asked


def group_label(d, g):
    """The group name for the display. Fix 17.12. (owner, Attila test 20261217_220713): directive groups are named
    "Claude: <uid>" also when the local review gave them (level easy, no Claude call); without Claude in the feed source
    they show as "Review: <uid>". Display only: the group name inside TWAI stays (the arbiter keys on it)."""
    name = str(g.get("name", "?"))
    if name.startswith("Claude:") and not any(k in str(d.get("source") or "").lower() for k in CLAUDE_WORDS):
        return "Review:" + name[len("Claude:"):]
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".", help="game folder containing twai_feed.json")
    ap.add_argument("--width", type=int, default=340)
    ap.add_argument("--right", type=int, default=16, help="distance to the right screen edge")
    ap.add_argument("--top", type=int, default=90, help="distance to the top screen edge")
    ap.add_argument("--alpha", type=float, default=0.62)   # 2026-11-05: more transparent (was 0.85)
    ap.add_argument("--scale", type=float, default=1.0, help="font size factor, e.g. 1.3 on 4K")
    ap.add_argument("--demo", action="store_true", help="show example content")
    args = ap.parse_args()
    global LOG_PATH
    LOG_PATH = os.path.join(args.dir, "twai_overlay_log.txt")
    log("twai_overlay started, feed: %s" % os.path.join(args.dir, "twai_feed.json"))
    try:
        dpi_aware()
        o = Overlay(args)
        r = o.root
        log("Screen %dx%d, window %dx%d at x=%d y=%d" % (r.winfo_screenwidth(), r.winfo_screenheight(),
            r.winfo_width(), r.winfo_height(), r.winfo_x(), r.winfo_y()))
        tk.mainloop()
    except Exception:
        import traceback
        log("CRASH:\n" + traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
