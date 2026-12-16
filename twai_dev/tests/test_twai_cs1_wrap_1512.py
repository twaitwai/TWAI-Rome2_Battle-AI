"""test_twai_cs1_wrap_1512.py - CS1 fix 15.12. (game test 20261215_193043, village battle): the riders that join a rider melee
ride round to the REAR of the enemy rider that own riders already hold (attack_from "rear": the foot way flank_point, OS1,
PA1, HS1), they do not pile in head-on. Switch twai_cavsweep.CS1_WRAP_ON, analysis twai_cs1commit.plan res["wrap"].
Scene of the commit test (numbers chosen): 8 own riders against 7 of his, four own riders in contact with four of his
(t=465), 2 free own mates in reach (A1.7, A1.30), A1.4 and A2.5 far out. Full Tactician.step, then Executor.step.
Every guard of the sections B to D fails with CS1_WRAP_ON False (run the file with the argument "off": the guards flip).
Start: python twai_dev\\tests\\test_twai_cs1_wrap_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 pinned to shadow: this scene asserts the old CS1 bars 2.0 / 2.5 (written scene reason)
import math
import os
import sys

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cs1commit as CMT
import twai_exec as X
import twai_escape as ESC
import twai_groundfx as GX
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_COMMIT_ON, CS.CS1_WRAP_ON, GX.pair_factor, ESC.can_escape)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = CS.CS1_COMMIT_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


EQ, GEN, MIS = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("AOR_9_Campanian_Cav", "cav")
OWN = ["A1.4", "A1.6", "A1.7", "A1.30", "A1.34", "A1.35", "A2.4", "A2.5"]
HIS = ["E1.%d" % i for i in range(3, 10)]
ENG = ["A1.6", "A1.34", "A1.35", "A2.4"]
MATES = ["A1.7", "A1.30"]
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf")}
TYPES.update({k: EQ for k in OWN + HIS})
MEN = {k: 100 for k in OWN}
MEN.update({k: 50 for k in HIS})
MEN.update({"A1.1": 75, "A1.2": 150, "A1.3": 150})
XS = {"A1.4": 150, "A1.6": 190, "A1.7": 230, "A1.30": 270, "A1.34": 310, "A1.35": 350, "A2.4": 390, "A2.5": 430}


def unit(uid, x, z, types, men, **kw):
    typ, kind = types[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men.get(uid, 100), "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def __init__(self):
        self.sc = {}

    def score(self, uid):
        return self.sc.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A1.7": "hammer_left", "A1.30": "hammer_left", "A1.34": "hammer_right", "A1.35": "hammer_right",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, contact, types, men, ammo=None):
    pos = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
    for k in OWN:
        pos[k] = (XS[k], 40)
    for i, k in enumerate(HIS):
        pos[k] = (200 + 40 * i, 330)
    if contact:
        for i, k in enumerate(ENG):
            pos[k] = (230 + 40 * i, 200)
            pos[HIS[i]] = (230 + 40 * i, 215)
        for i, k in enumerate(HIS[4:]):
            pos[k] = (260 + 40 * i, 235)
    us = [unit(k, v[0], v[1], types, men, **({"ammo": ammo[k]} if ammo and k in ammo else {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def play(switch=True, n0=455, n1=480, contact_at=465, types=None, ammo=None, exe=False):
    """Full Tactician.step over ticks n0..n1 (pair factor 0.75 from the contact, break score 40: the full ratio falls, the
    static one stays). exe: Executor.step on every tick too. Returns {"groups": [{uid: group}], "orders": [{uid: order}],
    "logs", "t", "st"}."""
    CS.CS1_WRAP_ON = switch and SWITCH
    ty = dict(TYPES, **(types or {}))
    pf = GX.pair_factor
    cnow = {"on": False}
    GX.pair_factor = lambda tac, a, e: 0.75 if cnow["on"] and a.get("side") == "A" else pf(tac, a, e)
    logs, groups, orders, st = [], [], [], None
    t = tactician(logs)
    ex = X.Executor() if exe else None
    for tick in range(n0, n1):
        contact = tick >= contact_at
        cnow["on"] = contact
        st = scene(tick, contact, ty, MEN, ammo=ammo)
        if contact:
            for k in OWN:
                t.h1.sc[k] = 40
        t.tick, t.notes = tick, {}
        t.observe(st)
        t.step(st)
        groups.append({k: holder(t.last_groups, k) for k in OWN})
        if ex is not None:
            if tick == n0:
                ex.set_plan({"intent": "t", "groups": t.last_groups}, st)
            else:
                ex.set_plan({"intent": "t", "groups": t.last_groups}, st)
            orders.append(ex.step(st))
    GX.pair_factor = pf
    return {"groups": groups, "orders": orders, "logs": logs, "t": t, "st": st, "ex": ex}


def cs_logs(r, key=""):
    return [x for x in r["logs"] if "CS1" in x and key in x]


print("--- 0. switches")
check("switch CS1_WRAP_ON exists, default ON", OLD[4] is True)
check("CM_WRAP_LOAD is 1 (a joiner wraps when own riders are already on its enemy rider)", CMT.CM_WRAP_LOAD == 1)

print("--- A. the analysis (twai_cs1commit.plan): who wraps")
r = play(True, 455, 475)
t = r["t"]
ctx = CH.Ctx(t, r["st"])
ctx.static = False
m = t.__dict__["_cs1"]
cm = CMT.plan(ctx, m, None)
check("A1 plan: state hold, both free mates in the join", cm["state"] == "hold" and set(MATES) <= set(cm["join"]), cm["state"])
check("A2 plan: res['wrap'] exists and holds ids of own riders in contact",
      isinstance(cm.get("wrap"), dict) and cm["wrap"] and all(set(v) and set(v) <= set(ENG) | set(MATES) for v in cm["wrap"].values()),
      cm.get("wrap"))
eng_on = {}
for k_, es_ in CMT._engaged(ctx).items():
    for e_ in es_:
        eng_on.setdefault(e_["id"], []).append(k_)
check("A3 plan: the ids a wrapper is 'bound by' are the own riders in contact with its join target",
      all(set(eng_on.get(cm["join"][u], ())) <= set(cm["wrap"][u]) and cm["wrap"][u] for u in cm["wrap"]),
      (cm["wrap"], cm["join"], eng_on))
check("A4 plan: a wrapper is a joiner (wrap keys are in join)", set(cm["wrap"]) <= set(cm["join"]), cm)

print("--- B. the full step: the joiners get attack_from rear")
r = play(True, 455, 480, exe=True)
gs = r["groups"]
mates = [k for k in MATES + ["A1.4", "A2.5"] if k in OWN]
wrapped = [k for k in OWN if k not in ENG and gs[-1][k].get("attack_from") == "rear"]
check("B1 at least one free mate wraps (attack_from rear)", bool(wrapped), [(k, gs[-1][k].get("name"), gs[-1][k].get("attack_from")) for k in OWN])
check("B2 the wrapping groups are still CS1 hunts on an enemy rider of the melee",
      bool(wrapped) and all(gs[-1][k].get("name", "").startswith("CS1 hunt") and gs[-1][k].get("target") in HIS[:4] for k in wrapped),
      [(k, gs[-1][k]) for k in wrapped])
check("B3 the engaged riders are never given attack_from (they stay in)",
      all(not gs[-1][k].get("attack_from") for k in ENG), [(k, gs[-1][k]) for k in ENG])
lines = cs_logs(r, "wraps round to the rear of")
check("B4 one log line per wrapper 'CS1: <uid> wraps round to the rear of <tid> (bound by <ids>)'",
      bool(lines) and len(lines) == len(wrapped) and all(any(w in x for x in lines) for w in wrapped), (lines, wrapped))
check("B5 the log line names the own riders on the target", bool(lines) and all("(bound by A" in x for x in lines), lines)
w0 = wrapped[0] if wrapped else None
seen = [g[w0].get("attack_from") for g in gs[-6:]] if w0 else []
check("B6 sticky: the wrapper keeps attack_from rear and its target over the last 6 ticks",
      bool(w0) and all(x == "rear" for x in seen) and len({g[w0].get("target") for g in gs[-6:]}) == 1, seen)
check("B7 no second log line per wrapper on later ticks", bool(lines) and len(lines) == len(set(x.split(" wraps")[0] for x in lines)), lines)
check("B8 the sweep keeps its commit hold (no 'sweep off', no CS1 error)",
      not cs_logs(r, "sweep off") and not cs_logs(r, "error"), cs_logs(r, "off")[:2])

print("--- C. the executor: run-up point beside or behind the target, not through own riders")
o = r["orders"][-1]
st = r["st"]
own_eng = [st["by_id"][k] for k in ENG]


def seg_dist(p, a, b):
    ax, az, bx, bz = a[0], a[1], b[0], b[1]
    dx, dz = bx - ax, bz - az
    L2 = dx * dx + dz * dz
    k = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - az) * dz) / L2))
    return math.hypot(p[0] - (ax + k * dx), p[1] - (az + k * dz))


check("C0 two wrappers to check", len(wrapped) >= 2, wrapped)
for w in wrapped[:2]:
    od = o.get(w)
    tg = st["by_id"][gs[-1][w]["target"]]
    uw = st["by_id"][w]
    check("C %s executor order is a move to a run-up point (flank or rear), not an attack on the front" % w,
          od is not None and od[0] == "move", od)
    if od is None or od[0] != "move":
        continue
    pt = (od[1], od[2])
    ex_ = r["ex"]
    check("C %s the run-up point lies behind the enemy rider (z beyond him, away from the own engaged line) or beside him" % w,
          pt[1] >= tg["z"] - 1.0, (pt, (tg["x"], tg["z"])))
    check("C %s the way to the run-up point passes no engaged own rider within 12 m (no gallop through own units)" % w,
          all(seg_dist((e["x"], e["z"]), (uw["x"], uw["z"]), pt) > 12.0 for e in own_eng),
          [(e["id"], round(seg_dist((e["x"], e["z"]), (uw["x"], uw["z"]), pt))) for e in own_eng])

print("--- D. javelin riders in the cycle never wrap, the switch off keeps the head-on charge")
rj = play(True, 455, 480, types={"A1.7": MIS, "A1.30": MIS}, ammo={"A1.7": 20, "A1.30": 20})
gj = rj["groups"][-1]
check("D1 a javelin rider of the cycle (keep_range_m) gets no attack_from",
      all(not (gj[k].get("keep_range_m") and gj[k].get("attack_from")) for k in OWN), [(k, gj[k]) for k in MATES])
ro = play(False, 455, 480)
go = ro["groups"][-1]
check("D2 switch off: no joiner gets attack_from and no wrap log line",
      all(not go[k].get("attack_from") for k in OWN) and not cs_logs(ro, "wraps round"),
      [(k, go[k].get("attack_from")) for k in OWN])
check("D3 switch off: the free mates still hunt the melee head-on ('CS1 hunt', charge)",
      all(go[k].get("name", "").startswith("CS1 hunt") for k in MATES), [(k, go[k].get("name")) for k in MATES])
check("D4 a mate hunt before the contact has no attack_from (no melee to wrap round)",
      all(not rj["groups"][0][k].get("attack_from") for k in OWN), [(k, rj["groups"][0][k].get("attack_from")) for k in OWN])
CS.CS1_WRAP_ON = OLD[4]
print("")
print("cs1_wrap_1512: %d checks, %d fails" % (len(done), len(fails)))
raise SystemExit(len(fails) if SWITCH else 0)
