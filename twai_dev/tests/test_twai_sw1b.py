"""test_twai_sw1b.py - SW1b: a waiting plain spear (SW1) keeps a helper attack (H2b flank, RL2 relieve) on a foot enemy
that hits an own unit within 60 m in its flank or rear, while every free enemy cavalry is farther than 50 m and none
charges. twai_spearwait._release. Synthetic situations (types from twai_units.json). Start: python test_twai_sw1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_spearwait as SWT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = 0


def check(name, ok, info=""):
    global N
    N += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.2 plain spear (principes: json spear_inf); A1.4 pikes (the victim); A1.6 axes
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("CiG_German_Veteran_Pike_Inf", "inf"), "A1.6": ("Gal_Axewarriors", "inf"),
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


def tactician(ai="attacker", posture="attack", ratio=1.4, logs=None, lost=True):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line, hold.", "posture": posture}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.4": "line1", "A1.6": "line1"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": ai}
    t._ratio = ratio
    if lost:   # A1.4 lost 10 men in the last 10 s at every tick of the test
        t.hist = {"A1.4": [(k, 300 - k) for k in range(60, 130)]}
    return t


def run(t, pos, tick, groups):
    st = scene(pos, tick)
    n_a = max(1, sum(1 for u in st["units"] if u["side"] == "A"))
    n_e = max(1, sum(1 for u in st["units"] if u["side"] == "E"))
    t.power = lambda u: t._ratio / n_a if u["side"] == "A" else 1.0 / n_e
    gs = copy.deepcopy(groups)
    SWT.apply(t, st, gs, t.foes(st))
    return gs, st


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None)


def name(g):
    return (g or {}).get("name")


def att(uid, tgt, nm):
    return {"name": nm, "units": [uid], "task": "attack", "target": tgt, "run": True, "on_target_lost": "nearest"}


def two(t, pos99, pos100, groups):
    """Tick 99 (positions for the closing speed), then tick 100. Returns the tick 100 result."""
    run(t, pos99, 99, groups)
    return run(t, pos100, 100, groups)


FLANK = [att("A1.2", "E1.2", "H2b flank A1.2"), {"name": "Line 1", "units": ["A1.4"], "task": "halt"}]
BASE = {"A1.1": (0, -300), "A1.4": (0, 0), "A1.2": (40, 0), "E1.2": (0, -10)}   # E1.2 in the rear of the pikes A1.4
CAV74, CAV70 = dict(BASE, **{"E1.1": (40, 74)}), dict(BASE, **{"E1.1": (40, 70)})   # closing 4 m/s at 70 m: no charge
FLANK_N = "H2b flank A1.2"
SW_N = "SW1 A1.2 takes the charge"

print("--- 1. the finding: spear parked for riders at 70 m while the pikes beside it are hit in the rear")
SWT.SW1B_ON = False
logs = []
t = tactician(logs=logs)
gs, st = two(t, CAV74, CAV70, FLANK)
check("switch off: old SW1 halts the helper (riders closing at 70 m)", name(holder(gs, "A1.2")) == SW_N, gs)
check("switch off: no SW1b log line, no SW1b memory", not any(x.startswith("SW1b") for x in logs)
      and "rel" not in t._sw1, logs)
SWT.SW1B_ON = True
logs = []
t = tactician(logs=logs)
gs, st = two(t, CAV74, CAV70, FLANK)
h = holder(gs, "A1.2")
check("switch on: the H2b flank attack on E1.2 stays", name(h) == FLANK_N and h.get("target") == "E1.2", gs)
check("log 'SW1b: A1.2 released to help A1.4 (enemy riders 70 m)' (only when SW1 would halt: not at tick 99)",
      [x for x in logs if x.startswith("SW1b")] == ["SW1b: A1.2 released to help A1.4 (enemy riders 70 m)"], logs)
w = st.get("sw1_wait", {}).get("A1.2", set())
check("executor: E1.2 allowed, the rider E1.1 still gated", "E1.2" not in w and "E1.1" in w, w)
check("no wait record left for A1.2", "A1.2" not in t._sw1["rec"], t._sw1["rec"])
gs, st = run(t, dict(BASE, **{"E1.1": (40, 66)}), 101, FLANK)
check("next tick: still released, the log line only once",
      name(holder(gs, "A1.2")) == FLANK_N and sum(1 for x in logs if x.startswith("SW1b")) == 1, logs)

print("--- 2. no release")
t = tactician()
gs, st = two(t, dict(BASE, **{"E1.1": (40, 49)}), dict(BASE, **{"E1.1": (40, 45)}), FLANK)
check("riders at 45 m: SW1 halt", name(holder(gs, "A1.2")) == SW_N, gs)
t = tactician()
gs, st = two(t, dict(BASE, **{"E1.1": (40, 80)}), CAV70, FLANK)
check("riders charging (10 m/s at 70 m, at the spear in 7 s): SW1 halt", name(holder(gs, "A1.2")) == SW_N, gs)
t = tactician(lost=False)
gs, st = two(t, CAV74, CAV70, FLANK)
check("the pikes lose no men: SW1 halt", name(holder(gs, "A1.2")) == SW_N, gs)
t = tactician()
gs, st = two(t, dict(CAV74, **{"E1.2": (0, 10)}), dict(CAV70, **{"E1.2": (0, 10)}), FLANK)
check("E1.2 hits the pikes in the front only: SW1 halt", name(holder(gs, "A1.2")) == SW_N, gs)
far = {"A1.2": (80, 0)}
t = tactician()
gs, st = two(t, dict(CAV74, **far, **{"E1.1": (80, 74)}), dict(CAV70, **far, **{"E1.1": (80, 70)}), FLANK)
check("the pikes 80 m away: SW1 halt", name(holder(gs, "A1.2")) == SW_N, gs)
CAVT = [att("A1.2", "E1.3", FLANK_N), FLANK[1]]
p3 = {"E1.3": (0, -12)}
t = tactician()
gs, st = two(t, dict(CAV74, **p3), dict(CAV70, **p3), CAVT)
SWT.SW1B_ON = False
t2 = tactician()
gs2, _ = two(t2, dict(CAV74, **p3), dict(CAV70, **p3), CAVT)
SWT.SW1B_ON = True
check("helper attack on a rider in the rear of the pikes: no release (never chase riders), as the old SW1",
      gs == gs2 and name(holder(gs, "A1.2")) != FLANK_N, (gs, gs2))

print("--- 3. pinned riders, RL2 pick, foot rule")
pin = {"A1.6": (60, 0), "E1.3": (60, 20)}
t = tactician(logs=logs)
del logs[:]
gs, st = two(t, dict(CAV74, **pin), dict(CAV70, **pin), FLANK)
check("a rider at 28 m pinned in melee with A1.6 does not block the release",
      name(holder(gs, "A1.2")) == FLANK_N and "SW1b: A1.2 released to help A1.4 (enemy riders 70 m)" in logs, (gs, logs))
RL = [att("A1.2", "E1.2", "H2b relieve A1.2"), FLANK[1]]
t = tactician()
gs, st = two(t, CAV74, CAV70, RL)
check("RL2 pick 'H2b relieve A1.2' stays", name(holder(gs, "A1.2")) == "H2b relieve A1.2", gs)
logs = []
t = tactician(ai="defender", posture="defend", ratio=0.9, logs=logs)
gs, st = two(t, BASE, BASE, FLANK)
check("weaker defender (foot gated), no riders: E1.2 is pinned, SW1 holds nothing, so no SW1b line, E1.2 allowed",
      name(holder(gs, "A1.2")) == FLANK_N and not any(x.startswith("SW1b") for x in logs)
      and "E1.2" not in st.get("sw1_wait", {}).get("A1.2", ()), (gs, logs, st.get("sw1_wait")))
SWT.SW1B_ON = False
t = tactician(ai="defender", posture="defend", ratio=0.9)
gs, st = two(t, BASE, BASE, FLANK)
SWT.SW1B_ON = True
check("same with the switch off: no halt either (E1.2 is pinned by the pikes, SW1_PINNED_OK)",
      name(holder(gs, "A1.2")) == FLANK_N, gs)

print("--- 4. take back")
t = tactician()
gs, st = two(t, CAV74, CAV70, FLANK)
gs, st = run(t, dict(BASE, **{"E1.1": (40, 45)}), 101, FLANK)
check("released, then riders at 45 m before the contact: SW1 takes it back (halt)", name(holder(gs, "A1.2")) == SW_N,
      gs)
t = tactician()
gs, st = two(t, CAV74, CAV70, FLANK)
melee = dict(BASE, **{"A1.2": (15, -10), "E1.1": (15, 30)})
gs, st = run(t, melee, 101, FLANK)
check("released, in melee with E1.2, riders at 40 m: never pulled out (attack stays, E1.2 allowed)",
      name(holder(gs, "A1.2")) == FLANK_N and "E1.2" not in st.get("sw1_wait", {}).get("A1.2", ()),
      (gs, st.get("sw1_wait")))

print("--- 5. chain H2b flank fill (twai_front2.apply) then SW1 (the order in Tactician.step)")


def chain(on):
    import twai_front2 as F2
    SWT.SW1B_ON = on
    logs = []
    t = tactician(logs=logs, lost=False)
    t.roles = {"A1.4": "line1", "A1.2": "line2"}
    t.plan["min_reserve"] = 0
    t.front_ref, t.notes, t.h1 = (0.0, 0.0), {}, None
    t.power = lambda u: 1.4 if u["side"] == "A" else 1.0
    mid = out = None
    for k, z in ((99, 44), (100, 40)):   # riders 74 m, then 70 m from the spear at (30, -30): closing 4 m/s
        st = scene({"A1.4": (0, 0), "A1.2": (30, -30), "E1.2": (0, -12), "E1.1": (30, z)}, k)
        t.init_men, t.tick, t.last_groups = {u["id"]: u["men"] for u in st["units"]}, k, None
        t.hist["A1.4"] = [(k - 10, 154), (k, 150)]
        gs = [{"name": "Line 1", "units": ["A1.4"], "task": "move", "to": [0, 0], "shape": "line", "face": [0, 300]},
              {"name": "Line 2", "units": ["A1.2"], "task": "move", "to": [30, -30], "shape": "line", "face": [0, 300]}]
        F2.apply(t, st, gs, t.foes(st))
        mid = name(holder(gs, "A1.2"))
        SWT.apply(t, st, gs, t.foes(st))
        out = name(holder(gs, "A1.2"))
    SWT.SW1B_ON = True
    return mid, out, logs


on, off = chain(True), chain(False)
check("H2b picks the spear for the rear hit on the pikes; on: the pick survives SW1, log",
      on[:2] == (FLANK_N, FLANK_N) and "SW1b: A1.2 released to help A1.4 (enemy riders 70 m)" in on[2], on)
check("off: SW1 undoes the H2b pick (the finding, riders at 70 m)", off[:2] == (FLANK_N, SW_N), off[:2])
print("%d checks, %d failed" % (N, len(fails)))
raise SystemExit(len(fails))
