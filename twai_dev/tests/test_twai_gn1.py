"""test_twai_gn1.py: GN1, the general's 2 against 1, enemy general duel, router hunt, reach and the pike rule
(twai_genplus.py, hooks in Tactician.general_groups, directive_groups and step, twai_genstrike, twai_support,
twai_cavcycle, twai_patharound). Scenes of the game 17.11., battle 3 from 00:13:33 (positions in metres, types from
twai_units.json). H1 is a stub here. Start: python test_twai_gn1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old forecast bar FC_GO_R 1.2 / FC_ALONE_R 2.0; the live KU1 bars are tested in test_twai_ku1_live_1512
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: measures the old cost forecast ratios (re-baseline in STR1b)
import json
import os

import twai_cavcycle as CC
import twai_forecast as FC
import twai_genplus as GNP
import twai_genradius as GR
import twai_genstrike as GS
import twai_patharound as PA
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = GNP.GN1_ON       # the regression may run this file with the switch off: the package checks pin it on
GNP.GN1_ON = True
SWITCH_GN2 = GR.GN2_ON
# old GN1/SU1 reach, GN2 (owner 21.11.) limits it: this whole file tests the old reach, test_twai_gn2 the limit
GR.GN2_ON = False
SWITCH_GN1F, GNP.GN1F_ON = GNP.GN1F_ON, False   # pin 06.12. (GN1f): this file tests the old rear run-up on a pinned target; test_twai_gn1f the straight-in
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"),
         "E1.6": ("Gre_Light_Cav", "cav"), "A1.6": ("Rom_Equites", "cav")}
# far apart: nothing near the general (60, -120) but what a scene moves in
BASE = {"A1.1": (60, -120, 75), "A1.2": (-150, -20, 150), "A1.3": (-220, -20, 150), "A1.5": (-300, -100, 75),
        "E1.1": (-300, 200, 75), "E1.2": (-150, 0, 192), "E1.3": (-220, 0, 214), "E1.4": (-400, 300, 132)}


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
    def __init__(self, scores=None):
        self.scores = scores or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs=None, scores=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores)
    return t


def gen(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return GNP.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))


def gg(t, st):
    """The whole general_groups of one tick: the general's group (old paths included)."""
    t.tick = st["tick"]
    t.observe(st)
    return next((x for x in t.general_groups(st, t.foes(st), t.with_role(st, "line1"), t.anchor, *t.axes(), set())
                 if "A1.1" in x["units"]), None)


def name(g):
    return (g or {}).get("name")


# ---- H5: the strike target is no free cavalry near itself (00:19:03 "over (free enemy cavalry near)")
st = scene(0, {"E1.1": (60, -40, 75)})
t = tactician()
fc = [len(GS.free_cav_near(t, (60.0, -40.0), t.foes(st), t.own(st), GNP.skip_id("E1.1"))), 0]
GNP.GN1_ON = False
fc[1] = len(GS.free_cav_near(t, (60.0, -40.0), t.foes(st), t.own(st), GNP.skip_id("E1.1")))
GNP.GN1_ON = True
logs = []
t = tactician(logs, {"E1.1": 60})
s = GS.state(t)
s.mode, s.tid, s.since, s.hit, s.last = "strike", "E1.1", 0, None, 0
t.gen_strike = ("E1.1", 0)
st = scene(5, {"E1.1": (60, -40, 75)})
t.tick = 5
got = GS.target(t, st, st["by_id"]["A1.1"], t.foes(st), t.own(st))
check("H5: the target E1.1 is no free enemy cavalry near itself (switch off: counted); the strike goes on 5 s later",
      fc == [0, 1] and got is not None and got is not GS.PASS and got["id"] == "E1.1", (fc, got, logs))

# ---- (a) the enemy general
logs = []
g1 = gen(tactician(logs), scene(0, {"E1.1": (60, -60, 30)}))
g2 = gen(tactician(), scene(0, {"E1.1": (60, -60, 75)}))
g2b = gen(tactician(), scene(0, {"E1.1": (60, -60, 30), "E1.3": (75, -60, 214)}))
check("duel: E1.1 at 30 men (ratio 2.5) is attacked (logged); not at 75 men (ratio 0.99 < 1.2), not with the levies "
      "E1.3 free beside him (H5 safety)", name(g1) == "General GN1 enemy general" and g1["target"] == "E1.1"
      and any(x.startswith("GN1: general A1.1 attacks the enemy general E1.1 (ratio 2.5") for x in logs)
      and g2 is None and g2b is None, (g1, g2, g2b, logs))
