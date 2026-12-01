"""test_twai_wg1.py - WG1: wedge on well before the charge, kept through the cycle, off when the cycle has ended
(twai_wedge.py, hook in Tactician.abilities). Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_wg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_wedge as WG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.4": ("3c_Rom_Equites_Catafractarii", "cav"),
         "A1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"),
         "E1.2": ("3c_Ala_Alani_Axemen", "inf")}
WEDGE = "form_flying_wedge"


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.4": "hammer_left", "A1.5": "hammer_right"}
    t.phase = "engage"
    t.phase_since = 0
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def attack(uid, target):
    return {"name": "x", "units": [uid], "task": "attack", "target": target, "run": True}


def move(uid, name="x"):
    return {"name": "%s %s" % (name, uid), "units": [uid], "task": "move", "to": [0.0, 0.0], "run": True}


def run(t, tick, pos, groups):
    st = scene(tick, pos)
    out = [l for l in t.abilities(st, groups, t.foes(st)) if WEDGE in l]
    return out


def wg(logs, word):
    return [l for l in logs if l.startswith("WG1:") and word in l]


print("--- 1. on before the charge at range, no switch in the last stretch")
logs = []
t = tactician(logs)
o0 = run(t, 0, {"A1.4": (0, 0), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("wedge on at 200 m when the charge is planned", o0 == ["o=A1.4,ability,%s" % WEDGE], o0)
check("log names the target and the distance", any("A1.4 wedge on: charge on E1.1 planned, 200 m out" in l
                                                     for l in logs), logs[-3:])
last = []
for k, z in enumerate((150, 120, 90, 70, 50, 35, 20, 10, 5)):
    last += run(t, 10 + k * 2, {"A1.4": (0, z), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("no switch on the approach and the last 40 m", last == [], last)
check("state: on with the reason", (WG.state(t, "A1.4") or (0,))[0] is True, WG.state(t, "A1.4"))

print("--- 2. stays on through pull out and run-up of a cycle")
cyc = []
t._f5 = {"out": {"A1.4": {"why": "time", "to": (0, 100), "face": (0, 200), "t0": 30}}, "c": {}, "f": {}, "ret": {}}
for k, z in enumerate((180, 160, 140, 120, 100)):
    cyc += run(t, 30 + k * 2, {"A1.4": (0, z), "E1.1": (0, 200)}, [move("A1.4", "F5 out")])
check("F5 ride out keeps the wedge on", cyc == [], cyc)
t._f5 = {"out": {}, "c": {}, "f": {}, "ret": {}}
for k, z in enumerate((110, 140, 170, 190, 198)):
    cyc += run(t, 42 + k * 2, {"A1.4": (0, z), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("run-up and charge again: still on", cyc == [] and t.ability_on.get("A1.4") == WEDGE, cyc)
cyc += run(t, 54, {"A1.4": (0, 150), "E1.1": (0, 200)}, [move("A1.4", "SP2 wait")])
cyc += run(t, 56, {"A1.4": (0, 150), "E1.1": (0, 200)}, [move("A1.4")])
cyc += run(t, 58, {"A1.4": (0, 120), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("SP2 wait and one tick without a task do not flicker", cyc == [], cyc)

print("--- 3. hammer wait, off after the cycle ends")
hw = []
for tick in range(60, 118):
    hw += run(t, tick, {"A1.4": (0, 120), "E1.1": (0, 200)}, [move("A1.4")])
check("hammer waiting for a side over 20 s keeps the wedge (SP1 wait)", hw == [], hw)
hw += run(t, 118, {"A1.4": (0, 120), "E1.1": (0, 200)}, [move("A1.4")])
check("hammer wait ends 60 s after its last charge: off", len(hw) == 1, hw)
logs = []
t = tactician(logs)
t.roles["A1.4"] = "line2"
run(t, 0, {"A1.4": (0, 0), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
off = []
for tick in range(1, 20):
    off += run(t, tick, {"A1.4": (0, 50), "E1.1": (0, 200)}, [move("A1.4")])
check("no off before 20 s without an attack", off == [], off)
off += run(t, 20, {"A1.4": (0, 50), "E1.1": (0, 200)}, [move("A1.4")])
check("off once 20 s passed without an attack", off == ["o=A1.4,ability,%s" % WEDGE], off)
check("off log gives the reason", any("A1.4 wedge off: cycle ended, no attack for 20 s" in l for l in logs), wg(logs, "off"))

print("--- 4. minimum hold of 10 s")
logs = []
t = tactician(logs)
run(t, 0, {"A1.4": (0, 0), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
early = []
for tick in range(7, 10):
    early += run(t, tick, {"A1.4": (0, -300), "E1.1": (0, 200)}, [move("A1.4")])
check("no off inside the hold even far from enemies", early == [], early)
o10 = run(t, 10, {"A1.4": (0, -300), "E1.1": (0, 200)}, [move("A1.4")])
check("plain move far from enemies: off right after the hold", len(o10) == 1, o10)
check("off reason: no attack planned", wg(logs, "no attack planned"), wg(logs, "off"))
back = []
for tick in range(11, 20):
    back += run(t, tick, {"A1.4": (0, 0), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("no new on inside the hold after an off", back == [], back)
o20 = run(t, 20, {"A1.4": (0, 0), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("new charge after the hold: on again", len(o20) == 1, o20)

print("--- 5. close start, other units")
logs = []
t = tactician(logs)
near = []
for tick, z in ((0, 140), (2, 160), (4, 175)):
    near += run(t, tick, {"A1.4": (0, z), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("attack begun 60 m out: no wedge in the last stretch", near == [], near)
g1 = run(t, 0, {"A1.1": (0, 0), "E1.1": (0, 150)}, [attack("A1.1", "E1.1")])
check("general with the wedge: on at 150 m", g1 == ["o=A1.1,ability,%s" % WEDGE], g1)
far = run(t, 0, {"A1.4": (0, -400), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
check("attack 600 m away: the wedge waits", far == [], far)
logs2 = []
t2 = tactician(logs2)
nw = run(t2, 0, {"A1.5": (0, 0), "E1.1": (0, 150)}, [attack("A1.5", "E1.1")])
check("unit without the ability untouched", nw == [] and not wg(logs2, "A1.5") and WG.state(t2, "A1.5") is None, nw)

print("--- 6. switch off: the old behaviour")
WG.WG1_ON = False
try:
    logs = []
    t = tactician(logs)
    a = run(t, 0, {"A1.4": (0, 0), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
    b = run(t, 7, {"A1.4": (0, 50), "E1.1": (0, 200)}, [move("A1.4")])
    c = run(t, 14, {"A1.4": (0, 140), "E1.1": (0, 200)}, [attack("A1.4", "E1.1")])
    check("old rule: on at 200 m, off on a move, on at 60 m", len(a) == 1 and len(b) == 1 and len(c) == 1, (a, b, c))
    check("no WG1 log and no WG1 state with the switch off", not wg(logs, "") and WG.state(t, "A1.4") is None)
finally:
    WG.WG1_ON = True

print("--- %d checks failed" % len(fails))
raise SystemExit(len(fails))
