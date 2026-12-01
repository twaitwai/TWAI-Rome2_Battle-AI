"""test_twai_sw1.py - SW1: plain spears take the charge standing and strike back 5 s after the impact (cavalry always,
foot only as the weaker battle defender). twai_spearwait.py, hooks in Tactician.step, twai_patharound.may_engage and
twai_exec.Executor.attack_order. Synthetic situations (types from twai_units.json). Start: python test_twai_sw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as ACL
import twai_exec as X
import twai_linekeep as LK
import twai_patharound as PA
import twai_spearwait as SWT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.2, A1.5 plain spears (principes, hastati: json spear_inf); A1.3 hoplites; A1.4 pikes; A1.6 axes (no spear)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
         "A1.4": ("CiG_German_Veteran_Pike_Inf", "inf"), "A1.5": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.6": ("Gal_Axewarriors", "inf"),
         "E1.1": ("Gre_Light_Cav", "cav"), "E1.2": ("Gal_Axewarriors", "inf"), "E1.3": ("Gre_Light_Cav", "cav")}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(pos, tick):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="defender", kind="field", posture="defend", ratio=0.9, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line, hold.", "posture": posture}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": ai}
    t._ratio = ratio
    return t


def run(t, pos, tick, groups):
    """One SW1 pass on a copy of groups (the tactician rebuilds them every tick). Returns (groups, st)."""
    st = scene(pos, tick)
    n_a = max(1, sum(1 for u in st["units"] if u["side"] == "A"))
    n_e = max(1, sum(1 for u in st["units"] if u["side"] == "E"))
    t.power = lambda u: t._ratio / n_a if u["side"] == "A" else 1.0 / n_e   # power ratio = t._ratio
    gs = copy.deepcopy(groups)
    SWT.apply(t, st, gs, t.foes(st))
    return gs, st


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None)


def name(g):
    return (g or {}).get("name")


def line(*uids):
    return {"name": "Line 1", "units": list(uids), "task": "move", "to": [0.0, 0.0], "shape": "line",
            "face": [0.0, 300.0], "run": False, "engage_within_m": 40}


def att(uid, tgt, nm=None):
    return {"name": nm or "Spear %s against cavalry" % uid, "units": [uid], "task": "attack", "target": tgt,
            "run": True, "on_target_lost": "nearest"}


BASE = {"A1.1": (0, -300), "A1.6": (-50, 0), "A1.2": (0, 0), "A1.5": (50, 0)}
LINE = [line("A1.6", "A1.2", "A1.5")]

print("--- 1. cavalry: no charge, the spear stands and faces it")
logs = []
t = tactician(ai="attacker", posture="attack", ratio=1.4, logs=logs)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 85)}), 99, LINE)
check("cavalry standing at 85 m: the line march goes on (marching with the line is not a charge)",
      name(holder(gs, "A1.2")) == "Line 1" and "E1.1" in st.get("sw1_wait", {}).get("A1.2", ()), gs)
old = LK.slots(LINE[0], scene(dict(BASE, **{"E1.1": (0, 70)}), 100))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 70)}), 100, LINE)
h = holder(gs, "A1.2")
check("cavalry closing at 70 m: halt 'SW1 A1.2 takes the charge' facing it, log line",
      name(h) == "SW1 A1.2 takes the charge" and h["task"] == "halt" and h.get("face") == [0.0, 70.0]
      and "SW1: A1.2 takes the charge of E1.1 standing (cavalry, 70 m)" in logs, (h, logs))
rest = holder(gs, "A1.6")
check("the rest of the line keeps its old slot (free shape, no closing up), the second spear A1.5 stands too",
      name(rest) == "Line 1" and rest.get("shape") == "free" and rest["units"] == ["A1.6"]
      and all(abs(p["x"] - old[p["unit"]][0]) < 0.01 and abs(p["z"] - old[p["unit"]][1]) < 0.01
              for p in rest["positions"]) and len(rest["positions"]) == 1
      and name(holder(gs, "A1.5")) == "SW1 A1.5 takes the charge", (rest, old))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 40)}), 100, [att("A1.2", "E1.1"), line("A1.6", "A1.5")])
check("old block 'Spear A1.2 against cavalry' (40 m): no attack before the impact, halt instead",
      name(holder(gs, "A1.2")) == "SW1 A1.2 takes the charge" and not any(
          g["task"] == "attack" and "A1.2" in g["units"] for g in gs), gs)

print("--- 2. impact, strike back after 5 s, the rider rides off")
for k in range(101, 105):
    gs, st = run(t, dict(BASE, **{"E1.1": (0, 18)}), k, [att("A1.2", "E1.1"), line("A1.6", "A1.5")])
check("impact at t=101: hit line, still standing", "SW1: A1.2 hit by E1.1: strikes back in 5 s" in logs
      and name(holder(gs, "A1.2")) == "SW1 A1.2 takes the charge", logs[-3:])
gs, st = run(t, dict(BASE, **{"E1.1": (0, 18)}), 105, [att("A1.2", "E1.1"), line("A1.6", "A1.5")])
check("4 s after the impact: no strike yet", name(holder(gs, "A1.2")) == "SW1 A1.2 takes the charge"
      and not any("strikes back at" in s for s in logs), logs[-2:])
gs, st = run(t, dict(BASE, **{"E1.1": (0, 18)}), 106, [line("A1.6", "A1.2", "A1.5")])
h = holder(gs, "A1.2")
check("5 s after the impact: attack 'SW1 A1.2 strikes back E1.1' (halt when lost), log, E1.1 allowed",
      name(h) == "SW1 A1.2 strikes back E1.1" and h["task"] == "attack" and h["target"] == "E1.1"
      and h["on_target_lost"] == "halt" and "SW1: A1.2 strikes back at E1.1" in logs
      and "E1.1" not in st.get("sw1_wait", {}).get("A1.2", ()), (h, st.get("sw1_wait")))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 60)}), 107, [att("A1.2", "E1.1"), line("A1.6", "A1.5")])
check("the rider rides off: the spear stays (no chase), log line", name(holder(gs, "A1.2")) ==
      "SW1 A1.2 takes the charge" and "SW1: E1.1 rode off: A1.2 stays" in logs
      and "E1.1" in st.get("sw1_wait", {}).get("A1.2", ()), (holder(gs, "A1.2"), logs[-2:]))
gs, st = run(t, dict(BASE, **{"E1.1": (0, 400)}), 120, LINE)
check("rider far and the stay over: the normal group again", name(holder(gs, "A1.2")) == "Line 1"
      and "A1.2" not in getattr(t, "_sw1", {}).get("rec", {}), holder(gs, "A1.2"))

print("--- 3. foot: only as the weaker battle defender")
FOOT = dict(BASE, **{"E1.2": (0, 35)})
PAIR = [att("A1.2", "E1.2", "Pair A1.2"), line("A1.6", "A1.5")]
logs = []
t = tactician(logs=logs)
gs, st = run(t, FOOT, 200, PAIR)
check("defender, ratio 0.9, defend: the pair on foot becomes the halt, foot rule logged",
      name(holder(gs, "A1.2")) == "SW1 A1.2 takes the charge" and "E1.2" in st.get("sw1_wait", {}).get("A1.2", ())
      and "SW1: A1.2 takes the charge of E1.2 standing (foot, 35 m)" in logs
      and any(s.startswith("SW1: battle defender without power advantage (power ratio 0.90)") for s in logs), logs)
outs = []
for kw in ({"ai": "attacker"}, {"ratio": 1.2}, {"posture": "attack"}):
    t = tactician(**kw)
    gs, st = run(t, FOOT, 200, PAIR)
    outs.append(name(holder(gs, "A1.2")) == "Pair A1.2" and "E1.2" not in st.get("sw1_wait", {}).get("A1.2", ()))
check("battle attacker, power advantage 1.2 or posture attack: the pair on foot stays (old behaviour)", all(outs), outs)

print("--- 4. not touched: hoplites, pikes, general guards, Claude on foot, melee, siege")
t = tactician(ai="attacker", posture="attack", ratio=1.4)
P4 = {"A1.1": (0, -300), "A1.3": (-60, 0), "A1.4": (60, 0), "E1.1": (-60, 40), "E1.3": (60, 40)}
G4 = [att("A1.3", "E1.1"), att("A1.4", "E1.3")]
gs, st = run(t, P4, 100, G4)
check("hoplites and pikes keep 'Spear .. against cavalry', no executor gate", gs == G4
      and not set(st.get("sw1_wait", {})) & {"A1.3", "A1.4"}, (gs, st.get("sw1_wait")))
G5 = [att("A1.2", "E1.1", "Guard general GE3 A1.2"), line("A1.6", "A1.5")]
gs, st = run(t, dict(BASE, **{"E1.1": (0, 40)}), 100, G5)
check("GE3 guard of the general on cavalry: untouched, no gate", gs == G5 and "A1.2" not in st.get("sw1_wait", {}), gs)
t = tactician(ai="attacker", posture="attack", ratio=1.4)
ACL.write(t, "A1.2", "GE1", "test emergency", 100)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 40)}), 100, [att("A1.2", "E1.1", "Pair A1.2"), line("A1.6", "A1.5")])
check("live ARB1c emergency claim (GE1): untouched", name(holder(gs, "A1.2")) == "Pair A1.2"
      and "A1.2" not in st.get("sw1_wait", {}), holder(gs, "A1.2"))
t = tactician()
P6 = dict(BASE, **{"E1.2": (0, 35), "E1.1": (200, 60)})
G6 = [att("A1.2", "E1.2", "Claude: A1.2"), line("A1.6", "A1.5")]
gs, st = run(t, P6, 100, G6)
check("Claude task on foot (weaker defender): untouched, the executor still gates the cavalry only",
      gs == G6 and st.get("sw1_wait", {}).get("A1.2") == {"E1.1"}, (gs, st.get("sw1_wait")))
gs, st = run(t, P6, 101, [att("A1.2", "E1.1", "Plan: A1.2"), line("A1.6", "A1.5")])
check("plan task on cavalry: gated (halt)", name(holder(gs, "A1.2")) == "SW1 A1.2 takes the charge", gs)
t = tactician(ai="attacker", posture="attack", ratio=1.4)
G8 = [att("A1.2", "E1.2", "Pair A1.2"), line("A1.6", "A1.5")]
gs, st = run(t, dict(BASE, **{"E1.1": (0, 15), "E1.2": (30, 60)}), 100, G8)
check("spear in melee with cavalry without a wait: never pulled out, the contact enemy allowed",
      gs == G8 and "E1.1" not in st.get("sw1_wait", {}).get("A1.2", ()), (gs, st.get("sw1_wait")))
G9 = [att("A1.2", "E1.1", "H2 A1.2"), line("A1.6", "A1.5")]
gs, st = run(t, dict(BASE, **{"E1.1": (-50, 20)}), 100, G9)
check("H2 side attack on a rider pinned in melee with A1.6: stays (no charge to take, no chase), no gate on it",
      gs == G9 and "E1.1" not in st.get("sw1_wait", {}).get("A1.2", ()), (gs, st.get("sw1_wait")))
t = tactician(kind="siege", ai="attacker", posture="attack")
gs, st = run(t, dict(BASE, **{"E1.1": (0, 40)}), 100, [att("A1.2", "E1.1"), line("A1.6", "A1.5")])
check("siege battle: groups unchanged, no st['sw1_wait']", name(holder(gs, "A1.2")) == "Spear A1.2 against cavalry"
      and "sw1_wait" not in st, gs)
SWT.SW1_ON = False
t = tactician(ai="attacker", posture="attack", ratio=1.4)
gs, st = run(t, dict(BASE, **{"E1.1": (0, 40)}), 100, [att("A1.2", "E1.1"), line("A1.6", "A1.5")])
SWT.SW1_ON = True
check("switch off: the old groups, no st['sw1_wait']", name(holder(gs, "A1.2")) == "Spear A1.2 against cavalry"
      and "sw1_wait" not in st, gs)

print("--- 5. executor gates (engage_within reflex, nearest retarget)")


def ex_order(groups, pos, wait):
    st = scene(pos, 10)   # no PA1 field flag: the SW1 gates work with PA1 off too
    if wait is not None:
        st["sw1_wait"] = wait
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": groups}, st)
    return ex.step(st)["A1.2"]


PX = {"A1.2": (0, 0), "E1.1": (0, 30), "E1.2": (20, 55)}
hold = [{"name": "others", "units": ["A1.2"], "task": "halt", "engage_within_m": 40}]
o_on = ex_order(hold, PX, {"A1.2": {"E1.1"}})
o_off = ex_order(hold, PX, None)
check("engage_within reflex: no charge on the waited for rider (old: attack E1.1)", o_on[0] == "halt"
      and o_off[:2] == ("attack", "E1.1") and not PA.may_engage({"id": "A1.2", "kind": "inf", "x": 0, "z": 0},
                                                                  {"id": "E1.1", "x": 0, "z": 30},
                                                                  {"sw1_wait": {"A1.2": {"E1.1"}}}), (o_on, o_off))
lost = [{"name": "Pair A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.9", "on_target_lost": "nearest",
         "run": True}]
o_on = ex_order(lost, PX, {"A1.2": {"E1.1"}})
o_off = ex_order(lost, PX, None)
check("nearest retarget skips the waited for rider (E1.2 foot instead of E1.1)", o_on[:2] == ("attack", "E1.2")
      and o_off[:2] == ("attack", "E1.1"), (o_on, o_off))

print("--- 6. hook in Tactician.step")


def full(on):
    SWT.SW1_ON = on
    t = tactician(ai="attacker", posture="attack", ratio=1.4)
    t.power = lambda u: 1.4 if u["side"] == "A" else 1.0
    t.gabil.avail, t.gabil.known = {}, True
    st = scene({"A1.1": (0, -300), "A1.2": (0, 0), "A1.6": (-60, 0), "E1.1": (0, 40), "E1.2": (-60, 120)}, 100)
    try:
        plan, _ = t.step(st, {})
        out = [x["name"] for x in (plan or {}).get("groups", [])]
    except Exception as ex:  # noqa
        out = ["%s: %s" % (type(ex).__name__, ex)]
    SWT.SW1_ON = True
    return out


on, off = full(True), full(False)
check("Tactician.step: the old spear charge on cavalry becomes 'SW1 A1.2 takes the charge' (off: the old group)",
      "SW1 A1.2 takes the charge" in on and "Spear A1.2 against cavalry" not in on
      and "Spear A1.2 against cavalry" in off and not any(n.startswith("SW1") for n in off), (on, off))

print("%d checks, %d failed" % (24, len(fails)) if fails else "24 checks, 0 failed")
raise SystemExit(len(fails))