logs = []
g3 = [gen(tactician(), scene(0, {"E1.1": (60, -60, 50)})), gen(tactician(), scene(0, {"E1.1": (60, -100, 50)})),
      gen(tactician(logs), scene(0, {"E1.1": (60, -60, 100), "A1.2": (60, -45, 150)}))]
check("one against one: E1.1 at 50 men (alone 1.5 < 2.0) no; on the general (under attack) yes; at full strength in "
      "melee with A1.2 (1.3 >= 1.2) from the rear", g3[0] is None and name(g3[1]) == "General GN1 enemy general"
      and name(g3[2]) == "General GN1 enemy general" and g3[2].get("attack_from") == "rear", (g3, logs))

# ---- (b) 2 against 1 (00:16:57: A1.5 on the pikes E1.2, F5 keeps it in, E1.1 21 m away)
B = {"A1.5": (60, -40, 75), "E1.2": (60, -25, 192), "E1.1": (80, -40, 50)}
logs = []
g4 = gen(tactician(logs), scene(0, B))
check("2 against 1: the general joins A1.5 against the enemy rider E1.1 (forecast ratio >= 1.2, logged)",
      name(g4) == "General GN1 2 against 1" and g4["target"] == "E1.1" and g4.get("cycle") is False
      and any(x.startswith("GN1: general joins A1.5 against E1.1 (2 against 1, ratio") for x in logs), (g4, logs))
g5 = gen(tactician(), scene(0, dict(B, **{"A1.5": (60, -40, 30), "E1.1": (80, -40, 75), "E1.6": (95, -40, 120)})))
check("2 against 1: a second enemy rider E1.6 beside E1.1 (ratio 0.7): he does not join on E1.1",
      name(g5) != "General GN1 2 against 1", g5)
mate = []
for men in (75, 50):
    logs = []
    t = tactician(logs)
    for k in range(0, 8):
        mate.append(name(gen(t, scene(k, dict(B, **{"E1.1": (80, -40, men)}, **({"A1.5": (60, 60, 75)} if k else {})),
                                      drop=("E1.2",)))))   # no pikes; from k = 1 A1.5 rides off
    mate.append(any("A1.5 left E1.1" in x for x in logs) if men == 75 else any("stays on E1.1 alone" in x for x in logs))
check("2 against 1: A1.5 leaves E1.1: 5 s later the general goes too (alone 0.99), or stays alone at ratio 1.5",
      mate[5] == mate[13] == mate[14] == mate[15] == "General GN1 2 against 1" and mate[6] is None and mate[8]
      and mate[17], mate)


# ---- (e) F5 with enemy cavalry near: on pikes SP2's 5 s win, the rider leaves away from E1.1
def f5(on):
    GNP.GN1_ON = on
    sr, CC.SR.SR1_ON = CC.SR.SR1_ON, False   # SR1 pinned off: this check pins SP2's 5 s on free pikes (SR1: at once)
    t, out = tactician(), []
    for k in range(0, 8):
        st = scene(k, B)
        t.tick = k
        t.observe(st)
        grp = [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True}]
        CC.apply(t, st, grp, t.foes(st))
        out.append(next(g for g in grp if "A1.5" in g["units"]))
    GNP.GN1_ON, CC.SR.SR1_ON = True, sr
    return out


on, off = f5(True), f5(False)
to = on[-1].get("to") or [0, 0]
far = ((to[0] - 80) ** 2 + (to[1] + 40) ** 2) ** 0.5 > 40 and ((to[0] - 60) ** 2 + (to[1] + 25) ** 2) ** 0.5 > 40
check("F5 + SP2: A1.5 on the pikes E1.2 with E1.1 20 m away leaves after 5 s, away from E1.1 and the pikes (switch "
      "off: stays in the melee)", on[3]["name"] == "Hammer A1.5" and on[-1]["name"] == "F5 out A1.5" and far
      and all(g["name"] == "Hammer A1.5" for g in off), ([g["name"] for g in on], to, [g["name"] for g in off]))

