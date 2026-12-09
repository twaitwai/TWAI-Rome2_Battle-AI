"""test_twai_ws1b_fix.py - WS1b fix and RG1 fix 09.12.2026 (owner game test 20261209_010139).

1. Village (and city) blocks turned their back shortly before the impact (VIL4e wait_face re-faced to every new charger
   and back to the street, the VIL5 brace re-formed to the enemy's angle, ESC1 faced, VIL4e moved to the slot).
   WS1b fix (twai_brace, switch WS1B_SET_ON): a standing melee foot unit of a village or city defence with a closing
   enemy within WS1B_SET_M in its own front arc gets no new order until contact + SW1_STRIKE_S (owner value 5 s);
   flank or rear threats do not turn it meanwhile; a rear enemy without a front charge goes as before.
2. City: E1.12 came down a tower inside, RG1 met it only when it was by street closer to the square than the blockade.
   RG1 fix (twai_rearguard, switch RG_DOWN_ON): an enemy seen on the wall at most RG_DOWN_S before it stands on the
   ground inside is an intruder at once when a blockade unit is within RG_NEAR_M (not right in front of one).
Synthetic positions in metres. Start: python twai_dev\\tests\\test_twai_ws1b_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_brace as BRC  # noqa: E402
import twai_rearguard as RG  # noqa: E402
import twai_streetcav as SC  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWORD, PIKE = "Gal_Shortswordsmen", "Gre_Bronze_Shield_Pike"
VILLAGE = {"kind": "settlement", "battle_type": "settlement_unfortified", "ai": "defender"}
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, bearing=None, moving=False, kind="inf"):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": 150,
            "routing": False, "moving": moving, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 30.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


def tactician(battle, roles=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(battle)
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "defend"}
    t.roles = dict(roles or {"A1.2": "line1"})
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.notes, t.tick = {}, 0
    return t, logs


class Ex:
    def __init__(self, mem=None):
        self.last, self.mem = {}, dict(mem or {})


def run(steps, battle=VILLAGE, mine=None, order=("attack", "E1.2", "melee"), ex=None, tac=None):
    """steps: [(tick, (ex, ez, moving))]; own A1.2 (a sword at 0,0 facing +z) and the general far back. Returns
    (tac, logs, [(tick, braced foe, order out)])."""
    t, logs = tac or tactician(battle)
    ex = ex or Ex()
    out = []
    for tick, (x, z, mv) in steps:
        a = dict(mine or unit("A1.2", SWORD, 0, 0))
        st = scene(tick, [unit("A1.1", "Rom_General", 0, -300), a, unit("E1.2", SWORD, x, z, moving=mv)])
        t.init_men = {u["id"]: u["men"] for u in st["units"]}
        t.tick = tick
        o = BRC.freeze(t, ex, st, {"A1.2": order})
        out.append((tick, BRC.braced(t, st, "A1.2"), o.get("A1.2")))
    return t, logs, out


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


# --- A. the scope
tv, _ = tactician(VILLAGE)
ta, _ = tactician(dict(VILLAGE, ai="attacker"))
check("A1 settle: a village defence counts, a village attack not",
      BRC.settle(tv, scene(1, [])) is True and BRC.settle(ta, scene(1, [])) is False)
tc, _ = tactician({"kind": "siege", "ai": "defender"})
tc.siege_def = lambda: True
check("A4 settle: a city defence counts", BRC.settle(tc, scene(1, [])) is True)

# --- B. the front charge is absorbed standing until contact + SW1_STRIKE_S
FRONT = [(10, (0, 60, True)), (11, (0, 38, True)), (12, (0, 30, True)), (13, (0, 22, True)), (14, (0, 6, True)),
         (18, (0, 6, True)), (19, (0, 6, True))]
t, logs, out = run(FRONT)
ob = {k: (b, o) for k, b, o in out}
check("B2 60 m: no brace; 38 m closing in its front arc: braced (settlement block)",
      ob[10][0] is None and ob[11][0] == "E1.2"
      and any("braced against E1.2 (38 m, closing, settlement block)" in x for x in logs), (ob[10], ob[11]))
check("B3 standing and facing: the order is a pure halt (no re-form)", ob[11][1] == ("halt",), ob[11])
check("B4 even an attack on the charger is no new order before contact", ob[12][1] == ("halt",), ob[12])
check("B5 contact and contact + 4 s: still frozen (takes the charge standing)",
      ob[14][0] == "E1.2" and ob[14][1] == ("halt",) and ob[18][1] == ("halt",), (ob[14], ob[18]))
check("B7 contact + 5 s: the brace ends, the attack goes out (rhythm starts)",
      ob[19][0] is None and ob[19][1] == ("attack", "E1.2", "melee"), ob[19])
check("B8 logs: braced, takes the charge, attack rhythm starts",
      any("settlement block" in x for x in logs) and any("takes the charge of E1.2" in x for x in logs)
      and any("the attack rhythm starts" in x for x in logs), [x for x in logs if "WS1b" in x])

# --- C. flank and rear: no turn during the front charge; without a front charge as before
t, logs, out = run(FRONT[:3], order=("halt", 0.0, 0.0, 90.0, 30.0))
check("C1 a flank turn (FA1 / ESC1 face 90 deg) during the front charge is dropped", out[2][2] == ("halt",), out)
t, logs, out = run([(10, (0, -60, True)), (11, (0, -38, True)), (12, (0, -30, True))])
check("C2 a closing enemy behind (no front charge): no brace", all(b is None for _k, b, _o in out), out)
check("C3 ... and the attack on it goes out as before", out[-1][2] == ("attack", "E1.2", "melee"), out)
t, logs, out = run([(10, (60, 0, True)), (11, (38, 0, True))])
check("C4 a closing enemy on the flank: no brace", out[-1][1] is None, out)

t, logs, out = run([(10, (0, 39, True)), (11, (0, 38, True)), (12, (0, 37, True)), (13, (0, 36, True))])
check("C5 fix (2): a walking enemy in the front arc (1 m per tick) does not freeze the unit (WS1B_SET_CLOSE_M 2)",
      all(b is None for _k, b, _o in out) and BRC.WS1B_SET_CLOSE_M == 2.0, out)

# --- D. the limits
t, logs, out = run(FRONT[:3], mine=unit("A1.2", SWORD, 0, 0, moving=True))
check("D1 a unit that moves is not braced", out[-1][1] is None, out)
t, logs, out = with_switch(BRC, "WS1B_SET_ON", False, lambda: run(FRONT[:3]))
check("D3 WS1B_SET_ON off: no settlement brace (old behaviour)", out[-1][1] is None and out[-1][2][0] == "attack", out)
t, logs, out = run(FRONT[:3], battle={"kind": "field", "ai": "defender"})
check("D4 a field battle: a sword is not braced (old WS1b: pikes and hoplites only)", out[-1][1] is None, out)
t, logs, out = run(FRONT[:3], ex=Ex({"A1.2": {"group": {"name": "Fall back A1.2"}}}),
                   order=("move", -50.0, -100.0, "run", 180.0))
check("D5 a walls-lost fall back order still goes out", out[-1][2] == ("move", -50.0, -100.0, "run", 180.0), out)
tc2, lc2 = tactician({"kind": "siege", "ai": "defender"})
tc2.siege_def = lambda: True
tc2.elevated = lambda u: u.get("id") == "A1.2"
t, logs, out = run(FRONT[:3], tac=(tc2, lc2))
check("D7 city: a unit on the wall is not braced", out[-1][1] is None, out)
tc3, lc3 = tactician({"kind": "siege", "ai": "defender"})
tc3.siege_def = lambda: True
t, logs, out = run(FRONT[:3], tac=(tc3, lc3))
check("D8 city: a standing street block is braced and frozen", out[-1][1] == "E1.2" and out[-1][2] == ("halt",), out)


# --- E. RG1: a tower descent counts at once
class Tac:
    def __init__(self):
        self.logs, self.db = [], DB

    def log(self, x):
        self.logs.append(x)

    def foe_on_wall(self, e):
        return bool(e.get("wall"))

    def is_general(self, e):
        return False

    def foe_role(self, e):
        return "melee_inf"


BLOCK = unit("A1.6", SWORD, -41, 78, bearing=270.0)   # a passage holder facing west (the gate side)


def rg(steps, tac=None):
    """steps: [(tick, (x, z, on_wall))] of E1.12; returns (tac, [episode ids per tick])."""
    tac = tac or Tac()
    old = (RG.behind, RG.held_front, SC.live)
    RG.behind, RG.held_front = (lambda tac, e, blocks: None), (lambda tac, own, e: [])
    res = []
    try:
        for tick, (x, z, wall) in steps:
            e = dict(unit("E1.12", SWORD, x, z), wall=wall)
            st = scene(tick, [BLOCK, e])
            SC.live = (lambda tac, st, e=e, w=wall: [] if w else [e])
            res.append(sorted(x[0]["id"] for x in RG.scan(tac, st, [[BLOCK]], [BLOCK])))
    finally:
        RG.behind, RG.held_front, SC.live = old
    return tac, res


tg, res = rg([(100, (-131, -39, True)), (110, (-120, -20, False)), (111, (-110, -10, False)),
              (112, (-400, -300, False)), (121, (-400, -300, False))])
check("E1 on the wall: no episode yet", res[0] == [], res)
check("E2 came down inside 126 m from the blockade: an intruder at once (log 'came down')",
      res[1] == ["E1.12"] and any("came down from the wall" in x for x in tg.logs), (res, tg.logs))
check("E4 the episode goes on near the blockade and ends RG_CLEAR_S after he is far",
      res[2] == ["E1.12"] and res[4] == [], res)
tg, res = rg([(110, (-120, -20, False))])
check("E6 never seen on the wall: no episode (old rule decides)", res == [[]], res)
tg, res = rg([(100, (-131, -39, True)), (140, (-120, -20, False))])
check("E7 on the wall longer than RG_DOWN_S ago: no episode", res[-1] == [], res)
tg, res = with_switch(RG, "RG_DOWN_ON", False, lambda: rg([(100, (-131, -39, True)), (110, (-120, -20, False))]))
check("E8 RG_DOWN_ON off: no episode (old behaviour)", res[-1] == [], res)
tg, res = rg([(100, (-95, 70, True)), (110, (-91, 78, False))])
check("E9 came down 50 m in front of the blockade: no episode (the block meets him)", res[-1] == [], res)

print("RESULT ws1b_fix: %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
