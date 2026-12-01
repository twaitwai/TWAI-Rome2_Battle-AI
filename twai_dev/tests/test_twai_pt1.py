import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
"""test_twai_pt1.py - PT1 (with PT2 and PT3): Claude's plan tasks are carried out and protected (twai_plantask.py,
twai_plancheck.py, hooks in twai_tactics, twai_pikes, twai_relief2, twai_support, twai_front2, twai_noretreat,
twai_general2, twai_startplan, twai_forecast). Scenes after session 20261117_235505 battle 3 (pikes E1.2, skirmishers
E1.4 behind them (65 m: the GN1 forecast lets one rider go), hammer A1.5, escort A1.4). Synthetic states, unit types from the real twai_units.json.
Start: python twai_dev/tests/test_twai_pt1.py"""
import copy
import os

import twai_cavhold as CH
import twai_front2 as F2
import twai_noretreat as NR
import twai_pikes as PK
import twai_plancheck as PTC
import twai_ridercast as PF
import twai_plantask as PT
import twai_relief2 as R2
import twai_tactics as T

PT.PT1_ON = True   # the package test pins the switch on
PK.PK1_ON = True
__import__("twai_advlock").ADV2_ON = False   # ADV2 (01.12.): these scenes check the 18.11. locks; hints: test_twai_adv2
__import__("twai_advhint").ADV45_ON = False   # ADV45 (01.12.): these scenes check the "Plan:" groups; hints: test_twai_adv45
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati", "inf"), "A1.4": ("Rom_Hastati", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "A1.6": ("Gre_Colchis_Scout_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Hoplites", "inf"),
         "E1.4": ("Gre_Helot_Javelinmen", "ranged"), "E1.5": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.6": ("Gre_Bronze_Shield_Pike", "inf")}
POS = {"A1.1": (0, -150, 0), "A1.2": (0, 20, 0), "A1.3": (60, 20, 0), "A1.4": (54, -120, 0), "A1.5": (-250, -60, 0),
       "A1.6": (-200, -40, 0), "E1.1": (150, 300, 180), "E1.2": (0, 100, 180), "E1.3": (-120, 100, 180),
       "E1.4": (0, 165, 180), "E1.5": (60, 100, 180), "E1.6": (-60, 100, 180)}
BASE = ["A1.1", "A1.2", "A1.4", "A1.5", "E1.1", "E1.2", "E1.3", "E1.4"]
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left",
         "A1.6": "hammer_right"}
TASK = {"unit": "A1.5", "action": "attack", "target": "E1.4", "then": "E1.2", "then_from": "rear"}


def unit(uid, x, z, b, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": 150, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, ids=BASE, routing=(), **mv):
    us = [unit(u, *mv.get(u.replace(".", "_"), POS[u]), routing=u in routing) for u in ids]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = dict(roles or ROLES)
    t.phase, t.phase_since = "engage", 0
    t.sp = {"opposite": {"A1.2": "E1.2"}, "escort": "A1.4", "focus": [], "hunt": "none", "order": None, "told": set()}
    return t


def tick(t, st, base):
    """One field tick: PT groups, then PK1 on the final groups (the tactician rebuilds the groups every second)."""
    t.tick = st["tick"]
    t.observe(st)
    gs = copy.deepcopy(base)
    new = PT.groups(t, st, t.foes(st), {u for g in gs if g["task"] == "attack" for u in g["units"]}, gs)
    pt = {u for g in new for u in g["units"]}
    gs = [g for g in gs if not set(g["units"]) & pt] + new   # the hammer group skips used units (as in step)
    PK.apply(t, st, gs, t.foes(st))
    return {u: g for g in gs for u in g["units"]}, gs


LINE = [{"name": "Line 1 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.2", "run": True}]
WAIT = [{"name": "Hammer left waits", "units": ["A1.5"], "task": "move", "to": [-250, -60]}]

print("--- 1. intake and locks")
logs = []
t = tactician(logs)
st = scene(10)
w = PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [TASK]}, st)
tk = PT.state(t)["tasks"]
check("take: A1.5 attack E1.4 then E1.2 rear, a group task; log line", tk["A1.5"]["target"] == "E1.4"
      and tk["A1.5"]["then"] == "E1.2" and tk["A1.5"]["then_from"] == "rear" and tk["A1.5"]["group"]
      and "PT1: A1.5 task E1.4 then E1.2 rear (plan 1)" in logs, (tk.get("A1.5"), logs))
