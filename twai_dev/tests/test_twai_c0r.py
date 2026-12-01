"""test_twai_c0r.py - C0r: extra review triggers in the battle (twai_reviewtrig.py): flank collapse, enemy break score
swing, heavy own losses; cooldowns, level gate, and the trigger replacing the next timed review (no extra Claude call).
No claude -p: a fake commander (SimpleNamespace) and a fake H1 record. Start: python test_twai_c0r.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
from types import SimpleNamespace

import twai_reviewtrig as RT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class FakeH1:
    def __init__(self):
        self.lv, self.sc = {}, {}

    def level(self, uid):
        return self.lv.get(uid, 2)

    def score(self, uid):
        return self.sc.get(uid)


def unit(uid, x, z, men=150, routing=False):
    return {"id": uid, "side": uid[0], "type": "x", "kind": "inf", "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": False, "visible": True, "general": False}


OWN = {"A1.2": (-200, 0), "A1.3": (-150, 0), "A1.4": (0, 0), "A1.5": (150, 0), "A1.6": (200, 0)}
FOE = {"E1.1": (-100, 300), "E1.2": (100, 300)}


def scene(tick, men=None, routing=()):
    men = men or {}
    us = [unit(k, x, z, men.get(k, 150), k in routing) for k, (x, z) in list(OWN.items()) + list(FOE.items())]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def commander(level="normal", logs=None):
    t = T.Tactician(DB, log=None)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.phase, t.phase_since = "engage", 0
    t.h1 = FakeH1()
    t.last_ask = 0
    logs = logs if logs is not None else []
    return SimpleNamespace(tac=t, level=level, no_claude=False, pending=None, map_gate=None, log=logs.append)


def run(cmd, ticks, men_fn=lambda t: {}, rout_fn=lambda t: (), h1_fn=None, ask=False):
    """Ticks through observe (+ want_claude/keep and a fake request when ask). Returns the request ticks."""
    req = []
    for t in ticks:
        if h1_fn:
            h1_fn(cmd.tac.h1, t)
        st = scene(t, men_fn(t), rout_fn(t))
        if RT.C0R_ON:
            RT.observe(cmd, st)
        if ask:
            want, why = cmd.tac.want_claude(t, st)
            if want and RT.C0R_ON:
                want = RT.keep(cmd, st, why)
            if want:
                req.append((t, list(why)))
                cmd.tac.asked(t, st)     # what Commander.request does (instead of claude -p)
    return req


# 1-4 flank collapse
c = commander()
run(c, range(0, 70))
check("1 sides remembered while whole (left/right, centre unit none)",
      c.c0r.side.get("A1.2") == "left" and c.c0r.side.get("A1.6") == "right" and c.c0r.side.get("A1.4") is None,
      c.c0r.side)


def broken_left(h1, t):
    if t >= 80:
        h1.lv["A1.2"] = h1.lv["A1.3"] = 5


logs = []
c = commander(logs=logs)
run(c, range(0, 90), rout_fn=lambda t: ("A1.2", "A1.3") if t >= 80 else (), h1_fn=broken_left)
check("2 two broken units on the left flank trigger an early review",
      any(r.startswith(RT.REASON + "left flank collapsing") for r in c.tac.ask_reasons), c.tac.ask_reasons)
check("3 the trigger is logged with C0r:", any(l.startswith("C0r: early review (flank)") for l in logs), logs)
check("4 one credit for the next timed review", c.c0r.credit == 1 and c.c0r.count == 1, (c.c0r.credit, c.c0r.count))

c = commander()


def one_left_one_right(h1, t):
    if t >= 80:
        h1.lv["A1.2"] = h1.lv["A1.6"] = 5


run(c, range(0, 90), h1_fn=one_left_one_right)
check("5 one broken unit per side is no flank collapse", c.c0r.count == 0, c.tac.ask_reasons)

# 6-8 enemy break swing
c = commander()


def foe_breaks(h1, t):
    h1.sc["E1.1"] = h1.sc["E1.2"] = 20 if t < 100 else 50


run(c, range(0, 110), h1_fn=foe_breaks)
check("6 enemy break score up 30 points in 45 s triggers 'wavering'",
      any("enemy army wavering" in r for r in c.tac.ask_reasons), c.tac.ask_reasons)
c = commander()


def foe_slow(h1, t):
    h1.sc["E1.1"] = h1.sc["E1.2"] = min(90, 20 + t // 10)


run(c, range(0, 200), h1_fn=foe_slow)
check("7 a slow rise (10 points per 100 s) is no swing", c.c0r.count == 0, c.tac.ask_reasons)
c = commander()


def foe_rallies(h1, t):
    h1.sc["E1.1"] = h1.sc["E1.2"] = 80 if t < 100 else 40


run(c, range(0, 110), h1_fn=foe_rallies)
check("8 enemy break score down 40 points triggers 'recovering'",
      any("enemy army recovering" in r for r in c.tac.ask_reasons), c.tac.ask_reasons)

# 9-11 heavy losses
c = commander()
run(c, range(0, 130), men_fn=lambda t: {k: 150 if t < 70 else 100 for k in OWN})
check("9 own army losing a third of its men in 60 s triggers 'lost'",
      any("own army lost" in r for r in c.tac.ask_reasons), c.tac.ask_reasons)
c = commander()
run(c, range(0, 130), men_fn=lambda t: {k: 150 if t < 70 else 120 for k in OWN})
check("10 losing 20 % in 60 s is no trigger", c.c0r.count == 0, c.tac.ask_reasons)
c = commander()
run(c, range(0, 130), rout_fn=lambda t: tuple(OWN) if t >= 70 else ())
check("11 routing own units still count in the men total (a rout alone is no loss)",
      not any("own army lost" in r for r in c.tac.ask_reasons), c.tac.ask_reasons)

# 12-15 gates
c = commander(level="easy")
run(c, range(0, 130), men_fn=lambda t: {k: 150 if t < 70 else 100 for k in OWN})
check("12 level easy: no trigger, no state", getattr(c, "c0r", None) is None and not c.tac.ask_reasons)
c = commander(level="hard")
c.no_claude = True
run(c, range(0, 130), men_fn=lambda t: {k: 150 if t < 70 else 100 for k in OWN})
check("13 Claude failed (no_claude): no trigger", getattr(c, "c0r", None) is None)
c = commander(level="hard")
c.tac.last_ask = 100
run(c, range(0, 130), men_fn=lambda t: {k: 150 if t < 70 else 100 for k in OWN})
check("14 no trigger within GAP_S of the last question", c.c0r.count == 0,
      c.tac.ask_reasons)
c = commander()
c.pending = object()
run(c, range(0, 130), men_fn=lambda t: {k: 150 if t < 70 else 100 for k in OWN})
check("15 no trigger while a Claude answer is pending", c.c0r.count == 0, c.tac.ask_reasons)

# 16-17 cooldown and cap
c = commander()
c.tac.last_ask = -1000


def drain(t):
    return {k: max(1, int(150 * (0.5 ** (t // 50)))) for k in OWN}


run(c, range(0, 170), men_fn=drain)
check("16 losses trigger once per COOLDOWN_S", c.c0r.count == 1, (c.c0r.count, c.tac.ask_reasons))
s = RT.state(c)
s.count = RT.TRIG_MAX
s.last = {}
n = len(c.tac.ask_reasons)
run(c, range(300, 420), men_fn=drain)
check("17 no trigger after TRIG_MAX in this battle", len(c.tac.ask_reasons) == n, c.tac.ask_reasons)

# 18-20 budget: a trigger replaces the next timed review
c = commander()
req_on = run(c, range(1, 900), men_fn=drain, ask=True)
RT.C0R_ON = False
try:
    c2 = commander()
    req_off = run(c2, range(1, 900), men_fn=drain, ask=True)
finally:
    RT.C0R_ON = True
check("18 early reviews happened (switch on)", any(any(w.startswith(RT.REASON) for w in why) for t, why in req_on),
      req_on)
check("19 switch on asks Claude no more often than off (%d vs %d)" % (len(req_on), len(req_off)),
      len(req_on) <= len(req_off), (req_on, req_off))
trig = [t for t, why in req_on if any(w.startswith(RT.REASON) for w in why)]
after = [t for t, why in req_on if t > trig[0]] if trig else []
check("20 after a trigger review the next call is not before 2 x OBJ_REVIEW_S",
      bool(trig) and (not after or after[0] - trig[0] >= 2 * T.OBJ_REVIEW_S - 1), (trig, after))

# 21-22 keep(): only pure timed reviews are skipped
c = commander()
RT.state(c).credit = 1
st = scene(500)
check("21 an event question is never skipped",
      RT.keep(c, st, ["own general routed or fallen"]) and RT.state(c).credit == 1)
check("22 a pure timed review spends the credit and resets the timer",
      RT.keep(c, st, ["Review of the objectives after 240 s"]) is False and RT.state(c).credit == 0
      and c.tac.last_ask == 500)
c = commander()
c.tac.h1 = None
run(c, range(0, 90), rout_fn=lambda t: ("A1.2", "A1.3") if t >= 80 else ())
check("23 without H1 (h1 None) flank and swing stay quiet", c.c0r.count == 0 and not c.c0r.foe, c.tac.ask_reasons)

print("%d checks, %d FAIL" % (23, len(fails)))
sys.exit(len(fails))
