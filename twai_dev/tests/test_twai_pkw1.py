"""test_twai_pkw1.py - PKW1: own pikes as one unbroken pike wall in line 1 (twai_pikewall.py, owner rule 21.11.).
(Package ID PKW1: test_twai_pw1.py is the pila wall PW1.) Synthetic scenes in metres, bearing 0 = facing +z, the line
faces +z from the anchor (0, 0), types from twai_units.json (Gre_Bronze_Shield_Pike is a real pike by twai_pikes).
Start: python twai_dev\\tests\\test_twai_pkw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbclaim as ACL
import twai_exec as X
import twai_linekeep as LK
import twai_pikewall as PKW
import twai_marchline as MLN
MLN.PKW2_ON = False   # PKW2 replaces PKW1's waits and walks the wall to its depth step by step (test_twai_pkw2.py); these checks pin PKW1's own wait and one-step depth rule
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, SWORD, CAV, GEN = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Gal_Medium_Cav", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="hold", posture="defend"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def slots_of(groups, st):
    """Executor slots of all move groups after the tactician's 5 m rounding, plus resolve_overlaps warnings."""
    plan = {"intent": "t", "groups": [dict(g) for g in groups]}
    ex = X.Executor()
    warn = ex.set_plan(plan, st)
    out = {}
    for g in ex.groups:
        out.update(g.get("slots") or {})
    return out, warn


def lat_edges(st, sl, uid):
    w = st["by_id"][uid]["width"] or X.DEFAULT_WIDTH
    return sl[uid][0] - w / 2.0, sl[uid][0] + w / 2.0


LINE = {"A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1", "A1.1": "general"}


def march_scene(tick=5, dz5=0.0):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", PIKE, -100, 0), unit("A1.3", SWORD, -50, 0),
          unit("A1.4", SWORD, 0, 0), unit("A1.5", PIKE, 50, dz5), unit("A1.6", SWORD, 100, 0),
          unit("E1.1", SWORD, -60, 700), unit("E1.2", SWORD, 60, 700)]
    return scene(tick, us)


print("--- 1. two pikes not adjacent in the line become adjacent, gap at most 2 m (full Tactician.step)")
logs = []
st = march_scene()
t = tactician(logs, LINE, st)
t.step(st)
G = t.last_groups
wall = next((g for g in G if g["name"] == PKW.WALL), None)
check("1a: a 'Line 1 pike wall' group holds both pikes A1.2 and A1.5", wall is not None and set(wall["units"]) == {"A1.2", "A1.5"},
      [(g["name"], g["units"]) for g in G])