far, bound = scene(12), scene(13, A1_3=(40, -60, 0), E1_1=(40, -45, 180), ids=BASE + ["A1.3"])
check("opposite A1.2 and escort A1.4 are lock-only; escort locked while E1.1 is free near the general, free when he "
      "is far (300 m) or bound in melee (owner 18.11.)", not tk["A1.2"]["group"] and tk["A1.4"]["kind"] == "escort"
      and {"A1.2", "A1.4", "A1.5"} <= PT.locked(t, scene(11, E1_1=(40, -60, 180)))
      and "A1.4" not in PT.locked(t, far) and "A1.4" not in PT.locked(t, bound), (PT.locked(t, far), PT.locked(t, bound)))
lg = []
tr = tactician(lg)
wr = PTC.take(tr, {"intent": "x", "tasks": [{"unit": "A1.2", "action": "attack", "target": "E1.2"},
                                             {"unit": "A1.5", "action": "attack", "target": "E1.3"},
                                             {"unit": "A1.6", "action": "attack", "target": "E1.2"}]},
              scene(15, BASE + ["A1.6"]))
tkr = PT.state(tr)["tasks"]
check("sanity: foot into the pike front (loses) and a rider into a spear front (never) refused, lock-only, Claude told "
      "in the next briefing; javelin riders shoot, so A1.6 keeps its task", tkr["A1.2"]["kind"] == "refused"
      and not tkr["A1.5"]["group"] and tkr["A1.6"]["group"] and "task A1.2 on E1.2 refused: loses" in wr
      and any("task A1.5 on E1.3 refused: never" in x for x in PTC.brief_lines(tr, scene(16, BASE + ["A1.6"]))), (tkr, wr))
PTC.take(t, {"intent": "y", "keep_plan": True, "tasks": [{"unit": "A1.2", "action": "hold_off", "target": "E1.2"}]},
         scene(14), keep=True)
check("review (keep_plan) adds A1.2 hold_off E1.2 and keeps the task of A1.5", tk["A1.2"]["kind"] == "hold_off"
      and tk["A1.5"]["target"] == "E1.4" and tk["A1.2"]["group"], tk)
t0 = tactician([])
check("an old answer without tasks works (no task, no warning)",
      PTC.take(t0, {"intent": "x", "keep_plan": False}, st) == [] and all(
          not x["group"] for x in PT.state(t0)["tasks"].values()), PT.state(t0)["tasks"])

print("--- 2. plan groups, PK1 (battle 3, 00:16:01)")
logs = []
t = tactician(logs)
PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [TASK]}, scene(20))
gof, _ = tick(t, scene(21), LINE + WAIT)
g5 = gof["A1.5"]
check("A1.5 attacks E1.4 65 m behind the pikes at once (no pre-contact rule), group Plan: A1.5",
      g5["name"] == "Plan: A1.5" and g5.get("target") == "E1.4" and g5["task"] == "attack", g5)
for k in range(22, 26):
    gof, _ = tick(t, scene(k), LINE + WAIT)
check("PK1 recruits nobody: A1.2 holds 30 m off, no ETA pin; log PK1 wanted A1.5",
      gof["A1.2"]["name"].startswith("PK1 hold") and gof["A1.5"]["name"] == "Plan: A1.5"
      and "PT1: PK1 wanted A1.5, kept on its task" in logs, (gof["A1.2"], [x for x in logs if "PK1" in x]))
PT.PT1_ON = False
tp = tactician([])
for k in range(30, 34):
    gofp, _ = tick(tp, scene(k), LINE + WAIT)
PT.PT1_ON = True
check("PT1 off: PK1 takes the waiting hammer A1.5 as its flanker (old behaviour)",
      ((tp.__dict__.get("_pk1") or {}).get("P") or {}).get("E1.2", {}).get("f") == "A1.5", tp.__dict__.get("_pk1"))
for k in range(26, 29):
    gof, _ = tick(t, scene(k, routing=("E1.4",)), LINE + WAIT)
