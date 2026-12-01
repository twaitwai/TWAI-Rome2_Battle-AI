# -*- coding: utf-8 -*-
"""Z13u: wall docking on the walkway (hint line 28), facing to the dock line (35), free form wall orders, carriers by
absolute width, tower deck ETA, infantry up at the dock in time, archers move along the walkway away from the dock.
Replays the record battle G13r (session 20261106_202800, claude/Befund_Aufzeichnung_G13r.md) with the sides swapped:
TWAI's side A = the owner's Epirus defenders, E = the Roman game AI that attacked (towers E1.2, E1.3, E1.4, ram E1.6).
Needs the Brundisium map (twai_karten, environment variable TWAI_GAME as in test_twai_siege.py) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13u.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import twai_paths as P   # noqa: E402
import twai_siege as SG  # noqa: E402

T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_z13u")
# Z13z4: this test checks the older wall mechanisms (walkway shift, no orders on the wall place, claim after 20 s);
# the Z13z4 defaults (missiles down, drawn long, occupy first) are switched off here and checked in test_twai_z13z4.py
for _k, _v in (("SIEGE_ARCHER_DOWN", False), ("SIEGE_WALL_DRAG", False)):
    if hasattr(T, _k):
        setattr(T, _k, _v)
if hasattr(SG, "ATT_CLAIM_FIRST"):
    SG.ATT_CLAIM_FIRST = False
if hasattr(SG, "ATT_GAL_ON"):
    SG.ATT_GAL_ON = False
if hasattr(SG, "ATT_BURN_ON"):
    SG.ATT_BURN_ON = False
X = load(os.path.join(MOD_CODE, "twai_exec.py"), "exe_z13u")
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)

# ---------------------------------------------------------------- 1. executor: free form orders (no map needed)
print("--- 1. executor: free form wall orders")
ex = X.Executor()
plan = {"intent": "t", "groups": [{"name": "Wall A1.1", "units": ["A1.1"], "task": "move", "to": [10, 20], "shape": "free",
                                   "positions": [{"unit": "A1.1", "x": 10, "z": 20}], "run": True, "free_form": True}]}
u = {"id": "A1.1", "side": "A", "kind": "ranged", "type": "x", "x": 100.0, "z": 100.0, "men": 100, "routing": False,
     "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False, "ammo": 50, "range": 150,
     "width": 20, "idle": False, "alt": 2.0, "bearing": 0.0, "general": False, "spear": False}
st = {"tick": 5, "units": [u], "by_id": {"A1.1": u}, "buildings": {}}
ex.set_plan(plan, st)
lines = ex.order_lines(st, ex.step(st))
check("free form move: point only, no angle and no width (o=A1.1,move,10.0,20.0,run)", lines == ["o=A1.1,move,10.0,20.0,run"], lines)
st2 = dict(st, tick=6)
check("the same free form order is not sent again", ex.order_lines(st2, ex.step(st2)) == [])

if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  sections 2 to 4 (no twai_karten in %s or no twai_units.json)" % KARTEN)
    sys.exit(1 if FAILS else 0)
import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")

# ---------------------------------------------------------------- 2. walkway helpers
print("--- 2. walkway and dock line")
check("the map has the walkway line 28 and the dock line 35", SG.has_walkway(city) and SG.dock_dist(city, 0, 0) is not None)
wp = SG.walk_point(city, -137.0, 51.0)
d28 = SG._nearest(SG._lines(city, 28), *wp)[0]
check("walk_point lies on line 28", d28 < 0.01, d28)
ov = SG.outward(city, wp)
check("outward of the West wall points west (to the dock line)", ov is not None and ov[0] < -0.4, ov)
q = SG.walk_along(city, wp, [wp], 50.0, 160.0)
check("walk_along: a walkway point at least 50 m away", q is not None and math.hypot(q[0] - wp[0], q[1] - wp[1]) >= 50.0, q)

# ---------------------------------------------------------------- 3. replay G13r
print("--- 3. replay of G13r (sides swapped)")
txt = open(os.path.join(HERE, "testdata", "g13r_record_swapped.txt"), encoding="utf-8").read()
ticks = [X.parse_state(b + ("\n" if not b.endswith("\n") else "")) for b in txt.split("\n#\n")]
ticks = [t for t in ticks if t]
LOG = []
t = T.Tactician(T.UnitDB(UNITS), log=lambda s: LOG.append("t%d %s" % (cur[0], s)))
t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
t.city, t.city_ok = city, True
t.place_fn = city.place_of
cur = [0]
carriers_seen, plans, wall_groups = {}, {}, []
ex = X.Executor()
first_lines = {}
for st in ticks:
    st["by_id"] = {u["id"]: u for u in st["units"]}
    cur[0] = st["tick"]
    plan, _abil = t.step(st)
    for eid, g in t.carriers.items():
        carriers_seen.setdefault(eid, []).append((st["tick"], g["kind"], g.get("eta")))
    if plan:
        plans[st["tick"]] = plan
        for g in plan["groups"]:
            if g["name"].startswith("Wall ") and g["task"] == "move":
                wall_groups.append((st["tick"], g))
        ex.set_plan(plan, st)
    for l in ex.order_lines(st, ex.step(st)):
        first_lines.setdefault(l.split(",")[0], []).append(l)

kinds = {e: sorted({k for _t, k, _e in v}) for e, v in carriers_seen.items()}
check("carriers: exactly the narrow units E1.2, E1.3, E1.4, E1.6 (no false ones)", set(kinds) == {"E1.2", "E1.3", "E1.4", "E1.6"}, kinds)
share = {e: sum(1 for _t, k, _e in v if k == "tower") / float(len(v)) for e, v in carriers_seen.items()}
check("E1.2, E1.3, E1.4 are towers (at least 90 %% of the guesses: %s)" % {e: round(x, 2) for e, x in share.items()},
      all(share.get(e, 0) >= 0.9 for e in ("E1.2", "E1.3", "E1.4")), kinds)
last6 = [k for _t, k, _e in carriers_seen.get("E1.6", [])][-20:]
check("E1.6 is a ram on its last 20 s towards the West gate (%s)" % last6, last6 and last6.count("ram") >= 15, last6)
check("E1.3 no carrier after it left its tower (width 15 from t262)", all(tk < 263 for tk, _k, _e in carriers_seen.get("E1.3", [])),
      carriers_seen.get("E1.3", [])[-3:])
e2 = {tk: eta for tk, k, eta in carriers_seen.get("E1.2", [])}
k255 = min(e2, key=lambda k: abs(k - 255)) if e2 else None
real = 303 - (k255 or 0)
check("deck ETA of E1.2 at t%s: %.0f s, real first men on the deck after %d s (within 20 s)" % (k255, e2.get(k255, -1), real),
      k255 is not None and abs(e2[k255] - real) <= 20, e2)

ups = [l for l in LOG if "goes up to the tower dock" in l]
check("infantry goes up to a tower dock before the first men stand on the deck (t303)", ups and int(ups[0].split()[0][1:]) < 303, ups[:3])
on_dock = [l for l in ups if "on the dock, facing out" in l]
beside = [l for l in ups if "beside the dock" in l]
check("one unit on the dock, one beside it", on_dock and beside, ups)
homes = [t.siege_home[uid] for uid in t.wall_def]
dmax = max((SG._nearest(SG._lines(city, 28), *h)[0] for h in homes), default=99)
check("homes of the dock defenders lie on the walkway (max %.2f m from line 28)" % dmax, homes and dmax < 0.5, homes)
shift = [l for l in LOG if "move along the walkway" in l or "no free walkway place" in l]
check("missiles near a dock move along the walkway (or come down without a place) before the deck fills", shift and int(shift[0].split()[0][1:]) < 303, shift[:3])
for l in shift:
    if "move along the walkway" in l:
        uid = l.split()[3]
        h = t.siege_home.get(uid)
        dd = min(math.hypot(h[0] - th["dock"][0], h[1] - th["dock"][1]) for th in t.dock_threats) if (h and t.dock_threats) else 99
        check("new place of %s at least %d m from every dock (%.0f m)" % (uid, T.SIEGE_ARCHER_CLEAR_M, dd), dd >= T.SIEGE_ARCHER_CLEAR_M - 0.5)
        break
bad = [(tk, g) for tk, g in wall_groups if not g.get("free_form") and not (g.get("width") and g["width"] <= T.SIEGE_WALL_WIDTH_MAX)
       and "foot" not in str(t.notes.get(g["units"][0], ""))]
check("wall place orders: free form, or the one turn order with at most %.0f m" % T.SIEGE_WALL_WIDTH_MAX,
      wall_groups and not [x for x in bad if x[1].get("width")], bad[:3])
lines_a = [l for uid in ("A1.9", "A1.10", "A1.11") for l in first_lines.get("o=" + uid, []) if ",move," in l and len(l.split(",")) == 5]
check("the bridge gets point-only move lines for the archers on the walkway", bool(lines_a), first_lines.get("o=A1.10"))
snap = [l for l in LOG if ("Wall snap:" in l and "docked on the walkway" in l) or "stands on its wall place" in l]
check("units standing on their walkway place are logged (Z13y: halt once, then no orders)", bool(snap),
      [l for l in LOG if "Wall snap" in l or "Wall:" in l][:4])
check("no Python error in the replay", not [l for l in LOG if "Traceback" in l or "Error" in l])
print("\n".join(l for l in LOG if "dock" in l or "walkway" in l or "Wall snap" in l or "A1.9 " in l)[:4000])

print("\nall checks passed" if not FAILS else "\n%d FAILED" % len(FAILS))
sys.exit(1 if FAILS else 0)
