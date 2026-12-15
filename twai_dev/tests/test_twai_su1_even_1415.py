"""test_twai_su1_even_1415.py - SU1 fix 15.12. (owner 15.12.: "the general stays completely uninvolved", scene bank
Mixes_1412 finding 3).

In an EVEN line fight (army stats ratio between twai_posture.DEFEND_AT 0.8 and ATTACK_AT 1.3, at least two own foot
units in melee with enemy foot) the general strikes the bound enemy foot unit whose own opponents lose, when GEN3's
gates and rider timing hold and a GS1 side is clear of enemy foot and of free enemy riders. A new last pick in
twai_support.Support.general (after the flanked rider, the H4 spot and SU1g). Switch twai_support.SU1_EVEN_ON.
Scene: own line 1 A1.2 / A1.3 at z 0 (facing +z) in melee with E1.2 / E1.3 at z 8 (facing -z), the general A1.1 at his
place (20, -70), line 2 A1.4 / E1.4 behind. Start: python twai_dev/tests/test_twai_su1_even_1415.py
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_reply").REPLY1_ON = False   # as test_twai_su1 / riderfix (measured without the REPLY1 joiner)
import os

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


def scene(tick, pos=None, drop=()):
    pos = {k: v for k, v in dict(BASE, **(pos or {})).items() if k not in drop}
    us = [unit(k, *v) for k, v in pos.items()]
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


def run(pos=None, drop=(), even=True, ticks=4, timing=None, way=None, t=None, logs=None, first=0, **patch):
    """(general group of the last tick, logs, tactician, last state): SU.groups then SU.general_group per tick.
    SU1_REINFORCE_ON is pinned off here (SU1 fix 15.12., course change: a vetoed strike now falls back to the reinforce of
    the losing own unit; the checks below test the STRIKE vetoes, the fallback is tested in test_twai_su1_reinforce_1415.py)."""
    old = (SU.SU1_EVEN_ON, GR3.timing, GS.way_side, PO.ratio, SU.RG.pick, SU.SU1_REINFORCE_ON)
    SU.SU1_EVEN_ON, SU.SU1_REINFORCE_ON = even, patch.get("reinforce", False)
    if timing is not None:
        GR3.timing = timing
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
        SU.SU1_EVEN_ON, GR3.timing, GS.way_side, PO.ratio, SU.RG.pick, SU.SU1_REINFORCE_ON = old


def even_lines(logs):
    return [x for x in logs if x.startswith("SU1: general strikes") and "even fight" in x]


E15 = {"id": "E1.5"}
FAIL = lambda *a, **k: (False, E15, 12.0, 40.0)   # noqa: E731  (a free rider catches him on the way back)
OK = lambda *a, **k: (True, None, None, 30.0)     # noqa: E731


def boom(*a, **k):
    raise RuntimeError("test")


def ratio_of(pos=None, drop=()):
    st = scene(5, pos, drop)
    return PO.ratio(tactician([]), st)


# ---------------------------------------------------------------- 1. switch and the base scene
check("1 switch SU1_EVEN_ON is on by default, SU1_GATE_ON too (owner rule: new switches on)",
      DEFAULT_ON is True and SU.SU1_GATE_ON is True, DEFAULT_ON)
r0 = ratio_of()
check("2 the scene is an even fight: army ratio %.2f between DEFEND_AT %.1f and ATTACK_AT %.1f" % (
    r0 or 0, PO.DEFEND_AT, PO.ATTACK_AT), r0 is not None and PO.DEFEND_AT <= r0 <= PO.ATTACK_AT, r0)
gen, logs, t, st = run()
check("3 switch on: the general strikes E1.2 (the bound enemy whose opponent A1.2 loses), one log line with the reason",
      bool(gen) and t.su1.gen and t.su1.gen["foe"] == "E1.2" and len(even_lines(logs)) == 1
      and "A1.2 loses to E1.2" in even_lines(logs)[0], (gen, logs[-3:]))
check("4 the job is SU1's own strike job: foe E1.2, for A1.2, tactician state su1.gen",
      bool(t.su1.gen) and t.su1.gen["foe"] == "E1.2" and t.su1.gen["for"] == "A1.2", getattr(t.su1, "gen", None))
genoff, logsoff, toff, _s = run(even=False)
check("5 switch off: no strike, no SU1 job, no even line (the engine as before)",
      not genoff and not toff.su1.gen and not even_lines(logsoff)
      and not any("general A1.1 strikes" in x for x in logsoff), (genoff, logsoff[-3:]))

# ---------------------------------------------------------------- 2. side: flank or rear only
jb = SL._mem(t)["jobs"].get("A1.1") or {}
x = st["by_id"]["E1.2"]
pt = (gen["to"][0], gen["to"][1]) if gen and gen.get("to") else (x["x"], x["z"])
dev = FFL.off(x["bearing"], FFL.bearing((x["x"], x["z"]), pt))
check("6 GS1 side: the run-up point lies at E1.2's side or rear (%.0f deg off its facing, front under %.0f), never "
      "in its front" % (dev, SU.SU1_FRONT_DEG), jb.get("side") in ("rear", "left", "right") and dev > SU.SU1_FRONT_DEG,
      (jb, pt, dev))
gen2, logs2, t2, _s2 = run(ticks=2)
check("7 the pick asks the same GS1 side the gate passes on (prefer_side set for E1.2)",
      SL._mem(t2).get("pref", {}).get("A1.1", (None, None))[0] == "E1.2", SL._mem(t2).get("pref"))

# ---------------------------------------------------------------- 3. GEN3's timing: a free enemy rider
RIDER = {"E1.5": (-30, -20, 80, 180.0), "A1.4": (20, -40, 260, 0.0)}   # a free rider off his way (ratio kept in the band)
TYPES["E1.5"] = ("Gre_Royal_Cav", "cav")
gr, lr, tr, _sr = run(RIDER)
check("8 real rules, a free enemy rider E1.5 (army ratio %.2f, in the band) near his way: no strike, no job (check 11: the "
      "same rider bound in melee does not stop it)" % (ratio_of(RIDER) or 0),
      PO.DEFEND_AT <= ratio_of(RIDER) <= PO.ATTACK_AT and not gr and not tr.su1.gen and not even_lines(lr), (gr, lr[-3:]))
gs_, ls_, ts_, _ss = run(timing=FAIL)
check("9 stubbed timing says a free rider catches him on the way back: no strike", not gs_ and not ts_.su1.gen
      and not even_lines(ls_), (gs_, ls_[-2:]))
gk, lk, tk, _sk = run(timing=OK)
check("10 stubbed timing ok: the strike starts as in the real scene", bool(gk) and tk.su1.gen and tk.su1.gen["foe"] == "E1.2", gk)
bound_rider = dict(RIDER, **{"A1.5": (-30, -27, 80, 0.0)})   # the same rider, bound in melee with an own rider
TYPES["A1.5"] = ("Gre_Royal_Cav", "cav")
gb, lb, tb, _sb = run(bound_rider)
check("11 the same rider E1.5 bound in melee with an own rider (not free, ratio %.2f): the strike starts" % (
    ratio_of(bound_rider) or 0), PO.DEFEND_AT <= ratio_of(bound_rider) <= PO.ATTACK_AT and bool(gb) and tb.su1.gen
      and tb.su1.gen["foe"] in ("E1.2", "E1.3") and len(even_lines(lb)) == 1, (gb, lb[-3:]))

# ---------------------------------------------------------------- 4. the fight must be even
st_hi = {"A1.2": (0, 0, 150, 0.0)}
r_hi = ratio_of(dict(st_hi, **{"A1.3": (40, 0, 400, 0.0), "A1.4": (20, -40, 400, 0.0)}))
g_hi, l_hi, _t, _s = run(dict(st_hi, **{"A1.3": (40, 0, 400, 0.0), "A1.4": (20, -40, 400, 0.0)}))

lo_pos = {"E1.4": (20, 60, 400, 180.0), "E1.3": (40, 8, 400, 180.0)}
r_lo = ratio_of(lo_pos)
g_lo, l_lo, _t, _s = run(lo_pos)
hi_pos = dict(st_hi, **{"A1.3": (40, 0, 400, 0.0), "A1.4": (20, -40, 400, 0.0)})
g_hi1, _l, _t, _s = run(hi_pos, ratio=lambda tac, st: 1.0)   # the same scenes with an even ratio forced: they strike
g_lo1, _l, _t, _s = run(lo_pos, ratio=lambda tac, st: 1.0)
check("12 not even, ratio %.2f over ATTACK_AT or %.2f under DEFEND_AT: no strike; with the ratio forced to 1.0 both "
      "scenes strike (the ratio is the cause)" % (r_hi or 0, r_lo or 0),
      r_hi > PO.ATTACK_AT and r_lo < PO.DEFEND_AT and not g_hi and not g_lo and not even_lines(l_hi + l_lo)
      and bool(g_hi1) and bool(g_lo1), (r_hi, r_lo, g_hi, g_lo, g_hi1, g_lo1))
g_r, l_r, _t, _s = run(ratio=boom)
g_n, l_n, _t, _s = run(ratio=lambda tac, st: None)
check("13 the ratio function raises or knows no enemy power (None): no strike, no exception (never raises)",
      not g_r and not g_n and not even_lines(l_r + l_n), (g_r, g_n, l_r[-2:]))

# ---------------------------------------------------------------- 5. a line fight, a losing opponent
apart = {"E1.2": (0, 70, 150, 180.0), "E1.3": (40, 70, 150, 180.0)}
g_a, l_a, _t, _s = run(apart)
one = {"E1.3": (40, 70, 150, 180.0)}
g_o, l_o, _t, _s = run(one)
check("14 line 1 not in melee (enemy 70 m off), or only one own foot unit in melee (SU1_EVEN_LINE_N %d): no strike"
      % SU.SU1_EVEN_LINE_N, not g_a and not g_o and not even_lines(l_a + l_o), (g_a, g_o, l_a[-2:], l_o[-2:]))
win = {"A1.2": (0, 0, 150, 0.0), "A1.3": (40, 0, 150, 0.0), "E1.2": (0, 8, 80, 180.0), "E1.3": (40, 8, 80, 180.0)}
g_w, l_w, _t, _s = run(win)
check("15 every own unit wins its fight (E1.2 and E1.3 at 80 men): nobody to help, no strike", not g_w
      and not even_lines(l_w), (g_w, l_w[-2:]))
fl = {"E1.2": (-8, 8, 150, 90.0)}   # E1.2 faces +x: A1.2 stands on its flank, not in its front
g_f, l_f, _t, _s = run(fl)
check("16 the own unit is on the enemy's flank, not in front (no frontal fight): E1.2 is no target",
      not g_f or g_f.get("target") != "E1.2", (g_f, l_f[-2:]))

# ---------------------------------------------------------------- 6. gates of the general, order of the picks
worn = {"A1.1": (20, -70, 41, 0.0)}   # 41 of 75 men = 55 %
l_w2 = []
tw2 = tactician(l_w2)
tw2.init_men["A1.1"] = 75   # the start men: 41 of 75
g_w2, l_w2, tw2, _s = run(dict(worn), t=tw2, logs=l_w2)
share = 41 / 75.0
check("17 the general has %.0f %% men: over SU1's 50 %% but under GEN3's %.0f %%: no even strike" % (
    100 * share, 100 * GR3.GEN3_MEN_MIN), SU.SU1_GEN_MEN < share < GR3.GEN3_MEN_MIN and not g_w2, (g_w2, l_w2[-2:]))
src = open(os.path.join(MOD_CODE, "twai_support.py"), encoding="utf-8").read()
check("18 hooks: one SU1_GATE_ON gate call (riderfix check), one SU1_EVEN_ON pick, after SU1g's pick",
      src.count("SU1_GATE_ON and not su1_gate(") == 1 and src.count("SU1_EVEN_ON:") == 1
      and src.index("sg = None if got else RG.pick") < src.index("self._even_pick(tac, st, g, own, touch, now)"), "")
called = []
old_even = SU.Support._even_pick
SU.Support._even_pick = lambda self, *a: called.append(1)
old_pick = SU.Support._gen_pick
SU.Support._gen_pick = lambda self, tac, st, g, own, touch, now: (st["by_id"]["E1.2"], st["by_id"]["A1.2"], "flanked test")
try:
    run()
finally:
    SU.Support._even_pick = old_even
    SU.Support._gen_pick = old_pick
called_pick = list(called)
called = []
SU.Support._even_pick = lambda self, *a: called.append(1)
try:
    old_rg = SU.RG.pick
    SU.RG.pick = lambda *a, **k: (scene(1)["by_id"]["E1.2"], scene(1)["by_id"]["A1.2"], "SU1g test")
    run()
finally:
    SU.RG.pick = old_rg
    SU.Support._even_pick = old_even
check("19 a flanked-rider or H4 pick (_gen_pick) or an SU1g pick (losing own rider) comes first: the even pick is not "
      "asked", not called_pick and not called, (called_pick, called))

# ---------------------------------------------------------------- 7. the way: foot and riders
way_blocked = lambda tac, g, t, foes, own, strict=False: (None, "E1.3")   # noqa: E731
g_wb, l_wb, _t, _s = run(way=way_blocked)
check("20 every way blocked by enemy foot: an optional strike is not started", not g_wb and not even_lines(l_wb), (g_wb,))
way_none = lambda tac, g, t, foes, own, strict=False: (None, None)   # noqa: E731  (only rider-reachable sides, strict)
g_wn, l_wn, _t, _s = run(way=way_none)
check("21 only sides that a free enemy rider reaches (way_side strict gives no side): no strike", not g_wn, g_wn)


class RTac:
    def __init__(self, bound=()):
        self.bound = set(bound)

    def is_free_cav(self, e, own):
        return e.get("kind") == "cav" and e["id"] not in self.bound

    def alive(self, u):
        return True


SHORT = [(0.0, 0.0), (50.0, 40.0), (100.0, 40.0)]
oldw, oldr = GS._ways, RS.rider_on
GS._ways = lambda tac, g, t, own: [("left", SHORT)]
RS.rider_on = lambda tac, g, pts, foes, own, skip=None: "E1.5"
try:
    tgt_ = {"id": "E1.2", "x": 100.0, "z": 0.0, "kind": "inf"}
    soft = GS.way_side(RTac(), {"id": "A1.1", "x": 0.0, "z": 0.0}, tgt_, [], [])
    hard = GS.way_side(RTac(), {"id": "A1.1", "x": 0.0, "z": 0.0}, tgt_, [], [], True)
finally:
    GS._ways, RS.rider_on = oldw, oldr
check("22 way_side: a side only a rider reaches is the second choice (old), strict gives no side (new)",
      soft == ("left", None) and hard == (None, None), (soft, hard))

# ---------------------------------------------------------------- 8. the strike ends as SU1 strikes end today
gE, lE, tE, _sE = run(ticks=3)
gF, lF, tF, _sF = run(pos={"E1.2": (0, 70, 150, 180.0)}, ticks=20, first=3, t=tE, logs=lE)
check("23 A1.2 is free after 15 s: the strike ends (SU1's own rule), one strike line in all the ticks (no churn)",
      not tF.su1.gen and any("SU1: general A1.1 ends his strike on E1.2" in x for x in lE)
      and len([x for x in lE if x.startswith("SU1: general strikes E1.2")]) == 1, lE[-5:])

# ---------------------------------------------------------------- 9. full Tactician.step (the strike survives the chain)


def full_step(on, ticks=6):
    SU.SU1_EVEN_ON = on
    try:
        lg = []
        tx = T.Tactician(DB, log=lg.append)
        names = []
        for k in range(ticks):
            tx.step(scene(300 + k))
            names.append([g["name"] for g in tx.last_groups if "A1.1" in g.get("units", [])])
        return names, lg
    finally:
        SU.SU1_EVEN_ON = True


n_on, lg_on = full_step(True)
n_off, lg_off = full_step(False)
check("24 full Tactician.step, 6 ticks: switch on, the general is in 'General SU1 rear strike' from the first tick on to the "
      "end (no other writer takes him); off: only his own slot group, no SU1 line",
      all(n == ["General SU1 rear strike"] for n in n_on) and not any(n == ["General SU1 rear strike"] for n in n_off)
      and any("even fight" in x for x in lg_on) and not any("even fight" in x for x in lg_off), (n_on, n_off))

print("RESULT su1_even_1415: %s (%d fails)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
