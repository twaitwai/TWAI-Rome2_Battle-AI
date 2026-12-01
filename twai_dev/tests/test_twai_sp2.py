"""test_twai_sp2.py - SP2: AI cavalry against spear and pike units (twai_cavspear.py, hooks in twai_tactics, twai_cavcycle,
twai_exec). Rule 1 flank only while the spears are in melee, rule 2 5 s contact, rule 3 endgame rear chance or wait,
rule 4 the last rider withdraws. Synthetic states (positions in metres, bearing 0 = facing +z, types from
twai_units.json). H1 is a stub. Start: python twai_dev/tests/test_twai_sp2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_cavcycle as CC
import twai_cavspear as CSP
import twai_exec as X
import twai_retreat as RW
import twai_spearguard as SPG
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 22.11.: old walk-round scenes pinned (R-FL1 in test_twai_fl1a/b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False          # the stub below stands in for tac.h1
T.F5_ON = True
CSP.SP2_ON = True        # the package under test (also when the regression runs with the switch off in the file)
SPG.SP1_ON = True


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("GAR_Gre_Armed_Citizens", "inf"),
         "A1.5": ("MERC_Sam_Hired_Riders", "cav"), "A1.6": ("MERC_Sam_Hired_Riders", "cav"),
         "A1.7": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.1": ("3c_Ara_Arabian_Spearmen", "inf"), "E1.2": ("3c_Arm_Armenian_Pikemen", "inf"),
         "E1.3": ("GAR_Gre_Armed_Citizens", "inf"), "E1.4": ("3c_Ara_Arabian_Spearmen", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us, extra=None):
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(extra or {})
    return st


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.5": "hammer_right", "A1.6": "hammer_left", "A1.7": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    t.caps = {"withdraw", "rout"}
    return t


def att(uid, tgt, **kw):
    g = {"name": "G " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "on_target_lost": "halt"}
    g.update(kw)
    return g


def ex_orders(groups, mk, ticks=(1,), extra=None, on=True):
    """Executor over the ticks with SP2 on or off; mk(tick) -> units. Returns the last orders."""
    CSP.SP2_ON = on
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": groups}, scene(ticks[0], mk(ticks[0]), extra))
    o = None
    for k in ticks:
        o = ex.step(scene(k, mk(k), extra))
    CSP.SP2_ON = True
    return o, ex


# --- 1. rule 1: flank only while the spear unit is in melee ----------------------------------------------------
def flank(t):    # spear unit faces +z, the rider 90 m at its side
    return [unit("A1.5", 90, 0), unit("E1.1", 0, 0, spear=True)]


o, ex = ex_orders([att("A1.5", "E1.1", cycle=False)], flank)
r = o["A1.5"]
check("flank charge on a spear unit not in melee becomes a ride to its rear (SP2 status)", r[0] == "move" and r[2] < -20
      and ex.status.get("A1.5", "").startswith("SP2: rides round to the rear"), (r, ex.status))
o, _ = ex_orders([att("A1.5", "E1.1", cycle=False)], flank, on=False)
check("SP2 off: the flank charge goes out (old rule)", o["A1.5"][0] == "attack", o["A1.5"])
o, _ = ex_orders([att("A1.5", "E1.1", cycle=False)], lambda k: flank(k) + [unit("A1.2", 0, 25)])
check("spear unit in melee with own foot: the flank charge goes out", o["A1.5"][:2] == ("attack", "E1.1"), o["A1.5"])
o, _ = ex_orders([att("A1.5", "E1.1", cycle=False)], lambda k: [unit("A1.5", 10, -90), unit("E1.1", 0, 0, spear=True)])
check("rider in the rear: the charge goes out", o["A1.5"][:2] == ("attack", "E1.1"), o["A1.5"])
o, ex = ex_orders([att("A1.5", "E1.1", cycle=False)], lambda k: [unit("A1.5", 0, 120), unit("E1.1", 0, 0, spear=True)])
check("rider in front: the old side approach stays (no SP2 rear ride)", o["A1.5"][0] == "move"
      and not ex.status["A1.5"].startswith("SP2"),
      (o["A1.5"], ex.status))
o, _ = ex_orders([att("A1.7", "E1.1", cycle=False)], lambda k: [unit("A1.7", 90, 0, ammo=200.0),
                                                                unit("E1.1", 0, 0, spear=True)])
check("javelin cavalry skirmishing at the flank is not sent round (fire mode)", o["A1.7"][:3] == ("attack", "E1.1", "fire"),
      o["A1.7"])
o, _ = ex_orders([att("A1.5", "E1.3", cycle=False)], lambda k: [unit("A1.5", 90, 0), unit("E1.3", 0, 0)])
check("flank charge on a non-spear unit goes out", o["A1.5"][:2] == ("attack", "E1.3"), o["A1.5"])


def walk(k):    # the rider follows its orders (PA1 field on): from the flank toward the rear point
    return [dict(pos[0]), unit("E1.1", 0, 0, spear=True)]


pos = [unit("A1.5", 90, 0)]
CSP.SP2_ON = True
ex = X.Executor()
G = [att("A1.5", "E1.1", cycle=False, melee=True)]
ex.set_plan({"intent": "t", "groups": G}, scene(1, walk(1), {"pa1_field": True}))
seen = []
for k in range(1, 40):
    o = ex.step(scene(k, walk(k), {"pa1_field": True}))["A1.5"]
    seen.append(o[0])
    if o[0] == "attack":
        break
    p = (o[1], o[2]) if o[0] == "move" else (pos[0]["x"], pos[0]["z"])
    d = T.dist(p, (pos[0]["x"], pos[0]["z"]))
    s = min(1.0, 8.0 / d) if d > 0 else 0.0
    pos[0]["x"] += (p[0] - pos[0]["x"]) * s
    pos[0]["z"] += (p[1] - pos[0]["z"]) * s
check("PA1 field: the ride round ends in a rear charge within 40 ticks", seen and seen[-1] == "attack"
      and pos[0]["z"] < -20, (seen[-3:], pos[0]["x"], pos[0]["z"]))

# --- 2. rule 2: 5 s contact with spears or pikes ---------------------------------------------------------------
def f5(t, tick, us, groups):
    st = scene(tick, us)
    t.notes = {}
    gs = copy.deepcopy(groups)
    CSP.apply(t, st, gs, t.foes(st))
    CC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}


logs = []
t = tactician(logs)
us = [unit("A1.2", 0, -200), unit("A1.5", 100, 20), unit("E1.1", 100, 35)]    # json spear, bridge flag False
g = {}
for k in range(5):
    g = f5(t, k, us, [att("A1.5", "E1.1")])
g4 = g["A1.5"]
g = f5(t, 5, us, [att("A1.5", "E1.1")])
check("json spears (bridge flag off): attack at 4 s, F5 out after 5 s in contact (recharge)", g4["task"] == "attack"
      and g["A1.5"]["name"] == "F5 out A1.5" and any(x.startswith("SP2: A1.5 leaves the melee") for x in logs),
      (g4, g["A1.5"], logs[-2:]))
t = tactician()
us = [unit("A1.2", 0, -200), unit("A1.5", 100, 20), unit("E1.3", 100, 35)]
for k in range(6):
    g = f5(t, k, us, [att("A1.5", "E1.3")])
check("non-spear contact: still attacks after 5 s (F5 keeps 15 s)", g["A1.5"]["task"] == "attack", g["A1.5"])
t = tactician()
us = [unit("A1.2", 0, -200), unit("A1.5", 100, 20), unit("E1.1", 100, 35)]
CSP.SP2_ON = False
for k in range(6):
    g = f5(t, k, us, [att("A1.5", "E1.1")])
CSP.SP2_ON = True
check("SP2 off: spear contact keeps the 15 s cycle", g["A1.5"]["task"] == "attack", g["A1.5"])

o, ex = ex_orders([att("A1.1", "E1.1")], lambda k: [unit("A1.1", 0, -90 if k < 3 else -20),
                                                   unit("E1.1", 0, 0, spear=True)], ticks=range(1, 10))
o2, _ = ex_orders([att("A1.1", "E1.3")], lambda k: [unit("A1.1", 0, -90 if k < 3 else -20), unit("E1.3", 0, 0)],
                  ticks=range(1, 10))
check("executor cycle (general): out after 5 s on spears, a non-spear keeps the 8 s rule", o["A1.1"][0] == "move"
      and "pulls back" in ex.status["A1.1"] and o2["A1.1"][0] == "attack", (o["A1.1"], o2["A1.1"]))
t = tactician()
st = scene(1, [unit("A1.2", 0, -200), unit("A1.1", 0, -20), unit("E1.1", 0, 0), unit("E1.3", 60, 0)])
gs = [{"name": "General rear strike", "units": ["A1.1"], "task": "attack", "target": "E1.1", "cycle": False,
       "attack_from": "rear"}, att("A1.5", "E1.3", cycle=False)]
CSP.apply(t, st, gs, t.foes(st))
check("committed general (H5) strike on spears gets the 5 s executor cycle back, others keep cycle False",
      "cycle" not in gs[0] and gs[1]["cycle"] is False, gs)

# --- 3. rule 3: endgame, only cavalry against only spears and pikes -----------------------------------------------
def end(t, tick, us, groups=None):
    st = scene(tick, us)
    t.notes = {}
    gs = copy.deepcopy(groups if groups is not None else [att(u["id"], "E1.1") for u in us if u["side"] == "A"])
    CSP.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}, st


t = tactician()
spears = [unit("E1.1", 0, 0), unit("E1.2", 200, 0)]
st = scene(1, [unit("A1.5", 0, 200), unit("A1.6", 300, 200)] + spears)
st2 = scene(1, [unit("A1.5", 0, 200), unit("A1.2", 0, -200)] + spears)
st3 = scene(1, [unit("A1.5", 0, 200), unit("E1.3", 0, -200)] + spears)
check("endgame only with riders against only json spears and pikes (not with own foot or other enemies)",
      CSP.endgame(t, st, t.foes(st)) is not None and CSP.endgame(t, st2, t.foes(st2)) is None
      and CSP.endgame(t, st3, t.foes(st3)) is None)
g, st = end(t, 1, [unit("A1.5", 0, 200), unit("A1.6", 200, 200)] + spears)
w = g["A1.5"]
check("riders in front of the spears wait (no charge)", w["name"] == "SP2 wait A1.5" and w["task"] == "move", w)
tb = tactician()     # back to back spears, riders on opposite sides: each waits on its own side (no ride through)
gb, _ = end(tb, 1, [unit("A1.5", 0, 200), unit("A1.6", 0, -250), unit("E1.1", 0, 0), unit("E1.4", 0, -50, bearing=180.0)])
check("wait points 150 m from every enemy, near riders spread apart, opposite riders each on their own side",
      all(T.dist(tuple(g[r]["to"]), (e["x"], e["z"])) >= 149 for r in ("A1.5", "A1.6") for e in spears)
      and T.dist(tuple(g["A1.5"]["to"]), tuple(g["A1.6"]["to"])) > 100 and gb["A1.5"]["task"] == "move"
      and gb["A1.5"]["to"][1] > 100 and gb["A1.6"]["to"][1] < -150, (g["A1.5"]["to"], g["A1.6"]["to"], gb))
t = tactician()
g, st = end(t, 1, [unit("A1.5", 0, -150), unit("A1.6", 200, 200)] + spears)
c = g["A1.5"]
check("rider behind a spear unit with a free rear: charges it in melee", c["task"] == "attack" and c["target"] == "E1.1"
      and c.get("melee") is True, c)
t = tactician()
g, st = end(t, 1, [unit("A1.5", 0, -150), unit("A1.6", 200, 200), unit("E1.1", 0, 0),
                     unit("E1.4", 0, -50, bearing=180.0)])
check("rear covered by another spear unit (facing the rider): waits", g["A1.5"]["name"] == "SP2 wait A1.5", g["A1.5"])
t = tactician()
g, st = end(t, 1, [unit("A1.5", 0, -20), unit("A1.6", 90, 0)] + spears)
check("spear unit in melee with a rider: the second rider charges its flank", g["A1.6"]["task"] == "attack"
      and g["A1.6"]["target"] == "E1.1", g["A1.6"])

# --- 4. rule 4: the last rider withdraws ---------------------------------------------------------------------------
logs = []
t = tactician(logs)
lone = [unit("A1.5", 0, 200)] + spears
for k in range(1, 21):
    g, st = end(t, k, lone)
check("last rider without a rear chance waits 19 s, no withdraw yet", "A1.5" not in t.withdrawn
      and g["A1.5"]["name"] == "SP2 wait A1.5", g["A1.5"])
g, st = end(t, 21, lone)
check("after 20 s: withdraw via the RW1 path, log 'SP2: withdraw'", "A1.5" in t.withdrawn and g["A1.5"]["task"] ==
      "withdraw" and any(x.startswith("SP2: withdraw A1.5") for x in logs), (g["A1.5"], logs[-2:]))
w = RW.withdrawn_groups(t, scene(22, lone), t.foes(scene(22, lone)), set())
check("next tick: withdrawn_groups emits the withdraw group (WF1 watch)", w and w[0]["task"] == "withdraw", w)
t = tactician()
old, RW.no_leave = RW.no_leave, (lambda tac: True)
for k in range(1, 31):
    g, st = end(t, k, lone)
RW.no_leave = old
check("hold profile: the last rider stays and waits", "A1.5" not in t.withdrawn and g["A1.5"]["task"] == "move", g)
t = tactician()
for k in range(1, 31):
    g, st = end(t, k, [unit("A1.5", 0, 200), unit("A1.6", 200, 200)] + spears)
check("two riders: no withdraw after 30 s", not t.withdrawn, t.withdrawn)
t = tactician()
for k in range(1, 31):
    g, st = end(t, k, [unit("A1.7", 0, 200, ammo=150.0)] + spears,
                [att("A1.7", "E1.1", keep_range_m=80)])
check("last javelin rider with ammunition keeps skirmishing (keep_range), no wait, no withdraw after 30 s",
      g["A1.7"]["task"] == "attack" and g["A1.7"].get("keep_range_m") == 80 and not t.withdrawn, (g["A1.7"], t.withdrawn))
for k in range(31, 52):
    g, st = end(t, k, [unit("A1.7", 0, 200, ammo=0.0)] + spears, [att("A1.7", "E1.1", keep_range_m=80)])
check("... out of ammunition: waits, then withdraws after 20 s (rules 3 and 4)", "A1.7" in t.withdrawn, (g["A1.7"],))
CSP.SP2_ON = False
t = tactician()
g, st = end(t, 1, [unit("A1.5", 0, 200), unit("A1.6", 200, 200)] + spears)
CSP.SP2_ON = True
check("SP2 off: the endgame groups stay as they were", g["A1.5"]["task"] == "attack", g["A1.5"])

print("%d checks failed" % len(fails) if fails else "all checks passed")
raise SystemExit(len(fails))
