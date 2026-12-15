"""test_twai_ge2.py - GE2 (owner 18.11.): the general threatened by an enemy rider as fast as he or faster fights and
calls help rather than show his back (twai_genfight.py, hooks in twai_genescape). 3a foot reachable with 5 s margin:
ride behind it; 3b else counter-charge, alone at forecast >= 2.0, else helpers (cavalry first, never out of their own
melee); 3c in contact: stays in melee; 1 battle lost: withdraw wins; 4 worn last resort (all 5 conditions); point 5:
a lost battle withdraws every unit that is not surrounded, missile cavalry shoots to the map edge, nothing overrides it
(full step and executor). Siege unchanged. Synthetic scenes, types from twai_units.json, H1 is a stub.
Start: python test_twai_ge2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_forecast as FC
import twai_genescape as GE
import twai_genfight as GX
import twai_genplus as GNP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH, SWITCH1 = GX.GE2_ON, GE.GE1_ON   # the regression may run this file with the switches off: pinned on here
GX.GE2_ON = GE.GE1_ON = GNP.GN1_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Gal_Axewarriors", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
GEN = (60, -120)          # the general; enemies come from the north (+z)


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items()]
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
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left", "A1.6": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def esc(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return t.general_escape(st, st["by_id"]["A1.1"], t.foes(st))


def gg(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return next((x for x in t.general_groups(st, t.foes(st), t.with_role(st, "line1"), t.anchor, *t.axes(), set())
                 if "A1.1" in x["units"]), None)


def name(g):
    return (g or {}).get("name")


def run_in(t, rider, d0, others, men=120, ticks=3):
    """The rider runs straight at the general from d0 m north at its speed_run; esc() every tick; last group, scene."""
    v = DB.get(TYPES[rider][0]).get("speed_run")
    g = st = None
    for k in range(ticks):
        st = scene(k, dict(others, **{"A1.1": GEN + (75,), rider: (GEN[0], GEN[1] + d0 - v * k, men)}))
        g = esc(t, st)
    return g, st


# ---- 3a / 3b: an approaching rider faster than he (E1.6 light cavalry 7.5 m/s, general 6.5); foot A1.3 240 m south
FAR_FOOT = {"A1.3": (60, -360, 150)}
P = (60.0, -385.0)        # 25 m behind A1.3, away from the rider: his way 265 m = 40.8 s
t = tactician()
ok = [GX.closing(t, {"x": 60, "z": -120}, {"id": "E1.6", "type": TYPES["E1.6"][0]})]   # no history yet
for k in range(3):
    t.observe(scene(k, {"A1.1": GEN + (75,), "E1.6": (60 - 7.5 * k, 100, 120), "E1.1": (60, 100 - 6.5 * k, 75)}))
ok += [GX.closing(t, {"x": 60, "z": -120}, t.foes(scene(2, {"E1.6": (45, 100, 120)}))[0]),
       GX.closing(t, {"x": 60, "z": -120}, {"id": "E1.1", "type": TYPES["E1.1"][0], "x": 60, "z": 87})]
check("closing: no motion history no; a rider riding past (west) no; one running at him yes (Tactician.motion)",
      ok == [False, False, True], ok)
logs = []
t = tactician(logs)
g, st = run_in(t, "E1.6", 145 + 15, FAR_FOOT, ticks=3)
check("3a: E1.6 145 m off and closing, foot 240 m away reachable (41 s + 5 s <= 51 s): he rides behind A1.3 at a run",
      name(g) == "General escapes GE1" and g["run"] and math.hypot(g["to"][0] - P[0], g["to"][1] - P[1]) < 1.0
      and any("GE1: general A1.1 rides from E1.6" in x and "to own foot A1.3" in x for x in logs), (g, logs))
g3 = esc(t, scene(3, dict(FAR_FOOT, **{"A1.1": (60, -385, 75), "E1.6": (95, -345, 120)})))
h3 = GE.help_groups(t, scene(3, dict(FAR_FOOT, **{"A1.1": (60, -385, 75), "E1.6": (95, -345, 120)})),
                    [unit("E1.6", 95, -345, 120)], set())
check("3a kept at the foot: he stands behind A1.3, E1.6 53 m off and closing (margin under 5 s, but no catch on the "
      "way): he stays behind it, no counter-charge; A1.3 attacks E1.6 (GE1 help)",
      name(g3) == "General escapes GE1" and not any("counter-charges" in x for x in logs)
      and [x["name"] for x in h3] == ["Guard general GE1 A1.3"], (g3, h3, logs))
logs = []
t = tactician(logs)
g, st = run_in(t, "E1.6", 90 + 15, FAR_FOOT, ticks=3)
cc = [x for x in logs if x.startswith("GE1: A1.1 counter-charges E1.6 (chaser faster, foot not reachable in time:")]
check("3b: E1.6 90 m off: the foot is not reachable in time (46 vs 44 s): he counter-charges, an attack at a run, "
      "no move", name(g) == "General GE2 counter-charge" and g["task"] == "attack" and g["target"] == "E1.6"
      and g["run"] and g.get("cycle") is False and "46 vs 44 s" in (cc or [""])[0], (g, logs))
g2 = esc(t, scene(3, dict(FAR_FOOT, **{"A1.1": GEN + (75,), "E1.6": (60, 40, 120)})))
check("a counter-charge never turns back into a ride (the rider 160 m off again, foot reachable): still the attack",
      name(g2) == "General GE2 counter-charge", g2)


def run_gg(t, rider, d0, others, ticks=5):
    """As run_in, but through Tactician.general_groups (Z13z7 withdraw and endgame come first there)."""
    v = DB.get(TYPES[rider][0]).get("speed_run")
    out = []
    for k in range(ticks):
        out.append(gg(t, scene(k, dict(others, **{"A1.1": GEN + (75,), rider: (GEN[0], GEN[1] + d0 - v * k, 120)}))))
    return out


# GE2 fix 18.11. (owner: never the back to a faster rider unless lost): lone general (Z13z7: no own unit within 250 m,
# a rider that catches him within 150 m) and endgame cautious; E1.6 runs in from 175 m and is within 150 m at tick 4
LONE = {"A1.3": (60, -400, 150)}
lone = {}
for how in ("not lost", "lost"):
    logs = []
    t = tactician(logs)
    t.caps = {"withdraw"}
    t.verdict.lost = how == "lost"
    lone[how] = (run_gg(t, "E1.6", 175, LONE)[-1], logs, "A1.1" in t.withdrawn)
g, lg, wd = lone["not lost"]
gl, _, wdl = lone["lost"]
check("lone general (Z13z7) and the faster E1.6 closing, battle not lost: no withdraw, he counter-charges (no own foot "
      "within 250 m, logged); battle lost: he withdraws as before",
      name(g) == "General GE2 counter-charge" and not wd and any("no own foot within 250 m" in x for x in lg)
      and any("A1.1 does not leave (alone)" in x for x in lg) and (gl or {}).get("task") == "withdraw" and wdl,
      (g, gl, wd, wdl, [x for x in lg if "GE1" in x or "alone" in x]))
logs = []
t = tactician(logs)
eg = run_gg(t, "E1.6", 175, {"A1.3": (60, -420, 10), "E1.2": (-150, 300, 192)})
check("endgame cautious (only 10 own men left) and the faster E1.6 closing: GE2 decides (counter-charge), not the "
      "endgame cover move; before the rider closes: the endgame cover",
      t.endgame == "cautious" and name(eg[-1]) == "General GE2 counter-charge" and name(eg[0]) == "General endgame cover"
      and any("does not leave (endgame cautious)" in x for x in logs), ([name(x) for x in eg], t.endgame, logs))

# ---- 3c: in contact with a rider as fast as he or faster: he stays in the melee
logs = []
t = tactician(logs)
NEAR_FOOT = {"A1.3": (60, -250, 150)}
c0 = esc(t, scene(0, dict(NEAR_FOOT, **{"A1.1": GEN + (75,), "E1.6": (60, -105, 120)})))
c1 = esc(t, scene(1, dict(NEAR_FOOT, **{"A1.1": GEN + (75,), "E1.6": (60, -103, 120)})))
check("3c: E1.6 on him (15 m), spears 130 m off: he stays in melee (attack, no move a DG1 repeat could take), "
      "logged once, kept next tick", name(c0) == name(c1) == "General GE2 stays in melee" and c0["task"] == "attack"
      and sum("GE1: A1.1 stays in melee with E1.6 (chaser faster)" in x for x in logs) == 1, (c0, c1, logs))
t = tactician()
sl = esc(t, scene(0, {"A1.1": GEN + (75,), "E1.3": (60, -110, 214)}))
check("2: slower levies E1.3 on him: the old Z13z10 leg, as GE1", name(sl) == "General escapes", sl)

# ---- 3b forecast: alone at >= 2.0, else helpers (cavalry first, never out of their own melee)
logs = []
t = tactician(logs)
HELP = {"A1.6": (-60, -120, 75), "A1.3": (60, -160, 150), "A1.4": (160, -140, 120), "E1.3": (175, -140, 214)}
s1 = scene(0, dict(HELP, **{"A1.1": GEN + (75,), "E1.6": (60, -105, 20)}))
d = esc(t, s1)
r1 = GX.ratio(t, s1, s1["by_id"]["A1.1"], s1["by_id"]["E1.6"], t.foes(s1), t.own(s1))
check("solo: E1.6 with 20 men, forecast %.1f >= 2.0 (FC_ALONE_R): he fights alone, no helper called, no help group"
      % r1, r1 >= FC.FC_ALONE_R and GE.job(t)["helpers"] == [] and any("GE1: duel A1.1 vs E1.6 alone (ratio" in x
                                                                          for x in logs)
      and GE.help_groups(t, s1, t.foes(s1), set()) == [] and name(d) == "General GE2 stays in melee", (r1, logs))
logs = []
t = tactician(logs)
s2 = scene(0, dict(HELP, **{"A1.1": GEN + (75,), "E1.1": (60, -105, 75)}))
d = esc(t, s2)
r2 = GX.ratio(t, s2, s2["by_id"]["A1.1"], s2["by_id"]["E1.1"], t.foes(s2), t.own(s2))
hs = GE.job(t)["helpers"]
check("help: E1.1 royal cavalry, alone %.1f < 2.0: helpers at once, the free cavalry A1.6 first, logged" % r2,
      r2 < FC.FC_ALONE_R and hs and hs[0] == "A1.6" and any("GE1: calls A1.6 to the fight" in x for x in logs)
      and not any("alone" in x for x in logs), (r2, hs, logs))
check("help: the axemen A1.4 are in their own melee with E1.3: never called", "A1.4" not in hs, hs)
used = set()
hg = GE.help_groups(t, scene(1, dict(HELP, **{"A1.1": GEN + (75,), "E1.1": (60, -105, 75)})), t.foes(s2), used)
check("help: next tick the helpers attack E1.1 ('Guard general GE2', at a run) and are used",
      hg and hg[0]["name"] == "Guard general GE2 A1.6" and hg[0]["target"] == "E1.1" and hg[0]["task"] == "attack"
      and "A1.6" in used, hg)

# ---- 1. battle lost: GE2 steps aside (withdraw rules, GE1 as before)
lost = []
for how in ("hopeless", "verdict", "withdrawn"):
    t = tactician()
    if how == "hopeless":
        t.hopeless = True
    elif how == "verdict":
        t.verdict.lost = True
    else:
        t.withdrawn.add("A1.1")
    lost.append(name(esc(t, scene(0, dict(NEAR_FOOT, **{"A1.1": GEN + (75,), "E1.6": (60, -105, 120)})))))
check("battle lost (hopeless, verdict lost, withdrawn): no GE2 fight, GE1's ride as before",
      lost == ["General escapes GE1"] * 3, lost)

# ---- switch off: today's GE1
GX.GE2_ON = False
t = tactician()
off = esc(t, scene(0, dict(NEAR_FOOT, **{"A1.1": GEN + (75,), "E1.6": (60, -105, 120)})))
t = tactician()
off2, _ = run_in(t, "E1.6", 105, FAR_FOOT, ticks=3)
GX.GE2_ON = True
check("GE2 off: contact means GE1's ride behind A1.3 again; an approaching rider starts nothing (GE1)",
      name(off) == "General escapes GE1" and off2 is None, (off, off2))

# ---- siege unchanged
sg = {}
for on in (True, False):
    GX.GE2_ON = on
    t = tactician()
    t.siege_def = lambda: True
    a = esc(t, scene(0, dict(NEAR_FOOT, **{"A1.1": GEN + (75,), "E1.6": (60, -105, 120)})))
    b, _ = run_in(t, "E1.6", 105, FAR_FOOT, ticks=3)
    sg[on] = (a, b, GE.job(t))
GX.GE2_ON = True
check("siege defence: general_escape identical with GE2 on and off (old 30 m leg, no job)",
      sg[True] == sg[False] and name(sg[True][0]) == "General escapes" and sg[True][2] is None, sg)

# ---- 4. worn general: last resort strike only when all 5 hold
# A1.3 fights the levies E1.3 that stand on its right flank; the general 80 m off, at H1 level 4 (worn)
LR = {"A1.1": GEN + (75,), "A1.3": (60, -200, 150), "E1.3": (85, -200, 214), "E1.1": (-300, 400, 75)}


def lr(levels=4, verdict=("critical", 45.0), pos=None, logs=None):
    t = tactician(logs, {"A1.1": levels})
    t.verdict.level, t.verdict.ind = verdict[0], {"balance": verdict[1]}
    st = scene(0, dict(LR, **(pos or {})))
    return gg(t, st), t


logs = []
g, t = lr(logs=logs)
check("last resort: worn (level 4), verdict critical, no other unit in time, forecast >= 1.5 and escape ok, E1.3 in "
      "the flank of A1.3: he strikes into its rear, logged with the reasons",
      name(g) == "General GE2 last resort" and g["target"] == "E1.3" and g["attack_from"] == "rear"
      and any(x.startswith("GE1: last resort A1.1 on E1.3 (worn: level 4") and "flank or rear of A1.3" in x
              for x in logs), (g, logs))
g2, _ = lr(verdict=("behind", 38.0))
check("last resort: balance 38 % <= 40 (not critical) is enough for (1)", name(g2) == "General GE2 last resort", g2)
ref = {"(1) verdict even, balance 55": lr(verdict=("even", 55.0))[0],
       "(2) free cavalry A1.6 reaches E1.3 in time": lr(pos={"A1.6": (60, -150, 75)})[0],
       "(4) H1 level 5": lr(levels=5)[0],
       "(5) E1.3 in front of A1.3": lr(pos={"E1.3": (60, -176, 214)})[0],
       "(3) forecast: pikes and a rider next to E1.3": lr(pos={"E1.2": (90, -180, 192), "E1.6": (110, -200, 120)})[0]}
check("last resort refused when a single condition fails: %s" % ", ".join(ref),
      not any(name(v) == "General GE2 last resort" for v in ref.values()), {k: name(v) for k, v in ref.items()})
g3, _ = lr(levels=2)
check("not worn (level 2): no last resort group (GN1 / SU1 rules as before)", name(g3) != "General GE2 last resort", g3)

# ---- point 5: lost battle, full step and executor: withdraw for all not surrounded, missile cavalry shoots to the edge
HA = "3c_Ala_Alani_Horse_Skirmishers"
TYPES["A1.7"] = (HA, "cav")
TYPES["E1.4"] = ("Syr_Greek_Levies", "inf")
CAPS = {"withdraw", "skirmish", "rout", "fire"}


def lost_step(t, k, ha):
    st = scene(k, {"A1.1": GEN + (75,), "A1.4": (300, -300, 120), "A1.7": ha, "E1.6": (60, -105, 120),
                   "E1.4": (-300, 15, 200), "E1.3": (400, 500, 214)},
               {"A1.7": {"ammo": 300.0, "range": 85.0}})
    st["caps"] = set(CAPS)
    plan, ab = t.step(st)
    return st, (plan or {}).get("groups") or t.last_groups, ab


logs = []
t = tactician(logs)
t.roles["A1.7"] = "missile"
t.hopeless = True
st, gs, ab = lost_step(t, 10, (-300, -60, 60))
by = {g["units"][0]: g for g in gs}
hc = by.get("A1.7") or {}
check("lost battle, full step: the general (a faster rider on him) and the foot A1.4 withdraw; GE2 does not keep him",
      by.get("A1.1", {}).get("task") == "withdraw" and by.get("A1.4", {}).get("task") == "withdraw"
      and not any("GE2" in (g.get("name") or "") for g in gs), {u: (g.get("name"), g.get("task")) for u, g in by.items()})
check("lost battle: the javelin cavalry A1.7 shoots at E1.4 in range in skirmish mode (keep_range, skirmish line out)",
      hc.get("name") == "Hopeless cav A1.7" and hc.get("task") == "attack" and hc.get("keep_range_m")
      and "o=A1.7,skirmish,1" in ab, (hc, ab))
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": gs}, st)
lines = []
for k in range(10, 14):
    s = scene(k, {"A1.1": GEN + (75,), "A1.4": (300, -300, 120), "A1.7": (-300, -60, 60), "E1.4": (-300, 15, 200)},
              {"A1.7": {"ammo": 300.0, "range": 85.0}})
    s["caps"], s["pa1_field"] = set(CAPS), True
    lines += ex.order_lines(s, ex.step(s))
mine = [x for x in lines if x.startswith("o=A1.7,")]
check("executor (SK1, HC1, PA1): E1.4 75 m off (beyond its keep range, database range 85 m, owner 12.12.): the hopeless cavalry gets its attack, never "
      "a skirmish off line, no rewrite to a move",
      any(",attack," in x or ",fire" in x for x in mine) and not any("skirmish,0" in x for x in lines)
      and not any(",move," in x for x in mine), mine)
print("      executor lines A1.7: %s" % mine)
st2, gs2, _ = lost_step(t, 20, (-300, 960, 60))
w = next((g for g in gs2 if "A1.7" in g["units"]), {})
check("lost battle: at the map edge (|z| >= 950) the javelin cavalry withdraws",
      w.get("task") == "withdraw" and any("Hopeless: missile cavalry A1.7 routs (at the map edge)" in x for x in logs),
      (w, [x for x in logs if "Hopeless" in x]))
check("no GE1 / GE2 error in any scene", not any("error" in x for x in logs), [x for x in logs if "error" in x])

GX.GE2_ON, GE.GE1_ON = SWITCH, SWITCH1
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
