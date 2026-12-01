"""test_twai_dd2.py - DD2 (owner 29.11., twai_detailstrike.py): small enemy groups out of reach of their friends are
beaten in detail by idle own riders at a good local ratio (1.5 against foot, 2.0 against riders); a small far group is
left alone while nearer threats exist; his general with at most 2 escorts is hunted up to about 45 s away (1.5, 2.0
with spears or pikes in the escort, never through a spear or pike front); riders never charge spears, hoplites or
pikes; the army keeps riders it needs; a running strike stops when help comes.
Synthetic states (metres), types from twai_units.json. Start: python twai_dev\\tests\\test_twai_dd2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as AC
import twai_arbiter as ARB
import twai_detailstrike as DS
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, TAR, LCV, RGEN = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Gre_Tarantine_Cav", "Gre_Light_Cav",
                             "Gre_Royal_Cav")
TRI, HAS, PRI, GEN, LEV, CAMP = "Rom_Triarii", "Rom_Hastati", "Rom_Principes", "Rom_General", "Rom_Leves", \
    "AOR_9_Campanian_Cav"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


OWN = {"A1.1": (RGEN, 0, -60, "general"), "A1.2": (PIKE, -35, 0, "line1"), "A1.3": (PIKE, 0, 0, "line1"),
       "A1.4": (PIKE, 35, 0, "line1"), "A1.5": (HOP, -20, -40, "line2"), "A1.6": (HOP, 20, -40, "line2"),
       "A1.8": (TAR, -90, -20, "hammer_left"), "A1.9": (LCV, 90, -20, "hammer_right")}
MAIN = {"E1.2": (HAS, -30, 350), "E1.3": (PRI, 30, 350), "E1.4": (TRI, 0, 380)}   # his main body, 350 m north
ARCH = {"E1.7": (LEV, -250, 120), "E1.8": (LEV, -230, 140)}                       # two skirmisher units, 290 m off it


def unit(uid, typ, x, z, men=None, b=180.0, rout=False):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == GEN else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": men or d.get("men") or 100, "routing": rout, "moving": False, "visible": True, "ammo": None,
            "general": typ in (GEN, RGEN), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, his=(MAIN, ARCH), own_pos=None, rout=()):
    own = dict(OWN)
    for k, p in (own_pos or {}).items():
        own[k] = (own[k][0], p[0], p[1], own[k][3])
    us = [unit(k, v[0], v[1], v[2]) for k, v in own.items()]
    for f in his:
        us += [unit(k, *v[:3], men=(v[3] if len(v) > 3 else None), b=(v[4] if len(v) > 4 else 180.0),
                    rout=k in rout) for k, v in f.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {k: v[3] for k, v in OWN.items()}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.init_men = {}
    t.notes, t.tick = {}, 1
    return t, logs


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.8", -90.0, -20.0), mv("Hammer right waits", "A1.9", 90.0, -20.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "halt"},
          {"name": "Line 2", "units": ["A1.5", "A1.6"], "task": "halt"}, mv("General", "A1.1", 0.0, -60.0)]


def run(t, st, groups=None):
    gs = copy.deepcopy(groups or GROUPS)
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick, t.notes = st["tick"], {}
    DS.apply(t, st, gs, t.foes(st))
    return gs


def strike(gs):
    return next((g for g in gs if str(g.get("name") or "").startswith("DD1 strike")), None)


print("--- 1. switches and values")
check("1a: DD2 and DD2G on; ratios 1.5 foot, 2.0 riders, 2.0 spear escort; reach 30 s, general 45 s; alone 200 m; "
      "escort 80 m at most 2", DS.DD2_ON is True and DS.DD2G_ON is True
      and (DS.DD2_FOOT_R, DS.DD2_RIDER_R, DS.DD2_SPEAR_R, DS.DD2_REACH_S, DS.DD2G_REACH_S, DS.DD2_ALONE_M,
           DS.DD2G_ESCORT_M, DS.DD2G_ESCORT_N) == (1.5, 2.0, 2.0, 30.0, 45.0, 200.0, 80.0, 2))
check("1b: strike groups carry DD1's prefix: arbitration owner DD1, class task (no ARB change)",
      ARB.owner_of(DS.NAME % "E1.7") == ("DD1", "task"))

print("--- 2. two skirmisher units 290 m off his main body: the idle left wing rider strikes them")
t, logs = tactician()
st = scene(100)
gs = run(t, st)
g = strike(gs)
check("2a: group 'DD1 strike E1.7 DD2': A1.8 attacks E1.7 at a run (A1.9 is 368 m away, out of the 30 s reach)",
      g is not None and g["units"] == ["A1.8"] and g["task"] == "attack" and g["target"] == "E1.7" and g["run"]
      and not any("A1.8" in (x.get("units") or []) for x in gs if x is not g), gs)
line = [x for x in logs if x.startswith("DD2: A1.8 strike E1.7 of the alone group E1.7, E1.8")]
check("2b: log 'DD2: A1.8 strike E1.7 of the alone group E1.7, E1.8 (ratio ..., needs 1.5; nearest other enemy ...)'",
      len(line) == 1 and "needs 1.5" in line[0], logs)
c = AC.claim_of(t, "A1.8", 100)
check("2c: A1.8 holds DD1's task claim (higher writers still win: emergencies, directives)",
      c is not None and c["cls"] == "task", c)

print("--- 3. not alone: his foot 120 m from the group")
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, ARCH, {"E1.9": (HAS, -250, 260)})))
check("3a: no strike (support within 200 m)", strike(gs) is None, [x for x in logs if x.startswith("DD2")])

print("--- 4. near threats first")
FAR1 = {"E1.7": (LEV, -270, 110)}
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, FAR1, {"E1.9": (HAS, 60, 200)})))
check("4a: a small far group (9 % of his power, 259 m from our foot) while his E1.9 stands 200 m from our line: no "
      "strike, log 'DD2: E1.7 small and far ...: near threats first (E1.9)'", strike(gs) is None
      and any(x.startswith("DD2: E1.7 small and far") and "near threats first (E1.9)" in x for x in logs), logs)
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, FAR1)))
check("4b: the same group without a nearer threat: struck", (strike(gs) or {}).get("target") == "E1.7", logs)

print("--- 5. his general far away with one rider escort: hunted up to 45 s")
GEN1 = {"E1.1": (GEN, -300, 200, 29), "E1.10": (CAMP, -310, 225, 32)}
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, GEN1)))
g = strike(gs)
eta = DS._eta(t, scene(1)["by_id"]["A1.8"], (-300.0, 200.0))
check("5a: A1.8 hunts his general E1.1 (contact in %d s: over EK1's 30 s, within 45 s)" % eta,
      g is not None and g["target"] == "E1.1" and g["units"] == ["A1.8"] and 30 < eta <= 45, (gs, logs))
check("5b: log 'DD2: his general E1.1 (escort E1.10) hunted by A1.8 (ratio ..., needs 1.5; ... 7.5 vs 6.5 m/s'",
      any(x.startswith("DD2: his general E1.1 (escort E1.10) hunted by A1.8") and "needs 1.5" in x
          and "7.5 vs 6.5 m/s" in x for x in logs), logs)
DS.DD2G_ON = False
try:
    t, logs = tactician()
    gs = run(t, scene(100, his=(MAIN, GEN1)))
    check("5c: DD2G off: no hunt (the escort rider alone is out of the 30 s reach, the general is no group target)",
          strike(gs) is None, gs)
finally:
    DS.DD2G_ON = True

print("--- 6. spears in his general's escort: 2.0 and never through the spear front")
LEFT = {"A1.9": (-110, 10)}
t, logs = tactician()
st = scene(100, his=(MAIN, {"E1.1": (GEN, -300, 200, 29), "E1.11": (HAS, -260, 160, 60, 135.0)}), own_pos=LEFT)
gs = run(t, st)
check("6a: his Hastati E1.11 faces our riders between them and his general: no hunt, log 'not hunted (the way of "
      "A1.9 passes the front of E1.11)'", strike(gs) is None
      and any(x.startswith("DD2: his general E1.1 not hunted (the way of A1.9 passes the front of E1.11")
              for x in logs), logs)
REAR = {"A1.8": (-380, 300), "A1.9": (-400, 280)}
t, logs = tactician()
st = scene(100, his=(MAIN, {"E1.1": (GEN, -300, 200, 29), "E1.11": (HAS, -260, 160, 60, 135.0)}), own_pos=REAR)
gs = run(t, st)
g = strike(gs)
r2 = DS.value(t, [st["by_id"]["A1.8"], st["by_id"]["A1.9"]], [st["by_id"]["E1.1"], st["by_id"]["E1.11"]])
check("6b: from his rear A1.8 and A1.9 hunt him (ratio %.2f, needs 2.0 with a spear escort)" % r2,
      g is not None and g["target"] == "E1.1" and sorted(g["units"]) == ["A1.8", "A1.9"] and r2 >= 2.0
      and any("needs 2.0" in x for x in logs if x.startswith("DD2: his general")), (gs, logs))
t, logs = tactician()
st = scene(100, his=(MAIN, {"E1.1": (GEN, -300, 200, 29), "E1.11": (HAS, -260, 160, 85, 135.0)}), own_pos=REAR)
gs = run(t, st)
r3 = DS.value(t, [st["by_id"]["A1.8"], st["by_id"]["A1.9"]], [st["by_id"]["E1.1"], st["by_id"]["E1.11"]])
check("6c: a stronger spear escort: ratio %.2f is 1.5 or more but under 2.0: no hunt" % r3,
      strike(gs) is None and 1.5 <= r3 < 2.0, (r3, logs))

print("--- 7. riders never charge spears, hoplites or pikes")
PIKES = {"E1.7": (TRI, -250, 120), "E1.8": (TRI, -230, 140)}
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, PIKES)))
check("7a: an alone pike group is never a rider target", strike(gs) is None, gs)
t, logs = tactician()
st = scene(100)
check("7b: the spear front test: a ride straight at a spear unit's face is blocked, one from its back is not",
      DS.spear_front(t, unit("A1.8", TAR, 0, -100), unit("E1.7", LEV, 0, 60), [unit("E1.5", HAS, 0, 0, b=180.0)])
      is not None and DS.spear_front(t, unit("A1.8", TAR, 0, 100), unit("E1.7", LEV, 0, -60),
                                     [unit("E1.5", HAS, 0, 0, b=180.0)]) is None)

print("--- 8. the army needs the rider")
t, logs = tactician()
gs = run(t, scene(100, his=(MAIN, ARCH, {"E1.12": (LCV, -120, 60)})))
check("8a: an enemy rider 85 m from A1.8: it screens the flank, no strike on the skirmishers", strike(gs) is None
      and not any("A1.8" in (x.get("units") or []) and str(x.get("name")).startswith("DD1") for x in gs), logs)
held = [g if g["units"] != ["A1.8"] else dict(g, name="CH1 waits A1.8") for g in GROUPS]
t, logs = tactician()
gs = run(t, scene(100), held)
check("8b: a rider held by a safety writer (CH1) is not taken", strike(gs) is None, gs)
busy = [g if g["units"] != ["A1.8"] else dict(g, name="Hammer left A1.8", task="attack", target="E1.4")
        for g in GROUPS]
t, logs = tactician()
gs = run(t, scene(100), busy)
check("8c: a rider with a hammer target in the main fight is not idle: not taken", strike(gs) is None, gs)

print("--- 9. a running strike")
t, logs = tactician()
run(t, scene(100))
gs = run(t, scene(101, rout=("E1.7",)))
g = strike(gs)
check("9a: the target routs: next target E1.8 of the group, log 'DD2: next target E1.8'",
      g is not None and g["target"] == "E1.8" and any(x.startswith("DD2: next target E1.8") for x in logs), logs[-2:])
t, logs = tactician()
run(t, scene(100))
gs = run(t, scene(103, his=(MAIN, ARCH, {"E1.9": (HAS, -250, 200)})))
check("9b: his foot comes within reach of the group: the strike stops at the next check, claim released, log "
      "'DD2: the strike on E1.7 stops (his E1.9 comes ...)'", strike(gs) is None and AC.claim_of(t, "A1.8", 103) is None
      and any(x.startswith("DD2: the strike on E1.7 stops (his E1.9 comes") for x in logs), logs[-2:])

print("--- 11. the field battle and the jobs of VIS1e, VIS1c and SEEK1")
ok = []
for b in ({"kind": "ambush", "ai": "defender"},
          {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"},
          {"kind": "field", "ai": "defender"}):
    t, logs = tactician()
    t.battle = b
    ok.append(strike(run(t, scene(100))) is None)
check("11a: no strike outside a plain field battle (ambush, village, unknown battle type)", all(ok), ok)
t, logs = tactician()
t._vis1e = {"jobs": {"A1.8": {"foe": "E1.9", "kind": "far", "t0": 99}}, "tick": 99}
check("11b: a rider with a running VIS1e job is left to VIS1e (no strike)", strike(run(t, scene(100))) is None)
NEAR_ARCH = {"E1.7": (LEV, -70, 70)}   # 76 m from A1.2: in its 85 m range
t, logs = tactician()
st = scene(100, his=(MAIN, NEAR_ARCH))
gs = run(t, st)
blk = DS.blocked(t, st, [dict(st["by_id"]["E1.2"], visible=False)], t.own(st), 100)
t2, logs2 = tactician()
t2.battle = dict(t2.battle, ai="attacker")
g2 = strike(run(t2, scene(100, his=(MAIN, NEAR_ARCH))))
check("11c: a hidden unit is never a target; an archer in range of our line while we defend in hold is VIS1e's case "
      "(no strike), as the attacker DD2 strikes it", strike(gs) is None and blk == {"E1.2"}
      and (g2 or {}).get("target") == "E1.7", (gs, blk, g2))

print("--- 10. switches off: the groups stay exactly as they were")
DS.DD2_ON, DS.DD2G_ON = False, False
try:
    t, logs = tactician()
    gs = run(t, scene(100))
    check("10a: DD2_ON and DD2G_ON False: groups unchanged, no log", gs == GROUPS and not logs, gs)
finally:
    DS.DD2_ON, DS.DD2G_ON = True, True

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