pk = ((t.__dict__.get("_pk1") or {}).get("P") or {}).get("E1.2") or {}
check("E1.4 routs (E5): A1.5 switches to E1.2, log; PK1 takes it as the planned flanker, no ask",
      PT.current(PT.state(t)["tasks"]["A1.5"]) == "E1.2" and "PT1: A1.5 task E1.4 done, then E1.2" in logs
      and pk.get("f") == "A1.5" and PTC._ok(t, "A1.5", PT.state(t)["tasks"]["A1.5"], gof["A1.5"])[0], (gof["A1.5"], pk))
logs2 = []
t2 = tactician(logs2)
t2.sp["escort"] = None
for k in range(40, 43):
    tick(t2, scene(k), LINE + WAIT)
f0 = ((t2.__dict__.get("_pk1") or {}).get("P") or {}).get("E1.2", {}).get("f")
PTC.take(t2, {"intent": "r", "keep_plan": True, "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.4"}]},
         scene(43), keep=True)
gof2, _ = tick(t2, scene(44), LINE + WAIT)
check("PK1 re-put stops when its flanker A1.5 gets a task in a review", f0 == "A1.5"
      and gof2["A1.5"]["name"] == "Plan: A1.5" and (t2._pk1["P"].get("E1.2") or {}).get("f") != "A1.5", (f0, gof2["A1.5"]))
pikes3 = BASE + ["E1.5", "E1.6"]
logs3 = []
t3 = tactician(logs3)
PTC.take(t3, {"intent": "x", "keep_plan": False, "tasks": [TASK]}, scene(50, pikes3))
gof3, _ = tick(t3, scene(51, pikes3, A1_5=(0, -60, 0)), LINE)
check("E1.4 behind a wall of pike fronts: unreachable at once, then E1.2, Claude asked (owner 18.11.)",
      PT.current(PT.state(t3)["tasks"]["A1.5"]) == "E1.2" and any("PT1: A1.5 task E1.4 unreachable (pike front), then E1.2, Claude asked"
                                                   in x for x in logs3)
      and any(r.startswith("Plan task broken: A1.5") for r in t3.ask_reasons), (gof3["A1.5"], logs3[-3:]))

print("--- 3. who may take a tasked unit")
t = tactician([])
PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [TASK]}, scene(60))
st = scene(61, E1_1=(40, -60, 180))
t.observe(st)
fr = {v["id"] for v in R2._free(t, st, t.foes(st), R2._mem(t), set(), ("line2", "reserve"), R2.FOOT_ROLES, 61)}
check("H4 (relief2 _free) skips the bound escort A1.4; free again when E1.1 is far", "A1.4" not in fr and "A1.4" in {
    v["id"] for v in R2._free(t, scene(62), t.foes(scene(62)), R2._mem(t), set(), ("line2", "reserve"), R2.FOOT_ROLES, 62)},
      fr)
sp1 = "A1.5" not in PT.su1_skip(t, st) and PT.spare_cost(t, st, "A1.5") == PT.PT1_SPARE_COST
PT.state(t)["tasks"]["A1.5"]["started"] = 61
check("SU1: a task not started is a spare (cost +1000, rescue only when nobody else is in time); started: skipped",
      sp1 and "A1.5" in PT.su1_skip(t, st) and PT.spare_cost(t, st, "A1.5") == 0.0)
check("H2 keeps the target of a tasked or paired unit; Plan groups count as Claude's",
      PT.keeps_target(t, "A1.2", "E1.2") and not PT.keeps_target(t, "A1.2", "E1.3")
      and "Plan: A1.5".startswith(F2.CLAUDE))
gs = scene(63, ["A1.1", "A1.5", "E1.3", "E1.1"], A1_1=(-60, 40, 0), E1_3=(-60, 100, 180), E1_1=(-60, 160, 180))
t.observe(gs)
no_esc = PT.gen_ok(t, gs, gs["by_id"]["A1.1"], gs["by_id"]["E1.3"], t.foes(gs))
gs2 = scene(64, ["A1.1", "A1.5", "E1.3"], A1_1=(-60, 40, 0), E1_3=(-60, 100, 180))
t.observe(gs2)
check("SU1 general cover only with the forecast's escape (E1.1 close behind: no; alone: yes)",
      not no_esc and PT.gen_ok(t, gs2, gs2["by_id"]["A1.1"], gs2["by_id"]["E1.3"], t.foes(gs2)))

