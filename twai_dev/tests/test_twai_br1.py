"""test_twai_br1.py - BR1: spears, hoplites and pikes brace for a charge (halt, Reform the Line once, impact angle at
most 45 deg, normal orders after the impact). twai_bracecharge.py through twai_spearwait (SW1) and the hook in
Tactician.step. Synthetic situations (types from twai_units.json). Start: python test_twai_br1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_bracecharge as BRC
import twai_spearwait as SWT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


check("default: BR1_ON True, BR1B_ON False, BR1_REFORM_ON False, REFORM_MELEE_ON False (BR1 fix 09.12.: owner)",
      BRC.BR1_ON and not BRC.BR1B_ON and not BRC.BR1_REFORM_ON and not T.REFORM_MELEE_ON)
_KEEP_BR = (BRC.BR1_ON, BRC.BR1B_ON, BRC.BR1_REFORM_ON)
BRC.BR1_ON = BRC.BR1B_ON = BRC.BR1_REFORM_ON = True   # the module checks below run with all switches on (the old BR1 incl. its reform line)


# A1.2 plain spears; A1.3 hoplites; A1.4 pikes; A1.6 axes; E1.1 cavalry (speed_run 7.5); E1.2 axes (speed_run 3.2)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
         "A1.4": ("CiG_German_Veteran_Pike_Inf", "inf"), "A1.6": ("Gal_Axewarriors", "inf"),
         "E1.1": ("Gre_Light_Cav", "cav"), "E1.2": ("Gal_Axewarriors", "inf")}
REF = "o=A1.3,ability,steady_retreat"


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": uid[0] == "E",
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(pos, tick):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(kind="field", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line, hold.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.6": "line1"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": "attacker"}   # attacker with power: SW1's foot rule is off
    t.power = lambda u: 1.4 if u["side"] == "A" else 1.0
    return t


def run(t, pos, tick, groups):
    st = scene(pos, tick)
    gs = copy.deepcopy(groups)
    SWT.apply(t, st, gs, t.foes(st))
    return gs, st


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None)


def name(g):
    return (g or {}).get("name")


def line(*uids):
    return [{"name": "Line 1", "units": list(uids), "task": "move", "to": [0.0, 0.0], "shape": "line",
             "face": [0.0, 300.0], "run": False, "engage_within_m": 40}]


def ray(deg, d):
    r = math.radians(deg)
    return (d * math.sin(r), d * math.cos(r))


def near(a, b, tol=1.0):
    return a is not None and abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


BASE = {"A1.1": (0, -300), "A1.3": (0, 0)}
L3 = line("A1.3")
HALT3 = "SW1 A1.3 takes the charge"

print("--- 1. hoplites against charging cavalry: halt, Reform the Line once at middle distance")
logs = []
t = tactician(logs=logs)
run(t, dict(BASE, **{"E1.1": (0, 100)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 90)}), 101, L3)
check("rider 90 m (outside the 88 m radius): the line goes on, no reform", name(holder(gs, "A1.3")) == "Line 1"
      and not BRC.lines(t), name(holder(gs, "A1.3")))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 80)}), 102, L3)
h = holder(gs, "A1.3")
check("rider charging at 80 m (10 m/s): halt 'SW1 A1.3 takes the charge', no turn (face straight ahead)",
      name(h) == HALT3 and h["task"] == "halt" and near(h.get("face"), (0, 200))
      and any(x.startswith("BR1: A1.3 braces for the charge of E1.1 (cavalry, 80 m, turn 0 deg)") for x in logs),
      (h, logs[-3:]))
check("time to contact 5.5 s: Reform the Line once (o=A1.3,ability,steady_retreat), shared reform_t set",
      BRC.lines(t) == [REF] and t.reform_t.get("A1.3") == 102, t.reform_t)
check("executor gate: only the charger E1.1 for the hoplite", st.get("sw1_wait", {}).get("A1.3") == {"E1.1"},
      st.get("sw1_wait"))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 70)}), 103, L3)
check("next tick still charging: halt kept, no second reform", name(holder(gs, "A1.3")) == HALT3
      and not BRC.lines(t), name(holder(gs, "A1.3")))
gs, st = run(t, dict(BASE, **{"E1.1": (12, 18)}), 104, L3)
h = holder(gs, "A1.3")
check("impact (rider in contact 30 deg off): halt stays, no turn in melee (face unchanged)",
      name(h) == HALT3 and near(h.get("face"), (0, 200)), h)
gs, st = run(t, dict(BASE, **{"E1.1": (12, 18)}), 109, L3)
gs2, _ = run(t, dict(BASE, **{"E1.1": (12, 18)}), 110, L3)
check("5 s after the impact: back to the normal orders (Line 1, also the tick after), log, no strike group",
      name(holder(gs, "A1.3")) == "Line 1" and "BR1: A1.3 back to its orders after the impact of E1.1" in logs
      and not any(name(g).startswith("SW1 A1.3 strikes") for g in gs) and name(holder(gs2, "A1.3")) == "Line 1",
      (name(holder(gs, "A1.3")), name(holder(gs2, "A1.3"))))

print("--- 2. close charge, cooldown, siege")
t = tactician()
run(t, dict(BASE, **{"E1.1": (0, 46)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 34)}), 101, L3)
gs2, _ = run(t, dict(BASE, **{"E1.1": (0, 29)}), 102, L3)
check("rider at 34 m, 12 m/s (under 1 s to contact, owner 01.12.): halt only, no reform, none later in the same charge",
      name(holder(gs, "A1.3")) == HALT3 and not BRC.lines(t) and name(holder(gs2, "A1.3")) == HALT3)
t = tactician()
t.reform_t["A1.3"] = 95
run(t, dict(BASE, **{"E1.1": (0, 90)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 80)}), 101, L3)
check("Reform the Line used 6 s ago (30 s gap): halt, no reform", name(holder(gs, "A1.3")) == HALT3
      and not BRC.lines(t))
t = tactician(kind="siege")
run(t, dict(BASE, **{"E1.1": (0, 90)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 80)}), 101, L3)
check("siege: no halt, no reform, no st['sw1_wait']", name(holder(gs, "A1.3")) == "Line 1" and not BRC.lines(t)
      and "sw1_wait" not in st, (name(holder(gs, "A1.3")), st.get("sw1_wait")))

print("--- 3. foot: charge yes, walker, passer-by and rear no")
t = tactician()
run(t, dict(BASE, **{"E1.2": (0, 44)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.2": (0, 40)}), 101, L3)
check("foot running at the hoplites (4 m/s, 40 m): halt and Reform the Line (3.8 s)",
      name(holder(gs, "A1.3")) == HALT3 and BRC.lines(t) == [REF], name(holder(gs, "A1.3")))
t = tactician()
run(t, dict(BASE, **{"E1.2": (0, 39.2)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.2": (0, 38)}), 101, L3)
check("foot walking at 1.2 m/s: the line advance goes on, no gate", name(holder(gs, "A1.3")) == "Line 1"
      and not st.get("sw1_wait", {}).get("A1.3"), (name(holder(gs, "A1.3")), st.get("sw1_wait")))
t = tactician()
run(t, dict(BASE, **{"E1.2": (-4, 35)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.2": (0, 35)}), 101, L3)
check("foot running across the front (not at the unit): no halt", name(holder(gs, "A1.3")) == "Line 1")
t = tactician()
run(t, dict(BASE, **{"E1.2": (0, -44)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.2": (0, -40)}), 101, L3)
check("foot charging from the rear (outside the front arc): no halt", name(holder(gs, "A1.3")) == "Line 1")
t = tactician()
P = dict(BASE, **{"A1.6": (6, 64)})
run(t, dict(P, **{"E1.1": (0, 70)}), 100, line("A1.3", "A1.6"))
gs, st = run(t, dict(P, **{"E1.1": (0, 60)}), 101, line("A1.3", "A1.6"))
check("rider pinned in melee with our axes: no halt", name(holder(gs, "A1.3")) == "Line 1")
t = tactician()
ATT = [{"name": "Pair A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "run": True,
        "on_target_lost": "nearest"}]
run(t, dict(BASE, **{"E1.2": (0, 60)}), 100, ATT)
gs, st = run(t, dict(BASE, **{"E1.2": (0, 60)}), 101, ATT)
check("hoplite attack on a standing foot enemy: unchanged, no gate", name(holder(gs, "A1.3")) == "Pair A1.3"
      and not st.get("sw1_wait", {}).get("A1.3"), (name(holder(gs, "A1.3")), st.get("sw1_wait")))

print("--- 4. impact angle (BR1_IMPACT_MAX_DEG 45), pikes, plain spears, standing groups")
t = tactician()
run(t, dict(BASE, **{"E1.1": ray(30, 82)}), 100, L3)
gs1, st = run(t, dict(BASE, **{"E1.1": ray(30, 70)}), 101, L3)
t = tactician()
run(t, dict(BASE, **{"E1.1": ray(80, 82)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": ray(80, 70)}), 101, L3)
check("charge 30 deg off: no turn; 80 deg off: turned 35 deg, the impact angle becomes 45 deg",
      near(holder(gs1, "A1.3").get("face"), (0, 200)) and near(holder(gs, "A1.3").get("face"), ray(35, 200)),
      (holder(gs1, "A1.3"), holder(gs, "A1.3")))
t = tactician()
P = dict(BASE, **{"E1.2": (5, 15)})
run(t, dict(P, **{"E1.1": ray(80, 82)}), 100, L3)
gs, st = run(t, dict(P, **{"E1.1": ray(80, 70)}), 101, L3)
check("hoplite already in melee, rider charging 80 deg off: no turn, its group stays",
      name(holder(gs, "A1.3")) == "Line 1", holder(gs, "A1.3"))
t = tactician()
PK = {"A1.1": (0, -300), "A1.4": (0, 0)}
run(t, dict(PK, **{"E1.1": (0, 90)}), 100, line("A1.4"))
gs, st = run(t, dict(PK, **{"E1.1": (0, 80)}), 101, line("A1.4"))
check("pikes against a charging rider: halt 'SW1 A1.4 takes the charge'",
      name(holder(gs, "A1.4")) == "SW1 A1.4 takes the charge", name(holder(gs, "A1.4")))
t = tactician()
WALL = [{"name": "PKW1 wall", "units": ["A1.3"], "task": "halt", "face": [0.0, 300.0]}]
run(t, dict(BASE, **{"E1.1": (0, 90)}), 100, WALL)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 80)}), 101, WALL)
check("already standing in a halt group, no turn needed: its group stays, Reform the Line still sent",
      name(holder(gs, "A1.3")) == "PKW1 wall" and BRC.lines(t) == [REF], name(holder(gs, "A1.3")))
SP = {"A1.1": (0, -300), "A1.2": (0, 0)}
t = tactician()
run(t, dict(SP, **{"E1.1": (0, 90)}), 100, line("A1.2"))
gs, st = run(t, dict(SP, **{"E1.1": (0, 80)}), 101, line("A1.2"))
check("plain spear (SW1 cavalry brace, full facing): one Reform the Line too (owner: all spears)",
      name(holder(gs, "A1.2")) == "SW1 A1.2 takes the charge" and holder(gs, "A1.2").get("face") == [0.0, 80.0]
      and BRC.lines(t) == ["o=A1.2,ability,steady_retreat"], holder(gs, "A1.2"))
for on in (True, False):
    BRC.BR1_ON = on
    t = tactician()
    run(t, dict(SP, **{"E1.2": (0, 44)}), 100, line("A1.2"))
    gs, st = run(t, dict(SP, **{"E1.2": (0, 40)}), 101, line("A1.2"))
    if on:
        g_on, w_on = name(holder(gs, "A1.2")), st.get("sw1_wait", {}).get("A1.2")
    else:
        g_off = name(holder(gs, "A1.2"))
BRC.BR1_ON = True
check("plain spear as attacker, foot charging: BR1 halt and gate (off: SW1 lets the line go on)",
      g_on == "SW1 A1.2 takes the charge" and w_on == {"E1.2"} and g_off == "Line 1", (g_on, w_on, g_off))

print("--- 5. switch off, hook in Tactician.step")
BRC.BR1_ON = False
t = tactician()
run(t, dict(BASE, **{"E1.1": (0, 90)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 80)}), 101, L3)
BRC.BR1_ON = True
check("BR1 off: hoplites keep the old orders (Line 1), no gate, no line", name(holder(gs, "A1.3")) == "Line 1"
      and not st.get("sw1_wait", {}).get("A1.3") and not BRC.lines(t))


def full(on):
    BRC.BR1_ON = on
    t = tactician()
    t.gabil.avail, t.gabil.known = {}, True
    out, lines = [], []
    try:
        for i, z in enumerate((95, 85, 75, 65, 55, 45, 35, 22, 20, 20, 20, 20, 20, 20)):
            st = scene({"A1.1": (0, -300), "A1.3": (0, 0), "A1.6": (-60, 0), "E1.1": (0, z),
                        "E1.2": (-60, 160)}, 100 + i)
            plan, abil = t.step(st, {})
            out.append([x["name"] for x in (plan or {}).get("groups", [])])
            lines += [(100 + i, x) for x in abil or []]
    except Exception as ex:  # noqa
        out.append(["%s: %s" % (type(ex).__name__, ex)])
    BRC.BR1_ON = True
    return out, lines


(on, l_on), (off, l_off) = full(True), full(False)
check("Tactician.step: a charging rider gives 'SW1 A1.3 takes the charge' and one Reform the Line (off: neither)",
      any(HALT3 in g for g in on) and [x for _, x in l_on].count(REF) == 1 and not any(HALT3 in g for g in off)
      and REF not in [x for _, x in l_off], (on, l_on, off, l_off))
PH_ON = [tk for tk, x in l_on if x.endswith("dylans_test_2")]   # GOLIVE1: ABL1 on, PHX1 switches it one tick later
check("Tactician.step: the phalanx stays on through the brace and the impact (one phalanx line at the start, t=100 or "
      "t=101 with ABL1 on (GOLIVE1), none after)", len(PH_ON) <= 1 and all(tk <= 101 for tk in PH_ON), l_on)

print("--- 6. BR1 fix 09.12. (owner): halt and turn only, no Reform the Line, none in melee")
BRC.BR1_REFORM_ON = False
t = tactician()
logs6 = []
t.log = logs6.append
run(t, dict(BASE, **{"E1.1": (0, 90)}), 100, L3)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 80)}), 101, L3)
check("BR1 on, BR1_REFORM_ON False: hoplites halt for the charge, no steady_retreat line, reform_t untouched",
      name(holder(gs, "A1.3")) == HALT3 and not BRC.lines(t) and "A1.3" not in t.reform_t, (name(holder(gs, "A1.3")), t.reform_t))
BRC.BR1_REFORM_ON = True
t = tactician()
run(t, dict(BASE, **{"E1.1": (0, 90)}), 100, L3)
run(t, dict(BASE, **{"E1.1": (0, 80)}), 101, L3)
check("BR1_REFORM_ON True: the old reform line is back", BRC.lines(t) == [REF], BRC.lines(t))
BRC.BR1_REFORM_ON = False


def melee_lines(flag):
    keep = T.REFORM_MELEE_ON
    T.REFORM_MELEE_ON = flag
    try:
        t = tactician()
        real = t.db.get
        t.db.get = lambda ty: dict(real(ty) or {}, active_abilities=["steady_retreat"])
        st = scene({"A1.1": (0, -300), "A1.6": (0, 0), "E1.2": (0, 5)}, 500)
        return t.abilities(st, [{"name": "Line 1", "units": ["A1.6"], "task": "line"}], t.foes(st))
    finally:
        T.REFORM_MELEE_ON = keep


check("REFORM_MELEE_ON False: a unit in melee gets no steady_retreat", "o=A1.6,ability,steady_retreat" not in melee_lines(False),
      melee_lines(False))
check("REFORM_MELEE_ON True: the old every-30-s melee reform is back", "o=A1.6,ability,steady_retreat" in melee_lines(True),
      melee_lines(True))

BRC.BR1_ON, BRC.BR1B_ON, BRC.BR1_REFORM_ON = _KEEP_BR
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
