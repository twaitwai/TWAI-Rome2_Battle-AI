"""test_twai_pr2.py - PR2 (twai_pairside.py, owner foot.14, 22.11.): after contact several own units may attack the
same enemy: one more on the side of an own unit that wavers (relief), otherwise one from each flank and one from the
rear. Units left without a PR1 pair take these slots, nearest first; the reserve, the phalanx block and far line 1
units (LC2) never. Synthetic scenes in metres, the line faces +z from the anchor (0, 0), the enemy faces -z (its right
flank is at -x). Types from twai_units.json. Start: python twai_dev\\tests\\test_twai_pr2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbclaim as ACL
import twai_arbiter as ARB
import twai_front2 as F2
import twai_pairfront as PRF
import twai_pairside as PS
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, GEN, HOP = "Gal_Shortswordsmen", "Rom_General", "AOR_9_lucanian_hoplites"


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


def tactician(logs, roles, st, phase="engage", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def build(own, typ=None, men=None):
    """General far behind, A1.2 fights E1.2 (20 m, front), own extra units {uid: (x, z)}."""
    typ, men = typ or {}, men or {}
    us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.2", SWORD, 0, 0, men.get("A1.2", 150))]
    us += [unit(u, typ.get(u, SWORD), x, z) for u, (x, z) in sorted(own.items())]
    return us + [unit("E1.2", SWORD, 0, 20)]


def run(own, roles, ticks=(10,), typ=None, men=None, logs=None):
    logs = [] if logs is None else logs
    roles = dict({"A1.1": "general", "A1.2": "line1"}, **roles)
    t = None
    for k, tk in enumerate(ticks):
        st = scene(tk, build(own, typ, (men or {}) if k == len(ticks) - 1 else {}))
        t = t or tactician(logs, roles, st)
        t.step(st)
    return t, logs, st


def pr2(logs):
    return [x for x in logs if x.startswith("PR2")]


FOUR = {"A1.3": (-30, 5), "A1.4": (30, 5), "A1.5": (-25, -5), "A1.6": (25, -5)}
L1 = {u: "line1" for u in FOUR}

print("--- 1. one leftover unit takes a free flank (through Tactician.step)")
t, logs, st = run({"A1.3": (-30, 5)}, {"A1.3": "line1"})
g = gof(t.last_groups).get("A1.3", {})
check("1a: A1.3 (no PR1 pair, 34 m from E1.2 on its right side) attacks E1.2 from its right flank: 'PR2 side A1.3', "
      "attack_from flank (the executor's run-up)", PS.jobs(t) == {"A1.3": ("side", "E1.2", "right")}
      and g.get("name") == "PR2 side A1.3" and g.get("task") == "attack" and g.get("target") == "E1.2"
      and g.get("attack_from") == "flank", (PS.jobs(t), g))
want = "PR2: A1.3 attacks E1.2 from its right flank (A1.2 holds the front)"
check("1b: logged '%s'" % want, pr2(logs) == [want], pr2(logs))
cl = ACL.claim_of(t, "A1.3")
check("1c: OWNERS row 'PR2 side' -> (PR2, shape); the claim is written through twai_arbclaim (src PR2, class shape)",
      ARB.owner_of("PR2 side A1.3") == ("PR2", "shape") and (cl or {}).get("src") == "PR2"
      and cl.get("cls") == "shape", (ARB.owner_of("PR2 side A1.3"), cl))
check("1d: A1.2 keeps its PR1 pair (front, Pair group)", gof(t.last_groups)["A1.2"].get("name") == "Pair A1.2"
      and PRF.contact_pairs(t) == {"A1.2": "E1.2"}, (gof(t.last_groups)["A1.2"].get("name"), PRF.contact_pairs(t)))

print("--- 2. four leftovers: the flanks, then the rear, one per side")
t, logs, st = run(FOUR, L1, ticks=(10, 11))
check("2a: the second leftover takes the other flank, the third the rear (nearest free unit per slot)",
      PS.jobs(t) == {"A1.3": ("side", "E1.2", "right"), "A1.4": ("side", "E1.2", "left"),
                     "A1.5": ("side", "E1.2", "rear")}, PS.jobs(t))
o = gof(t.last_groups)
check("2b: one per side: the fourth (A1.6) holds its place in 'Line 1' (PR1's hold)",
      o["A1.6"].get("name") == "Line 1" and o["A1.5"].get("attack_from") == "rear", (o["A1.6"].get("name"),
                                                                                    o["A1.5"]))
check("2c: kept over the next tick and logged once per change (3 lines in 2 ticks)",
      len(pr2(logs)) == 3 and "PR2: A1.5 attacks E1.2 from its rear (A1.2 holds the front)" in logs, pr2(logs))
check("2d: CO1 and PKW1 (later in the late pass) leave the PR2 groups as they are (class shape)",
      all(o[u].get("name") == "PR2 side %s" % u for u in ("A1.3", "A1.4", "A1.5")),
      {u: o[u].get("name") for u in FOUR})

print("--- 3. relief on the side of a wavering unit comes first")
logs = []
t, logs, st = run({"A1.3": (-30, 5)}, {"A1.3": "line1"}, ticks=(10, 11), men={"A1.2": 60}, logs=logs)
g = gof(t.last_groups).get("A1.3", {})
check("3a: A1.2 lost 60 % (H1 level 4, wavering)", (t.h1.level("A1.2") or 0) >= PS.PR2_WAVER_LEVEL,
      t.h1.level("A1.2"))
check("3b: the flank job of tick 10 gives way: A1.3 relieves A1.2 from the same side (front: straight in, no "
      "attack_from)", PS.jobs(t) == {"A1.3": ("relief", "E1.2", "front")} and g.get("target") == "E1.2"
      and not g.get("attack_from") and g.get("name") == "PR2 side A1.3", (PS.jobs(t), g))
want = "PR2: A1.3 relieves A1.2 against E1.2 (A1.2 wavers), same side"
check("3c: logged '%s'" % want, pr2(logs)[-1:] == [want] and logs.count(want) == 1, pr2(logs))

print("--- 4. the reserve never moves; line 2 may")
t, logs, st = run({"A1.3": (-30, 5), "A1.4": (30, 5)}, {"A1.3": "reserve", "A1.4": "line2"})
o = gof(t.last_groups)
check("4a: the reserve unit A1.3 beside the free right flank gets no PR2 job (RS1 keeps its reserve)",
      "A1.3" not in PS.jobs(t) and not str(o["A1.3"].get("name")).startswith("PR2"), (PS.jobs(t), o["A1.3"]))
check("4b: the line 2 unit A1.4 takes the left flank", PS.jobs(t) == {"A1.4": ("side", "E1.2", "left")}, PS.jobs(t))

print("--- 5. block members stay in the block")
t, logs, st = run({"A1.3": (-30, 5), "A1.4": (30, 5)}, {"A1.3": "line1", "A1.4": "line1"}, typ={"A1.3": HOP})
o = gof(t.last_groups)
check("5a: the hoplite A1.3 (PHX1 block) takes no side job, the sword A1.4 does",
      PS.jobs(t) == {"A1.4": ("side", "E1.2", "left")} and not str(o["A1.3"].get("name")).startswith("PR2"),
      (PS.jobs(t), o["A1.3"].get("name")))

print("--- 6. LC2: a far line 1 unit keeps its place")
t, logs, st = run({"A1.3": (-45, 5), "A1.4": (45, 5)}, {"A1.3": "line1", "A1.4": "line2"})
o = gof(t.last_groups)
check("6a: line 1 A1.3 47 m from E1.2 (LC1_NEAR_M 40): may_side says no, it holds in 'Line 1'",
      "A1.3" not in PS.jobs(t) and o["A1.3"].get("name") == "Line 1", (PS.jobs(t), o["A1.3"].get("name")))
check("6b: line 2 A1.4 at the same distance is not limited by LC2: it takes the left flank",
      PS.jobs(t).get("A1.4") == ("side", "E1.2", "left"), PS.jobs(t))

print("--- 7. an H2 side job of the same tick is not overridden")
_f2 = F2.apply


def f2_with_job(tac, st, groups, foes):
    _f2(tac, st, groups, foes)
    for i, g in enumerate(groups):   # as H2's _grp: one unit attacks from where it stands (its right side)
        if "A1.3" in g["units"]:
            groups[i] = dict(g, units=[x for x in g["units"] if x != "A1.3"])
    groups[:] = [g for g in groups if g["units"]]
    groups.append({"name": "H2 A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "run": True,
                   "on_target_lost": "nearest"})


F2.apply = f2_with_job
try:
    t, logs, st = run({"A1.3": (-30, 5), "A1.5": (-25, -5)}, {"A1.3": "line1", "A1.5": "line1"})
finally:
    F2.apply = _f2
o = gof(t.last_groups)
check("7a: A1.3 keeps H2's job ('H2 A1.3'), no PR2 job", o["A1.3"].get("name") == "H2 A1.3" and "A1.3" not in
      PS.jobs(t), (o["A1.3"].get("name"), PS.jobs(t)))
check("7b: H2's side counts as taken: A1.5 on the right takes the rear, not the right flank",
      PS.jobs(t) == {"A1.5": ("side", "E1.2", "rear")}, PS.jobs(t))

print("--- 8. siege, deployment, hopeless, other phases: nothing")
t, logs, st = run({"A1.3": (-30, 5)}, {"A1.3": "line1"})
m = t.__dict__["_pr1"]
same = []
for setup in ("siege", "deploy", "hopeless", "hold"):
    g0 = [{"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [-30, 5]}, {"name": "Pair A1.2", "units":
          ["A1.2"], "task": "attack", "target": "E1.2"}]
    g1 = [dict(g) for g in g0]
    st2 = dict(st, phase="deploy") if setup == "deploy" else st
    if setup == "siege":
        t.siege_def = lambda: True
    t.hopeless = setup == "hopeless"
    t.phase = "hold" if setup == "hold" else "engage"
    PS.apply(t, st2, g1, t.foes(st2), m)
    same.append(g1 == g0 and not PS.jobs(t))
    t.__dict__.pop("siege_def", None)
t.hopeless, t.phase = False, "engage"
check("8a: siege (siege_def), deployment, hopeless and the hold phase leave the groups unchanged, jobs dropped",
      all(same), same)
check("8b: the claim of a dropped job is released (the unit is free for H2 at once)",
      (ACL.claim_of(t, "A1.3") or {}).get("src") != "PR2", ACL.claim_of(t, "A1.3"))
t, logs, st = run({"A1.3": (-30, 5)}, {"A1.3": "line1"})
st2 = scene(11, [u for u in build({"A1.3": (-30, 5)}) if u["id"] != "A1.2"] + [unit("A1.2", SWORD, 0, -60)])
t.step(st2)
check("8c: the enemy no longer fights an own unit (A1.2 60 m back): the job ends (no PR2 group, PR1 and CO1 decide)",
      "A1.3" not in PS.jobs(t) and not gof(t.last_groups)["A1.3"].get("name", "").startswith("PR2"),
      (PS.jobs(t), gof(t.last_groups)["A1.3"].get("name")))

print("--- 9. switch off: PR1's hold")
PS.PR2_ON = False
import twai_widenline as WL  # noqa: E402
WL_WAS, WL.FLD7_ON = WL.FLD7_ON, False   # pinned: 9a tests PR1's hold with PR2 off; FLD7 legitimately wraps E1.2 with
try:                                     # A1.3/A1.4 (34 m off, LC1 may_side yes)
    t, logs, st = run(FOUR, L1)
finally:
    PS.PR2_ON = True
    WL.FLD7_ON = WL_WAS
o = gof(t.last_groups)
check("9a: PR2_ON False: all four leftovers hold in 'Line 1', no PR2 line, no PR2 job",
      all(o[u].get("name") == "Line 1" for u in FOUR) and not pr2(logs) and not PS.jobs(t),
      ({u: o[u].get("name") for u in FOUR}, pr2(logs)))
check("9b: the switch is on by default", PS.PR2_ON is True)

print("--- 10. never raises")
logs = []
t, logs, st = run({"A1.3": (-30, 5)}, {"A1.3": "line1"}, logs=logs)
bad = scene(12, [unit("A1.3", SWORD, 0, 0), unit("E1.2", SWORD, 0, 20)])
bad["units"][0]["x"] = None
try:
    PS.apply(t, bad, [{"name": "Line 1", "units": ["A1.3", "A1.9"]}], bad["units"][1:], {"contact": True})
    PS.apply(t, st, None, t.foes(st), {"contact": True})
    ok = True
except Exception as e:  # noqa
    ok = False
check("10a: broken input never raises (logged as 'PR2 error')", ok and any(x.startswith("PR2 error") for x in logs),
      [x for x in logs if "error" in x])

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
