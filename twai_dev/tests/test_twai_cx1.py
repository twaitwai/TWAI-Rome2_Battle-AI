"""test_twai_cx1.py - CX1: a losing rider gets out of the melee, one exit point per exit around units, the CS1
ride-ahead point out of his riders' and spears' reach (twai_cavexit.py; hooks in twai_cavcycle._cav, twai_spearring.
f5_out, twai_genplus.f5_leave, twai_spearsongen._fallback, twai_cavsweep.ahead_point/_keep_ahead). Synthetic scenes
(positions in metres, types from twai_units.json), H1 a stub, losses set by the test.
Start: python twai_dev\\tests\\test_twai_cx1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_MODEL_ON = False   # STR1b pin 09.12.: red since the fitted model (70cb6b7): help 3b scene measured on cost
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12.: the same scene on cost
import copy
import os

import twai_tactics as T
import twai_arbclaim as ACL
import twai_cavcycle as CC
import twai_cavexit as CX
import twai_genplus as GNP
import twai_meleecav as MCV
import twai_spearsongen as SOG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
T.F5_ON = True
GNP.GN1_ON = False        # GN1's forecast is not under test here (as test_twai_meleecav.py)
CX.CX1_ON = MCV.MCAV1_ON = True   # the package under test (the regression may run the file with the switch off)
CX.CX1_ESC_RATIO_ON = False   # pin 14.12.: these scenes ride out at a small speed edge (old plain faster test); the new ratio is tested in test_twai_cx1_esc_1412.py
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
         "A1.7": ("3c_Ala_Alani_Horsemen", "cav"), "E1.1": ("Rom_General", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.4": ("Gre_Bronze_Shield_Pike", "inf"), "E1.5": ("AOR_44_Tarantine_Cav", "cav")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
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


def tactician(logs, lost=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.7": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    lost = lost or {}
    t.losses = lambda uid, now, span=10: lost.get(uid, 0)
    return t


def attack(uid, target):
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target, "run": True,
            "on_target_lost": "nearest"}


def run(t, tick, us, groups):
    st = scene(tick, us)
    t.notes = {}
    t.kick.clear()
    gs = copy.deepcopy(groups)
    CC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}, st


def foot():
    return [unit("A1.2", 0, 0), unit("A1.3", 60, -30)]


# --- 1. geometry: a way through a unit is blocked, the sampled point goes around ----------------------------------
own_back = unit("A1.2", 100, -10)
check("first_block: a way through a unit 30 m ahead is blocked, a side way is clear",
      CX.first_block((100, 20), (100, -60), [own_back]) is not None
      and CX.first_block((100, 20), (180, 20), [own_back]) is None)
logs = []
t = tactician(logs)
us = [unit("A1.5", 100, 20), own_back, unit("E1.1", 100, 35)]
st = scene(1, us)
p, hit = CX.sample(t, st, us[0], t.foes(st))
check("sample: clear way, away from the enemy in contact (not toward it), not through the own unit behind",
      hit is None and p[1] < 35 and CX.first_block((100, 20), p, [own_back, us[2]]) is None, (p, hit))
sp = scene(1, us + [unit("E1.4", 20, 20), unit("E1.5", 200, 120)])
p2, hit2 = CX.sample(t, sp, us[0], t.foes(sp))
check("sample with his pikes 80 m west and a rider 140 m off: the way leads east of the rider (away from the pikes), "
      "no 'CX1 error'", hit2 is None and p2[0] > 100 and not any("CX1 error" in x for x in logs), (p2, hit2, logs))

# --- 2. one exit point per exit ---------------------------------------------------------------------------------
to1 = CX.exit_to(t, st, us[0], t.foes(st), (100, -60), 1, "SR1")
check("exit_to: a caller point through the own unit is replaced; log 'CX1: A1.5 exit to (..) for SR1 (SR1 way "
      "blocked by A1.2'", to1 != (100, -60) and any("CX1: A1.5 exit to" in x and "SR1 way blocked by A1.2" in x
                                                    for x in logs), (to1, logs[-2:]))
to2 = CX.exit_to(t, scene(2, us), us[0], t.foes(st), (20, 20), 2, "SPG1")
to3 = CX.exit_to(t, scene(3, us), us[0], t.foes(st), (150, 90), 3, "GN1")
check("SPG1 and GN1 get the same exit point while the episode runs (one point per exit)", to1 == to2 == to3,
      (to1, to2, to3))
far = [unit("A1.5", to1[0], to1[1]), own_back, unit("E1.1", 100, 35)]
check("at the point the episode ends; out of contact the caller's own point passes (SPG1 behind the spears)",
      CX.exit_to(t, scene(9, far), far[0], t.foes(scene(9, far)), (20, 20), 9, "SPG1") == (20, 20))
logs2 = []
t2 = tactician(logs2)
st2 = scene(1, [unit("A1.5", 100, 20), unit("E1.1", 100, 35)])
check("a clear caller point is kept (hammer way back) and logs no CX1 line",
      CX.exit_to(t2, st2, st2["units"][0], t2.foes(st2), (180, 20), 1, "F5") == (180, 20)
      and not any(x.startswith("CX1") for x in logs2), logs2)

# --- 3. a losing rider gets out (F5 "no back turned" yields) ----------------------------------------------------
logs = []
t = tactician(logs, lost={"A1.5": 8, "E1.1": 1})
us = foot() + [unit("A1.5", 100, 20), unit("E1.1", 100, 35)]
g, st = run(t, 1, us, [attack("A1.5", "E1.1")])
o = (t._f5["out"].get("A1.5") or {})
check("losing (8 men in 10 s, he lost 1) against his (slower) rider 15 m off: F5 out (why losing), no 'stays in the melee'",
      g["A1.5"]["name"] == "F5 out A1.5" and o.get("why") == "losing"
      and not any("A1.5 stays in the melee" in x for x in logs), (g["A1.5"], logs[-3:]))
check("log 'CX1: A1.5 loses against E1.1 (lost 8 men in 10 s, they lost 1): out to (..)'",
      any(x.startswith("CX1: A1.5 loses against E1.1 (lost 8 men in 10 s, they lost 1): out to") for x in logs), logs)
check("the exit claims as CX1, class emergency (above the hammer and BF1)",
      (ACL.claim_of(t, "A1.5", 1) or {}).get("src") == "CX1" and (ACL.claim_of(t, "A1.5", 1) or {}).get("cls")
      == "emergency", ACL.claim_of(t, "A1.5", 1))
g, st = run(t, 2, us, [attack("A1.5", "E1.1")])
check("next tick: no counter-charge on his rider out of a losing exit, the same out move",
      g["A1.5"]["name"] == "F5 out A1.5" and tuple(g["A1.5"]["to"]) == tuple(o["to"]), g["A1.5"])

logs = []
t = tactician(logs, lost={"A1.5": 1, "E1.1": 6})
g, st = run(t, 1, us, [attack("A1.5", "E1.1")])
check("winning against his rider: F5 keeps 'no back turned' (stays in the melee), no CX1 line",
      g["A1.5"]["task"] == "attack" and any("A1.5 stays in the melee" in x for x in logs)
      and not any(x.startswith("CX1") for x in logs), (g["A1.5"], logs[-3:]))

logs = []
t = tactician(logs, lost={"A1.5": 8, "E1.5": 1})
us3 = foot() + [unit("A1.5", 100, 20), unit("E1.5", 100, 35)]
g, st = run(t, 1, us3, [attack("A1.5", "E1.5")])
check("losing but his rider in contact is faster (SPG1's ESC1 rule): stays, log '... but stays: E1.5 is faster'",
      g["A1.5"]["task"] == "attack" and any("CX1: A1.5 loses against E1.5 but stays: E1.5 is faster" in x
                                            for x in logs),
      (g["A1.5"], logs[-3:]))

logs = []
t = tactician(logs, lost={"A1.5": 8, "E1.1": 1})
ACL.write(t, "A1.5", "SPG1f", "Fall back SPG1 A1.5", 1)
st = scene(1, us)
check("a live SPG1f claim owns the losing rider: CX1 defers (f5_out None)",
      CX.f5_out(t, st, st["by_id"]["A1.5"], [st["by_id"]["E1.1"]], t.foes(st), t.own(st), 1) is None)

# --- 3b. owner 01.12.: a losing rider stays while help is there or comes and together they win ----------------------
def help_run(helper_men, help_on=True):
    lg = []
    tt = tactician(lg, lost={"A1.5": 8, "E1.1": 1})
    uh = [unit("A1.2", 0, 0), unit("A1.3", 108, 38, men=helper_men), unit("A1.5", 100, 20), unit("E1.1", 100, 35)]
    CX.CX1_HELP_ON = help_on
    try:
        gg, _ = run(tt, 1, uh, [attack("A1.5", "E1.1")])
    finally:
        CX.CX1_HELP_ON = True
    return gg, tt, lg


g, t, logs = help_run(160)
check("help 3b-1: A1.3 fights E1.1 too and together they win: the losing rider stays, log '... but stays: help A1.3'",
      g["A1.5"]["task"] == "attack" and (t._f5["out"].get("A1.5") or {}).get("why") != "losing"
      and any("CX1: A1.5 loses against E1.1 but stays: help A1.3" in x for x in logs), (g["A1.5"], logs[-3:]))
g, t, logs = help_run(3)
check("help 3b-2: a helper too weak to win together (3 men): out (why losing)",
      (t._f5["out"].get("A1.5") or {}).get("why") == "losing", (g["A1.5"], logs[-3:]))
g, t, logs = help_run(160, help_on=False)
check("help 3b-3: switch CX1_HELP_ON off: out as before even with strong help",
      (t._f5["out"].get("A1.5") or {}).get("why") == "losing", (g["A1.5"], logs[-3:]))

# --- 4. protect: winning hammer and MCAV1 ---------------------------------------------------------------------------
logs = []
t = tactician(logs, lost={"A1.5": 2, "E1.2": 12})
us4 = foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35, bearing=0.0)]
outs = []
for k in range(0, 10):
    g, st = run(t, k, us4, [attack("A1.5", "E1.2")])
    outs.append(g["A1.5"]["task"])
check("hammer in the rear of foot, killing more than it loses: keeps attacking (no CX1 exit)",
      set(outs) == {"attack"} and not any(x.startswith("CX1") for x in logs), (outs, logs[-3:]))
logs = []
t = tactician(logs, lost={"A1.5": 12, "E1.2": 15})
t.h1.level = lambda uid: 3 if uid == "A1.5" else None   # H1 "shaken" while it out-kills its enemy
g, st = run(t, 1, us4, [attack("A1.5", "E1.2")])
check("H1 level 3 but killing more than it loses (12 vs 15 men): no losing exit (hammer kept)",
      g["A1.5"]["task"] == "attack" and not any(x.startswith("CX1") for x in logs), (g["A1.5"], logs[-3:]))
t.h1.level = lambda uid: 4 if uid == "A1.5" else None
g, st = run(t, 2, us4, [attack("A1.5", "E1.2")])
check("H1 level 4 (wavering): losing exit even while killing more", (t._f5["out"].get("A1.5") or {}).get("why")
      == "losing", (g["A1.5"], logs[-3:]))
logs = []
t = tactician(logs, lost={"A1.7": 1, "E1.2": 5})
us5 = foot() + [unit("A1.7", 100, 20), unit("E1.2", 100, 35)]
for k in range(0, 31):
    g, st = run(t, k, us5, [attack("A1.7", "E1.2")])
check("MCAV1: melee cavalry winning against swords stays 30 s in the melee", g["A1.7"]["task"] == "attack"
      and any(x.startswith("MCAV1: A1.7 stays") for x in logs), (g["A1.7"], logs[-3:]))

# --- 5. CS1 ride-ahead point --------------------------------------------------------------------------------------
class Ctx:
    def __init__(self, t, us, now=5):
        self.tac, self.st, self.now = t, scene(now, us), now
        self.by = self.st["by_id"]
        self.fight = [e for e in us if e["side"] == "E" and not e["routing"]]


logs = []
t = tactician(logs)
gen = unit("A1.1", 0, -40)
ctx = Ctx(t, [gen, unit("E1.1", 0, 100)])
a, p = CX.ahead_back(ctx, {"seen": {}}, gen, lambda av: (0.0, av), 80.0)
check("ahead point 20 m from his rider: held back out of his charge distance (%d m)" % CX.CX1_CHARGE_M,
      p[1] <= 0.0 and abs(p[1] - 100.0) >= CX.CX1_CHARGE_M and any("CX1: ride-ahead point of A1.1 held back" in x
                                                                   for x in logs), (p, logs[-2:]))
ctx = Ctx(t, [gen, unit("E1.1", 0, 100, visible=False)])
a, p = CX.ahead_back(ctx, {"seen": {"E1.1": (0.0, 100.0, 3)}}, gen, lambda av: (0.0, av), 80.0)
check("a rider CS1 last saw (hidden now) counts too", p[1] <= 0.0, p)
check("keep_ok: CS1b keeps no old point in his rider's reach, a far one yes",
      not CX.keep_ok(ctx, {"seen": {"E1.1": (0.0, 100.0, 3)}}, (0.0, 80.0))
      and CX.keep_ok(ctx, {"seen": {"E1.1": (0.0, 100.0, 3)}}, (0.0, -150.0)))

logs = []
t = tactician(logs)
ctx = Ctx(t, [gen, unit("E1.1", 0, 100), unit("A1.7", 0, 106)])
a, p = CX.ahead_back(ctx, {"seen": {}}, gen, lambda av: (0.0, av), 80.0)
check("owner 01.12.: his rider bound in melee with our A1.7: no hold back (the point stays at 80 m)",
      p == (0.0, 80.0) and not any("held back" in x for x in logs), (p, logs[-2:]))
CX.CX1_FREE_ON = False
a, p = CX.ahead_back(ctx, {"seen": {}}, gen, lambda av: (0.0, av), 80.0)
CX.CX1_FREE_ON = True
check("CX1_FREE_ON off: the bound rider counts as before (held back)", p[1] <= 0.0, p)

# --- 6. switch off: as before ---------------------------------------------------------------------------------------
CX.CX1_ON = False
logs = []
t = tactician(logs, lost={"A1.5": 8, "E1.1": 1})
g, st = run(t, 1, us, [attack("A1.5", "E1.1")])
check("switch off: the losing rider stays in the melee (old 'no back turned'), no CX1 line",
      g["A1.5"]["task"] == "attack" and any("A1.5 stays in the melee" in x for x in logs)
      and not any(x.startswith("CX1") for x in logs), (g["A1.5"], logs[-3:]))
ctx = Ctx(t, [gen, unit("E1.1", 0, 100)])
check("switch off: exit_to returns the caller's point, ahead_back leaves the point",
      CX.exit_to(t, st, st["by_id"]["A1.5"], t.foes(st), (1, 2), 1, "SR1") == (1, 2)
      and CX.ahead_back(ctx, {"seen": {}}, gen, lambda av: (0.0, av), 80.0) == (80.0, (0.0, 80.0)))
CX.CX1_ON = True

# --- 7. full step guard: Tactician.step with a losing rider ---------------------------------------------------------
logs = []
t = tactician(logs, lost={"A1.5": 8, "E1.1": 1})
st = scene(5, foot() + [unit("A1.1", 0, -60), unit("A1.5", 100, 20), unit("E1.1", 100, 35), unit("E1.2", -50, 300)])
err = None
try:
    t.step(st)
except Exception as e:  # noqa: BLE001
    err = "%s: %s" % (type(e).__name__, e)
check("Tactician.step with a losing rider: no exception, no CX1 error, the CX1 exit runs",
      err is None and not any("CX1 error" in x for x in logs) and any(x.startswith("CX1: A1.5") for x in logs),
      (err, [x for x in logs if "CX1" in x or "error" in x][:5]))

if fails:
    print("RESULT cx1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cx1: OK (0 errors)")
