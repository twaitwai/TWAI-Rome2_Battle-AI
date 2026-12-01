"""test_twai_b2b.py: B2b, the H1 break score in hammer target, hammer start, flank and rally (twai_breakuse.py, hooks in
Tactician.step, hammer_groups, flank_order, free_flank_groups and GenAbil.step_spot). Synthetic situations (positions
in metres, types from twai_units.json). H1 is a stub here (break scores set by the test). Start: python test_twai_b2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_breakuse as BU

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False          # the stub below stands in for tac.h1
T.B2B_ON = True          # the package under test (also when the regression runs with the switch off in the file)


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.4": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def units(hx=150.0, hz=-50.0, ez=28.0):
    """Own line A1.2/A1.3 in melee with E1.2/E1.4 (both bound), hammer A1.5 on the right, general behind."""
    return [unit("A1.1", 0, -120), unit("A1.2", -5, 0), unit("A1.3", 5, 0), unit("A1.5", hx, hz),
            unit("E1.2", -5, ez, bearing=180.0), unit("E1.4", 5, ez, bearing=180.0)]


class H1:
    def __init__(self, scores=None):
        self.scores = scores or {}

    def score(self, uid):
        return self.scores.get(uid)

    def note(self, uid):
        return ""


def tactician(scores=None, logs=None, h1=True):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    if h1:
        t.h1 = H1(scores)
    return t


def flank_target(scores, logs=None):
    t = tactician(scores, logs)
    st = scene(100, units())
    fwd, lat = t.axes()
    t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat)
    return t.assign.get("A1.5", (None,))[0]


print("--- 1. score access ---")
t0 = tactician(h1=False)
e = unit("E1.2", 0, 0)
check("without tac.h1 no score and the old behaviour everywhere",
      BU.score(t0, e) is None and BU.hammer_bonus(t0, e) == 0.0 and BU.rally_ok(t0, e, True) is True
      and BU.hammer_start(t0, scene(1, units()), "hammer_right", True, [], []) is True)
t1 = tactician({"E1.2": 80})
check("a hidden, routing or dead enemy has no score (its H1 record stays)",
      BU.score(t1, unit("E1.2", 0, 0, visible=False)) is None and BU.score(t1, unit("E1.2", 0, 0, routing=True)) is None
      and BU.score(t1, unit("E1.2", 0, 0, men=0)) is None and BU.score(t1, e) == 80)

print("--- 2. hammer target choice ---")
check("+30 for an enemy at 70, nothing at 69",
      BU.hammer_bonus(tactician({"E1.2": 70}), e) == 30.0 and BU.hammer_bonus(tactician({"E1.2": 69}), e) == 0.0)
base = flank_target({})
other = "E1.2" if base == "E1.4" else "E1.4"
check("base case: the hammer picks one of the bound enemies", base in ("E1.2", "E1.4"), base)
check("the other enemy at 75 is picked instead (bonus +30)", flank_target({other: 75}) == other)
check("the other enemy at 60 is not (no bonus under 70)", flank_target({other: 60}) == base)
T.B2B_ON = False
check("switch off: the other enemy at 75 is not picked", flank_target({other: 75}) == base)
T.B2B_ON = True

print("--- 3. flank skips 90+ ---")
logs = []
check("the preferred enemy at 95: cavalry takes the next", flank_target({base: 95}, logs) == other)
check("... with a B2b skip log line", any(x.startswith("B2b: A1.5 skips %s" % base) for x in logs), logs)
check("all enemies at 90+: the pool stays (the hammer still has a target)",
      flank_target({"E1.2": 95, "E1.4": 95}) in ("E1.2", "E1.4"))
foot = unit("A1.2", 0, 0)
pool = [unit("E1.2", 0, 0), unit("E1.4", 5, 0)]
check("foot is not touched by the flank skip", len(BU.flank_pool(tactician({"E1.2": 95}), foot, pool, 1)) == 2)


def free_target(scores):
    t = tactician(scores)
    st = scene(100, units(60, 40))
    t.free_since["A1.5"] = -1000
    used = set()
    gs = t.free_flank_groups(st, t.foes(st), [st["by_id"]["A1.5"]], used, "hammer")
    return (t.free_job.get("A1.5") or (None,))[0], gs


ft, gs = free_target({})
check("free flank (idle cavalry): base job on a bound enemy", ft in ("E1.2", "E1.4") and len(gs) == 1, (ft, gs))
ft2, _gs = free_target({ft: 92})
check("free flank: that enemy at 92 is skipped, the job goes to the next", ft2 not in (None, ft), ft2)

print("--- 4. hammer start ---")


def start(t, tick, ez=28.0):
    st = scene(tick, units(ez=ez))
    line1 = t.with_role(st, "line1")
    fwd, lat = t.axes()
    gs = t.hammer_groups(st, t.foes(st), line1, fwd, lat, set())
    return gs[0]["name"] if gs else ""


import twai_hammercharge as HC
HC.HC1_ON = False   # HC1 18.11.: with HC1 any own foot contact starts the hammer at once (test_twai_hc1); B2b rules alone
logs = []
t = tactician({"E1.2": 20, "E1.4": 30}, logs)
check("contact with enemies under 40: the hammer still waits", "waits" in start(t, 10), start(t, 10))
for k in range(11, 29):
    start(t, k)          # one call per second, as in the game
check("... after 19 s of contact still waiting", "waits" in start(t, 29))
check("... after 20 s of contact it starts", start(t, 30) == "Hammer A1.5"
      and any("first line in contact for 20 s" in x for x in logs), logs)
t = tactician({"E1.2": 20, "E1.4": 45}, logs)
check("an enemy in contact at 45: the hammer starts at once", start(t, 10) == "Hammer A1.5")
t = tactician({"E1.2": 20, "E1.4": 30})
start(t, 10)
start(t, 25, ez=200)
check("a contact gap over 5 s restarts the 20 s clock", "waits" in start(t, 31, ez=28), start(t, 31))
t = tactician({"E1.2": 80, "E1.4": 80})
check("an enemy at 80 but 200 m away is no contact: waits", "waits" in start(t, 10, ez=200))
T.B2B_ON = False
check("switch off: any first line contact starts the hammer", start(tactician({}), 10) == "Hammer A1.5")
T.B2B_ON = True
HC.HC1_ON = True

print("--- 5. rally step up ---")


def step(scores, waver, b2b=True):
    t = tactician(scores)
    t.gabil.avail = {"com_rally": "test"}
    t.gabil.wavering = lambda tac, u, foes, now: waver
    st = scene(100, units())
    t.b2b = BU.update(t, st) if b2b else None
    return t.gabil.step_spot(st["by_id"]["A1.1"], (0, -120), st, t, t.foes(st))


check("own unit at 75 (old waver rule false): the general steps up", step({"A1.2": 75}, False) is not None)
check("own unit at 65 (old waver rule true): no step up", step({"A1.2": 65, "A1.3": 65}, True) is None)
check("without tac.b2b the old waver rule decides", step({"A1.2": 65, "A1.3": 65}, True, b2b=False) is not None)

print("RESULT b2b: %s (%d errors)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