print("--- 4. NR1, emergencies, end")
t = tactician([])
PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [{"unit": "A1.4", "action": "attack", "target": "E1.3"}]},
         scene(70))
nst = scene(71, A1_4=(0, 94, 0))
t.tick = 71
t.observe(nst)
PT.state(t)["tasks"]["A1.4"]["status"] = "running"


class Ex:
    status, last = {}, {}


o = {"A1.4": ("attack", "E1.3", "melee")}
free1 = NR.gate(t, Ex(), nst, dict(o)).get("A1.4") == o["A1.4"]


class H1:
    @staticmethod
    def level(uid):
        return 4


t.h1 = H1()
held = NR.gate(t, Ex(), nst, dict(o)).get("A1.4")
check("NR1: A1.4 with a task on E1.3 is not held on E1.2; with H1 level 4 (E1) it is held",
      free1 and held and held[1] == "E1.2", (free1, held))
t.h1 = None
fl, res, asks = [], [], 0
_ch1 = CH.CH1_ON
CH.CH1_ON = False   # CH1 22.11.: pinned off, the scene sends the lone A1.5 at the enemy general's riders E1.1 (CH1 refuses it)
PF.PF1_ON = False   # PF1 23.11.: pinned off here, the forecast refuses that task at intake (test_twai_pf1.py)
for k, (task, hurt) in enumerate(((TASK, "men"), (TASK, "h1"), (dict(TASK, target="E1.1", then=None), None))):
    tf = tactician(fl)
    PTC.take(tf, {"intent": "x", "tasks": [task]}, scene(200 + 10 * k))
    sa = scene(201 + 10 * k, A1_5=(150, 230, 0))
    tf.observe(sa)
    PT.groups(tf, sa, tf.foes(sa), set())
    sb = scene(202 + 10 * k, A1_5=(150, 230, 0))
    sb["by_id"]["A1.5"]["men"] = 110 if hurt == "men" else 150
    tf.h1 = H1() if hurt == "h1" else None
    tf.observe(sb)
    PT.groups(tf, sb, tf.foes(sb), set())
    res.append(PT.state(tf)["tasks"]["A1.5"].get("failed") or "")
    asks += sum(r.startswith("Plan task broken: A1.5") for r in tf.ask_reasons)
tf.h1 = None
CH.CH1_ON = _ch1
PF.PF1_ON = True
check("sanity while running: 25 % men lost, H1 level 4, or a rider's forecast lost with escape: task failed, back "
      "to its role, Claude asked", res[0].startswith("lost 27") and res[1] == "about to break"
      and res[2].startswith("forecast lost") and asks == 3
      and any("failed (lost 27 % of its men), back to its role, Claude asked" in x for x in fl), (res, asks))
ok, m = PTC._ok(t, "A1.4", PT.state(t)["tasks"]["A1.4"], {"name": "Guard general A1.4", "task": "attack",
                                                           "target": "E1.1"})
check("E3: the general guard may take a tasked unit (no ask)", ok and m == "guard", (ok, m))
logs = []
t = tactician(logs)
PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [dict(TASK, then=None, seconds=10)]}, scene(80))
PT.groups(t, scene(85), t.foes(scene(85)), set())
PT.groups(t, scene(91), t.foes(scene(91)), set())
check("until expired: the task is released with a log line", PT.state(t)["tasks"]["A1.5"]["status"] == "done"
      and any("ended: its 10 s are over" in x for x in logs), logs)

print("--- 5. PT2: check, ask, answer timing, briefing; PT3: order, schema")
logs = []
t = tactician(logs)
PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [TASK]}, scene(100))
for k in (101, 104, 106, 120):
    st = scene(k)
    gs = PT.groups(t, st, t.foes(st), set())
    gs = [dict(g, name="H2 A1.5", target="E1.3") if g["units"] == ["A1.5"] else g for g in gs]
    PTC.check(t, st, gs)
