"""test_twai_su1_reinforce_1415.py - SU1 fix 15.12. (owner 15.12.: "the general stays completely uninvolved").

In an even line fight (army ratio 0.8 to 1.3, two or more own foot units in melee with enemy foot) the SU1 even strike
(twai_support.Support._even_pick) never fires in a continuous line (every side passes enemy foot, a free rider vetoes the
timing). Now, when every strike candidate is vetoed, the general REINFORCES THE LINE (twai_su1reinf, switch
twai_support.SU1_REINFORCE_ON): he rides behind the worst losing own foot unit and joins its fight on the same enemy, when
his way runs behind the own line (clear of enemy foot and of a rider that cuts it off), the CMD4c danger guard sees no free
enemy rider at the spot, GEN3's general gates hold (men share, GE1 job, worn, guard box), and the unit is not past waver.
He leaves when the unit routs, the line wins without him, GE1 or the guard fires.
Scene: own line 1 A1.2 / A1.3 at z 0 (facing +z) in melee with E1.2 / E1.3 at z 8 (facing -z), the general A1.1 at his
place (20, -70), line 2 A1.4 / E1.4 behind (the base scene of test_twai_su1_even_1415.py; the strike timing is vetoed here).
Start: python twai_dev/tests/test_twai_su1_reinforce_1415.py
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_reply").REPLY1_ON = False   # as test_twai_su1 / riderfix (measured without the REPLY1 joiner)
import os
import sys

import twai_faceflank as FFL
import twai_genrear as GR3
import twai_genstrike as GS
import twai_gsrider as RS
import twai_posture as PO
import twai_strikelane as SL
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # as test_twai_su1
T.SU1_ON = True
DEFAULT_ON = SU.SU1_EVEN_ON


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Rom_Principes_Early_Allied", "inf"), "E1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.4": ("Rom_Hastati_Early_Allied", "inf"), "E1.5": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
# id: (x, z, men, bearing)
BASE = {"A1.1": (20, -70, 75, 0.0), "A1.2": (0, 0, 120, 0.0), "A1.3": (40, 0, 150, 0.0), "A1.4": (20, -40, 150, 0.0),
        "E1.2": (0, 8, 170, 180.0), "E1.3": (40, 8, 130, 180.0), "E1.4": (20, 60, 300, 180.0)}


def unit(uid, x, z, men, bearing=0.0, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


EXTRA = {}   # id -> unit fields set on top (routing ...)


def scene(tick, pos=None, drop=()):
    pos = {k: v for k, v in dict(BASE, **(pos or {})).items() if k not in drop}
    us = [unit(k, *v, **EXTRA.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None):
        self.scores, self.levels, self.lost = scores or {}, {}, {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


R1 = lambda tac, st: 1.0   # noqa: E731  (the army ratio forced into the even band)


def run(pos=None, drop=(), reinforce=True, ticks=4, timing=None, way=None, t=None, logs=None, first=0, **patch):
    """(general group of the last tick, logs, tactician, last state): SU.groups then SU.general_group per tick. The strike
    timing is vetoed by default (FAIL: a free rider catches him on the way back), so the reinforce is the fallback."""
    old = (SU.SU1_EVEN_ON, SU.SU1_REINFORCE_ON, GR3.timing, GS.way_side, PO.ratio, SU.RG.pick)
    SU.SU1_EVEN_ON, SU.SU1_REINFORCE_ON = True, reinforce
    GR3.timing = FAIL if timing is None else timing
    if way is not None:
        GS.way_side = way
    if "ratio" in patch:
        PO.ratio = patch["ratio"]
    try:
        logs = [] if logs is None else logs
        t = t or tactician(logs)
        st = gen = None
        for k in range(first, first + ticks):
            st = scene(k, pos, drop)
            t.tick = k
            t.observe(st)
            SU.groups(t, st, t.foes(st), set())
            gen = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
        return gen, logs, t, st
    finally:
        SU.SU1_EVEN_ON, SU.SU1_REINFORCE_ON, GR3.timing, GS.way_side, PO.ratio, SU.RG.pick = old


def rf_lines(logs, what=" reinforces behind "):   # the start line (SU1 fix 15.12.)
    return [x for x in logs if x.startswith("SU1: general") and what in x]


def rf_any(logs):   # every reinforce line: start, refusal, error
    return [x for x in logs if "(SU1 fix 15.12.)" in x and "reinforce" in x]


def rf_job(t):
    j = getattr(t.su1, "gen", None)
    return j if j and j.get("rf") else None


def even_lines(logs):
    return [x for x in logs if x.startswith("SU1: general strikes") and "even fight" in x]


E15 = {"id": "E1.5"}
FAIL = lambda *a, **k: (False, E15, 12.0, 40.0)   # noqa: E731  (a free rider catches him on the way back)
OK = lambda *a, **k: (True, None, None, 30.0)     # noqa: E731


def boom(*a, **k):
    raise RuntimeError("test")


def ratio_of(pos=None, drop=()):
    st = scene(5, pos, drop)
import twai_genescape as GE
import twai_su1reinf as RF

for _k, _v in (("E1.5", ("Gre_Royal_Cav", "cav")), ("A1.5", ("Gre_Royal_Cav", "cav")),
               ("E1.6", ("Rom_Principes_Early_Allied", "inf"))):
    TYPES[_k] = _v
A4 = {"A1.4": (60, -40, 150, 0.0)}   # line 2 moved away, so a rider near the spot is not bound by it
SPOT = (0.0, -30.0)                 # SU1R_BACK_M behind A1.2 (0, 0) on the line from E1.2 (0, 8)


class LevH1(H1):
    def __init__(self, levels):
        H1.__init__(self)
        self.levels = levels

    def level(self, uid):
        return self.levels.get(uid)


# ---------------------------------------------------------------- 1. the pick, the job, the switch
check("1 switch SU1_REINFORCE_ON is on by default (owner rule: new switches on), SU1_EVEN_ON too",
      SU.SU1_REINFORCE_ON is True and SU.SU1_EVEN_ON is True, SU.SU1_REINFORCE_ON)
gen, logs, t, st = run()
check("2 strike timing vetoed (a free rider catches him on the way back): the general reinforces A1.2, the worst losing line "
      "unit, against E1.2: group 'General SU1 reinforce', job rf, one log line",
      bool(gen) and gen["name"] == "General SU1 reinforce" and rf_job(t) and t.su1.gen["foe"] == "E1.2"
      and t.su1.gen["for"] == "A1.2" and len(rf_lines(logs)) == 1 and "A1.2 loses" in rf_lines(logs)[0], (gen, logs[-3:]))
goff, loff, toff, _s = run(reinforce=False)
check("3 switch off: no group, no job, no reinforce line (the engine as before, the general stays out)",
      not goff and not toff.su1.gen and not rf_any(loff), (goff, loff[-3:]))
gk, lk, tk, _sk = run(timing=OK)
check("4 the strike keeps its turn: with GEN3's timing ok the general strikes E1.2 in the rear (job without rf, no reinforce line)",
      bool(gk) and gk["name"] == "General SU1 rear strike" and tk.su1.gen and not tk.su1.gen.get("rf")
      and not rf_any(lk), (gk, lk[-2:]))

# ---------------------------------------------------------------- 2. from behind: spot and way
x2, a2 = st["by_id"]["E1.2"], st["by_id"]["A1.2"]
to = tuple(gen["to"]) if gen and gen.get("to") else None
check("5 the first order moves him to the spot SU1R_BACK_M (%.0f m) behind A1.2 on the line from E1.2 through A1.2 (away "
      "from the enemy): (0, -30), facing E1.2" % RF.SU1R_BACK_M,
      to is not None and abs(to[0] - SPOT[0]) < 1e-6 and abs(to[1] - SPOT[1]) < 1e-6 and gen["task"] == "move"
      and gen["face"] == [x2["x"], x2["z"]] and to[1] < a2["z"] < x2["z"], (gen, to))
g0 = st["by_id"]["A1.1"]
to2 = to or (g0["x"], g0["z"])
leg = [(g0["x"] + (to2[0] - g0["x"]) * k / 20.0, g0["z"] + (to2[1] - g0["z"]) * k / 20.0) for k in range(21)]
foes_ = t.foes(st)
check("6 his way runs behind the own line: every point of the leg to the spot lies on the own side of the line (z at most "
      "A1.2's z), and no enemy foot is within H5_WAY_CLEAR_M (%.0f m) of it" % GS.H5_WAY_CLEAR_M,
      to is not None and all(q[1] <= a2["z"] for q in leg) and RF.way_blocker(t, g0, to2, x2, foes_) is None, (leg[0], leg[-1]))
old_b = GS._blocker_on
GS._blocker_on = lambda tac, tg, foes, pts: "E1.6"   # enemy foot beside his way
try:
    gb, lb, tb, _sb = run()
finally:
    GS._blocker_on = old_b
check("7 enemy foot beside his way to the spot (H5's _blocker_on): no job, a refusal line; the same scene without it reinforces "
      "(check 2)", not gb and not tb.su1.gen and any("E1.6 on his way" in x and "no reinforce" in x for x in lb), (gb, lb[-2:]))
gbl, lbl, tbl, _sbl = run({"E1.6": (20, -33, 150, 180.0), "A1.4": (20, -40, 150, 0.0)}, ratio=R1)
check("8 real geometry: enemy foot E1.6 (bound by A1.4) 17 m off his leg to the spot: A1.2 is refused for it (log), the job "
      "goes to the unit A1.4 whose leg is clear", any("no reinforce of A1.2: E1.6 on his way" in x for x in lbl)
      and rf_job(tbl) and tbl.su1.gen["for"] == "A1.4", (lbl[-3:], getattr(tbl.su1, "gen", None)))

# ---------------------------------------------------------------- 3. free enemy riders (CMD4c danger guard)
near = dict(A4, **{"E1.5": (-10, -40, 80, 180.0)})   # a free rider 14 m from the spot (CMD4c reach 20 m)
gn, ln, tn, _sn = run(near, ratio=R1)
check("9 a free enemy rider 14 m from the spot (CMD4c danger): no reinforce, a refusal line 'E1.5 at him'",
      not gn and not tn.su1.gen and any("no reinforce of A1.2: E1.5 at him" in x for x in ln), (gn, ln[-2:]))
bound = dict(near, **{"A1.5": (-10, -47, 80, 0.0)})   # the same rider bound in melee with an own rider
gbd, lbd, tbd, _sbd = run(bound, ratio=R1)
check("10 the same rider bound in melee with an own rider is no free rider: the general reinforces (check 9 is the rider)",
      bool(gbd) and rf_job(tbd) and len(rf_lines(lbd)) == 1, (gbd, lbd[-2:]))
cut = dict(A4, **{"E1.5": (-30, -20, 80, 180.0)})   # off the spot, but he cuts off the way (twai_gsrider.rider_on)
gc, lc, tc, _sc = run(cut, ratio=R1)
check("11 a free rider that cuts off his way to the spot (rider_on): no reinforce", not gc and not tc.su1.gen
      and any("cuts off the way" in x for x in lc), (gc, lc[-2:]))
far = dict(A4, **{"E1.5": (200, -40, 80, 180.0)})
gf, lf, tf, _sf = run(far, ratio=R1)
check("12 a free rider 200 m away neither stands at the spot nor cuts off the way: the general reinforces",
      bool(gf) and rf_job(tf), (gf, lf[-2:]))

# ---------------------------------------------------------------- 4. the job runs and ends
gr, lr, tr, _sr = run(ticks=3)
gw, lw, tw, _sw = run({"A1.2": (0, 0, 400, 0.0)}, ticks=3, first=3, t=tr, logs=lr, ratio=R1)
check("13 the line wins without him (A1.2 at 400 men, strength over %.2f of E1.2): the job ends, 'reinforce: the line wins', no "
      "group, SU1's rest starts" % RF.SU1R_WIN_R, not tw.su1.gen and any("reinforce: the line wins on E1.2" in x for x in lw)
      and not gw and tw.su1.rest == 3, (gw, [x for x in lw if "SU1" in x][-2:]))
gr2, lr2, tr2, _s2 = run(ticks=3)
EXTRA["A1.2"] = {"routing": True}
try:
    gx, lx, tx, _sx = run(ticks=2, first=3, t=tr2, logs=lr2)
finally:
    EXTRA.clear()
check("14 the own unit A1.2 routs: the job ends at once (not after 15 s), 'reinforce: A1.2 routs or dies'", not tx.su1.gen
      and not gx and any("reinforce: A1.2 routs or dies" in x for x in lx), (gx, [x for x in lx if "SU1" in x][-2:]))
gr3, lr3, tr3, _s3 = run(ticks=3)
gd, ld, td, _sd = run(near, ticks=2, first=3, t=tr3, logs=lr3, ratio=R1)
check("15 a free enemy rider comes to the spot while he rides (CMD4c danger): the job ends, 'reinforce: danger'", not td.su1.gen
      and any("reinforce: danger" in x and "E1.5" in x for x in ld), (gd, [x for x in ld if "SU1" in x][-2:]))
gat, lat, tat, _sat = run({"A1.1": (0, -30, 75, 0.0)})
check("16 he is at the spot: a straight attack on E1.2, no attack_from (he fights beside his unit, not past the enemy)",
      bool(gat) and gat["name"] == "General SU1 reinforce" and gat["task"] == "attack" and gat["target"] == "E1.2"
      and "attack_from" not in gat and tat.su1.gen.get("rfp") == "attack", gat)
GS1 = {"gate": 0, "shape": 0}
og_, os_ = SU.su1_gate, SL.shape
SU.su1_gate = lambda *a, **k: GS1.__setitem__("gate", GS1["gate"] + 1) or True
SL.shape = lambda tac, st_, g_, t_, own, grp: GS1.__setitem__("shape", GS1["shape"] + 1) or grp
try:
    run(ticks=3)
finally:
    SU.su1_gate, SL.shape = og_, os_
check("17 no strike machinery for a reinforce: su1_gate (GEN3 timing, strike side) and GS1's shape are not asked",
      GS1 == {"gate": 0, "shape": 0}, GS1)

# ---------------------------------------------------------------- 5. the general's own safety
og2 = SU.PTX.gen_ok
SU.PTX.gen_ok = lambda *a, **k: False   # PT1's escape forecast says no
try:
    gp1, lp1, tp1, _sp1 = run()
    gp2, lp2, tp2, _sp2 = run(timing=OK)
finally:
    SU.PTX.gen_ok = og2
check("18 PT1's escape forecast (a long strike alone) is not asked for a reinforce, a strike still needs it: forecast no -> the "
      "reinforce starts, the rear strike (timing ok) does not", bool(gp1) and rf_job(tp1) and not gp2 and not tp2.su1.gen,
      (gp1, gp2))
low = {"A1.1": (20, -70, 41, 0.0)}   # 41 of 75 men = 55 %: under GEN3's 60 %
l_lo = []
t_lo = tactician(l_lo)
t_lo.init_men["A1.1"] = 75
glo, llo, tlo, _slo = run(dict(low), t=t_lo, logs=l_lo)
check("19 the general has 55 % men (GEN3 needs 60 %): no reinforce", not glo and not tlo.su1.gen, (glo, llo[-2:]))
oj = GE.job
GE.job = lambda tac, now=None: {"kind": "escape"}   # GE1 has a job: he must escape
try:
    ge_, lge, tge, _sge = run()
finally:
    GE.job = oj
check("20 GE1 has an escape job: no reinforce", not ge_ and not tge.su1.gen, (ge_, lge[-2:]))
ow = GE.worn
GE.worn = lambda tac, g_: True
try:
    gw2, lw2, tw2, _sw2 = run()
finally:
    GE.worn = ow
check("21 a worn general: no reinforce", not gw2 and not tw2.su1.gen, (gw2, lw2[-2:]))
l_lv = []
t_lv = tactician(l_lv)
t_lv.h1 = LevH1({"A1.2": 4})
glv, llv, tlv, _slv = run(t=t_lv, logs=l_lv)
check("22 A1.2 is past waver (H1 level 4, SU1's helper limit %d): it breaks before he arrives, no reinforce (a log line)" %
      SU.SU1_LEVEL_MAX, not glv and not tlv.su1.gen and any("H1 level 4" in x for x in llv), (glv, llv[-2:]))

# ---------------------------------------------------------------- 6. the even fight gate stays, never raises, full step
gband, lband, tband, _sb2 = run(ratio=lambda tac, st_: 2.0)
check("23 the army ratio is out of the even band (2.0): no reinforce (the SU1_EVEN gates stay)", not gband
      and not tband.su1.gen, (gband, lband[-2:]))
one = {"A1.3": (200, 0, 150, 0.0), "E1.3": (200, 8, 130, 180.0)}
gone, lone, tone, _sone = run(one, ratio=R1, drop=("A1.3", "E1.3"))
check("24 only one own foot unit in melee (SU1_EVEN_LINE_N 2): no reinforce", not gone and not tone.su1.gen, (gone, lone[-2:]))
od = RF.danger
RF.danger = boom
try:
    ger, ler, ter, _ser = run()
finally:
    RF.danger = od
check("25 the danger check raises: no pick, no job, no exception (never raises), one error line",
      not ger and not ter.su1.gen and any(x.startswith("SU1: reinforce error") for x in ler), (ger, ler[-2:]))


def full_step(on, ticks=6):
    old = (SU.SU1_REINFORCE_ON, GR3.timing)
    SU.SU1_REINFORCE_ON, GR3.timing = on, FAIL
    try:
        lg = []
        tx_ = T.Tactician(DB, log=lg.append)
        names = []
        for k in range(ticks):
            tx_.step(scene(300 + k))
            names.append([g_["name"] for g_ in tx_.last_groups if "A1.1" in g_.get("units", [])])
        return names, lg
    finally:
        SU.SU1_REINFORCE_ON, GR3.timing = old


n_on, lg_on = full_step(True)
n_off, lg_off = full_step(False)
RFG = ["General SU1 reinforce"]
first_rf = next((k for k, n in enumerate(n_on) if n == RFG), None)
check("26 full Tactician.step, 6 ticks, strike timing vetoed: on, the general is in 'General SU1 reinforce' from the first "
      "tick on to the end (no other writer takes him, no churn, one start line); off: no reinforce group and no reinforce "
      "line", first_rf == 0 and all(n == RFG for n in n_on[first_rf:]) and len(rf_lines(lg_on)) == 1
      and not any(n == RFG for n in n_off) and not rf_any(lg_off), (n_on, n_off, [x for x in lg_on if "SU1" in x][-3:]))

print("RESULT su1_reinforce_1415: %s" % ("OK (0 fails)" if not fails else "FAILED (%d fails)" % len(fails)))
sys.exit(len(fails))
