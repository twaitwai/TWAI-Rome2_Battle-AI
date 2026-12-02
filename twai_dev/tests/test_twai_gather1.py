"""test_twai_gather1.py - GATHER1: own reinforcements far from the main army: both parts meet half way, away from him,
form one line, then the normal engine (twai_gather.py, switch GATHER1_ON, hook in Tactician.step after PV1).
Game test 20261202_003728 battle 2: reinforcements A1.13-A1.26 spawned about 400 m behind the main army at about
(600, -270) and walked to their slots, they arrived just before contact.
Synthetic positions in metres, types and speeds from twai_units.json. Section G runs Tactician.step plus the Executor.
Start: python twai_dev\\tests\\test_twai_gather1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_gather as G
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, MIL, ARM, GEN, HAS, CAV = ("Gre_Hoplites", "GAR_Gre_Citizen_Militia", "GAR_Gre_Armed_Citizens", "Rom_General",
                                "Rom_Hastati", "Rom_Equites")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=90):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 270.0 if uid[0] == "A" else 90.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


def main_army(dx=0.0, dz=0.0):
    """Battle 2: the main army about (270, 0), facing west to him."""
    return [unit("A1.1", GEN, 340 + dx, dz, 40)] + [unit("A1.%d" % (i + 2), HOP, 270 + dx, -60 + 30 * i + dz)
                                                   for i in range(5)]


def reinf(ids=(13, 14, 15, 16), at=(605.0, -300.0)):
    """Battle 2: the reinforcements spawn at about (600, -270)."""
    return [unit("A1.%d" % n, MIL if n < 16 else ARM, at[0], at[1] + 20 * k, 70) for k, n in enumerate(ids)]


def enemy(x=-350.0, z=0.0):
    return [unit("E1.1", GEN, x - 60, z, 40), unit("E1.2", HAS, x, z - 30), unit("E1.3", HAS, x, z + 30)]


def scene(tick, us, phase="battle"):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": phase}


def tactician(logs, kind="field", btype="land_normal"):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": "defender", "battle_type": btype}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.plan = {"intent": "x", "posture": "defend", "anchor": [270.0, 0.0], "face": [-30.0, 0.0]}
    t.anchor, t.face, t.front_ref = (270.0, 0.0), (-30.0, 0.0), None
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2"}
    t.notes, t.tick = {}, 10
    return t


def fresh(main=None, foes=None, kind="field", btype="land_normal"):
    """Tactician after the first battle tick (the main army is the base)."""
    logs = []
    t = tactician(logs, kind, btype)
    us = (main or main_army()) + (foes if foes is not None else enemy())
    st = scene(10, us)
    t.init_men = {u["id"]: u["men"] for u in us}
    G.update(t, st)
    return t, logs


def upd(t, tick, us, phase="battle"):
    st = scene(tick, us, phase)
    t.tick = tick
    G.update(t, st)
    return st


def ep(t):
    return (t.__dict__.get("_gather1") or {}).get("ep")


def glog(logs, word=""):
    return [x for x in logs if x.startswith("GATHER1") and word in x]


def seg_dist(p, a, b):
    return T.seg_point_dist(p, a, b)


def cent(us):
    return T.centroid((u["x"], u["z"]) for u in us)


print("--- A. detection of arrived parts")
logs = []
t = tactician(logs)
upd(t, 1, main_army() + enemy(), phase="deploy")
upd(t, 2, main_army() + reinf() + enemy(), phase="deploy")
upd(t, 10, main_army() + reinf() + enemy())
upd(t, 11, main_army() + reinf() + enemy())
check("A1 deployment and the first battle tick: every own unit is the main army, no gather",
      {"A1.2", "A1.13"} <= t._gather1["base"] and ep(t) is None and not glog(logs), (t._gather1, logs))
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
e = ep(t)
check("A2 four units appear 447 m away, enemy far: a gather starts, logged with ids, distance, point and ETAs",
      e is not None and e["ids"] == {"A1.13", "A1.14", "A1.15", "A1.16"}
      and any(x.startswith("GATHER1: reinforcements A1.13-A1.16 arrived 4") and "meet at (" in x
              and "join ETA" in x and "vs his" in x for x in logs), (e, logs))
t, logs = fresh()
upd(t, 11, main_army() + reinf() + reinf((17, 18, 19), at=(300.0, 500.0)) + enemy())
e3 = ep(t)
t, logs = fresh()
upd(t, 11, main_army() + reinf((13, 14)) + enemy())
check("A3 two arrived clusters: the biggest far one is the part; two arrived units only (under MIN_UNITS): nothing",
      e3 is not None and e3["ids"] == {"A1.13", "A1.14", "A1.15", "A1.16"} and ep(t) is None and not glog(logs),
      (e3, logs))

print("--- B. gate")
t, logs = fresh()
upd(t, 11, main_army() + reinf(at=(420.0, -100.0)) + enemy())
check("B1 arrived part 200 m from the main army (under GATHER1_SPLIT_M): no gather, no log",
      ep(t) is None and not glog(logs), logs)
t, logs = fresh(foes=enemy(x=0.0))
upd(t, 11, main_army() + reinf() + enemy(x=0.0))
check("B2 his foot 270 m from the main army: no gather, logged with both ETAs, anchor unchanged",
      ep(t) is None and any("no gather (join ETA" in x for x in glog(logs)) and t.anchor == (270.0, 0.0), logs)
t, logs = fresh(btype="river_crossing_battle")
upd(t, 11, main_army() + reinf() + enemy())
check("B3 no plain field battle (river crossing): no gather", ep(t) is None and not glog(logs), logs)
foes = enemy() + [unit("E1.4", HAS, 250, 0)]
t, logs = fresh(foes=foes)
upd(t, 11, main_army() + reinf() + foes)
b4 = ep(t) is None and any("no gather (contact (A1." in x for x in glog(logs)) and t.anchor == (270.0, 0.0)
t, logs = fresh()
t.phase = "engage"
upd(t, 11, main_army() + reinf() + enemy())
check("B4 an own unit in melee (E1.4 touches A1.3) or phase engage: no gather, no anchor move",
      b4 and ep(t) is None and t.anchor == (270.0, 0.0), logs)

print("--- C. meeting point")
t, logs = fresh()
us = main_army() + reinf() + enemy()
upd(t, 11, us)
mc = cent([u for u in us if u["id"] in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6")])
ac = cent(reinf())
pt = ep(t)["pt"]
fv = T.norm(t.face[0] - t.anchor[0], t.face[1] - t.anchor[1])
hv = T.norm(-350 - pt[0], 0 - pt[1])
check("C1 the point lies on the segment between the parts, strictly between; anchor there, face at his centre",
      seg_dist(pt, mc, ac) < 2.0 and 50 < T.dist(pt, mc) < T.dist(mc, ac) - 50 and t.anchor == pt
      and T.angle_between(fv, hv) < 3.0, (pt, mc, ac, fv, hv))
main0 = [unit("A1.1", GEN, 0, 60, 40)] + [unit("A1.%d" % (i + 2), HOP, -60 + 30 * i, 0) for i in range(5)]
foes = [unit("E1.2", HAS, 200, -550), unit("E1.3", HAS, 230, -550)]
t, logs = fresh(main=main0, foes=foes)
part = reinf(at=(400.0, -30.0))
upd(t, 11, main0 + part + foes)
pt = ep(t)["pt"] if ep(t) else None
need = min(min(T.dist(c, (e["x"], e["z"])) for e in foes) for c in (cent(main0[1:]), cent(part)))
check("C2 the half way point would be closer to him than both parts: pushed back away from him",
      pt is not None and min(T.dist(pt, (e["x"], e["z"])) for e in foes) >= need - 1.0 and pt[1] > 10.0,
      (pt, need, logs))
main1 = [unit("A1.1", GEN, 0, 60, 40)] + [unit("A1.%d" % (i + 2), HOP, -60 + 30 * i, 0) for i in range(5)]
cav = [unit("A1.%d" % n, CAV, 400, 20 * k) for k, n in enumerate((13, 14, 15))]
t, logs = fresh(main=main1, foes=enemy(x=-700.0))
upd(t, 11, main1 + cav + enemy(x=-700.0))
pt = ep(t)["pt"] if ep(t) else None
check("C3 fast riders arrive: the point lies nearer the slow main army (both arrive together)",
      pt is not None and T.dist(pt, cent(main1[1:])) < 0.4 * T.dist(cent(main1[1:]), cent(cav)), (pt, logs))

print("--- D. both parts move there")
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
pt = ep(t)["pt"]
check("D1 role-less arrived units get the default plan roles (logged once)",
      all(t.roles.get(u) for u in ("A1.13", "A1.14", "A1.15", "A1.16"))
      and len(glog(logs, "roles for the arrived part")) == 1, (t.roles, logs))
t.anchor, t.face = (300.0, 40.0), (0.0, 140.0)   # another writer (LA1, advance step, set_plan) moves the anchor
upd(t, 12, main_army() + reinf() + enemy())
fv = T.norm(t.face[0] - t.anchor[0], t.face[1] - t.anchor[1])
check("D2 the anchor goes back to the meeting point every tick, the writer's facing is kept",
      t.anchor == pt and T.angle_between(fv, T.norm(-300.0, 100.0)) < 1.0, (t.anchor, t.face))
t.phase_since = 0
upd(t, 13, main_army() + reinf() + enemy())
check("D3 phase hold -> form at the start, the form phase is held open (RN1 runs the forming groups)",
      t.phase == "form" and t.phase_since == 13 and any(x.startswith("Phase hold -> form") for x in logs),
      (t.phase, t.phase_since))

print("--- E. join, abort, later arrivals")
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
pt = ep(t)["pt"]
upd(t, 12, main_army() + reinf((17,), at=(560.0, -260.0)) + reinf() + enemy())
check("E1 a later arrival near the part joins it and gets a role",
      "A1.17" in ep(t)["ids"] and t.roles.get("A1.17") and glog(logs, "A1.17 join the arrived part"), (ep(t), logs))
at_pt = main_army(dx=pt[0] - 280.0, dz=pt[1]) + reinf((13, 14, 15, 16, 17), at=(pt[0] + 20.0, pt[1] - 40.0))
upd(t, 60, at_pt + enemy())
t.anchor = (pt[0] - 30.0, pt[1])   # the advance step after the join
upd(t, 61, at_pt + enemy())
check("E2 both parts at the point: joined, line formed; the anchor stays, then the engine moves it freely",
      ep(t) is None and glog(logs, "GATHER1: joined, line formed") and t.anchor == (pt[0] - 30.0, pt[1]), logs)
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
upd(t, 12, main_army() + reinf() + enemy(x=80.0))
check("E3 he closes in (190 m from the main army): abort, anchor back to the plan anchor",
      ep(t) is None and glog(logs, "GATHER1: abort (he can reach a part first") and t.anchor == (270.0, 0.0)
      and t.face == (-30.0, 0.0), logs)
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
upd(t, 12, main_army() + reinf() + enemy() + [unit("E1.5", HAS, 270, 20)])
check("E4 contact (E1.5 touches A1.4): abort at once, anchor back", ep(t) is None
      and glog(logs, "GATHER1: abort (contact (A1.") and t.anchor == (270.0, 0.0), logs)
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
pt = ep(t)["pt"]
upd(t, 11 + int(G.GATHER1_MAX_S) + 1, main_army(dx=pt[0] - 330.0, dz=pt[1]) + reinf() + enemy())
check("E5 after GATHER1_MAX_S: abort (time); the main army stands nearer the point: the anchor stays there",
      ep(t) is None and glog(logs, "GATHER1: abort (time") and t.anchor == pt, logs)

t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
pt = ep(t)["pt"]
near = main_army(dx=pt[0] - 280.0, dz=pt[1]) + reinf(at=(pt[0] + 110.0, pt[1] - 30.0)) + enemy()
upd(t, 15, near)
still = ep(t) is not None
t.ex_status = {u["id"]: "on slot" for u in near if u["side"] == "A"}   # the reserve-heavy part stands at its slots
upd(t, 16, near)
check("E6 join by the engine's rule: the arrived part stands 110 m back (its slots), on slot in the executor status",
      still and ep(t) is None and glog(logs, "GATHER1: joined, line formed"), logs)
t, logs = fresh()
upd(t, 11, main_army() + reinf() + enemy())
t._two1 = {"mode": "split", "main": set()}
upd(t, 12, main_army() + reinf() + enemy())
check("E7 TWO1 takes a second front during the gather: the gather ends, the anchor goes back",
      ep(t) is None and glog(logs, "GATHER1: abort (TWO1 fights two fronts") and t.anchor == (270.0, 0.0), logs)

print("--- F/G. switch off and full Tactician.step (battle 2 geometry)")


def g_scene(tick):
    us = main_army() + enemy()
    if tick >= 11:
        us += reinf((13, 14, 15), at=(605.0, -300.0))
    if tick >= 13:
        us += reinf((16, 17), at=(600.0, -240.0))
    return scene(tick, us)


def g_run(n=5, form_at=None):
    """n full steps; from step form_at on every own unit stands at its last executor move target (the line formed)."""
    logs = []
    t = tactician(logs)
    st = g_scene(10)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    ex, o, at = X.Executor(), {}, {}
    for k in range(n):
        st = g_scene(10 + k)
        for u in st["units"]:
            if u["id"] in at:
                u["x"], u["z"] = at[u["id"]]
        plan, _ = t.step(st, ex.status)
        if plan:
            ex.set_plan(plan, st)
        o = ex.step(st)
        if form_at is not None and k >= form_at:
            at.update({u: (v[1], v[2]) for u, v in o.items() if u[0] == "A" and v and v[0] == "move"})
    return t, o, logs


G.GATHER1_ON = False
T.LT.LATE1_ON = False   # LATE1 (02.12.) gives the role-less A1.16 its default role; F1 pins the old GATHER1-off world
try:
    t_off, o_off, l_off = g_run()
finally:
    G.GATHER1_ON = True
    T.LT.LATE1_ON = True
check("F1 switch off: no state, no log, the anchor stays; A1.13 (BO1 block) walks to the old line, A1.16 has no role",
      "_gather1" not in t_off.__dict__ and not glog(l_off) and t_off.anchor == (270.0, 0.0)
      and o_off["A1.13"][0] == "move" and abs(o_off["A1.13"][1] - 270.0) < 30.0 and not t_off.roles.get("A1.16"),
      (o_off.get("A1.13"), glog(l_off)))
t_on, o_on, l_on = g_run()
e = t_on._gather1
pt = t_on.anchor
check("G1 full step: the gather starts with A1.13-A1.15, A1.16 and A1.17 join; the point lies between the parts",
      glog(l_on, "reinforcements A1.13-A1.15 arrived") and glog(l_on, "join the arrived part")
      and e["ep"] and {"A1.16", "A1.17"} <= e["ep"]["ids"] and 330.0 < pt[0] < 540.0 and -250.0 < pt[1] < -50.0,
      (pt, glog(l_on)))
moving = {u: o_on.get(u) for u in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.13", "A1.14", "A1.15", "A1.16",
                                   "A1.17")}
check("G2 executor: every foot unit of both parts marches to a spot within 140 m of the meeting point",
      all(v and v[0] == "move" and math.hypot(v[1] - pt[0], v[2] - pt[1]) < 140.0 for v in moving.values()),
      (pt, moving))
check("G3 the main army walks back from his side towards the point (east), the arrived part west towards it",
      all(o_on[u][1] > 300.0 for u in ("A1.2", "A1.3", "A1.4")) and all(o_on[u][1] < 560.0
                                                                       for u in ("A1.13", "A1.14", "A1.15")),
      {u: o_on[u][:3] for u in ("A1.2", "A1.13")})

t_f, o_f, l_f = g_run(14, form_at=6)
check("G4 every unit at its executor target (line formed): joined, line formed; the anchor stays at the point",
      glog(l_f, "GATHER1: joined, line formed") and not t_f._gather1["ep"] and t_f.anchor == pt
      and not glog(l_f, "abort"), (t_f.anchor, glog(l_f)))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