br = [r for r in t.ask_reasons if r.startswith("Plan task broken: A1.5 (H2")]
check("H2 took A1.5 off its task: logged, Claude asked once after 5 s, not again within 60 s", len(br) == 1
      and "PT1: H2 took A1.5 off its plan task E1.4 (H2 A1.5)" in logs, (t.ask_reasons, logs[-3:]))
t.ask_reasons = []
t.asked(222)
t.ask("Enemy reinforcements: E1.9")
t.ask("Plan task broken: A1.5 (PK1, 00:16:01)")
t.ask("Plan task broken: A1.2 (H2, 00:16:03)")
PTC.answered(t, scene(247))
check("ask gap counts from the answer (asked 222, answer 247): no ask at 248, ask at 255; the reason of A1.5 (it "
      "has a task of the new answer) drops, A1.2's stays", not t.want_claude(248)[0] and t.want_claude(255)[0]
      and not any("A1.5" in r for r in t.ask_reasons) and any("A1.2" in r for r in t.ask_reasons), t.ask_reasons)
bl = PTC.brief_lines(t, scene(130))
check("briefing PLAN TASKS: task, status and holder per unit", bl and bl[0].startswith("PLAN TASKS") and any(
    "A1.5: attack E1.4 then E1.2 rear (plan 1) | running" in x and "held by" in x for x in bl)
      and any("A1.4: escort" in x for x in bl), bl)
cl = []
t = tactician(cl, roles=dict(ROLES, **{"A1.3": "line1"}))
t.sp = None
cst = scene(140, ["A1.1", "A1.2", "A1.3", "A1.4", "A1.5", "E1.1", "E1.2", "E1.3", "E1.4"], A1_2=(-11, -60, 0),
            A1_3=(12, -60, 0), E1_3=(-44, 100, 180), E1_2=(-3, 100, 180))
t.observe(cst)
w = t.set_plan({"intent": "x", "keep_plan": False, "roles": [{"unit": u, "role": r} for u, r in t.roles.items()],
                "opposite": [{"unit": "A1.2", "enemy": "E1.2"}, {"unit": "A1.3", "enemy": "E1.3"}]}, cst)
check("pairs crossing the deployed order: warning A1.3/A1.2, re-paired by deployed order, next briefing warns",
      any("pairs cross your deployed order: A1.3/A1.2" in x for x in w) and t.sp["opposite"] == {
          "A1.2": "E1.3", "A1.3": "E1.2"} and any(x.startswith("WARNING: pairs cross") for x in PTC.brief_lines(t, cst))
      and PTC.start_lines(t, cst)[0].startswith("DEPLOYED ORDER"), (w, t.sp["opposite"]))
s_on = __import__("twai_startplan").schema(t)
PT.PT1_ON = False
s_off = __import__("twai_startplan").schema(t)
t0 = tactician([])
inert = (not PT.locked(t, cst) and not PT.nr_free(t, cst) and PT.groups(t, scene(150), t.foes(scene(150)), set()) == []
         and PTC.brief_lines(t, cst) == [] and not PT.keeps_target(t, "A1.2", "E1.3")
         and PTC.take(t0, {"intent": "x", "tasks": [TASK]}, cst) == [] and PT.gen_ok(t, gs2, None, None, []))
PT.PT1_ON = True
check("schema field tasks (kept with PT1 off, the answer is then ignored); every hook inert with PT1 off",
      "tasks" in s_on["properties"] and "tasks" in s_off["properties"] and inert, (sorted(s_on["properties"]), inert))
t = tactician([])
st = scene(160)
t.set_plan({"intent": "x", "keep_plan": False, "roles": [{"unit": u, "role": r} for u, r in ROLES.items()],
            "tasks": [dict(TASK, action="shoot", unit="A1.6")]}, scene(160, BASE + ["A1.6"]))
plan, _ = t.step(scene(161, BASE + ["A1.6"]), {})
g6 = next((g for g in (plan or {}).get("groups") or [] if "A1.6" in g["units"]), {})
check("Tactician.step: javelin riders A1.6 shoot E1.4 at 70 m in their plan group",
      g6.get("name") == "Plan: A1.6" and g6.get("keep_range_m") == PT.PT1_KEEP_M and g6.get("target") == "E1.4", g6)

