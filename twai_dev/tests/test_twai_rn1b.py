"""test_twai_rn1b.py - RN1b: far own foot runs to its goal when the enemy could be there first (twai_formrun.py, switch
RN1B_ON), phase form or hold (fix 02.12.: not in advance, engage, pursuit), per unit (group key "rn1b", read by
twai_exec.unit_order for move groups).
Game test 20261202_003728 battle 2: reinforcements A1.13-26 walked about 290 m to their wall slots after
"Phase form -> hold" (RN1 ended), E1.2 could have been at A1.15's slot in about 137 s, A1.15 needed 243 s at a walk.
Synthetic positions in metres, types and speeds from twai_units.json. Section F runs Tactician.step plus the Executor.
Start: python twai_dev\\tests\\test_twai_rn1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import types

import twai_exec as X
import twai_fatigue as F
import twai_formrun as RN
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, SWORD, GEN, ECAV, ARCH = ("AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General", "Car_General",
                               "3c_Aux_Archers")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "inf"   # the bridge: missile foot is "inf" too
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def tactician(logs, st, phase="hold"):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": "defend"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def grp(name="Line 1", ids=("A1.15",), task="move", to=(0.0, 0.0)):
    return [{"name": name, "units": list(ids), "task": task, "to": list(to), "shape": "line", "face": [0, 300],
             "run": False}]


WALK = float(DB.get(HOP)["speed_walk"])
ERUN = float(DB.get(SWORD)["speed_run"])
OWN = 300.0 / WALK   # A1.15 300 m from its goal (0, 0) at its walk


def ez(eta):
    """z of E1.2 on the goal's axis so that it reaches (0, 0) in eta seconds at its run."""
    return eta * ERUN


def step(t, uz=-300.0, ez_=330.0, tick=200, ids=("A1.15",), name="Line 1", extra=(), st_phase="battle"):
    us = [unit("A1.15", HOP, 0, uz), unit("E1.2", SWORD, 0, ez_)] + list(extra)
    st = scene(tick, us)
    st["phase"] = st_phase
    t.tick = tick
    g = grp(name, ids)
    RN.apply(t, st, g, [u for u in us if u["side"] == "E"])
    return g[0]


def fresh(logs=None, phase="hold"):
    logs = [] if logs is None else logs
    return tactician(logs, scene(200, [unit("A1.15", HOP, 0, -300)]), phase), logs


print("--- A. switch and constants")
check("A1 defaults: RN1B_ON on, far 80 m, margin 20 s, hysteresis 20 s (guessed, owner to tune)",
      RN.RN1B_ON is True and RN.RN1B_FAR_M == 80.0 and RN.RN1B_MARGIN_S == 20.0 and RN.RN1B_HYST_S == 20.0)

print("--- B. start rule")
t, logs = fresh()
g = step(t, ez_=330.0)
check("B1 phase hold, 300 m to go (own ETA %.0f s), E1.2 at %.0f s: A1.15 runs per unit, the group flag stays walk"
      % (OWN, 330.0 / ERUN), g.get("rn1b") == ["A1.15"] and g["run"] is False, g)
step(t, ez_=330.0, tick=201)
check("B2 one log line per latch (none on the next step) with distance and both ETAs",
      [l for l in logs if l.startswith("RN1b:")] == ["RN1b: A1.15 runs to its slot (300 m, own ETA %d s vs E1.2 %d s)"
                                                      % (round(OWN), round(330.0 / ERUN))], logs)
t, _ = fresh()
g = step(t, ez_=ez(OWN + RN.RN1B_MARGIN_S + 5))
check("B4 safe: his ETA above own ETA + margin: walks", not g.get("rn1b"), g)
t, _ = fresh()
g = step(t, uz=-60.0, ez_=ez(10))
check("B5 near: 60 m to go (below RN1B_FAR_M), his foot close: no RN1b run", not g.get("rn1b"), g)
t, _ = fresh()
t.fatigue.mem["A1.15"] = F._Rec(90.0, 0.0, -300.0, 200)   # level 4.5 > WALK_ABOVE_LEVEL
g = step(t, ez_=330.0)
check("B6 tired unit (level 4.5, B1b): walks", not g.get("rn1b"), g)
t, _ = fresh()
g = step(t, ez_=330.0, extra=[unit("E1.3", SWORD, 0, -285)])
check("B7 unit in melee (E1.3 15 m away): untouched", not g.get("rn1b"), g)
t, _ = fresh()
g = step(t, ez_=330.0, name="Withdraw A1.15")
g2 = step(t, ez_=330.0, name="Escape SV1 A1.15")
check("B8 exit group (Withdraw) and skirmish group (Escape SV1): untouched", not g.get("rn1b") and not g2.get("rn1b"),
      (g, g2))
