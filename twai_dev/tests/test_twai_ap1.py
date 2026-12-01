"""test_twai_ap1.py - AP1: the line anchor waits when it is more than AP1_LEAD_M ahead of the line (twai_anchorpace.py,
game test 20261122_133832: the anchor stepped 40 m every 20 s while the block walked 1.1 m/s). Synthetic scenes in
metres, bearing 0 = facing +z, the line faces +z from the anchor (0, 0), the enemy stands at z 600, types from
twai_units.json. Start: python twai_dev\\tests\\test_twai_ap1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_anchorpace as AP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
AP.AP1_ON = True   # the package test runs with the switch on (switch off: check 5b)
fails = []
N = [0]
SLOW, SWORD, CAV, GEN, JAV = "Rom_Triarii", "Gal_Shortswordsmen", "Rom_Equites", "Rom_General", "Rom_Velites"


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
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "hammer_left",
         "A1.7": "missile"}


def tactician(logs, st, phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.step_since = 0
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def units(z2=-50.0, z3=-10.0, z4=-10.0, extra=()):
    return [unit("A1.1", GEN, 0, -90, 100), unit("A1.2", SLOW, -50, z2), unit("A1.3", SWORD, 0, z3),
            unit("A1.4", SWORD, 50, z4), unit("A1.5", SWORD, 0, -60), unit("A1.6", CAV, -200, 0),
            unit("A1.7", JAV, 0, 20), unit("E1.1", SWORD, -30, 600), unit("E1.2", SWORD, 30, 600)] + list(extra)


def phase(us, tick=30, t=None, logs=None, prep=None):
    logs = [] if logs is None else logs
    st = scene(tick, us)
    if t is None:
        t = tactician(logs, st)
    t.tick = tick
    if prep:
        prep(t, st)
    foes = t.foes(st)
    t.update_phase(st, t.with_role(st, "line1"), foes, None, {})
    return t, st, logs


def ap(text):
    return [x for x in text if x.startswith("AP1:")]


def switched(on, fn):
    old = AP.AP1_ON
    AP.AP1_ON = on
    try:
        return fn()
    finally:
        AP.AP1_ON = old


print("--- 1. the anchor waits while it is more than 40 m ahead of the line")
t, st, logs = phase(units())
check("1a: rearmost line 1 unit A1.2 50 m behind the anchor: no step, the anchor stays at (0, 0)",
      t.anchor == (0.0, 0.0), t.anchor)
check("1b: logged once 'AP1: anchor 50 m ahead of the line (reference A1.2): waits for the line'",
      ap(logs) == ["AP1: anchor 50 m ahead of the line (reference A1.2): waits for the line"], logs)
check("1c: the held anchor still faces the enemy centre (face ahead along +z)", t.face[1] > 200.0, t.face)
t, st, logs = phase(units(), tick=55, t=t, logs=logs)
check("1d: next step check 25 s later, still 50 m behind: still no step, no second log line",
      t.anchor == (0.0, 0.0) and len(ap(logs)) == 1, (t.anchor, logs))
t, st, logs = phase(units(z2=-10.0), tick=80, t=t, logs=logs)
check("1e: the line came up (10 m behind): the anchor steps 40 m (z 40)", abs(t.anchor[1] - 40.0) < 0.01, t.anchor)

print("--- 2. steps when level, at the limit, and without a reference")
t, st, logs = phase(units(z2=0.0, z3=0.0, z4=0.0))
check("2a: the line level with the anchor: full 40 m step, no AP1 line", abs(t.anchor[1] - 40.0) < 0.01
      and not ap(logs), (t.anchor, logs))
t, st, logs = phase(units(z2=-40.0))
check("2b: exactly AP1_LEAD_M (40 m) behind: still a step", abs(t.anchor[1] - 40.0) < 0.01, t.anchor)
us = [u for u in units() if u["id"] not in ("A1.2", "A1.3", "A1.4")] + [unit("A1.2", CAV, -50, -200)]
t, st, logs = phase(us)
check("2c: no line 1 foot unit (only a rider 200 m back in line 1): the old rule, the anchor steps",
      abs(t.anchor[1] - 40.0) < 0.01 and not ap(logs), (t.anchor, logs))
us = units(z2=-10.0) + [unit("A1.8", JAV, 0, -200)]
t, st, logs = phase(us, prep=lambda t, st: t.roles.update({"A1.8": "line1"}))
check("2d: a missile unit in line 1 200 m back is no reference: the anchor steps", abs(t.anchor[1] - 40.0) < 0.01,
      t.anchor)
us = units(z2=-10.0) + [dict(unit("A1.8", SWORD, 0, -200), routing=True)]
t, st, logs = phase(us, prep=lambda t, st: t.roles.update({"A1.8": "line1"}))
check("2e: a routing line 1 unit 200 m back is no reference: the anchor steps", abs(t.anchor[1] - 40.0) < 0.01,
      t.anchor)

print("--- 3. a stuck unit is left out (CO1's stuck rule)")
t, st, logs = phase(units(z2=-100.0), prep=lambda t, st: setattr(t, "_co1", {"stuck": {"A1.2"}}))
check("3a: A1.2 100 m back but stuck by CO1 (tac._co1['stuck']): the reference is A1.3 (10 m back), the anchor steps",
      abs(t.anchor[1] - 40.0) < 0.01, t.anchor)
check("3b: line_ref names A1.3 at -10 m", AP.line_ref(t, st) == (-10.0, "A1.3"), AP.line_ref(t, st))
t, st, logs = phase(units(z2=-100.0, z3=-100.0, z4=-100.0),
                    prep=lambda t, st: setattr(t, "_co1", {"stuck": {"A1.2", "A1.3", "A1.4"}}))
check("3c: every line 1 unit stuck: nobody is left out, the anchor waits", t.anchor == (0.0, 0.0) and ap(logs), logs)

print("--- 4. safety: a hold ends after AP1_MAX_HOLD_S, a new battle starts fresh")
t, st, logs = phase(units())
for k in range(20, AP.AP1_MAX_HOLD_S + 1, 20):   # a step check every STEP_MAX_WAIT 20 s, as in the game
    t.step_since = 0
    t, st, logs = phase(units(), tick=30 + k, t=t, logs=logs)
check("4a: still 50 m back after AP1_MAX_HOLD_S of checks: one step anyway, logged 'steps anyway'",
      abs(t.anchor[1] - 40.0) < 0.01 and len(ap(logs)) == 2 and "steps anyway" in ap(logs)[1], (t.anchor, logs))
t.anchor, t.face, t.step_since = (0.0, 0.0), (0.0, 300.0), 0
n = len(ap(logs))
t, st, logs = phase(units(), tick=25, t=t, logs=logs)
check("4b: a lower tick (new battle): the memory starts fresh, the new hold is logged again",
      t.anchor == (0.0, 0.0) and len(ap(logs)) == n + 1 and "waits for the line" in ap(logs)[-1], logs)

print("--- 5. Claude plan anchor, switch off, siege, deployment, errors")
logs = []
st = scene(30, units())
t = tactician(logs, st)
try:
    t.set_plan({"intent": "Claude", "posture": "attack", "anchor": [10.0, 20.0], "face": [10.0, 320.0],
                "roles": [{"unit": u, "role": r} for u, r in ROLES.items()]}, st)
    ok_set = True
except Exception as e:  # noqa
    ok_set = e
t.phase, t.step_since = "advance", 0
anc = tuple(t.anchor)
t.update_phase(st, t.with_role(st, "line1"), t.foes(st), None, {})
check("5a: a Claude plan anchor (set_plan, (10, 20)) is not changed by AP1 while the line is far behind",
      ok_set is True and anc == (10.0, 20.0) and tuple(t.anchor) == (10.0, 20.0), (ok_set, anc, t.anchor))
t, st, logs = switched(False, lambda: phase(units()))
check("5b: switch off: the old rule, the anchor steps 40 m with the line 50 m behind, no AP1 line",
      abs(t.anchor[1] - 40.0) < 0.01 and not ap(logs), (t.anchor, logs))
logs = []
st = scene(30, units())
t = tactician(logs, st)
t.siege_def = lambda: True
check("5c: siege (siege_def): AP.limit keeps the step (40)", AP.limit(t, st, 40.0) == 40.0 and not ap(logs), logs)
st = dict(scene(30, units()), phase="deploy")
t = tactician(logs, st)
check("5d: deployment: AP.limit keeps the step", AP.limit(t, st, 40.0) == 40.0)
t = tactician(logs, scene(30, units()))
check("5e: a broken state (no units list) never raises: the step stays, 'AP1 error' logged",
      AP.limit(t, {"tick": 30}, 40.0) == 40.0 and any(x.startswith("AP1 error") for x in logs), logs)
src = inspect.getsource(T.Tactician.update_phase)
check("5f: the hook sits in update_phase right after the step size (AP.limit behind AP.AP1_ON)",
      "step = AP.limit(self, st, step)" in src and src.index("ahead - ADVANCE_STOP)") < src.index("AP.limit"), "")

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
