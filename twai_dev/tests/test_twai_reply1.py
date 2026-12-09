"""test_twai_reply1.py - REPLY1: every move against the enemy's reply (twai_reply.py). Scene of game test
20261207_191928: the lone light rider A1.10 on the right against the free riders E1.1 (general) and E1.10 (shock
rider). Types are picked from twai_units.json by role and stats in code (the session names the light rider as a
shock_cav of speed 7.5, the enemy general 6.5 m/s, E1.10 7.0 m/s). Start: python twai_dev\\tests\\test_twai_reply1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_cavhold as CH
import twai_command as CMD
import twai_cmdgoal as CG
import twai_escape as ESC
import twai_forecast as FC
import twai_genrear as GR3
import twai_reply as RP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
SWITCH = RP.REPLY1_ON
T.H1_ON = False   # the stub below stands in for tac.h1


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def pick(role, frac=0.5, cond=None):
    """The type at quantile frac of the per-man quality among the db units of role (with stats and cost)."""
    S = __import__("twai_strength")
    ts = sorted((S.q(DB, k), k) for k, d in DB.data.items() if d.get("role") == role and "melee_attack" in d
                and d.get("cost") and d.get("men") and (cond is None or cond(d)))
    return ts[min(len(ts) - 1, int(frac * len(ts)))][1]


def spd(v):
    return lambda d: d.get("category") == "cavalry" and abs(float(d.get("speed_run") or 0) - v) < 0.01


LIGHT = pick("shock_cav", 0.2, spd(7.5))     # A1.10: a light shock rider, 7.5 m/s
SHOCK = pick("shock_cav", 0.6, spd(7.0))     # E1.10: a shock rider, 7.0 m/s
GEN = pick("general", 0.5, spd(6.5))         # E1.1: the enemy general, 6.5 m/s
ELITE = pick("shock_cav", 0.9)               # A1.1 (general) and the strong rider pair
FOOT = pick("melee_inf")
TYPES = {"A1.1": (ELITE, "cav"), "A1.10": (LIGHT, "cav"), "A1.6": (ELITE, "cav"), "A1.2": (ELITE, "cav"),
         "E1.1": (GEN, "cav"), "E1.10": (SHOCK, "cav")}


def unit(uid, x, z, men, bearing=None, moving=False):
    t, kind = TYPES.get(uid, (FOOT, "inf"))
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing if bearing is not None else (0.0 if uid[0] == "A" else 180.0), "men": men,
            "routing": False, "moving": moving, "visible": True, "ammo": None, "general": uid in ("A1.1", "E1.1"),
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = roles or {"A1.1": "general", "A1.10": "hammer_right", "A1.5": "line1", "A1.7": "line1",
                        "A1.6": "hammer_left", "A1.2": "reserve"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def setup(pos, on=True, tick=300, roles=None):
    RP.REPLY1_ON = on
    lg = []
    tt = tactician(lg, roles)
    st = scene(tick, pos)
    tt.tick = tick
    tt.observe(st)
    return tt, st, lg


print("types: light %s, shock %s, general %s, elite %s, foot %s" % (LIGHT, SHOCK, GEN, ELITE, FOOT))
# ---- (a) free_at -----------------------------------------------------------------------------------------------------
BASE = {"A1.1": (0, -20, 100), "A1.5": (0, 60, 160), "E1.5": (0, 75, 160), "A1.7": (60, 60, 160),
        "E1.7": (60, 75, 160), "A1.6": (-260, 60, 100)}
MELEE = dict(BASE, **{"A1.10": (183, 155, 90), "E1.1": (175, 165, 100), "E1.10": (190, 165, 100)})
tt, st, lg = setup(MELEE)
fa = RP.free_at(tt, st, st["by_id"]["E1.10"])
check("free_at: E1.10 with E1.1 against the lone light rider A1.10: free within 25 s (he wins)", 0 < fa <= 25, fa)
check("free_at: an enemy not in melee is free now (0)", RP.free_at(tt, st, st["by_id"]["E1.7"]) == RP.REPLY1_BOUND_S
      and RP.free_at(tt, scene(300, dict(MELEE, **{"A1.10": (400, 400, 90)})), st["by_id"]["E1.10"]) == 0.0,
      RP.free_at(tt, st, st["by_id"]["E1.7"]))
HOLD = dict(BASE, **{"A1.10": (183, 155, 90), "A1.2": (190, 150, 100), "A1.3": (175, 150, 160),
                     "E1.10": (183, 165, 100)})
tt, st, lg = setup(HOLD)
check("free_at: E1.10 alone against two elite riders and foot: bound for the forecast", RP.free_at(
    tt, st, st["by_id"]["E1.10"]) == RP.REPLY1_BOUND_S, RP.free_at(tt, st, st["by_id"]["E1.10"]))

# ---- (a) GEN3: no rear strike while E1.1 and E1.10 are "bound" with the losing A1.10 ------------------------------------
res = {}
for on in (True, False):
    tt, st, lg = setup(MELEE, on)
    g, x = st["by_id"]["A1.1"], st["by_id"]["E1.7"]
    res[on] = GR3.timing(tt, st, g, x, tt.foes(st), tt.own(st), GR3.GEN3_STRIKE_S)
check("GEN3 scene: the general's strike on E1.7 (back in about 60 s) is a no-go: E1.1/E1.10 free in about 15 s",
      res[True][0] is False and res[True][1] is not None and res[True][1]["id"] in ("E1.1", "E1.10"),
      (res[True][0], res[True][1] and res[True][1]["id"], res[True][2], res[True][3]))
check("GEN3 switch off: the old 'no free enemy riders' (bound counts as bound)", res[False][0] is True and
      res[False][1] is None, (res[False][0], res[False][1] and res[False][1]["id"]))

# ---- (a) CMD1 board free riders ---------------------------------------------------------------------------------------
fr = {}
for on in (True, False):
    tt, st, lg = setup(MELEE, on)
    b = CMD.build(tt, st, [])
    fr[on] = sorted(r["id"] for s in b["sectors"].values() for r in s["free_riders"])
check("CMD1: E1.1 and E1.10 winning against A1.10 are free enemy riders on the board", fr[True] == ["E1.1", "E1.10"],
      fr)
check("CMD1 switch off: they are bound (old)", fr[False] == [], fr)

# ---- (a) CH1 free riders: a rider in melee with losing own foot --------------------------------------------------------
FOOTM = dict(BASE, **{"A1.10": (300, 300, 90), "A1.3": (183, 155, 40), "E1.1": (175, 165, 100),
                      "E1.10": (190, 165, 100)})
cf = {}
for on in (True, False):
    tt, st, lg = setup(FOOTM, on)
    cf[on] = sorted(e["id"] for e in CH.Ctx(tt, st).free)
check("CH1: riders winning against own foot count as free riders", cf[True] == ["E1.1", "E1.10"], cf)
check("CH1 switch off: bound with own foot (old)", cf[False] == [], cf)

# ---- (a) forecast joiners and the span ----------------------------------------------------------------------------------
# A1.1 + A1.2 (elite) on E1.1; E1.10 in melee with the light A1.10 70 m off, winning: it joins
FCS = dict(BASE, **{"A1.1": (60, 210, 100), "A1.2": (75, 210, 100), "E1.1": (70, 240, 100),
                    "A1.10": (143, 245, 60), "E1.10": (150, 255, 100), "E1.2": (136, 255, 100)})
fcr = {}
for on in (True, False):
    tt, st, lg = setup(FCS, on)
    fcr[on] = FC.decide(tt, st, st["by_id"]["A1.1"], st["by_id"]["E1.1"], tt.foes(st), tt.own(st), mates=("A1.2",),
                        who="SU1 cover (PT1)") + (next((x for x in lg if "forecast A1.1" in x), ""),)
check("forecast (SU1 cover): E1.10 winning its melee joins; no strike under the go value",
      "E1.10" in fcr[True][2] and (not fcr[True][0]) and fcr[True][1] < FC.FC_GO_R or
      ("E1.10" in fcr[True][2] and not fcr[True][0]), fcr[True])
check("forecast switch off: E1.10 is left out as bound and the old forecast says go", "E1.10" not in fcr[False][2]
      and fcr[False][0] is True, fcr[False])
# span: E1.10 bound in a fight that ends in about 15 s, 200 m off: in the 25 s window no, over a 62 s move yes
FAR = dict(FCS, **{"A1.10": (283, 405, 60), "E1.10": (290, 415, 100), "E1.2": (276, 415, 100)})
sp = {}
for span in (None, 62):
    tt, st, lg = setup(FAR, True)
    FC.decide(tt, st, st["by_id"]["A1.1"], st["by_id"]["E1.1"], tt.foes(st), tt.own(st), mates=("A1.2",),
              who="GN1", span=span)
    sp[span] = next((x for x in lg if "forecast A1.1" in x), "")
check("forecast span: a 62 s move counts the enemy who wins his fight and rides in later; 25 s does not",
      "E1.10" in sp[62] and "E1.10" not in sp[None], sp)

# ---- (b) wing hammer ---------------------------------------------------------------------------------------------------
WING = dict(BASE, **{"A1.10": (160, 80, 90), "E1.1": (190, 170, 100), "E1.10": (205, 170, 100),
                     "A1.2": (-240, 40, 100)})
HMOVE = {"name": "Hammer A1.10", "units": ["A1.10"], "task": "move", "to": [200, 120]}
HATT = {"name": "Hammer A1.10", "units": ["A1.10"], "task": "attack", "target": "E1.7"}
jm = {}
for on in (True, False):
    tt, st, lg = setup(WING, on)
    ctx = CH.Ctx(tt, st)
    u = st["by_id"]["A1.10"]
    out = []
    for g in (HMOVE, HATT):
        cl = CH.clash(ctx, u, g)
        out.append(None if cl is None else CH.judge(ctx, u, g, cl[0], cl[1], cl[2])[:2])
    jm[on] = (out, ctx.army_tick()[1], [x for x in lg if x.startswith("REPLY1:")])
check("hammer arc move of the lone light rider (free riders E1.1, E1.10 near): CH1 holds it, REPLY1 line",
      jm[True][0][0] is not None and jm[True][0][0][0] is False and any("no wing hammer" in x for x in jm[True][2]),
      jm[True])
check("hammer attack on foot E1.7: no wing hammer although the army state is free",
      jm[True][1] is True and jm[True][0][1] is not None and jm[True][0][1][0] is False, jm[True])
check("hammer switch off: the arc move is not judged, the attack goes (army free)", jm[False][0][0] is None and
      jm[False][0][1] is not None and jm[False][0][1][0] is True, jm[False])
# a pair of strong riders beats the free enemy riders: the hammer goes (no regression)
PAIR = dict(WING, **{"A1.10": (160, 80, 100), "A1.2": (175, 80, 100)})
TYPES["A1.10"] = (ELITE, "cav")
tt, st, lg = setup(PAIR, True)
ctx = CH.Ctx(tt, st)
u = st["by_id"]["A1.10"]
gm = CH.judge(ctx, u, HMOVE, *CH.clash(ctx, u, HMOVE))
check("a strong rider pair against E1.1 + E1.10: the hammer arc goes", gm[0] is True, gm)
TYPES["A1.10"] = (LIGHT, "cav")
# CMD2 label
lab = {}
for on in (True, False):
    tt, st, lg = setup(WING, on)
    b = CMD.build(tt, st, [])
    lab[on] = CG.formation_tasks(tt, st, b, "attack", "right").get("cavalry")
check("CMD2: cavalry task cover instead of hammer right (lone rider outnumbered)", lab[True] == "cover", lab)
check("CMD2 switch off: hammer right (old)", lab[False] == "hammer right", lab)

# ---- (c) F5 does not cancel a safe ESC1 run; (d) a winning rider behind the run chases -------------------------------
RUN = dict(BASE, **{"A1.10": (150, 100, 90, 180.0, True), "E1.10": (150, 134, 100), "E1.1": (150, 260, 100)})
RUNG = {"name": "Hammer A1.10", "units": ["A1.10"], "task": "move", "to": [150, -40]}
rh = {}
for on in (True, False):
    tt, st, lg = setup(RUN, on)
    u, nc = st["by_id"]["A1.10"], st["by_id"]["E1.10"]
    ce = ESC.can_escape(tt, st, u, (150.0, -40.0), tt.foes(st), tt.own(st), 300, ("A1.10",))
    grs = [dict(RUNG)]
    __import__("twai_cavcycle").apply(tt, st, grs, tt.foes(st))
    rh[on] = (ce and ce[0], [g["name"] for g in grs if "A1.10" in g["units"]], [x for x in lg if "REPLY1" in x])
check("precondition: ESC1 judges the run of A1.10 (7.5 m/s) from E1.10 (7.0 m/s) at 34 m safe", rh[True][0] is True,
      rh[True])
check("F5 at 34 m: the safe run stays (no counter-charge), REPLY1 line", rh[True][1] == ["Hammer A1.10"] and
      any("keeps its run" in x for x in rh[True][2]), rh[True])
check("F5 switch off: counter-charge (old)", rh[False][1] != ["Hammer A1.10"], rh[False])
CAUGHT = dict(RUN, **{"E1.10": (150, 118, 100)})
tt, st, lg = setup(CAUGHT, True)
check("in contact the counter stands: run_holds is False", RP.run_holds(
    tt, st, st["by_id"]["A1.10"], RUNG, st["by_id"]["E1.10"], tt.foes(st), tt.own(st), 300) is False)
# (d): E1.10 wins its melee with A1.3 behind A1.6's run: pursuer with the switch on only
BACK = dict(BASE, **{"A1.6": (100, 100, 100), "A1.3": (100, 140, 40), "E1.10": (100, 152, 100)})
pu = {}
for on in (True, False):
    tt, st, lg = setup(BACK, on)
    pu[on] = [e["id"] for _d, e, _c in ESC.pursuers(tt, st, st["by_id"]["A1.6"], (100.0, -60.0), tt.foes(st),
                                                    tt.own(st), 300)]
check("ESC1 pursuers: a rider winning its melee behind the run counts (switch off: not)", "E1.10" in pu[True]
      and "E1.10" not in pu[False], pu)

# ---- full step guard ---------------------------------------------------------------------------------------------------
for on in (True, False):
    lg = []
    RP.REPLY1_ON = on
    tt = tactician(lg)
    ok, err = True, ""
    try:
        for k in range(6):
            tt.step(scene(400 + k, MELEE), {})
    except Exception as e:  # noqa
        ok, err = False, "%s: %s" % (type(e).__name__, e)
    check("Tactician.step 6 ticks, switch %s: no exception, no REPLY1 or forecast error" % ("on" if on else "off"),
          ok and not any("REPLY1" in x and "error" in x or "forecast error" in x for x in lg),
          (err, [x for x in lg if "error" in x][:3]))
RP.REPLY1_ON = SWITCH

print("%d checks, %d failed" % (len(done), len(fails)))
raise SystemExit(len(fails))
