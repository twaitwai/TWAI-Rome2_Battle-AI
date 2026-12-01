"""test_twai_gh4.py - GH4 (owner decision 30.11., option b, twai_gencav.py, switch GH4_ON): his lone general whose
riders join (GH3 refuses): a cavalry fight with every rider we can pull, only when it is won, no foot of his reaches
the fight spot in time (trap), and the flanks our riders leave are safe or covered in time by line 2 or the FC3 ring;
his foot near the fight: the riders withdraw to our line. Scenes after battle 1 of game test 20261130_151845
(tick 300): his general E1.1 alone at (-62, 359), his riders E1.5 and E1.6 365 m from him; two more own shock riders.
Start: python twai_dev\\tests\\test_twai_gh4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as AC
import twai_convexline as FC3
import twai_gencav as GF
import twai_genmass as GM
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Gre_Royal_Cav", "A1.4": "Gre_Tarantine_Cav", "A1.5": "AOR_9_Campanian_Cav",
         "A1.11": "Gre_Tarantine_Cav", "A1.12": "Gre_Tarantine_Cav", "A1.2": "Gre_Bronze_Shield_Pike",
         "A1.3": "Gre_Hoplites", "A1.6": "Gre_Hoplites", "A1.7": "Rom_Hastati", "A1.8": "Rom_Hastati",
         "A1.10": "AOR_10_Sicily_Lucanian_Light_Infantry", "E1.1": "Rom_General", "E1.2": "Rom_Hastati",
         "E1.3": "Rom_Principes", "E1.4": "Rom_Hastati", "E1.5": "AOR_9_Campanian_Cav", "E1.6": "MERC_Sam_Hired_Riders",
         "E1.7": "Rom_Hastati", "E1.8": "Rom_Hastati", "E1.9": "AOR_9_Campanian_Cav", "E1.10": "AOR_9_Campanian_Cav"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line2", "A1.8": "line2",
         "A1.4": "hammer_left", "A1.5": "hammer_right", "A1.11": "hammer_left", "A1.12": "hammer_left",
         "A1.10": "missile"}
FAR_FOOT = {"E1.2": (-563, -50), "E1.3": (-576, -96), "E1.4": (-570, -127), "E1.7": (-570, -29)}
BASE = dict({"A1.1": (151, 168), "A1.4": (68, -12), "A1.5": (-19, 167), "A1.11": (60, 0), "A1.12": (80, 10),
             "A1.2": (44, 65), "A1.3": (44, 90), "A1.6": (38, 101), "A1.7": (70, 110), "A1.8": (132, 96),
             "A1.10": (169, 114), "E1.1": (-62, 359), "E1.5": (-189, 17), "E1.6": (-189, -7)}, **FAR_FOOT)
RIDERS = ["A1.1", "A1.4", "A1.5", "A1.11", "A1.12"]


def unit(uid, x, z):
    typ = TYPES[uid]
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == "Rom_General" else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": d.get("men") or 100, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith("1.1"), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (58.0, 144.0), (-170.0, -30.0)   # B1: TWAI attacks west
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
    t.init_men = {}
    t.notes, t.tick = {}, 1
    return t, logs


def groups_for(pos):
    gs = [{"name": "Hammer left", "units": [k for k in ("A1.4", "A1.11", "A1.12") if k in pos], "task": "halt"},
          {"name": "Hammer right", "units": ["A1.5"], "task": "halt"}, {"name": "General", "units": ["A1.1"], "task": "halt"},
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6"], "task": "halt"},
          {"name": "Line 2", "units": [k for k in ("A1.7", "A1.8") if k in pos], "task": "halt"},
          {"name": "Missiles", "units": ["A1.10"], "task": "halt"}]
    return [g for g in gs if g["units"]]


def run(t, st, fc3=False):
    gs = copy.deepcopy(groups_for(st["by_id"]))
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick, t.notes = st["tick"], {}
    GM.apply(t, st, gs, t.foes(st))
    if fc3:
        FC3.apply(t, st, gs, t.foes(st))
    return gs


def mass(gs):
    return next((g for g in gs if str(g.get("name") or "").startswith("GH2 mass")), None)


def named(gs, pre):
    return {u for g in gs if str(g.get("name") or "").startswith(pre) for u in g.get("units") or ()}


def lines(logs, pre):
    return [x for x in logs if x.startswith(pre)]


def drop(pos, *ids):
    return {k: v for k, v in pos.items() if k not in ids}


print("--- 1. switch")
check("1a: GH4_ON on; foot near him 150 m, withdraw at 15 s, cover holds 1.0", GF.GH4_ON is True
      and GF.GH4_FOOT_M == 150.0 and GF.GH4_FOOT_S == 15.0 and GF.GH4_HOLD_R == 1.0)

print("--- 2. (a) his riders join, our 4 riders and the general win, flanks safe: commit")
t, logs = tactician()
gs = run(t, scene(300, BASE))
g = mass(gs)
c4 = lines(logs, "GH4: mass on E1.1 with A1.1, A1.4, A1.5, A1.11, A1.12;")
check("2a: GH3 refuses first (his riders come in time): drop lines logged", len(lines(logs, "GH3: the mass on E1.1 drops")) >= 1,
      logs)
check("2b: 'GH2 mass on E1.1' with the four riders taken off the hammer and our general",
      g is not None and sorted(g["units"]) == sorted(RIDERS) and g["target"] == "E1.1" and g["run"], gs)
check("2c: one GH4 line with the full reasoning (flanks safe, value, his fight group E1.1, E1.5, E1.6, no trap)",
      len(c4) == 1 and "flanks safe" in c4[0] and "his fight group E1.1, E1.5, E1.6" in c4[0] and "no trap" in c4[0],
      logs)
GF.GH4_ON = False
t0, logs0 = tactician()
gs0 = run(t0, scene(300, BASE))
GF.GH4_ON = True
check("2d: GH4 off: GH3 behaviour (no mass, no GH4 line)", mass(gs0) is None and not lines(logs0, "GH4"), logs0)

print("--- 3. (e) the fight is not won: no")
t, logs = tactician()
gs = run(t, scene(300, drop(BASE, "A1.11", "A1.12")))
check("3a: three riders and the general against E1.1, E1.5, E1.6: 'GH4: no, fight not won (value ...)'",
      mass(gs) is None and any(x.startswith("GH4: no, fight not won (value") for x in logs), logs)

print("--- 4. (c) his foot reaches the fight spot before contact plus fight: the trap")
t, logs = tactician()
gs = run(t, scene(300, dict(BASE, **{"E1.8": (-182, 479)})))   # 170 m from him, beyond GH4_FOOT_M
check("4a: 'GH4: no, trap (E1.8 reaches the fight in ...)', no mass",
      mass(gs) is None and any(x.startswith("GH4: no, trap (E1.8 reaches the fight") for x in logs), logs)
t, logs = tactician()
gs = run(t, scene(300, dict(BASE, **{"E1.8": (-62, 460)})))   # 101 m from him: he is not far from his foot
check("4b: his foot within 150 m of him: 'GH4: no, his foot near him'",
      mass(gs) is None and any(x.startswith("GH4: no, his foot near him (E1.8") for x in logs), logs)

print("--- 5. (b) his foot reaches our open left flank before our riders are back")
LEFT = dict(BASE, **{"E1.8": (250, -250)})
t, logs = tactician()
gs = run(t, scene(300, drop(LEFT, "A1.7", "A1.8")))
check("5a: no line 2, too few foot for a ring: 'GH4: no, flank open and no foot cover (left flank ... E1.8 ...)'",
      mass(gs) is None and any(x.startswith("GH4: no, flank open and no foot cover (left flank at A1.2: E1.8")
                               for x in logs), logs)
t, logs = tactician()
gs = run(t, scene(300, LEFT))
c5 = lines(logs, "GH4: mass on E1.1")
check("5b: line 2 A1.7 reaches the left flank before E1.8: commit, 'cover: left flank covered by A1.7 (in .. s, his "
      "nearest .. s)'", mass(gs) is not None and len(c5) == 1 and "left flank covered by A1.7 (in " in c5[0]
      and "his nearest 100 s" in c5[0], logs)
cg = next((x for x in gs if x.get("name") == "GH2 cover A1.7"), None)
check("5c: A1.7 gets 'GH2 cover A1.7' (refused flank spot beside A1.2, facing outward) with GH2's task claim",
      cg is not None and cg["task"] == "move" and (AC.claim_of(t, "A1.7") or {}).get("src") == "GH2", (cg, gs))
gs = run(t, scene(301, LEFT))
check("5d: next tick the cover order stays and the mass goes on", "A1.7" in named(gs, "GH2 cover")
      and mass(gs) is not None, logs[-2:])
LATE = dict(LEFT, **{"A1.7": (400, 600), "A1.8": (450, 620)})
t, logs = tactician()
gs = run(t, scene(300, LATE))
check("5e: line 2 too far (cover too late) and the ring too late: no",
      mass(gs) is None and any(x.startswith("GH4: no, flank open and no foot cover") and "too late" in x
                               for x in logs), logs)

print("--- 6. his riders on both sides of our line: the FC3 ring covers")
TWO = dict(BASE, **{"E1.9": (300, -300), "E1.10": (500, 200)})
t, logs = tactician()
gs = run(t, scene(300, TWO), fc3=True)
c6 = lines(logs, "GH4: mass on E1.1")
check("6a: both flanks open: commit with 'cover: FC3 ring (in .. s, his nearest .. s, value ..)'",
      mass(gs) is not None and len(c6) == 1 and "cover: FC3 ring (in " in c6[0], logs)
check("6b: the ring request is fresh and FC3 forms the ring the same tick ('FC3 ring' groups)",
      GF.ring_req(t, 300) and len(named(gs, "FC3 ring")) >= 3, [x.get("name") for x in gs])

print("--- 7. (d) during the strike his foot comes within 15 s of the fight: withdraw")
t, logs = tactician()
run(t, scene(300, BASE))
COME = dict(BASE, **{"E1.8": (-22, 359)})   # 40 m from him: about 10 s
gs = run(t, scene(303, COME))
check("7a: 'GH4: withdraw (E1.8 reaches the fight in .. s)', every rider gets 'GH2 back <id>' (no attack)",
      any(x.startswith("GH4: withdraw (E1.8 reaches the fight in") for x in logs)
      and named(gs, "GH2 back") == set(RIDERS) and mass(gs) is None, (logs[-2:], gs))
job = (t.__dict__.get("_gh2") or {}).get("job") or {}
pts = (job.get("back") or {}).get("pts") or {}
HOME = dict(COME, **{u: tuple(pts[u][-1]) for u in RIDERS if u in pts})
gs = run(t, scene(306, HOME))
check("7b: riders at their withdraw points: the strike stops, the riders are released to their old tasks",
      (t.__dict__.get("_gh2") or {}).get("job") is None and any("GH4 riders back at our line" in x for x in logs)
      and (AC.claim_of(t, "A1.4") or {}).get("src") != "GH2", logs[-2:])

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