t, _ = fresh()
arch = unit("A1.7", ARCH, 20, -300)
g = step(t, ez_=330.0, ids=("A1.7",), name="Missiles wait A1.7", extra=[arch])
g2 = step(t, ez_=330.0, ids=("A1.7",), name="Line 2", extra=[arch])
check("B9 missile foot in an MS1 safety job keeps its pace; in a plain line group it runs",
      not g.get("rn1b") and g2.get("rn1b") == ["A1.7"], (g, g2))
t, _ = fresh()
rout = unit("E1.4", SWORD, 0, 30)
rout["routing"] = True
g = step(t, ez_=ez(OWN + RN.RN1B_MARGIN_S + 5), extra=[rout])
check("B10 a routing enemy next to the goal does not count (the next one is safe): walks", not g.get("rn1b"), g)

print("--- C. pace: phalanx and PKW2 observed walk")
EP = ez(OWN + RN.RN1B_MARGIN_S + 20)   # safe at the db walk, not at the phalanx pace
t, _ = fresh()
g = step(t, ez_=EP)
t2, _ = fresh()
t2._ph1 = types.SimpleNamespace(belief={"A1.15": "on"})
g2 = step(t2, ez_=EP)
check("C1 phalanx on (PH1/PH4 belief): pace x PKW2_PHAL_K, the same race is lost and A1.15 runs; off: walks",
      not g.get("rn1b") and g2.get("rn1b") == ["A1.15"], (g, g2))
t3, _ = fresh()
t3._pkw2 = {"obs": {("A1.15", False): 0.8}}
g3 = step(t3, ez_=EP)
check("C2 PKW2 observed walk 0.8 m/s is used: runs", g3.get("rn1b") == ["A1.15"], g3)

print("--- D. latch and hysteresis")
t, logs = fresh()
step(t, ez_=330.0)
g = step(t, uz=-60.0, ez_=ez(20), tick=201)
check("D1 latched: 60 m to go (above RN1B_FAR_M / 2) keeps running", g.get("rn1b") == ["A1.15"], g)
g = step(t, uz=-35.0, ez_=ez(20), tick=202)
check("D2 35 m to go (within RN1B_FAR_M / 2): the latch ends, walks", not g.get("rn1b") and "A1.15" not in t._rn1b, g)
t, _ = fresh()
step(t, ez_=330.0)
g = step(t, ez_=ez(OWN + RN.RN1B_MARGIN_S + 10), tick=201)
g2 = step(t, ez_=ez(OWN + RN.RN1B_MARGIN_S + RN.RN1B_HYST_S + 5), tick=202)
check("D3 hysteresis: his ETA a little above the start rule (+10 s) still runs, clearly above (+%d s) walks"
      % (RN.RN1B_HYST_S + 5), g.get("rn1b") == ["A1.15"] and not g2.get("rn1b"), (g, g2))

print("--- E. gates and switch")
t, _ = fresh()
g = step(t, ez_=330.0, st_phase="deploy")
t2, _ = fresh()
t2.battle = {"kind": "siege", "ai": "defender"}
g2 = step(t2, ez_=330.0)
check("E1 deployment and siege: nothing", not g.get("rn1b") and not g2.get("rn1b"), (g, g2))
RN.RN1B_ON = False
try:
    t, logs = fresh()
    g = step(t, ez_=330.0)
    tf, _ = fresh(phase="form")
    gf = step(tf, ez_=900.0)
finally:
    RN.RN1B_ON = True
check("E2 switch off: no rn1b key, no log; RN1 unchanged (phase form, enemy beyond 200 m: group run)",
      "rn1b" not in g and not logs and gf["run"] is True and "rn1b" not in gf, (g, logs, gf))
RN.RN1_ON = False
try:
    t, _ = fresh()
    g = step(t, ez_=330.0)
finally:
    RN.RN1_ON = True
check("E3 RN1 off, RN1b on: RN1b still works", g.get("rn1b") == ["A1.15"] and g["run"] is False, g)
t, logs = fresh()
gs = []
for ph in ("advance", "engage", "pursuit"):
    t.phase = ph
    gs.append(step(t, ez_=330.0))
check("E4 fix 02.12.: phase advance, engage, pursuit (goals toward him, he is always there first): no rn1b, no log",
      not any(x.get("rn1b") for x in gs) and not [l for l in logs if l.startswith("RN1b")] and not t._rn1b, (gs, logs))
t, _ = fresh()
step(t, ez_=330.0)
t.phase = "engage"
g = step(t, ez_=330.0, tick=201)
check("E5 fix 02.12.: a unit latched in hold loses the latch when the phase becomes engage",
      not g.get("rn1b") and "A1.15" not in t._rn1b, (g, t._rn1b))

