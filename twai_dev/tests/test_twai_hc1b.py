"""test_twai_hc1b.py - HC1 fix 25.11. (switch twai_hammercharge.HC1B_ON): a hammer attack (kept charge or directive)
never ends in a spear or pike front. flank_order's angle is 180 when the rider's centre is within 1 m of the target's,
so in simulator scene 4 (iv3 I4 after SV3b) A1.2 merged 0.6 m in front of E1.5 counted as a rear charge.
HC.front_drop measures the raw position angle (as SPG.front and the I4 check) and sends the rider round instead.
Real unit json: Gre_Hoplites = spear, Gre_Foot_Companions = pike. Start: python twai_dev/tests/test_twai_hc1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_hammercharge as HC
import twai_spearguard as SPG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
PIKE, HOPLITE, PLAIN = "Gre_Foot_Companions", "Gre_Hoplites", "GAR_Gre_Armed_Citizens"
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class H1:
    def level(self, uid):
        return 0

    def score(self, uid):
        return 0

    def note(self, uid):
        return ""


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.2": (PLAIN, "inf")}


def real(uid, x, z, typ=None, kind=None, **kw):
    t, k = TYPES.get(uid, (typ, kind or "inf"))
    u = {"id": uid, "side": uid[0], "type": typ or t, "kind": kind or k, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": 100, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def tactician():
    t = T.Tactician(DB, log=None)
    t.logs = []
    t.log = t.logs.append
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


TP = (5.0, 28.0)   # target E1.4, bearing 180 (faces the own army, -z), bound by the own line 28 m in front of it


def at(deg, r):
    """Rider position deg off E1.4's facing (0, -1), r metres from it."""
    a = math.radians(deg)
    return TP[0] + r * math.sin(a), TP[1] - r * math.cos(a)


def order(deg, r, typ=HOPLITE, first=150.0, forced=None):
    """A charge on E1.4 that ran last tick (attacked from `first` deg): what does flank_order send now?"""
    t = tactician()
    t.assign["A1.5"] = ("E1.4", 0)
    HC.attacked(t, "A1.5", "E1.4", first, r + 5.0, 10)
    hx, hz = at(deg, r)
    us = [real("A1.1", 0, -120), real("A1.2", -5, 0), real("A1.3", 5, 0), real("A1.5", hx, hz),
          real("E1.2", -5, 28, bearing=180.0), real("E1.4", TP[0], TP[1], typ=typ, bearing=180.0)]
    st = {"tick": 11, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    fwd, lat = t.axes()
    o = t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat, forced=forced)
    return o["task"], t


def drops(t):
    return [x for x in t.logs if "drops the charge" in x]


# --- 0. data ----------------------------------------------------------------------------------------------------------
tac0 = tactician()
check("data: Hoplites and Foot Companions are spear for SP1, the plain citizens are not",
      SPG.spear_db(tac0, real("E1.4", 0, 0, typ=HOPLITE)) and SPG.spear_db(tac0, real("E1.5", 0, 0, typ=PIKE))
      and not SPG.spear_db(tac0, real("E1.6", 0, 0, typ=PLAIN)))

# --- 1. the iv3 geometry: rider merged 0.6 m in front of a spear unit --------------------------------------------------
task, t = order(0, 0.6, forced="E1.4")
check("directive, rider 0.6 m in front of a spear (flank_order angle 180): no attack, rides round", task == "move", task)
check("log 'HC1: A1.5 drops the charge on E1.4 (spear front, 0 deg off his facing)'",
      drops(t) == ["HC1: A1.5 drops the charge on E1.4 (spear front, 0 deg off his facing)"], t.logs)
task, t = order(35, 0.8)
check("kept charge, rider 0.8 m in front at 35 deg: dropped (spear front, 35 deg)",
      task == "move" and any("spear front, 35 deg" in x for x in drops(t)), (task, t.logs))

# --- 2. a kept charge into a spear front at a normal distance (cone hysteresis) ----------------------------------------
task, t = order(60, 40, first=75.0)
check("kept charge (flank cone) at 60 deg, 40 m into a spear: dropped with the log line, no 'keeps the charge'",
      task == "move" and drops(t) and not any("keeps the charge" in x for x in t.logs), (task, t.logs))

# --- 3. what stays -----------------------------------------------------------------------------------------------------
res = [order(180, 0.6)[0], order(95, 30, first=120.0)[0], order(0, 0.6, typ=PLAIN)[0]]
check("stays: merged behind a spear, flank (95 deg) of a bound spear, merged in front of a non spear",
      res == ["attack"] * 3, res)

# --- 4. pike block (D1: front up to 90 deg) ----------------------------------------------------------------------------
task, t = order(85, 0.6, typ=PIKE)
spear85 = order(85, 0.6)[0]
check("merged at 85 deg: pike block dropped ('pike front'), spear (Hoplites) attacked from the side",
      task == "move" and any("pike front, 85 deg" in x for x in drops(t)) and spear85 == "attack",
      (task, t.logs, spear85))

# --- 5. switch off: today's behaviour ----------------------------------------------------------------------------------
HC.HC1B_ON = False
off = [order(0, 0.6, forced="E1.4"), order(35, 0.8), order(85, 0.6, typ=PIKE)]
HC.HC1B_ON = True
check("HC1B_ON False: the merged front attacks go out as before (180 deg fallback), no drop log",
      [x[0] for x in off] == ["attack"] * 3 and not any(drops(x[1]) for x in off), [(x[0], x[1].logs) for x in off])
rider, spear = real("A1.5", 5, 27.5, kind="cav"), real("E1.4", 5, 28, typ=HOPLITE, bearing=180.0)
on = HC.front_drop(tac0, {}, rider, spear, 1)
nob = HC.front_drop(tac0, {}, rider, dict(spear, bearing=None), 1)
rout = HC.front_drop(tac0, {}, rider, dict(spear, routing=True), 1)
HC.HC1B_ON = False
off_b = HC.front_drop(tac0, {}, rider, spear, 1)
HC.HC1B_ON, HC.HC1_ON = True, False
off_a = HC.front_drop(tac0, {}, rider, spear, 1)
HC.HC1_ON = True
check("front_drop direct: 0 deg on, None for a routing spear, without a bearing, with HC1B_ON or HC1_ON off",
      on is not None and on < 1.0 and rout is None and nob is None and off_b is None and off_a is None,
      (on, rout, nob, off_b, off_a))

if fails:
    print("RESULT hc1b: %d of %d FAILED: %s" % (len(fails), count[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT hc1b: OK (%d checks)" % count[0])