sl, warn = slots_of(G, st)
xs = sorted((sl[u][0], u) for u in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6") if u in sl)
order = [u for _x, u in xs]
i2, i5 = order.index("A1.2") if "A1.2" in order else -9, order.index("A1.5") if "A1.5" in order else 9
check("1b: the pikes are neighbours in the line order", abs(i2 - i5) == 1, order)
a, b = sorted(("A1.2", "A1.5"), key=lambda u: sl.get(u, (0, 0))[0])
gap = lat_edges(st, sl, b)[0] - lat_edges(st, sl, a)[1] if a in sl and b in sl else 99
check("1c: gap between the two pikes at most PKW1_GAP_M (2 m) and no overlap", -0.01 <= gap <= PKW.PKW1_GAP_M + 0.01, gap)
gaps = [lat_edges(st, sl, order[k + 1])[0] - lat_edges(st, sl, order[k])[1] for k in range(len(order) - 1)]
check("1d: the executor pushes no line 1 group back (its 6 m clash rule); every neighbour gap 0 to 10 m (CO1_GAP_M)",
      not any("shifted back" in w and "Line 1" in w for w in warn) and all(-0.01 <= g <= 10.01 for g in gaps), (warn, gaps))
cx = sum(sl[u][0] for u in order) / len(order)
check("1e: the line centre stays at the anchor (within 6 m); one log line names the wall", abs(cx) <= 6.0
      and sum(1 for l in logs if l.startswith("PKW1: pike wall A1.2, A1.5")) == 1, (cx, [l for l in logs if "PKW1" in l]))
c = ACL.claim_of(t, "A1.2", st["tick"])
check("1f: wall units hold a safety claim: H2 and PK1 flank recruits may not take them, a PK1 front take may",
      c is not None and c["cls"] == "safety" and not ACL.may_take(t, "A1.2", "H2", st["tick"])
      and not ACL.may_take(t, "A1.5", "PK1", st["tick"]) and ACL.may_take(t, "A1.2", "safety", st["tick"]), c)

logs = []
st = march_scene()
st["units"].append(unit("A1.7", PIKE, 10, -130))
st["by_id"]["A1.7"] = st["units"][-1]
t = tactician(logs, dict(LINE, **{"A1.7": "reserve"}), st)
t.step(st)
wall = next((g for g in t.last_groups if g["name"] == PKW.WALL), None)
sl, _w = slots_of(t.last_groups, st)
order = [u for _x, u in sorted((sl[u][0], u) for u in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7") if u in sl)]
pos = sorted(order.index(u) for u in ("A1.2", "A1.5", "A1.7") if u in order)
check("1g: a reserve pike (owner: all pikes) joins the wall in line 1 next to the line 1 pikes (3 neighbours in the "
      "line order), logged", wall is not None and set(wall["units"]) == {"A1.2", "A1.5", "A1.7"} and len(pos) == 3
      and pos[2] - pos[0] == 2 and any(l.startswith("PKW1: A1.7 back into the pike wall") for l in logs),
      (wall, order, [l for l in logs if "PKW1" in l]))

print("--- 2. the wall marches at the pace of its slowest unit")
logs = []
st = march_scene(dz5=10.0)
t = tactician(logs, LINE, st)
t.anchor, t.face = (0.0, 40.0), (0.0, 340.0)   # the line steps 40 m forward
t.step(st)
g5 = gof(t.last_groups).get("A1.5")
check("2a: the pike 10 m ahead of the other pike waits ('Line 1 pike wall waits': halt, or with GT2 PKW1_SLOTWAIT_ON "
      "a move onto its slot lateral at its depth), logged once",
      g5 is not None and g5["name"] == PKW.WALL + " waits" and (g5["task"] == "halt" or (
          PKW.PKW1_SLOTWAIT_ON and g5["task"] == "move" and abs(g5["positions"][0]["z"] - 10.0) < 0.6))
      and sum(1 for l in logs if l.startswith("PKW1: A1.5 waits")) == 1, (g5, [l for l in logs if "PKW1" in l]))
check("2b: the rear pike A1.2 walks on in the wall", gof(t.last_groups).get("A1.2", {}).get("name") == PKW.WALL,
      gof(t.last_groups).get("A1.2"))
st2 = march_scene(tick=6, dz5=3.0)
t.step(st2)
w3 = gof(t.last_groups).get("A1.5", {}).get("name")
st3 = march_scene(tick=7, dz5=0.0)
t.step(st3)
check("2c: still waits 3 m ahead; level with the rear pike it walks in the wall again (the wall line has caught up)",
      w3 == PKW.WALL + " waits" and gof(t.last_groups).get("A1.5", {}).get("name") == PKW.WALL,
      (w3, gof(t.last_groups).get("A1.5")))

print("--- 3. in contact: side jobs no longer take a pike from the wall (late pass on given groups)")


def battle(groups, extra=(), gen_at=(0, -80), dz=0.0):
    us = [unit("A1.1", GEN, gen_at[0], gen_at[1], 100), unit("A1.2", PIKE, -22, dz), unit("A1.5", PIKE, 22, 0),
          unit("A1.3", SWORD, -120, 0), unit("E1.1", SWORD, -22, 140), unit("E1.2", SWORD, 22, 140),
          unit("E1.3", CAV, 200, 60)] + list(extra)
    st = scene(50, us)
    logs = []
    t = tactician(logs, LINE, st, phase="engage", posture="attack")
    gs = [dict(g) for g in groups]
    PKW.apply(t, st, gs, t.foes(st))
    return t, st, gs, logs


def attack(uid, eid, name, **kw):
    g = {"name": name, "units": [uid], "task": "attack", "target": eid, "run": True, "on_target_lost": "nearest"}
    g.update(kw)
    return g


base = [attack("A1.5", "E1.2", "Pair A1.5"), attack("A1.3", "E1.1", "Pair A1.3")]
t, st, gs, logs = battle(base + [attack("A1.2", "E1.3", "Flank A1.2", attack_from="flank")])
o = gof(gs)
check("3a: a flank job on cavalry no longer takes the pike A1.2: back in the wall, logged "
      "'PKW1: A1.2 back into the pike wall (Flank A1.2 on E1.3)'", o.get("A1.2", {}).get("name", "").startswith(PKW.WALL)
      and any(l.startswith("PKW1: A1.2 back into the pike wall (Flank A1.2 on E1.3)") for l in logs), (o.get("A1.2"), logs))
t, st, gs, logs = battle(base + [attack("A1.2", "E1.3", "EL2 help A1.2")])
check("3b: an EL2 help no longer takes the pike A1.2", gof(gs).get("A1.2", {}).get("name", "").startswith(PKW.WALL),
      gof(gs).get("A1.2"))
t, st, gs, logs = battle(base + [attack("A1.2", "E1.3", "Guard general GE1 A1.2")], gen_at=(-22, 10))
check("3c: GE1 emergency, the general 10 m from the pike: the pike may help him",
      gof(gs).get("A1.2", {}).get("name") == "Guard general GE1 A1.2", gof(gs).get("A1.2"))
t, st, gs, logs = battle(base + [attack("A1.2", "E1.3", "Guard general GE2 A1.2")], gen_at=(-22, -60))
check("3d: GE2 emergency, the general 60 m away: the pike stays in the wall",
      gof(gs).get("A1.2", {}).get("name", "").startswith(PKW.WALL), gof(gs).get("A1.2"))
t = None
us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", PIKE, -22, 0), unit("A1.5", PIKE, 22, 0), unit("E1.3", CAV, 200, 60),
      unit("E1.1", SWORD, -22, 140)]
st = scene(50, us)
logs = []
t = tactician(logs, LINE, st, phase="engage", posture="attack")
t.directives["A1.2"] = ({"action": "attack", "target": "E1.3"}, 80, 40)
gs = [attack("A1.2", "E1.3", "Claude: A1.2"), attack("A1.5", "E1.1", "Pair A1.5")]
import twai_blockattack as BA  # noqa: E402  (pin: the owner rule of 22.11., BA1, replaces the 21.11. drop)
BA.BA1_ON = False
PKW.apply(t, st, gs, t.foes(st))
BA.BA1_ON = True
check("3e: a Claude directive for a single pike unit is dropped (directive gone, pike in the wall), logged "
      "'PKW1: directive for pikes A1.2 dropped, the pike wall stays (owner rule 21.11.)'",
      "A1.2" not in t.directives and gof(gs).get("A1.2", {}).get("name", "").startswith(PKW.WALL)
      and "PKW1: directive for pikes A1.2 dropped, the pike wall stays (owner rule 21.11.)" in logs,
      (t.directives, gof(gs).get("A1.2"), logs))
t, st, gs, logs = battle(base + [attack("A1.2", "E1.9", "Pair A1.2")], extra=[unit("E1.9", SWORD, -22, 18)])
check("3f: a pike in melee stays in its fight", gof(gs).get("A1.2", {}).get("name") == "Pair A1.2", gof(gs).get("A1.2"))
t, st, gs, logs = battle(base + [{"name": "PK1 hold A1.2", "units": ["A1.2"], "task": "move", "to": [-22, -10],
                                  "shape": "free", "positions": [{"unit": "A1.2", "x": -22, "z": -10}]}])
check("3g: PK1's holder in front of an enemy pike keeps its PK1 job", gof(gs).get("A1.2", {}).get("name") == "PK1 hold A1.2",
      gof(gs).get("A1.2"))
t, st, gs, logs = battle([attack("A1.2", "E1.3", "Plan: A1.2"), {"name": "Withdraw A1.5", "units": ["A1.5"],
                                                                "task": "withdraw"}, attack("A1.3", "E1.1", "Pair A1.3")])
check("3h: a plan task and an exit group are not touched", gof(gs).get("A1.2", {}).get("name") == "Plan: A1.2"
      and gof(gs).get("A1.5", {}).get("name") == "Withdraw A1.5", (gof(gs).get("A1.2"), gof(gs).get("A1.5")))

print("--- 4. the wall fights the enemy in front of it, no pursuit beyond 30 m, reforms after a rout")
import twai_pairfront as PRF  # noqa: E402
PR1_WAS, PRF.PR1_ON = PRF.PR1_ON, False   # 4a, 4b: the wall's own contact rule; with PR1 (owner rule 4, 21.11.) a unit
t, st, gs, logs = battle([attack("A1.2", "E1.3", "Pair A1.2"), attack("A1.5", "E1.2", "Pair A1.5")],   # attacks only
                         extra=[unit("E1.4", SWORD, -22, 28)])   # within 25 m (test_twai_pr1, test_twai_phx1 2d, 2e)
PRF.PR1_ON = PR1_WAS
g2 = gof(gs).get("A1.2", {})
check("4a: enemy 28 m in front of A1.2 (within PKW1_CHASE_M beyond the wall line): A1.2 attacks it, at a run, "
      "halt when it is lost", g2.get("task") == "attack" and g2.get("target") == "E1.4" and g2.get("on_target_lost") == "halt",
      g2)
g5 = gof(gs).get("A1.5", {})
check("4b: enemy 140 m in front of A1.5: no chase, the wall advances (move, at most 30 m beyond the wall line)",
      g5.get("task") == "move" and g5.get("name", "").startswith(PKW.WALL) and g5["to"][1] <= 30.0 + 0.01, g5)
t, st, gs, logs = battle([attack("A1.2", "E1.3", "Pair A1.2"), attack("A1.5", "E1.3", "Pair A1.5")], dz=-8.0)
ws = [g for g in gs if g["name"].startswith(PKW.WALL)]
st["units"] = [u for u in st["units"] if u["id"] not in ("E1.1", "E1.2")]
st["by_id"] = {u["id"]: u for u in st["units"]}
gs = [attack("A1.2", "E1.3", "Pair A1.2"), attack("A1.5", "E1.3", "Pair A1.5")]
PKW.apply(t, st, gs, t.foes(st))
wg = next((g for g in gs if g["name"] == PKW.WALL), None)
check("4c: nothing in front of the wall (his foot routed): the wall reforms on its line as one group (both pikes, the "
      "rearmost pike's depth, not behind the anchor)", wg is not None and set(wg["units"]) == {"A1.2", "A1.5"}
      and abs(wg["to"][1] - 0.0) <= 0.01, wg)

print("--- 5. switch off, siege, deployment, errors")
PKW.PKW1_ON = False
logs = []
st = march_scene()
t = tactician(logs, LINE, st)
t.step(st)
check("5a: switch off: no wall group, Line 1 holds all five line units as before",
      not any(g["name"].startswith(PKW.WALL) for g in t.last_groups)
      and set(next(g for g in t.last_groups if g["name"] == "Line 1")["units"]) == {"A1.2", "A1.3", "A1.4", "A1.5", "A1.6"},
      [(g["name"], g["units"]) for g in t.last_groups])
PKW.PKW1_ON = True
t, st, gs, logs = battle(base + [attack("A1.2", "E1.3", "Flank A1.2", attack_from="flank")])
t.siege_def = lambda: True
gs = base + [attack("A1.2", "E1.3", "Flank A1.2", attack_from="flank")]
before = [dict(g) for g in gs]
PKW.apply(t, st, gs, t.foes(st))
siege_ok = gs == before
t, st, gs, logs = battle([])
st["phase"] = "deploy"
gs = base + [attack("A1.2", "E1.3", "Flank A1.2")]
before = [dict(g) for g in gs]
PKW.apply(t, st, gs, t.foes(st))
check("5b: siege and deployment: groups unchanged", siege_ok and gs == before, gs)
logs = []
t2 = tactician(logs, LINE, st, phase="engage")
bad = scene(50, [unit("A1.2", PIKE, 0, 0)])
bad["units"][0]["x"] = None
try:
    PKW.apply(t2, bad, [{"name": None, "units": ["A1.2", "A1.9"]}], [])
    ok = True
except Exception as e:  # noqa
    ok = False
check("5c: broken input never raises (logged as PKW1 error)", ok and any(l.startswith("PKW1 error") for l in logs), logs)
txt = open(os.path.join(MOD_CODE, "strategy_field.md"), encoding="utf-8").read()
check("5d: strategy_field.md tells Claude: own pikes form one unbroken wall in line 1; switch on by default",
      "Own pikes always form one unbroken wall in line 1; do not give single pike units flank or rear tasks." in txt
      and PKW.PKW1_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
