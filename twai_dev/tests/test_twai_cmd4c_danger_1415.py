"""test_twai_cmd4c_danger_1415.py - CMD4c fix 15.12.: a free enemy rider near the general is real danger even when the
ratio counts him in foes (twai_cmdstay._danger, switch twai_cmdstay.CMD4C_DANGER_ALL_ON). Runs at the real
CMD4_GEN_R 1.5 (keep value 1.2), where only the ratio no longer stops the general in the melee.
Start: python twai_dev/tests/test_twai_cmd4c_danger_1415.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_arbclaim as AC
import twai_cmdcav as C4
import twai_cmdhelp as CH
import twai_cmdroute as CR
import twai_cmdstay as CS
import twai_genradius as GR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("AOR_9_Campanian_Cav", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Royal_Cav", "cav")}
MEN = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 75, "A1.5": 75, "E1.1": 75, "E1.2": 75}
# A1.5 in melee with E1.1 (12 m), the general 56 m from E1.1 charging it, E1.2 far away on the other wing
S = {"A1.1": (-80, 110), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.5": (-100, 150), "E1.1": (-100, 162),
     "E1.2": (300, 400)}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid in ("A1.4", "A1.5") else None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    us = [unit(k, v[0], v[1], **dict((kw or {}).get(k, {}))) for k, v in (pos or S).items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def seed(t, now, ids=("A1.5", "A1.1")):
    """Last tick's CMD4 group: charge on E1.1 in mode gen with the general, core A1.5."""
    m = C4._mem(t, now - 1)
    m.update(tick=now - 1, state="charge", t0=now - 10, was=True, mode="gen", core="A1.5", gen="A1.1",
             ids=list(ids), ans=["E1.1"], tgt="E1.1", r=2.3)
    return m


