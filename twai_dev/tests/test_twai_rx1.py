"""test_twai_rx1.py - RX1 (owner 01.12.2026): the exit of a rider after a hammer, the general included: the way in,
else a free direction (no enemy near, never through an own unit fighting, never across a pike front), else the least
bad one; the general never holds behind the enemy line (PIKE1 pa1) and escapes toward his own troops
(twai_riderexit.py; hooks in twai_cavcycle._cav, twai_genrear._end, twai_pikefront.pa1, Tactician.general_escape).
Synthetic scenes (positions in metres, types from twai_units.json); the 22:18:08 scene of session 20261201_220837 is
rebuilt from the trace log (own units) and the log lines (E1.5 between the general and A1.6, facing the general).
Start: python twai_dev\\tests\\test_twai_rx1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_tactics as T
import twai_exitpoint as EP  # noqa: E402
EP.ARB7C_MODE = "off"   # ARB7c pin: RX1's own escape, F5 and GEN3 points are under test
import twai_cavcycle as CC
import twai_cavexit as CX
import twai_gen4 as G4
import twai_genplus as GNP
import twai_pikefront as PF
import twai_riderexit as RX
import twai_strikecycle as CY

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
T.F5_ON = True
GNP.GN1_ON = False        # GN1's forecast is not under test here (as test_twai_cyc1.py)
RX.RX1_ON = CY.CYC1_ON = PF.PIKE1_ON = True   # this test sets the switches itself (also under a run with them off)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("MERC_Sam_Hired_Riders", "cav"),
         "A1.5": ("MERC_Sam_Hired_Riders", "cav"), "A1.6": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.7": ("Rom_Principes_Early_Allied", "inf"), "A1.8": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.10": ("3c_Aux_Archers", "ranged"),
         "E1.3": ("GAR_Gre_Armed_Citizens", "inf"), "E1.4": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.5": ("Car_Libyan_Spears", "inf"), "E1.6": ("GAR_Gre_Armed_Citizens", "inf"),
         "E1.7": ("GAR_Gre_Armed_Citizens", "inf"), "E1.8": ("Car_Libyan_Spears", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": uid in ("E1.5", "E1.8"), "alt": None}
    u.update(kw)
    return u


def scene(tick, us):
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

    def update(self, tac, st):
        pass


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "line1", "A1.7": "line1", "A1.8": "line1", "A1.10": "missile"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def marked(t, u, came, tick=3):
    """A CYC1 approach record: u rode in from `came` to its position (a flank or rear charge)."""
    t.poshist[u["id"]] = [(tick - 3, came[0], came[1]), (tick, u["x"], u["z"])]
    return CY.mark(t, u, tick)


def seg_free(p, q, o, pad):
    return not RX._near_way(p, q, o, pad)


# --- A. F5 geometry: A1.5 hit E1.6 in the flank from the east, A1.2 fights E1.6 from the north --------------------
logs = []
t = tactician(logs)
rider, ham, a12 = unit("A1.5", 125, 5), unit("E1.6", 105, 5), unit("A1.2", 105, 25)
us = [rider, ham, a12, unit("A1.3", 0, -60)]
st = scene(3, us)
marked(t, rider, (205, 5))
foes = t.foes(st)
r = RX.f5_exit(t, st, rider, foes, [ham], CY.out_point(t, "A1.5", CC.F5_OUT_M, (125, 5), foes, ["E1.6"]))
check("A1: way back free: the reverse-in point (205, 5), log text 'out the way it came'",
      r is not None and T.dist(r[0], (205, 5)) < 1 and "out the way it came" in r[1], r)

us2 = us + [unit("E1.7", 200, 5)]
st2 = scene(3, us2)
foes2 = t.foes(st2)
cy = CY.out_point(t, "A1.5", CC.F5_OUT_M, (125, 5), foes2, ["E1.6"])
r2 = RX.f5_exit(t, st2, rider, foes2, [ham], cy)
q2 = r2[0] if r2 else None
check("A2: an enemy on the way back (CYC1 gives no point): RX1 takes another direction, out of the enemy's clearance",
      cy is None and q2 is not None and T.dist(q2, (205, 5)) > 30 and seg_free((125, 5), q2, us2[-1],
                                                                                RX.RX1_FOE_CLEAR_M), (cy, r2))
check("A3: ... the 60 deg way north (through the own A1.2 fighting the hammered E1.6) is refused",
      RX.block((125, 5), (165, 74.3), foes2, [a12], {"E1.6"}, None) == "own A1.2 fights there")
check("A4: ... the chosen way never passes the own A1.2 fighting the hammered E1.6 (15 m edge clearance)",
      q2 is not None and seg_free((125, 5), q2, a12, RX.RX1_OWN_CLEAR_M), q2)
v = T.norm(q2[0] - 125, q2[1] - 5) if q2 else (0, 0)
check("A5: ... the free way closest to the way in (60 deg south-east, not back through E1.6), log 'RX1: A1.5 F5'",
      q2 is not None and abs(math.degrees(math.acos(max(-1, min(1, v[0])))) - 60) < 1 and v[1] < 0
      and any(x.startswith("RX1: A1.5 F5 way in out") for x in logs), (q2, logs[-2:]))

# --- B. a pike front across the way back ----------------------------------------------------------------------
t = tactician()
rider = unit("A1.5", 125, 5)
us3 = [rider, unit("E1.6", 105, 5), unit("E1.4", 165, 43, width=20.0, bearing=180.0)]
st3 = scene(3, us3)
t.tick = 3
PF.update(t, st3)
marked(t, rider, (205, 5))
foes3 = t.foes(st3)
r3 = RX._after_strike(t, st3, rider, foes3, ["E1.6"], None, RX.RX1_OUT_M, False)
check("B1: the way back crosses the front of the pikes E1.4 (38 m ahead of it): the way in is out",
      r3 is not None and r3["kind"] != "way in" and "the front of E1.4" in str(r3["why"]), r3)
check("B2: ... the chosen way crosses no pike front (PIKE1 crossed)",
      r3 is not None and PF.crossed(st3.get("pike1"), (125, 5), r3["to"], True) is None, r3)

# --- C. nothing free: the least bad, never a stand still -----------------------------------------------------------
ring = [dict(unit("E1.7", 125 + 45 * math.cos(math.radians(a)), 5 + 45 * math.sin(math.radians(a))), id="E9.%d" % a)
        for a in range(0, 360, 45)]
r4 = RX.choose((125, 5), ring, [], (1.0, 0.0), 80.0, "A1.5")
check("C1: enemies all round: the least bad way (not his own spot, full length)",
      r4 is not None and r4["kind"] == "least bad" and T.dist(r4["to"], (125, 5)) > 79, r4)

# --- D. GEN3: the general's strike is over, the way in is blocked ---------------------------------------------------
logs = []
t = tactician(logs)
g = unit("A1.1", 125, 5)
usg = [g, unit("E1.6", 105, 5), unit("A1.2", 105, 25), unit("E1.7", 200, 5)]
stg = scene(20, usg)
marked(t, g, (205, 5), 20)
fg = t.foes(stg)
cyg = CY.out_point(t, "A1.1", None, (125, 5), fg, ["E1.6"])
pg = RX.gen3_exit(t, stg, g, fg, "E1.6", cyg)
check("D1: GEN3 way in blocked (old: back to his place): a free way out, log 'RX1: A1.1 GEN3 way in out'",
      cyg is None and pg is not None and seg_free((125, 5), pg, usg[3], RX.RX1_FOE_CLEAR_M)
      and any(x.startswith("RX1: A1.1 GEN3") for x in logs), (cyg, pg, logs[-2:]))
RX.RX1_ON = False
check("D2: switch off: GEN3 keeps the CYC1 result (None = back to his place)", RX.gen3_exit(t, stg, g, fg, "E1.6", cyg)
      is None)
RX.RX1_ON = True

# --- E. PIKE1 pa1: the general behind a long pike wall, both sides blocked -------------------------------------------
class _Ex(object):
    def __init__(self):
        self.status = {}


def wall_case(on, uid="A1.1", tid=None):
    RX.RX1_ON = on
    try:
        t = tactician()
        wall = [dict(unit("E1.4", x, 0, bearing=180.0, width=40.0), id="E2.%d" % i)
                for i, x in enumerate(range(-120, 121, 40))]
        me = unit(uid, 0, 30)
        us = wall + [me, unit("A1.6", 0, -200)]
        st = scene(50, us)
        t.tick = 50
        PF.update(t, st)
        here, goal = (0.0, 30.0), (0.0, -60.0)
        sides = {1.0: [(60.0, -20.0)], -1.0: [(-60.0, -20.0)]}
        ex = _Ex()
        pick, pt = PF.pa1(ex, me, st, here, goal, tid, sides, 1.0, [])
        return pt, ex.status.get(uid), st
    finally:
        RX.RX1_ON = True


pt_off, s_off, _st = wall_case(False)
check("E1: switch off: the general behind the wall holds (both sides cross a front, no way round, PIKE1 'holds')",
      pt_off is not None and T.dist(pt_off, (0, 30)) < 1 and "holds" in str(s_off), (pt_off, s_off))
pt_on, s_on, st_on = wall_case(True)
check("E2: switch on: the general moves (an RX1 point at least 40 m off, status 'RX1 free way'), no hold",
      pt_on is not None and T.dist(pt_on, (0, 30)) > 40 and "RX1 free way" in str(s_on), (pt_on, s_on))
check("E3: ... his way crosses no pike front", pt_on is not None
      and PF.crossed(st_on.get("pike1"), (0.0, 30.0), pt_on, True) is None, pt_on)
pt_att, s_att, _st = wall_case(True, "A1.5", "E2.3")
check("E4: a rider attacking a target behind the wall still holds out of the front (PIKE1 design, no RX1)",
      pt_att is not None and T.dist(pt_att, (0, 30)) < 1 and "holds" in str(s_att), (pt_att, s_att))

# --- F. general_escape: the 22:18:08 scene (session 20261201_220837) -------------------------------------------------
OWN = {"A1.4": (279, -171), "A1.5": (233, -180), "A1.6": (145, -66), "A1.7": (166, -50), "A1.8": (150, 21),
       "A1.10": (163, -85)}


def esc_scene(tick=394):
    us = [unit(k, x, z) for k, (x, z) in OWN.items()] + [unit("A1.1", 125, -48)]
    b = math.degrees(math.atan2(125 - 137, -48 + 58)) % 360.0   # E1.5 faces the general
    us += [unit("E1.5", 137, -58, bearing=b), unit("E1.3", 170, -30, bearing=180.0)]
    return scene(tick, us)


def escape(on):
    RX.RX1_ON = on
    try:
        logs = []
        t = tactician(logs)
        st = esc_scene()
        t.tick = 394
        g = st["by_id"]["A1.1"]
        foes = t.foes(st)
        grp = t.general_escape(st, g, foes)
        return grp, logs, t, st
    finally:
        RX.RX1_ON = True


grp_off, logs_off, t, st = escape(False)
g, foes = st["by_id"]["A1.1"], t.foes(st)
on = [e for e in foes if T.dist(T.pos(e), T.pos(g)) < T.GENERAL_ESC_CONTACT_M]
ep = t.clamp_to_map(t.escape_point(g, on, T.GENERAL_ESC_M, st))
pp = G4.pull_point(t, st, g, on, ep, foes)
SAFE = [OWN[k] for k in ("A1.4", "A1.5", "A1.8", "A1.10")]   # own units not in melee (A1.6, A1.7 fight)


def near_own(p):
    return min(T.dist(p, q) for q in SAFE)


N0 = near_own((125, -48))
check("F1: cause: escape_point (away from the enemy outweighs the own troops) and GEN4's pull along E1.5's facing "
      "(76, -7) both lead away from his own troops (west, as 22:18:08 (75, -9))",
      near_own(ep) > N0 and near_own(pp) > N0 and pp[0] < 80 and T.dist(pp, (75, -9)) < 5, (ep, pp, N0))
check("F2: switch off: the old escape point is GEN4's west point (as 22:18:08: away from his own troops)",
      grp_off is not None and T.dist(tuple(grp_off["to"]), pp) < 1, (grp_off, pp))
grp_on, logs_on, t, st = escape(True)
p_on = tuple(grp_on["to"]) if grp_on else None
check("F3: switch on: the escape point brings him nearer to his own troops, log 'RX1: general A1.1 escape point'",
      p_on is not None and near_own(p_on) < N0 and any(x.startswith("RX1: general A1.1 escape point") for x in logs_on),
      (p_on, [x for x in logs_on if "RX1" in x]))
check("F4: ... not through the own A1.6 fighting E1.5, not back through E1.5, out of E1.3's clearance",
      p_on is not None and seg_free((125, -48), p_on, st["by_id"]["A1.6"], RX.RX1_OWN_CLEAR_M)
      and CX.first_block((125, -48), p_on, [st["by_id"]["E1.5"]]) is None
      and seg_free((125, -48), p_on, st["by_id"]["E1.3"], RX.RX1_FOE_CLEAR_M), p_on)

# --- G. F5 in CC.apply: the hammer rider rides out after 15 s, the way back blocked by a new enemy -----------------
ATT = [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.6", "run": True,
        "on_target_lost": "nearest"}]


def f5(on):
    RX.RX1_ON = on
    try:
        logs = []
        t = tactician(logs)
        t.poshist["A1.5"] = [(0, 205.0, 5.0), (1, 180.0, 5.0), (2, 150.0, 5.0), (3, 125.0, 5.0)]
        us = [unit("A1.5", 125, 5), unit("E1.6", 105, 5), unit("A1.2", 105, 25), unit("A1.3", 0, -60),
              unit("E1.7", 200, 5)]
        for k in range(3, 20):
            st = scene(k, copy.deepcopy(us))
            t.notes = {}
            t.kick.clear()
            gs = copy.deepcopy(ATT)
            CC.apply(t, st, gs, t.foes(st))
            g = {x: gg for gg in gs for x in gg["units"]}
            if g["A1.5"]["name"].startswith("F5 out"):
                return g["A1.5"], logs
        return g["A1.5"], logs
    finally:
        RX.RX1_ON = True


o_on, lg_on = f5(True)
to_on = tuple(o_on.get("to") or ()) or None
check("G1: F5 time pull out with the way back blocked: the RX1 point (log 'RX1: A1.5 F5'), free of E1.7 and of A1.2",
      o_on["name"] == "F5 out A1.5" and to_on is not None and any(x.startswith("RX1: A1.5 F5") for x in lg_on)
      and seg_free((125, 5), to_on, unit("E1.7", 200, 5), RX.RX1_FOE_CLEAR_M)
      and seg_free((125, 5), to_on, unit("A1.2", 105, 25), RX.RX1_OWN_CLEAR_M), (o_on, lg_on[-3:]))
o_off, lg_off = f5(False)
check("G2: switch off: F5's old point (no RX1 line)", o_off["name"] == "F5 out A1.5"
      and not any(x.startswith("RX1") for x in lg_off) and tuple(o_off["to"]) != to_on, (o_off, to_on))
check("G3: the F5 contact time before the time pull out is %d s, GEN3's strike %d s (reported, not changed)" % (
    CC.F5_CONTACT_S, __import__("twai_genrear").GEN3_STRIKE_S), CC.F5_CONTACT_S > 0)

# --- H. full step guard: Tactician.step with the general behind the enemy line (22:18:08 scene) ----------------------
def step_esc(on):
    RX.RX1_ON = on
    try:
        logs = []
        t = tactician(logs)
        err = None
        try:
            t.step(esc_scene(5))
        except Exception as e:  # noqa: BLE001
            err = "%s: %s" % (type(e).__name__, e)
        return err, logs, (t.gen_esc[0] if t.gen_esc else None)
    finally:
        RX.RX1_ON = True


err, logs, esc_on = step_esc(True)
check("H1: Tactician.step: no exception, no 'RX1: error'; general_escape runs to a point nearer his own troops",
      err is None and not any(x.startswith("RX1: error") for x in logs) and esc_on is not None
      and near_own(esc_on) < N0, (err, esc_on, [x for x in logs if "RX1" in x][:3]))
err, logs, esc_off = step_esc(False)
check("H2: control, switch off: the same step sends him west, more than 10 m farther from his own troops (the fault)",
      err is None and esc_off is not None and near_own(esc_off) > N0 + 10, (err, esc_off))

# --- I. owner 02.12.: a losing rider (melee cavalry too) leaves after a hammer by the RX1 way (CX1 losing exit) -----
def losing_exit(on):
    RX.RX1_ON = on
    old = CX.losing, CX.helped
    CX.losing, CX.helped = (lambda *a: True), (lambda *a: None)
    try:
        t = tactician([])
        marked(t, rider, (205, 5))
        f = t.foes(st2)
        own = [x for x in st2["units"] if x.get("side") == "A"]
        return CX.f5_out(t, st2, rider, [ham], f, own, 3)
    finally:
        CX.losing, CX.helped = old
        RX.RX1_ON = True


lo_on, lo_off = losing_exit(True), losing_exit(False)
check("I1: a losing rider after a hammer, the way back blocked by E1.7: CX1 takes the RX1 point (free of E1.7, A1.2)",
      lo_on is not None and lo_on["why"] == "losing" and q2 is not None and T.dist(lo_on["to"], q2) < 1, (lo_on, q2))
check("I2: switch off: CX1's own sampled exit point as before", lo_off is not None and lo_off["why"] == "losing"
      and (q2 is None or T.dist(lo_off["to"], q2) >= 1), (lo_off, q2))

if fails:
    print("RESULT rx1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rx1: OK (0 errors)")