# ---- forecast before a long fight (owner 18.11.)
logs = []
t = tactician(logs)
st = scene(0, dict(B, **{"A1.6": (80, -180, 75), "E1.3": (80, -130, 214), "A1.1": (0, -60, 75)}), drop=("E1.2",))
t.observe(st)
FC.decide(t, st, st["by_id"]["A1.1"], st["by_id"]["E1.1"], t.foes(st), t.own(st), ("A1.5",))
p6 = FC.path(st["by_id"]["A1.6"], st["by_id"]["E1.1"], t.foes(st))
check("forecast: the free rider A1.6 joins in %.0f s on a dogleg round the levies E1.3 (%.0f m, straight 140 m)"
      % (p6 / 7.0, p6), p6 > 160 and any("(+A1.6 in %.0f s)" % (p6 / 7.0) in x for x in logs), (p6, logs))
# PK2 18.11.: far-side weight. Enemies beyond the target (seen from the rider) weigh 0.3 in the enemy sum (owner).
logs, logs2 = [], []
gr = [gen(tactician(), scene(0, {"E1.4": (60, 0, 132)}, {"E1.4": {"routing": True}})),
      gen(tactician(logs), scene(0, {"E1.4": (60, 0, 132), "E1.3": (60, 75, 214)}, {"E1.4": {"routing": True}})),
      gen(tactician(logs2), scene(0, {"E1.4": (60, 0, 132), "E1.3": (135, 0, 270)}, {"E1.4": {"routing": True}}))]
check("forecast: the levies E1.3 reach the router E1.4 in 23 s: from its far side they weigh 0.3, the hunt stays a "
      "go (2.8); from its side they turn the hunt (alone 3.7) into a no",
      name(gr[0]) == "General GN1 hunt" and name(gr[1]) == "General GN1 hunt" and gr[2] is None
      and any("(+E1.3 in 23 s), ratio 2.8, escape ok: go" in x for x in logs)
      and any("(+E1.3 in" in x and ": no" in x for x in logs2), (gr, logs, logs2))
logs = []
ge = gen(tactician(logs), scene(0, dict(B, **{"E1.6": (80, 110, 75)}), drop=("E1.2",)))
check("forecast: faster enemy riders E1.6 arrive in 24 s, before he could ride out: no escape, no 2 against 1 "
      "(far side: ratio 2.4, was 1.6)",
      ge is None and any("(+E1.6 in 24 s), ratio 2.4, escape no: no" in x for x in logs), (ge, logs))


co = []
for pos, why in (((95, -40, 120), "time"), ((75, -40, 120), "time"), ((75, -40, 120), "spears")):
    # GE1 18.11.: the forecast now counts the own general as a joiner; he is left out so A1.5 stays alone here
    st = scene(0, {"A1.5": (60, -40, 30), "E1.6": pos}, drop=("E1.2", "A1.1"))
    t = tactician()
    t.observe(st)
    co.append(GNP.counter_ok(t, st, {"why": why}, st["by_id"]["A1.5"], st["by_id"]["E1.6"], t.foes(st), t.own(st)))
check("F5 turn on enemy riders: weak A1.5 does not turn on E1.6 35 m away (forecast no), does when it is hit, never "
      "on the ride off the spears", co == [False, True, False], co)


def flank(on):
    GNP.GN1_ON, t, out = on, tactician(), []
    for k in range(0, 8):
        t.step(scene(k, {"A1.5": (-40, -60, 75), "E1.2": (-150, 0, 192), "A1.2": (-150, -20, 150)}))
        out.append(json.dumps(next((g for g in t.last_groups if "A1.5" in g["units"]), None), sort_keys=True))
    GNP.GN1_ON = True
    return out


calls = []
FC.decide, fc0 = (lambda *a, **k: calls.append(k.get("who", "GN1")) or fc0(*a, **k)), FC.decide
fl = (flank(True), flank(False))
FC.decide = fc0
check("flanking untouched: the hammer A1.5 on the pikes E1.2 gets the same orders with GN1 on and off, no forecast "
      "outside GN1", fl[0] == fl[1] and "F5" not in calls, (fl, calls))

# ---- (c) reach: no PA1 detour round own units; out of reach only for a faster fleeing target


class Ex:
    def __init__(self):
        self.status = {}