print("--- F. executor gait per unit and full Tactician.step (reinforcement geometry of 20261202_003728)")
us = [unit("A1.2", HOP, -20, 0), unit("A1.15", HOP, 20, -300), unit("E1.2", SWORD, 0, 330)]
st = scene(300, us)
ex = X.Executor()
ex.set_plan({"intent": "x", "groups": [{"name": "Line 1", "units": ["A1.2", "A1.15"], "task": "move", "to": [0, 0],
                                         "shape": "line", "face": [0, 300], "run": False, "rn1b": ["A1.15"]}]}, st)
o = ex.step(st)
check("F1 executor: the rn1b member of a walking move group runs, the other member walks",
      o["A1.15"][0] == "move" and o["A1.15"][3] == "run" and o["A1.2"][3] == "walk", o)


def g_scene(tick):
    return scene(tick, [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", HOP, -40, 0), unit("A1.3", HOP, 0, 0),
                        unit("A1.4", HOP, 40, 0), unit("A1.15", HOP, 300, -280), unit("E1.1", ECAV, 0, 420, 100),
                        unit("E1.2", SWORD, 60, 330)])


def g_run():
    logs = []
    st = g_scene(200)
    t = tactician(logs, st)
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.15": "line1"}
    ex, o = X.Executor(), {}
    for k in range(3):
        st = g_scene(200 + k)
        plan, _ = t.step(st)
        if plan:
            ex.set_plan(plan, st)
        o = ex.step(st)
    return o, logs


o_on, l_on = g_run()
RN.RN1B_ON = False
try:
    o_off, l_off = g_run()
finally:
    RN.RN1B_ON = True
check("F2 full step, phase hold: reinforcement A1.15 (about 340 m from its line slot, E1.2 there first) runs, logged",
      o_on["A1.15"][0] == "move" and o_on["A1.15"][3] == "run"
      and any(l.startswith("RN1b: A1.15 runs to its slot") for l in l_on), (o_on.get("A1.15"),
                                                                           [l for l in l_on if "RN1" in l]))
check("F3 full step: the block members near their slots keep walking (no stop-and-go of the block)",
      all(o_on[u][0] == "move" and o_on[u][3] == "walk" for u in ("A1.2", "A1.3", "A1.4")), o_on)
check("F4 full step, switch off: A1.15 walks as before, no RN1b log",
      o_off["A1.15"][3] == "walk" and not any(l.startswith("RN1b") for l in l_off), o_off.get("A1.15"))

print("--- G. RN1 forming run: half rule (owner 12.12., as calm_groups)")


def rn1(tired_n, n=4, phase="form"):
    """RN1 (_apply) on a move group of n foot units at the start line, enemy far; tired_n of them at level 4.5."""
    ids = ["A1.%d" % (10 + i) for i in range(n)]
    us = [unit(i, HOP, 10.0 * k, -300) for k, i in enumerate(ids)] + [unit("E1.2", SWORD, 0, 900)]
    st = scene(200, us)
    t = tactician([], st, phase)
    for i in ids[:tired_n]:
        t.fatigue.mem[i] = F._Rec(90.0, 0.0, -300.0, 200)
    g = grp("Line 1", ids)
    RN._apply(t, st, g)
    return g[0]


check("G1 one tired unit in four: the group runs (before: one tired unit stopped the whole group)", rn1(1).get("run") is True)
check("G2 two tired units in four (half): the group walks", not rn1(2).get("run"))
check("G3 no tired unit: the group runs", rn1(0).get("run") is True)
check("G4 one tired unit alone in its group: walks (half of one is one)", not rn1(1, n=1).get("run"))
check("G5 same share rule as calm_groups (twai_fatigue.group_tired is the one test)",
      F.WALK_SHARE == 0.5 and F.group_tired(types.SimpleNamespace(level=lambda i, d=0.0: 4.5 if i == "a" else 0.0), ["a", "b"])
      and not F.group_tired(types.SimpleNamespace(level=lambda i, d=0.0: 4.5 if i == "a" else 0.0), ["a", "b", "c"]))

import twai_attackpos as AP   # TERR2c hill run and line lead: same half rule (owner 12.12.)
_fat1 = types.SimpleNamespace(fatigue=types.SimpleNamespace(level=lambda i, d=0.0: 4.5 if i == "a" else 0.0))
_us = lambda *ids: [{"id": i} for i in ids]
check("G6 TERR2c: one tired unit in three does not stop the hill run, one in two does",
      AP._tired(_fat1, _us("a", "b", "c")) is None and AP._tired(_fat1, _us("a", "b")) is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
