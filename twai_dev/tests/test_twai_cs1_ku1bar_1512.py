"""test_twai_cs1_ku1bar_1512.py - CS1 fix 15.12. (game test 20261215_083702, village battle): the rider hunt of enemy
riders that attack our general uses the KU1 bar, not the CS1 superiority bar. 08:41:36 "CS1: sweep off (superiority lost:
with general 1.63)" (CS1_SOLO_R 2.0 without him, CS1_WITH_GEN_R 2.5 with him) while the KU1 shadow said go at 1.30
several times ("KU1 shadow: CS1 A1.4 -> E1.32 kind rider_rider ratio 1.62: caller no (T 2.00), KU1 go (T 1.30)"), and
at 08:49:16 the riders did not come to the general in melee with E1.32 and E1.33.
Fix, in ONE place (no second free-standing rule): the riders that are offered to the ARB5 rider owner for a general under
attack (twai_gencover, src "CMD3", see test_twai_cmd3_cover_1512.py) are weighed by KU1 in the resolver (twai_caution.weigh
-> twai_judge.threshold: T of the goal plus the kind, rider_rider 0.1: 1.30 at goal attack, 1.60 at goal hold), the CS1
sweep and its constants (2.0 / 2.5) are not touched and not asked. Scene (numbers chosen): general A1.1 in melee with two
royal cavalry units (E1.2, E1.3), two own riders A1.4 and A1.5 300 m away, an enemy rider far in front; the CS1 sweep is
off by superiority (army ratio without the general 0.32, with him 0.60); the rider ratio of the job is set through the
wing picture (twai_wingpic.ratio_for, stub) so that the bars are tested, not the stats.
Every guard fails with CMD3G_ON False (run the file with the argument "off": the guards flip).
Start: python twai_dev\\tests\\test_twai_cs1_ku1bar_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix step 5, pinned 15.12.): the two idle left riders have no CMD3 or CS1 job at ratio 1.2 to 1.75 (the KU1 bar under test) and the book rides them to the centre wing where the general's attackers stand (eta 5 s, v 555 and 610), so the asserted 'Guard general CMD3' groups and 'no rider goes' do not occur; this test checks the KU1 bars of CS1 and CMD3, not the chess offers
import copy
import os
import sys

import twai_arb5rider as AR
import twai_cavsweep as CS
import twai_gencover as GC
import twai_jobvalue as JV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (GC.CMD3G_ON, JV.JV_COVERGEN_ON, CS.CS1_ON)
GC.CMD3G_ON = JV.JV_COVERGEN_ON = SWITCH


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


TY = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("Rom_Equites", "cav"),
      "A1.6": ("Rom_Principes_Early_Allied", "inf"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
      "A1.8": ("Rom_Principes_Early_Allied", "inf"), "A1.9": ("Rom_Principes_Early_Allied", "inf"),
      "A1.2": ("Gal_Axewarriors", "inf"), "E1.2": ("Gal_Axewarriors", "inf"), "E1.3": ("Gal_Axewarriors", "inf"),
      "E1.4": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Royal_Cav", "cav"), "E1.8": ("Gre_Royal_Cav", "cav")}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.6": "line2", "A1.7": "line2", "A1.8": "reserve", "A1.9": "reserve",
         "A1.4": "hammer_left", "A1.5": "hammer_right"}
POS = {"A1.1": (0, 0), "A1.2": (-300, 0), "A1.6": (150, -180), "A1.7": (-150, -180), "A1.8": (0, -190),
       "A1.4": (300, -60), "A1.5": (-250, -80), "E1.2": (0, 10), "E1.3": (10, 0), "E1.4": (60, 600)}
MEN = {"E1.2": 180, "E1.3": 180}


def unit(uid, x, z, men=100):
    typ, kind = TY[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN.get(uid, men), "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, *v) for k, v in pos.items()]
    for u in us:
        if men and u["id"] in men:
            u["men"] = men[u["id"]]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -100.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles or ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def play(pos=None, ticks=20, roles=None, drop=(), men=None, t=None, logs=None, k0=0):
    """The full Tactician.step; the general loses 2 men per 10 s. Returns (t, [final groups per tick], logs)."""
    logs = [] if logs is None else logs
    t = t or tactician(logs, roles)
    p = {k: v for k, v in dict(POS, **(pos or {})).items() if k not in drop}
    out = []
    for k in range(ticks):
        st = scene(k0 + k, p, dict({"A1.1": 100 - k // 5}, **(men or {})))
        t.step(st)
        out.append(copy.deepcopy(t.last_groups))
    return t, out, logs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None) or {}


def cmd3(logs):
    return [x for x in logs if x.startswith("CMD3 fix")]


def cover(gs, uid):
    return holder(gs, uid).get("name", "").startswith("Guard general CMD3")



import twai_caution as CAU  # noqa: E402
import twai_cavhold as CH  # noqa: E402
import twai_judge as KU  # noqa: E402
import twai_wingpic as WP  # noqa: E402

TY["E1.2"], TY["E1.3"] = TY["E1.7"], TY["E1.8"]   # two royal cavalry units on the general
R = [1.5]
WP_OLD = WP.ratio_for
WP.ratio_for = lambda tac, st, uid, t: R[0]


def run(r, posture="attack", gc=True, ticks=10, pos=None, drop=()):
    R[0] = r
    GC.CMD3G_ON = gc and SWITCH
    logs = []
    t = tactician(logs)
    t.plan["posture"] = posture
    _t, out, _lg = play(pos=pos, ticks=ticks, t=t, logs=logs, drop=drop)
    GC.CMD3G_ON = SWITCH
    return t, out, logs


def sent(out, k=-1):
    return [u for u in ("A1.4", "A1.5") if cover(out[k], u)]


t1, o1, l1 = run(1.5)
st = scene(9, POS, {"A1.1": 99})
t1.tick = 9
t1.observe(st)
r0, r1 = CH.army_ratio_without_general(t1, st), CH.army_ratio(t1, st)
check("1 the scene: the CS1 sweep is off by superiority (without the general %.2f under 2.0, with him %.2f under 2.5)"
      % (r0, r1), CS.want(r0, r1) is None and CS.CS1_SOLO_R == 2.0 and CS.CS1_WITH_GEN_R == 2.5, (r0, r1))
check("2 no CS1 hunt group in the final groups of any tick (the sweep never started)",
      not any(g.get("name", "").startswith("CS1") for gs in o1 for g in gs), [g["name"] for g in o1[-1]])
check("3 the KU1 bar of the kind and goal: rider_rider at goal attack is 1.30, the CS1 bar stays 2.0",
      abs(KU.threshold(t1, "rider_rider", 0.0, "attack") - 1.3) < 1e-9 and abs(KU.threshold(t1, "rider_rider", 0.0, "hold") - 1.6) < 1e-9)
check("4 ratio 1.5 (the owner's log: 1.62): both riders go to the general, KU1 go, though CS1 would not",
      len(sent(o1)) == 2, [holder(o1[-1], u).get("name") for u in ("A1.4", "A1.5")])
check("5 their targets are the two enemies on the general, not the far enemy rider",
      all(holder(o1[-1], u).get("target") in ("E1.2", "E1.3") for u in sent(o1)), [holder(o1[-1], u) for u in sent(o1)])
check("6 the log of the offer names the KU1 bar and the CS1 bar it replaces",
      any("KU1 rider_rider T 1.30, not CS1 2.0" in x for x in l1), [x for x in l1 if "CMD3 fix" in x])
check("7 the resolver says why: 'ARB5 rider: A1.5 CMD3 E1.x ... wins over hammer'",
      any(x.startswith("ARB5 rider: A1.5 CMD3 E1.") and " wins over hammer" in x for x in l1), [x for x in l1 if "ARB5 rider" in x][:2])
t2, o2, l2 = run(1.2)
check("8 ratio 1.2 is under the KU1 bar: no rider goes, and the log says 'weigh no'",
      not sent(o2) and any(" weigh no" in x for x in l2), ([holder(o2[-1], u).get("name") for u in ("A1.4", "A1.5")], [x for x in l2 if "ARB5 rider" in x][-1:]))
t3, o3, l3 = run(1.5, gc=False)
check("9 CMD3G_ON off (as in the game): the same ratio 1.5, the riders stay on 'Hammer waits'",
      not sent(o3) and not any(x.startswith("CMD3 fix") for x in l3), [holder(o3[-1], u).get("name") for u in ("A1.4", "A1.5")])
t4, o4, l4 = run(1.5, posture="defend")
check("10 goal hold (posture defend): T is 1.60, ratio 1.5 stays home; the bar follows the goal (twai_judge), not a new number",
      KU.goal(t4) == "hold" and not sent(o4), (KU.goal(t4), [holder(o4[-1], u).get("name") for u in ("A1.4", "A1.5")]))
t5, o5, l5 = run(1.75, posture="defend")
check("11 goal hold, ratio 1.75 (over 1.60): they go",
      len(sent(o5)) == 2, [holder(o5[-1], u).get("name") for u in ("A1.4", "A1.5")])
a, t_, _g = CAU.weigh(t1, "A1.4", {"against": "E1.2", "ratio": 1.62, "risk": 0.0, "kind": "rider_rider", "src": "CMD3"}, 20, "attack")
b, t__, _g = CAU.weigh(t1, "A1.9", {"against": "E1.2", "ratio": 1.62, "risk": 0.0, "kind": "rider_foot_bound", "src": "CMD3"}, 20, "attack")
check("12 the weighing of the owner's ratio 1.62: go at rider_rider (T 1.30), also at a foot target bound by own units (T 0.90)",
      a is True and b is True and abs(t_ - 1.3) < 1e-9 and abs(t__ - 0.9) < 1e-9, (a, t_, b, t__))
w1 = CAU.weigh(t1, "A1.8", {"against": "E1.2", "ratio": 1.62, "risk": 0.0, "kind": "rider_rider", "src": "CMD3"}, 20, "attack")[0]
w2 = CAU.weigh(t1, "A1.8", {"against": "E1.2", "ratio": 1.25, "risk": 0.0, "kind": "rider_rider", "src": "CMD3"}, 21, "attack")[0]
w3 = CAU.weigh(t1, "A1.7", {"against": "E1.2", "ratio": 1.25, "risk": 0.0, "kind": "rider_rider", "src": "CMD3"}, 21, "attack")[0]
check("13 hysteresis of KU1 (0.15): a go at 1.62 is kept at 1.25, a fresh weighing at 1.25 is a no",
      w1 is True and w2 is True and w3 is False, (w1, w2, w3))
t6, o6, l6 = run(1.5, ticks=14, drop=("E1.2", "E1.3"))
check("14 the attackers gone (dead or out of melee): the request and the cover end, no rider is sent on a vanished threat",
      not sent(o6), [holder(o6[-1], u).get("name") for u in ("A1.4", "A1.5")])
t7, o7, l7 = run(1.5, ticks=20)
GC.CMD3G_ON = SWITCH
tw = tactician([])
keep = [u for u in ("A1.4", "A1.5") if cover(o7[10], u)]
check("15 the cover is a steady job: the same rider holds it from tick 10 to the end (the 20 % switch rule and the hold stay)",
      keep and all(cover(o7[k], u) and holder(o7[k], u).get("target") == holder(o7[10], u).get("target")
                   for u in keep for k in range(11, 20)), [(k, holder(o7[k], keep[0] if keep else "A1.5").get("name")) for k in (10, 14, 19)])
WP.ratio_for = WP_OLD
check("16 CS1's own constants are unchanged by the fix (the sweep keeps its bar for riders that do not attack the general)",
      CS.CS1_SOLO_R == 2.0 and CS.CS1_WITH_GEN_R == 2.5 and CS.CS1_ON == OLD[2], (CS.CS1_SOLO_R, CS.CS1_WITH_GEN_R))

GC.CMD3G_ON, JV.JV_COVERGEN_ON, CS.CS1_ON = OLD
print("%d checks, %d failed" % (len(done), len(fails)))
sys.exit(len(fails))
