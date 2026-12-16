"""test_twai_cmd4_book_1512.py - CMD4 fix 15.12., step 4 of the cavalry leader design (twai_cavjob, switch CMD4_JOB_ON):
the job book offers every free shock rider one rear target (bound enemy foot, no two riders on one target, kept until the
target routs, dies, is unbound, SP2 refuses it or IR1_MAX_S) and, when a free enemy rider reaches the rear riders or the
wing turns cover, one pack at the CH1 wait point valued as cover. The tests read the FINAL groups of Tactician.step.
Start: python twai_dev\\tests\\test_twai_cmd4_book_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_arb5rider as A5R
import twai_cavhold as CH
import twai_cavjob as CJ
import twai_cavspear as SP
import twai_cmdcav as CMDC
import twai_jobvalue as JV
import twai_propose as PRO
import twai_tactics as T

if not CJ.CMD4_JOB_ON:   # a run with the switch forced off (regression with the switches off): the on sections cannot run
    print("RESULT cmd4_book_1512: SKIPPED (CMD4_JOB_ON forced off; the off section G runs inside this test)")
    sys.exit(0)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False
CH.CH1_ON = CH.CH1B_ON = True
SW0 = (PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, CJ.CMD4_JOB_ON)
PRO.ARB5_MODE, PRO.ARB5_RIDER_ALL_ON = "live", True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


EQ, GEN, PR, HO = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("Rom_Principes_Early_Allied", "inf"), ("Gre_Hoplites", "inf")
TY = {"A1.1": GEN, "A1.2": PR, "A1.3": PR, "A1.5": PR, "A1.4": EQ, "A1.6": EQ, "A1.7": EQ, "A1.8": PR, "A1.9": PR,
      "A1.10": PR, "E1.31": HO, "E1.32": HO, "E1.33": HO, "E1.34": HO, "E1.35": HO, "E1.36": HO, "E1.21": HO, "E1.28": PR, "E1.8": PR, "E1.2": EQ, "E1.3": EQ, "E1.4": EQ}
RIDERS = ("A1.4", "A1.6", "A1.7")


def unit(uid, x, z, **kw):
    typ, kind = TY[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 75 if uid == "A1.1" else 150 if kind == "inf" else 60,
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


LAST = {}
RES0 = PRO.resolve


def _res(tac, st, groups, foes):
    out = RES0(tac, st, groups, foes)
    LAST["g"] = copy.deepcopy(groups)
    return out


PRO.resolve = _res


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "line1", "A1.4": "hammer_left",
               "A1.6": "hammer_left", "A1.7": "hammer_left", "A1.8": "reserve", "A1.9": "reserve", "A1.10": "reserve"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


BASE = {"A1.1": (0, -70), "A1.2": (-150, 100), "A1.3": (-200, 100), "A1.5": (-250, 100), "A1.4": (-350, 0),
        "A1.6": (-380, 0), "A1.7": (-320, -20), "A1.8": (-330, 60), "A1.9": (-300, 70), "A1.10": (-360, 70),
        "E1.21": (-150, 112), "E1.28": (-200, 112), "E1.8": (-250, 112), "E1.31": (100, 420), "E1.32": (150, 420),
        "E1.33": (200, 420), "E1.34": (250, 420), "E1.35": (300, 420), "E1.36": (350, 420)}   # the rest of his army: no "won"
DANGER = {"E1.2": (-350, 150), "E1.3": (-330, 160), "E1.4": (-370, 160)}


def scene(tick, over=None, **flags):
    pos = dict(BASE)
    pos.update(over or {})
    us = [unit(k, v[0], v[1], **flags.get(k, {})) for k, v in pos.items() if v is not None]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True}


def run(t, ticks, over_of=None, t0=1700, flags_of=None):
    """Step the tactician over `ticks` (list of seconds from t0); returns [{uid: (name, target, to)}] of the final groups."""
    out = []
    for i in ticks:
        st = scene(t0 + i, (over_of or (lambda i: {}))(i), **((flags_of or (lambda i: {}))(i)))
        t.tick = t0 + i
        t.observe(st)
        t.step(st)
        out.append({u: next(((g.get("name"), g.get("target"), g.get("to")) for g in LAST.get("g", [])
                             if u in (g.get("units") or ())), None) for u in RIDERS})
    return out


def tgts(rows):
    return [{u: r[u][1] for u in RIDERS} for r in rows]


print("--- A. switch, value, constants")
check("A1 switch default ON, CMD4 and (with the book on) flank are job sources", CJ.CMD4_JOB_ON is True and "CMD4" in A5R.JOB_SRCS
      and A5R.job_src("flank") and not A5R.job_src("other"))
st0 = scene(1700)
t0_ = tactician([])
t0_.tick = 1700
check("A2 a move job with a stated gain: v = gain - risk, P 1; without a gain today's cover value", JV.value(
    t0_, st0, "A1.4", {"src": "CMD4", "job": "wait", "tid": None, "gain": 10.0, "risk": 3.0}) == (7.0, 10.0, 1.0, 3.0)
      and JV.value(t0_, st0, "A1.4", {"src": "CMD4", "job": "wait", "tid": None})[1:] == (0.0, 1.0, 0.0))

print("--- B. rear book: one target per rider for 60 s")
lg = []
t = tactician(lg)
rows = run(t, range(0, 61, 3))
tg = tgts(rows)
last = tg[-1]
check("B1 every rider holds a rear target (foot bound with own units)", all(last[u] for u in RIDERS), last)
check("B2 no two riders on one target", len(set(last.values())) == len(RIDERS), last)
check("B3 one distinct target per rider for 60 s (no change after the first pick)",
      all(len({r[u] for r in tg[1:]}) == 1 for u in RIDERS), [r for r in tg][:4])
check("B4 the winners are the book's rear job (Flank group, src CMD4 in the ARB5 log)",
      all((rows[-1][u][0] or "").startswith("Flank") for u in RIDERS)
      and any("ARB5 rider: A1.4 CMD4" in x for x in lg), rows[-1])
check("B5 tac.assign follows the winner; log CMD4: rear once per rider", all(
    (t.assign.get(u) or (None,))[0] == last[u] for u in RIDERS) and sum(1 for x in lg if x.startswith("CMD4: rear A1.4")) == 1,
      {u: t.assign.get(u) for u in RIDERS})

print("--- C. the assignment ends")
g0 = last["A1.6"]
over_r = lambda i: {g0: None} if False else {}   # noqa: E731
t2 = tactician([])
run(t2, range(0, 10, 3))
st = scene(1710)
tid = t2.__dict__["_cmd4job"]["rear"]["A1.6"]["tid"]
sr = copy.deepcopy(st)
sr["by_id"][tid]["routing"] = True
rows = run(t2, [12], lambda i: {})
# routing target: its assignment is dropped and nobody is sent after the router
t3 = tactician([])
run(t3, range(0, 10, 3))
st = scene(1712)
for u in st["units"]:
    if u["id"] == tid:
        u["routing"] = True
t3.tick = 1712
t3.observe(st)
t3.step(st)
check("C1 a routing target is dropped (no chase from the book)", t3.__dict__["_cmd4job"]["rear"].get("A1.6", {}).get("tid") != tid
      and all(g.get("target") != tid for g in LAST["g"] if g.get("name", "").startswith("Flank")))
PU = __import__("twai_pursuit2")
ch0 = PU.chase_ok
PU.chase_ok = lambda tac, st_: False
rv = JV.value(t3, st, "A1.6", {"src": "CMD4", "job": "attack", "tid": tid, "mates": ()})
PU.chase_ok = ch0
check("C2 a routing target is worth 0 while the chase gate is closed", rv[0] == 0.0, rv)
# unbound: its own foot walks away
t4 = tactician([])
run(t4, range(0, 10, 3))
st = scene(1712, {"A1.2": (-150, 400), "A1.3": (-200, 400), "A1.5": (-250, 400)})
for k_ in (1712, 1714, 1717):   # CMD4_UNBOUND_S 4: the melee line breathes, a target unbound for 5 s is gone
    st = scene(k_, {"A1.2": (-150, 400), "A1.3": (-200, 400), "A1.5": (-250, 400)})
    t4.tick = k_
    t4.observe(st)
    t4.step(st)
    if k_ == 1712:
        kept_at_once = bool(t4.__dict__["_cmd4job"]["rear"])
check("C3 target no longer bound: assignments dropped after CMD4_UNBOUND_S (not at once)", kept_at_once and not t4.__dict__["_cmd4job"]["rear"], t4.__dict__["_cmd4job"]["rear"])
# 90 s cap
t5 = tactician([])
run(t5, range(0, 10, 3))
m5 = t5.__dict__["_cmd4job"]
rec = m5["rear"]["A1.4"]
u4 = scene(1710)["by_id"]["A1.4"]
t_ = scene(1710)["by_id"][rec["tid"]]
old = dict(rec, t0=1710 - 91)
check("C4 IR1_MAX_S: a 91 s old assignment is no longer valid, a fresh one is",
      not CJ._valid(t5, scene(1710), u4, t_, old, 1710, 90.0) and CJ._valid(t5, scene(1710), u4, t_, dict(rec, t0=1705), 1710, 90.0))
# SP2 refuses
sp0 = SP.spear_ok
SP.spear_ok = lambda tac, st, u, e, mates=(), who="": (False, "test") if e["id"] == "E1.21" else (True, "")
t6 = tactician([])
run(t6, range(0, 10, 3))
SP.spear_ok = sp0
check("C5 P1 (SP2) refuses the spear: nobody gets E1.21", "E1.21" not in {r["tid"] for r in t6.__dict__["_cmd4job"]["rear"].values()},
      t6.__dict__["_cmd4job"]["rear"])

print("--- D. pack under danger, rear again after")
_CS = __import__("twai_cavsweep")
_PK0 = _CS.CS1_PACK_ON
_CS.CS1_PACK_ON = False   # scene reason (CS1 fix 15.12. e): three riders with the sweep on and enemy riders at the rear: the CS1 pack now takes them with its own gather decision; this section asserts CMD4's own pack move
lg = []
t = tactician(lg)
rows = run(t, [0, 3, 6] + list(range(9, 25, 3)), lambda i: DANGER if 6 <= i < 15 else {})
check("D1 before the danger: rear targets", all((rows[1][u][0] or "").startswith("Flank") for u in RIDERS), rows[1])
check("D2 free enemy riders reach the rear riders: all three get the pack move", all(
    "pack at the wait point" in (rows[2][u][0] or "") and rows[2][u][2] for u in RIDERS), rows[2])
check("D3 one CMD4 pack (log once) that wins by value", sum(1 for x in lg if x.startswith("CMD4: pack left:")) == 1
      and any("CMD4 wait v" in x and "wins over" in x for x in lg), [x for x in lg if "CMD4" in x])
check("D4 the pack point is the CH1 wait point (behind own foot, not at the enemy)", all(
    rows[2][u][2][1] < 112 for u in RIDERS), rows[2])
tc = tactician([])
run(tc, [0, 3, 6], lambda i: DANGER if i >= 6 else {})
cu = CMDC.CH.Ctx(tc, scene(1706, DANGER), {"u": {}})
cd = CMDC.candidates(cu, [{"name": "Hammer %s" % u, "units": [u], "task": "move", "to": [-330, 20]}
                          for u in RIDERS], 1706)
core = CMDC._core(cu, cd, {}, [e for e in cu.fight if CH.rider(tc, e)])
check("D6 no skirmisher: CMD4's core is a pack rider (the one nearest the threat)", core is not None and core["id"] in RIDERS, core)
CJ.CMD4_JOB_ON = False
core0 = CMDC._core(cu, cd, {}, [e for e in cu.fight if CH.rider(tc, e)])
CJ.CMD4_JOB_ON = True
check("D6b switch off: no core without a skirmisher (as before)", core0 is None, core0)
tl = [r for r in rows]
check("D7 danger gone: the pack ends after CMD4_STATE_S, rear groups with the OLD targets return",
      all((tl[-1][u][0] or "").startswith("Flank") and tl[-1][u][1] == rows[1][u][1] for u in RIDERS)
      and any(x.startswith("CMD4: pack left ends") for x in lg), tl[-1])

_CS.CS1_PACK_ON = _PK0
print("--- E. an enemy rider bound by own foot is no danger")
lg = []
t = tactician(lg)
bound = {"E1.2": (-300, 74)}   # in contact with A1.9 at (-300, 70)
rows = run(t, [0, 3, 6], lambda i: bound if i >= 3 else {})
check("E1 a bound enemy rider (own foot in melee with it) does not form the pack", all(
    (rows[-1][u][0] or "").startswith("Flank") for u in RIDERS), rows[-1])

print("--- F. pack core hook and pure helpers")
check("F1 pack_riders: only fresh pack riders", CJ.pack_riders(t, [{"id": "A1.4"}], 99999) == [] and sorted(
    u["id"] for u in CJ.pack_riders(tp, [{"id": x} for x in RIDERS + ("A1.9",)], 1706)) == sorted(RIDERS)
      if (tp := tactician([])) and (run(tp, [0, 3, 6], lambda i: DANGER if i >= 6 else {}) or True) else False)
st = scene(1706, DANGER)
check("F2 pack_gain: units not in melee that the danger reaches (>0), none without enemies", CJ.pack_gain(
    tp, st, ["E1.2"], {"E1.2": st["by_id"]["E1.2"]}, set(RIDERS)) > 0 and CJ.pack_gain(tp, st, [], {}, set()) == 0.0)

print("--- G. switch off, full step guard")
bad, offers = [], {}
for sw in (True, False):
    CJ.CMD4_JOB_ON = sw
    lg = []
    t = tactician(lg)
    try:
        run(t, range(0, 30, 2), lambda i: DANGER if 10 <= i < 20 else {})
    except Exception as ex:  # noqa: BLE001
        bad.append((sw, repr(ex)))
    bad += [(sw, x) for x in lg if ("CMD4" in x or "ARB5 rider" in x) and "error" in x.lower()]
    offers[sw] = CJ.summary(t).get("offer", 0)
    if not sw:
        check("G2 switch off: no CMD4 job book log, no book state", not [x for x in lg if x.startswith("CMD4: rear") or x.startswith("CMD4: pack")]
              and not offers[sw])
check("G1 full step, 30 s, switch on and off: no exception, no error line, the book offered with the switch on", not bad
      and offers[True] > 0, (bad[:3], offers))
CJ.CMD4_JOB_ON = True
t = tactician([])
run(t, [0, 2])
check("G4 unit: step() without a board goal stands down (siege, CMD1 off)",
      (setattr(t, "board", {}) or True) and not (run(t, [4]) and t.__dict__["_cmd4job"]["rear"]))

PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, CJ.CMD4_JOB_ON = SW0
PRO.resolve = RES0
print("RESULT cmd4_book_1512: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails)), len(done)))
sys.exit(len(fails))
