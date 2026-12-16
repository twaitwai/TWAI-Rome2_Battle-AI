"""test_twai_cs1b.py - CS1b: sweep fixes inside twai_cavsweep.py (switch CS1B_ON). Frame of test_twai_cs1.py.
Game test 20261122_231325: battle 2 mode B sent hunters while GN2 kept the general home (GL543-546), A1.4 (23 men,
"loses") was sent 540 m; battle 1 hunt / ahead flips (GL99-121), ahead point jumps (GL183-197), a rider CH1 broke off
re-sent 3 s later (GL610), the sweep ended while E1.1 was only bound (GL1002-1104).
Synthetic states: line at z 0, fwd +z, lat +x, the general's place (0, -70).
Start: python twai_dev/tests/test_twai_cs1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CS1 bar 2.0 / 2.5; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_strength").STR1_MODEL_ON = False   # STR1b pin 09.12.: red since the fitted model (70cb6b7): CS1 sweep wait scene measured on cost
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12.: the same scene on cost
import copy
import os

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_spearring as SR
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


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"), "A1.7": ("Rom_Equites", "cav"),
         "E1.1": ("Rom_General", "cav"), "E1.3": ("Gre_Hoplites", "inf"), "E1.5": ("Rom_Equites", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "E1.3": 150, "E1.7": 150}
# GP2: the riders alone would reach mode A (stats a third, flank 1.2); the CS1 scene men (test_twai_cs1) keep mode B
if __import__("twai_gangpower").GP2_ON:
    MEN["A1.1"], MEN["E1.1"] = 75, 74


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men if men is not None else MEN.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left", "A1.7": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.4", -120.0, 20.0), mv("Hammer left waits A1.6", "A1.6", -150.0, 20.0),
          mv("Cover MC1 back A1.5", "A1.5", 120.0, 20.0), mv("General", "A1.1", 0.0, -70.0),
          mv("Hammer right waits A1.7", "A1.7", 180.0, 20.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]


def run(t, st, groups=None):
    ids = {u["id"] for u in st["units"]}
    gs = copy.deepcopy([g for g in (GROUPS if groups is None else groups) if set(g["units"]) & ids])
    CS.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def name(gs, uid):
    return holder(gs, uid).get("name")


def tgt(gs, uid):
    return holder(gs, uid).get("target")


def cs(logs):
    return [x for x in logs if x.startswith("CS1")]


def plain(pos):
    return [g for g in GROUPS if set(g["units"]) & set(pos)]


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
B3 = dict(LINE, **{"A1.4": (-120, 20), "A1.6": (-150, 20), "A1.5": (120, 20), "E1.1": (100, 300)})
AM = {"A1.5": {"ammo": 100.0}}
MB = dict(LINE, **{"A1.4": (-120, 20), "A1.5": (120, 20), "E1.1": (90, -40)})
MB2 = dict(MB, **{"E1.1": (100, 300)})
OLD = (CS.CS1_ON, CS.CS1B_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON)
CS.CS1_ON = CS.CS1B_ON = CH.CH1_ON = CH.CH1B_ON = SR.SR1_ON = True
CS.CS1_PACK_ON = CS.CS1_PAIR_ON = False   # scene reason (CS1 fix 15.12. e, pack): these scenes assert the single hunts of 3 or 4 shock riders at once (the matchup, hunt time and target keeping of CS1b); the pack gathers first and pairs the targets (test_twai_cs1_pack_1512)
CS.CS1_SPREAD_ON = False   # scene reason (CS1 fix 15.12. wide approach): these scenes assert the single "CS1 hunt" groups of riders 60 to 300 m from his riders; the wide approach (test_twai_cs1_wide_1512) would give "CS1 wide" moves there

print("--- 1. (a) mode B only while the general really rides (battle 2)")
la = []
ta = tactician(la)
gs = run(ta, scene(100, MB2, **AM))
check("battle 2: mode B, GN2 keeps the general home: no CS1 group at all", gs == plain(MB2)
      and ta._cs1["mode"] == "B", [g["name"] for g in gs])
run(ta, scene(101, MB2, **AM))
check("logged once: 'CS1b: mode B without the general riding (GN2): no CS1 groups'",
      la.count("CS1b: mode B without the general riding (GN2): no CS1 groups") == 1, cs(la))
gs = run(tactician([]), scene(100, MB, **AM))
check("the general rides (target near his place): he and the riders hunt",
      tgt(gs, "A1.1") == "E1.1" and tgt(gs, "A1.4") == "E1.1", [g["name"] for g in gs])
claude = {"name": "Claude: A1.1", "units": ["A1.1"], "task": "move", "to": [0.0, -90.0]}
gs = run(tactician([]), scene(100, MB, **AM), [claude] + [g for g in GROUPS if g["units"] != ["A1.1"]])
check("the general under a Claude directive does not ride: no CS1 groups",
      not any(str(g.get("name")).startswith("CS1") for g in gs), [g["name"] for g in gs])

print("--- 2. (b) no single hunt on a losing matchup")
PB = dict(LINE, **{"A1.4": (-120, 20), "A1.6": (150, 20), "A1.7": (180, 20), "A1.5": (120, 20),
                   "E1.1": (-100, 300), "E1.5": (150, 300)})
KB = dict(AM, **{"A1.4": {"men": 15}, "E1.5": {"men": 20}})
lb = []
tb = tactician(lb)
gs = run(tb, scene(100, PB, **KB))
check("A1.4 (15 men) loses against E1.1 alone: no hunt; A1.6 still hunts E1.5",
      tb._cs1["mode"] == "A" and name(gs, "A1.4") == "Hammer left waits" and tgt(gs, "A1.6") == "E1.5"
      and ("CS1b: A1.4 does not hunt E1.1 (matchup loses; alone)" in lb or __import__("twai_wingpic").on()), (name(gs, "A1.4"), cs(lb)))   # REPLY1 fix 15.12.: with the wing picture the weak wing is "cover" and A1.4 is skipped before the matchup (same result)
gs = run(tactician([]), scene(100, dict(PB, **{"A1.7": (-150, 20)}), **KB))
check("A1.4 with A1.7 on E1.1 (together 1.5 x E1.1 or more): both hunt",
      tgt(gs, "A1.4") == "E1.1" and tgt(gs, "A1.7") == "E1.1", (name(gs, "A1.4"), name(gs, "A1.7")))

print("--- 3. (c) spear cover hysteresis, a hunt lasts 10 s")
lc = []
tc = tactician(lc)
res = []
for k, z in ((100, 385), (101, 375), (102, 390), (103, 405)):
    gs = run(tc, scene(k, dict(B3, **{"E1.3": (100, z)}), **AM))
    res.append(tgt(gs, "A1.4"))
check("spears 85 m: hunt; 75 m: covered; 90 m: still covered (leaves at 100 m); 105 m: hunt",
      res == ["E1.1", None, None, "E1.1"], res)
lk = []
tk = tactician(lk)
KP = dict(B3, **{"E1.5": (-120, 260)})
KM = dict(AM, **{"E1.5": {"men": 20}})
run(tk, scene(100, KP, **KM))
g105 = run(tk, scene(105, dict(KP, **{"E1.1": (-120, 80)}), **KM))
g111 = run(tk, scene(111, dict(KP, **{"E1.1": (-120, 80)}), **KM))
check("a hunt keeps its target 10 s (E1.5), then the 180 m nearer E1.1",
      tgt(g105, "A1.4") == "E1.5" and tgt(g111, "A1.4") == "E1.1", (tgt(g105, "A1.4"), tgt(g111, "A1.4")))

print("--- 4. (d) the ride-ahead point stays put")
CPP1_WAS, CS.CPP.CPP1_ON = CS.CPP.CPP1_ON, False   # CPP1 (05.12.) ends the ride ahead 15 s after the last sighting;
# (d) checks the point keep with E1.1 hidden up to 19 s, so CPP1 is pinned off here (test_twai_cpp1.py C4)
ld = []
td = tactician(ld)
HID = dict(AM, **{"E1.1": {"visible": False}})
run(td, scene(100, B3, **AM))
p1 = holder(run(td, scene(101, B3, **HID)), "A1.5").get("to")
p2 = holder(run(td, scene(102, dict(B3, **{"A1.3": (75, 0)}), **HID)), "A1.5").get("to")
p3 = holder(run(td, scene(116, dict(B3, **{"A1.3": (75, 0)}), **HID)), "A1.5").get("to")
check("own wing 15 m wider: the point stays; after 15 s it moves to the new wing end",
      p1 is not None and p2 == p1 and p3 is not None and abs(p3[0] - p1[0] - 15) < 1e-6, (p1, p2, p3))
p4 = holder(run(td, scene(117, dict(B3, **{"A1.3": (115, 0)}), **HID)), "A1.5").get("to")
check("own wing 40 m wider: the point moves at once", p4 is not None and abs(p4[0] - p3[0] - 40) < 1e-6, (p3, p4))
q1 = holder(run(td, scene(118, dict(B3, **{"A1.3": (115, 0)}), **HID)), "A1.5").get("to")
foot = (q1[0] + 50, q1[1] + 60)
q2 = holder(run(td, scene(119, dict(B3, **{"A1.3": (115, 0), "E1.7": foot}), **HID)), "A1.5").get("to")
check("enemy foot within 100 m of the kept point: a new point at once, 100 m off the foot",
      q2 != q1 and ((q2[0] - foot[0]) ** 2 + (q2[1] - foot[1]) ** 2) ** 0.5 >= SR.SR1_AHEAD_FOOT_M - 1e-6, (q1, q2))
CS.CPP.CPP1_ON = CPP1_WAS

print("--- 5. (e) no hunt for a rider CH1 broke off within 20 s")
le = []
te = tactician(le)
te._ch1 = {"u": {"A1.4": {"st": "brk", "t0": 99}}, "tick": 99}
g100 = run(te, scene(100, B3, **AM))
te._ch1["u"]["A1.4"].pop("st")
g120 = run(te, scene(120, B3, **AM))
g121 = run(te, scene(121, B3, **AM))
check("CH1 break off at 100: A1.4 keeps its group at 100 and 120, hunts at 121 (A1.6 hunts all along)",
      name(g100, "A1.4") == "Hammer left waits" and name(g120, "A1.4") == "Hammer left waits"
      and tgt(g121, "A1.4") == "E1.1" and tgt(g100, "A1.6") == "E1.1"
      and "CS1b: A1.4 skipped (CH1 broke it off within 20 s)" in le, cs(le))

print("--- 6. (f) only a dead or routed enemy rider ends the sweep at once")
CS.CS1C_ON = False   # CS1c (b) keeps bound riders as targets (test_twai_bk1.py); this check is CS1b alone
lf = []
tf = tactician(lf)
run(tf, scene(100, B3, **AM))
BOUND = dict(B3, **{"E1.1": (-60, 20)})
run(tf, scene(101, BOUND, **AM))
on115 = tf._cs1["mode"]
run(tf, scene(116, BOUND, **AM))
check("E1.1 bound with own foot: the sweep waits 15 s, then ends",
      on115 == "A" and tf._cs1["mode"] is None and any(x.startswith("CS1b: no free enemy rider (E1.1 bound or hidden)")
                                                      for x in lf)
      and "CS1: sweep off (no enemy riders left)" in lf, cs(lf))
CS.CS1C_ON = True
lg = []
tg = tactician(lg)
run(tg, scene(100, B3, **AM))
gone = {k: v for k, v in B3.items() if k != "E1.1"}
run(tg, scene(101, gone, **AM))
check("E1.1 gone from the state (hidden): the sweep waits", tg._cs1["mode"] == "A", cs(lg))
for kw in ({"routing": True}, {"men": 0}):
    lr = []
    tr = tactician(lr)
    run(tr, scene(100, B3, **AM))
    gs = run(tr, scene(101, B3, **dict(AM, **{"E1.1": kw})))
    check("E1.1 %s: sweep off at once, groups unchanged" % ("routed" if "routing" in kw else "dead"),
          tr._cs1["mode"] is None and "CS1: sweep off (no enemy riders left)" in lr and gs == plain(B3), cs(lr))

print("--- 6b. CS1d: no take from an SU1 relief (emergency outranks the sweep)")
SU = [g for g in GROUPS if g["units"] != ["A1.4"]] + [mv("Relief SU1 A1.4", "A1.4", -100.0, 30.0)]
gs = run(tactician([]), scene(100, B3, **AM), SU)
check("CS1d on: A1.4 keeps its SU1 relief, A1.6 still hunts",
      name(gs, "A1.4") == "Relief SU1 A1.4" and str(name(gs, "A1.6")).startswith("CS1 "), (name(gs, "A1.4"), name(gs, "A1.6")))
CS.CS1D_ON = False
gs = run(tactician([]), scene(100, B3, **AM), SU)
CS.CS1D_ON = True
check("CS1d off: CS1 takes A1.4 from the SU1 relief (CS1c as before)", str(name(gs, "A1.4")).startswith("CS1 "), name(gs, "A1.4"))
H4 = [g for g in GROUPS if g["units"] != ["A1.4"]] + [mv("Relief A1.4", "A1.4", -100.0, 30.0)]
gs = run(tactician([]), scene(100, B3, **AM), H4)
check("CS1d on: an equal safety group (H4 'Relief') is still taken", str(name(gs, "A1.4")).startswith("CS1 "), name(gs, "A1.4"))
_old_mod = CS._mod
CS._mod = lambda n: (_ for _ in ()).throw(RuntimeError("x")) if n == "twai_arbiter" else _old_mod(n)
bad_ok = CS._outranked({"name": "Relief SU1 A1.4"}) is False
CS._mod = _old_mod
check("CS1d: _outranked is True for SU1 relief, False for Hammer, False on an error",
      CS._outranked({"name": "Relief SU1 A1.4"}) and not CS._outranked({"name": "Hammer A1.4"}) and bad_ok)

print("--- 7. switch off, never raises, full step")
CS.CS1B_ON = SR.SR1_ON = False
lo = []
gs = run(tactician(lo), scene(100, MB2, **AM))
CS.CS1B_ON = SR.SR1_ON = True
check("CS1b and SR1 off: the old CS1 (mode B, riders hunt while GN2 keeps the general home)",
      tgt(gs, "A1.4") == "E1.1" and name(gs, "A1.1") == "General" and not any("CS1b" in x for x in lo), cs(lo))
lx = []
tx = tactician(lx)
bad = scene(100, B3, **AM)
bad["units"].append(unit("E1.5", 0, 0))
del bad["units"][-1]["x"]
try:
    run(tx, bad)
    ok = True
except Exception as ex:  # noqa
    ok = ex
check("never raises on a broken unit (logs CS1 error)", ok is True and any("CS1 error" in x for x in lx), (ok, lx[-2:]))
ls = []
ts = tactician(ls)
for k in (700, 701, 702):
    ts.step(scene(k, MB2, **AM))
last = getattr(ts, "last_groups", None) or []
check("full Tactician.step in the battle 2 scene: no CS1 / SR1 error, no CS1 group",
      not any("CS1 error" in x or "SR1 error" in x for x in ls)
      and not any(str(g.get("name")).startswith("CS1") for g in last), [x for x in ls if "CS1" in x][-3:])

CS.CS1_ON, CS.CS1B_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON = OLD
CS.CS1_SPREAD_ON = True
print("CS1b: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