print("--- 6. fix 18.11. (owner decisions after session 20261118_080532, field only; sieges unchanged)")
SIEGE = {"kind": "siege", "ai": "defender"}
H = BASE + ["A1.3"]
HOLD = {"unit": "A1.3", "action": "hold_off", "target": "E1.2", "then": "E1.3", "then_from": "flank"}


def hold(battle=None, logs=None, **mv):
    """A1.3 holds E1.2 off (tick 300), then the scene of tick 301.. (moves mv); returns the tactician and the task."""
    th = tactician(logs if logs is not None else [])
    th.battle = battle
    PTC.take(th, {"intent": "x", "keep_plan": False, "tasks": [HOLD]}, scene(299, H))
    PT.groups(th, scene(300, H), th.foes(scene(300, H)), set())
    return th, PT.state(th)["tasks"]["A1.3"]


lh = []
th, tk = hold(logs=lh)
run0 = tk["status"]
st = scene(301, H, routing=("A1.2",))
PT.groups(th, st, th.foes(st), set())
ths, tks = hold(SIEGE)
PT.groups(ths, st, ths.foes(st), set())
check("1. hold_off ends for good when the line1 neighbour A1.2 routs (log); in a siege it holds on (unchanged)",
      run0 == "running" and tk["status"] == "done" and any("hold released, neighbour A1.2 routs" in x for x in lh)
      and tks["status"] == "running", (run0, tk["status"], tks["status"], lh[-2:]))
lp = []
tp_, tkp = hold(logs=lp)
mid = []
for k in range(301, 307):
    sp_ = scene(k, H, A1_2=(0, 77, 0))
    PT.groups(tp_, sp_, tp_.foes(sp_), set())
    mid.append(tkp["part"])
th2, tk2 = hold()
th2.su1 = type("S", (), {"jobs": {"A1.3": {}}})()
PT.groups(th2, scene(301, H), th2.foes(scene(301, H)), set())
check("1. hold_off ends when A1.2 pins E1.2 23 m in front of it for 5 s (then E1.3, flank), or SU1 took the holder",
      mid[:4] == [1, 1, 1, 1] and mid[-1] == 2 and PT.current(tkp) == "E1.3"
      and any("A1.3 hold on E1.2 released (E1.2 pinned by another own unit), then E1.3" in x for x in lp)
      and tk2["status"] == "done", (mid, lp[-2:], tk2["status"]))
lo = []
to_ = tactician(lo)
PTC.take(to_, {"intent": "x", "keep_plan": False}, scene(320))
ro = scene(321, routing=("E1.2",))
lk_r, fr_r = "A1.2" in PT.locked(to_, ro), PT.freed(to_, ro, "A1.2")
bro = PTC.brief_lines(to_, ro)
to2 = tactician([])
PTC.take(to2, {"intent": "x", "keep_plan": False}, scene(320))
ru = scene(322, routing=("A1.2",))
tos = tactician([])
tos.battle = SIEGE
PTC.take(tos, {"intent": "x", "keep_plan": False}, scene(320))
check("2. the opposite lock A1.2/E1.2 ends for good when E1.2 or A1.2 routs (freed(), log, briefing 'released', not "
      "'locked'); in a siege it stays locked", not lk_r and fr_r and PT.state(to_)["tasks"]["A1.2"]["status"] == "done"
      and any("A1.2 opposite lock released: E1.2 routs or is gone" in x for x in lo)
      and any("A1.2: opposite E1.2 | released" in x for x in bro) and not any("A1.2:" in x and "| locked" in x for x in bro)
      and "A1.2" not in PT.locked(to2, ru) and "A1.2" in PT.locked(tos, ro) and not PT.freed(tos, ro, "A1.2"), (bro, lo))