# PA1 18.11.: crossing beyond 90 m (own units far from every enemy are crossed): A1.2 stands 80 m from E1.3, so it blocks
st = scene(0, {"A1.1": (0, -200, 75), "A1.2": (0, -80, 150), "E1.3": (0, 0, 214)})
st["pa1_field"] = True
u, m = st["by_id"]["A1.1"], {"group": {"name": "General SU1 rear strike", "units": ["A1.1"]}}
r0 = PA.route(Ex(), u, m, (0.0, 0.0), "E1.3", st, [x for x in st["units"] if x["side"] == "E"])
st["gn1_through"] = {"A1.1"}
r1 = PA.route(Ex(), u, m, (0.0, 0.0), "E1.3", st, [x for x in st["units"] if x["side"] == "E"])
st2, st3, keep = scene(0), scene(0), GNP.GN1_THROUGH
grp3 = [{"name": "General SU1 rear strike", "units": ["A1.1"], "task": "attack", "target": "E1.3"}]
GNP.final(tactician(), st3, grp3)
GNP.GN1_THROUGH = True
GNP.final(tactician(), st2, grp3)
GNP.GN1_THROUGH = keep
check("PA1: with GN1_THROUGH (off by default) the striking general rides through own A1.2; without the flag he goes "
      "round it", st2.get("gn1_through") == {"A1.1"} and not st3.get("gn1_through") and
      r0 is not None and r1 is None, (r0, r1))


def reach(typ, steps, hit_at=None, hit_s=None):
    t, out = tactician(), []
    TYPES["E1.6"] = (typ, "cav")
    job = {"foe": "E1.6", "t0": 0}
    for k in range(0, steps + 1):
        z = -100 + (10 if hit_at is not None and k >= hit_at else 40 + 3 * k)
        st = scene(k, {"A1.1": (0, -100, 75), "E1.6": (0, z, 75)})
        out.append(GNP.reach_lost(t, st["by_id"]["A1.1"], st["by_id"]["E1.6"], job, k, hit_s))
    TYPES["E1.6"] = ("Gre_Light_Cav", "cav")
    return out


fast, slow, hit = reach("Gre_Light_Cav", 12), reach("Gre_Royal_Cav", 31), reach("Gre_Royal_Cav", 31, hit_at=5)
su1 = reach("Gre_Royal_Cav", 16, hit_at=5, hit_s=GNP.GN1_SU1_HIT_S)
check("reach: a faster rider seen fleeing for 10 s is out of reach (not at 9 s)", fast[11] and not fast[10], fast)
check("reach: an equal rider fleeing is out of reach only after 30 s without impact; after an impact never (GN1 "
      "job), an SU1 strike ends 10 s after it", not any(slow[:30]) and slow[30] and not any(hit)
      and su1[15] and not su1[14], (slow, hit, su1))

# ---- (d) hunt routers
H = {"E1.4": (60, 0, 60)}
logs = []
g6 = gen(tactician(logs), scene(0, H, {"E1.4": {"routing": True}}))
check("hunt: the lone router E1.4 (far from the fight) is hunted (logged with its distance)",
      name(g6) == "General GN1 hunt" and g6.get("pursue") is True
      and any(x.startswith("GN1: general hunts the routing E1.4 (") for x in logs), (g6, logs))
g7 = gen(tactician(), scene(0, dict(H, **{"E1.6": (60, 120, 75)}), {"E1.4": {"routing": True}}))
g8 = gen(tactician(), scene(0, dict(H, **{"E1.3": (60, 50, 214)}), {"E1.4": {"routing": True}}))
TYPES["E1.6"] = ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")
g9 = gg(tactician(), scene(0, {"E1.3": (-60, 0, 100), "E1.6": (-60, 80, 132)}, {"E1.3": {"routing": True}}))
TYPES["E1.6"] = ("Gre_Light_Cav", "cav")
check("hunt: none with free enemy cavalry 120 m from the router, a fighting enemy 50 m from it, or inside enemy "
      "missile range (nor the old 'General pursues')", g7 is None and g8 is None
      and name(g9) not in ("General GN1 hunt", "General pursues"), (g7, g8, g9))
t = tactician()
t.su1 = SU.Support()
t.su1.tick, t.su1.late = 0, {"A1.3": {"u": None}}
check("hunt: no hunt while an SU1 spot is late (cover first)", gen(t, scene(0, H, {"E1.4": {"routing": True}})) is None)
logs = []
t = tactician(logs)
gen(t, scene(0, H, {"E1.4": {"routing": True}}))
gen(t, scene(1, H, {"E1.4": {"routing": True}}))
ga = gen(t, scene(2, dict(H, **B), {"E1.4": {"routing": True}}))
g10 = gen(tactician(), scene(0, dict(H, **{"E1.1": (60, -60, 30)}), {"E1.4": {"routing": True}}))
check("priority: a running hunt gives way to 2 against 1 on cavalry; the enemy general comes before the hunt",
      name(ga) == "General GN1 2 against 1" and any("hunt over (2 against 1 comes first)" in x for x in logs)
      and name(g10) == "General GN1 enemy general", (ga, g10, logs))
