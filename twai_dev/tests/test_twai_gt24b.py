"""test_twai_gt24b.py - game test 20261123_151227, follow-up: SO1 (the attacker's block does not stand before a waiting
enemy, twai_standoff.py), RN1 (forming phase at a run, twai_formrun.py), CS1e (CS1 does not take an MC1 cover rider).
Synthetic scenes in metres, line faces +z from the anchor (0, 0). Start: python twai_dev\tests\test_twai_gt24b.py"""
import _twaipath  # noqa: F401,E402
import os
import sys

import twai_formrun as RN
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_standoff as SO
import twai_tactics as T
import twai_cavsweep as CSW

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General"
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, ez=130.0):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, -42, 0), unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 42, 0),
          unit("E1.1", SWORD, -20, ez), unit("E1.2", SWORD, 40, ez)]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}


def tactician(logs, st, phase="engage", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def wall(t, st):
    g = [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.6"], "task": "move", "to": [0, 0], "shape": "line",
          "face": [0, 300], "run": False}]
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, g, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return g


def run(t, secs, ez=130.0, t0=100):
    for k in range(secs + 1):
        st = scene(t0 + k, ez)
        t.tick = st["tick"]
        wall(t, st)
        SO.update(t, st, t.foes(st))
    return st


print("--- SO1")
logs = []
st = scene(100)
t = tactician(logs, st)
t.directives = {}
run(t, 10)
check("1a no directive before SO1_STAND_S", not t.directives, t.directives)
run(t, 40)
check("1b a block member gets the attack directive after the stand-off (his foot 130 m ahead, not closing)",
      bool(t.directives) and any("SO1: stand-off" in l for l in logs), (t.directives, logs[-3:]))
d = list(t.directives.values())[0][0] if t.directives else {}
check("1c the directive attacks the nearest enemy foot, why SO1", d.get("action") == "attack" and d.get("target") in
      ("E1.1", "E1.2") and str(d.get("why")).startswith("SO1"), d)
n = len(t.directives)
logs.clear()
run(t, 5, t0=141)
check("1d no second directive while the first one runs", len(t.directives) == n and not any("SO1" in l for l in logs))

t2 = tactician([], st)
t2.directives = {}
SO.SO1_ON = False
run(t2, 50)
SO.SO1_ON = True
check("1e switch off: nothing", not t2.directives)
t3 = tactician([], st, posture="defend")
t3.directives = {}
run(t3, 50)
check("1f posture defend: no SO1 (DA1's case)", not t3.directives)
t4 = tactician([], st, phase="hold")
t4.directives = {}
run(t4, 50)
check("1g phase hold: no SO1", not t4.directives)
t5 = tactician([], st)
t5.directives = {}
run(t5, 50, ez=25.0)   # his foot 25 m away: inside SO1_CONTACT_M (40 m), a contact: no directive
check("1h his foot within 40 m of the block (contact): no SO1", not t5.directives, t5.directives)
t6 = tactician([], st)
t6.directives = {}
for k in range(60):   # his foot closes in at 1 m/s: no stand-off
    s6 = scene(100 + k, 330.0 - k)
    t6.tick = s6["tick"]
    wall(t6, s6)
    SO.update(t6, s6, t6.foes(s6))
check("1i his foot closing in at 1 m/s: no SO1", not t6.directives, t6.directives)
t7 = tactician([], st)
t7.directives = {}
run(t7, 50, ez=450.0)
check("1j his foot 450 m away (beyond SO1_MAX_M): no SO1", not t7.directives)
tb = tactician([], st)
tb.plan = None
SO.update(tb, st, [])
check("1k no plan: no error, nothing", True)
check("1l defaults: on, 25 s, 300 m", SO.SO1_ON and SO.SO1_STAND_S == 25 and SO.SO1_MAX_M == 300.0)

print("--- RN1")
stf = scene(10, ez=400.0)
tf = tactician([], stf, phase="form")
gs = [{"name": "Line 1", "units": ["A1.3", "A1.2"], "task": "move", "to": [0, 0], "run": False},
      {"name": "Claude: A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.1", "run": False}]
RN.apply(tf, stf, gs, tf.foes(stf))
check("2a phase form, enemy 400 m away: the move group runs", gs[0]["run"] is True, gs[0])
check("2b an attack group is left alone", gs[1]["run"] is False)
tf2 = tactician([], stf, phase="advance")
gs2 = [{"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [0, 0], "run": False}]
RN.apply(tf2, stf, gs2, tf2.foes(stf))
check("2c phase advance: unchanged", gs2[0]["run"] is False)
stn = scene(10, ez=120.0)
tn = tactician([], stn, phase="form")
gs3 = [{"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [0, 0], "run": False}]
RN.apply(tn, stn, gs3, tn.foes(stn))
check("2d enemy within 200 m: walks", gs3[0]["run"] is False)
RN.RN1_ON = False
gs4 = [{"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [0, 0], "run": False}]
RN.apply(tf, stf, gs4, tf.foes(stf))
RN.RN1_ON = True
check("2e switch off: unchanged", gs4[0]["run"] is False)

print("--- CS1e")
class Cov:
    @staticmethod
    def covers(tac):
        return {"A1.5": "A1.4"}
CSW._mod_orig = CSW._mod
CSW._mod = lambda name: Cov if name == "twai_mcavcover" else CSW._mod_orig(name)
check("3a the MC1 cover rider is covering", CSW._covering(None, "A1.4") is True)
check("3b another rider is not", CSW._covering(None, "A1.9") is False)
CSW._mod = CSW._mod_orig
check("3c an error gives False", CSW._covering(None, "A1.4") is False)
check("3d switch default on", CSW.CS1E_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
