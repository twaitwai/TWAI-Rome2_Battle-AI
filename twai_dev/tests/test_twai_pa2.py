"""test_twai_pa2.py - PA2: a closed line member attacking the enemy in front of its slot walks there directly and never
runs round his whole line (twai_linedirect.py, hooks in Tactician.step after VIS1c and twai_patharound._route).
Synthetic states in metres (army faces +z). The geometry is test_twai_iv3 scene 2 at t=286 with WS1 off (RT1): pike
A1.5 (122 m wide) at (102, 102) attacks E1.5 at (110, 160), neighbour E1.4 (90 m wide spears) at (0, 160) sits in
PA1's corridor. Section E runs that scene on the simulator. Start: python twai_dev\\tests\\test_twai_pa2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import inspect
import os
import subprocess
import sys

import twai_exec as X
import twai_flankrule as FL
import twai_linedirect as PAD
import twai_patharound as PA
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PAD.PA2_ON = True   # the package under test (also when the regression runs with the switch off)
fails, N = [], []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    N.append(name)
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, width=40.0, spear=False, routing=False):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": routing, "moving": False,
            "visible": True, "ammo": None, "general": False, "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": spear}


def units(extra=()):
    us = [unit("A1.5", "inf", 102, 102, width=122), unit("A1.4", "inf", 0, 102, width=122),
          unit("A1.6", "inf", 228, 100, width=85), unit("A1.8", "inf", 160, 60),
          unit("E1.3", "inf", -110, 160, width=90, spear=True), unit("E1.4", "inf", 0, 160, width=90, spear=True),
          unit("E1.5", "inf", 110, 160, width=90, spear=True), unit("E1.6", "inf", 220, 160, width=90, spear=True)]
    return us + list(extra)


def scene(tick, us, extra=None):
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
          "pa1_field": True}
    st.update(extra or {})
    return st


def att(uid, tgt, **kw):
    g = {"name": "Line 1 LH1 " + uid, "units": [uid], "task": "attack", "target": tgt, "run": False,
         "on_target_lost": "halt", "cycle": False}
    g.update(kw)
    return g


def walk(mark, tgt="E1.5", extra_units=()):
    """Executor order of A1.5 attacking tgt with st["pa2_direct"] = mark: (order, status)."""
    ex = X.Executor()
    us = units(extra_units)
    ex.set_plan({"intent": "t", "groups": [att("A1.5", tgt)]}, scene(286, us, {"pa2_direct": mark}))
    o = ex.step(scene(286, copy.deepcopy(us), {"pa2_direct": mark}))
    return o["A1.5"], ex.status.get("A1.5") or ""


def straight(o, tgt="E1.5"):
    return o[0] == "attack" and o[1] == tgt


# --- A. the executor side (PA1 hook) ----------------------------------------------------------------------------------
o0, s0 = walk(None)
check("setup (RT1 finding): without the mark A1.5 goes round E1.4 instead of straight to E1.5",
      not straight(o0) and "goes round E1.4 (enemy)" in s0, (o0, s0))
o1, s1 = walk({"A1.5": "E1.5"})
check("marked line member: straight attack on E1.5, no PA1 detour", straight(o1) and "PA1" not in s1, (o1, s1))
PAD.PA2_ON = False
o2, s2 = walk({"A1.5": "E1.5"})
PAD.PA2_ON = True
check("switch off: PA1 detours as before (same order as without the mark)", o2 == o0, (o2, o0))
o3, s3 = walk({"A1.5": "E1.4"})
check("a mark for another target does not count: detour as before", o3 == o0, (o3, s3))
o4, s4 = walk({"A1.5": "E1.5"}, extra_units=[unit("A1.9", "inf", 104, 128, width=40)])
check("own units in the corridor still block a marked walk (goes round A1.9)",
      not straight(o4) and "A1.9 (own)" in s4, (o4, s4))

ex = X.Executor()
st = scene(286, units(), {"pa2_direct": {"A1.5": "E1.5"}})
u, t = st["by_id"]["A1.5"], st["by_id"]["E1.5"]
m = {"group": att("A1.5", "E1.5")}
check("FL1's frontal path (twai_flankrule.route) is straight for the marked member too",
      FL.route(ex, u, m, t, [x for x in st["units"] if x["side"] == "E"], st) is None)
check("PAD.direct: goal at the target yes, a flank run-up point beside it or a move no",
      PAD.direct(st, u, "E1.5", (110.0, 160.0)) and not PAD.direct(st, u, "E1.5", (155.0, 160.0))
      and PA.route(ex, u, m, (110.0, 160.0), "E1.5", st, [x for x in st["units"] if x["side"] == "E"], move=True)
      is not None)


# --- B. the tactician side (mark) -------------------------------------------------------------------------------------
def tactician(logs):
    tac = T.Tactician(DB, log=logs.append)
    tac.anchor, tac.face = (0.0, 0.0), (0.0, 300.0)
    tac.notes = {}
    return tac


def foes(st):
    return [x for x in st["units"] if x["side"] == "E"]


logs = []
tac = tactician(logs)
st = scene(286, units(), {"lh1_line": ["A1.4", "A1.5", "A1.6"]})
check("in_front: E1.5 is 8 m beside A1.5's lane and 58 m ahead",
      PAD.in_front(tac, st["by_id"]["A1.5"], st["by_id"]["E1.5"]) == (8.0, 58.0),
      PAD.in_front(tac, st["by_id"]["A1.5"], st["by_id"]["E1.5"]))
far = unit("E1.9", "inf", 170, 160)
back = unit("E1.9", "inf", 100, 60)
check("in_front: 68 m beside (over its half width 61) or behind it: not in front",
      PAD.in_front(tac, st["by_id"]["A1.5"], far) is None and PAD.in_front(tac, st["by_id"]["A1.5"], back) is None)
G = [att("A1.5", "E1.5"), att("A1.4", "E1.5"), att("A1.8", "E1.5", name="Pair A1.8")]
PAD.mark(tac, st, G, foes(st))
check("mark: the LH1 member A1.5 on E1.5 straight ahead is marked; A1.4 (E1.5 110 m beside) and A1.8 (no line "
      "member) are not", st.get("pa2_direct") == {"A1.5": "E1.5"}, st.get("pa2_direct"))
line = [x for x in logs if x.startswith("PA2: ")]
check("log 'PA2: A1.5 on E1.5: line member, direct path (8 m beside its lane, 58 m ahead)'",
      line == ["PA2: A1.5 on E1.5: line member, direct path (8 m beside its lane, 58 m ahead)"], line)
st2 = scene(287, units(), {"lh1_line": ["A1.4", "A1.5", "A1.6"]})
PAD.mark(tac, st2, G, foes(st2))
st3 = scene(317, units(), {"lh1_line": ["A1.4", "A1.5", "A1.6"]})
PAD.mark(tac, st3, G, foes(st3))
check("the same line once per %d s (not one tick later, again after 31 s)" % PAD.PA2_SAY_S,
      len([x for x in logs if x.startswith("PA2: ")]) == 2 and st2.get("pa2_direct") == {"A1.5": "E1.5"}, logs)

us = units()
us[6]["routing"] = True
st = scene(290, us, {"lh1_line": ["A1.5"]})
PAD.mark(tac, st, [att("A1.5", "E1.5")], foes(st))
st4 = scene(290, units(), {"lh1_line": ["A1.5"]})
PAD.mark(tac, st4, [att("A1.5", "E1.5", keep_range_m=120)], foes(st4))
st5 = scene(290, units(), {"lh1_line": ["A1.5"]})
PAD.mark(tac, st5, [{"name": "Line 1 LH1 A1.5", "units": ["A1.5"], "task": "move", "to": [110, 160]}], foes(st5))
check("no mark for a routing target, a keep_range attack or a move",
      "pa2_direct" not in st and "pa2_direct" not in st4 and "pa2_direct" not in st5, (st.get("pa2_direct"),
                                                                                      st4.get("pa2_direct")))
st = scene(291, units())
check("no closed line (no lh1_line, no fresh PKW1 block): no mark", (PAD.mark(tac, st, G, foes(st)) or
                                                                      "pa2_direct" not in st))
tac._pkw1 = {"mt": 291, "phal": ["A1.5"]}
st = scene(291, units())
PAD.mark(tac, st, G, foes(st))
check("a PKW1 phalanx block member counts as a line member (no LH1 line)",
      PKW.PKW1_ON and st.get("pa2_direct") == {"A1.5": "E1.5"}, st.get("pa2_direct"))
PAD.PA2_ON = False
st = scene(292, units(), {"lh1_line": ["A1.5"], "pa2_direct": {"A1.5": "E1.5"}})
PAD.mark(tac, st, G, foes(st))
PAD.PA2_ON = True
check("switch off: no mark, a stale one is removed", "pa2_direct" not in st, st.get("pa2_direct"))
logs2 = []
bad = tactician(logs2)
st = scene(293, units(), {"lh1_line": ["A1.5"]})
PAD.mark(bad, st, G + [None], foes(st))   # a broken group: the pass fails after the mark of A1.5
PAD.mark(bad, scene(294, units(), {"lh1_line": ["A1.5"]}), G + [None], foes(st))
check("an error never raises: no mark this tick, one 'PA2: error' line",
      "pa2_direct" not in st and len([x for x in logs2 if x.startswith("PA2: error")]) == 1, (st.get("pa2_direct"),
                                                                                             logs2))

src = inspect.getsource(T.Tactician.step)
check("hooks: Tactician.step marks after VIS1c (PAD.PA2_ON), twai_patharound._route asks PAD.direct",
      src.index("PAD.mark(self, st, groups, foes)") > src.index("SF.apply(self, st, groups)")
      and "PAD.direct(st, u, tid, goal)" in inspect.getsource(PA._route))

# --- C. the simulator: test_twai_iv3 scene 2 with WS1 off (the RT1 finding) ----------------------------------------
PROBE = r'''
import sys, json
sys.path.insert(0, %r)
import twai_scene as S
import twai_patharound as PA
import twai_linedirect as PAD
PAD.PA2_ON = %s
# PKW2 (30.11.: the block walks at its slowest pace, no line member reaches an attack in this window) and ALN1 (30.11.:
# A1.5's lone attack 58 m ahead of the line is stopped 40 m ahead before PA1 routes it) change this scene: pinned off
import twai_marchline as MLN, twai_alone as AL
MLN.PKW2_ON = AL.ALN1_ON = False
# WS1b (02.12.: a braced block member keeps its order until melee) changes this scene too: pinned off
import twai_brace as WS1BN
WS1BN.WS1B_ON = False
pts, seen, xs = [], set(), []
orig, mark = PA._route, PAD.mark
def route(ex, u, m, goal, tid, st, foes, move):
    r = orig(ex, u, m, goal, tid, st, foes, move)
    if u["id"] == "A1.5" and tid == "E1.5" and r not in (None, "hold"):
        pts.append(round(r[0]))
    return r
def mk(tac, st, groups, foes):
    mark(tac, st, groups, foes)
    seen.update("%%s>%%s" %% kv for kv in (st.get("pa2_direct") or {}).items())
    xs.append(st["by_id"]["A1.5"]["x"])
PA._route, PAD.mark = route, mk
with S.switches_off(S.resolve(["WS1_ON"])):
    S.run_scene(2)
print(json.dumps({"pts": pts, "seen": sorted(seen), "minx": round(min(xs)) if xs else None}))
'''
HERE = os.path.dirname(os.path.abspath(__file__))


def sim(on):
    env = dict(os.environ, PYTHONHASHSEED="0")
    out = subprocess.run([sys.executable, "-c", PROBE % (HERE, on)], capture_output=True, text=True, env=env,
                         cwd=HERE, timeout=600).stdout.strip().splitlines()
    return __import__("json").loads(out[-1]) if out else {"pts": None, "seen": [], "minx": None}


ON, OFF = sim(True), sim(False)
check("scene 2, WS1 off, PA2 off: A1.5 is sent round the whole enemy line (a PA1 point west of x -200, RT1)",
      OFF["pts"] and min(OFF["pts"]) < -200, OFF)
check("scene 2, WS1 off, PA2 on: line members marked, no PA1 point west of x 0 for A1.5 on E1.5, A1.5 never west "
      "of x 0 (it started at x 124)", ON["seen"] and all(x > 0 for x in ON["pts"]) and ON["minx"] > 0, ON)

print("\n%d checks, %d failed" % (21, len(fails)))
raise SystemExit(len(fails))
