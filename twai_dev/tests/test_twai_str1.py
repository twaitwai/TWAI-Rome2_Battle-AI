"""test_twai_str1.py - STR1: Tactician.power from unit stats, current men, fatigue and morale (twai_strength.py), cost
only as the fallback; the forecast (GN1, SU1 cover, F5) with busy own units and the GP flank factor. Types are picked
from twai_units.json by role and stats in code. Start: python twai_dev\\tests\\test_twai_str1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_forecast as FC
import twai_strength as S
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
SWITCH = S.STR1_ON
T.H1_ON = False   # the stub below stands in for tac.h1


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def pick(role, frac=0.5, cond=None):
    """The type at quantile frac of the per-man quality among the db units of role (with stats and cost)."""
    ts = sorted((S.q(DB, k), k) for k, d in DB.data.items() if d.get("role") == role and "melee_attack" in d
                and d.get("cost") and d.get("men") and (cond is None or cond(d)))
    return ts[min(len(ts) - 1, int(frac * len(ts)))][1]


def mounted(d):
    return d.get("category") == "cavalry"


# 20261207_191928 (types not in the logs except A1.1 Ven_Elite_Cavalry and E1.1 Rom_General: picked by role here)
LIGHT = pick("missile_cav")                       # A1.10, the light rider
GEN = pick("general", 0.5, mounted)               # E1.1, the owner's general bodyguard
SHOCK = pick("shock_cav")                         # E1.10, a medium shock rider
OWN_GEN = pick("shock_cav", 0.75)                 # A1.1 (an elite shock rider as general)
FOOT = pick("melee_inf")                          # A1.5 and E1.7
TYPES = {"A1.1": (OWN_GEN, "cav"), "A1.10": (LIGHT, "cav"), "A1.5": (FOOT, "inf"), "A1.6": (SHOCK, "cav"),
         "E1.1": (GEN, "cav"), "E1.10": (SHOCK, "cav"), "E1.7": (FOOT, "inf")}


def unit(uid, x, z, men, typ=None):
    t, kind = TYPES.get(uid, (typ, "inf"))
    return {"id": uid, "side": uid[0], "type": typ or t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None):
        self.scores = scores or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


class Fat:
    def __init__(self, lv=None):
        self.lv = lv or {}

    def level(self, uid, default=None):
        return self.lv.get(uid, default)


def tactician(logs, scores=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.10": "hammer_right", "A1.5": "line1", "A1.6": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores)
    return t


def val(t, uid, typ, men, lv=None):
    t.fatigue = Fat({uid: lv}) if lv is not None else Fat()
    return S.unit_value(t, unit(uid, 0, 0, men, typ))


logs = []
t = tactician(logs)
S.STR1_ON = True
# ---- unit values ---------------------------------------------------------------------------------------------
a, b = val(t, "A1.20", FOOT, 160), val(t, "A1.21", FOOT, 160)
check("two equal units with equal men: equal value", abs(a - b) < 1e-9 and a > 0, (a, b))
r = val(t, "A1.20", FOOT, 60) / val(t, "A1.21", FOOT, 90)
check("two equal units: value ratio = men ratio (60 against 90)", abs(r - 60 / 90.0) < 1e-9, r)
f0, f3, f5 = val(t, "A1.20", SHOCK, 80, 0), val(t, "A1.20", SHOCK, 80, 3), val(t, "A1.20", SHOCK, 80, 5)
check("tired (fatigue level 3) < fresh, exhausted (5) < tired", f5 < f3 < f0, (f0, f3, f5))
t.fatigue = Fat()
t.h1 = H1({"A1.20": 70})
w = S.unit_value(t, unit("A1.20", 0, 0, 160, FOOT))
t.h1 = H1()
check("wavering (H1 break score 70) < steady, factor 0.65", abs(w / a - 0.65) < 1e-9, w / a)
lc = val(t, "A1.20", LIGHT, 80)
check("shock cavalry > missile cavalry at equal men", val(t, "A1.21", SHOCK, 80) > 1.2 * lc,
      (SHOCK, LIGHT, val(t, "A1.21", SHOCK, 80), lc))
check("melee cavalry > missile cavalry at equal men", val(t, "A1.21", pick("melee_cav"), 80) > lc)
check("the elite shock rider > the medium shock rider at equal men",
      val(t, "A1.21", OWN_GEN, 80) > val(t, "A1.20", SHOCK, 80))
# an expensive unit with weaker stats is not favoured by its cost (same role, same men)
mi = [(DB.get(k)["cost"] / float(DB.get(k)["men"]), S.q(DB, k), k) for k, d in DB.data.items()
      if d.get("role") == "melee_inf" and "melee_attack" in d and d.get("cost") and d.get("men")]
pair = next(((x, y) for x in sorted(mi, reverse=True)[:200] for y in mi if x[0] > 1.5 * y[0] and x[1] < 0.8 * y[1]),
            None)
check("an expensive but weaker unit gets the lower value", pair is not None and
      val(t, "A1.20", pair[0][2], 100) < val(t, "A1.21", pair[1][2], 100), pair)
g1 = S.unit_value(t, unit("E1.1", 0, 0, 75))
g2 = S.unit_value(t, dict(unit("E1.1", 0, 0, 75), id="E1.99", general=False))
check("a general's bodyguard keeps its real stats (same value with and without the general flag)",
      abs(g1 - g2) < 1e-9 and g1 > 0, (g1, g2))
rs = sorted(S.k_role(DB, "melee_inf") * S.q(DB, k) * d["men"] / d["cost"] for k, d in DB.data.items()
            if d.get("role") == "melee_inf" and "melee_attack" in d and d.get("cost") and d.get("men"))
check("the value stays on the cost scale (melee_inf: median value / cost 0.5 .. 2)", 0.5 < rs[len(rs) // 2] < 2.0,
      rs[len(rs) // 2])
# ---- fallback ----------------------------------------------------------------------------------------------------
DB.data["__str1_nostats"] = {"cost": 500, "men": 100, "role": "melee_inf"}
logs[:] = []
v1 = S.unit_value(t, unit("A1.30", 0, 0, 50, "__str1_nostats"))
v2 = S.unit_value(t, unit("A1.31", 0, 0, 25, "__str1_nostats"))
check("a unit without stats falls back to cost x men share (500 x 0.5, 500 x 0.25)",
      abs(v1 - 250) < 1e-9 and abs(v2 - 125) < 1e-9, (v1, v2))
check("one STR1 log line per battle and fallback type", sum("STR1:" in x and "no unit stats" in x for x in logs) == 1,
      logs)
ok = True
try:
    bad = S.unit_value(t, {"id": "A1.32", "type": FOOT, "men": None})
except Exception:  # noqa
    ok, bad = False, None
check("never raises (men None)", ok and bad is not None, bad)
del DB.data["__str1_nostats"]
# ---- switch off (Tactician.power hook) ------------------------------------------------------------------------------
S.STR1_GLOBAL_ON = False
same = all(abs(t.power(unit(u, 0, 0, m)) - S.old_power(t, unit(u, 0, 0, m))) < 1e-9 and
           abs(t.power(unit(u, 0, 0, m)) - DB.get(TYPES[u][0])["cost"] * min(1.0, m / float(DB.get(TYPES[u][0])["men"])))
           < 1e-9 for u, m in (("A1.1", 75), ("A1.5", 120), ("E1.10", 60)))
check("STR1_GLOBAL_ON off (default): Tactician.power is exactly the old cost x men share", same)
S.STR1_GLOBAL_ON = True
check("STR1_GLOBAL_ON on: Tactician.power is unit_value",
      abs(t.power(unit("A1.5", 0, 0, 120)) - S.unit_value(t, unit("A1.5", 0, 0, 120))) < 1e-9)
S.STR1_GLOBAL_ON = False
# ---- scale band and elephants --------------------------------------------------------------------------------------
# STR1 fix 09.12.: fitted combat model (owner): no melee_inf type lies above 2 x the band edge any more, any type
# above the band edge shows the clamp
odd = next(k for k, d in sorted(DB.data.items()) if "melee_attack" in d and d.get("role") == "melee_inf"
           and (S.off_scale(DB, k) or 0) > S.SCALE_BAND[1])
logs[:] = []
d = DB.get(odd)
vo = S.unit_value(t, unit("E1.40", 0, 0, d["men"], odd))
check("a type on another stat scale is clamped to %.0f x its cost, one STR1 line" % S.SCALE_BAND[1],
      abs(vo - S.SCALE_BAND[1] * d["cost"]) < 1e-6 and sum("off the scale" in x for x in logs) == 1, (odd, vo, logs))
ele = pick("elephant")
check("an elephant keeps its cost value (owner question)",
      abs(S.unit_value(t, unit("E1.41", 0, 0, 30, ele)) - S.old_power(t, unit("E1.41", 0, 0, 30, ele))) < 1e-9)


# ---- forecast: the game-test scene 20261207_191928 -------------------------------------------------------------
def fc(pos, u, mates=(), on=True):
    S.STR1_ON = on
    lg = []
    tt = tactician(lg)
    st = scene(300, pos)
    tt.tick = 300
    tt.observe(st)
    go, r = FC.decide(tt, st, st["by_id"][u], st["by_id"]["E1.1"], tt.foes(st), tt.own(st), mates=mates, who="GN1")
    S.STR1_ON = SWITCH
    line = next((x for x in lg if "forecast %s vs E1.1" % u in x and x.startswith("GN1")), "")
    return go, r, line, [x for x in lg if x.startswith("STR1:")]


P1 = {"A1.10": (130, 90, 90), "E1.1": (200, 100, 75), "E1.10": (215, 100, 75), "A1.1": (-100, -100, 75)}
go, r, line, s1 = fc(P1, "A1.10")
check("scene: the light rider A1.10 against the general E1.1 plus the shock rider E1.10: no-go, ratio < 1",
      not go and r < 1.0, (r, line))
# A1.1 with A1.5 (a mate, in melee with E1.7 40 m off E1.1) against E1.1 + E1.10
P2 = {"A1.1": (200, 80, 75), "A1.5": (150, 60, 225), "E1.7": (150, 72, 200), "E1.1": (200, 100, 75),
      "E1.10": (215, 100, 75)}
go, r, line, s1 = fc(P2, "A1.1", ("A1.5",))
check("scene: the general A1.1 with A1.5 (busy with E1.7) against E1.1 + E1.10: no-go", not go and r < FC.FC_GO_R,
      (r, line, s1))
check("scene: A1.5 is left out of the own side and named in the STR1 line",
      "own A1.1," in line and any("A1.5 fights E1.7, weight 0.0" in x for x in s1), (line, s1))
go0, r0, line0, _ = fc(P2, "A1.1", ("A1.5",), on=False)
check("switch off: the forecast counts A1.5 as before", "own A1.1+A1.5" in line0, line0)
# A1.5 fights a helper of E1.1 (E1.7 within 35 m of E1.1): it counts with FC_BUSY_W, as busy enemies do
P3 = dict(P2, **{"A1.5": (175, 100, 225), "E1.7": (185, 100, 200)})
go, r, line, s1 = fc(P3, "A1.1", ("A1.5",))
check("an own unit fighting a helper counts with FC_BUSY_W", "own A1.1+A1.5" in line and
      any("A1.5 fights helper E1.7, weight %.1f" % FC.FC_BUSY_W in x for x in s1), (line, s1))
# two own riders against one: GP flank 1.2
P4 = {"A1.1": (200, 80, 75), "A1.6": (215, 82, 75), "E1.1": (200, 100, 75)}
go, r, line, s1 = fc(P4, "A1.1")
check("two own riders on one enemy: GP flank 1.20 in the ratio", any("flank 1.20" in x for x in s1), (line, s1))

# ---- full step guard -----------------------------------------------------------------------------------------------
for on in (True, False):
    S.STR1_ON = on
    lg = []
    tt = tactician(lg)
    ok, err = True, ""
    try:
        for k in range(6):
            tt.step(scene(400 + k, dict(P2, **{"A1.10": (100, 20, 90), "A1.6": (120, 30, 75)})), {})
    except Exception as e:  # noqa
        ok, err = False, "%s: %s" % (type(e).__name__, e)
    check("Tactician.step 6 ticks, switch %s: no exception, no STR1 or forecast error" % ("on" if on else "off"),
          ok and not any("STR1:" in x and "error" in x or "forecast error" in x for x in lg),
          (err, [x for x in lg if "error" in x][:3]))
S.STR1_ON = SWITCH

print("%d checks, %d failed" % (len(done), len(fails)))
raise SystemExit(len(fails))
