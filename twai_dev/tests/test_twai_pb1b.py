"""test_twai_pb1b.py - PB1b: a village battle never gets a remembered walled city model (twai_prebattle_check._wants,
second guard in twai_cityproof.gate). Owner game test 07.12. (session 20261207_011840, battle C): the save said
settlement_unfortified, VIL1 kept its model in tac._vil1 (tac.city None), so PB1 applied persian_city_a medium and siege
mode sent the defenders from the square to gates, passages and walls. Deployment: testdata/gt1_deploy_state.txt with a
walled stand-in model (the fit numbers do not matter here, only whether the model is applied).
Start: python twai_dev\\tests\\test_twai_pb1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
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
import twai_village as V

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TILE = "settlement_persian_cities/persian_city_a"
BATTLE_C = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified", "text": "x"}
STANDARD = {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard", "text": "x"}
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class StandIn:
    """Walled stand-in for persian_city_a medium (the model of battle C)."""

    def __init__(self, walled=True):
        self.tile, self.size = TILE, "medium"
        self.inside = object() if walled else None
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


with open(os.path.join(HERE, "testdata", "gt1_deploy_state.txt"), "r", encoding="utf-8") as f:
    ST = EX.parse_state(f.read())
CITY = StandIn()
BF.newest_terrain = lambda game_dir: None


def commander(d, logs, battle):
    cm = G2.Commander(G2.NoBackend(), DB, d, logs.append, G2.NullDiag())
    cm._pb1_gone = True
    cm.tac.battle = dict(battle) if battle else None
    return cm


def replay(d, logs, battle, on=True, t=1000.0):
    """PB1 city_fallback with one remembered walled model (as battle C: 6 models tested, persian_city_a applied)."""
    cm = commander(d, logs, battle)
    old_c, old_on = PC.candidates, PC.PB1B_ON
    PC.candidates = lambda game_dir: [(TILE, "medium")]
    PC.PB1B_ON = on
    try:
        PC.city_fallback(cm, ST, now=t, loader=lambda game_dir, pairs: [CITY])
        if cm._pb1_fit.thread is not None:
            cm._pb1_fit.thread.join(10.0)
        got = PC.city_fallback(cm, ST, now=t + 1.0)
        got2 = PC.city_fallback(cm, ST, now=t + 2.0)
    finally:
        PC.candidates, PC.PB1B_ON = old_c, old_on
    return cm, got, got2


def tac_with(battle, city=None):
    t = T.Tactician(DB)
    t.battle = dict(battle) if battle else None
    t.city = city
    return t


# --- 1. switch and hooks
src = open(PC.__file__, encoding="utf-8").read()
check("switch PB1B_ON default True", "\nPB1B_ON = True" in src and PC.PB1B_ON is True)
w = inspect.getsource(PC._wants)
check("hook: _wants asks village_battle, city_fallback passes cmd", "village_battle(tac)" in w
      and "_wants(tac, cmd)" in inspect.getsource(PC.city_fallback))
check("second guard: CP.gate asks _village_walled", "_village_walled(tac, m)" in inspect.getsource(CP.gate))

# --- 2. village_battle and _wants
check("battle C (siege, AI defends, settlement_unfortified): village battle", PC.village_battle(tac_with(BATTLE_C)))
check("settlement_standard: no village battle", not PC.village_battle(tac_with(STANDARD)))
check("battle type unknown (no campaign data): no village battle", not PC.village_battle(tac_with(None)))
check("kind settlement (twai_village.village True): village battle",
      PC.village_battle(tac_with({"kind": "settlement", "ai": "defender", "battle_type": "x"})))
check("_wants False for battle C with tac.city None", PC._wants(tac_with(BATTLE_C)) is False)
check("_wants True for settlement_standard with tac.city None (as before)", PC._wants(tac_with(STANDARD)) is True)
check("_wants True for an unknown battle type (GT1 path as before)", PC._wants(tac_with(None)) is True)

with tempfile.TemporaryDirectory() as d:
    # --- 3. replay of battle C
    logs = []
    cm, got, got2 = replay(d, logs, BATTLE_C)
    tac = cm.tac
    check("battle C: no model applied, tac.city stays None, battle type unchanged",
          got is None and got2 is None and tac.city is None and tac.battle.get("battle_type") == "settlement_unfortified",
          (got, tac.city, tac.battle))
    pb = [s for s in logs if s.startswith("PB1b:")]
    check("one PB1b log line with the battle type", len(pb) == 1 and "settlement_unfortified" in pb[0], logs)
    check("no 'testing remembered city models', no 'chosen by the deployment', no BATTLE TYPE SIEGE",
          not any("remembered city models" in s or "chosen by the deployment" in s or "BATTLE TYPE SIEGE" in s
                  for s in logs), logs)
    check("no siege mode: siege_def False, VIL1 still sees a village", not tac.siege_def() and V.village(tac))
    ok = True
    try:
        tac.step(dict(ST, tick=20, phase="battle"))
    except Exception as e:  # noqa
        ok = e
    check("full Tactician.step after the fallback, switch on", ok is True, ok)

    # --- 4. settlement_standard still applies
    logs2 = []
    cm2, g2a, g2b = replay(d, logs2, STANDARD, t=3000.0)
    check("settlement_standard: the remembered model is applied as before (tac.city set)",
          (g2a is CITY or g2b is CITY) and cm2.tac.city is CITY, (g2a, g2b, logs2[-3:]))
    check("settlement_standard: no PB1b line", not any(s.startswith("PB1b:") for s in logs2), logs2)

    # --- 5. switch off: the old bug of battle C
    logs3 = []
    cm3, g3a, g3b = replay(d, logs3, BATTLE_C, on=False, t=5000.0)
    check("switch off: battle C applies the walled model (old behaviour)",
          (g3a is CITY or g3b is CITY) and cm3.tac.city is CITY and not any(s.startswith("PB1b:") for s in logs3),
          (g3a, g3b, logs3[-3:]))
    ok = True
    try:
        cm3.tac.step(dict(ST, tick=20, phase="battle"))
    except Exception as e:  # noqa
        ok = e
    check("full Tactician.step after the fallback, switch off", ok is True, ok)

    # --- 6. GT1 unchanged without campaign data
    logs4 = []
    cm4, g4a, g4b = replay(d, logs4, None, t=7000.0)
    check("no campaign data: GT1 holds the weak pick as before, no PB1b line",
          g4a is None and g4b is None and cm4.tac.battle is None and cm4.tac.city is None
          and any(s.startswith("GT1: city map") for s in logs4) and not any(s.startswith("PB1b:") for s in logs4),
          logs4[-3:])

    # --- 7. second guard in CP.gate
    fit = (2.0, 0.7, None)
    lg = []
    cm5 = commander(d, lg, BATTLE_C)
    check("CP.gate: walled model with settlement_unfortified is refused, no hold, GT1 line",
          CP.gate(cm5, fit, CITY, None, 1.0, {}) is False and getattr(cm5, "_gt1_hold", None) is None
          and any("has walls, but the campaign says settlement_unfortified" in s for s in lg), lg)
    check("CP.gate: a model without walls in a village passes",
          CP.gate(commander(d, [], BATTLE_C), fit, StandIn(walled=False), None, 1.0, {}) is True)
    check("CP.gate: walled model with settlement_standard passes as before",
          CP.gate(commander(d, [], STANDARD), fit, CITY, None, 1.0, {}) is True)

if fails:
    print("RESULT pb1b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT pb1b: OK (0 errors)")
