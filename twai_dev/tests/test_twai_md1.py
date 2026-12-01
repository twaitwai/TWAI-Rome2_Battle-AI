"""test_twai_md1.py - game test 20261119_100650 (owner 19.11.): (1) SV2 fix: enemy cavalry within reach is evaded
without a closing rate, also during SK1's fire attack (twai_skirmintent.ring); (2) MD1: the missile duel is judged by
losses relative to the men at the duel start, a stronger shooter is avoided (twai_missileduel.py, hooks in
twai_skirmevade._apply and twai_plancheck.failed). Replay of battle 2 at 10:20:50 (tick 104): A1.5 Equites Campaniae
(66 men) at (5, 93) in SK1's fire attack on E1.2, the player's general E1.1 standing at (59, 142), skirmishers E1.4 at
(23, 158). Synthetic states (positions in metres, types from twai_units.json). Start: python twai_dev/tests/test_twai_md1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_missileduel as MD
import twai_plancheck as PTC
import twai_evadeturn as TV
import twai_skirmevade as SV
import twai_skirmintent as IN
import twai_tactics as T
__import__("twai_gen4").GEN4_ON = False   # GEN4 F5 (27.11.) evades the standing general within 120 m:
#   MD1's own fire attack rules are checked here, GEN4 in test_twai_gen4.py

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "inf"), "A1.6": ("AOR_9_Campanian_Cav", "cav"),
         "E1.5": ("Gre_Light_Cav", "cav"), "E1.6": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Archers", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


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


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (4.0, -183.0), (4.0, 255.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "advance", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire", "melee"}, "pa1_field": True, "pj2_db": DB}


def own_rest():
    return [unit("A1.1", 47, -200, 75), unit("A1.2", -10, -117, 150), unit("A1.3", 15, -136, 150, ammo=150.0),
            unit("A1.4", 55, -160, 150, ammo=150.0)]


def rider(x=5, z=93, men=66):
    return unit("A1.5", x, z, men=men, ammo=233.0, range=65.0)


def e14(x=23, z=158, men=125):
    return unit("E1.4", x, z, men=men, ammo=558.0, range=65.0)


def step(t, tick, us, groups, hist=None):
    """One SV.apply pass. hist: {id: [(dt ago, x, z)]}. Returns (st, {uid: group})."""
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    for uid, h in (hist or {}).items():
        t.poshist[uid] = [(tick - a, x, z) for a, x, z in h]
    gs = copy.deepcopy(groups)
    SV.apply(t, st, gs, t.foes(st))
    return st, {x: g for g in gs for x in g["units"]}


def still(p, secs=3):
    return [(s, p[0], p[1]) for s in range(secs, -1, -1)]


def moving(p_now, to, speed, secs=3):
    dx, dz = to[0] - p_now[0], to[1] - p_now[1]
    n = (dx * dx + dz * dz) ** 0.5
    return [(s, p_now[0] - dx / n * speed * s, p_now[1] - dz / n * speed * s) for s in range(secs, -1, -1)]


SHOOT = {"name": "Plan: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True, "keep_range_m": 70,
         "on_target_lost": "nearest"}
WAIT = {"name": "Hammer left waits", "units": ["A1.5"], "task": "move", "to": [-120.0, -150.0], "shape": "line",
        "face": [-120.0, 150.0], "run": False, "engage_within_m": 60}
FAR = unit("E1.4", 600, 600, ammo=558.0, range=65.0)
E11 = (59.0, 142.0)

# --- 1. Finding 1: the player's general stands 73 m away, the rider throws in SK1's fire attack (10:20:50)
check("switches on by default: SV2_CAV_RING, MD1_ON, MD_FC_ON", IN.SV2_CAV_RING and MD.MD1_ON and MD.MD_FC_ON)
logs = []
tac = tactician(logs)
us = [rider(), unit("E1.1", *E11, men=75), unit("E1.2", 7, 143, 192, ammo=0.0), FAR] + own_rest()
st0 = scene(104, us)
tac.poshist["E1.1"] = [(104 - a, x, z) for a, x, z in still(E11)]
old = SV.threat(tac, us[0], tac.foes(st0), 104)
st, gof = step(tac, 104, us, [SHOOT], {"E1.1": still(E11)})
g = gof["A1.5"]
check("replay 10:20:50: SV1's forecast misses the standing general (no closing rate), the ring evades at a run in the "
      "fire attack", old is None and g["name"] == "Escape SV1 A1.5" and g["run"] is True
      and any("SV1: A1.5 evades E1.1" in l and "within reach" in l for l in logs) and "A1.5" in st["sv1_skirm"],
      (old, g["name"], logs, st["sv1_skirm"]))
IN.SV2_CAV_RING = False
st, gof = step(tactician([]), 104, us, [SHOOT], {"E1.1": still(E11)})
IN.SV2_CAV_RING = True
check("root cause: ring off (as in the game test) the rider stays in its fire attack", gof["A1.5"]["name"] == "Plan: A1.5",
      gof["A1.5"]["name"])
slow = (40.0, 150.0)
st, gof = step(tactician([]), 104, [rider(), unit("E1.1", *slow, men=75), FAR] + own_rest(), [WAIT],
               {"E1.1": moving(slow, (5, 93), 0.9)})
check("slow approach (0.9 m/s, under the 1.5 m/s gate) at 66 m: evade before contact (S3)",
      gof["A1.5"]["name"] == "Escape SV1 A1.5", gof["A1.5"]["name"])
st, gof = step(tactician([]), 104, [rider(), unit("E1.1", 40, 140, men=75), FAR] + own_rest(), [WAIT],
               {"E1.1": moving((40, 140), (75, 187), 3.0)})
check("enemy cavalry riding away at 3 m/s (58 m): no evade", gof["A1.5"]["name"] == WAIT["name"], gof["A1.5"]["name"])
st, gof = step(tactician([]), 104, [rider(), unit("E1.1", 60, 120, men=75), FAR, unit("A1.4", 60, 100, 150)]
               + own_rest()[:3], [WAIT], {"E1.1": still((60, 120))})
check("enemy cavalry bound in melee with A1.4: no evade", gof["A1.5"]["name"] == WAIT["name"], gof["A1.5"]["name"])
st, gof = step(tactician([]), 104, [rider(), unit("E1.1", 5, 185, men=75), FAR] + own_rest(), [SHOOT],
               {"E1.1": still((5, 185))})
check("enemy cavalry standing 92 m away (out of reach): the fire attack goes on", gof["A1.5"]["name"] == "Plan: A1.5",
      gof["A1.5"]["name"])
# Owner S3 (Entscheidungen_MissileCav.md, 19.11.: evade from foot too, BEFORE contact) and the owner finding of 25.11.
# behind SV3 (Nachtrag_SV3.md) replace the old "owner A: during the fire attack only contact" for foot: closing foot
# within keep range + turn margin gives an early SV3 evade also during SK1's fire attack; far or standing foot none.
foot = (5.0, 140.0)
lg = []
st, gof = step(tactician(lg), 104, [rider(), unit("E1.3", *foot), FAR] + own_rest(), [SHOOT],
               {"E1.3": moving(foot, (5, 93), 4.0)})
check("enemy foot closing in (47 m, 4 m/s) during the fire attack: early SV3 evade before contact (S3, SV3)",
      gof["A1.5"]["name"] == "Escape SV1 A1.5" and any(l.startswith("SV3: A1.5 evades E1.3 early") for l in lg),
      (gof["A1.5"]["name"], lg[-3:]))
st, gof = step(tactician([]), 104, [rider(), unit("E1.3", *foot), FAR] + own_rest(), [SHOOT], {"E1.3": still(foot)})
check("enemy foot standing 47 m away: no early evade, the fire attack goes on (SV3)",
      gof["A1.5"]["name"] == "Plan: A1.5", gof["A1.5"]["name"])
_t = tactician([])
_mg = TV.margin(_t, rider(), unit("E1.3", *foot), 4.0)[0]
far_foot = (5.0, 93.0 + TV.SV3_KEEP_M + _mg + 15.0)
st, gof = step(_t, 104, [rider(), unit("E1.3", *far_foot), FAR] + own_rest(), [SHOOT],
               {"E1.3": moving(far_foot, (5, 93), 4.0)})
check("enemy foot closing at 4 m/s beyond keep range + turn margin (%.0f m): no early evade yet (SV3)"
      % (far_foot[1] - 93.0), gof["A1.5"]["name"] == "Plan: A1.5", gof["A1.5"]["name"])
names = []
for k in range(1, 6):   # the rider got away: 110 m from the standing general
    st, gof = step(tac, 104 + k, [rider(-40, -5), unit("E1.1", *E11, men=75), FAR] + own_rest(), [SHOOT],
                   {"E1.1": still(E11)})
    names.append(gof["A1.5"]["name"])
check("release once out of reach (keep x1.3): back to its task, skirmish on", names[-1] == "Plan: A1.5"
      and any(l.startswith("SV1: A1.5 evade over") for l in logs), names)

# --- 1b. Owner S6: no evade from enemy cavalry the rider's side beats by 1.5 (twai_evadeodds, gangpower strength)
lt = (40.0, 140.0)
logs = []
st, gof = step(tactician(logs), 104, [rider(), unit("E1.5", *lt, men=30), FAR] + own_rest(), [SHOOT],
               {"E1.5": still(lt)})
check("S6: a weak enemy rider alone (30 light cavalry, 1.9 x): no evade, the fire attack goes on, logged",
      gof["A1.5"]["name"] == "Plan: A1.5" and any("SV2: A1.5 keeps its task against E1.5" in l for l in logs), logs)
st, gof = step(tactician([]), 104, [rider(), unit("E1.5", *lt, men=30), unit("E1.6", 50, 140, men=40), FAR]
               + own_rest(), [SHOOT], {"E1.5": still(lt), "E1.6": still((50, 140))})
check("S6: the weak rider plus an enemy helper in reach (0.8 x): evade", gof["A1.5"]["name"] == "Escape SV1 A1.5",
      gof["A1.5"]["name"])
st, gof = step(tactician([]), 104, [rider(), unit("E1.1", *E11, men=75), FAR, unit("A1.4", 0, 60, 150)]
               + own_rest()[:3], [SHOOT], {"E1.1": still(E11)})
check("S6 fix 19.11.: the strong general, own spears A1.4 33 m from the rider do not count against cavalry: evade",
      gof["A1.5"]["name"] == "Escape SV1 A1.5", gof["A1.5"]["name"])

# --- 2. Finding 2: missile duel, losses relative to the men at the duel start (F1a), stronger shooter avoided (F1)
td = tactician([])
sd = scene(100, [rider(), e14(), unit("E1.2", 7, 143, 192, ammo=0.0, range=65.0), unit("E1.1", 59, 142, 75)]
           + own_rest())
got = [e["id"] for e in MD.shooters(td, sd, sd["by_id"]["A1.5"], td.foes(sd))]
check("duel: E1.4 in mutual range is a shooter, not the pikes without javelins, not the general", got == ["E1.4"], got)
own_s, their_s = MD.forecast(td, rider(), [rider()], [e14()])
logs = []
tf = tactician(logs)
st, gof = step(tf, 100, [rider(), e14()] + own_rest(), [SHOOT])
check("F1 replay: 66 javelin riders against 125 skirmishers, forecast %.1f x their loss share: avoided, logged MD1:, "
      "evade out of range at a run during the fire attack" % (own_s / their_s), own_s >= MD.MD_FC_R * their_s
      and any(l.startswith("MD1: A1.5 avoids the missile duel of A1.5 with E1.4") for l in logs)
      and gof["A1.5"]["name"] == "Escape SV1 A1.5" and gof["A1.5"]["run"] is True, (own_s, their_s, logs))
MD.MD_FC_ON = False


def duel(m_own, m_their, l_own, l_their, at=(113,), pre=None):
    """Judge over ticks 100 (start) and `at`: own men m_own -> m_own - l_own, theirs m_their -> m_their - l_their."""
    t, lg = tactician([]), []
    t.log = lg.append
    t.hist["A1.5"] = list(pre or []) + [(100, m_own)]
    t.hist["E1.4"] = [(100, m_their)]
    s = scene(100, [rider(men=m_own), e14(men=m_their)] + own_rest())
    MD.judge(t, s, s["by_id"]["A1.5"], t.foes(s), 100)
    for k in range(101, at[-1] + 1):   # every tick, as in the game; the losses show in the last second
        lo, lt = (l_own, l_their) if k == at[-1] else (0, 0)
        t.hist["A1.5"].append((k, m_own - lo))
        t.hist["E1.4"].append((k, m_their - lt))
        s = scene(k, [rider(men=m_own - lo), e14(men=m_their - lt)] + own_rest())
        MD.judge(t, s, s["by_id"]["A1.5"], t.foes(s), k)
    return t, [l for l in lg if l.startswith("MD1:")]


_t, lg = duel(75, 132, 8, 7, at=(110,))
check("no verdict on the first volley: not judged before one reload (11 s) + %d s" % MD.MD_RELOAD_PAD_S, not lg, lg)
t5, lg = duel(75, 132, 8, 7)
check("measured replay: 75 -> 67 against 132 -> 125: lost (11 %% against 5 %%), logged",
      lg and "lost the missile duel of A1.5 with E1.4: 11 % of their men" in lg[0] and "against 5 %" in lg[0], lg)
_t, lg = duel(120, 60, 10, 10)
check("F1a: 10 of 120 lost against 10 of 60: the duel goes on", not lg, lg)
_t, lg = duel(60, 120, 10, 10)
check("F1a: 10 of 60 lost against 10 of 120: lost (same men, relatively more)", bool(lg), lg)
_t, lg = duel(70, 132, 0, 3, pre=[(80, 75)])
check("losses before the duel start do not count", not lg, lg)
th = MD.threat(t5, scene(114, [rider(), e14()]), rider(), [e14()], 114)
tf2 = MD.threat(t5, scene(114, [rider(-40, -5), e14()]), rider(-40, -5), [e14()], 114)
check("ban: within the shooter's range + %d m an evade threat (also in fire), farther out none" % MD.MD_CLEAR_M,
      th is not None and th[0]["id"] == "E1.4" and th[3] is True and tf2 is None, (th, tf2))
txt = PTC.failed(t5, scene(114, [rider()]), rider(), {"t0": 90, "started": 105, "kind": "attack"}, None, [])
later = PTC.failed(t5, scene(114, [rider()]), rider(), {"t0": 114, "started": None, "kind": "attack"}, None, [])
early = PTC.failed(tf, scene(101, [rider()]), rider(), {"t0": 95, "started": None, "kind": "attack"}, None, [])
check("PT1 (twai_plancheck.failed): a task made before the loss fails with the MD1 text, also before PT1's 'started' "
      "(forecast avoid at 75 m); a task made after it not", txt is not None and "missile duel" in txt and later is None
      and early is not None and "avoids the missile duel" in early, (txt, later, early))
tm = tactician([])
sm = scene(100, [rider(), e14(), unit("A1.2", 25, 150, 150)] + own_rest()[:1] + own_rest()[2:])
check("a shooter in melee with an own unit is no duel", MD.shooters(tm, sm, sm["by_id"]["A1.5"], tm.foes(sm)) == [])
def joint(partner, enemy, l_own, l_their, until):
    """Judge every tick 100..until: A1.5 (66) [and A1.6 (66) beside it] against `enemy`; losses in the last second."""
    t, lg = tactician([]), []
    t.log = lg.append
    r2 = unit("A1.6", 25, 93, men=66, ammo=233.0, range=65.0)
    t.hist = {"A1.5": [], "A1.6": [], enemy["id"]: []}
    for k in range(100, until + 1):
        lo, lt_ = (l_own, l_their) if k == until else (0, 0)
        e = dict(enemy, men=enemy["men"] - lt_)
        for i, m in (("A1.5", 66 - lo), ("A1.6", 66), (e["id"], e["men"])):
            t.hist[i].append((k, m))
        s = scene(k, [rider(men=66 - lo), e] + ([r2] if partner else []) + own_rest())
        MD.judge(t, s, s["by_id"]["A1.5"], t.foes(s), k)
    return t, [l for l in lg if l.startswith("MD1:")], s


arch = unit("E1.7", 5, 220, 120, ammo=100.0, range=165.0)
ta7, lg, s7 = joint(False, arch, 6, 0, 125)
th7 = MD.threat(ta7, s7, s7["by_id"]["A1.5"], [arch], 125)
check("F1b: foot archers out of the rider's reach (127 m): 6 of 66 lost, they lose none: duel lost, evade out of range",
      lg and "lost the missile duel of A1.5 with E1.7" in lg[0] and th7 is not None and th7[0]["id"] == "E1.7", (lg, th7))
r2 = unit("A1.6", 25, 93, men=66, ammo=233.0, range=65.0)
po, pt = MD.forecast(td, rider(), [rider(), r2], [e14()])
_t, lg_pair, _s = joint(True, e14(), 8, 10, 113)
_t, lg_solo, _s = joint(False, e14(), 8, 10, 113)
check("F1b: two own riders on one foot unit as a pair: forecast %.1f x (alone 1.7, avoided), measured 8 of 132 against "
      "10 of 125 goes on (alone 8 of 66 is lost)" % (po / pt), po < MD.MD_FC_R * pt and not lg_pair and bool(lg_solo),
      (po / pt, lg_pair, lg_solo))
MD.MD_FC_ON = True
MD.MD1_ON = False
logs = []
st, gof = step(tactician(logs), 100, [rider(), e14()] + own_rest(), [SHOOT])
MD.MD1_ON = True
check("switch off: no duel judgement, the fire attack goes on as before", gof["A1.5"]["name"] == "Plan: A1.5"
      and not any(l.startswith("MD1:") for l in logs), (gof["A1.5"]["name"], logs))

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
