# -*- coding: utf-8 -*-
"""Z13v: siege attack side checked against the record battle G13r (session 20261106_202800). TWAI's side A = the Roman
army that the game AI led in record mode (towers A1.2, A1.3, A1.4 7 m wide, ram A1.6 9 m wide), E = the owner's
Epirus defenders. The replay is open loop (the units moved as the game AI ordered, not as TWAI orders), so the checks
that a unit "does not move" are switched off; everything else is what TWAI would have ordered from the real state.
Needs the Brundisium map (twai_karten, environment variable TWAI_GAME) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13v.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod   # twai_startplan._T looks the tactician module up by name
    spec.loader.exec_module(mod)
    return mod


import twai_paths as P   # noqa: E402
import twai_siege as SG  # noqa: E402

T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13v")
for _k in ("SIEGE_WALL_DOWN_ON",):   # Z13z6 default off here (checked in test_twai_z13z6.py)
    if hasattr(T, _k):
        setattr(T, _k, False)
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13v")
SG.ATT_RAM_HANDS_OFF, SG.ATT_OCCUPY_HELD, SG.ATT_STAY_UP = False, True, False   # Z13z7 defaults off (old ram/occupy/pincer rules)
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(0)
import twai_stadt as S  # noqa: E402

city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
SG.ATT_REFUSE_S = SG.ATT_REFUSE_SURE_S = SG.ATT_CLIMB_WAIT_S = 9999   # open loop (see above)
for _k in ("ATT_CARRIER_KEEP", "ATT_DIRECT_DOCK", "ATT_RAM_DIRECT"):   # Z13z6 defaults off here (checked in test_twai_z13z6.py)
    if hasattr(SG, _k):
        setattr(SG, _k, False)

txt = open(os.path.join(HERE, "testdata", "g13r_record.txt"), encoding="utf-8").read()
ticks = []
for b in txt.split("\n# "):
    b = b.split("\n", 1)[1] if "\n" in b else ""
    s = X.parse_state(b if b.endswith("\n") else b + "\n")
    if s:
        ticks.append(s)
LOG, cur = [], [0]
t = T.Tactician(T.UnitDB(UNITS), log=lambda s: LOG.append("t%d %s" % (cur[0], s)))
t.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
t.city, t.city_ok = city, True
t.place_fn = city.place_of
ex = X.Executor()
lines = {}
crash = None
for st in ticks:
    st["by_id"] = {u["id"]: u for u in st["units"]}
    cur[0] = st["tick"]
    try:
        plan, abil = t.step(st)
    except Exception as e:  # noqa
        import traceback
        crash = traceback.format_exc()
        break
    if plan:
        ex.set_plan(plan, st)
    for l in ex.order_lines(st, ex.step(st)) + list(abil or []):
        lines.setdefault(l.split(",")[0][2:], []).append((st["tick"], l))

print("--- replay of G13r as attacker: %d ticks t%d-t%d" % (len(ticks), ticks[0]["tick"], ticks[-1]["tick"]))
check("no Python error in the replay", crash is None, crash)
sa = t.siege_attack
check("equipment by width: A1.2, A1.3, A1.4 tower, A1.6 ram",
      sa is not None and {k: sa.kinds.get(k) for k in ("A1.2", "A1.3", "A1.4", "A1.6")} ==
      {"A1.2": "tower", "A1.3": "tower", "A1.4": "tower", "A1.6": "ram"}, sa and sa.kinds)
docks = [p["k"] for p, _f in sa.sector["docks"]] if sa else []
check("docking pieces include 21 (straight_with_doors_a: the game AI docked two towers there)", 21 in docks, docks)
gate_job = [l for l in LOG if "attacks West gate" in l]
check("the ram A1.6 (not a tower) gets the West gate", gate_job and "A1.6 " in gate_job[0], gate_job)
tower_jobs = [l for l in LOG if "attacks wall piece" in l]
check("the three towers get three different wall pieces", sorted(l.split()[3] for l in tower_jobs) == ["A1.2", "A1.3", "A1.4"]
      and len({l.split("wall piece ")[1].split()[0] for l in tower_jobs}) == 3, tower_jobs)
pre = [l for uid in ("A1.2", "A1.3", "A1.4", "A1.6") for tk, l in lines.get(uid, []) if tk < 51 and ",move," in l]
check("before the assault the carriers get point orders only (no width)", pre and all(len(l.split(",")) == 5 for l in pre), pre)
abil_c = [(tk, l) for uid in ("A1.2", "A1.3", "A1.4", "A1.6") for tk, l in lines.get(uid, []) if ",ability," in l and tk < 301]
check("no ability for the carriers while they push (phalanx dylans_test_2 could drop the tower)", not abil_c, abil_c)
lost = [l for l in LOG if "A1.3 left its tower" in l]
check("A1.3 left its tower 22 m before the dock line at t262 (lost, not docked)", lost and lost[0].startswith("t262"), lost)
dk = [l for l in LOG if "reached wall piece" in l]
check("A1.2 and A1.4 docked (width rose at the dock line, t301 / t308)", [l.split()[3] for l in dk] == ["A1.2", "A1.4"], dk)
fol = [l for l in LOG if "goes up through the docked tower" in l]
per = {}
for l in fol:
    per.setdefault(l.split("wall piece ")[1].split()[0], []).append(l.split()[3])
check("waiting foot goes up through each docked tower, at most %d at a time" % SG.ATT_FOLLOW_UNITS,
      len(per) == 2 and all(1 <= len(v) <= 2 * SG.ATT_FOLLOW_UNITS for v in per.values()), per)
check("the first followers start at the docking (t301), before the deck fills (t303)",
      fol and int(fol[0].split()[0][1:]) <= 303, fol[:2])
back = [(tk, l) for uid in ("A1.2", "A1.4") for tk, l in lines.get(uid, []) if tk > 301 and ",move," in l
        and float(l.split(",")[2]) < -300]
check("a docked carrier is never sent back to the staging line (deck height flicker)", not back, back[:3])
again = [(tk, l) for uid in ("A1.2", "A1.4") for tk, l in lines.get(uid, []) if tk > 310 and "attack_building" in l]
check("no new attack_building for a carrier once it stood on the tower or the wall", not again, again[:3])
opened = [l for l in LOG if "West gate is open" in l]
done = [l for l in LOG if "A1.6 is done at West gate" in l]
check("gate open at t416 and the ram unit A1.6 goes in with the others", opened and opened[0].startswith("t416") and done, done)
ins = [l for tk, l in lines.get("A1.6", []) if tk >= 416]
check("after the gate A1.6 moves (in), no attack_building any more", ins and "attack_building" not in ins[0], ins[:2])
print("\n".join(l for l in LOG if "Siege attack" in l))

# ---------------------------------------------------------------- Z13x: vehicles (v= lines) and a new crew
print("--- Z13x: the same replay with siege vehicles (synthetic v= lines: each vehicle follows its carrier until the carrier "
      "gets wide, then it stays)")
import copy  # noqa: E402
VEH = {"A1.2": 1, "A1.3": 2, "A1.4": 3, "A1.6": 4}
vpos = {}
ticks2 = []
for st in ticks:
    st = copy.deepcopy(st)
    for u in st["units"]:
        i = VEH.get(u["id"])
        if i and (u.get("width") or 99) < 10:
            vpos[i] = (u["x"], u["z"])
    st["vehicles"] = {i: {"x": p[0], "z": p[1]} for i, p in vpos.items()}
    ticks2.append(st)
LOG2 = []
t2 = T.Tactician(T.UnitDB(UNITS), log=lambda s: LOG2.append("t%d %s" % (cur[0], s)))
t2.battle = dict(t.battle)
t2.city, t2.city_ok, t2.place_fn = city, True, city.place_of
ex2 = X.Executor()
lines2 = []
for st in ticks2:
    st["by_id"] = {u["id"]: u for u in st["units"]}
    cur[0] = st["tick"]
    plan, abil = t2.step(st)
    if plan:
        ex2.set_plan(plan, st)
    lines2 += [(st["tick"], l) for l in ex2.order_lines(st, ex2.step(st))]
sa2 = t2.siege_attack
check("vehicles mapped to their crews: 1-3 towers, 4 ram", sa2.veh_kind == {1: "tower", 2: "tower", 3: "tower", 4: "ram"}, sa2.veh_kind)
cr = [l for l in LOG2 if "goes to take over" in l]
check("the tower A1.3 left 22 m before the dock line gets a new crew 10 s later", cr and "vehicle 2" in cr[0] and
      262 + SG.ATT_VEH_FREE_S <= int(cr[0].split()[0][1:]) <= 262 + SG.ATT_VEH_FREE_S + 6, cr[:2])
occ = [l for tk, l in lines2 if ",occupy,2," in l and tk > 262]   # Z13z: before that A1.3 claims its own tower (walk)
check("the bridge gets the occupy order for vehicle 2 (o=<id>,occupy,2,run)", occ and occ[0].endswith(",occupy,2,run"), occ[:2])
check("docked towers (1 and 3, at the dock line) get no new crew", not [l for l in cr if "vehicle 1 " in l or "vehicle 3 " in l], cr)
check("the ram after the gate fell gets no new crew (gate open)", not [l for l in cr if "vehicle 4 " in l], cr)
gv = [l for l in LOG2 if "did not take over vehicle" in l]
check("open loop: the crew did not get narrow, gives up after %d s" % SG.ATT_REOCC_MAX_S, gv, [l for l in LOG2 if "vehicle" in l][-4:])
st0 = X.parse_state("tick=5\nlast_seq=1\nai=1\nv=3,-12.5,40.0\nv=x,1,2\nend\n")
check("parse_state reads v= lines", st0 and st0["vehicles"] == {3: {"x": -12.5, "z": 40.0}}, st0 and st0.get("vehicles"))
fp = SG.flaming_projectile("3c_Rom_Armoured_Archers", "arrow")
check("flaming projectile from twai_ammo.json (DeI bows: bowf3, back to bow3)", fp == ("bowf3", "bow3"), fp)
check("a unit without flaming ammunition gets none", SG.flaming_projectile("3c_Ala_Alani_Amazonian_Archers", "arrow")[0] is None)
print("\n".join(l for l in LOG2 if "vehicle" in l))
print("\nall checks passed" if not FAILS else "\n%d FAILED" % len(FAILS))
sys.exit(1 if FAILS else 0)
