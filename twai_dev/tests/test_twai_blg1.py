"""test_twai_blg1.py - BLG1 (owner 20.12.): a village or fort attack that bleeds at range without own melee goes now
(twai_bleedgo.py). Attackers lose men to missiles on houses and walls while the VIL1 go gate waits, and a mode flip restarts
plan and clock. force() sums own men lost with no own unit in melee: over BLG1_LOSS_SHARE of the army or over BLG1_FIRE_S
seconds under such fire = go, latched in s["bleed"] (no further plan or clock restart in twai_vilattr).
A: constants. B: force() with a fake tactician. C: mode flip with and without bleed. D: hooks, order, defaults.
Start: python twai_dev\\tests\\test_twai_blg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_bleedgo as BG
import twai_paths as P
import twai_tactics as T
import twai_vilattr as VA
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class FakeTac:
    """Only what force() reads: own(st) and log."""

    def __init__(self):
        self.lg = []

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def log(self, x):
        self.lg.append(x)


def un(uid, x, z, men=150, typ="Rom_Hastati", kind="inf"):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(men, foe_x=0.0, tick=0, n=4):
    """n own units 300 m from the foe (or at foe_x), men of the first unit given, the rest 150 each."""
    us = [un("A1.%d" % (i + 2), 0.0 + 30 * i, -300.0, men if i == 0 else 150) for i in range(n)]
    us.append(un("E1.1", foe_x, 0.0, 145))
    return {"tick": tick, "units": us}


def run(t, s, seq, contact=20.0):
    """seq: [(now, first unit men)]; returns the list of force() results."""
    out = []
    for now, m in seq:
        st = scene(m)
        out.append(BG.force(t, st, s, [u for u in st["units"] if u["side"] == "E"], now, contact))
    return out


# ---------------------------------------------------------------- A. constants
check("A1 switch BLG1_ON default True", BG.BLG1_ON is True)
check("A2 loss share 0.08 and fire seconds 45 (guessed values)", BG.BLG1_LOSS_SHARE == 0.08 and BG.BLG1_FIRE_S == 45.0)

# ---------------------------------------------------------------- B. force()
t, s = FakeTac(), {}
r = run(t, s, [(10, 150), (11, 150), (12, 150), (13, 150)])
check("B1 no loss: no force, no latch", not any(r) and not s.get("bleed"), r)
check("B2 no loss: a first call only sets up the state", "blg" in s and s["blg"]["lost"] == 0, s.get("blg"))

t, s = FakeTac(), {}
r = run(t, s, [(10, 150), (11, 148), (12, 146), (13, 145)])   # 5 of 600 men = 0.8 %, a short while
check("B3 a few men lost without melee, little time under fire: no force", not any(r) and not s.get("bleed"), (r, s.get("blg")))

t, s = FakeTac(), {}
r = run(t, s, [(10, 150), (11, 140), (12, 120), (13, 100)])   # 50 of 600 men = 8.3 % over 8 %
check("B4 more than 8 % of the men lost without melee: force (on the tick it crosses)", r == [False, False, False, True], r)
check("B5 the latch s[\"bleed\"] is set", s.get("bleed") is True)
n_log = sum(1 for x in t.lg if x.startswith("BLG1: losing men at range without melee"))
r2 = run(t, s, [(14, 100), (15, 100)])
check("B6 the log line is written once, later calls stay True", n_log == 1 and r2 == [True, True]
      and sum(1 for x in t.lg if x.startswith("BLG1:")) == 1, t.lg)

t, s = FakeTac(), {}
r = []
for now, m in [(10, 150), (11, 60), (12, 60)]:   # 90 men lost, but an own unit stands at the foe (melee)
    st = scene(m, foe_x=0.0)
    st["units"][0]["z"] = -5.0   # the first unit at the foe
    r.append(BG.force(t, st, s, [u for u in st["units"] if u["side"] == "E"], now, 20.0))
check("B7 men lost with an own unit in melee do not count and never force", not any(r) and s["blg"]["lost"] == 0
      and not s.get("bleed"), (r, s.get("blg")))
r = run(t, s, [(13, 60), (14, 60), (15, 60)])   # the melee is over, nothing is lost any more
check("B8 after the melee no loss without melee: still no force", not any(r), r)

t, s = FakeTac(), {}
seq = [(10, 150)] + [(10 + 5 * k, 150 - 2 * k) for k in range(1, 13)]
r = run(t, s, seq)
base = s["blg"]["base"]
check("B9 slow bleeding under 8 %: the fire clock forces after more than 45 s",
      not any(r[:9]) and any(r[9:]) and s["blg"]["lost"] / float(base) < BG.BLG1_LOSS_SHARE, (r, s.get("blg")))
check("B10 the fire clock counts seconds (about 5 per tick of the loss)", 45.0 < s["blg"]["fire"] <= 60.0, s["blg"]["fire"])

t, s = FakeTac(), {}
seq = [(10, 150)] + [(10 + 25 * k, 150 - k) for k in range(1, 8)]   # one man per 25 s: no fire tick
r = run(t, s, seq)
check("B11 a single man now and then is not fire (under the fire men in the window): no force", not any(r)
      and s["blg"]["fire"] == 0.0, (r, s["blg"]))

t, s = FakeTac(), {}
r = run(t, s, [(10, 150), (200, 120)])
check("B12 a gap in the ticks counts at most BLG1_DT_CAP_S seconds of fire", s["blg"]["fire"] <= BG.BLG1_DT_CAP_S, s["blg"])

t, s = FakeTac(), {}
r = run(t, s, [(10, 150), (11, 250), (12, 250), (13, 240)])
check("B13 reinforcements raise the base, men going up are no loss", s["blg"]["base"] >= 700 and s["blg"]["lost"] == 10
      and not any(r), s["blg"])

t, s = FakeTac(), {}
r = run(t, s, [(500, 150), (501, 140), (2, 150), (3, 150)])
check("B14 the clock going back (a new battle) starts the history anew", s["blg"]["lost"] == 0 and r[-1] is False, (r, s["blg"]))

BG.BLG1_ON = False
t, s = FakeTac(), {}
r = run(t, s, [(10, 150), (11, 10), (12, 10)])
BG.BLG1_ON = True
check("B15 switch off: never force, no state", not any(r) and "blg" not in s and not s.get("bleed"), (r, s))

class Broken:
    def log(self, x):
        pass
check("B16 a broken tactician (no own()): False, never raises", BG.force(Broken(), {"units": []}, {}, [], 1, 20.0) is False)

# ---------------------------------------------------------------- C. a mode flip with and without bleed
def flip(bleed):
    t = T.Tactician(DB, log=lambda x: None)
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    s = V.state(t)
    s.update({"amode": "mass", "go": False, "t0": 5, "aplan": {"x": 1}, "stage_m": {"a": 1}, "wait_s": 60})
    if bleed:
        s["bleed"] = True
    us = [un("A1.%d" % i, 0, -300 + i) for i in (2, 3)] + [un("E1.%d" % i, 0, i, 145, "Rom_Principes_Early_Allied")
                                                           for i in range(1, 9)]
    st = {"tick": 100, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    return VA.attack_mode(t, st, s), s

m, s = flip(False)
check("C1 without bleed a flip mass -> attrition before the go restarts plan, stage, wait and clock",
      m == "attrition" and s["aplan"] is None and s["t0"] is None and "stage_m" not in s and "wait_s" not in s, (m, s))
m, s = flip(True)
check("C2 with bleed the flip keeps plan, stage, wait and clock", m == "attrition" and s["aplan"] == {"x": 1}
      and s["t0"] == 5 and s["stage_m"] == {"a": 1} and s["wait_s"] == 60, (m, s))

# ---------------------------------------------------------------- D. hooks, order, defaults
src = inspect.getsource(V._attack)
check("D1 the go gate calls BG.force after the missile preparation hold (_prep_hold) and before the go",
      0 < src.index("_prep_hold(") < src.index("BG.force(") < src.index('s["go"] = True'))
check("D2 the older V.attack_mode path skips its reset while bleeding", 'not s.get("bleed")' in inspect.getsource(V.attack_mode))
check("D3 the hooks are small: village 3 lines, vilattr 2 lines",
      src.count("BG.") == 1 and inspect.getsource(VA.attack_mode).count('s.get("bleed")') == 2)
check("D4 the walled city path is untouched (no BLG1 in twai_siege.py, twai_cityatt.py)",
      all("bleedgo" not in open(os.path.join(MOD_CODE, f), encoding="utf-8").read() for f in ("twai_siege.py", "twai_cityatt.py")
          if os.path.exists(os.path.join(MOD_CODE, f))))

print("RESULT blg1: %s" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
raise SystemExit(len(fails))
