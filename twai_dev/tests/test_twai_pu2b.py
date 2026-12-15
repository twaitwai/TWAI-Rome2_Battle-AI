"""test_twai_pu2b.py - PU2b (owner 24.11., game test 20261124_000650): an enemy rider that CMD4 answers and that is
weak against our pursuer no longer covers a router (twai_pursuit2, PU2B_ON); a guard rider gives way to a PU2 chase
on a router with 40 men or more (twai_genguard._give_way via twai_pursuit2.chase_for); RP1 never turns a rider onto
a braced spear or pike front (twai_meleerepeat, RP1B_ON). Frames of test_twai_pu2.py and test_twai_rp1.py.
Synthetic states: line 1 at z 0, fwd +z, lat +x. Start: python twai_dev/tests/test_twai_pu2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import copy
import os

import twai_cmdcav as C4
import twai_exec as X
import twai_gangpower as GP
import twai_genguard as GG
import twai_meleerepeat as MR
import twai_noretreat as NR
import twai_pursuit2 as P2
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


# A1.1 general; A1.2, A1.3 line 1; A1.4 Equites (shock_cav); E1.1 Gre_Royal_Cav (enemy rider); E1.3, E1.4 routers.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.4": ("Rom_Principes_Early_Allied", "inf")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "E1.1": 60, "E1.3": 40, "E1.4": 80}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid] if men is None else men,
         "routing": uid in ("E1.3", "E1.4"), "moving": False, "visible": True, "ammo": None,
         "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, phase="pursuit"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def answer(t, tick, eids):
    """The CMD4 live state as a screening group that answers eids (what twai_cmdcav.answers reads)."""
    m = C4._mem(t, tick)
    m.update({"tick": tick, "state": "screen", "ans": list(eids)})


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


OLD = (P2.PU2_ON, P2.PU2B_ON, C4.CMD4_ON, MR.RP1_ON, MR.RP1B_ON)
P2.PU2_ON = P2.PU2B_ON = C4.CMD4_ON = MR.RP1_ON = MR.RP1B_ON = True
LINE = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0)}

print("--- 1. an enemy rider near a router (PU2 prey veto)")
S1 = dict(LINE, **{"A1.4": (-100, 60), "E1.3": (-80, 150), "E1.4": (50, 250), "E1.1": (60, 420)})


def bad(t, st, eid="E1.4"):
    c = P2._Ctx(t, st, t.foes(st))
    return c.bad(st["by_id"][eid], st["by_id"]["A1.4"], False)


st = scene(100, S1)
t = tactician([])
w = GP.strength(t, st["by_id"]["E1.1"], st["by_id"]["A1.4"])
check("1 fresh unanswered shock rider E1.1 (strength %.2f) 170 m from E1.4: still covers it" % w,
      (bad(t, st) or "").startswith("enemy rider E1.1"), bad(t, st))
answer(t, 100, ["E1.1"])
check("2 CMD4 answers E1.1 and it is weak against A1.4 (%.2f < 1.0): E1.4 is prey" % w, w < 1.0 and bad(t, st) is None,
      (w, bad(t, st)))
st2 = scene(100, S1, **{"E1.1": {"men": 200}})
w2 = GP.strength(t, st2["by_id"]["E1.1"], st2["by_id"]["A1.4"])
check("3 CMD4 answers E1.1 even when strong (%.2f, fix 24.11.): E1.4 stays prey" % w2,
      w2 >= 1.0 and bad(t, st2) is None, (w2, bad(t, st2)))
answer(t, 90, ["E1.1"])
check("4 a stale CMD4 state (10 s old): no answer, E1.1 covers E1.4", (bad(t, st) or "").startswith("enemy rider"),
      bad(t, st))
answer(t, 100, ["E1.1"])
P2.PU2B_ON = False
r_off = bad(t, st)
P2.PU2B_ON = True
check("5 switch off: the answered weak rider covers E1.4 as before", (r_off or "").startswith("enemy rider E1.1"), r_off)
check("6 a routing enemy rider never covers a router", bad(t, scene(100, S1, **{"E1.1": {"routing": True}})) is None)
real = C4.answers
C4.answers = lambda tac, eid, now=None: eid == "E1.1"   # CMD4's own pass would set its state from scratch
try:
    gs = [{"name": "Hammer left A1.4", "units": ["A1.4"], "task": "move", "to": [-100.0, 100.0], "shape": "free",
           "positions": [{"unit": "A1.4", "x": -100.0, "z": 100.0}]},
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
    lg = []
    t = tactician(lg)
    C4.apply(t, st, gs, t.foes(st))
finally:
    C4.answers = real
check("7 apply: with E1.1 answered and weak A1.4 rides down E1.4 (80 men, more men first) instead of E1.3",
      holder(gs, "A1.4").get("target") == "E1.4" and holder(gs, "A1.4").get("name") == "Pursuit A1.4",
      (holder(gs, "A1.4"), [x for x in lg if x.startswith("PU2")]))

print("--- 2. a guard rider gives way to a big router (twai_genguard)")
FAR = dict(LINE, **{"A1.4": (-100, 60), "E1.4": (50, 250), "E1.1": (-300, 100)})


def guard(pos, phase="pursuit", goal=None, mem=False, tick=200, **kw):
    lg = []
    t = tactician(lg, phase)
    if goal:
        t.board = {"goal": {"army": goal}}
    st = scene(tick, pos, **kw)
    gs = [{"name": "General", "units": ["A1.1"], "task": "halt"}]
    if mem:   # a GE3 sticky guard from an earlier tick, no box group this tick
        GG._meta(t, tick)
        t.ge3["A1.4"] = {"eid": "E1.1", "since": tick - 2, "seen": tick - 1}
        gs.append({"name": "Hammer left A1.4", "units": ["A1.4"], "task": "halt"})
    else:
        gs.append({"name": "Guard general A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True})
    used = {"A1.1", "A1.4"}
    return t, st, gs, used, lg


def guards(t, st, gs, used):
    m = GG._meta(t, st["tick"])
    GG._guards(t, st, gs, t.foes(st), used, m, st["by_id"]["A1.1"], st["tick"])


t, st, gs, used, lg = guard(FAR)
guards(t, st, gs, used)
check("8 phase pursuit, E1.1 345 m from the general, router E1.4 with 80 men: A1.4 leaves the box and `used`",
      not holder(gs, "A1.4") and "A1.4" not in used and "A1.4" not in t.ge3, (holder(gs, "A1.4"), used, t.ge3))
check("9 log 'GE3: A1.4 guard on E1.1 gives way to PU2 (E1.4, 80 men left)'",
      "GE3: A1.4 guard on E1.1 gives way to PU2 (E1.4, 80 men left)" in lg, [x for x in lg if x.startswith("GE3")])
gs.append({"name": "others", "units": ["A1.4"], "task": "halt", "engage_within_m": 40})
C4.apply(t, st, gs, t.foes(st))
check("10 then PU2 (in the CMD4 pass) rides A1.4 down on E1.4", holder(gs, "A1.4").get("name") == "Pursuit A1.4"
      and holder(gs, "A1.4").get("target") == "E1.4", holder(gs, "A1.4"))
t, st, gs, used, lg = guard(FAR, **{"E1.4": {"men": 39}})
guards(t, st, gs, used)
k39 = holder(gs, "A1.4").get("name") == "Guard general A1.4" and "A1.4" in used
t, st, gs, used, lg = guard(FAR, **{"E1.4": {"men": 40}})
guards(t, st, gs, used)
check("11 router with 39 men: the guard stays; with 40 men: it gives way", k39 and not holder(gs, "A1.4"),
      (k39, holder(gs, "A1.4")))
t, st, gs, used, lg = guard(FAR, phase="engage")
guards(t, st, gs, used)
k_eng = holder(gs, "A1.4").get("name") == "Guard general A1.4"
t, st, gs, used, lg = guard(FAR, phase="engage", goal="pursue")
guards(t, st, gs, used)
check("12 phase engage: the guard stays; phase engage with CMD2 goal pursue: it gives way",
      k_eng and not holder(gs, "A1.4"), (k_eng, holder(gs, "A1.4")))
NEAR = dict(FAR, **{"E1.1": (-30, -20)})
STICKY = dict(FAR, **{"A1.4": (-30, -40), "E1.4": (50, 200)})   # A1.4 42 m from the general: old GE3 keeps it
t, st, gs, used, lg = guard(NEAR)
guards(t, st, gs, used)
k_near = holder(gs, "A1.4").get("name") == "Guard general A1.4"
t, st, gs, used, lg = guard(NEAR)
answer(t, 200, ["E1.1"])
guards(t, st, gs, used)
check("13 E1.1 58 m from the general: the guard stays; the same with CMD4 answering E1.1: it gives way",
      k_near and not holder(gs, "A1.4"), (k_near, holder(gs, "A1.4")))
t, st, gs, used, lg = guard(STICKY, mem=True)
guards(t, st, gs, used)
check("14 a GE3 sticky guard (memory, no box): released, no 'Guard general GE3 A1.4' order",
      "A1.4" not in t.ge3 and holder(gs, "A1.4").get("name") == "Hammer left A1.4", (t.ge3, holder(gs, "A1.4")))
P2.PU2B_ON = False
t, st, gs, used, lg = guard(FAR)
guards(t, st, gs, used)
t2, st2, gs2, used2, lg2 = guard(STICKY, mem=True)
guards(t2, st2, gs2, used2)
P2.PU2B_ON = True
check("15 switch off: the box guard stays, the sticky guard is re-taken (GE3 as before), no 'gives way' line",
      holder(gs, "A1.4").get("name") == "Guard general A1.4" and "A1.4" in used
      and holder(gs2, "A1.4").get("name") == "Guard general GE3 A1.4"
      and not any("gives way" in x for x in lg + lg2), (holder(gs, "A1.4"), holder(gs2, "A1.4")))

print("--- 3. RP1 never turns a rider onto a braced spear or pike front")
RT = {"lancer": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "sword": ("3c_Ala_Alani_Swordsmen", "inf"),
      "pike": ("Gre_Bronze_Shield_Pike", "inf")}


def ru(uid, what, x, z, bearing=0.0, men=120):
    typ, kind = RT[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def rp1(own="lancer", pike_bearing=180.0):
    """A1.4 fights E1.1 (target), E1.1 leaves the contact, pike block E1.2 6 m in front of A1.4 hits it."""
    lg = []
    t, ex = T.Tactician(DB, log=lg.append), X.Executor()
    att = ("attack", "E1.1", "melee")

    def sc(k, fz):
        return {"tick": k, "units": [ru("A1.4", own, 0, 0), ru("E1.1", "sword", 10, fz, 180.0),
                                     ru("E1.2", "pike", 0, 6, pike_bearing)], "phase": "battle", "buildings": {},
                "by_id": {}}

    for k, fz in ((100, 6.0), (103, 60.0)):
        s = sc(k, fz)
        s["by_id"] = {u["id"]: u for u in s["units"]}
        t.hist["A1.4"] = [(k - 12, 125), (k, 120)]
        o = MR.apply(t, ex, s, {"A1.4": att})
    return o["A1.4"], lg


o, lg = rp1()
check("16 rider A1.4, target E1.1 out of contact, pike E1.2 faces it in contact: no turn, the old attack stays",
      o == ("attack", "E1.1", "melee") and not any("attacks E1.2" in x for x in lg), (o, lg))
check("17 log 'RP1: A1.4 target E1.1 out of contact, no turn on E1.2 (spear front, rider)'",
      "RP1: A1.4 target E1.1 out of contact, no turn on E1.2 (spear front, rider)" in lg, lg)
o2, _ = rp1(pike_bearing=0.0)
o3, _ = rp1(own="sword")
check("18 pike faces away (rider at its rear): turn on E1.2; foot unit against the pike front: turn on E1.2",
      o2 == ("attack", "E1.2", "melee") and o3 == ("attack", "E1.2", "melee"), (o2, o3))
MR.RP1B_ON = False
o4, lg4 = rp1()
MR.RP1B_ON = True
check("19 switch RP1B_ON off: the rider turns on the pike front as before (old RP1 line)",
      o4 == ("attack", "E1.2", "melee") and any("attacks E1.2 in contact" in x for x in lg4), (o4, lg4))
check("20 defaults: PU2B_ON, RP1B_ON on; 40 men, 150 m",
      OLD[1] is True and OLD[4] is True and (P2.PU2B_MEN, GG.GE3_FAR_M) == (40, 150.0), OLD)

P2.PU2_ON, P2.PU2B_ON, C4.CMD4_ON, MR.RP1_ON, MR.RP1B_ON = OLD
print("PU2b: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
