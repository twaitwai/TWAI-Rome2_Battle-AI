"""test_twai_gt1.py - GT1: with no campaign data a city map that PB1 only guessed makes no siege (twai_cityproof.py,
hooks in twai_prebattle_check.city_fallback). Replay of game test 20261129_163307: the deployment of tick 1
(testdata/gt1_deploy_state.txt, positions from the plan 1 briefing, unit keys from the session state) against the real
city model settlement_persian_cities/persian_city_a large (twai_mod/data/twai_karten; a stand-in when it is missing).
Start: python twai_dev\\tests\\test_twai_gt1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
import types

import twai_battlefield as BF
import twai_cityproof as CP
import twai_exec as EX
import twai_general2 as G2
import twai_paths as P
import twai_prebattle_check as PC
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TILE = "settlement_persian_cities/persian_city_a"
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class StandIn:
    """Stand-in for persian_city_a large when twai_karten is missing (or TWAI_GT1_STANDIN=1): walled, 7 of the 10 AI
    units inside (as the real model), no deployment zones (zone share None), so points 1.40 as in the game log."""

    def __init__(self):
        self.tile, self.size = TILE, "large"
        self.inside = object()
        self.city = types.SimpleNamespace(deploy={})
        self.plaza, self.plaza_r = (0.0, 0.0), 30.0
        self.bounds = (-700, 700, -700, 700)
        self.gates = []

    def is_inside(self, x, z):
        return x < 100 and z > 150

    def wall_dist(self, x, z):
        return 999.0

    def place_of(self, x, z):
        return "in the stand-in"

    def text(self):
        return "City stand-in (test)."


def real_model():
    if os.environ.get("TWAI_GT1_STANDIN"):
        return None
    try:
        import twai_stadt
        import twai_terrain as TR
        return twai_stadt.CityModel.get(P.data_path(P.game_dir(), TR.KARTEN_DIR), TILE, "large")
    except Exception:  # noqa
        return None


with open(os.path.join(HERE, "testdata", "gt1_deploy_state.txt"), "r", encoding="utf-8") as f:
    ST = EX.parse_state(f.read())
REAL = real_model()
CITY = REAL if REAL is not None else StandIn()
TER = {"none": None}
BF.newest_terrain = lambda game_dir: TER["none"]     # no terrain map of this battle (as in the game test)
GATE_MAP = {"points": [{"kind": "gate", "x": 10, "y": 5}], "terrain": ["....", "..M."]}
OPEN_MAP = {"points": [], "terrain": ["....", ".TT.", "...."]}
HOUSES = {"points": [], "terrain": ["HHHH", "HHHH"]}


def commander(d, logs):
    cm = G2.Commander(G2.NoBackend(), DB, d, logs.append, G2.NullDiag())
    cm._pb1_gone = True          # PB1 screen moved the stale file aside: no wait
    return cm


def replay(d, logs, on=True, t=1000.0):
    """PB1 city_fallback as in the game test: one remembered model, the AI deployment of tick 1."""
    cm = commander(d, logs)
    old_c, old_on = PC.candidates, CP.CITYPROOF_ON
    PC.candidates = lambda game_dir: [(TILE, "large")]
    CP.CITYPROOF_ON = on
    try:
        PC.city_fallback(cm, ST, now=t, loader=lambda game_dir, pairs: [CITY])
        cm._pb1_fit.thread.join(10.0)
        got = PC.city_fallback(cm, ST, now=t + 1.0)
    finally:
        PC.candidates, CP.CITYPROOF_ON = old_c, old_on
    return cm, got


# --- 1. switch, hook, data
with open(CP.__file__, "r", encoding="utf-8") as f:
    check("switch CITYPROOF_ON is on by default (module source)", "\nCITYPROOF_ON = True\n" in f.read())
with open(PC.__file__, "r", encoding="utf-8") as f:
    src = f.read()
i0, i1 = src.find("def city_fallback("), src.find("def apply_city(")
body = src[i0:i1]
check("hook in twai_prebattle_check.city_fallback: CP.retry at the top, CP.gate before apply_city, 6 lines",
      "CP.retry(cmd, now)" in body and "CP.gate(cmd, best[0], best[1], f.tried, now)" in body
      and body.index("CP.gate(") < body.rindex("apply_city(cmd, best[0], best[1])")
      and sum(1 for ln in body.splitlines() if "CP." in ln or "held" in ln) <= 6)
us, them = PC.deployment(ST)
check("29.11. deployment of tick 1: 10 AI and 7 player units, phase deploy",
      len(us) == 10 and len(them) == 7 and ST["phase"] == "deploy", (len(us), len(them), ST["phase"]))
tac0 = T.Tactician(DB)
fit = tac0.city_fit(CITY, us, them)
if REAL is not None:
    check("real persian_city_a large on the 29.11. deployment: points 1.40, inside 70 %, in zone ? (as the game log)",
          abs(fit[0] - 1.40) < 0.01 and abs(fit[1] - 0.70) < 0.01 and fit[2] is None, fit)
else:
    print("SKIP  real persian_city_a large (no twai_karten on this PC): stand-in used")
    check("stand-in fits like the game log: points 1.40, inside 70 %, in zone ?",
          abs(fit[0] - 1.40) < 0.01 and abs(fit[1] - 0.70) < 0.01 and fit[2] is None, fit)

# --- 2. proof rules
check("no zone share, no photo map, no terrain map: no proof", CP.proof(None, fit, CITY, None, {}) is None)
check("zone share 80 %: proof (zone check)", (CP.proof(None, (1.6, 0.8, 0.8), CITY) or "").startswith("zone check"))
check("zone share 50 % (below SIEGE_CITY_INSIDE_MIN): no proof", CP.proof(None, (1.2, 0.7, 0.5), CITY, None, {}) is None)
check("the pick is the city map of the map evaluation: proof",
      CP.proof(None, fit, CITY, CITY, {}) == "the city map of the map evaluation")
check("terrain map with a gate point or wall cells proves walls; open ground does not",
      CP.walls_on_map(GATE_MAP) == "map points gate" and CP.walls_on_map({"terrain": ["MMD."]}) == "3 wall or gate cells "
      "on the map" and CP.walls_on_map(OPEN_MAP) is None)
check("8 house cells: no wall proof for a walled model, settlement proof for a model without walls",
      CP.walls_on_map(HOUSES) is None and "building cells" in (CP.walls_on_map(HOUSES, walled=False) or ""))

# --- 3. replay of the game test
with tempfile.TemporaryDirectory() as d:
    logs = []
    cm, got = replay(d, logs)
    tac = cm.tac
    check("switch on: the weak pick is held: no city map, battle type stays unknown (field battle)",
          got is None and tac.city is None and tac.battle is None, (got, tac.city, tac.battle))
    line = [s for s in logs if s.startswith("GT1: city map %s large fits the deployment only weakly" % TILE)]
    check("GT1 log line with the game numbers (points, inside, in zone ?) and 'stays a field battle'",
          line and "in zone ?" in line[0] and "stays a field battle" in line[0]
          and "points 1.40, defenders inside 70 %" in line[0], logs)
    check("no 'BATTLE TYPE SIEGE' and no PB1 'chosen by the deployment' line, no PB1 city text for Claude",
          not any("BATTLE TYPE SIEGE" in s or "chosen by the deployment" in s for s in logs)
          and "City" not in (cm.terrain_text or ""), logs)
    check("tactician not in siege mode after the held pick (siege_def False, SO1 has nothing to check)",
          not tac.siege_def() and not BF.check(tac, terrain_json={}, st=ST, game_dir=d, now=2000.0, pending=False))
    check("next ticks: the fallback stays quiet (no second pick, no second log line)",
          PC.city_fallback(cm, ST, now=1003.0) is None and len([s for s in logs if s.startswith("GT1:")]) == 1, logs)

    TER["none"] = OPEN_MAP
    check("a later terrain map of open ground: the pick stays held", PC.city_fallback(cm, ST, now=1006.0) is None
          and tac.city is None and tac.battle is None)
    TER["none"] = GATE_MAP
    check("RECHECK_S: no new look inside 2 s after the last one", PC.city_fallback(cm, ST, now=1007.0) is None
          and tac.city is None)
    got2 = PC.city_fallback(cm, ST, now=1009.0)
    check("a later terrain map with a gate: the held pick is set (city map, siege, AI defends) with a GT1 line",
          got2 is CITY and tac.city is CITY and (tac.battle or {}).get("kind") == "siege"
          and tac.battle.get("ai") == "defender"
          and any(s.startswith("GT1: the terrain map of this battle shows a settlement (map points gate)") for s in logs),
          (tac.battle, logs[-4:]))
    TER["none"] = None

    logs2 = []
    cm2, _g = replay(d, logs2, t=5000.0)
    check("hold ends after HOLD_S: a gate map 301 s later sets nothing",
          CP.retry(cm2, now=5001.0 + CP.HOLD_S + 1, ter=GATE_MAP) is None and cm2._gt1_hold is None)

    logs3 = []
    cm3, _g = replay(d, logs3, t=7000.0)
    cm3.tac.city = CITY                      # the photo city map comes later (map evaluation)
    got3 = PC.city_fallback(cm3, ST, now=7004.0)
    check("a photo city map that comes later: hold ends, the re-pick has proof and sets the siege as before",
          got3 is CITY and (cm3.tac.battle or {}).get("kind") == "siege"
          and any("has proof (the city map of the map evaluation)" in s for s in logs3), logs3[-4:])

    logs4 = []
    cm4, got4 = replay(d, logs4, on=False, t=9000.0)
    check("switch off: old behaviour of the game test (city map chosen, BATTLE TYPE SIEGE, AI defends)",
          got4 is CITY and (cm4.tac.battle or {}).get("kind") == "siege"
          and any("BATTLE TYPE SIEGE: you defend the city" in s for s in logs4), logs4[-4:])

    cm5 = commander(d, [])
    cm5.tac.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard", "text": "x"}
    check("campaign data says siege, AI defends: gate lets PB1 pick the model as before (no GT1 line)",
          CP.gate(cm5, fit, CITY, None, 1.0, {}) is True and getattr(cm5, "_gt1_hold", None) is None)

if fails:
    print("RESULT gt1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gt1: OK (0 errors)")
