"""test_twai_cs1_genblow_1512.py - CS1 fix 15.12. (game test 20261215_193043, village battle): the general strikes the decisive
blow of a long rider melee. Before the fix A2.1 stayed at his GE4 slot 250 to 590 m from the melee ("General", GEN_KEEP), the
cover strike (80 m) never fired, mode B was never re-checked under the held melee and no ratio with the general was logged.
Switch twai_cavsweep.CS1_GEN_BLOW_ON: (1) under a held rider melee in mode A the ratio WITH the general is re-judged every
KU1_REJUDGE_S against the KU1 general bar (goal attack: T 1.2 + 0.2 = 1.4) and _gen_may_ride (GN2, escort, threat) decides:
mode B, he rides; (2) in mode A the general's cover point is behind the held melee (CS1_GEN_BEHIND_M), not his slot, and the
existing strike fires there; never with a free enemy rider near that point; (3) "CS1: ratios with general ..." every 10 s.
KU1 is live here (default), goal attack. Full Tactician.step. Scene of the wrap test: 4 own riders in contact with 4 of his
from t=465, the general far out. line=near: line 1 stands so that the melee lies inside GN2's 100 m of his place.
Start: python twai_dev\\tests\\test_twai_cs1_genblow_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cs1commit as CMT
import twai_escape as ESC
import twai_groundfx as GX
import twai_judge as KU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_COMMIT_ON, CS.CS1_GEN_BLOW_ON, GX.pair_factor, CH.army_ratio_static,
       CS._gen_may_ride, KU.KU1_MODE)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = CS.CS1_COMMIT_ON = True
KU.KU1_MODE = "live"


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


EQ, GEN = ("Rom_Equites", "cav"), ("Rom_General", "cav")
OWN = ["A1.4", "A1.6", "A1.7", "A1.30", "A1.34", "A1.35", "A2.4", "A2.5"]
HIS = ["E1.%d" % i for i in range(3, 10)]
ENG = ["A1.6", "A1.34", "A1.35", "A2.4"]
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf")}
TYPES.update({k: EQ for k in OWN + HIS})
MEN = {k: 100 for k in OWN}
MEN.update({k: 50 for k in HIS})
MEN.update({"A1.1": 75, "A1.2": 150, "A1.3": 150})
XS = {"A1.4": 150, "A1.6": 190, "A1.7": 230, "A1.30": 270, "A1.34": 310, "A1.35": 350, "A2.4": 390, "A2.5": 430}
GEN_AT = (280.0, -175.0)   # 375 m from the melee, 300 m from his place (GN2: he cannot ride from there)
GEN_NEAR = (280.0, 30.0)   # 95 m from his place behind line 1 (GN2 allows the ride), 170 m from the melee


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN.get(uid, 100), "routing": False, "moving": False,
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


def scene(tick, contact, near, free_at=None, reserve=True):
    """near: line 1 stands at the melee (GN2: his place lies within 100 m of it). free_at: (x, z) of a free enemy rider
    (E1.9, in no melee) beside the general's cover point."""
    pos = {"A1.1": GEN_NEAR if near else GEN_AT, "A1.2": (150, 195) if near else (-60, 0), "A1.3": (410, 195) if near else (60, 0)}
    for k in OWN:
        pos[k] = (XS[k], 40)
    for i, k in enumerate(HIS):
        pos[k] = (200 + 40 * i, 330)
    if contact:
        for i, k in enumerate(ENG):
            pos[k] = (230 + 40 * i, 200)
            pos[HIS[i]] = (230 + 40 * i, 215)
        for i, k in enumerate(HIS[4:] if reserve else ()):
            pos[k] = (260 + 40 * i, 235)
        if free_at is not None:
            pos["E1.9"] = free_at
    us = [unit(k, v[0], v[1]) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def play(switch=True, n0=455, n1=490, c0=465, c1=10 ** 9, near=True, free_at=None, statics=None, reserve=True):
    """Full Tactician.step over ticks n0..n1, contact from c0 to c1 (pair factor 0.75, break score 40 from the contact).
    statics = (without general, with general) replaces CH.army_ratio_static. Returns {"g": [{uid: group}], "logs", "t", "st"}."""
    CS.CS1_GEN_BLOW_ON = switch and SWITCH
    pf = GX.pair_factor
    cnow = {"on": False}
    GX.pair_factor = lambda tac, a, e: 0.75 if cnow["on"] and a.get("side") == "A" else pf(tac, a, e)
    if statics is not None:
        CH.army_ratio_static = lambda tac, st, wo=False: statics[0] if wo else statics[1]
    logs, out, st = [], [], None
    t = tactician(logs)
    for tick in range(n0, n1):
        contact = c0 <= tick < c1
        cnow["on"] = contact
        st = scene(tick, contact, near, free_at, reserve)
        if contact:
            for k in OWN:
                t.h1.sc[k] = 40
        t.tick, t.notes = tick, {}
        t.observe(st)
        t.step(st)
        out.append({k: holder(t.last_groups, k) for k in OWN + ["A1.1"]})
    GX.pair_factor = pf
    CH.army_ratio_static = OLD[6]
    return {"g": out, "logs": logs, "t": t, "st": st}


def cs_logs(r, key=""):
    return [x for x in r["logs"] if "CS1" in x and key in x]


def gname(r, i, uid="A1.1"):
    return str(r["g"][i].get(uid, {}).get("name"))


print("--- 0. switches and bars")
check("switch CS1_GEN_BLOW_ON exists, default ON", OLD[4] is True)
check("KU1 live, goal attack: the general bar is 1.4 (T attack 1.2 + KIND_OFF general 0.2), riders 1.3",
      abs(CS.bars(tactician([]))[1] - 1.4) < 1e-9 and abs(CS.bars(tactician([]))[0] - 1.3) < 1e-9, CS.bars(tactician([])))

print("--- A. general 170 m from the melee, ratio with him over the bar, GN2 allows (line 1 at the melee): mode B, he rides")
r = play(True, near=True, reserve=False)   # no free rider of his behind the melee (GN2 refuses a ride that is cut off)
blow = cs_logs(r, "general blow")
check("A1 one log line 'CS1: general blow: ... (with general r over the KU1 general bar 1.4)'",
      len(blow) == 1 and "1.4" in blow[0], blow)
check("A2 'CS1: sweep on (mode B, with general ...' follows", bool(cs_logs(r, "sweep on (mode B")), cs_logs(r, "sweep on"))
i1 = len(r["g"]) - 1
check("A3 the general hunts an enemy rider of the melee: 'CS1 hunt A1.1' with a HIS target",
      gname(r, i1) == "CS1 hunt A1.1" and r["g"][i1]["A1.1"].get("target") in HIS, r["g"][i1].get("A1.1"))
check("A4 the free mates still have their joins ('CS1 hunt') while he rides", all(
    str(r["g"][i1][k].get("name")).startswith("CS1 hunt") for k in ("A1.7", "A1.30")), [r["g"][i1][k].get("name") for k in ("A1.7", "A1.30")])
modes = [x for x in cs_logs(r, "sweep on")]
check("A5 sticky: under the held melee no flip back to mode A in 20 ticks (L212 gate)",
      not any("mode A" in x for x in modes[1:]) and "mode B" in " ".join(modes), modes)

print("--- B. GN2 refuses (line 1 far away): mode A, the general covers BEHIND the held melee, not at his slot")
r = play(True, near=False)
check("B1 before the contact he stays at his GE4 slot group 'General'", gname(r, 5) == "General", gname(r, 5))
i1 = len(r["g"]) - 1
gg = r["g"][i1]["A1.1"]
check("B2 under the held melee he has the group 'CS1 cover A1.1' (a move)", gname(r, i1) == "CS1 cover A1.1" and gg.get("task") == "move", gg)
pt = gg.get("to") or (0, 0)
st = r["st"]
ens = [st["by_id"][k] for k in HIS[:4]]
cen = (sum(st["by_id"][k]["x"] for k in ENG) / 4.0, sum(st["by_id"][k]["z"] for k in ENG) / 4.0)
check("B3 the point lies CS1_GEN_BEHIND_M behind the melee centre (own side, z below it) and within the strike reach of his riders",
      pt[1] < cen[1] and abs(math.hypot(pt[0] - cen[0], pt[1] - cen[1]) - CS.CS1_GEN_BEHIND_M) < 1.0
      and min(math.hypot(pt[0] - e["x"], pt[1] - e["z"]) for e in ens) <= CS.CS1_GEN_STRIKE_M, (pt, cen))
check("B5 a log line 'CS1: general A1.1 covers behind the held melee at (x, z), not at his slot'",
      bool(cs_logs(r, "covers behind the held melee")), cs_logs(r, "general")[:3])
check("B6 mode A kept (no 'sweep on (mode B'): GN2 refused, the refusal is logged once",
      not cs_logs(r, "sweep on (mode B") and len(cs_logs(r, "cannot strike the held melee")) == 1, cs_logs(r, "general")[:4])
r2 = play(True, n1=500, c1=478, near=False)
check("B7 melee over (no contact from t=478): his group is 'General' again, the GE4 slot is his base",
      gname(r2, len(r2["g"]) - 1) == "General", [gname(r2, i) for i in (11, 14, 20, 30, 40, 44)])

print("--- C. a general threatened by a free enemy rider stays at his slot")
rt = play(True, near=False, free_at=(cen[0], cen[1] - CS.CS1_GEN_BEHIND_M - 20.0))
check("C1 a free enemy rider (no melee) 20 m from the cover point: no cover group, he keeps 'General'",
      gname(rt, len(rt["g"]) - 1) == "General", gname(rt, len(rt["g"]) - 1))
check("C2 ... and no 'covers behind the held melee' line", not cs_logs(rt, "covers behind the held melee"), cs_logs(rt, "general")[:3])
rt2 = play(True, near=False, free_at=(cen[0] + 400.0, cen[1] - 300.0))
check("C3 a free enemy rider far from the point does not stop the cover", gname(rt2, len(rt2["g"]) - 1) == "CS1 cover A1.1", gname(rt2, len(rt2["g"]) - 1))

print("--- D. under the bar: no blow, ratios logged, cover rules")
rb = play(True, near=True, statics=(1.0, 1.3))
check("D1 with-general ratio 1.3 under the bar 1.4: no blow, no mode B", not cs_logs(rb, "general blow") and not cs_logs(rb, "sweep on (mode B"), cs_logs(rb, "general")[:3])
rl = play(True, near=False, n1=500)
rat = cs_logs(rl, "ratios with general")
check("D2 the ratio line 'CS1: ratios with general r (T general t), without general ...' is logged under the held melee, once per 10 s",
      1 <= len(rat) <= 4 and all("(T general 1.40)" in x and "melee held" in x for x in rat), rat)

ctx = CH.Ctx(rl["t"], rl["st"])
mem = rl["t"].__dict__["_cs1"]
cm = CMT.plan(ctx, mem, None)
gen = rl["st"]["by_id"]["A1.1"]
check("D4 job groups of the general (Guard general, General GE3, General GN1, Escape): _cover returns None (his job stays)",
      all(CS._cover(ctx, mem, gen, {"name": nm, "units": ["A1.1"]}, cm) is None
          for nm in ("Guard general A1.1", "General GE3 meets E1.3", "General GN1 hunt", "Escape A1.1")))
check("D5 the slot 'General' under a held melee: _cover returns the cover move",
      (CS._cover(ctx, mem, gen, {"name": "General", "units": ["A1.1"]}, cm) or {}).get("name") == "CS1 cover A1.1")
x0, z0 = gen["x"], gen["z"]
gen["x"], gen["z"] = cen[0], cen[1] - CS.CS1_GEN_BEHIND_M   # standing at the cover point (a direct call: GE3 and others write him too in a full step)
sg = CS._cover(ctx, mem, gen, {"name": "General", "units": ["A1.1"]}, cm) or {}
gen["x"], gen["z"] = x0, z0
check("D7 standing 50 m behind the melee the cover strikes an enemy rider of it (within the 80 m reach), the one in melee first",
      sg.get("task") == "attack" and sg.get("target") in HIS[:4] and sg.get("name") == "CS1 cover A1.1", sg)
check("D6 without cm (no held melee) the slot 'General' is untouched as before",
      CS._cover(ctx, mem, gen, {"name": "General", "units": ["A1.1"]}) is None)

print("--- E. the blow ride is refused later: the joiners are still ordered, no break out of the loop")
CS._gen_may_ride = lambda *a, **k: (False, "escort")
CS_blow = CS._blow_ok
CS._blow_ok = lambda *a, **k: True   # the sweep goes to mode B, then the ride itself is refused
re_ = play(True, near=True, reserve=False)
CS._gen_may_ride, CS._blow_ok = OLD[7], CS_blow
ie = len(re_["g"]) - 1
check("E1 mode B with a refused general: the free mates still hunt (CS1 hunt, no 'no CS1 groups')",
      all(str(re_["g"][ie][k].get("name")).startswith("CS1 hunt") for k in ("A1.7", "A1.30"))
      and not cs_logs(re_, "mode B without the general riding"), [re_["g"][ie][k].get("name") for k in ("A1.7", "A1.30")])
check("E2 and the general covers behind the melee (cover group)", gname(re_, ie) == "CS1 cover A1.1", gname(re_, ie))

print("--- F. switch off: the old behaviour")
ro = play(False, near=True)
check("F1 switch off: no blow, no ratios line, general stays 'General' in the whole run",
      not cs_logs(ro, "general blow") and not cs_logs(ro, "ratios with general")
      and all(gname(ro, i) == "General" for i in range(len(ro["g"]))), [gname(ro, i) for i in (5, 15, 25)])
ro2 = play(False, near=False)
check("F2 switch off, GN2 refusing: no cover behind the melee", not cs_logs(ro2, "covers behind") and gname(ro2, len(ro2["g"]) - 1) == "General", gname(ro2, len(ro2["g"]) - 1))

CS.CS1_GEN_BLOW_ON, CS._gen_may_ride, CS.CS1_ON = OLD[4], OLD[7], OLD[0]
KU.KU1_MODE = OLD[8]
print("")
print("cs1_genblow_1512: %d checks, %d fails" % (len(done), len(fails)))
raise SystemExit(len(fails) if SWITCH else 0)