SH = BASE + ["E1.5", "A1.6"]
sh_in = scene(330, BASE + ["E1.5", "E1.6", "A1.6"], A1_6=(0, 45, 0), E1_4=(0, 130, 180))
sh_ring = scene(331, SH, A1_6=(20, 0, 0), E1_4=(0, 140, 180))
ts_ = tactician([])
fb = [PTC.fire_blocked(ts_, s, s["by_id"]["A1.6"], s["by_id"]["E1.4"]) for s in (sh_in, sh_ring)]
ob = [PTC.blocked(ts_, s, s["by_id"]["A1.6"], s["by_id"]["E1.4"]) for s in (sh_in, sh_ring)]
ts_.battle = SIEGE
sb_ = PTC.fire_blocked(ts_, sh_ring, sh_ring["by_id"]["A1.6"], sh_ring["by_id"]["E1.4"])
ts_.battle = None
l3 = []
t3s = tactician(l3)
PTC.take(t3s, {"intent": "x", "keep_plan": False, "tasks": [dict(TASK, unit="A1.6", action="shoot")]}, sh_ring)
g3s = PT.groups(t3s, sh_ring, t3s.foes(sh_ring), set())
l3k = []
t3k = tactician(l3k)
PTC.take(t3k, {"intent": "x", "keep_plan": False, "tasks": [dict(TASK, unit="A1.6", action="shoot")]}, sh_in)
for k, z6 in ((332, 45), (333, 25), (334, 25)):   # in range, then kited out to 105 m (old route check: pike front)
    sk = scene(k, BASE + ["E1.5", "E1.6", "A1.6"], A1_6=(0, z6, 0), E1_4=(0, 130, 180))
    gk = PT.groups(t3k, sk, t3k.foes(sk), set())
check("3. shoot task: javelin riders need a firing point within their json range (90 m), not the target: in range "
      "or a free point on the range circle is reachable (the old check said pike front); once in range the target "
      "stays reachable when the kiting moves the rider out; siege unchanged",
      ob == [True, True] and fb == [False, False] and sb_ and g3s and g3s[0].get("target") == "E1.4"
      and not any("unreachable" in x for x in l3 + l3k) and gk and gk[0].get("target") == "E1.4",
      (ob, fb, sb_, g3s, gk, (l3 + l3k)[-2:]))
res4 = []
CH.CH1_ON = False   # CH1 22.11.: pinned off, a lone rider on E1.1 is refused at take while outnumbered
PF.PF1_ON = False   # PF1 23.11.: pinned off, the intake forecast would refuse it (test_twai_pf1.py)
for battle, mv, lvl in ((None, True, 0), (SIEGE, True, 0), (None, True, 4), (None, False, 0)):
    tf = tactician([])
    tf.battle = battle
    PTC.take(tf, {"intent": "x", "tasks": [dict(TASK, target="E1.1", then=None)]}, scene(340))
    for k in (341, 342):
        sa = scene(k, A1_5=(150, 250, 0))
        sa["by_id"]["A1.5"]["moving"] = mv
        tf.h1 = H1() if lvl and k == 342 else None
        tf.observe(sa)
        PT.groups(tf, sa, tf.foes(sa), set())
    res4.append(PT.state(tf)["tasks"]["A1.5"].get("failed") or "")
    tf.h1 = None
CH.CH1_ON = _ch1
PF.PF1_ON = True
check("4. a rider charging E1.1 from 50 m is committed: no forecast abort; siege or standing still: forecast lost as "
      "before; H1 level 4 still ends it", res4[0] == "" and res4[1].startswith("forecast lost")
      and res4[2] == "about to break" and res4[3].startswith("forecast lost"), res4)
SP_ = __import__("twai_startplan")
FREE1, BOUND1 = (150, 300, 180), (-250, -45, 180)   # E1.1 far and free, E1.1 in melee with A1.5


def escort(battle, seq):
    """Escort group name and the general's spot per tick (E1.1 positions from tick 500 on), one tactician."""
    te, out = tactician([]), []
    te.battle = battle
    for k, e1 in enumerate(seq):
        se = scene(500 + k, E1_1=e1)
        te.observe(se)
        fwd, lat = te.axes()
        gse = SP_.escort_groups(te, se, te.foes(se), te.with_role(se, "line1"), fwd, lat, set())
        out.append((gse[0]["name"] if gse else None, SP_.general_spot(te, se, se["by_id"]["A1.1"], te.foes(se), (1., 2.))))
    return out


