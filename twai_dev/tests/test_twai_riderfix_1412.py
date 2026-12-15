"""test_twai_riderfix_1412.py - SU1 fix 14.12. (owner game test 20261214_005304, battle 4, 01:30:45/46).

GEN3 ended its strike on E1.5 because the free enemy rider E1.1 would catch the general on his way back; one tick later
SU1 started the same strike (it checked neither GEN3's rider timing nor H5's enemy foot on the way) and GS1 led the
general on the shortest side past the bound E1.3 and the spears E1.6. Now a new SU1 general strike (not SU1g) passes
twai_genrear.timing, and the first side whose way is clear of enemy foot (twai_genstrike.way_side) goes to GS1
(prefer_side). Switch twai_support.SU1_GATE_ON. Scene of test_twai_su1 (rule 3b). Start: python test_twai_riderfix_1412.py
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_reply").REPLY1_ON = False   # as test_twai_su1 (rule 3b scene measured without the REPLY1 joiner)
import os

import twai_genradius as GR
import twai_genrear as GR3
import twai_genrider as RG
import twai_genstrike as GS
import twai_strikelane as SL
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # as test_twai_su1
T.SU1_ON = True
GR.GN2_ON = False
DEFAULT_ON = SU.SU1_GATE_ON


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Syr_Greek_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
BASE = {"A1.1": (66, -134, 75), "A1.2": (36, -17, 150), "A1.3": (-14, -28, 143, 26), "A1.4": (70, -96, 150),
        "A1.5": (2, -1, 75, None, 220.0), "E1.1": (-20, -28, 75), "E1.2": (37, -7, 192),
        "E1.3": (-8, -13, 214, 40), "E1.4": (-2, 14, 132)}   # rule 3b: E1.4 in A1.5's rear


def unit(uid, x, z, men, width=None, bearing=0.0, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None):
    pos = dict(BASE, **(pos or {}))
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
    t.h1 = H1({"A1.3": 40})
    return t


def strike(timing=None, way=None, gate=True, gs1=False, ticks=4):
    """Rule 3b scene: (general group, logs, tactician, last state) with timing / way_side optionally replaced."""
    old = (GR3.timing, GS.way_side, SU.SU1_GATE_ON, SL.GS1_ON)
    if timing is not None:
        GR3.timing = timing
    if way is not None:
        GS.way_side = way
    SU.SU1_GATE_ON, SL.GS1_ON = gate, gs1
    try:
        logs = []
        t = tactician(logs)
        st = None
        for k in range(ticks):
            st = scene(k)
            t.tick = k
            t.observe(st)
            SU.groups(t, st, t.foes(st), set())
        gen = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
        return gen, logs, t, st
    finally:
        GR3.timing, GS.way_side, SU.SU1_GATE_ON, SL.GS1_ON = old


E11 = {"id": "E1.1"}
FAIL = lambda *a, **k: (False, E11, 41.0, 50.0)   # noqa: E731  (E1.1 catches him on the way back)
OK = lambda *a, **k: (True, None, None, 30.0)     # noqa: E731
CALLS = []


def way_left(tac, g, t, foes, own):
    CALLS.append(t["id"])
    return "left", None


def way_blocked(tac, g, t, foes, own):
    CALLS.append(t["id"])
    return None, "E1.2"


def boom(*a, **k):
    raise RuntimeError("test")


# ---------------------------------------------------------------- switch and the old path
check("switch SU1_GATE_ON is on by default (owner rule: new switches on)", DEFAULT_ON is True, DEFAULT_ON)
gen0, logs0, _t, _st = strike(gate=False)
check("switch off: rule 3b strike on E1.4 in the rear as before",
      bool(gen0) and gen0.get("target") == "E1.4" and gen0.get("attack_from") == "rear", gen0)
genf0, logsf0, _t, _st = strike(timing=FAIL, gate=False)
check("switch off: a failing rider timing changes nothing (the strike starts)",
      bool(genf0) and genf0.get("target") == "E1.4", genf0)
check("switch off: no SU1 fix line", not any("SU1 fix 14.12." in x for x in logsf0), logsf0[-3:])

# ---------------------------------------------------------------- the real timing in the su1 scene
gen1, logs1, t1, st1 = strike()
check("switch on, real timing (E1.1 bound in melee): the strike on E1.4 starts as before",
      bool(gen1) and gen1.get("target") == "E1.4", (gen1, logs1[-3:]))
check("switch on: same group as with the switch off", gen1 == gen0, (gen1, gen0))

# ---------------------------------------------------------------- rider timing fails: no SU1 strike
genf, logsf, tf, stf = strike(timing=FAIL)
check("timing fails (E1.1 catches him on the way back): no SU1 general strike", not genf, genf)
check("no SU1 job is kept", tf.su1.gen is None, tf.su1.gen)
check("logged with GEN3's reason", any("SU1: general A1.1 no strike on E1.4 (GEN3 timing: E1.1 free 41 s away, way back "
                                       "50 s) (SU1 fix 14.12.)" in x for x in logsf), [x for x in logsf if "SU1" in x])
check("no 'general strikes' line", not any("general strikes E1.4" in x for x in logsf), logsf[-3:])
n = sum("SU1 fix 14.12." in x for x in logsf)
SU.general_group(tf, stf, stf["by_id"]["A1.1"], tf.foes(stf))
check("the refusal is logged once in SU1_SAY_GAP_S", sum("SU1 fix 14.12." in x for x in logsf) == n == 1, n)

# ---------------------------------------------------------------- real timing: E1.1 free behind the general
BASE["E1.1"] = (140, -60, 75)   # the enemy general rider out of the melee, on the general's way back
genr0, logsr0, _t, _st = strike(gate=False)
genr, logsr, _t, _st = strike()
BASE["E1.1"] = (-20, -28, 75)
check("real timing, E1.1 free 27 s away: switch off strikes, switch on refuses with GEN3's reason (as 01:30:46)",
      bool(genr0) and not genr and any("GEN3 timing: E1.1 free" in x for x in logsr), (genr0, genr, logsr[-2:]))

# ---------------------------------------------------------------- the way: the clear side goes to GS1
CALLS[:] = []
genw, logsw, tw, stw = strike(timing=OK, way=way_left)
pref = SL._mem(tw).get("pref", {}).get("A1.1")
check("timing ok, way_side asked for the target", CALLS == ["E1.4"], CALLS)
check("timing ok: the strike starts", bool(genw) and genw.get("target") == "E1.4", genw)
check("GS1 off: no side preference written", pref is None, pref)
CALLS[:] = []
genw2, logsw2, tw2, stw2 = strike(timing=OK, way=way_left, gs1=True)
pref2 = SL._mem(tw2).get("pref", {}).get("A1.1")
check("GS1 on: the clear side 'left' is handed to GS1 (prefer_side)", pref2 == ("E1.4", "left"), pref2)
CALLS[:] = []
genb, logsb, tb, stb = strike(timing=OK, way=way_blocked)
check("every way blocked by enemy foot: SU1 still strikes (a flanked unit needs him)",
      bool(genb) and genb.get("target") == "E1.4", genb)
check("every way blocked: no side preference", SL._mem(tb).get("pref", {}).get("A1.1") is None,
      SL._mem(tb).get("pref"))
def way_right(tac, g, t, foes, own):
    CALLS.append(t["id"])
    return "right", None


CALLS[:] = []
genw3, logsw3, tw3, stw3 = strike(timing=OK, way=way_right, gs1=True)
check("GS1 on: the clear side is the one way_side names (right, not a fixed left)",
      SL._mem(tw3).get("pref", {}).get("A1.1") == ("E1.4", "right"), SL._mem(tw3).get("pref"))
old_way = GS.H5_WAY_ON
GS.H5_WAY_ON = False
try:
    CALLS[:] = []
    genh, logsh, th, sth = strike(timing=OK, way=way_left, gs1=True)
finally:
    GS.H5_WAY_ON = old_way
check("H5_WAY_ON off: way_side is not asked, no side preference", CALLS == [] and bool(genh)
      and SL._mem(th).get("pref", {}).get("A1.1") is None, (CALLS, SL._mem(th).get("pref")))

# ---------------------------------------------------------------- never raises
gene, logse, te, ste = strike(timing=boom)
check("an error in the timing: the strike starts as before (never raises)",
      bool(gene) and gene.get("target") == "E1.4", gene)

# ---------------------------------------------------------------- SU1g (a losing own rider) is not gated
old_pick, old_started, old_gp = RG.pick, RG.started, SU.Support._gen_pick
try:
    SU.Support._gen_pick = lambda self, *a, **k: None
    RG.started = lambda *a, **k: None

    def sg_pick(tac, st, g, foes, s, now):
        return st["by_id"]["E1.4"], st["by_id"]["A1.5"], "SU1g covers A1.5"
    RG.pick = sg_pick
    gens, logss, ts, sts = strike(timing=FAIL)
finally:
    RG.pick, RG.started, SU.Support._gen_pick = old_pick, old_started, old_gp
check("SU1g start (covers a losing own rider) is not gated by the timing",
      bool(gens) and gens.get("target") == "E1.4" and not any("SU1 fix 14.12." in x for x in logss), (gens, logss[-3:]))

# ---------------------------------------------------------------- the hook is one call in Support.general
src = open(SU.__file__, encoding="utf-8").read()
check("hook: one su1_gate call in Support.general behind SU1_GATE_ON",
      src.count("SU1_GATE_ON and not su1_gate(") == 1, src.count("su1_gate("))

print("RESULT riderfix_1412: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