def groups(a5="Hammer A1.5 confronts chaser E1.1", pos=None):
    p = pos or S
    gx, gz = float(p["A1.1"][0]), float(p["A1.1"][1])
    return [{"name": "General", "units": ["A1.1"], "task": "move", "to": [gx, gz], "shape": "free",
             "positions": [{"unit": "A1.1", "x": gx, "z": gz}]},
            {"name": a5, "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True}]


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def run(now=500, pos=None, kw=None, gs=None, on=True, ticks=1, t=None, lg=None, ids=("A1.5", "A1.1"), exit5=True):
    """Direct twai_cmdcav.apply over ticks (seeded group). exit5: A1.5 holds an exit claim (game: ARB7c exit for SPG1
    through E1.1), so it is no CMD4 candidate ("core A1.5 under Hammer A1.5"). Returns (tactician, logs, groups)."""
    CS.CMD4C_ON = on
    __import__("twai_reply").REPLY1_ON = on   # REPLY1 pin: the off scenes reproduce the game test lines (before REPLY1)
    lg = [] if lg is None else lg
    if t is None:
        t = tactician(lg)
        seed(t, now, ids)
    g = None
    for k in range(ticks):
        st = scene(now + k, pos, kw)
        if exit5:
            AC.write(t, "A1.5", "exit", "SPG1 exit through E1.1", now + k, until=now + k + 20)
        g = copy.deepcopy(gs or groups(pos=pos))
        C4.apply(t, st, g, t.foes(st))
    CS.CMD4C_ON = True
    __import__("twai_reply").REPLY1_ON = True
    return t, lg, g


def has(lg, s):
    return any(s in x for x in lg)



OLD = (C4.CMD4_ON, C4.CMD4B_ON, CS.CMD4C_ON, CS.CMD4C_DANGER_ALL_ON, C4.CMD4_GEN_R)
C4.CMD4_ON = C4.CMD4B_ON = True
print("CMD4_GEN_R at start:", C4.CMD4_GEN_R)


def stays(lg):
    return has(lg, "CMD4c: A1.1 stays")


def falls(lg):
    return has(lg, "cavalry group falls back")


print("--- 1. defaults")
check("1 CMD4C_DANGER_ALL_ON default on, CMD4_GEN_R 1.5, keep value 1.2",
      CS.CMD4C_DANGER_ALL_ON is True and C4.CMD4_GEN_R == 1.5 and abs(C4.CMD4_GEN_R - C4.CMD4_KEEP_D - 1.2) < 1e-9,
      (CS.CMD4C_DANGER_ALL_ON, C4.CMD4_GEN_R, C4.CMD4_KEEP_D))

print("--- 2. the second rider 12 m from the general, ratio about 1.36 (game scene), real CMD4_GEN_R")
pos2 = dict(S, **{"E1.2": (-80, 122)})
CS.CMD4C_DANGER_ALL_ON = OLD[3]   # the shipped default
t2, lg2, g2 = run(pos=pos2)
check("2 switch on: no stay, today's fall back", not stays(lg2) and falls(lg2) and t2._cmd4["state"] == "fall", lg2)
check("3 the CMD4 fall back lines run (rides back to his slot, or with real speeds and no 1.4 x lead the NR1 "
      "counter-charge), no CMD4c stay line",
      (has(lg2, "rides back to his slot") or has(lg2, "cannot ride back")) and has(lg2, "falls back")
      and not has(lg2, "CMD4c: A1.1 stays"), lg2)
check("4 the general is not ordered to attack E1.1 in melee",
      not (holder(g2, "A1.1").get("target") == "E1.1" and holder(g2, "A1.1").get("melee") is True), holder(g2, "A1.1"))
CS.CMD4C_DANGER_ALL_ON = False
t3, lg3, g3 = run(pos=pos2)
check("5 switch off: the old bug, the general stays", stays(lg3) and holder(g3, "A1.1").get("target") == "E1.1", lg3)
check("6 switch off: no fall back line", not falls(lg3), lg3)
CS.CMD4C_DANGER_ALL_ON = OLD[3]   # the shipped default

print("--- 3. the distance counts")
pos4 = dict(S, **{"E1.2": (-80, 135)})   # 25 m: beyond GENERAL_ESC_CONTACT_M 20
t4, lg4, g4 = run(pos=pos4)
check("7 rider 25 m away (beyond the contact distance): the general stays", stays(lg4) and not falls(lg4), lg4)
pos5 = dict(S, **{"E1.2": (-80, 125)})   # 15 m
t5, lg5, g5 = run(pos=pos5)
check("8 rider 15 m away: no stay, falls back", not stays(lg5) and falls(lg5), lg5)

print("--- 4. no change without a second rider, and the base scene")
t6, lg6, g6 = run()
check("9 base scene (E1.2 far away): the general stays, switch on", stays(lg6) and not falls(lg6), lg6)
t7, lg7, g7 = run(kw={"A1.5": {"men": 70}}, pos=pos2)
check("10 a strong core does not change it: the fresh rider still ends the stay", not stays(lg7), lg7)

print("--- 5. a rider in melee with the general himself is the fight, not a new danger")
pos8 = dict(S, **{"E1.2": (-80, 112)})   # touching the general
t8, lg8, g8 = run(pos=pos8)
check("11 E1.2 at melee distance (2 m) of the general: it is the fight, the new rule does not end the stay",
      stays(lg8), lg8)
CS.CMD4C_DANGER_ALL_ON = False
t9, lg9, g9 = run(pos=pos8)
CS.CMD4C_DANGER_ALL_ON = OLD[3]   # the shipped default
check("12 same scene with the switch off gives the same stay decision as with it on",
      stays(lg8) == stays(lg9), (stays(lg8), stays(lg9)))

print("--- 6. other danger rules unchanged")
gs = groups()
gs[0]["name"] = "General escapes GE1"
t10, lg10, g10 = run(gs=gs)
check("13 GE1 escape group: no stay, group kept", not stays(lg10) and holder(g10, "A1.1").get("name") == "General escapes GE1", lg10)
t11, lg11, g11 = run(kw={"A1.1": {"men": 20}})
check("14 a worn general: no stay", not stays(lg11), lg11)
t12, lg12, g12 = run(pos=pos2, on=False)
check("15 CMD4C_ON off: no CMD4c line at all", not has(lg12, "CMD4c"), lg12)

(C4.CMD4_ON, C4.CMD4B_ON, CS.CMD4C_ON, CS.CMD4C_DANGER_ALL_ON, C4.CMD4_GEN_R) = OLD
print("\n%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
