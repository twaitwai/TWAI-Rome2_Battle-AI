"""test_twai_sn5a.py - SN5a: street cavalry in the siege defence during the fall back (twai_cavdefence.py). Real city
model of Brundisium (settlement_greek_ports/greek_port_a, small). Scenes: session 20261113_012904 01:48:21 (Claude's
directive A1.2 attack E1.9, a spear at the square, kept over the fall back), 20261113_123518 12:54:16 (directive A1.2
attack E1.2, a free pike 190 m away) and 13:00:28 (SN3a strike into the front of E1.7 at the square), plus the SN3a
scene 19:30 of 20261112_190916 for the fall back reset. Start: python twai_dev\\tests\\test_twai_sn5a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_cavdefence as CD
import twai_paths as P
import twai_stadt as S
import twai_streetcav as SC
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
fails, N = [], [0]
CAV, HOP, MIL, PRI, HAS, TRI, SWO, BOW, EQU = (
    "AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia", "Rom_Principes_Early_Allied",
    "Rom_Hastati", "Rom_Triarii", "MERC_Ita_Mercenary_Swordsmen", "GAR_Gre_Local_Archers", "Rom_Equites")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def bear(p, q):
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1]))


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": b, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")


def defender(units):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, 50), {})
    return td, log


def claude(uid, tid):
    return {"name": "Claude: %s" % uid, "units": [uid], "task": "attack", "target": tid, "run": True,
            "on_target_lost": "halt"}


def gate(td, units, tick, groups):
    st = mkst(units, tick)
    return CD.gate(td, st, [u for u in st["units"] if u["side"] == "E"], [dict(g) for g in groups], set())


def of(gs, uid):
    return next((g for g in gs if uid in g["units"]), None)


SQUARE_FB = {"line": None, "since": 0, "rear": None, "rear_t": None, "n": 3}
LINE1 = {"line": {"pt": [-41.0, 78.0], "face": [-80.0, 90.0], "width": 34.0}, "since": 0, "rear": None, "rear_t": None,
         "n": 1}

check("switch CD_ON is on (owner 16.11.: on for the game test G-SN5a)", CD.CD_ON is True)
CD.CD_ON = False                                         # the switch-off checks below

# ---------------------------------------------------------------- switch off: unchanged
A12 = un("A1.2", CAV, 85, 37, 47, kind="cav")
A13, A16 = un("A1.3", HOP, -85, 90), un("A1.6", MIL, -38, 80)
E14 = un("E1.4", PRI, -71, 84, b=bear((-71, 84), (-85, 90)))
SCENE = [GEN, A12, A13, A16, E14]
td, log = defender(SCENE)
g0 = [claude("A1.2", "E1.4")]
st = mkst(SCENE, 60)
check("switch off: the gate returns the groups unchanged (same object)",
      CD.gate(td, st, [u for u in st["units"] if u["side"] == "E"], g0, set()) is g0)
gs = SC.groups(td, mkst(SCENE, 60), [E14], [], set())
check("switch off: SN3a rides at once to the rear of E1.4 as before (no pin wait)",
      of(gs, "A1.2") is not None and any("Street cav: A1.2 rides" in s for s in log), log[-3:])

CD.CD_ON = True
# ---------------------------------------------------------------- C: the gate, session scenes
print("--- C: gate against frontal charges from other sources")
A13b, A14b = un("A1.13", BOW, 123, 40, 103), un("A1.14", BOW, 124, 40, 121)
E19 = un("E1.9", HAS, 103, 35, 104, b=bear((103, 35), (123, 40)))
R12 = un("A1.2", CAV, 128, 66, 46, kind="cav")
U1 = [GEN, R12, A13b, A14b, E19]
td, log = defender(U1)
td.fb = dict(SQUARE_FB)
n0 = len(log)
for t in range(100, 107):
    gs = gate(td, U1, t, [claude("A1.2", "E1.9")])
g = of(gs, "A1.2")
L = log[n0:]
check("012904 01:48:21: Claude's 'A1.2 attack E1.9' (spear at the square, faces the archers) is no attack any more",
      g is not None and g["task"] in ("move", "halt") and not any(x.get("task") == "attack" and "A1.2" in x["units"]
                                                                  for x in gs), gs)
check("... log: Street cav: A1.2 frontal attack on E1.9 blocked (spear ...), lurks at knot N",
      any(s.startswith("Street cav: A1.2 frontal attack on E1.9 blocked (spear") and "lurks at knot" in s for s in L), L)
check("... after 5 s pinned the reason is its front (37 deg), logged at most every 10 s",
      td.notes.get("A1.2", "").startswith("Street cav: no frontal charge on E1.9 (spear front") and
      sum("frontal attack on E1.9" in s for s in L) == 1, (td.notes.get("A1.2"), L))
kn = CD._mem(td)["spot"]["A1.2"]
check("square is the front: the lurk knot lies away from the enemy, no enemy within 60 m of it",
      kn[0] is not None and (kn[0][0] - 136) * (136 - 103) + (kn[0][1] - 37) * (37 - 35) > 0 and
      math.hypot(kn[0][0] - 103, kn[0][1] - 35) > 60, kn)

R12b = un("A1.2", CAV, 62, 53, 47, kind="cav")
E12 = un("E1.2", TRI, -126, 64, 110, b=90.0)
E15 = un("E1.5", PRI, -89, 97, 89)
U2 = [GEN, R12b, un("A1.3", HOP, -80, 90), E12, E15]
td, log = defender(U2)
td.fb = dict(LINE1)
n0 = len(log)
gs = gate(td, U2, 100, [claude("A1.2", "E1.2")])
g = of(gs, "A1.2")
check("123518 12:54:16: Claude's 'A1.2 attack E1.2' (free pike, 190 m): blocked (free spear), lurks behind the line",
      g is not None and g["task"] == "move" and any("Street cav: A1.2 frontal attack on E1.2 blocked (free spear), "
                                                    "lurks at knot" in s for s in log[n0:]), (g, log[n0:]))
p = g.get("to") or [0, 0]
check("... the lurk knot is behind the fall back line (nearer the square than the passage at (-41, 78))",
      math.hypot(p[0] - 136, p[1] - 37) <= math.hypot(-41 - 136, 78 - 37), p)

# ---------------------------------------------------------------- C: exceptions
E3 = un("E1.3", BOW, 60, 0, 100)
td, log = defender([GEN, R12b, E3])
gs = gate(td, [GEN, R12b, E3], 100, [claude("A1.2", "E1.3")])
check("missile target, no enemy spear within 40 m: the attack stays", of(gs, "A1.2")["task"] == "attack", gs)
E7 = un("E1.7", PRI, 60, -30, 100, b=0.0)
gs = gate(td, [GEN, R12b, E3, E7], 101, [claude("A1.2", "E1.3")])
check("missile target with a free enemy spear 30 m beside it: blocked",
      of(gs, "A1.2")["task"] != "attack" and any("blocked (free spear E1.7 within 40 m" in s for s in log), log[-2:])
EG = un("E1.1", EQU, 70, 20, 60, kind="cav")
EG["general"] = True
gs = gate(td, [GEN, R12b, EG], 102, [claude("A1.2", "E1.1")])
gs2 = gate(td, [GEN, R12b, EG, un("A1.5", HOP, 75, 0)], 103, [claude("A1.2", "E1.1")])
check("enemy general: free blocked, engaged (own foot within 30 m) the attack stays",
      of(gs, "A1.2")["task"] != "attack" and of(gs2, "A1.2")["task"] == "attack", (gs, gs2))
ER = dict(E7, routing=True)
gsr = gate(td, [GEN, R12b, ER], 104, [claude("A1.2", "E1.7")])
ES = un("E1.6", SWO, 60, 20, 100, b=bear((60, 20), (60, 0)))
PIN = un("A1.5", HOP, 60, 0)
gs = gate(td, [GEN, R12b, ES, PIN], 105, [claude("A1.2", "E1.6")])
FR = un("A1.2", CAV, 60, -40, 47, kind="cav")
gs2 = gate(td, [GEN, FR, ES, PIN], 106, [claude("A1.2", "E1.6")])
check("pinned swordsmen: from the rear the attack stays, from its front (behind its pinner) blocked",
      of(gs, "A1.2")["task"] == "attack" and of(gs2, "A1.2")["task"] != "attack", (gs, gs2))
FB = {"name": "Fall back A1.2", "units": ["A1.2"], "task": "move", "to": [100, 40], "engage_within_m": 30}
FF = {"name": "Fall back A1.5", "units": ["A1.5"], "task": "move", "to": [60, 0], "engage_within_m": 25}
gs = gate(td, [GEN, R12b, PIN, ES], 107, [FB, FF])
check("a rider's fall back move loses engage_within_m (no executor charge), the foot keeps it",
      "engage_within_m" not in of(gs, "A1.2") and of(gs, "A1.5").get("engage_within_m") == 25, gs)
SCG = {"name": "Street cav A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.6"}
GG = {"name": "Claude: A1.1", "units": ["A1.1"], "task": "attack", "target": "E1.6"}
gs = gate(td, [GEN, FR, ES, PIN], 108, [SCG, GG])
check("exempt: the SN3a group (own approach check) and the general are not gated",
      of(gs, "A1.2") == SCG and of(gs, "A1.1")["task"] == "attack", gs)
NEAR = un("A1.2", CAV, 60, 38, 47, kind="cav")
gs = gate(td, [GEN, NEAR, ES, PIN], 109, [claude("A1.2", "E1.6")])
td.sally = {"A1.2"}
gss = gate(td, [GEN, R12b, E12], 110, [claude("A1.2", "E1.2")])
td.sally = set()
check("a routing target, a rider already in melee (enemy within 25 m) or on a sally (SN5b): the attack stays",
      of(gsr, "A1.2")["task"] == "attack" and of(gs, "A1.2")["task"] == "attack" and
      of(gss, "A1.2")["task"] == "attack", (gsr, gs, gss))

# ---------------------------------------------------------------- C: through Tactician.siege_finish
td, log = defender(U1)
st = mkst(U1, 120)
plan, _ = td.siege_finish(st, [u for u in st["units"] if u["side"] == "E"], [claude("A1.2", "E1.9")], {"A1.2"})
g = of(plan["groups"], "A1.2")
check("hook in Tactician.siege_finish: the directive group of A1.2 on E1.9 leaves as a lurk, not an attack",
      g is not None and g["task"] != "attack" and any("frontal attack on E1.9 blocked" in s for s in log), g)

# ---------------------------------------------------------------- B: SN3a final approach, fight charge, lurk
print("--- B: SN4b on SN3a riders")
E17 = un("E1.7", PRI, 124, 30, 143, b=0.0)
A116 = un("A1.16", BOW, 126, 40, 41)
R = un("A1.2", CAV, 124, 91, 43, kind="cav")
U3 = [GEN, R, A116, E17]
td, log = defender(U3)
m = SC._mem(td)
m["rec"].clear()
m["walker"].start("A1.2", "E1.7", [(124.0, 91.0)], 130)
m["rec"]["A1.2"] = {"ph": "ride", "tid": "E1.7", "pin": "A1.16", "knots": [(124.0, 91.0)], "k": 0, "t": 130,
                    "men0": 43, "cyc": 1, "hit": None, "start": (150.0, 96.0)}
n0 = len(log)
st = mkst(U3, 130)
gs = SC.groups(td, st, [E17], [], set())
g = of(gs, "A1.2")
check("123518 13:00:28: at the end of its way 61 m before the front of E1.7: no attack, a move or halt; log: Street "
      "cav: A1.2 final approach to E1.7: front (0 deg)", g is not None and g["task"] != "attack" and any(
          s.startswith("Street cav: A1.2 final approach to E1.7: front (0 deg)") for s in log[n0:]), (g, log[n0:]))
r = m["rec"]["A1.2"]
r["ph"] = "fight"
F1 = dict(R, x=124.0, z=70.0)
g = of(SC.groups(td, mkst([GEN, F1, A116, E17], 131), [E17], [], set()), "A1.2")
F2 = dict(R, x=124.0, z=-10.0)
r.pop("ca", None)
g2 = of(SC.groups(td, mkst([GEN, F2, A116, E17], 132), [E17], [], set()), "A1.2")
check("fight phase: a charge 40 m before its front goes round (no attack), from its rear the attack",
      g is not None and g["task"] != "attack" and g2 is not None and g2["task"] == "attack", (g, g2))
m["rec"]["A1.2"] = {"ph": "ride", "tid": "E1.7", "pin": "A1.16", "knots": [(139.0, 118.0), (124.0, 91.0)], "k": 1,
                    "t": 133, "men0": 43, "cyc": 1, "hit": None, "start": (150.0, 96.0)}
n0 = len(log)
U4 = [GEN, dict(R, x=135.0, z=110.0), A116, E17]
st = mkst(U4, 133)
g = CD.lurk_start(td, st, m, st["by_id"]["A1.2"], m["rec"]["A1.2"])
check("SN4 dropped the way: the rider lurks at its last knot (n23) instead of the old orders; next route in 20 s",
      g["task"] == "move" and "A1.2" not in m["rec"] and m["bad"]["A1.2"] == 153 and any(
          s.startswith("Street cav: A1.2 lurks at knot 23: its way to E1.7 was dropped") for s in log[n0:]),
      (g, log[n0:]))
g = of(SC.groups(td, mkst(U4, 140), [E17], [], set()), "A1.2")
check("... while it lurks SN3a gives the hold at that knot (not the old orders)",
      g is not None and g["task"] == "move" and g["to"] == [139.0, 118.0], g)

# ---------------------------------------------------------------- A and D: fall back reset, targets near the front
print("--- A/D: fall back reset, suitability")
td, log = defender(SCENE)
SC._mem(td)["rec"].clear()
for t in range(60, 65):
    gs = SC.groups(td, mkst(SCENE, t), [E14], [], set())
check("D: E1.4 (spear) pinned only a few seconds: no ride yet; log: Street cav: E1.4 not a cavalry target yet: pinned "
      "only 0 s", "A1.2" not in SC._mem(td)["rec"] and "Street cav: E1.4 not a cavalry target yet: pinned only 0 s" in log,
      log[-3:])
gs = SC.groups(td, mkst(SCENE, 66), [E14], [], set())
check("... after 5 s pinned and still: SN3a rides to its rear", SC._mem(td)["rec"].get("A1.2", {}).get("tid") == "E1.4",
      log[-2:])
td.fb = dict(LINE1)
n0 = len(log)
gs = SC.groups(td, mkst(SCENE, 67), [E14], [], set())
L = log[n0:]
check("A: fall back to district 1: log 'Street cav: fall back to district 1 (the passage at (-41, 78)): A1.2 re-plans "
      "(old target E1.4 dropped)', then a new ride the same tick", any(
          s == "Street cav: fall back to district 1 (the passage at (-41, 78)): A1.2 re-plans (old target E1.4 dropped)"
          for s in L) and any("Street cav: A1.2 rides" in s for s in L), L)
m = SC._mem(td)
m["bad"]["A1.2"] = 200
td.fb = dict(SQUARE_FB, n=2)
n0 = len(log)
gs = SC.groups(td, mkst(SCENE, 68), [E14], [], set())
L = log[n0:]
check("A: fall back to the square (district 2): ride and retry block dropped, E1.4 (217 m from the square) is no "
      "target any more", any("fall back to district 2 (the square): A1.2 re-plans (old target E1.4 dropped)" in s
                             for s in L) and "A1.2" not in m["rec"] and m["bad"].get("A1.2", -1) <= 68 and
      not any("rides" in s for s in L), L)

CD.CD_ON = False
print("%d of %d checks failed (SN5a)" % (len(fails), N[0]) if fails else "ALL PASS (SN5a, %d checks)" % N[0])
sys.exit(len(fails))
