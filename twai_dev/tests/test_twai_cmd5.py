"""test_twai_cmd5.py - CMD5a (twai_cmdhelp.py): loan book and lender rules, scenes of Plan_CMD5.md section 5.
Real Tactician and unit json, hand-built board and writer stores (SU1, H4, MC1, PR2, CMD4, BF1, PU2). The hooks are
driven through the writers' own functions where they are small (SU1 _pool, H4 _free, CMD4 candidates, MC1
_candidate, PR2 _pick). Line faces +z from the anchor (0, 0).
Start: python twai_dev\tests\test_twai_cmd5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_cavhold as CH
import twai_cavsweep as CSW
import twai_cmdcav as C4
import twai_cmdhelp as H
import twai_command as CMD
import twai_mcavcover as MCC
import twai_noretreat as NR
import twai_relief2 as R2
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = H.CMD5A_ON
H.CMD5A_ON = True
T.H1_ON = False
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 general; A1.2 principes line 1; A1.3 hoplites line 1; A1.4 Equites (shock); A1.5, A1.6 Campanian javelin
# riders; A1.7 principes line 2; A1.8 principes reserve; A1.9 principes reserve. E1.1 Royal cavalry (free rider),
# E1.2 hoplites in contact with A1.2, E1.3 principes.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("AOR_9_Campanian_Cav", "cav"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
         "A1.8": ("Rom_Principes_Early_Allied", "inf"), "A1.9": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Hoplites", "inf"), "E1.3": ("Rom_Principes_Early_Allied", "inf")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "A1.5": 100, "A1.6": 100, "A1.7": 150, "A1.8": 150,
       "A1.9": 150, "E1.1": 75, "E1.2": 120, "E1.3": 150}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
         "A1.6": "hammer_right", "A1.7": "line2", "A1.8": "reserve", "A1.9": "reserve"}
FORM = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "cavalry", "A1.5": "cavalry",
        "A1.6": "cavalry", "A1.7": "line2", "A1.8": "reserve", "A1.9": "reserve"}
BASE = {"A1.1": (0, -150), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.4": (-300, -100), "A1.5": (-250, 150),
        "A1.6": (200, -60), "A1.7": (-40, -60), "A1.8": (0, -110), "A1.9": (60, -110), "E1.2": (-40, 20),
        "E1.3": (40, 22), "E1.1": (-250, 253)}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid in ("A1.5", "A1.6") else None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self):
        self.lv = {}

    def level(self, uid):
        return self.lv.get(uid)


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    t.h1 = H1()
    t.su1 = SU.Support()
    return t


def board(st, owners=None, msgs=None, goal=None):
    owners = owners or {}
    forms = {f: {"members": [], "units": {}} for f in ("line1", "line2", "reserve", "cavalry", "missiles", "general")}
    for u in st["units"]:
        if u["side"] == "A":
            f = FORM[u["id"]]
            forms[f]["members"].append(u["id"])
            forms[f]["units"][u["id"]] = {"sector": "centre", "men": u["men"], "contact": False,
                                          "owner": owners.get(u["id"], "line"), "target": None}
    return {"tick": st["tick"], "formations": forms, "msgs": msgs or {"requests": [], "offers": []},
            "goal": goal or {"army": "attack", "main": "centre", "formations": {"line2": "support", "cavalry": "wait",
                                                                               "reserve": "wait", "line1": "attack"}}}


def tick(t, st, **kw):
    t.tick = st["tick"]
    b = board(st, **kw)
    t.board = b
    H.update(t, st, b)
    return b


def log5(logs):
    return [x for x in logs if x.startswith("CMD5")]


def su_pool(t, st):
    foes, own = t.foes(st), t.own(st)
    touch = {u["id"]: NR.touching(u, foes) for u in own}
    return {v["id"] for v in t.su1._pool(t, st, foes, own, set(), touch, st["tick"])}


def cmd4_cands(t, st, groups):
    return set(C4.candidates(CH.Ctx(t, st), groups, st["tick"]))


# ---- 1. su1 scene: SU1 job A1.6 relieves the wrapped A1.2; CMD4 skips A1.6; ends on E1.2 rout; then free
logs = []
t = tactician(logs)
t.su1.jobs["A1.6"] = {"spot": "A1.2", "foe": "E1.2", "kind": "relief", "t0": 10, "seen": 10, "rear": True}
st = scene(10)
b = tick(t, st, owners={"A1.6": "SU1"})
L = b.get("loans", {}).get("A1.6") or {}
check("1a book: A1.6 on loan SU1 to A1.2 against E1.2, from cavalry, rider cap until 55",
      (L.get("src"), L.get("to"), L.get("threat"), L.get("from"), L.get("since"), L.get("until"))
      == ("SU1", "A1.2", "E1.2", "cavalry", 10, 55), L)
check("1b gate: lent for CMD4, not for its own writer SU1; held_by shows CMD5",
      H.lent(t, "A1.6", "CMD4") and not H.lent(t, "A1.6", "SU1")
      and CMD.held_by(t, "A1.6", {"name": "Relief SU1 A1.6"}) == "CMD5")
G1 = [{"name": "Relief SU1 A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.2"},
      {"name": "Hammer left waits", "units": ["A1.4"], "task": "halt"},
      {"name": "Hammer left waits A1.5", "units": ["A1.5"], "task": "halt"}]
on = cmd4_cands(t, scene(11), G1)
H.CMD5A_ON = False
off = cmd4_cands(t, scene(11), G1)
H.CMD5A_ON = True
check("1c CMD4 candidates: switch on without A1.6, switch off with A1.6", "A1.6" not in on and "A1.6" in off,
      (on, off))
st = scene(14, kw={"E1.2": {"routing": True}})
b = tick(t, st, owners={"A1.6": "SU1"})
check("1d E1.2 routs: the loan ends with the reason, A1.6 rests 10 s",
      "A1.6" not in b["loans"] and any("A1.6" in x and "E1.2 routs" in x and "rests 10 s" in x for x in log5(logs))
      and H.refuse(t, scene(15), scene(15)["by_id"]["A1.6"], "CMD4"), log5(logs))
t.su1.jobs.clear()
tick(t, scene(25))
check("1e after the rest A1.6 is free again", not H.refuse(t, scene(25), scene(25)["by_id"]["A1.6"], "CMD4"))

# ---- 2. GT24b: MC1 cover A1.4 of A1.5 chased by E1.1; CS1E off: CS1 still skips A1.4; SU1 pool lacks A1.4
logs = []
t = tactician(logs)
pos2 = {"A1.4": (-210, 140), "A1.5": (-250, 150), "E1.1": (-250, 253)}
t._mc1 = {"cov": {"A1.5": {"cov": "A1.4", "e": "E1.1", "t0": 5, "seen": 5}}, "pull": set(), "err": False}
st = scene(6, pos2)
tick(t, st, owners={"A1.4": "MC1"})
keep, CSW.CS1E_ON = CSW.CS1E_ON, False
r_cs1 = H.refuse(t, st, st["by_id"]["A1.4"], "CS1")
CSW.CS1E_ON = keep
pool_on = su_pool(t, st)
H.CMD5A_ON = False
pool_off = su_pool(t, st)
H.CMD5A_ON = True
check("2a CS1E off: CS1 is still refused the cover A1.4 (cover MC1 of A1.5)",
      r_cs1 and any("CS1 may not take A1.4 (cover MC1 of A1.5)" in x for x in logs), log5(logs))
check("2b SU1 pool: switch on without A1.4, switch off with A1.4", "A1.4" not in pool_on and "A1.4" in pool_off,
      (pool_on, pool_off))
t._mc1["cov"].clear()
tick(t, scene(12, pos2))
st = scene(12, pos2)
kept = H.refuse(t, st, st["by_id"]["A1.4"], "H4")
tick(t, scene(23, pos2))
st = scene(23, pos2)
check("2c MC1 ended at 12: A1.4 kept as cover (last live 6, E1.1 near A1.5), free at 23 (keep and rest over)",
      kept and any("H4 may not take A1.4 (cover MC1 of A1.5 kept)" in x for x in logs)
      and not H.refuse(t, st, st["by_id"]["A1.4"], "SU1"), log5(logs))

# ---- 3. 20261124 log: A1.5 missile rider, free enemy rider 103 m, no escort: no SU1 or H4 helper
logs = []
t = tactician(logs)
pos3 = {"A1.5": (-250, 150), "E1.1": (-250, 253)}
st = scene(30, pos3)
tick(t, st)
mem = R2._mem(t)
cav = {v["id"] for v in R2._free(t, st, t.foes(st), mem, set(), R2.CAV_FROM, ("missile_cav",) + R2.CAV_ROLES, 30)}
check("3a A1.5 (free rider E1.1 at 103 m, no escort) is neither in the SU1 pool nor free for H4",
      "A1.5" not in su_pool(t, st) and "A1.5" not in cav
      and any("A1.5 (missile rider without cover)" in x for x in logs), log5(logs))
pos3e = dict(pos3, **{"A1.4": (-220, 140)})
tick(t, scene(31, pos3e))
st = scene(36, pos3)
tick(t, st)
check("3b an escort A1.4 within 60 m 5 s ago: A1.5 is no threatened rider", not H.refuse(t, st, st["by_id"]["A1.5"], "SU1"))

# ---- 4. two requests: A1.7 on an SU1 loan to A1.3; H4 for A1.2 gets the next helper and one refusal line
logs = []
t = tactician(logs)
t.su1.jobs["A1.7"] = {"spot": "A1.3", "foe": "E1.3", "kind": "relief", "t0": 40, "seen": 40, "rear": False}
st = scene(40)
tick(t, st)
mem = R2._mem(t)
f1 = {v["id"] for v in R2._free(t, st, t.foes(st), mem, set(), R2.FOOT_FROM, R2.FOOT_ROLES, 40)}
f2 = {v["id"] for v in R2._free(t, st, t.foes(st), mem, set(), R2.FOOT_FROM, R2.FOOT_ROLES, 40)}
check("4 H4 free units lack the lent A1.7 but keep A1.8 and A1.9; one refusal line for two asks",
      "A1.7" not in f1 and {"A1.8", "A1.9"} <= f1 and f1 == f2
      and sum("H4 may not take A1.7" in x for x in logs) == 1, (f1, log5(logs)))

# ---- 5. a WF1 withdraw or a GE3 guard take of a lent unit ends the loan and names the taker
for taker in ("WF1", "GE3"):
    logs = []
    t = tactician(logs)
    t.su1.jobs["A1.7"] = {"spot": "A1.3", "foe": "E1.3", "kind": "relief", "t0": 50, "seen": 50, "rear": False}
    tick(t, scene(50))
    b = tick(t, scene(51), owners={"A1.7": taker})
    check("5 %s takes the lent A1.7: the loan ends and the log names %s" % (taker, taker),
          "A1.7" not in b["loans"] and any("ends: taken by %s" % taker in x for x in logs)
          and not H.lent(t, "A1.7", "CMD4"), log5(logs))

# ---- 6. never lent: line 1 with an enemy in front, a pike, the general, a charging CMD4 member, a BF1 core, PU2
logs = []
t = tactician(logs)
st = scene(60)
b = tick(t, st)
m = t._cmd5
why = {u: H.lendable(t, st, st["by_id"][u], b, m, 60) for u in ("A1.1", "A1.2", "A1.3", "A1.7")}
check("6a lender rules: the general, line 1 A1.2 with E1.2 in front, hoplites A1.3 are no lenders; A1.7 is",
      why["A1.1"] == "the general" and why["A1.2"] == "line 1 with an enemy in front"
      and why["A1.3"] == "pike, phalanx or hoplite" and why["A1.7"] is None, why)
t._cmd4 = {"tick": 60, "state": "charge", "ids": ["A1.5", "A1.4"], "core": "A1.5"}
t._bf1 = {"cases": {"E1.3": {"b": "A1.9", "f": ["A1.8"], "e": "E1.3", "st": "binding"}}, "units": {"A1.8", "A1.9"}}
t._pu2 = {"tick": 60, "job": {"A1.6": "E1.3"}}
r = {u: H.refuse(t, st, st["by_id"][u], "SU1") for u in ("A1.4", "A1.8", "A1.6", "A1.7")}
check("6b refused for SU1: CMD4 charge member A1.4, BF1 flanker A1.8, PU2 chaser A1.6; A1.7 free",
      r == {"A1.4": True, "A1.8": True, "A1.6": True, "A1.7": False}, (r, log5(logs)))
t._cmd4, t._bf1, t._pu2 = {}, {}, {}
b = tick(t, scene(61), goal={"army": "pursue", "main": None, "formations": {}})
st = scene(61)
check("6c goal pursue: no rider loans for SU1, CS1 may still take the rider",
      H.refuse(t, st, st["by_id"]["A1.6"], "SU1") and not H.refuse(t, st, st["by_id"]["A1.6"], "CS1"))

# ---- 7. ends: helper wavers; cap 60 s; request unit routs; rest 10 s; an urgent request inside the rest
logs = []
t = tactician(logs)
t.su1.jobs["A1.7"] = {"spot": "A1.2", "foe": "E1.2", "kind": "relief", "t0": 70, "seen": 70, "rear": False}
tick(t, scene(70))
t.h1.lv["A1.7"] = 4
b = tick(t, scene(71))
check("7a the helper wavers (H1 level 4): the loan ends", "A1.7" not in b["loans"]
      and any("A1.7" in x and "the helper wavers" in x for x in logs), log5(logs))
logs = []
t = tactician(logs)
t.su1.jobs["A1.7"] = {"spot": "A1.2", "foe": "E1.2", "kind": "relief", "t0": 0, "seen": 0, "rear": False}
tick(t, scene(59))
b60 = tick(t, scene(60))
b61 = tick(t, scene(61))
check("7b cap 60 s for foot: protection ends at 60, the SU1 job runs on and is not booked again",
      "A1.7" not in b60["loans"] and "A1.7" not in b61["loans"] and "A1.7" in t.su1.jobs
      and sum("cap 60 s" in x for x in logs) == 1, log5(logs))
logs = []
t = tactician(logs)
t.su1.jobs["A1.7"] = {"spot": "A1.2", "foe": "E1.2", "kind": "relief", "t0": 80, "seen": 80, "rear": False}
tick(t, scene(80))
b = tick(t, scene(81, kw={"A1.2": {"routing": True}}))
st = scene(85)
rest = H.refuse(t, st, st["by_id"]["A1.7"], "H4")
t.su1.tick, t.su1.tleft = 85, {"A1.3": 8.0}
urgent = H.refuse(t, st, st["by_id"]["A1.7"], "H4")
t.su1.tleft = {}
t.su1.jobs.clear()
tick(t, scene(92))
st = scene(92)
check("7c A1.2 routs: loan ends; A1.7 rests (refused), an urgent request (8 s) may take it, after 10 s free",
      "A1.7" not in b["loans"] and any("A1.2 routs" in x for x in logs) and rest and not urgent
      and not H.refuse(t, st, st["by_id"]["A1.7"], "H4"), (rest, urgent, log5(logs)))

# ---- 8. book from stores with formation and CMD2 task; a broken store logs "CMD5 error" once, never raises
logs = []
t = tactician(logs)
t._h4 = {"pair": {}, "jobs": {"A1.2": {"rel": "A1.8", "foe": "E1.2", "t0": 100, "cav": False}}, "rest": {},
         "over": {}, "said": set()}
t._pr2 = {"tick": 100, "job": {"A1.9": {"kind": "side", "t": "E1.3", "side": "left", "w": None, "t0": 100}},
          "said": {}}
b = tick(t, scene(100))
L8, P8 = b["loans"].get("A1.8") or {}, b["loans"].get("A1.9") or {}
check("8a H4 and PR2 stores booked: A1.8 from reserve (task wait) to A1.2, A1.9 PR2 against E1.3",
      (L8.get("src"), L8.get("from"), L8.get("task"), L8.get("to"), L8.get("until"), P8.get("src"), P8.get("threat"))
      == ("H4", "reserve", "wait", "A1.2", 160, "PR2", "E1.3") and L8.get("v") is not None, (L8, P8))
t._h4["jobs"]["A1.3"] = None
ok = True
try:
    tick(t, scene(101))
    tick(t, scene(102))
    H.refuse(t, scene(102), scene(102)["by_id"]["A1.7"], "SU1")
    H.lent(t, "A1.7", "CMD4")
except Exception as e:  # noqa: BLE001
    ok = False
check("8b a broken H4 store: no exception, one 'CMD5 error' line", ok and sum(x.startswith("CMD5 error") for x in logs)
      == 1, [x for x in logs if "error" in x])

# ---- 9. unanswered request: the log names the best offer by c (as CMD5b would assign)
logs = []
t = tactician(logs)
msgs = {"requests": [{"key": "req A1.2", "unit": "A1.2", "enemies": ["E1.2"], "answered": False, "age": 12,
                      "harm_s": 40}],
        "offers": [{"key": "off A1.8", "unit": "A1.8", "eta_s": {"A1.2": 10}, "age": 20},
                   {"key": "off A1.7", "unit": "A1.7", "eta_s": {"A1.2": 15}, "age": 20},
                   {"key": "off A1.9", "unit": "A1.9", "eta_s": {"A1.2": 25}, "age": 20}]}
tick(t, scene(110), msgs=msgs)
tick(t, scene(111), msgs=msgs)
line = [x for x in logs if "unanswered" in x]
check("9 unanswered 12 s: one line names A1.7 (reserve A1.8 pays 15 s, A1.9 eta over 20 s)",
      len(line) == 1 and "best offer A1.7" in line[0], line)

# ---- 10. switch off: refuse and lent False, no board key, no memory, held_by without CMD5
logs = []
t = tactician(logs)
t.su1.jobs["A1.6"] = {"spot": "A1.2", "foe": "E1.2", "kind": "relief", "t0": 120, "seen": 120, "rear": True}
tick(t, scene(120))
H.CMD5A_ON = False
st = scene(121)
b = tick(t, st)
check("10 switch off: refuse and lent False, no board['loans'], no tac._cmd5, held_by None",
      not H.refuse(t, st, st["by_id"]["A1.6"], "CMD4") and not H.lent(t, "A1.6", "CMD4") and "loans" not in b
      and "_cmd5" not in t.__dict__ and CMD.held_by(t, "A1.6", {"name": "x"}) is None)
H.CMD5A_ON = True

# PR2 and MC1 hooks: a lent unit is no PR2 pick and no MC1 cover
logs = []
t = tactician(logs)
t.su1.jobs["A1.4"] = {"spot": "A1.2", "foe": "E1.2", "kind": "relief", "t0": 130, "seen": 130, "rear": True}
st = scene(130)
tick(t, st)
mc = MCC._candidate(t, st, st["by_id"]["A1.4"], {"name": "Hammer left waits", "units": ["A1.4"]}, set(),
                    st["units"], 130)
H.CMD5A_ON = False
mc_off = MCC._candidate(t, st, st["by_id"]["A1.4"], {"name": "Hammer left waits", "units": ["A1.4"]}, set(),
                        st["units"], 130)
H.CMD5A_ON = True
check("11 MC1 _candidate: switch on refuses the SU1 helper A1.4, switch off takes it", not mc and mc_off,
      (mc, mc_off, log5(logs)))

H.CMD5A_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
