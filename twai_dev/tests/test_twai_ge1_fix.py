"""test_twai_ge1_fix.py - GE1 fix 09.12. (player report: slingers focus-fired the AI general and he did not leave their
range): twai_genfire.py leaves the range of missile units that hit him, unless they are bound or about to be attacked.
Synthetic scenes (metres, types from twai_units.json). Hooks: Tactician.step (field, village, fort), siege_finish,
siege_attack_finish. Start: python twai_dev\\tests\\test_twai_ge1_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_genfire as _GE1_PIN   # noqa: E402  GE1 v2 (13.12.2026) pinned off: this file checks the 09.12. GE1-fire values;
_GE1_PIN.GE1_FIRE_V2_ON = False   # GE1 v2 itself: test_twai_w1_1312.py
__import__("twai_strength").STR1_ON = False
import math
import os
import re

import twai_genfire as GF
import twai_vil5 as V5
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


SL = "3c_Ara_Arabian_Slingers"      # range 165 in the unit json
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.6": ("Rom_Equites", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.4": (SL, "ranged"), "E1.5": (SL, "ranged"),
         "E1.6": ("Gre_Light_Cav", "cav")}
BASE = {"A1.1": (0, 0, 60), "A1.3": (0, 60, 150), "A1.2": (-60, -40, 150), "E1.4": (0, 150, 80), "E1.5": (40, 155, 80),
        "E1.2": (0, 600, 190)}


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = []
    for k, v in pos.items():
        if k in drop:
            continue
        kk = dict(kw.get(k, {}))
        men = kk.pop("men", v[2] if len(v) > 2 else (BASE.get(k) or (0, 0, 80))[2])
        us.append(unit(k, v[0], v[1], men, **kk))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = type("H", (), {"level": lambda s, u: None, "score": lambda s, u: None, "facts": lambda s, u: {},
                          "note": lambda s, u: ""})()
    return t


def run(t, ticks, pos=None, kw=None, drop=(), gmen=lambda k: 60 - 2 * k):
    """observe ticks 0..ticks-1 with the general losing men, return the last scene."""
    st = None
    for k in range(ticks):
        k2 = dict(kw or {})
        k2["A1.1"] = dict(k2.get("A1.1", {}), men=gmen(k))
        st = scene(k, pos, k2, drop)
        t.tick = k
        t.observe(st)
    return st


def normal(to=(0, 20)):
    return {"name": "General", "units": ["A1.1"], "task": "move", "to": list(to), "shape": "free",
            "positions": [{"unit": "A1.1", "x": to[0], "z": to[1]}], "run": False}


def fire(t, st, groups=None, used=None):
    groups = [normal()] if groups is None else groups
    GF.apply(t, st, groups, t.foes(st), used)
    return groups


def mine(groups):
    return next((g for g in groups if g["name"] == "General leaves missile fire"), None)


def far(p, shooters, st):
    return all(math.hypot(p[0] - st["by_id"][i]["x"], p[1] - st["by_id"][i]["z"]) >= 165 + GF.GF_AWAY_M - 0.01
               for i in shooters)


print("--- 1. the reported case: slingers hit him, own foot in between")
logs = []
t = tactician(logs)
st = run(t, 12)
gr = fire(t, st)
m = mine(gr)
check("slingers 150 m away, he lost men: he gets a leave group, his normal group is gone",
      m is not None and not any(g["name"] == "General" for g in gr), gr)
pt = m["to"] if m else (0, 0)
check("the point is out of the range (165) of both slingers + 20 m", m is not None and far(pt, ["E1.4", "E1.5"], st), pt)
check("covered: own foot A1.3 stands nearer to the slingers than he (the old rule never fired)",
      math.hypot(0 - 0, 60 - 150) < math.hypot(0, 150), None)
check("the point is not toward the enemy (further from them than he is) and he runs", m is not None
      and pt[1] < 0 and m["run"] is True and m["positions"][0]["x"] == pt[0], m)
check("log line GE1: with the shooter ids and the loss", any("GE1: general A1.1 is hit by missile units E1.4, E1.5" in x
                                                           for x in logs), logs)
t2 = tactician()
st2 = run(t2, 12, gmen=lambda k: 60)
check("he does not lose men: he stays (normal group kept)", mine(fire(t2, st2)) is None)
t3 = tactician()
st3 = run(t3, 12, pos={"E1.4": (0, 400), "E1.5": (40, 410)})
check("shooters out of range + 15 m: no job", mine(fire(t3, st3)) is None)
t4 = tactician()
st4 = run(t4, 12, kw={"E1.4": {"ammo": 0}, "E1.5": {"ammo": 0}})
check("dry shooters do not count", mine(fire(t4, st4)) is None)
t4b = tactician()
st4b = run(t4b, 12, kw={"E1.4": {"routing": True}, "E1.5": {"routing": True}})
check("routing shooters do not count", mine(fire(t4b, st4b)) is None)

print("--- 2. unless the shooters are bound or about to be attacked")
tb = tactician()
sb = run(tb, 12, pos={"A1.3": (0, 130)})      # A1.3 is on E1.4 (20 m), E1.5 is 40 m from it
check("one shooter bound in melee, the other free: he leaves, the job names only the free one",
      mine(fire(tb, sb)) is not None and tb._gefire["job"]["ids"] == {"E1.5"}, getattr(tb, "_gefire", None))
tb2 = tactician()
sb2 = run(tb2, 12, pos={"A1.3": (20, 135), "A1.2": (60, 140)})
check("both shooters bound in melee with own units: he stays", mine(fire(tb2, sb2)) is None)
ta = tactician()
sa = run(ta, 12, pos={"A1.3": (0, 112), "A1.2": (40, 120)})
atk = [{"name": "Pair", "units": ["A1.3"], "task": "attack", "target": "E1.4"},
       {"name": "Pair2", "units": ["A1.2"], "task": "attack", "target": "E1.5"}]
check("both attacked by units that arrive within 15 s (90 m at the foot speed): he stays",
      mine(fire(ta, sa, [normal()] + atk)) is None)
ta2 = tactician()
sa2 = run(ta2, 12, pos={"A1.2": (-300, -300)})
atk2 = [{"name": "Pair", "units": ["A1.3"], "task": "attack", "target": "E1.4"},
        {"name": "Pair2", "units": ["A1.2"], "task": "attack", "target": "E1.5"}]
check("an attack that arrives later than 15 s does not count: he leaves", mine(fire(ta2, sa2, [normal()] + atk2)) is not None)
tg = tactician()
sg = run(tg, 12, pos={"E1.4": (0, 95), "E1.5": (40, 100), "A1.3": (30, 62)})
gat = [{"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.4", "run": True},
       {"name": "x", "units": ["A1.3"], "task": "attack", "target": "E1.5"}]
check("he charges E1.4 himself (150 m, within 15 s) and A1.3 attacks E1.5: he stays", mine(fire(tg, sg, gat)) is None)

print("--- 3. the point, other enemies, melee, strikes")
tc = tactician()
sc = run(tc, 12, pos={"E1.6": (0, -110)})
m = mine(fire(tc, sc))
okc = m is not None and math.hypot(m["to"][0] - sc["by_id"]["E1.6"]["x"], m["to"][1] - sc["by_id"]["E1.6"]["z"]) >= 80
check("enemy riders behind him at (0,-110): the point keeps away from them (>= 80 m) and out of range", okc
      and far(m["to"], ["E1.4", "E1.5"], sc), m)
td = tactician()
sd = run(td, 12, pos={"E1.6": (0, 25, 90)})
gd = fire(td, sd)
check("an enemy within melee distance of him: untouched (NR1 / DG1 own it), no job", mine(gd) is None
      and td._gefire["job"] is None, gd)
te = tactician()
se = run(te, 12, pos={"E1.6": (0, 120)})
ge = [normal(), {"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.6", "run": True}]
check("a running strike on E1.6 that hits within 6 s (120 m at his speed is later: strike NOT spared)",
      mine(fire(te, se, [dict(g) for g in ge[1:]])) is not None)
tf = tactician()
sf = run(tf, 12, pos={"E1.6": (0, 30)}, gmen=lambda k: 60)
check("(sanity) no losses with a strike close: stays", mine(fire(tf, sf, [dict(ge[1])])) is None)
th2 = tactician()
sh2 = run(th2, 12, pos={"E1.6": (0, 37)}, gmen=lambda k: 60 - (3 if k >= 4 else 0))
gs = [{"name": "General strike", "units": ["A1.1"], "task": "attack", "target": "E1.6", "run": True}]
check("a strike that hits within 6 s with a loss below the hard line is not broken (job may not start)",
      mine(fire(th2, sh2, [dict(gs[0])])) is None)
th3 = tactician()
sh3 = run(th3, 12, pos={"E1.6": (0, 37)}, gmen=lambda k: 60 - 2 * k)
check("... but with a hard loss (6+ men in 10 s) he leaves even then", mine(fire(th3, sh3, [dict(gs[0])])) is not None)

print("--- 4. hysteresis")
tH = tactician()
sH = run(tH, 12)
p1 = mine(fire(tH, sH))["to"]
sH2 = scene(12, {"A1.1": (0, -10), "E1.4": (3, 152)}, {"A1.1": {"men": 30}})
tH.tick = 12
tH.observe(sH2)
g2 = fire(tH, sH2, [normal((0, 30))])
check("next tick, he moved a little, a shooter shifted: the same point is kept (no flip-flop)",
      mine(g2) is not None and mine(g2)["to"] == p1, (p1, g2))
sH3 = scene(14, {"A1.1": (p1[0], p1[1]), "E1.4": (0, 150), "E1.5": (40, 155)}, {"A1.1": {"men": 30}})
tH.tick = 14
tH.observe(sH3)
g3 = fire(tH, sH3, [normal((0, p1[1]))])
check("out of range at the point and his normal group stays out: the normal group is left alone", mine(g3) is None, g3)
g4 = fire(tH, sH3, [normal((0, 100))])
check("out of range but his normal group walks him back into the range: he holds at the point", mine(g4) is not None, g4)
sH4 = scene(16, {"A1.1": (p1[0], p1[1])}, {"A1.1": {"men": 30}}, drop=("E1.4", "E1.5"))
tH.tick = 16
tH.observe(sH4)
g5 = fire(tH, sH4, [normal((0, 100))])
check("the shooters are gone: the job ends, he may come back", mine(g5) is None and tH._gefire["job"] is None, g5)

print("--- 5. settlements: the way goes through twai_vil5.way")
ts = tactician()
ss = run(ts, 12)
net = type("Net", (), {"nodes": {0: {"c": (0.0, -40.0)}, 1: {"c": (0.0, -120.0)}}})()
old_net, old_way = GF._net, V5.way
GF._net = lambda tac, g: net
V5.way = lambda tac, st, u, dst, **kw: {"how": "direct", "pts": [(0.0, 0.0), (0.0, -60.0), tuple(dst)]}
gs_ = fire(ts, ss)
GF._net, V5.way = old_net, old_way
ms = mine(gs_)
check("in a settlement the leave group carries the street way (waypoints) and ends at a street node",
      ms is not None and ms.get("waypoints") == [[0.0, -60.0]] and tuple(ms["to"]) in ((0.0, -40.0), (0.0, -120.0)), ms)

print("--- 6. the hooks and the full step")
src = open(os.path.join(MOD_CODE, "twai_tactics.py"), encoding="utf-8").read()
check("hooks in step (field, village, fort), siege_finish and siege_attack_finish, one line each",
      len(re.findall(r"GFR\.apply\(self, st, groups, foes", src)) == 3
      and "(siege defence)" in src and "(siege attack)" in src)
logs = []
tf1 = tactician(logs)
tf1.anchor, tf1.face = (0.0, -200.0), (0.0, 300.0)
seen = []
for k in range(13):
    stk = scene(k, None, {"A1.1": {"men": 60 - 2 * k}})
    tf1.step(stk)
    seen.append(any(g["name"] == "General leaves missile fire" for g in tf1.last_groups))
check("full step (field): after the damage the plan has the leave group, before it not", seen[-1] and not seen[0], seen)
GF.GE1_FIRE_ON = False
logs2 = []
tf2 = tactician(logs2)
tf2.anchor, tf2.face = (0.0, -200.0), (0.0, 300.0)
seen2 = []
for k in range(13):
    tf2.step(scene(k, None, {"A1.1": {"men": 60 - 2 * k}}))
    seen2.append(any(g["name"] == "General leaves missile fire" for g in tf2.last_groups))
GF.GE1_FIRE_ON = True
check("switch off: no leave group, no state, no GE1 genfire log", not any(seen2) and "_gefire" not in tf2.__dict__
      and not any("is hit by missile" in x for x in logs2), seen2)

print("--- 7. the siege paths")
for name, meth, extra in (("siege defence", "siege_finish", {"siege_def": lambda: True}),):
    tw = tactician()
    sw = run(tw, 12)
    for k, v in extra.items():
        setattr(tw, k, v)
    tw.siege_step = lambda st_, foes_, used_: [normal()]
    tw.siege_filter = lambda groups_, st_: groups_
    tw.fallback_override = lambda st_, foes_, groups_, used_: groups_   # no city model in this synthetic scene
    try:
        res = tw.siege_finish(sw, tw.foes(sw), [], set())
        names = [g["name"] for g in tw.last_groups] if getattr(tw, "last_groups", None) else []
        gnames = [g["name"] for g in (res[0] or {}).get("groups", [])] if res and res[0] else []
        check("%s: the general's group is replaced by the leave group (once, no halt duplicate)" % name,
              gnames.count("General leaves missile fire") == 1 and "General" not in gnames
              and sum("A1.1" in g["units"] for g in res[0]["groups"]) == 1, gnames)
    except Exception as ex:  # noqa: BLE001
        check("%s runs" % name, False, repr(ex))
tw2 = tactician()
sw2 = run(tw2, 12)
tw2.siege_att = lambda: True
tw2.siege_attack = type("SA", (), {"phase": "x", "step": lambda s, st_, foes_, used_: [normal()]})()
try:
    res = tw2.siege_attack_finish(sw2, tw2.foes(sw2), [], set())
    gn = [g["name"] for g in res[0]["groups"]] if res and res[0] else []
    check("siege attack: the general's group is replaced by the leave group (once, no halt duplicate)",
          gn.count("General leaves missile fire") == 1 and sum("A1.1" in g["units"] for g in res[0]["groups"]) == 1, gn)
except Exception as ex:  # noqa: BLE001
    check("siege attack runs", False, repr(ex))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