logs = []
t = tactician(logs)
for k in range(0, 42):
    gen(t, scene(k, H, {"E1.4": {"routing": True}}))
check("hunt: ends after 40 s, then he rides back (no old pursuit either)", "GN1: general hunt over (40 s)" in logs
      and name(gg(t, scene(42, H, {"E1.4": {"routing": True}}))) not in ("General GN1 hunt", "General pursues"), logs[-3:])
logs = []
t = tactician(logs)
gen(t, scene(0, {"E1.1": (60, -60, 30)}))
g11 = [gen(t, scene(1, {"E1.1": (60, -60, 30), "E1.4": (75, -120, 132)}))]
g11 += [gen(t, scene(k, {"E1.1": (60, -60, 30)})) for k in (20, 31)]
check("duel: another enemy (E1.4) on the general ends the job (old escape takes over), 30 s rest before a new one",
      g11[0] is None and g11[1] is None and name(g11[2]) == "General GN1 enemy general"
      and "GN1: general ends his strike on E1.1 (another enemy is on him)" in logs, (g11, logs))

# ---- (f) the general and pikes (battle 2: directive "A1.1 attack E1.2")
logs = []
t = tactician(logs)
st = scene(0, {"E1.2": (60, -40, 192)})
t.observe(st)
t.directives = {"A1.1": ({"action": "attack", "target": "E1.2"}, 45, 0)}
dg = t.directive_groups(st, t.foes(st), set())
check("directive A1.1 on the free pikes E1.2: refused, dropped, logged and told to Claude",
      not dg and "A1.1" not in t.directives and "GN1: directive A1.1 on pikes E1.2 refused (not pinned)" in logs
      and any("not on pikes unless pinned" in x for x in t.ask_reasons), (dg, logs, t.ask_reasons))
t = tactician()
st = scene(0, {"E1.2": (60, -40, 192), "A1.2": (60, -20, 150)})
t.observe(st)
t.directives = {"A1.1": ({"action": "attack", "target": "E1.2"}, 45, 0)}
dg = t.directive_groups(st, t.foes(st), set())
grp = [{"name": "Hammer A1.1", "units": ["A1.1"], "task": "attack", "target": "E1.2"}]
st2 = scene(0, {"E1.2": (60, -40, 192)})
GNP.final(t, st2, grp)
check("pinned pikes (A1.2 in melee): the directive stays; a hammer on free pikes becomes 'General GN1 back'",
      dg and "A1.1" in t.directives and grp[0]["name"] == "General GN1 back" and grp[0]["task"] == "move", (dg, grp))

# ---- switch off: identical old paths
GNP.GN1_ON = False
logs = []
t = tactician(logs)
st = scene(0, dict(B, **{"E1.4": (60, 0, 60)}), {"E1.4": {"routing": True}})
t.observe(st)
off = [GNP.general_group(t, st, st["by_id"]["A1.1"], t.foes(st)), GNP.skip_id("E1.1"),
       GNP.pike_refused(t, st, st["by_id"]["A1.1"], st["by_id"]["E1.2"])]
for k in range(0, 4):
    t.step(scene(k, B))
check("switch off: no GN1 group, no tac.gn1, no GN1 line, hooks return the old values",
      off == [None, None, False] and "gn1" not in t.__dict__ and not any("GN1" in x for x in logs)
      and not any("GN1" in g["name"] for g in t.last_groups), (off, [g["name"] for g in t.last_groups]))
GNP.GN1_ON = True
logs = []
t = tactician(logs)
t.h1 = None
for k in range(0, 4):
    t.step(scene(k, dict(B, **{"E1.4": (60, 0, 60)}), {"E1.4": {"routing": True}, "A1.1": {"bearing": None}}))
check("full step with the switch on and no tac.h1: no error", not any("GN1: error" in x for x in logs),
      [x for x in logs if "error" in x])

GNP.GN1_ON = SWITCH
GR.GN2_ON = SWITCH_GN2
GNP.GN1F_ON = SWITCH_GN1F
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
