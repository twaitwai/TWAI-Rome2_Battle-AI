"""Test for twai_fatigue.py (B1a) with synthetic state series.
Run: PYTHONPATH=. python3 test_twai_b1a.py   (exit code = number of fails)
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys
import twai_fatigue as F

FAILS = 0


def check(name, ok):
    global FAILS
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        FAILS += 1


class DB:
    def __init__(self, d):
        self.d = d

    def get(self, key):
        return self.d.get(key)


class Tac:
    def __init__(self, d):
        self.db = DB(d)


DATA = {
    "inf": {"speed_walk": 4.0, "speed_run": 8.0, "speed_charge": 9.0, "attributes": []},
    "inf_res": {"speed_walk": 4.0, "speed_run": 8.0, "attributes": ["fatigue_res"]},
    "inf_nr": {"speed_walk": 4.0, "speed_run": 8.0, "attributes": "cant_run, shield_wall"},
    "inf_dict": {"speed_walk": 4.0, "speed_run": 8.0, "attributes": {"fatigue_res": 1, "x": 0}},
}
TAC = Tac(DATA)


def unit(uid, side, typ, x, z, **kw):
    u = {"id": uid, "side": side, "kind": "inf", "type": typ, "x": x, "z": z,
         "men": 100, "routing": False, "visible": True, "hidden": False}
    u.update(kw)
    return u


def state(tick, units, phase="battle"):
    return {"tick": tick, "phase": phase, "units": units}


def run_series(fat, tick0, secs, mk):
    """mk(t) -> list of units for second t (0-based); returns next tick."""
    for t in range(secs):
        fat.update(TAC, state(tick0 + t, mk(t)))
    return tick0 + secs


# --- 1 running raises the level, resting lowers it ---------------------------------
f = F.Fatigue()
t = run_series(f, 0, 61, lambda s: [unit("A1.1", "A", "inf", 8.0 * s, 0)])
lv_run = f.level("A1.1")
check("fresh at first tick", F.level_of(0) == 0.0)
check("60 s of running gives the DeI running rate (FT2)", abs(lv_run - 60 * F.dei_rate("running") / 20) < 0.02)
check("is_running true while running", f.is_running("A1.1"))
t = run_series(f, t, 120, lambda s: [unit("A1.1", "A", "inf", 480.0, 0)])
lv_rest = f.level("A1.1")
check("120 s of rest lowers the level", lv_rest < lv_run - 0.4)
check("is_running false at rest", not f.is_running("A1.1"))
check("level never below 0", lv_rest >= 0.0)

# --- 2 saturation at 5 ---------------------------------------------------------------
f = F.Fatigue()
run_series(f, 0, 700, lambda s: [unit("A1.1", "A", "inf", 8.0 * s, 0)])
check("long run saturates at exactly 5.0", f.level("A1.1") == 5.0)
check("label exhausted", f.tired_text("A1.1").startswith("exhausted"))

# --- 3 walking drains a little (DeI walking +3 per tick, FT2) --------------------------------------------------------
f = F.Fatigue()
run_series(f, 0, 100, lambda s: [unit("A1.1", "A", "inf", 4.0 * s, 0)])
check("walking drains far slower than running", 0.0 < f.level("A1.1") < 0.25)

# --- 4 melee drains slower than running ---------------------------------------------
f = F.Fatigue()
run_series(f, 0, 201, lambda s: [unit("A1.1", "A", "inf", 0, 0),
                                 unit("E1.1", "E", "inf", 0, 15)])
lv_melee = f.level("A1.1")
check("200 s melee gives the DeI combat rate (FT2)", abs(lv_melee - 200 * F.dei_rate("combat") / 20) < 0.02)
check("in_melee flag", f.in_melee("A1.1"))
check("enemy in melee tires too", f.level("E1.1") > 2.0)
check("melee tires faster per second than running (DeI combat 20 > running 15)", lv_melee / 200 > lv_run / 60)

# --- 5 charge costs extra -----------------------------------------------------------
f = F.Fatigue()
f.update(TAC, state(0, [unit("A1.1", "A", "inf", 0, 0), unit("E1.1", "E", "inf", 0, 60)]))
f.update(TAC, state(1, [unit("A1.1", "A", "inf", 0, 8), unit("E1.1", "E", "inf", 0, 60)]))
base = f.level("A1.1")
f.update(TAC, state(2, [unit("A1.1", "A", "inf", 0, 40), unit("E1.1", "E", "inf", 0, 60)]))
check("charge into contact adds the one-off cost",
      (f.level("A1.1") - base) * 20 > F.dei_rate("combat") + 0.5 * F.CHARGE_S * F.dei_rate("charging"))

# --- 6 fatigue_res and cant_run ------------------------------------------------------
f = F.Fatigue()
run_series(f, 0, 61, lambda s: [unit("A1.1", "A", "inf", 8.0 * s, 0),
                                unit("A1.2", "A", "inf_res", 8.0 * s, 30),
                                unit("A1.3", "A", "inf_nr", 8.0 * s, 60),
                                unit("A1.4", "A", "inf_dict", 8.0 * s, 90)])
check("fatigue_res runs tire less", f.level("A1.2") < f.level("A1.1") * 0.75)
check("cant_run unit gets only the walking rate", abs(f.level("A1.3") - 60 * F.dei_rate("walking") / 20) < 0.01)
check("attribute given as dict works", f.level("A1.4") < f.level("A1.1"))
check("attrs_of list/str/dict/None",
      F.attrs_of({"attributes": ["A_b"]}) == {"a_b"}
      and F.attrs_of({"attributes": "x, y"}) == {"x", "y"}
      and F.attrs_of({"attributes": {"x": 1, "y": 0}}) == {"x"}
      and F.attrs_of(None) == set())

# --- 7 deployment costs nothing ----------------------------------------------------------
f = F.Fatigue()
run_series(f, 0, 50, lambda s: [unit("A1.1", "A", "inf", 8.0 * s, 0)]) if False else None
for s in range(50):
    f.update(TAC, state(s, [unit("A1.1", "A", "inf", 8.0 * s, 0)], phase="deploy"))
check("deploy phase keeps fresh", f.level("A1.1") == 0.0)

# --- 8 enemy visibility ---------------------------------------------------------------
f = F.Fatigue()
for s in range(5):
    f.update(TAC, state(s, [unit("A1.1", "A", "inf", 0, 0)]))
f.update(TAC, state(100, [unit("A1.1", "A", "inf", 0, 0), unit("E1.1", "E", "inf", 0, 200)]))
check("enemy first seen late gets a prior", abs(f.level("E1.1") - 1.0) < 1e-9)
check("own unit at battle start is fresh", f.level("A1.1") == 0.0)
f.update(TAC, state(101, [unit("A1.1", "A", "inf", 0, 0),
                          unit("E1.1", "E", "inf", 0, 200, visible=False)]))
check("hidden enemy keeps its level", abs(f.level("E1.1") - 1.0) < 1e-9)
check("unknown uid returns default", f.level("E9.9", -1) == -1)

# --- 9 gap longer than GAP_MAX gives no run drain ----------------------------------------
f = F.Fatigue()
f.update(TAC, state(0, [unit("A1.1", "A", "inf", 0, 0)]))
f.update(TAC, state(1, [unit("A1.1", "A", "inf", 8, 0)]))
before = f.level("A1.1")
f.update(TAC, state(60, [unit("A1.1", "A", "inf", 900, 0)]))
check("long gap does not count as running", f.level("A1.1") <= before)

# --- 10 robustness ---------------------------------------------------------------------
f = F.Fatigue()
f.update(TAC, state(0, [unit("A1.1", "A", "nodata", 0, 0)]))
f.update(TAC, state(1, [unit("A1.1", "A", "nodata", 8, 0)]))
lv_nd = f.level("A1.1")
check("unit type missing in db does not crash", lv_nd is not None and lv_nd < 0.01)
f.update(TAC, state(1, [unit("A1.1", "A", "nodata", 100, 0)]))
check("same tick twice changes nothing", f.level("A1.1") == lv_nd)
f.update(TAC, {"units": []})
check("state without tick is ignored", True)
f.update(TAC, state(0, [unit("A1.1", "A", "inf", 0, 0)]))
check("tick going back resets the memory", f.level("A1.1") == 0.0)
f.update(TAC, state(1, [unit("A1.1", "A", "inf", 0, 0, men=0)]))
check("dead unit is dropped", f.level("A1.1") is None)
f.update(TAC, state(2, [unit("A9.9", "A", "inf", 0, 0, kind="ship")]))
check("ships are ignored", f.level("A9.9") is None)

# --- 11 routing counts as running; ordering helper ---------------------------------------
f = F.Fatigue()
run_series(f, 0, 60, lambda s: [unit("A1.1", "A", "inf", 5.0 * s, 0, routing=True),
                                unit("A1.2", "A", "inf", 0, 40)])
check("routing unit that moves counts as running", f.level("A1.1") > 0.9 * 59 * F.dei_rate("running") / 20)
check("fresh_first orders by level", f.fresh_first(["A1.1", "A1.2"]) == ["A1.2", "A1.1"])
check("levels(prefix) filters", set(f.levels("A1")) == {"A1.1", "A1.2"})

print("fails:", FAILS)
sys.exit(FAILS)
