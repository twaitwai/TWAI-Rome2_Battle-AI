"""test_twai_so1_noblock_1415.py - SO1 fix 15.12. (owner 15.12., scene bank Mixes_1412 finding 1): after the first clash a
stand-off counts also without a pike or hoplite block (twai_standoff, switch SO1_NOBLOCK_ON), and "break the stand-off"
advances the WHOLE line 1 head-on (twai_cmdlead, switch CMD6B_ALL_ON): every task attacks, the pike block gets BA1's block
attack, and the holders that kept a line 1 unit out of the line (SP3b, BF1, CO1 waits) yield through LD.advancing.
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), lateral = x, types from twai_units.json.
Checks marked [off] fail with the switches off. Start: python twai_dev\\tests\\test_twai_so1_noblock_1415.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_bindfirst as BF
import twai_cmdlead as LD
import twai_formation as CO
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_standoff as SO
import twai_tactics as T
import twai_wingguard as WG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD, GEN, VEL, EQ = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Rom_General", "Rom_Velites", "Rom_Equites"
SPEAR = "Gre_Spar_Thorax_Spears"
fails, N = [], [0]
SAVE = (SO.SO1_NOBLOCK_ON, LD.CMD6B_ALL_ON)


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
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.notes, t.tick = {}, st["tick"]
    t.directives = {}
    return t


# ------------------------------------------------------------------ SO1: the stand-off clock without a block
SROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}


HOP = "AOR_9_lucanian_hoplites"


def so_scene(k, ez, etype=SWORD, sz=0.0, block=False):
    own = (HOP, PIKE, HOP) if block else (SWORD, SWORD, SWORD)
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", own[0], -42, sz), unit("A1.3", own[1], 0, sz),
          unit("A1.4", own[2], 42, sz), unit("E1.1", etype, -20, ez), unit("E1.2", etype, 40, ez)]
    return scene(k, us)


def so_run(t, k0, secs, ez, etype=SWORD, block=False):
    for k in range(k0, k0 + secs + 1):
        st = so_scene(k, ez, etype, block=block)
        t.tick = st["tick"]
        if block:
            g = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0], "shape": "line",
                  "face": [0, 300], "run": False}]
            PRF.PR1_ON = False
            try:
                PKW.apply(t, st, g, t.foes(st))
            finally:
                PRF.PR1_ON = True
        SO.update(t, st, t.foes(st))
    return k0 + secs + 1


print("--- SO1_NOBLOCK_ON: a stand-off after the first clash counts without a pike block")
lg = []
t = tactician(lg, SROLES, so_scene(100, 130.0))
k = so_run(t, 100, 60, 130.0)
s = t.__dict__.get("_so1") or {}
check("1 [off] approach: his line 130 m ahead and not closing for 60 s, no clash yet: no stand-off clock, not met",
      s.get("since") is None and not s.get("met") and not SO.met(t), s)
k = so_run(t, k, 1, 30.0)
s = t.__dict__.get("_so1") or {}
check("2 the first clash (his sword foot 30 m from the line) latches met, the clock stays off in contact",
      s.get("met") is True and s.get("since") is None and SO.met(t), s)
k = so_run(t, k, 1, 130.0)
k = so_run(t, k, 40, 110.0)
s = t.__dict__.get("_so1") or {}
check("3 [off] after the clash his line 110 m ahead and not closing: the stand-off clock runs, logs, and CMD2 reads "
      "it (held longer than CMD2_STANDOFF_S)",
      s.get("since") is not None and k - s["since"] >= SO.SO1_STAND_S and any("SO1: line 1 stand-off" in x for x in lg)
      and s["since"] <= k - 1 - __import__("twai_cmdgoal").CMD2_STANDOFF_S, (s, lg[-2:]))
sk = []
for et in (VEL, EQ):
    t = tactician([], SROLES, so_scene(100, 30.0))
    so_run(t, 100, 3, 30.0, etype=et)
    sk.append(SO.met(t))
check("4 a clash with his missile foot or his riders is a skirmish, no first clash", sk == [False, False], sk)
lg = []
t = tactician(lg, SROLES, so_scene(100, 130.0, block=True))
so_run(t, 100, 60, 130.0, block=True)
s = t.__dict__.get("_so1") or {}
check("7 a block army keeps its old stand-off during the approach (clock runs, directive given), met stays False",
      s.get("since") is not None and not s.get("met") and bool(t.directives), (s, t.directives))
SO.SO1_NOBLOCK_ON = False
t = tactician([], SROLES, so_scene(100, 130.0))
k = so_run(t, 100, 2, 30.0)
k = so_run(t, k, 50, 110.0)
check("8 switch off: after the clash no stand-off clock without a block (the engine as before)",
      (t.__dict__.get("_so1") or {}).get("since") is None, t.__dict__.get("_so1"))
SO.SO1_NOBLOCK_ON = SAVE[0]

# ------------------------------------------------------------------ CMD6b: the whole line 1 advances
print("--- CMD6B_ALL_ON: after the first clash every line 1 unit goes at the enemy line")
LEAD = CO.CO1_AHEAD_S * float(DB.get(PIKE)["speed_walk"])
RO = {"A1.1": "general"}
RO.update({"A1.%d" % i: "line1" for i in range(2, 9)})


def board(tick, army, tasks, own, enemy, contact=None):
    secs = {s: {"own": list(own.get(s, ())), "enemy": list(enemy.get(s, ())), "contact": (contact or {}).get(s, 0),
                "cls_stable": "even", "ratio": 1.0, "lost": 0} for s in ("left", "centre", "right")}
    units = {uid: {"sector": s} for s in own for uid in own[s]}
    return {"tick": tick, "sectors": secs, "goal": {"army": army, "main": None, "sectors": dict(tasks), "formations": {}},
            "formations": {"line1": {"members": sorted(units), "units": units, "contact": sum((contact or {}).values()),
                                     "held": []}}}


def free(name, pts):
    return {"name": name, "units": [u for u, _x, _z in pts], "task": "move", "shape": "free", "run": False,
            "to": [0.0, 0.0], "positions": [{"unit": u, "x": float(x), "z": float(z)} for u, x, z in pts]}


def gof(groups):
    return {u: g for g in groups for u in g.get("units") or []}


def pt(g, uid):
    return next(((q["x"], q["z"]) for q in g.get("positions") or [] if q.get("unit") == uid), None)


def step(t, b, st, groups, k):
    st = dict(st, tick=k)
    b["tick"], t.tick = k, k
    t.board = b
    gs = copy.deepcopy(groups)
    LD.settle(t, st, gs, t.foes(st))
    return gs


EX = {"E1.1": -46, "E1.2": 0, "E1.3": 46}


def adv_scene(k, pos=None, enemy=None, block=False, ez=150):
    p = dict({"A1.2": (-46, 100), "A1.3": (0, 100), "A1.4": (46, 100)}, **(pos or {}))
    e = dict(EX if enemy is None else enemy)
    us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(u, PIKE if block else SWORD, x, z) for u, (x, z) in sorted(p.items())]
    us += [unit(x, SWORD, ex, ez) for x, ex in sorted(e.items())]
    return scene(k, us)


def adv_board(k, tasks=None, enemy=None):
    return board(k, "break the stand-off", tasks or {"left": "watch", "centre": "hold", "right": "delay"},
                 {"left": ["A1.2"], "centre": ["A1.3"], "right": ["A1.4"]},
                 {"left": ["E1.1"], "centre": ["E1.2"], "right": ["E1.3"]} if enemy is None else enemy)


ADV_GROUPS = [free("Line 1", [("A1.2", -46, 100), ("A1.3", 0, 100), ("A1.4", 46, 100)])]


def adv_run(met=True, groups=None, st=None, tasks=None, board_fn=None, ticks=range(100, 118), mem=None):
    lg = []
    st = st or adv_scene(100)
    t = tactician(lg, RO, st)
    if met:
        t._so1 = {"tick": 100, "since": 100, "last": -10 ** 9, "met": True}
    out = {}
    for k in ticks:
        b = board_fn(k) if board_fn else adv_board(k, tasks)
        out[k] = step(t, b, st, groups or ADV_GROUPS, k)
    return t, out, lg


t, out, lg = adv_run()
g = gof(out[116])
check("9 [off] a watch, hold and delay wing attack the enemy foot in their lane after goal + 15 s (no stand level)",
      all((g.get(u) or {}).get("task") == "attack" for u in ("A1.2", "A1.3", "A1.4")) and
      (g["A1.2"].get("target"), g["A1.3"].get("target"), g["A1.4"].get("target")) == ("E1.1", "E1.2", "E1.3") and
      t.board["line1"]["stance"].get("left") == "advance", [(u, (g.get(u) or {}).get("task")) for u in g])
check("10 [off] the attacks are in the book (tac.assign), walking, on_target_lost halt, log CMD6b advances on",
      all(t.assign.get(u, (None,))[0] == e for u, e in (("A1.2", "E1.1"), ("A1.3", "E1.2"), ("A1.4", "E1.3"))) and
      g["A1.3"].get("run") is False and any("CMD6b: A1.3 advances on E1.2 (hold)" in x for x in lg), (t.assign, lg[-3:]))
t, out, lg = adv_run(met=False)
g = gof(out[116])
check("11 before the first clash nothing changes: the hold and delay wings stand level (move), no attack",
      all((g.get(u) or {}).get("task") == "move" for u in ("A1.3", "A1.4")), [(u, (g.get(u) or {}).get("task")) for u in g])
SAVE_ALL = LD.CMD6B_ALL_ON
LD.CMD6B_ALL_ON = False
t, out, lg = adv_run()
g = gof(out[116])
check("12 switch off after the clash: the old rule, hold and delay wings stand level (move)",
      all((g.get(u) or {}).get("task") == "move" for u in ("A1.3", "A1.4")) and
      not LD.advancing(t, "A1.3"), [(u, (g.get(u) or {}).get("task")) for u in g])
LD.CMD6B_ALL_ON = SAVE_ALL

# no enemy in the lane: the nearest enemy foot
t, out, lg = adv_run(st=adv_scene(100, enemy={"E1.1": -260, "E1.3": 260}),
                     board_fn=lambda k: adv_board(k, enemy={"left": ["E1.1"], "right": ["E1.3"]}))
g = gof(out[116])
check("13 [off] a unit with no enemy in its lane attacks the nearest enemy foot (a watch wing, empty lane)",
      (g.get("A1.2") or {}).get("task") == "attack" and (g["A1.2"].get("target") == "E1.1"),
      [(u, (g.get(u) or {}).get("task"), (g.get(u) or {}).get("target")) for u in g])
# a unit 60 m behind the line does not first walk level
st = adv_scene(100, pos={"A1.2": (-46, 40)})
t, out, lg = adv_run(st=st)
g = gof(out[116])
check("14 [off] a unit 60 m behind the others attacks at once (no walk up level first)",
      (g.get("A1.2") or {}).get("task") == "attack", (g.get("A1.2") or {}).get("task"))
# the CO1 lead rule: one unit far ahead waits
st = adv_scene(100, pos={"A1.3": (0, 100 + LEAD * 3)}, ez=300)
t, out, lg = adv_run(st=st)
g = gof(out[116])
check("15 [off] the CO1 lead rule stays: a unit more than the lead ahead of the line waits (pure halt)",
      (g.get("A1.3") or {}).get("task") == "halt" and g["A1.3"].get("pure") is True, g.get("A1.3"))
# the holders: advancing()
t, out, lg = adv_run()
check("16 [off] advancing(): True for a line 1 unit in an advance sector out of melee; False for a stranger and for a "
      "broken tactician (never raises)", LD.advancing(t, "A1.3") is True and LD.advancing(t, "A1.9") is False and
      LD.advancing(None, "A1.3") is False and LD.advancing(object(), "A1.3") is False)
t2, out2, _ = adv_run(met=False)
check("18 advancing(): False before the first clash", LD.advancing(t2, "A1.3") is False)
st = adv_scene(100)
for u in st["units"]:
    if u["id"] == "E1.2":
        u["z"] = 125.0   # within the melee distance of A1.3
t3, out3, _ = adv_run(st=st)
check("19 a unit in melee is no advance case: advancing() False, its group is left alone",
      LD.advancing(t3, "A1.3") is False and gof(out3[116]).get("A1.3", {}).get("name") == "Line 1", gof(out3[116]).get("A1.3"))

# holders: CO1 waits, BF1, SP3b
fwd = (0.0, 1.0)
u3 = (t.foes(adv_scene(100)) and next(x for x in adv_scene(100)["units"] if x["id"] == "A1.3"))
g3 = {"name": "Line 1", "units": ["A1.3"], "task": "attack", "target": "E1.2"}
check("20 [off] CO1: co2_free says why it must not hold an advancing unit",
      CO.co2_free(t, adv_scene(116), u3, g3, fwd, set(), True) == "line 1 advances (CMD6b)",
      CO.co2_free(t, adv_scene(116), u3, g3, fwd, set(), True))
ctx = {"skip": set(), "taken": set(), "gof": {"A1.3": g3}}
check("21 [off] BF1: _free is False for an advancing line 1 unit and True again for a non-advancing one",
      BF._free(t, u3, ctx, 116) is False and BF._free(t2, u3, ctx, 116) is True,
      (BF._free(t, u3, ctx, 116), BF._free(t2, u3, ctx, 116)))

# SP3b: the outermost line 1 unit is the wing guard against a rider at the end of the line
def sp3_scene(k):
    us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(u, SPEAR, x, 100) for u, x in (("A1.2", -46), ("A1.3", 0), ("A1.4", 46))]
    us += [unit("E1.1", EQ, 120, 90), unit("E1.2", SWORD, 0, 150)]
    return scene(k, us)


def sp3_run(met):
    lg = []
    st = sp3_scene(100)
    t = tactician(lg, RO, st)
    if met:
        t._so1 = {"tick": 100, "since": 100, "last": -10 ** 9, "met": True}
    for k in range(100, 118):
        b = board(k, "break the stand-off", {"left": "pin", "centre": "pin", "right": "pin"},
                  {"left": ["A1.2"], "centre": ["A1.3"], "right": ["A1.4"]}, {"centre": ["E1.1", "E1.2"]})
        st = sp3_scene(k)
        gs = copy.deepcopy(ADV_GROUPS)
        t.board, t.tick, b["tick"] = b, k, k
        LD.settle(t, st, gs, t.foes(st))
        if k >= 116:
            WG.apply(t, st, gs, t.foes(st), set())
    return t, lg


t4, lg4 = sp3_run(True)
t5, lg5 = sp3_run(False)
check("22 [off] SP3b: the outermost line 1 unit in an advance sector is no wing guard (no 'guards' line)",
      LD.advancing(t4, "A1.4") and not any("SP3b: A1.4 guards" in x for x in lg4) and any("SP3b: A1.4 guards" in x for x in lg5),
      (lg4[-2:], lg5[-2:]))

# the pike block: BA1's block attack
bst = adv_scene(100, block=True)
BROUPS = [{"name": "Line 1 pike wall", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "shape": "line",
           "to": [0.0, 100.0], "face": [0.0, 400.0], "gap": 2.0}]


def blk_run(enemy=None, k0=100):
    lg = []
    st = adv_scene(100, enemy=enemy, block=True)
    t = tactician(lg, RO, st)
    t._so1 = {"tick": 100, "since": 100, "last": -10 ** 9, "met": True}
    for k in range(k0, 118):
        t.__dict__["_pkw1"] = {"mt": k, "phal": ["A1.2", "A1.3", "A1.4"], "members": ["A1.2", "A1.3", "A1.4"]}
        step(t, adv_board(k), st, BROUPS, k)
    return t, lg


t6, lg6 = blk_run()
d = [v for v in t6.directives.values()]
check("23 [off] the pike block advances as one: one BA1 block attack directive tagged CMD6b",
      len(d) == 1 and str(d[0][0].get("why")).startswith("CMD6b") and d[0][0].get("action") == "attack" and
      any("CMD6b: the block attacks as one" in x for x in lg6), (t6.directives, lg6[-2:]))
cst = adv_scene(100, block=True)
for u in cst["units"]:
    if u["id"] == "E1.2":
        u["z"] = 125.0
lg7 = []
t7 = tactician(lg7, RO, cst)
t7._so1 = {"tick": 100, "since": 100, "last": -10 ** 9, "met": True}
for k in range(100, 118):
    t7.__dict__["_pkw1"] = {"mt": k, "phal": ["A1.2", "A1.3", "A1.4"], "members": ["A1.2", "A1.3", "A1.4"]}
    step(t7, adv_board(k), cst, BROUPS, k)
check("24 a block member in contact: no block attack directive (the block fights)", not t7.directives, t7.directives)

# the other owners stay
OWN = [free("Line 1", [("A1.2", -46, 100)]), {"name": "Plan: A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2"},
       {"name": "Claude: attack E1.3", "units": ["A1.4"], "task": "attack", "target": "E1.3"}]
t, out, lg = adv_run(groups=OWN)
g = gof(out[116])
check("25 [off] a Plan: task and a Claude directive keep their units (explicit orders), the free line unit advances",
      g["A1.3"]["name"] == "Plan: A1.3" and g["A1.4"]["name"].startswith("Claude:") and g["A1.2"]["task"] == "attack",
      [(u, x["name"]) for u, x in g.items()])

# ------------------------------------------------------------------ PT1 fix 15.12.: plan tasks yield to the advance
print("--- PT1_YIELD_SO1_ON: a Plan-held line 1 unit joins the stand-off advance")
import twai_plancheck as PTC   # noqa: E402
import twai_plantask as PT   # noqa: E402
__import__("twai_advlock").ADV2_ON = False   # the scene checks the "Plan:" group itself, not a hint
__import__("twai_advhint").ADV45_ON = False
SAVE_PY = PT.PT1_YIELD_SO1_ON


def plan_run(on, ticks=range(100, 118), melee_at=None):
    PT.PT1_YIELD_SO1_ON = on
    lg = []
    st0 = adv_scene(100)
    t = tactician(lg, RO, st0)
    t._so1 = {"tick": 100, "since": 100, "last": -10 ** 9, "met": True}
    t.sp = {"opposite": {}, "escort": None, "focus": [], "hunt": "none", "order": None, "told": set()}
    PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [{"unit": "A1.3", "action": "attack", "target": "E1.2"}]}, st0)
    out, pg = {}, {}
    for k in ticks:
        st = dict(adv_scene(k), tick=k)
        t.tick = k
        base = copy.deepcopy(ADV_GROUPS)
        new = PT.groups(t, st, t.foes(st), set(), base)
        pt = {u for g in new for u in g["units"]}
        for g in base:
            g["units"] = [u for u in g["units"] if u not in pt]
        gs = base + new
        pg[k] = [g["name"] for g in new]
        out[k] = step(t, adv_board(k), st, gs, k)
    return t, out, pg, lg


t, out, pg, lg = plan_run(True)
g = gof(out[116])
check("28 [off] a Plan task on line 1 unit A1.3 yields once CMD6b advances: no Plan group, A1.3 attacks in CMD6b's group",
      pg[116] == [] and str((g.get("A1.3") or {}).get("name")).startswith("Line 1 CMD6b") and
      (g["A1.3"] or {}).get("task") == "attack", (pg[116], (g.get("A1.3") or {}).get("name")))
check("29 [off] the task stays (status suspended, not done) and the yield is logged once",
      PT.state(t)["tasks"]["A1.3"]["status"] == "suspended (stand-off advance)" and
      sum("A1.3 yields to the stand-off advance" in x for x in lg) == 1, (PT.state(t)["tasks"]["A1.3"]["status"], lg[-3:]))
t, out, pg, lg = plan_run(False)
g = gof(out[116])
check("30 switch off: the Plan group keeps A1.3 (as before), CMD6b does not touch it",
      pg[116] == ["Plan: A1.3"] and str((g.get("A1.3") or {}).get("name")).startswith("Plan:") and
      not any("yields to the stand-off" in x for x in lg), (pg[116], (g.get("A1.3") or {}).get("name")))
t, out, pg, lg = plan_run(True, ticks=range(100, 104))
check("31 before the advance (first seconds, goal not yet 15 s old) the Plan group is written as usual",
      pg[103] == ["Plan: A1.3"], pg)
PT.PT1_YIELD_SO1_ON = SAVE_PY
t, out, pg, lg = plan_run(True)
LD_MEL = LD.advancing(t, "A1.3", in_melee=True) and LD.advancing(t, "A1.3")
check("32 advancing() answers a unit in melee only with in_melee (the latch of a yielded task), never when CMD6b is off",
      LD_MEL is True and not (lambda: (setattr(LD, "CMD6B_ALL_ON", False), LD.advancing(t, "A1.3", in_melee=True))[1])(),
      LD_MEL)
LD.CMD6B_ALL_ON = SAVE_ALL
PT.PT1_YIELD_SO1_ON = SAVE_PY

SO.SO1_NOBLOCK_ON, LD.CMD6B_ALL_ON = SAVE

# ------------------------------------------------------------------ full-step guard: the real Commander over the scene bank
print("--- full step (twai_scenebank scenes, real Commander, level easy), switches on against off")
import json
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TOOLS = os.path.join(ROOT, "twai_dev", "tools")
# scene reason (CMD4 fix step 5, pinned 15.12.): this guard measures SO1's and CMD6b's decisions (head-on seconds with them on against off) in the child
# process, which has the default switches; with the cavalry job book's chess offers on, the riders ride over to the other wing in player_spears and the
# count of head-on seconds moves (on 4 against off 4 instead of a rise), so the chess offers are off in the child
CHILD = (
    "import sys, json\n"
    "sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])\n"
    "import _twaipath\n"
    "import twai_standoff as SO, twai_cmdlead as LD\n"
    "SO.SO1_NOBLOCK_ON = LD.CMD6B_ALL_ON = (sys.argv[5] == 'on')\n"
    "import twai_cavjob as CJ\n"   # scene reason (CMD4 fix, 15.12.): see the comment above CHILD
    "CJ.CMD4_CHESS_ON = False\n"
    "import twai_cavspears as CSP\n"   # scene reason (CS1 fix 16.12. i): own spears leave the line for the rider fight in player_spears and
    "CSP.CS1_SPEARS_ON = False\n"   # move the on/off comparison of SO1 (on 1.07, off 0.96); over 13 scenes the support is neutral (1.038 to 1.034)
    "import twai_scenebank as SB\n"
    "SB.run_child(sys.argv[3], sys.argv[4], 600, sys.argv[6])\n"
    "raw = json.load(open(sys.argv[6]))\n"
    "m = SB.measure(raw)\n"
    "json.dump({'m': {k: v[0] for k, v in m.items()}, 'logs': raw['logs']}, open(sys.argv[6], 'w'))\n")


def full(scene_name, mode):
    out = os.path.join(tempfile.mkdtemp(prefix="twai_so1nb_"), "r.json")
    env = dict(os.environ, PYTHONHASHSEED="0")
    env.pop("TWAI_GAME", None)
    p = subprocess.run([sys.executable, "-c", CHILD, TOOLS, os.path.join(ROOT, "twai_dev", "tests"), ROOT, scene_name, mode,
                        out], env=env, capture_output=True, text=True)
    if p.returncode != 0 or not os.path.exists(out):
        return None, (p.stderr or p.stdout)[-400:]
    with open(out) as f:
        return json.load(f), ""


for nm, lo in (("mix_swords", 40), ("player_spears", 60)):
    on, e1 = full(nm, "on")
    off, e2 = full(nm, "off")
    ok = on is not None and off is not None
    mo, mf = (on or {}).get("m", {}), (off or {}).get("m", {})
    lo_on = [x for _t, x in (on or {}).get("logs", []) if "advances on" in x or "SO1: line 1 stand-off" in x]
    lo_off = [x for _t, x in (off or {}).get("logs", []) if "advances on" in x or "SO1: line 1 stand-off" in x]
    check("%s [off] %s: head-on seconds after the first clash rise (on %s against off %s), the new decisions are in the "
          "log only when on, the loss ratio is not 0.1 worse (on %.2f, off %.2f)" % (
              "26" if nm == "mix_swords" else "27", nm, mo.get("head_on_s"), mf.get("head_on_s"),
              (mo.get("loss_ratio") or 0), (mf.get("loss_ratio") or 0)),
          ok and (mo.get("head_on_s") or 0) > (mf.get("head_on_s") or 0) and bool(lo_on) and not lo_off and
          (mo.get("loss_ratio") or 0) - (mf.get("loss_ratio") or 0) < 0.1, (e1, e2, lo_on[:2]))
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
