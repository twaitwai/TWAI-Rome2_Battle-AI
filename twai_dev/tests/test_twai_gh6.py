"""test_twai_gh6.py - GH6 (owner 01.12., twai_huntleash.py): the hunt group re-checks its fight when GN2's leash holds
our general back. Owner: "The attack of the other units should stop if they would be outnumbered without the general."
Full-step guards drive Tactician.step with the switch on and off: our general rides at his general E1.1 (GN1 duel, GH5
ride), A1.5 hunts E1.1 with him in the JG1 cover; the next tick our general stands 143 m from his place, GN2 ends his job.
Inferior without him (E1.1 at full strength): A1.5 stops; still superior (E1.1 22 men): A1.5 keeps the hunt.
GH5 mates and the CMD4 group are checked on the module (synthetic state). Types and men of game test 151845 battle 2.
Start: python twai_dev\\tests\\test_twai_gh6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re

import twai_cmdcav as CMDC
import twai_genradius as GR
import twai_huntchain as HC
import twai_huntleash as HL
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


# A1.1 Molosson Agema (our general), A1.4 Tarantinoi Hippeis, A1.5 Equites Campaniae (javelin riders); his general
# E1.1 Custodes, E1.5 Equites Campaniae, E1.6 Equites Samnitici Mercennarii, foot E1.2 to E1.4.
TYPES = {"A1.1": ("Gre_Royal_Cav", "cav", 74), "A1.2": ("Gre_Bronze_Shield_Pike", "inf", 185),
         "A1.3": ("Gre_Hoplites", "inf", 144), "A1.4": ("Gre_Tarantine_Cav", "cav", 77),
         "A1.5": ("AOR_9_Campanian_Cav", "cav", 52), "A1.6": ("Gre_Hoplites", "inf", 133),
         "A1.8": ("Gre_Tarantine_Colonist_Levies", "inf", 225),
         "E1.1": ("Rom_General", "cav", 73), "E1.2": ("Rom_Hastati", "inf", 103), "E1.3": ("Rom_Principes", "inf", 87),
         "E1.4": ("Rom_Hastati", "inf", 97), "E1.5": ("AOR_9_Campanian_Cav", "cav", 75),
         "E1.6": ("MERC_Sam_Hired_Riders", "cav", 51)}
B2 = {"A1.1": (84, 404), "A1.2": (30, 325), "A1.3": (15, 325), "A1.4": (-56, 406), "A1.5": (-88, 404),
      "A1.6": (52, 325), "A1.8": (-15, 373), "E1.1": (-38, -208), "E1.2": (-20, -207), "E1.3": (-7, -209),
      "E1.4": (10, -209), "E1.5": (30, -208), "E1.6": (49, -208)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.8": "line1",
         "A1.4": "hammer_left", "A1.5": "hammer_right"}
# his general rode forward alone to 101 m from our general's place (20, 407); his riders 180 m west of him
S1 = dict(B2, **{"E1.1": (-50, 335), "E1.5": (-230, 330), "E1.6": (-230, 300), "A1.5": (100, 404), "A1.1": (20, 405),
                 "A1.4": (120, 410)})
S2 = dict(S1, **{"A1.1": (-20, 270)})   # our general rode on: 143 m from his place, 72 m from E1.1 (no melee)
PLAN = [(51, S1), (52, S2), (53, S2), (54, S2)]
WEAK = {"E1.1": {"men": 22}}


def unit(uid, x, z, **kw):
    typ, kind, men = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": 260.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": 40.0 if kind == "inf" else None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (-5.0, 330.0), (-5.0, -200.0)   # TWAI in the north, his army 540 m south
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.init_men = {k: v[2] for k, v in TYPES.items()}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def lines(logs, word):
    return [x for x in logs if word in x]


def steps(on, plan, **kw):
    """Tactician.step over the scenes of plan [(tick, pos)]; (logs, [groups by unit per tick])."""
    HL.GH6_ON = on
    lo, out = [], []
    t = tactician(lo)
    try:
        for tick, pos in plan:
            t.step(scene(tick, pos, **kw))
            out.append({u: g for g in t.last_groups for u in g["units"]})
    finally:
        HL.GH6_ON = True
    return lo, out


def names(out, uid):
    return [g[uid]["name"] for g in out]


# the scenes test the hunt group alone: no CS1 sweep, no CMD4 group, no GE3 guard rescue (they take the riders first)
__import__("twai_cavsweep").CS1_ON = False
CMDC.CMD4_ON = False
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0). The scenes test GH6's leash and keep ratios with the old need of 2.0 (with 1.5
# GH2 would mass the riders on E1.1 in 3b and 3d); the new default is covered by test_twai_cmd4*.py and test_twai_gh2.py.
CMDC.CMD4_GEN_R = 2.0
__import__("twai_genguard").GE3_ON = False

print("--- 1. switch, values, hooks")
check("1a: GH6_ON on, GH6_WITH_S 3 s, GH5_JG1_LEASH on (owner 01.12.: the general has a leash)",
      HL.GH6_ON is True and HL.GH6_WITH_S == 3 and HC.GH5_JG1_LEASH is True)
t0 = tactician([])
s0 = scene(51, S2)
t0.observe(s0)
HL.leash(t0, s0, "GN1", "E1.1")
HL.GH6_ON = False
HL.leash(t0, s0, "GN1", "E1.2")
HL.GH6_ON = True
check("1b: leash() records the GN2 event of this tick; switch off records nothing", t0._gh6["ev"] == [(51, "GN1", "E1.1")],
      t0._gh6["ev"])
hb = GR._d(GR.home(t0, s0), (-20.0, 270.0))
check("1c: beyond(): our general %.0f m from his place is beyond GN2's 130 m (no new JG1 ride), 1 m from it not" % hb,
      HL.beyond(t0, s0, s0["by_id"]["A1.1"]) and not HL.beyond(t0, s0, dict(s0["by_id"]["A1.1"], x=20.0, z=406.0)))
HL.GH6_ON = False
check("1d: beyond() switch off: False (GH5's old start gate only)", not HL.beyond(t0, s0, s0["by_id"]["A1.1"]))
HL.GH6_ON = True
lb = []
tb = tactician(lb)
HL.leash(tb, None, "GN1", None)   # no state: must not raise
HL.apply(tb, {"tick": 5, "by_id": None, "units": []}, [], [])
check("1e: a broken state never raises (old rule)", True)

print("--- 2. full step: GN2 ends our general's job, A1.5 inferior without him stops the hunt")
lo, g2 = steps(True, PLAN)
check("2a: tick 51: A1.5 hunts E1.1 with our general in the JG1 cover (need 2.0), he duels E1.1",
      lines(lo, "JG1: A1.5 hunts the general E1.1") and "need 2.0" in lines(lo, "JG1: A1.5 hunts the general E1.1")[0]
      and g2[0]["A1.1"]["name"] == "General GN1 enemy general" and g2[0]["A1.5"]["name"] == "JG1 hunt A1.5 E1.1",
      (lines(lo, "JG1"), names(g2, "A1.1")))
check("2b: tick 52: GN2 ends the job (143 m), GH6 names the leash", lines(lo, "GN2: GN1 job ends: 143 m")
      and lines(lo, "GH6: our general A1.1 is held back from E1.1 (GN2 GN1)"), lines(lo, "GN2") + lines(lo, "GH6"))
st = [x for x in lo if x.startswith("GH6: A1.5 stops the hunt on E1.1")]
m2 = re.match(r"GH6: A1\.5 stops the hunt on E1\.1 \(without the general ratio (\d+\.\d\d)\)$", st[0]) if st else None
check("2c: one stop line in the owner's words, ratio under the JG1 start need 1.5", len(st) == 1 and m2
      and float(m2.group(1)) < 1.5, st)
check("2d: JG1 ends the hunt with the GH6 reason (cool down, claim released)",
      lines(lo, "JG1: hunt ends (A1.5 on E1.1: GH6: without the general ratio"), lines(lo, "JG1"))
check("2e: A1.5 back in its normal role from tick 52 on (no JG1 hunt group, no restart in the cool down)",
      all(not n.startswith("JG1 hunt") for n in names(g2, "A1.5")[1:]), names(g2, "A1.5"))
lof, g2f = steps(False, PLAN)
check("2f: switch off: the hunt goes on without our general (JG1_HOLD_S), no GH6 line",
      names(g2f, "A1.5") == ["JG1 hunt A1.5 E1.1"] * 4 and not lines(lof, "GH6"), (names(g2f, "A1.5"), lines(lof, "GH6")))

GNP = __import__("twai_genplus")
GNP.GN1_ON = False   # no duel: our general only rides with the hunt (GH5), GN2 ends the ride inside JG1's tick
try:
    lr, g2r = steps(True, PLAN)
finally:
    GNP.GN1_ON = True
check("2g: plain JG1 ride: GN2 ends it at tick 52, GH6 stops A1.5 the next tick, A1.5 out of the hunt from tick 53",
      lines(lr, "GN2: GH5 ride on E1.1 job ends: 143 m") and lines(lr, "GH6: A1.5 stops the hunt on E1.1 (without the "
                                                                    "general ratio")
      and names(g2r, "A1.1")[0] == "JG1 hunt A1.1 E1.1 general"
      and all(not n.startswith("JG1 hunt") for n in names(g2r, "A1.5")[2:]), (names(g2r, "A1.5"), lines(lr, "GH6")))

print("--- 3. full step: still superior without him (E1.1 22 men): A1.5 keeps the hunt")
lk, g3 = steps(True, PLAN, **WEAK)
kp = lines(lk, "GH6: A1.5 keeps the hunt on E1.1 without the general (ratio")
m3 = re.search(r"ratio (\d+\.\d\d)\)$", kp[0]) if kp else None
check("3a: one keep line, ratio 1.5 or more", len(kp) == 1 and m3 and float(m3.group(1)) >= 1.5, lines(lk, "GH6"))
check("3b: A1.5 hunts E1.1 every tick, no stop line", names(g3, "A1.5") == ["JG1 hunt A1.5 E1.1"] * 4
      and not lines(lk, "stops the hunt"), names(g3, "A1.5"))
check("3c: no new JG1 ride of our general from 143 m (beyond): he stays off the hunt from tick 52",
      all(n != "JG1 hunt A1.1 E1.1 general" for n in names(g3, "A1.1")[1:]), names(g3, "A1.1"))
lkf, g3f = steps(False, PLAN, **WEAK)
check("3d: switch off: GH5's start gate sends him again at tick 53 (ride on, ride off)",
      names(g3f, "A1.1")[2] == "JG1 hunt A1.1 E1.1 general", names(g3f, "A1.1"))


def module_scene(gen_grp, pos=None, **kw):
    """A tactician after tick 52: our general was on E1.1 last tick, GN2 ended it now."""
    lg = []
    t = tactician(lg)
    s = scene(52, dict(S2, **(pos or {})), **kw)
    t.observe(s)
    t.notes = {}
    t.last_groups = [{"name": "General GN1 enemy general", "units": ["A1.1"], "task": "attack", "target": "E1.1"}]
    HL.leash(t, s, "GN1", None)
    return lg, t, s, [gen_grp]


print("--- 4. module: GH5 mates and the CMD4 group on E1.1")
home = {"name": "General", "units": ["A1.1"], "task": "move", "to": [20, 407]}
lm, tm, sm, gm = module_scene(home, {"E1.5": (-70, 320), "E1.6": (-30, 320)})   # his riders beside E1.1
tm.__dict__["_gh5"] = {"tick": 51, "free": None, "why": "", "ride": None, "said": {}, "err": False,
                       "mates": {"A1.5": {"gid": "A1.1", "foe": "E1.1", "src": "GN1", "t0": 50, "seen": 51}}}
HL.apply(tm, sm, gm, tm.foes(sm))
check("4a: a GH5 mate inferior without him (GN1 forecast) stops now, logged", "A1.5" not in tm._gh5["mates"]
      and lines(lm, "GH6: A1.5 stops the hunt on E1.1 (without the general ratio"), (tm._gh5["mates"], lines(lm, "GH6")))
lw, tw, sw, gw = module_scene(home, **{"E1.1": {"men": 3}})
tw.__dict__["_gh5"] = {"tick": 51, "free": None, "why": "", "ride": None, "said": {}, "err": False,
                       "mates": {"A1.5": {"gid": "A1.1", "foe": "E1.1", "src": "GN1", "t0": 50, "seen": 51}}}
HL.apply(tw, sw, gw, tw.foes(sw))
check("4b: a mate still superior (E1.1 3 men) stays (GH5's own 5 s rule ends it later)", "A1.5" in tw._gh5["mates"]
      and lines(lw, "GH6: A1.5 keeps the hunt on E1.1"), lines(lw, "GH6") + lines(lw, "forecast"))


def cmd4(t, ids, state="charge"):
    m = CMDC._mem(t, 51)
    m.update(tick=51, state=state, tgt="E1.1", ids=list(ids), ans=["E1.1"], mode="solo", t0=48)
    return m


lc, tc, sc, gc = module_scene(home)
mc = cmd4(tc, ["A1.5"])
HL.apply(tc, sc, gc, tc.foes(sc))
check("4c: CMD4 group charging E1.1 inferior without him (start 1.5): falls back, logged",
      mc["state"] == "fall" and lines(lc, "CMD4: cavalry group falls back (GH6: without the general ratio")
      and lines(lc, "GH6: A1.5 stops the hunt on E1.1"), (mc["state"], lines(lc, "GH6") + lines(lc, "CMD4")))
lc2, tc2, sc2, gc2 = module_scene(home)
mc2 = cmd4(tc2, ["A1.5", "A1.1"])
HL.apply(tc2, sc2, gc2, tc2.foes(sc2))
check("4d: our general rides in the CMD4 group (a member): GH6 leaves the group alone", mc2["state"] == "charge"
      and not lines(lc2, "stops the hunt"), lines(lc2, "GH6"))
lc3, tc3, sc3, gc3 = module_scene(home, **{"E1.1": {"men": 3}})
mc3 = cmd4(tc3, ["A1.5", "A1.4"])
HL.apply(tc3, sc3, gc3, tc3.foes(sc3))
check("4e: CMD4 group still superior (E1.1 3 men): goes on, keep lines", mc3["state"] == "charge"
      and lines(lc3, "GH6: A1.4 keeps the hunt on E1.1") and lines(lc3, "GH6: A1.5 keeps the hunt on E1.1"),
      lines(lc3, "GH6"))

print("--- 5. module: which events count")
ln, tn, sn, gn = module_scene(home)
tn.last_groups = [home]
tn._gh6["with"] = {}
mn = cmd4(tn, ["A1.5"])
HL.apply(tn, sn, gn, tn.foes(sn))
check("5a: our general was never with E1.1 (a refused start only): no re-check", mn["state"] == "charge"
      and not lines(ln, "GH6"), lines(ln, "GH6"))
ls, ts, ss, gs = module_scene({"name": "General GE3 meets A1.4", "units": ["A1.1"], "task": "attack",
                               "target": "E1.1"})
ms = cmd4(ts, ["A1.5"])
HL.apply(ts, ss, gs, ts.foes(ss))
check("5b: our general still attacks E1.1 (GE3): not held back, no re-check", ms["state"] == "charge"
      and not lines(ls, "GH6"), lines(ls, "GH6"))
lx, tx, sx, gx = module_scene(home, {"A1.5": (-50, 350)})
mx = cmd4(tx, ["A1.5"])
HL.apply(tx, sx, gx, tx.foes(sx))
check("5c: a helper in melee with E1.1 is left to its disengage rules", mx["state"] == "charge"
      and not lines(lx, "stops the hunt"), lines(lx, "GH6"))
lo5, to5, so5, go5 = module_scene(home)
mo5 = cmd4(to5, ["A1.5"])
HL.GH6_ON = False
HL.apply(to5, so5, go5, to5.foes(so5))
HL.GH6_ON = True
check("5d: switch off: apply does nothing", mo5["state"] == "charge" and not lines(lo5, "GH6"), lines(lo5, "GH6"))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
