"""test_twai_esc1.py - ESC1 (twai_escape.py, hook Tactician.step after WR1): never show the back to an enemy that is
faster or would reach contact before the unit has turned and run up to speed (owner 23.11., area card cavalry.18).
Synthetic states after game test 20261123_200448 (A1.5 javelin riders caught by a faster enemy rider on the run).
Positions in metres, types and speeds from twai_units.json. Start: python twai_dev/tests/test_twai_esc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_escape as ESC
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("GAR_Gre_Armed_Citizens", "inf"),
         "A1.4": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Gre_Royal_Cav", "cav"), "A1.7": ("3c_Cel_Celtic_Horsemen", "cav"),
         "A1.8": ("3c_Rom_Gladiators", "inf"),
         "E1.1": ("3c_Ala_Alani_Riders", "cav"), "E1.2": ("3c_Arm_Noble_Cataphracts", "cav"),
         "E1.3": ("3c_Rom_Roman_Levies", "inf"), "E1.4": ("CiG_Gallic_Bodyguard_Cav_Spear", "cav"),
         "E1.5": ("CiG_Rome_German_Auxiliary_Spear_Inf", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -300.0), (0.0, 200.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.phase, t.phase_since = "advance", 0
    return t


def scene(tick, us, phase="battle"):
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}, "pa1_field": True, "sv1_skirm": {"A1.5"}, "sv2_contact": set()}


def move(name, uid, to, run=True):
    return {"name": name, "units": [uid], "task": "move", "to": list(to), "shape": "free",
            "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "face": [to[0], to[1] - 100.0], "run": run}


def towards(e_now, target, speed, secs):
    """History of an enemy that comes at target with speed m/s: [(s ago, x, z)]."""
    dx, dz = target[0] - e_now[0], target[1] - e_now[1]
    n = (dx * dx + dz * dz) ** 0.5
    return [(s, e_now[0] - dx / n * speed * s, e_now[1] - dz / n * speed * s) for s in range(secs, -1, -1)]


def run(t, tick, us, groups, hist=None, phase="battle"):
    st = scene(tick, us, phase)
    t.tick, t.notes = tick, {}
    for uid, h in (hist or {}).items():
        t.poshist[uid] = [(tick - a, x, z) for a, x, z in h]
    gs = copy.deepcopy(groups)
    ESC.apply(t, st, gs, t.foes(st))
    return st, {x: g for g in gs for x in g["units"]}, gs


def esc(t, tick, us, uid, to, hist=None):
    st = scene(tick, us)
    for k, h in (hist or {}).items():
        t.poshist[k] = [(tick - a, x, z) for a, x, z in h]
    u = st["by_id"][uid]
    return ESC.can_escape(t, st, u, to, t.foes(st), t.own(st), tick)


ESC.ESC1_ON = True
print("--- 1. The shared test (can_escape)")
logs = []
t = tactician(logs)
r = esc(t, 100, [unit("A1.7", 0, 0), unit("E1.2", 0, 70)], "A1.7", (0, -150))
check("faster runner (7.5 vs 6.0 m/s, pursuer 70 m behind) escapes", r is not None and r[0] is True, r)
r = esc(t, 100, [unit("A1.7", 0, 0), unit("E1.2", 0, 30)], "A1.7", (0, -150))
check("faster runner caught while it turns and starts (pursuer 30 m behind): no run", r is not None and r[0] is False
      and "contact in" in r[2], r)
r = esc(t, 100, [unit("A1.7", 0, 0, bearing=180.0, moving=True), unit("E1.2", 0, 35)], "A1.7", (0, -150))
check("... already running that way (no GE3 turn or start loss): escapes at 35 m", r is not None and r[0] is True, r)
check("GE3 time loss: 2.5 s for a standing unit turning 180 deg, 0 when it runs that way, 0.75 + 1 s at 90 deg",
      ESC.loss(unit("A1.7", 0, 0), (0, -150)) == 2.5 and ESC.loss(unit("A1.7", 0, 0, bearing=180.0, moving=True),
                                                                   (0, -150)) == 0.0
      and abs(ESC.loss(unit("A1.7", 0, 0), (150, 0)) - 1.75) < 1e-9)
SPEAR_FAR, DEST_FAR = (0.0, -260.0), (0.0, -300.0)
r = esc(t, 100, [unit("A1.6", 0, 0), unit("E1.1", 0, 60), unit("A1.4", *SPEAR_FAR)], "A1.6", DEST_FAR)
check("slower runner (6.5 vs 7.5), own spears 260 m away: cannot escape", r is not None and r[0] is False
      and r[1]["id"] == "E1.1", r)
r = esc(t, 100, [unit("A1.6", 0, 0), unit("E1.1", 0, 60), unit("A1.4", 0, -60)], "A1.6", (0, -100))
check("slower runner, own spears 60 m away: reaches safety first, runs", r is not None and r[0] is True
      and "safe at A1.4" in r[2], r)
r = esc(t, 100, [unit("A1.5", 0, 0), unit("E1.4", 0, 70)], "A1.5", (0, -150))
check("rider pursued by an enemy rider as fast (7.0 vs 7.0), no safety: cannot escape (as fast or faster)",
      r is not None and r[0] is False and "faster" in r[2], r)
r = esc(t, 100, [unit("A1.8", 0, 0), unit("E1.3", 0, 50)], "A1.8", (0, -60),
        {"E1.3": towards((0.0, 50.0), (0.0, 0.0), 2.0, 4)})
check("foot pursued by closing foot as fast (3.2 vs 3.2): may run (foot: strictly faster)", r is not None
      and r[0] is True, r)
r = esc(t, 100, [unit("A1.7", 0, 0), unit("E1.3", 0, 20)], "A1.7", (0, -150))
check("rider in contact with foot (7.5 vs 3.2, 1.4 x faster): may leave", r is not None and r[0] is True
      and r[3] is True, r)
r = esc(t, 100, [unit("A1.7", 0, 0), unit("E1.2", 0, 20)], "A1.7", (0, -150))
check("rider in contact with a rider (7.5 vs 6.0, not 1.4 x faster): no run", r is not None and r[0] is False
      and r[3] is True, r)

print("--- 2. The pass after WR1 (apply)")
logs = []
t = tactician(logs)
US = [unit("A1.5", 0, 0, men=55, ammo=40.0), unit("E1.1", 0, 49), unit("A1.4", 0, -400), unit("A1.3", 80, 0),
      unit("A1.8", 150, 0)]
GS = [move("Escape SV1 A1.5", "A1.5", (0.0, -440.0))]
st, gof, gs = run(t, 100, US, GS)
g = gof.get("A1.5") or {}
check("SV1 evade from a faster rider 49 m away, spears 400 m away: counter-charge, skirmish off (SV2 contact flag)",
      g.get("name") == "ESC1 A1.5 counter" and g.get("task") == "attack" and g.get("target") == "E1.1"
      and g.get("run") is True and "A1.5" in st["sv2_contact"] and "A1.5" not in st["sv1_skirm"],
      (g, st["sv2_contact"], st["sv1_skirm"]))
st, gof, gs = run(t, 101, US, GS)
n_log = len([x for x in logs if x.startswith("ESC1: A1.5 cannot escape E1.1")])
check("one ESC1 log line over two ticks (decision change only)", n_log == 1, logs)
US2 = [dict(u, z=95.0) if u["id"] == "E1.1" else u for u in US]
st, gof, gs = run(t, 102, US2, GS)
check("hold: pursuer drops back to 95 m (no closing reading) within ESC1_HOLD_S: counter stays",
      (gof.get("A1.5") or {}).get("name") == "ESC1 A1.5 counter", gof.get("A1.5"))
st, gof, gs = run(t, 106, US2, GS)
check("after the hold: no pursuer behind the run, the evade stays", (gof.get("A1.5") or {}).get("name")
      == "Escape SV1 A1.5" and any(x.startswith("ESC1: A1.5 free of E1.1") for x in logs), logs[-2:])

logs = []
t = tactician(logs)
US = [unit("A1.6", 0, 0), unit("E1.1", 0, 60), unit("A1.4", 0, -60)]
st, gof, gs = run(t, 100, US, [move("Hammer left waits", "A1.6", (-150.0, -100.0), False)])
g = gof.get("A1.6") or {}
US = [unit("A1.6", 0, -100, bearing=180.0, moving=True), unit("E1.1", 0, 20), unit("A1.4", 0, -60)]
st, gof, gs = run(t, 101, US, [move("Hammer left waits", "A1.6", (-150.0, -160.0), False)],
                  {"E1.1": towards((0.0, 20.0), (0.0, -100.0), 5.0, 4)})
g2 = gof.get("A1.6") or {}
check("slower rider, unsafe slot, own spears 60 m away: runs behind the spears instead (cavalry.14), then stays there",
      g.get("name") == "ESC1 A1.6 to spears" and g.get("task") == "move" and g.get("to") == [0.0, -100.0]
      and g.get("run") is True and any("runs to own spears A1.4 instead" in x for x in logs)
      and g2.get("name") == "ESC1 A1.6 to spears" and g2.get("to") == [0.0, -100.0], (g, g2, logs[-2:]))

logs = []
t = tactician(logs)
LINE = {"name": "Line 2", "units": ["A1.3", "A1.8"], "task": "move", "to": [75.0, -100.0], "shape": "line",
        "face": [75.0, 200.0], "run": False}
US = [unit("A1.3", 0, 0), unit("A1.8", 150, 0), unit("E1.2", 0, 70), unit("A1.4", 300, -400)]
st, gof, gs = run(t, 100, US, [LINE])
g3, g8 = gof.get("A1.3") or {}, gof.get("A1.8") or {}
check("foot moving back from a faster rider 70 m away: stands and faces it (halt)", g3.get("name") == "ESC1 A1.3 faces"
      and g3.get("task") == "halt" and g3.get("face") == [0.0, 70.0], g3)
check("... the other line unit (rider 160 m away) keeps its line group", g8.get("name") == "Line 2"
      and g8.get("units") == ["A1.8"], g8)
US = [unit("A1.3", 0, 0), unit("E1.3", 0, 18), unit("E1.2", 0, 70)]
st, gof, gs = run(t, 110, US, [move("Line 2", "A1.3", (0.0, -100.0), False)])
check("foot in melee contact: left to NR1 (group unchanged)", (gof.get("A1.3") or {}).get("name") == "Line 2",
      gof.get("A1.3"))

logs = []
t = tactician(logs)
US = [unit("A1.7", 0, 0), unit("E1.2", 0, 70)]
st, gof, gs = run(t, 100, US, [move("Hammer right waits", "A1.7", (0.0, -150.0))])
check("faster rider: the run stays (log ESC1: may run)", (gof.get("A1.7") or {}).get("name") == "Hammer right waits"
      and any(x.startswith("ESC1: A1.7 may run from E1.2") for x in logs), logs)

res = []
for face in (180.0, 0.0):   # E1.5 (spear foot, 4.0 m/s) 30 m away, closing: its front to the rider, then its back
    logs = []
    t = tactician(logs)
    US = [unit("A1.6", 0, 0), unit("E1.5", 0, 30, bearing=face)]
    st, gof, gs = run(t, 100, US, [move("Hammer left waits", "A1.6", (0.0, -150.0))],
                      {"E1.5": towards((0.0, 30.0), (0.0, 0.0), 3.0, 4)})
    res.append(((gof.get("A1.6") or {}).get("name"), any("no counter into the braced front of E1.5" in x for x in logs)))
check("caught during the turn by spear foot: no counter into its braced front (I4, the run stays); from behind: counter",
      res == [("Hammer left waits", True), ("ESC1 A1.6 counter", False)], res)

print("--- 3. Left alone: hard exits, general, CH1 break off, switch off")
logs = []
t = tactician(logs)
US = [unit("A1.5", 0, 0, ammo=40.0), unit("A1.6", 40, 0), unit("A1.1", -40, 0), unit("A1.7", 80, 0),
      unit("E1.1", 0, 49), unit("E1.4", 40, 49), unit("A1.4", 0, -400)]
HARD = [move("Retreat A1.5", "A1.5", (0.0, -300.0)), move("CH1 A1.6 breaks off", "A1.6", (40.0, -300.0)),
        move("General A1.1", "A1.1", (-40.0, -300.0)), {"name": "Withdraw A1.7", "units": ["A1.7"], "task": "withdraw"}]
st, gof, gs = run(t, 100, US, HARD)
check("retreat, a CH1 break off (BK1 judges it), the general (GE1/GE2) and withdraw are not touched", gs == HARD, gs)
CTRL = [move("Wait A1.5", "A1.5", (0.0, -300.0)), move("Wait A1.6", "A1.6", (40.0, -300.0)),
        move("General A1.1", "A1.1", (-40.0, -300.0))]
st, gof, gs = run(t, 100, US, CTRL)
check("control: the same runs under other names become counter-charges, the general still not",
      gof["A1.5"]["name"] == "ESC1 A1.5 counter" and gof["A1.6"]["name"] == "ESC1 A1.6 counter"
      and gof["A1.1"]["name"] == "General A1.1", gs)
HOPE = [move("Hopeless cav A1.5", "A1.5", (0.0, -300.0)), move("Escape SV1 A1.6", "A1.6", (40.0, -300.0))]
t.hopeless = True
st, gof, gs = run(t, 101, US, HOPE)
t.hopeless = False
st2, gof2, gs2 = run(t, 102, US, [move("Escape SV1 A1.6", "A1.6", (40.0, -300.0))], phase="deploy")
check("hopeless battle (R2) and deployment: nothing changes", gs == HOPE
      and gof2["A1.6"]["name"] == "Escape SV1 A1.6", (gs, gof2))
ESC.ESC1_ON = False
SV = [move("Escape SV1 A1.5", "A1.5", (0.0, -440.0)), move("Line 2", "A1.6", (40.0, -300.0))]
n0 = len(logs)
st, gof, gs = run(t, 103, US, SV)
check("switch off: the groups exactly as before, no ESC1 line", gs == SV
      and not [x for x in logs[n0:] if x.startswith("ESC1")], (gs, logs[n0:]))
ESC.ESC1_ON = True
st, gof, gs = run(t, 104, US, SV)
check("switch on again: the same runs become counter-charges", gof["A1.5"]["name"] == "ESC1 A1.5 counter"
      and gof["A1.6"]["name"] == "ESC1 A1.6 counter", gs)

if fails:
    print("RESULT esc1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT esc1: OK (0 errors)")
