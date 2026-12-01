"""test_twai_msh1.py - MSH1 (owner wish 01.12.): missiles shoot shielded enemies from the open side, foot from half range
(twai_shieldside.py). Synthetic situations (positions in metres, types from twai_units.json). Own side faces +z, the
enemy faces -z: his right is -x, his left +x. Start: python twai_dev\\tests\\test_twai_msh1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_exec as X
import twai_mcover as MC
import twai_shieldside as MSH
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
SWITCH = MSH.MSH1_ON
MSH.MSH1_ON = True


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SHIELD, BARE = "Gal_Shortswordsmen", "3c_Goth_Gothic_Falxmen"   # shield_block 65 / at most 15 (unit db)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati_Early_Allied", "inf"), "A1.10": ("3c_Aux_Archers", "ranged"),
         "A1.11": ("3c_Ala_Alani_Amazonian_Archers", "cav"), "E1.1": ("Gal_Medium_Cav", "cav")}


def unit(uid, x, z, typ=None, **kw):
    t, kind = TYPES.get(uid, (typ or SHIELD, "inf"))
    d = DB.get(typ or t)
    u = {"id": uid, "side": uid[0], "type": typ or t, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 120, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": 40.0, "hidden": False, "under_fire": False,
         "range": (d.get("missile") or {}).get("range"), "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def base(etype=SHIELD, extra=()):
    """A1.2 / A1.3 in melee with E1.5 / E1.4; the archers A1.10 on the own right (covered by A1.3 for MS1), in E1.4's
    left (covered) arc."""
    us = [unit("A1.1", 0, -220), unit("A1.2", -30, 0), unit("A1.3", 30, 0), unit("A1.10", 85, -15),
          unit("E1.5", -30, 15, etype), unit("E1.4", 30, 15, etype)]
    return scene(300, us + list(extra))


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.10": "missile"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {}
    t.notes, t.tick = {}, 300
    return t


def ang(t, p):
    return MSH.angle_of(t, {"x": p[0], "z": p[1]})


print("--- 1. arcs, pick penalty, way round")
check("covered: front 0, right 30, left -80; open: right 50, left -100, rear 180",
      all(MSH.covered(a) for a in (0, 30, -80)) and not any(MSH.covered(a) for a in (50, -100, 180)))
st = base()
E4, A10 = st["by_id"]["E1.4"], st["by_id"]["A1.10"]
t = tactician([])
check("A1.10 stands in E1.4's left arc (-61 deg)", -65 < ang(E4, (A10["x"], A10["z"])) < -55, ang(E4, (85, -15)))
pen = MSH.pick_pen(t, A10, E4)
side = unit("A1.10", -90, 5)   # E1.4's right side: +70 deg
bare = unit("E1.4", 30, 15, BARE)
check("pick penalty (tie-break) 30 m x 65 %% = 19.5 m in the covered arc, 0 from his right side, 0 on an unshielded target",
      abs(pen - 19.5) < 0.1 and MSH.pick_pen(t, side, E4) == 0.0 and MSH.pick_pen(t, A10, bare) == 0.0,
      (pen, MSH.pick_pen(t, side, E4), MSH.pick_pen(t, A10, bare)))
on = SP.missile_focus_m(t, A10, E4, [E4])
MSH.MSH1_ON = False
off = SP.missile_focus_m(t, A10, E4, [E4])
MSH.MSH1_ON = True
check("startplan.missile_focus_m carries it (all three missile picks): on 19.5 m less than off", abs((off - on) - 19.5)
      < 0.1, (on, off))
check("way round: -30 -> -110 is 80 deg, 10 -> 65 is 55 deg, -30 -> 65 never across the front (265 deg)",
      MSH.travel(-30, -110)[0] == 80 and MSH.travel(10, 65)[0] == 55 and MSH.travel(-30, 65)[0] == 265)

print("--- 2. no idle wait (Z13z7) for a shield facing the archers")
check("no_wait: bound shielded E1.4 has A1.10 in its covered arc", MSH.no_wait(t, st, A10, t.foes(st)))
stb = base(BARE)
check("no_wait: not for unshielded enemies", not MSH.no_wait(tactician([]), stb, stb["by_id"]["A1.10"], t.foes(stb)))
stc = base(extra=[unit("E1.1", 200, 40)])
check("no_wait: not with free enemy cavalry within 150 m", not MSH.no_wait(t, stc, stc["by_id"]["A1.10"], t.foes(stc)))

print("--- 3. executor run-up of shooters (fix c)")
st["msh1"] = {"A1.10": {"r": 76.0, "target": "E1.4"}}   # half range as section 4 gives it (keep range 76 - 30)
m = {"since": 300, "phase": None, "group": {"units": ["A1.10"], "keep_range_m": 46, "attack_from": "flank"}}
p = X.Executor.flank_point(None, A10, E4, "flank", copy.deepcopy(m), st)
check("left arc: a point beyond 90 deg on his left, MS1-covered by A1.3, outside the keep range (51 to 76 m)",
      p is not None and ang(E4, p) < -90 and 51 <= math.dist(p, (30, 15)) <= 76.5 and math.dist(p, (30, 0)) <= 70,
      (p, p and ang(E4, p)))
rs = scene(300, [unit("A1.1", 0, -220), unit("A1.3", 30, 0), unit("A1.10", -10, -55), unit("E1.4", 30, 15)])
p2 = X.Executor.flank_point(None, rs["by_id"]["A1.10"], rs["by_id"]["E1.4"], "flank", copy.deepcopy(m), rs)
check("his front right (+30 deg): the short way to his open right (> 45 deg)", p2 is not None
      and ang(E4, p2) > 45, (p2, p2 and ang(E4, p2)))
good = unit("A1.10", -50, 40)   # his right side, about +76 deg, 85 m
check("already in an open arc at its distance: no move", X.Executor.flank_point(
    None, good, E4, "flank", copy.deepcopy(m), st) is None)
blk = base(extra=[unit("A1.6", 50, 25, "Rom_Hastati_Early_Allied")])   # an own unit fights his left
p3 = X.Executor.flank_point(None, blk["by_id"]["A1.10"], blk["by_id"]["E1.4"], "flank", copy.deepcopy(m), blk)
check("his left taken by an own unit: no point there (OS1 60 deg), the rear way to his right is too long: None",
      p3 is None or ang(E4, p3) > 45, p3)
free = scene(300, [unit("A1.10", 110, -10), unit("E1.4", 30, 15), unit("A1.1", 0, -220)])
check("free melee target: no walk round (FL1)", X.Executor.flank_point(
    None, free["by_id"]["A1.10"], free["by_id"]["E1.4"], "flank", copy.deepcopy(m), free) is None)
cav = unit("A1.11", 150, -20)
mc = {"since": 300, "phase": None, "group": {"units": ["A1.11"], "keep_range_m": 60, "attack_from": "flank"}}
check("missile rider: skirmish distance max(keep 60 + 20, half range 75) = 80 m", abs(MSH.fire_dist(
    cav, mc["group"], st, E4) - 80.0) < 0.1, MSH.fire_dist(cav, mc["group"], st, E4))
MSH.MSH1_ON = False
p_off = X.Executor.flank_point(None, A10, E4, "flank", copy.deepcopy(m), st)
MSH.MSH1_ON = True
check("switch off: the old 45 m run-up beside the target", p_off is not None and abs(math.dist(p_off, (30, 15)) - 45)
      < 1, p_off)

print("--- 4. half range (rule 2)")
logs = []
t = tactician(logs)
st = base()
g = {"name": "Missiles A1.10", "units": ["A1.10"], "task": "attack", "target": "E1.4", "keep_range_m": 70}
far = copy.deepcopy(st)
far["by_id"]["A1.10"].update({"x": 30.0, "z": -125.0})
gs = [copy.deepcopy(g)]
MSH.apply(t, far, gs, t.foes(far))
ent = (far.get("msh1") or {}).get("A1.10")
check("bound target: r = half of 152 m = 76 m, keep range 70 -> 46 m", ent == {"r": 76.0, "target": "E1.4"}
      and gs[0]["keep_range_m"] == 46, (ent, gs[0]))
check("log 'MSH1: A1.10 closes to half range 76 m on E1.4'", any(x == "MSH1: A1.10 closes to half range 76 m on E1.4"
                                                                for x in logs), logs)
mem = {"group": {"name": "Missiles A1.10", "task": "attack", "target": "E1.4"}}
o = MSH.approach(None, far["by_id"]["A1.10"], mem, far["by_id"]["E1.4"], [], far, "walk")
near = dict(far["by_id"]["A1.10"], z=-55.0)
o2 = MSH.approach(None, near, dict(mem), far["by_id"]["E1.4"], [], far, "walk")
check("approach: 140 m away -> a move to 76 m from E1.4; 70 m away -> attack as before (None)", o is not None
      and o[0] == "move" and abs(math.dist((o[1], o[2]), (30, 15)) - 76) < 1 and o2 is None, (o, o2))
check("MS1 firing_place uses the half range spot (76 m)", abs(math.dist(MC.firing_place(
    t, far["by_id"]["A1.10"], g, far), (30, 15)) - 76) < 1)
cv = copy.deepcopy(far)
cv["units"].append(unit("E1.1", 60, -150))
cv["by_id"]["E1.1"] = cv["units"][-1]
gs = [copy.deepcopy(g)]
MSH.apply(t, cv, gs, t.foes(cv))
check("free enemy cavalry near the firing place: no half range, keep range stays 70", not cv.get("msh1")
      and gs[0]["keep_range_m"] == 70, (cv.get("msh1"), gs[0]))

print("--- 5. full step: shielded line, archers in its left arc")


def full(etype, on):
    MSH.MSH1_ON = on
    logs = []
    t = tactician(logs)
    st = base(etype)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    plan, _abil = t.step(st)
    gs = {u: g for g in (plan or {}).get("groups", []) for u in g["units"]}
    ex = X.Executor()
    ex.set_plan(plan, st)
    o = ex.step(st).get("A1.10")
    MSH.MSH1_ON = True
    return gs.get("A1.10") or {}, o, logs


g_on, o_on, l_on = full(SHIELD, True)
g_off, o_off, _l = full(SHIELD, False)
check("on: A1.10 gets the Z13z7 flank shot at once (no 20 s idle wait)", g_on.get("name") == "Flank A1.10"
      and g_on.get("attack_from") == "flank", g_on)
check("on: the executor walks it into his open left arc (beyond 90 deg)", o_on and o_on[0] == "move"
      and ang(base()["by_id"][g_on.get("target", "E1.4")], (o_on[1], o_on[2])) < -90, o_on)
check("on: log 'MSH1: A1.10 walks to the open side of E1.4 (block 65 %)'", any(
    x.startswith("MSH1: A1.10 walks to the open side of") and "(block 65 %)" in x for x in l_on), [
    x for x in l_on if "MSH1" in x])
check("off: as before (no flank job, it shoots from where it stands)", not g_off.get("attack_from")
      and g_off.get("name", "").startswith("Missiles"), g_off)
gb_on, _o, _l = full(BARE, True)
gb_off, _o, _l = full(BARE, False)
check("unshielded line: the same group on and off (name, task, target)", (gb_on.get("name"), gb_on.get("task"),
      gb_on.get("target")) == (gb_off.get("name"), gb_off.get("task"), gb_off.get("target")), (gb_on, gb_off))

MSH.MSH1_ON = SWITCH
print("RESULT msh1: %s (%d errors)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
