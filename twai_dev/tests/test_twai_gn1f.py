"""test_twai_gn1f.py - GN1f: the general's GN1 strike on a pinned target goes straight in (twai_genplus._straight),
NOHIT counts from then, the end text "keeps out of reach" only for a target that really moved away. Game test
20261206_000910 battle 1: A1.1 circled E1.1 (pinned by A1.10) 48-64 m away for 30 s, "keeps out of reach".
Synthetic scenes (positions in metres, types from twai_units.json). Start: python twai_dev\\tests\\test_twai_gn1f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old forecast bar FC_GO_R 1.2 / FC_ALONE_R 2.0; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: measures the old cost forecast ratios (re-baseline in STR1b)
import os

import twai_exec as X
import twai_genplus as GNP
import twai_genradius as GR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
CHECKS = [0]
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH, SWITCH_GN1, SWITCH_GN2 = GNP.GN1F_ON, GNP.GN1_ON, GR.GN2_ON
GNP.GN1F_ON = GNP.GN1_ON = True   # the regression may run this file with switches off: the package checks pin them on
GR.GN2_ON = False         # as test_twai_gn1: the GN1 reach without GN2's radius (test_twai_gn2 tests the radius)


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
BASE = {"A1.1": (60, -120, 75), "A1.2": (-150, -20, 150), "A1.3": (-220, -20, 150), "A1.5": (-300, -100, 75),
        "E1.1": (-300, 200, 75), "E1.2": (-150, 0, 192), "E1.3": (-220, 0, 214), "E1.4": (-400, 300, 132)}
PIN = {"E1.1": (60, -60, 100), "A1.2": (60, -45, 150)}   # the enemy general in melee with A1.2 (as A1.10 in the game)


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs=None, levels=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def gen(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return GNP.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))


def at(gx, gz, extra=None):
    return dict(PIN, **{"A1.1": (gx, gz, 75)}, **(extra or {}))


def gn1f(logs):
    return [x for x in logs if x.startswith("GN1f:")]


# ---- the game scene: behind the pinned target within the run-up distance (48-64 m in the game): straight in
logs = []
g = gen(tactician(logs), scene(0, at(60, -120)))
check("pinned E1.1 60 m away: straight in (no attack_from), logged with the friend and the reason",
      g and g["target"] == "E1.1" and not g.get("attack_from") and gn1f(logs) == [
          "GN1f: A1.1 goes straight in on E1.1 (pinned by A1.2, within the run-up distance, 60 m)"], (g, logs))
logs = []
g = gen(tactician(logs), scene(0, at(60, 40)))
check("general 100 m in front of the pinned target: the rear run-up costs 18 s more: straight in",
      g and not g.get("attack_from") and any("run-up 18 s longer" in x for x in gn1f(logs)), (g, logs))
logs = []
g = gen(tactician(logs), scene(0, at(60, -150)))
check("general 90 m behind the pinned target (run-up costs nothing, friend not losing): rear run-up kept",
      g and g.get("attack_from") == "rear" and not gn1f(logs), (g, logs))

# ---- no orbit: flanking at most GN1F_FLANK_S, then straight in, and it stays so (one line per job)
logs = []
t = tactician(logs)
seq = [gen(t, scene(k, at(60, -150))).get("attack_from") for k in range(0, 14)]
check("still behind and far after %d s: straight in from then on (no orbit), one GN1f line" % GNP.GN1F_FLANK_S,
      seq[:GNP.GN1F_FLANK_S] == ["rear"] * GNP.GN1F_FLANK_S and seq[GNP.GN1F_FLANK_S:] == [None] * 4
      and len(gn1f(logs)) == 1 and "flanked 10 s" in gn1f(logs)[0], (seq, logs))
check("the job remembers when it went straight in (NOHIT counts from then)",
      t.gn1["job"]["nohit_t0"] == GNP.GN1F_FLANK_S and t.gn1["job"]["rear"] is False, t.gn1["job"])

# ---- the friend is losing: CMD3 request on the board or H1 wavering
logs = []
t = tactician(logs)
t.board = {"msgs": {"requests": [{"unit": "A1.2", "key": "req A1.2"}]}}
g = gen(t, scene(0, at(60, -150)))
check("CMD3 request for the friend A1.2 (behind, cheap run-up): straight in, reason the request",
      g and not g.get("attack_from") and gn1f(logs) and "A1.2 is losing (CMD3 request)" in gn1f(logs)[0], (g, logs))
logs = []
t = tactician(logs)
t.board = {"msgs": {"requests": [{"unit": "A1.3", "key": "req A1.3"}]}}
g = gen(t, scene(0, at(60, -150)))
check("a CMD3 request of another unit (A1.3) is no reason: rear run-up kept",
      g and g.get("attack_from") == "rear" and not gn1f(logs), (g, logs))
logs = []
t = tactician(logs)
g0 = gen(t, scene(0, at(60, -150)))
t.h1.levels["A1.2"] = 4   # as A1.10 in the game: wavering after the strike began (PT1b: no start on a wavering friend)
g = gen(t, scene(1, at(60, -150)))
check("the friend A1.2 turns wavering (H1 level 4) during the rear run-up: straight in",
      g0 and g0.get("attack_from") == "rear" and g and not g.get("attack_from") and gn1f(logs)
      and "A1.2 wavering" in gn1f(logs)[0], (g0, g, logs))
logs = []
g = gen(tactician(logs, {"A1.2": 3}), scene(0, at(60, -150)))
check("the friend at H1 level 3: no reason, rear run-up kept", g and g.get("attack_from") == "rear"
      and not gn1f(logs), (g, logs))

# ---- not pinned: unchanged
logs = []
g = gen(tactician(logs), scene(0, {"E1.1": (60, -60, 30)}))
check("enemy general rider alone (not pinned): head on as before, no GN1f line",
      g and g["target"] == "E1.1" and not g.get("attack_from") and not gn1f(logs)
      and any("head on" in x for x in logs), (g, logs))
logs = []
g = gen(tactician(logs), scene(0, at(60, -120), {"A1.2": {"routing": True}}))
check("a routing own unit at the target pins nothing: no GN1f line", not gn1f(logs), (g, logs))

# ---- 2 against 1: the mate A1.5 in melee with the enemy rider E1.1
B = {"A1.5": (60, -40, 75), "E1.2": (60, -25, 192), "E1.1": (80, -40, 50)}
logs = []
g = gen(tactician(logs), scene(0, B))
check("2 against 1 on a rider in melee with A1.5: straight in too",
      g and g["name"] == "General GN1 2 against 1" and not g.get("attack_from")
      and gn1f(logs) and gn1f(logs)[0].startswith("GN1f: A1.1 goes straight in on E1.1 (pinned by A1.5"), (g, logs))

# ---- the run-up estimate
t = tactician()
s1, s2 = scene(0, at(60, 40)), scene(0, at(60, -150))
GNP._load()
r = [GNP._runup_s(t, s, s["by_id"]["A1.1"], s["by_id"]["E1.1"]) for s in (s1, s2)]
old = GNP.NR.speed
GNP.NR.speed = lambda tac, u: 0
try:
    r.append(GNP._runup_s(t, s1, s1["by_id"]["A1.1"], s1["by_id"]["E1.1"]))
finally:
    GNP.NR.speed = old
check("run-up cost: in front 18 s, behind 0 s, no speed None", r[0] > 15 and abs(r[1]) < 0.5 and r[2] is None, r)

# ---- NOHIT counts from the straight-in moment
t = tactician()
st = scene(30, at(60, -120))
t.tick = 30
rec = {"foe": "E1.1", "t0": 0, "nohit_t0": 10}
res = [GNP.reach_lost(t, st["by_id"]["A1.1"], st["by_id"]["E1.1"], rec, 30, None),
       GNP.reach_lost(t, st["by_id"]["A1.1"], st["by_id"]["E1.1"], rec, 40, None),
       GNP.reach_lost(t, st["by_id"]["A1.1"], st["by_id"]["E1.1"], {"foe": "E1.1", "t0": 1}, 31, None)]
check("NOHIT: 20 s after going straight in not over, 30 s over; without GN1f from t0 as before",
      res == [False, True, True], res)

# ---- the end text: a standing pinned target never hit is "no impact", not "keeps out of reach"
ends = {}
for on in (True, False):
    GNP.GN1F_ON = on
    logs = []
    t = tactician(logs)
    for k in range(0, 32):
        gen(t, scene(k, at(60, -120)))
    ends[on] = [x for x in logs if "ends his strike" in x]
GNP.GN1F_ON = True
check("standing pinned target, no impact: the strike ends after %d s with 'no impact', never 'keeps out of reach'"
      % GNP.GN1_NOHIT_S, ends[True] == ["GN1: general ends his strike on E1.1 (no impact on E1.1 in 30 s)"], ends)
check("switch off: the old end text 'keeps out of reach'", ends[False] == [
    "GN1: general ends his strike on E1.1 (E1.1 keeps out of reach)"], ends)

# a faster target that moves away: still "keeps out of reach"
logs = []
t = tactician(logs)
j = {"kind": "duel", "foe": "E1.1", "for": None, "t0": 0, "rear": False, "r": 2.0}
GNP._load()
old = GNP.NR.speed
GNP.NR.speed = lambda tac, u: 12.0 if u["id"] == "E1.1" else 6.5
why = []
try:
    for k in range(0, 12):
        st = scene(k, {"E1.1": (60, -40 + 5 * k, 30)})
        t.tick = k
        t.observe(st)
        why.append(GNP._keep(t, st, st["by_id"]["A1.1"], t.foes(st), t.own(st), j, k))
finally:
    GNP.NR.speed = old
check("a faster target riding away 10 s (from tick 1): 'E1.1 keeps out of reach' (rule c unchanged)",
      why[:11] == [None] * 11 and why[11] == "E1.1 keeps out of reach", why)

# ---- the executor (general 100 m in front): straight in attacks at once, the old rear run-up rides to the side
orders = {}
for on in (True, False):
    GNP.GN1F_ON = on
    t = tactician()
    st = scene(0, at(60, 40))
    g = gen(t, st)
    ex = X.Executor()
    ex.set_plan({"intent": "x", "groups": [g]}, st)
    orders[on] = (ex.step(st).get("A1.1"), ex.status.get("A1.1"))
GNP.GN1F_ON = True
check("executor: straight in gives the attack on E1.1 at once; switch off: the rear run-up ('flanks E1.1 (rear)')",
      orders[True][0][:2] == ("attack", "E1.1") and orders[False][0][0] == "move"
      and orders[False][1] == "flanks E1.1 (rear)", orders)

# ---- switch off: the old rear job
logs = []
GNP.GN1F_ON = False
g = gen(tactician(logs), scene(0, at(60, -120)))
GNP.GN1F_ON = True
check("switch off: the pinned target gets the old rear run-up, no GN1f line",
      g and g.get("attack_from") == "rear" and not gn1f(logs), (g, logs))

# ---- full Tactician.step guard: GN1 takes the general through the whole step (GN2 pinned off as above) and the
# general's final group goes straight in; then the real GN2 radius and no tac.h1: no error
logs = []
t = tactician(logs)
for k in range(0, 4):
    t.step(scene(k, at(60, -120)))
grp = next((x for x in t.last_groups if "A1.1" in (x.get("units") or ())), {})
check("full step: the general's final group 'General GN1 enemy general' on E1.1 without attack_from, one GN1f line",
      grp.get("name") == "General GN1 enemy general" and grp.get("target") == "E1.1" and not grp.get("attack_from")
      and len(gn1f(logs)) == 1 and not any("error" in x for x in logs), (grp, [x for x in logs if "GN1" in x][:8]))
GR.GN2_ON = SWITCH_GN2
logs = []
t = tactician(logs)
t.h1 = None
for k in range(0, 4):
    t.step(scene(k, at(60, -120)))
check("full step with the real GN2 radius and no tac.h1: no error", not any("error" in x for x in logs),
      [x for x in logs if "error" in x])
GR.GN2_ON = False
logs = []
GNP.GN1F_ON = False
t = tactician(logs)
for k in range(0, 4):
    t.step(scene(k, at(60, -120)))
GNP.GN1F_ON = True
check("full step with the switch off: no GN1f line", not gn1f(logs), gn1f(logs))

GNP.GN1F_ON, GNP.GN1_ON, GR.GN2_ON = SWITCH, SWITCH_GN1, SWITCH_GN2
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
