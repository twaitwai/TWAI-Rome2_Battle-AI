"""test_twai_gh5.py - GH5 (game test 20261201_000321, twai_huntchain.py): the hunt on his general rides together.
Our general rides with a JG1 hunt and counts in its cover again (CAV2 had cut him out, JG1 never sent him), the
missile rider the GN1 forecast counts rides along, JG1 riders join our general's melee on his general, CMD4's keep
ratio counts own units in melee with the target, GW3 gates Claude's hammer route (a move) of the general.
Full-step guards drive Tactician.step with the switch on and off. Types and men of game test 151845 battle 2.
The forecast does not count a missile rider held by a plan task (it never comes).
Start: python twai_dev\\tests\\test_twai_gh5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_cavhold as CH
import twai_cmdcav as CMDC
import twai_genplus as GNP
import twai_huntchain as HC
import twai_javgeneral as JG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 Molosson Agema (our general), A1.4 Tarantinoi Hippeis, A1.5 Equites Campaniae (javelin riders); his general
# E1.1 Custodes, E1.5 Equites Campaniae, E1.6 Equites Samnitici Mercennarii, foot E1.2 to E1.4.
TYPES = {"A1.1": ("Gre_Royal_Cav", "cav", 74), "A1.2": ("Gre_Bronze_Shield_Pike", "inf", 185),
         "A1.3": ("Gre_Hoplites", "inf", 144), "A1.4": ("Gre_Tarantine_Cav", "cav", 77),
         "A1.5": ("AOR_9_Campanian_Cav", "cav", 52), "A1.6": ("Gre_Hoplites", "inf", 133),
         "A1.8": ("Gre_Tarantine_Colonist_Levies", "inf", 225),
         "E1.1": ("Rom_General", "cav", 73), "E1.2": ("Rom_Hastati", "inf", 103), "E1.3": ("Rom_Principes", "inf", 87),
         "E1.4": ("Rom_Hastati", "inf", 97), "E1.5": ("AOR_9_Campanian_Cav", "cav", 75),
         "E1.6": ("MERC_Sam_Hired_Riders", "cav", 51)}
B2 = {"A1.1": (84, 404), "A1.2": (30, 325), "A1.3": (15, 325), "A1.4": (-56, 406), "A1.5": (-88, 404),
      "A1.6": (52, 325), "A1.8": (-15, 373), "E1.1": (-38, -208), "E1.2": (-20, -207), "E1.3": (-7, -209),
      "E1.4": (10, -209), "E1.5": (30, -208), "E1.6": (49, -208)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.8": "line1",
         "A1.4": "hammer_left", "A1.5": "hammer_right"}
RIDE = dict(B2, **{"E1.1": (-60, 120), "A1.5": (-88, 330), "A1.1": (-40, 300)})   # he rode forward alone
MELEE = dict(RIDE, **{"A1.1": (-60, 138), "A1.5": (-75, 200)})                    # our general meets him
DUEL = dict(B2, **{"E1.1": (120, 380), "A1.5": (120, 300), "A1.1": (60, 420)})    # GN1: near his place


def unit(uid, x, z, **kw):
    typ, kind, men = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": 260.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": 40.0 if kind == "inf" else None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (-5.0, 330.0), (-5.0, -200.0)   # TWAI in the north, his army 540 m south
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.init_men = {k: v[2] for k, v in TYPES.items()}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def jrun(t, st, gen_group=None):
    """JG1 alone on the start groups; the groups after it."""
    a1, a5 = st["by_id"]["A1.1"], st["by_id"]["A1.5"]
    gs = [mv("Hammer left waits", "A1.4", -56.0, 406.0), mv("Hammer right waits", "A1.5", a5["x"], a5["z"]),
          gen_group or mv("General", "A1.1", a1["x"], a1["z"]),
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6", "A1.8"], "task": "halt"}]
    t.tick, t.notes = st["tick"], {}
    t.observe(st)
    JG.apply(t, st, gs, t.foes(st))
    return {u: g for g in gs for u in g["units"]}


def lines(logs, word):
    return [x for x in logs if word in x]


def steps(on, plan, phase=None, **kw):
    """Tactician.step over the scenes of plan [(tick, pos)]; (logs, [groups by unit per tick])."""
    HC.GH5_ON = on
    lo, out = [], []
    t = tactician(lo)
    for tick, pos in plan:
        if phase:
            t.phase = phase
        t.step(scene(tick, pos, **kw))
        out.append({u: g for g in t.last_groups for u in g["units"]})
    HC.GH5_ON = True
    return lo, out


__import__("twai_cavsweep").CS1_ON = False   # the scenes test the hunt chain alone (CS1 would sweep with the riders)
__import__("twai_gencover").CMD3G_ON = False   # CMD3 fix 15.12.: pinned off, the 3d control reproduces the old game bug (our general alone on E1.1); CMD3G sends A1.5 to cover him, which is the fix (tested in test_twai_cmd3_cover_1512)

print("--- 1. switch, values")
check("1a: GH5_ON on, GH5_JG1_LEASH on (owner 01.12.), GH5_FOOT_M 100 m, GH5_MATE_S 5 s", HC.GH5_ON is True
      and HC.GH5_JG1_LEASH is True and HC.GH5_FOOT_M == 100.0 and HC.GH5_MATE_S == 5)
HC.GH5_JG1_LEASH = False   # GH6 (01.12.) turned the leash on; the RIDE scenes lie 298 m out, they pin the old ride

print("--- 2. JG1: our general free, his general rode forward alone")
lo = []
g2 = jrun(tactician(lo), scene(51, RIDE))
hunt = lines(lo, "JG1: A1.5 hunts the general E1.1")
gg = g2["A1.1"]
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): the cover ratio of this scene is 2.0, the hunt stays, the log says "need 1.5"
check("2a: A1.5 hunts E1.1 with our general in the cover (need 1.5, owner 15.12.)", len(hunt) == 1 and "need 1.5" in hunt[0], lo)
check("2b: our general rides along: attack on E1.1 at a run, one GH5 line names the ride",
      gg["name"] == "JG1 hunt A1.1 E1.1 general" and gg["task"] == "attack" and gg["target"] == "E1.1"
      and gg["run"] is True and len(lines(lo, "GH5: our general A1.1 rides with the JG1 hunt of A1.5 on E1.1")) == 1,
      (gg, lo[-3:]))
HC.GH5_ON = False
lf = []
g2f = jrun(tactician(lf), scene(51, RIDE))
HC.GH5_ON = True
no = lines(lf, "JG1: no hunt (A1.5 on E1.1")
check("2d: switch off (CAV2 as in game test 000321, GL422): no hunt, A1.5 alone (need 1.5, ratio under 1.0), the "
      "general stays", len(no) == 1 and "need 1.5" in no[0] and g2f["A1.1"]["name"] == "General", lf)
ln = []
tn = tactician(ln)
g2n = jrun(tn, scene(51, dict(RIDE, **{"E1.2": (-60, 60)})))
check("2e: his foot E1.2 60 m from his general: our general does not ride, no hunt",
      tn._gh5["why"].startswith("his foot near him (E1.2") and g2n["A1.1"]["name"] == "General"
      and not lines(ln, "hunts the general"), (tn._gh5, ln[-2:]))
ld = []
td = tactician(ld)
td.directives = {"A1.1": {"action": "attack", "target": "E1.4"}}
jrun(td, scene(51, RIDE))
check("2f: our general with a Claude directive is not free (no ride)", td._gh5["why"] == "a directive"
      and not lines(ld, "GH5: our general"), td._gh5)
lb = []
jrun(tactician(lb), scene(51, B2))
nb = lines(lb, "JG1: no hunt (A1.5 on E1.1")
check("2g: B2 start (his general in his line): the old CAV2 verdict holds (need 1.5)", len(nb) == 1
      and "need 1.5" in nb[0], lb[-3:])
HC.GH5_JG1_LEASH = True
ll = []
tl = tactician(ll)
jrun(tl, scene(51, RIDE))
HC.GH5_JG1_LEASH = False
check("2h: GH5_JG1_LEASH on: E1.1 lies beyond GN2's radius, our general stays (GN2 line)",
      tl._gh5["why"] == "GN2 radius" and lines(ll, "GN2: GH5 ride on E1.1 refused"), (tl._gh5, ll[-3:]))

print("--- 3. full step: the ride, then our general in melee with him: A1.5 charges at his side")
plan3 = [(51, RIDE), (52, RIDE), (53, MELEE), (54, MELEE), (55, MELEE)]
lo3, g3 = steps(True, plan3)
check("3a: ticks 1 and 2: our general rides with A1.5's JG1 hunt on E1.1",
      all(g[k]["name"] == n for g in g3[:2] for k, n in (("A1.1", "JG1 hunt A1.1 E1.1 general"),
                                                           ("A1.5", "JG1 hunt A1.5 E1.1"))), [g["A1.1"]["name"] for g in g3])
m3 = g3[-1]["A1.5"]
check("3b: in melee: A1.5 charges E1.1 at our general's side (melee flag, tick 3 to 5)",
      all(g["A1.5"]["name"] == "General GN1 mate A1.5 E1.1" for g in g3[2:]) and m3.get("melee") is True
      and m3["target"] == "E1.1", [g["A1.5"]["name"] for g in g3])
check("3c: the ride end is logged with the mate", len(lines(lo3, "ends his ride with the JG1 hunt on E1.1 (in melee "
                                                                "with him, A1.5 rides along)")) == 1, lines(lo3, "GH5"))
lo3f, g3f = steps(False, plan3)
check("3d: switch off (the game bug, 22:03 to 22:14): our general fights E1.1, A1.5 stays in its role group",
      g3f[-1]["A1.1"]["name"] != "JG1 hunt A1.1 E1.1 general" and g3f[-1]["A1.5"]["name"] == "Hammer right waits"
      and not lines(lo3f, "GH5"), [(g["A1.1"]["name"], g["A1.5"]["name"]) for g in g3f])
lr = []
tr = tactician(lr)
for tick, pos in plan3:
    tr.step(scene(tick, pos))
tr.step(scene(56, MELEE, **{"E1.1": {"routing": True}}))
gr = {u: g for g in tr.last_groups for u in g["units"]}
check("3e: his general routs: the mate ends (logged), A1.5 leaves the mate group",
      lines(lr, "GH5: A1.5 stops riding with our general on E1.1 (E1.1 is dead, routs")
      and not gr["A1.5"]["name"].startswith(HC.MATE), (gr["A1.5"]["name"], lines(lr, "GH5")))

print("--- 4. full step: GN1 duel: the missile rider counted in the forecast rides along")
__import__("twai_genmass").GH2_ON = False   # GN1 alone (GH2's mass would take both riders)
DS = __import__("twai_detailstrike")
DS.DD2_ON = DS.DD2G_ON = False
plan4 = [(151 + k, DUEL) for k in range(4)]
lo4, g4 = steps(True, plan4, "engage", **{"A1.5": {"ammo": 0.0}})
check("4a: GN1 attacks E1.1 counting A1.5, GH5 orders A1.5 along (one line)",
      lines(lo4, "GN1: general A1.1 attacks the enemy general E1.1")
      and len(lines(lo4, "GH5: A1.5 rides with our general A1.1 on E1.1 (counted in the GN1 forecast")) == 1,
      lines(lo4, "GN1") + lines(lo4, "GH5"))
check("4b: A1.5 (javelins spent) charges E1.1 in melee every tick of the duel",
      all(g["A1.5"]["name"] == "General GN1 mate A1.5 E1.1" and g["A1.5"].get("melee") for g in g4)
      and all(g["A1.1"]["name"] == "General GN1 enemy general" for g in g4), [g["A1.5"]["name"] for g in g4])
lo4f, g4f = steps(False, plan4, "engage", **{"A1.5": {"ammo": 0.0}})
check("4c: switch off (game test GL595): the duel goes with A1.5 counted, nothing orders it along",
      lines(lo4f, "GN1: general A1.1 attacks the enemy general E1.1")
      and all(g["A1.5"]["name"] == "Hammer right waits" for g in g4f), [g["A1.5"]["name"] for g in g4f])
AC = __import__("twai_arbclaim")
_pt1 = AC.pt1_locked
AC.pt1_locked = lambda tac, uid, st=None: uid == "A1.5" or _pt1(tac, uid, st)   # A1.5 under "Plan: A1.5" (GL 462)
try:
    lo4p, g4p = steps(True, plan4, "engage", **{"A1.5": {"ammo": 0.0}})
finally:
    AC.pt1_locked = _pt1
fc4p = lines(lo4p, "GN1: forecast A1.1 vs E1.1")
check("4e: A1.5 held by a plan task (game 21:30): the forecast does not count it (logged), no mate",
      fc4p and "+A1.5" not in fc4p[0] and lines(lo4p, "GH5: the forecast does not count A1.5 (a plan task)")
      and all(not g["A1.5"]["name"].startswith(HC.MATE) for g in g4p), fc4p + lines(lo4p, "GH5"))
__import__("twai_genmass").GH2_ON = True
DS.DD2_ON = DS.DD2G_ON = True
t4 = tactician([])
st4 = scene(151, DUEL)
t4.observe(st4)
grp4, mel4 = HC._mate_group(t4, st4, st4["by_id"]["A1.5"], st4["by_id"]["E1.1"], st4["by_id"]["A1.1"])
check("4d: a mate with javelins shoots (keep range, skirmish kept) while our general is not yet in melee",
      not mel4 and grp4.get("keep_range_m") and not grp4.get("melee") and "A1.5" in st4.get("sv1_skirm", ()), grp4)

print("--- 5. CMD4 keep: own units in melee with the target count")
t5 = tactician([])
st5 = scene(200, dict(MELEE, **{"A1.5": (-80, 150)}))
t5.observe(st5)
ctx = CH.Ctx(t5, st5)
by = st5["by_id"]
mm = HC.melee_mates(ctx, [by["A1.5"]], by["E1.1"])
r_solo = CMDC.value(ctx, [by["A1.5"]], [by["E1.1"]])
r_with = CMDC.value(ctx, [by["A1.5"]] + mm, [by["E1.1"]])
keep = CMDC.CMD4_SOLO_R - CMDC.CMD4_KEEP_D
check("5a: our general in melee with E1.1 counts in the keep (game 22:02: solo 1.03 under 1.2 fell back); "
      "solo %.2f, with him %.2f" % (r_solo, r_with), [u["id"] for u in mm] == ["A1.1"] and r_solo < keep <= r_with,
      (mm, r_solo, r_with))
HC.GH5_ON = False
check("5b: switch off: nobody is added", HC.melee_mates(ctx, [by["A1.5"]], by["E1.1"]) == [])
HC.GH5_ON = True


def cmd4(on):
    """CMD4.apply on its running charge (mode gen) on E1.1, our general now in GE2's melee group (game 22:02)."""
    HC.GH5_ON = on
    lc = []
    t = tactician(lc)
    t.phase = "engage"
    st = scene(200, dict(MELEE, **{"A1.5": (-80, 150)}))
    t.tick, t.notes = 200, {}
    t.observe(st)
    t.__dict__["_cmd4"] = {"tick": 199, "state": "charge", "t0": 197, "was": True, "mode": "gen", "core": "A1.5",
                           "gen": "A1.1", "gen_out": None, "ids": ["A1.1", "A1.5"], "ans": [], "tgt": "E1.1",
                           "cnt": None, "err": False, "r": 2.5, "said": None}
    gs = [{"name": "General GE2 stays in melee", "units": ["A1.1"], "task": "attack", "target": "E1.1"},
          mv("Hammer right waits", "A1.5", -80.0, 150.0), mv("Hammer left waits", "A1.4", -56.0, 406.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6", "A1.8"], "task": "halt"}]
    CMDC.apply(t, st, gs, t.foes(st))
    HC.GH5_ON = True
    return t._cmd4["state"], lc


s5, l5 = cmd4(True)
s5f, l5f = cmd4(False)
check("5c: CMD4.apply (real caller): with GH5 the charge goes on while our general fights E1.1; switch off: the "
      "game's fall back (GL676 'ratio ... under 1.2')", s5 == "charge" and not lines(l5, "falls back")
      and s5f == "fall" and lines(l5f, "cavalry group falls back (ratio"), (s5, l5, s5f, l5f))

print("--- 6. GW3: Claude's hammer route (a move) of the general obeys the leash")
ROUTE = {"name": "Claude: A1.1", "units": ["A1.1"], "task": "move", "to": [-100.0, 200.0], "shape": "free",
         "positions": [{"unit": "A1.1", "x": -100.0, "z": 200.0}], "run": True}


def gw3(on, pos):
    HC.GH5_ON = on
    lg = []
    t = tactician(lg)
    t.phase = "engage"
    st = scene(300, pos)
    t.observe(st)
    t.directives = {"A1.1": {"action": "attack", "target": "E1.1", "until": 400}}
    gs = [dict(ROUTE, units=["A1.1"]), {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6", "A1.8"], "task": "halt"}]
    GNP.final(t, st, gs)
    HC.GH5_ON = True
    return lg, gs, t


lg6, gs6, t6 = gw3(True, dict(B2, **{"E1.1": (-60, 120)}))
check("6a: battle 3 (GL 2115 shape): E1.1 far beyond 100 m: the route is refused, our general rides back, the "
      "directive is dropped", gs6[0]["name"] == "General GW3 back" and "A1.1" not in t6.directives
      and lines(lg6, "GW3: Claude's attack E1.1 for the general refused"), (gs6[0]["name"], lg6[-3:]))
lg6f, gs6f, t6f = gw3(False, dict(B2, **{"E1.1": (-60, 120)}))
check("6b: switch off (game 00:34:30): the route goes on past the leash", gs6f[0]["name"] == "Claude: A1.1"
      and "A1.1" in t6f.directives, gs6f[0]["name"])
lg6n, gs6n, t6n = gw3(True, dict(B2, **{"E1.1": (60, 400)}))
check("6c: E1.1 within the radius: the route stays", gs6n[0]["name"] == "Claude: A1.1" and "A1.1" in t6n.directives,
      (gs6n[0]["name"], lg6n[-3:]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