seq = [BOUND1] * 6 + [FREE1] * 11
ee, es = escort(None, seq), escort(SIEGE, seq)
names = [n for n, _ in ee]
check("6. the escort A1.4 holds its wing slot while E1.1 is free; after E1.1 is bound in melee with A1.5 for 5 s it is "
      "free (H2b, SU1, line 2; the general's spot unchanged); in a siege it holds the slot as before",
      names[:5] == ["Escort A1.4"] * 5 and ee[5] == (None, (1.0, 2.0)) and all(n == "Escort A1.4" for n, _ in es), ee)
check("6. escort hysteresis: back on its slot only after E1.1 is free again for 10 s (no flip-flop in cavalry cycles)",
      names[6:15] == [None] * 9 and names[15] == "Escort A1.4", names)
print("--- 7. fix 18.11. round 2: pin from PK2, opposite lock timeout, hold ends with its rider")
lq = []
tq, tkq = hold(logs=lq)
for k in range(301, 307):
    sq = scene(k, H, A1_2=(0, 53, 0))   # A1.2 free 22 m beyond contact in front of E1.2: PK2's pinner
    PT.groups(tq, sq, tq.foes(sq), set())
    if k == 303:
        mid_q = (tkq["part"], dict(__import__("twai_pikepin").pinned(sq, tq)))
tw, tkw = hold()
pw = []
for k in range(301, 316):   # the holder A1.3 is itself PK2's pinner; from tick 308 A1.2 fights E1.2 too
    sw = scene(k, H, A1_3=(0, 53, 0), A1_2=(0, 77, 0) if k >= 308 else POS["A1.2"])
    PT.groups(tw, sw, tw.foes(sw), set())
    pw.append(tkw["part"])
check("7.1 pin source is PK2's st pk1_pinned (gap beyond contact) or melee: A1.2 free 47 m in front pins E1.2, A1.3's "
      "hold ends after 5 s; a holder that is the pinner stays until another own unit fights E1.2 for 5 s",
      mid_q == (1, {"E1.2": "A1.2"}) and tkq["part"] == 2 and any("E1.2 pinned by another own unit" in x for x in lq)
      and pw[:12] == [1] * 12 and pw[-1] == 2, (mid_q, tkq["part"], pw))
res7 = []
for battle, touch in ((None, False), (None, True), (SIEGE, False)):
    l7 = []
    t7 = tactician(l7)
    t7.battle = battle
    PTC.take(t7, {"intent": "x", "keep_plan": False}, scene(399))
    lk7 = []
    for k in range(400, 422):
        s7 = scene(k, A1_2=(0, 77, 0) if touch and k == 410 else POS["A1.2"])
        PT.groups(t7, s7, t7.foes(s7), set())
        lk7.append("A1.2" in PT.locked(t7, s7))
    res7.append((lk7[19], lk7[20], any("A1.2 opposite lock released: no contact with E1.2 for 20 s" in x for x in l7)))
check("7.2 P9a: the opposite lock A1.2/E1.2 ends after 20 s in engage without contact (own clock, log); contact at "
      "410 restarts the clock; in a siege it stays", res7 == [(True, False, True), (True, True, False),
                                                       (True, True, False)], res7)
res8 = []
for battle in (None, SIEGE):
    l8 = []
    t8 = tactician(l8)
    t8.battle = battle
    PTC.take(t8, {"intent": "x", "keep_plan": False, "tasks": [TASK, dict(HOLD, then=None, then_from=None)]}, scene(450, H))
    PT.groups(t8, scene(451, H), t8.foes(scene(451, H)), set())
    s8 = scene(452, H)
    s8["by_id"]["A1.5"]["men"] = 110   # A1.5 (attack E1.4 then E1.2) fails: lost 27 %
    PT.groups(t8, s8, t8.foes(s8), set())
    tk8 = PT.state(t8)["tasks"]
    res8.append((tk8["A1.5"]["status"], tk8["A1.3"]["status"], any("the task of A1.5 (then E1.2) ended" in x for x in l8)))
check("7.3 P9b: the hold on E1.2 ends when the rider A1.5 whose then is E1.2 fails; in a siege it holds on",
      res8 == [("done", "done", True), ("done", "running", False)], res8)

print("%d checks, %d failed" % (len(done), len(fails)))
raise SystemExit(len(fails))
