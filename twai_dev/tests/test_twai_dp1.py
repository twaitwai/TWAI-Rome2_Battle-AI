"""test_twai_dp1.py - DP1: pikes 5 ranks, hoplites 6 ranks deep in field battles (twai_depth.py, owner rule karte
spears.14, 22.11.): widths from the json spacing, measured fallback, no spacing, members, executor orders (facing move,
halt-as-move, PA1 detour, free-form, attack), siege state unchanged, hysteresis, melee, resend stability, switch off,
twai_units_build spacing from a fake db. Synthetic scenes in metres, types from twai_units.json; the json spacing is
set in the test (the json has no spacing until AB1 rebuilds it).
Start: python twai_dev\\tests\\test_twai_dp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_depth as DP
import twai_exec as X
import twai_tactics as T
import twai_units_build as UB

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, TRI, PED = "Gre_Bronze_Shield_Pike", "AOR_9_Campanian_Hoplites", "Rom_Triarii", \
    "Rom_Pedites_Extraordinarii_Early_Allied"
SWORD, SPEAR, GEN = "Gal_Shortswordsmen", "AOR_10_Greek_Colonist_Levies", "Rom_General"
NOSP = "DP1_test_hoplite_no_spacing"
# game data spacing (unit_spacings: pikemen 0.8 m, hoplite 0.86 m); Pedites without spacing: measured fallback
for k, sp in ((PIKE, [0.8, 1.0]), (HOP, [0.86, 1.08]), (TRI, [0.86, 1.08]), (PED, None)):
    DB.data[k]["spacing"] = sp
DB.data[NOSP] = dict(DB.data[HOP], spacing=None, rank_depth=None)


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


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1",
               "A1.6": "line1", "A1.7": "line1", "A1.8": "line1"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.notes = {}
    return t


def army(tick=5, men=None, enemy_z=600.0, widths=None):
    men, widths = men or {}, widths or {}
    spec = [("A1.1", GEN, 0, -80), ("A1.2", PIKE, 0, 0), ("A1.3", HOP, 50, 0), ("A1.4", TRI, -50, 0),
            ("A1.5", PED, 100, 0), ("A1.6", SWORD, -100, 0), ("A1.7", SPEAR, 150, 0), ("A1.8", NOSP, -150, 0)]
    us = [unit(i, ty, x, z, men.get(i, 150), widths.get(i, 40.0)) for i, ty, x, z in spec]
    us += [unit("E1.1", SWORD, -60, enemy_z), unit("E1.2", SWORD, 60, enemy_z)]
    return scene(tick, us)


def run_exec(st, groups, dp=True):
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": [dict(g) for g in groups]}, st)
    old = DP.DP1_ON
    DP.DP1_ON = dp
    try:
        return ex, ex.step(st)
    finally:
        DP.DP1_ON = old


LINE = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7"], "task": "move", "to": [0, 0],
         "shape": "line", "face": [0, 300]}]
HOLD = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6"], "task": "halt"}]

print("--- 1. twai_units_build: spacing from unit_spacings (fake db)")


class Row(dict):
    def __missing__(self, k):
        return None


class FakeDB:
    T = {"land_units": [Row(key="pk", spacing="pikemen", primary_melee_weapon="w", man_entity="e", shield="s",
                            **{"class": "inf_pik"}, category="inf_melee", rank_depth=12),
                        Row(key="sw", spacing="nope", primary_melee_weapon="w", man_entity="e", shield="s",
                            **{"class": "inf_mel"}, category="inf_melee", rank_depth=10)],
         "main_units": [Row(unit="PK", land_unit="pk", num_men=160), Row(unit="SW", land_unit="sw", num_men=160)],
         "unit_spacings": [Row(key="pikemen", close_formation_spacing_horizontal=0.8,
                               close_formation_spacing_vertical=1.0)]}

    def rows(self, t):
        return self.T.get(t, [])

    def index(self, t, key="key"):
        return {r[key]: r for r in self.rows(t)}

    def group(self, t, key):
        g = {}
        for r in self.rows(t):
            g.setdefault(r[key], []).append(r)
        return g

    def text(self, k, default=None):
        return default


units, _ab = UB.build(FakeDB())
check("build: pike land unit gets spacing [0.8, 1.0] from unit_spacings", units["PK"].get("spacing") == [0.8, 1.0],
      units["PK"].get("spacing"))
check("build: unknown spacing key gives None", "spacing" in units["SW"] and units["SW"]["spacing"] is None,
      units["SW"].get("spacing"))
check("unit_spacings is not a battle table (pack detection unchanged)", "unit_spacings" not in UB.BATTLE_TABLES)

print("--- 2. members and widths from data spacing")
logs = []
t = tactician(logs)
st = army(men={"A1.2": 90, "A1.3": 70, "A1.4": 60, "A1.5": 160}, widths={"A1.2": 6.0, "A1.5": 20.0})
ks = {u["id"]: DP.kind(t, u) for u in st["units"] if u["side"] == "A"}
check("pike is a pike, Campanian hoplites a hoplite", ks["A1.2"] == "pike" and ks["A1.3"] == "hoplite", ks)
check("Triarii and Pedites Extraordinarii count as hoplites", ks["A1.4"] == "hoplite" and ks["A1.5"] == "hoplite", ks)
check("swords, plain spears and the general are no members", ks["A1.6"] is None and ks["A1.7"] is None
      and ks["A1.1"] is None, ks)
w = DP.widths(t, st)
check("pike 90 men, 5 ranks, 0.8 m: width 18 x 0.8 = 14.4 m", abs(w.get("A1.2", 0) - 14.4) < 1e-6, w)
check("hoplite 70 men, 6 ranks, 0.86 m: width 12 x 0.86 = 10.32 m", abs(w.get("A1.3", 0) - 10.32) < 1e-6, w)
check("Triarii 60 men, 6 ranks: width 10 x 0.86 m", abs(w.get("A1.4", 0) - 8.6) < 1e-6, w)
check("log line of the pike", any(l == "DP1: A1.2 pike 5 ranks: 90 men, spacing 0.80 m (data), width 6 -> 14.4 m"
                                  for l in logs), [l for l in logs if l.startswith("DP1:")])

print("--- 3. measured fallback and no spacing")
# Pedites: no json spacing, first state width 20 m with 160 men at json rank_depth 8 = 20 files: 1.0 m per file
check("Pedites measured: 160 men / 6 ranks = 27 files x 1.0 m = 27 m", abs(w.get("A1.5", 0) - 27.0) < 1e-6
      and any("A1.5 hoplite 6 ranks" in l and "(measured)" in l for l in logs), w.get("A1.5"))
for k in (6, 7):
    DP.widths(t, army(k, men={"A1.2": 90, "A1.3": 70, "A1.4": 60, "A1.5": 160}))
check("no spacing (no json spacing, no rank_depth): no width, logged once; swords and spears none", "A1.8" not in w and sum(
    1 for l in logs if l.startswith("DP1: no spacing for A1.8 (%s)" % NOSP)) == 1 and "A1.6" not in w
      and "A1.7" not in w, [l for l in logs if "A1.8" in l])

print("--- 4. executor orders")
st = army(men={"A1.2": 90, "A1.3": 70})
lg = []
t = tactician(lg)
st["dp1_width"] = DP.widths(t, st)
_ex, on = run_exec(st, LINE)
st_off = army(men={"A1.2": 90, "A1.3": 70})
_ex, off = run_exec(st_off, LINE, dp=False)
check("facing move of the pike carries 14.4 m", on["A1.2"][0] == "move" and on["A1.2"][4] is not None
      and abs(on["A1.2"][5] - 14.4) < 1e-6, on["A1.2"])
_WS = __import__("twai_slotwidth")
_WS.WS1_ON = False   # WS1 (Fix 30.11.) moves every slot of the line by the DP1 widths; this check is DP1's order rule
_ex, on0 = run_exec(st, LINE)
_WS.WS1_ON = True
check("sword and spear moves unchanged (same as DP1 off; with WS1 only their slots move, no width)",
      on0["A1.6"] == off["A1.6"] and on0["A1.7"] == off["A1.7"] and on["A1.6"][5] is None and on["A1.7"][5] is None,
      (on0["A1.6"], off["A1.6"], on["A1.6"]))
_ex, hold = run_exec(st, HOLD)
check("halt-as-move of the hoplite carries 10.32 m", hold["A1.3"][0] == "halt" and len(hold["A1.3"]) == 5
      and abs(hold["A1.3"][4] - 10.32) < 1e-6, hold["A1.3"])
s2 = {"dp1_width": {"A1.2": 14.4}}
u2 = {"id": "A1.2"}
check("PA1 5-tuple detour move gets the width appended", DP.apply(u2, ("move", 1.0, 2.0, "walk", 90.0), s2)
      == ("move", 1.0, 2.0, "walk", 90.0, 14.4))
check("free-form move, pure halt, point halt and attack unchanged",
      DP.apply(u2, ("move", 1.0, 2.0, "walk", None, None), s2) == ("move", 1.0, 2.0, "walk", None, None)
      and DP.apply(u2, ("halt",), s2) == ("halt",) and DP.apply(u2, ("halt", 1.0, 2.0, None, None), s2)
      == ("halt", 1.0, 2.0, None, None) and DP.apply(u2, ("attack", "E1.1", "melee"), s2) == ("attack", "E1.1", "melee"))
st_siege = army(men={"A1.2": 90, "A1.3": 70})   # no st["dp1_width"]: siege or street fight
ex_a, sa = run_exec(st_siege, LINE)
ex_b, sb = run_exec(army(men={"A1.2": 90, "A1.3": 70}), LINE, dp=False)
la = sorted(ex_a.order_lines(st_siege, sa))
lb = sorted(ex_b.order_lines(st_siege, sb))
check("state without dp1_width (siege): order lines byte-identical to DP1 off", la == lb and la, (la, lb))

print("--- 5. hysteresis, melee, resend stability")
lg = []
t = tactician(lg)
DP.widths(t, army(10, men={"A1.2": 90}))
w1 = DP.widths(t, army(11, men={"A1.2": 85}))   # 17 x 0.8 = 13.6 m, 0.8 m from 14.4: kept
check("85 men: 13.6 m is within 3 m of 14.4 m, width kept", abs(w1["A1.2"] - 14.4) < 1e-6, w1["A1.2"])
w2 = DP.widths(t, army(12, men={"A1.2": 70}))   # 14 x 0.8 = 11.2 m, 3.2 m from 14.4: new
check("70 men: 11.2 m is more than 3 m away, new width", abs(w2["A1.2"] - 11.2) < 1e-6, w2["A1.2"])
melee = army(13, men={"A1.2": 40}, enemy_z=600.0)
melee["by_id"]["E1.2"].update(x=0.0, z=15.0)   # an enemy 15 m in front of the pike
w3 = DP.widths(t, melee)
check("in melee: no new width (40 men would give 6.4 m), the last stays", abs(w3["A1.2"] - 11.2) < 1e-6, w3["A1.2"])
lg2 = []
t2 = tactician(lg2)
mel2 = army(1, men={"A1.2": 90})
mel2["by_id"]["E1.2"].update(x=0.0, z=15.0)
check("first seen in melee: no width at all", "A1.2" not in DP.widths(t2, mel2), DP.widths(t2, mel2))
# resend churn: the state width becomes the ordered width; the line slots read it; no second line for the pike
lg3 = []
t3 = tactician(lg3)
ex = X.Executor()
sent = []
for k in range(20, 26):
    sk = army(k, men={"A1.2": 90, "A1.3": 70},
              widths={} if k == 20 else {"A1.2": 14.4, "A1.3": 10.3})
    sk["dp1_width"] = DP.widths(t3, sk)
    if k == 20:
        ex.set_plan({"intent": "t", "groups": [dict(g) for g in LINE]}, sk)
    sent += [l for l in ex.order_lines(sk, ex.step(sk)) if l.startswith("o=A1.2,") or l.startswith("o=A1.3,")]
check("6 ticks with the state width = ordered width: one order line per member, no churn", len(sent) == 2, sent)

print("--- 6. switch off and the tactician hook")
old = DP.DP1_ON
DP.DP1_ON = False
try:
    check("switch off: widths() empty", DP.widths(tactician([]), army(30, men={"A1.2": 90})) == {})
    sf = army(31, men={"A1.2": 90})
    tt = tactician([])
    tt.step(sf, {})
    off_key = "dp1_width" in sf
finally:
    DP.DP1_ON = old
sn = army(31, men={"A1.2": 90})
tt = tactician([])
tt.step(sn, {})
check("Tactician.step (field) writes st['dp1_width'] with the pike, none with the switch off",
      not off_key and abs((sn.get("dp1_width") or {}).get("A1.2", 0) - 14.4) < 1e-6, (off_key, sn.get("dp1_width")))

print("\n%d checks, %d FAIL" % (N[0], len(fails)) + ("" if not fails else ": " + ", ".join(fails)))
raise SystemExit(len(fails))
