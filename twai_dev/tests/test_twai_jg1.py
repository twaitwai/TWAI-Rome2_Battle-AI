"""test_twai_jg1.py - JG1: javelin riders hunt the enemy general when reachable and safe (twai_javgeneral.py, hook in
Tactician.step after IR1, before WR1). Owner rule cavalry.19 (24.11.). Frame of test_twai_z24.py / test_twai_cmd4.py.
Synthetic states: own line at z 0, fwd +z, lat +x; his foot line at z 320 facing -z.
A1.1 the general (Rom_General); A1.2 principes, A1.3 hoplites (own spears, safety); A1.5 Numidian riders
(Aux_Gre_Num_Cav, missile_cav, fast); A1.6 Equites (shock_cav, cover). E1.1 the player's general: a slow cataphract
(3c_Ala_Noble_Steppe_Cataphracts) or, for the 202720 case, fast light cavalry (Gre_Light_Cav); E1.2 to E1.4 his foot
(hoplites, principes); E1.6 Gre_Light_Cav (his free shock riders).
Start: python twai_dev/tests/test_twai_jg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re

import twai_cavrisk as CR
import twai_javgeneral as JG
import twai_localplan as LP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SLOW_GEN, FAST_GEN = "3c_Ala_Noble_Steppe_Cataphracts", "Gre_Light_Cav"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.5": ("Aux_Gre_Num_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.1": (SLOW_GEN, "cav"), "E1.2": ("Gre_Hoplites", "inf"), "E1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.4": ("Gre_Hoplites", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
CAMP, ROYAL = "AOR_9_Campanian_Cav", "Gre_Royal_Cav"   # the 202720 pair: Equites Campaniae, Molosson Agema
SPEED = {k: (DB.get(v[0]) or {}).get("speed_run") for k, v in TYPES.items()}
print("info: speed_run " + ", ".join("%s %s" % (k, (DB.get(k) or {}).get("speed_run"))
                                     for k in ("Aux_Gre_Num_Cav", "Rom_General", SLOW_GEN, FAST_GEN, CAMP, ROYAL)))


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": 40.0 if kind == "inf" else None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left", "A1.6": "hammer_right"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {k: 100 for k in TYPES}
    return t


def groups0():
    return [{"name": "Hammer left waits", "units": ["A1.5"], "task": "move", "to": [-150.0, -20.0],
             "shape": "free", "positions": [{"unit": "A1.5", "x": -150.0, "z": -20.0}]},
            {"name": "Hammer right waits", "units": ["A1.6"], "task": "move", "to": [150.0, -20.0],
             "shape": "free", "positions": [{"unit": "A1.6", "x": 150.0, "z": -20.0}]},
            {"name": "General", "units": ["A1.1"], "task": "move", "to": [0.0, -70.0], "shape": "free",
             "positions": [{"unit": "A1.1", "x": 0.0, "z": -70.0}]},
            {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]


def run(st, logs=None, t=None, gs=None, phase="advance"):
    logs = [] if logs is None else logs
    t = t or tactician(logs, phase)
    gs = gs if gs is not None else groups0()
    t.observe(st)
    JG.apply(t, st, gs, t.foes(st))
    return t, gs, logs


def grp(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None)


def jg(gs, uid="A1.5"):
    g = grp(gs, uid)
    return g if g is not None and str(g.get("name", "")).startswith("JG1 ") else None


OWN = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.5": (-150, -20), "A1.6": (150, -20)}
LINE = {"E1.2": (-100, 320), "E1.3": (0, 320), "E1.4": (100, 320)}

# 1. he rides forward: a slow general 180 m ahead of his line, no free riders of his: the rider hunts him straight
fwd_pos = dict(OWN, **LINE)
fwd_pos["E1.1"] = (-60, 150)
st1 = scene(100, fwd_pos)
t, gs, logs = run(st1)
g = jg(gs)
check("1 forward general: A1.5 gets a JG1 fire attack on E1.1 (keep range, run, no melee), out of its hammer group",
      g is not None and g["task"] == "attack" and g.get("target") == "E1.1" and g.get("keep_range_m")
      and g.get("run") and not g.get("melee") and all("A1.5" not in (x.get("units") or ()) for x in gs if x is not g),
      (gs, logs[-4:]))
check("1 forward general: log 'JG1: A1.5 hunts the general E1.1 (path direct ... escape ok)'",
      any(s.startswith("JG1: A1.5 hunts the general E1.1 (path direct") and "escape ok" in s for s in logs), logs)
check("1 forward general: claim JG1 (skirmish class), skirmish mode kept on (st sv1_skirm)",
      (t.__dict__.get("arb") or {}).get("A1.5", {}).get("src") == "JG1"
      and (t.__dict__.get("arb") or {}).get("A1.5", {}).get("cls") == "skirmish"
      and "A1.5" in (st1.get("sv1_skirm") or ()), (t.__dict__.get("arb"), st1.get("sv1_skirm")))

# 2. he stands behind his line: the rider rides round the end of his line (a move to the waypoint, facing him)
back_pos = dict(OWN, **LINE)
back_pos["E1.1"] = (0, 420)
t, gs, logs = run(scene(100, back_pos))
g = jg(gs)
check("2 general behind his line: a JG1 move round his left, facing him; log 'path round his left'",
      g is not None and g["task"] == "move" and "round" in g["name"] and g["to"][0] < -100.0
      and g.get("face") == [0.0, 420.0] and any("JG1: A1.5 hunts" in s and "round his left" in s for s in logs),
      (g, logs[-3:]))
# the rider has passed the end and stands behind his line: the lane is clear, now the fire attack
h2 = dict(back_pos, **{"A1.5": (-240, 400)})
t2 = t
t2, gs2, logs2 = run(scene(130, h2), logs, t2)
g2 = jg(gs2)
spots = [tuple(float(v) for v in re.search(r"spot \((-?\d+), (-?\d+)\)", s).groups()) for s in logs2
         if s.startswith("JG1: A1.5 hunts") and "spot (" in s]
kr = (g2 or {}).get("keep_range_m") or 0
check("2 past the end: the fire attack on E1.1; the planned spot keeps the keep range from his line units",
      g2 is not None and g2["task"] == "attack" and g2.get("target") == "E1.1" and kr > 0 and spots
      and all(T.dist(sp, xz) >= kr - 1.0 for sp in spots for xz in LINE.values()), (g2, spots, logs2[-3:]))

# 3. the 202720 case: A1.5 Campanian riders (7.0 m/s), his general E1.1 Molosson Agema (Royal cavalry 6.5 m/s: not
#    NR_FASTER slower, as in the game it caught A1.5 on its turn), free; only A1.5 and the own general as cover: no hunt
case = dict(OWN, **LINE)
case.pop("A1.6")
case["E1.1"] = (-60, 150)
logs = []
t3 = tactician(logs)
st3 = scene(100, case, **{"E1.1": {"type": ROYAL}, "A1.5": {"type": CAMP}})
t3, gs3, logs = run(st3, logs, t3, [x for x in groups0() if x["name"] != "Hammer right waits"])
check("3 202720 case: no JG1 group for A1.5", jg(gs3) is None, gs3)
check("3 202720 case: log 'JG1: no hunt' names the catch and the cover ratio",
      any(s.startswith("JG1: no hunt (A1.5 on E1.1") and "E1.1 catches it" in s and "cover ratio" in s for s in logs),
      logs)

# 4. his shock riders E1.6 (Gre_Light_Cav 7.5, not much slower than the Numidians 8.0) bound in melee with own foot:
#    the hunt goes; free: no hunt (the slow cataphract general is harmless: 8.0 is NR_FASTER times 5.6)
SLOWR = {}
bound = dict(fwd_pos, **{"E1.6": (40, 20)})
t, gs, logs = run(scene(100, bound, **SLOWR))
check("4 his rider E1.6 bound with own A1.3: A1.5 hunts", jg(gs) is not None, (gs, logs[-3:]))
free = dict(fwd_pos, **{"E1.6": (-200, 230), "A1.6": (400, -300), "A1.1": (250, -250)})
t, gs, logs = run(scene(100, free, **SLOWR))
near = dict(free, **{"A1.1": (0, -70)})
_c2, CR.CAV2_ON = CR.CAV2_ON, False   # the pre-CAV2 cover (a near general who does not ride along); CAV2: test_twai_cav2
tn, gsn, logn = run(scene(100, near, **SLOWR))
CR.CAV2_ON = _c2
check("4b E1.6 free 250 m off, not much slower: no hunt with the cover far; the own general near covers it (CMD4 1.5, owner 15.12.)",
      jg(gs) is None and any("JG1: no hunt" in s and "E1.6 catches it" in s for s in logs) and jg(gsn) is not None
      and any("JG1: A1.5 hunts" in s and "cover ratio" in s and "need 1.5" in s for s in logn), (logs[-2:], logn[-2:]))

# 5. abort: the hunt runs, then his riders are free and close: the hunt ends, the rider is back in its hammer group
logs = []
t5, gs5, logs = run(scene(100, bound, **SLOWR), logs)
ok0 = jg(gs5) is not None
turn = dict(fwd_pos, **{"E1.6": (-110, 120)})
t5, gs5, logs = run(scene(101, turn, **SLOWR), logs, t5)
check("5 abort: his free rider turns on it: hunt ends, A1.5 back in its hammer group", ok0 and jg(gs5) is None
      and grp(gs5, "A1.5") is not None and grp(gs5, "A1.5")["name"].startswith("Hammer"), (ok0, gs5))
check("5 abort: log 'JG1: hunt ends (A1.5 on E1.1: ...)'", any(s.startswith("JG1: hunt ends (A1.5 on E1.1")
                                                               for s in logs), logs)
t5, gs5, logs = run(scene(103, bound, **SLOWR), logs, t5)
check("5 abort: no new hunt within JG1_COOL_S", jg(gs5) is None, gs5)

# 6. Claude wins: a directive on the rider, a "Claude:" group, a plan task group
logs = []
t6 = tactician(logs)
t6.directives["A1.5"] = ({"unit": "A1.5", "action": "attack", "target": "E1.3"}, 10 ** 6, 0)
t6, gs6, logs = run(scene(100, fwd_pos), logs, t6)
check("6 a Claude directive on A1.5: no JG1 group", jg(gs6) is None, gs6)
cl = groups0()
cl[0] = dict(cl[0], name="Claude: attack E1.3")
t, gs, logs = run(scene(100, fwd_pos), gs=cl)
check("6 a 'Claude:' group of A1.5 stays", jg(gs) is None and grp(gs, "A1.5")["name"].startswith("Claude:"), gs)
ev = groups0()
ev[0] = dict(ev[0], name="Escape SV1 A1.5")
t, gs, logs = run(scene(100, fwd_pos), gs=ev)
check("6 an SV1 evade keeps the rider (emergency role)",
      jg(gs) is None and grp(gs, "A1.5")["name"] == "Escape SV1 A1.5", gs)

# 7. sieges, sea, settlements and the switch: nothing
got = []
for kind in ("siege", "naval", "settlement"):
    logs = []
    t7 = tactician(logs)
    t7.battle = {"kind": kind, "ai": "attacker"}
    t7, gs7, logs = run(scene(100, fwd_pos), logs, t7)
    got.append(jg(gs7))
check("7 battle kind siege, naval, settlement: no JG1 group", got == [None, None, None], got)
JG.JG1_ON = False
t, gs, logs = run(scene(100, fwd_pos))
check("7 switch JG1_ON off: groups exactly as before", gs == groups0() and not any("JG1" in s for s in logs), gs)
JG.JG1_ON = True

# 8. phases: engage after JG1_ENGAGE_S starts no hunt; a CMD3 request needs the riders
t, gs, logs = run(scene(100, fwd_pos), phase="engage")
logs = []
td = tactician(logs, "form")
td.plan = {"intent": "x", "posture": "defend"}
td, gsd, logs = run(scene(100, fwd_pos), logs, td)
JG.JG1_DEFEND_ON = False
logs = []
tx = tactician(logs, "form")
tx.plan = {"intent": "x", "posture": "defend"}
tx, gsx, logs = run(scene(100, fwd_pos), logs, tx)
JG.JG1_DEFEND_ON = True
check("8 engage for 100 s: no new hunt; defend posture: a hunt (owner 25.11.), none with JG1_DEFEND_ON off",
      jg(gs) is None and jg(gsd) is not None and jg(gsx) is None, (gs, gsd, gsx))
logs = []
t8 = tactician(logs, "engage")
t8.phase_since = 90
t8.board = {"msgs": {"requests": [{"unit": "A1.2", "answered": False, "age": 20}]}}
t8, gs8, logs = run(scene(100, fwd_pos), logs, t8, phase="engage")
check("8 early engage with an unanswered CMD3 request: no hunt", jg(gs8) is None, gs8)

# 9. the full Tactician.step: the hook puts the hunt into the final plan
logs = []
t9 = tactician(logs)
t9.step_since = 0
st9 = scene(100, fwd_pos)
plan, _ab = t9.step(st9)
names = [x.get("name") for x in (plan or {}).get("groups") or ()]
check("9 Tactician.step: final plan has 'JG1 hunt A1.5 E1.1'", "JG1 hunt A1.5 E1.1" in names, (names, [
    s for s in logs if "JG1" in s][-3:]))

# 10. level easy (LV1): sit_check on the plain situation dict, and the start task
def sit(gen_type_speed, gen_class="shock_cav", e16=False):
    own = [{"id": "A1.1", "class": "general", "arm": "generals", "men": 60, "power": 900.0, "pos": [0, -70],
            "general": True, "missile": False, "ammo": None, "pike": False, "block": False, "speed": 6.5},
           {"id": "A1.2", "class": "spear_inf", "arm": "spears_and_pikes", "men": 150, "power": 500.0,
            "pos": [-40, 0], "general": False, "missile": False, "ammo": None, "pike": False, "block": False,
            "speed": 4.0},
           {"id": "A1.5", "class": "missile_cav", "arm": "cavalry", "men": 80, "power": 700.0, "pos": [-150, -20],
            "general": False, "missile": True, "ammo": 10, "pike": False, "block": False, "speed": 8.0}]
    his = [{"id": "E1.1", "class": gen_class, "arm": "generals", "men": 60, "power": 1600.0, "pos": [-60, 150],
            "general": True, "missile": False, "ammo": None, "pike": False, "block": False, "speed": gen_type_speed},
           {"id": "E1.2", "class": "spear_inf", "arm": "spears_and_pikes", "men": 150, "power": 600.0,
            "pos": [-100, 320], "general": False, "missile": False, "ammo": None, "pike": False, "block": False,
            "speed": 4.0},
           {"id": "E1.4", "class": "missile_inf", "arm": "missile_foot", "men": 120, "power": 400.0,
            "pos": [100, 320], "general": False, "missile": True, "ammo": 20, "pike": False, "block": False,
            "speed": 4.5}]
    if e16:
        his.append({"id": "E1.6", "class": "shock_cav", "arm": "cavalry", "men": 80, "power": 800.0,
                    "pos": [200, 300], "general": False, "missile": False, "ammo": None, "pike": False,
                    "block": False, "speed": 9.0})
    return {"version": 1, "kind": "field", "side": "attack", "own": own, "his": his,
            "enemy_general": {"unit": "E1.1", "name": "x", "class": gen_class, "men": 60, "pos": [-60, 150]},
            "enemy_facing": {"E1.1": "faces you", "E1.2": "faces you", "E1.4": "faces you"}, "forces": {},
            "lines": {"yours": [{"unit": "A1.5", "offset": -150}, {"unit": "A1.2", "offset": -40},
                                {"unit": "A1.1", "offset": 0}],
                      "his": [{"unit": "E1.2", "offset": -100}, {"unit": "E1.1", "offset": -60},
                              {"unit": "E1.4", "offset": 100}]},
            "matchup": {"columns": ["E1.2", "E1.1", "E1.4"], "table": {"A1.5": {
                "E1.4": {"result": "wins", "catch": "y"}, "E1.1": {"result": "loses", "catch": "y"},
                "E1.2": {"result": "loses", "catch": "y"}}}},
            "default_plan": {"roles": {"A1.1": "general", "A1.2": "line1", "A1.5": "hammer_left"},
                             "hammer_side": "left", "posture": "attack", "min_reserve": 0}}


safe_sit, fast_sit = sit(5.5), sit(9.0)
r1, r2 = JG.sit_check(safe_sit, "A1.5"), JG.sit_check(fast_sit, "A1.5")
check("10 sit_check: slow general, no free riders: ok", r1.get("ok") is True, r1)
check("10 sit_check: fast free general, weak cover (202720): not ok", r2.get("ok") is False
      and "E1.1 catches it" in r2.get("why", ""), r2)
nos = sit(5.5)
for u in nos["own"]:
    u.pop("speed", None)
check("10 sit_check without speeds (LV3 corpus): None", JG.sit_check(nos, "A1.5").get("ok") is None)
p1, p2 = LP.decide(safe_sit), LP.decide(fast_sit)
t1 = [x for x in p1["tasks"] if x["unit"] == "A1.5"]
t2 = [x for x in p2["tasks"] if x["unit"] == "A1.5"]
check("10 LV1: reachable and safe: no start task for A1.5 (JG1 drives it to E1.1)", not t1, p1["tasks"])
check("10 LV1: not safe: the old missiles-first task (E1.4)", len(t2) == 1 and t2[0]["target"] == "E1.4"
      and p1["focus"] == p2["focus"], (t2, p1["focus"], p2["focus"]))

print("JG1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
