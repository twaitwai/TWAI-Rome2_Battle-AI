"""test_twai_lv6b.py - LV6b: levels normal and hard start at once, Claude's plan replaces the base (twai_basecall.py).

Owner 07.12.: "let TWAI start at once, even if Claude's plan is not there yet". Scene of session 20261124_190959 (as
test_twai_lv6) with a fake Claude backend whose ask waits for an Event. Full Commander.tick steps (Tactician.step).
Checks: switch off keeps the Package S hold; switch on: no hold, base before the answer, the base also while the ask
waits for the map, Claude's answer replaces it; a village battle gets LP1's VIL1 plan as base (no base review);
siege, easy and no Claude unchanged; VIL2h makes the base again; errors never stop the battle.
Start: python twai_dev\\tests\\test_twai_lv6b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import threading

import twai_basecall as BC
import twai_battlefield as BFG
import twai_general2 as G2
import twai_localplan as LP
import twai_quickask as QA
import twai_tactics as T
__import__("twai_mapwait").MPW1_ON = False   # MPW1 21.12. pin: these village and siege ticks run in no time while the
#   map pick (a thread) still runs; the wait itself: test_twai_mapwait
import twai_vilreplan as VRP
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
QA.QUICKASK_ON = False      # no real quick claude process in a test
DEF = (BC.LV6_ON, BC.LV6B_ON)
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
POS0 = {"A1.1": (7, -260), "A1.2": (-7, -192), "A1.3": (14, -215), "A1.4": (29, -194), "A1.5": (-31, -193),
        "E1.1": (69, 239), "E1.2": (31, 215), "E1.3": (-11, 236), "E1.4": (30, 238)}
MEN0 = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 150, "A1.5": 75, "E1.1": 75, "E1.2": 192, "E1.3": 225, "E1.4": 132}
AMMO0 = {"A1.3": 150.0, "A1.4": 150.0, "A1.5": 375.0, "E1.2": 0.0, "E1.4": 792.0}
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal",
         "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
VILLAGE = {"kind": "settlement", "ai": "defender", "battle_type": "settlement_unfortified",
           "text": "BATTLE TYPE SETTLEMENT: you defend."}
SIEGE = {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard",
         "text": "BATTLE TYPE SIEGE: you defend."}
HEAD_P = "PYTHON BASE PLAN (computed by the engine"
VPLAN = {"intent": "Local plan (village, VIL1): stay (test)", "keep_plan": False, "posture": "defend",
         "anchor": [0.0, -200.0], "face": [0.0, 230.0], "min_reserve": 1}


def scene(tick, phase="battle"):
    us = []
    for uid, (typ, kind) in TYPES.items():
        us.append({"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(POS0[uid][0]),
                   "z": float(POS0[uid][1]), "bearing": 184.0 if uid[0] == "E" else 0.0, "men": MEN0[uid],
                   "routing": False, "moving": False, "visible": True, "ammo": AMMO0.get(uid),
                   "general": uid.endswith(".1"), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
                   "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None})
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": phase, "last_seq": None}


class Fake:
    """Claude backend whose ask waits for go (an Event) and returns answer."""
    model, exe, usage, tokens = "opus", None, None, None

    def __init__(self, answer, err=None):
        self.answer, self.err, self.go, self.asked = answer, err, threading.Event(), []

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        self.go.wait(5)
        return (json.loads(json.dumps(self.answer)) if isinstance(self.answer, dict) else self.answer), self.err


gdir = tempfile.mkdtemp(prefix="twai_lv6b_")


def commander(level="hard", battle=FIELD, name="plans"):
    lg = []
    be = Fake({"intent": "Claude start plan", "keep_plan": False})
    c = G2.Commander(be, DB, gdir, lg.append, G2.NullDiag(), None, os.path.join(gdir, name + ".txt"))
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(battle)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, be, lg


def finish(c, be):
    be.go.set()
    if c.pending:
        c.pending[0].join(5)
    be.go.clear()


def has(lg, head):
    return any(x.startswith(head) for x in lg)


check("defaults: LV6_ON and LV6B_ON are on (owner go 07.12.)", DEF == (True, True), DEF)
check("LP1 reuse: LP.special is the planner of level easy's other battle kinds", callable(getattr(LP, "special", None)))

# --- 1. LV6b off: the old Package S hold for Claude's start plan
BC.LV6_ON, BC.LV6B_ON = True, False
c0, be0, lg0 = commander(name="off")
c0.tick(scene(1))
check("off: the army holds for Claude's start plan (hold_s), no LV6b line",
      c0.hold_s(scene(2)) is True and not has(lg0, "LV6b"), [x for x in lg0 if "LV6" in x])
finish(c0, be0)

# --- 2. LV6b on, level hard, field: no hold, the base leads, Claude replaces it
BC.LV6B_ON = True
c1, be1, lg1 = commander(name="on")
want = LP.decide(LP.situation(c1.tac, scene(1)))["intent"]
for k in (1, 2, 3):
    c1.tick(scene(k))
check("on: no Package S hold, LV6b says the engine leads", c1.hold_s(scene(3)) is False
      and has(lg1, "LV6b: no start hold") and not has(lg1, "Package S: the army holds"), lg1[-6:])
check("on: the base start plan runs before Claude answers", c1.plans == 0 and c1.tac.plan.get("intent") == want,
      c1.tac.plan.get("intent"))
check("on: the briefing holds the PYTHON BASE PLAN block (briefing unchanged otherwise)",
      HEAD_P in (be1.asked or [""])[0])
check("on: the executor gets the tactician's plan, not the hold plan", "waiting for the start plan" not in
      json.dumps(c1.tac.plan) and c1.ex is not None)
finish(c1, be1)
c1.tick(scene(4))
check("on: Claude's answer replaces the base through the existing intake", c1.plans == 1
      and c1.tac.plan.get("intent") == "Claude start plan")

# --- 3. the ask waits for the map: the base is applied at once anyway, the ask sends it later
c2, be2, lg2 = commander(name="map")
c2.check_map = lambda st: setattr(c2, "map_gate", "wait")
for k in (1, 2, 3):
    c2.tick(scene(k))
check("map wait: no ask yet, the base start plan is applied (early hook)", not be2.asked and c2.pending is None
      and has(lg2, "LV6: base start plan applied") and c2.tac.plan.get("intent") == want, lg2[-5:])
check("map wait: no hold while the map is awaited", c2.hold_s(scene(3)) is False)
c2.check_map = lambda st: setattr(c2, "map_gate", "ready")
c2.tick(scene(4))
check("map ready: the start ask sends the stored base block, base applied once",
      HEAD_P in (be2.asked or [""])[0] and has(lg2, "LV6b: base start plan sent")
      and sum(x.startswith("LV6: base start plan applied") for x in lg2) == 1, [x for x in lg2 if "LV6" in x])
finish(c2, be2)

# --- 4. village battle at hard: LP1's VIL1 plan is the base
_vlp = V.local_plan
V.local_plan = lambda tac, st: dict(VPLAN) if tac.battle.get("kind") == "settlement" else None
try:
    cv, bev, lgv = commander(battle=VILLAGE, name="village")
    for k in (1, 2, 3):
        cv.tick(scene(k))
    check("village: base VIL1 start plan applied before Claude, no hold",
          has(lgv, "LV6b: base village start plan applied (VIL1)") and cv.tac.plan.get("intent") == VPLAN["intent"]
          and cv.hold_s(scene(3)) is False, [x for x in lgv if "LV6" in x])
    check("village: a review gets no base (LV2 reviews are plain field only)",
          BC.before(cv, scene(4), ["Review of the objectives after 240 s"]) == "")
    finish(cv, bev)
    cv.tick(scene(5))
    check("village: Claude's answer replaces the base", cv.plans >= 1 and cv.tac.plan.get("intent") == "Claude start plan")
    # VIL2h: a late village map makes the base again, the VIL2h start ask sends it even after Claude's plan
    ok = BC.again(cv, scene(6))
    txt = BC.before(cv, scene(6), [VRP.REASON % "test map"])
    check("VIL2h: base made again at once and sent with the start-again ask",
          ok and cv.tac.plan.get("intent") == VPLAN["intent"] and HEAD_P in txt
          and has(lgv, "LV6b: village map found late"), [x for x in lgv if "LV6" in x][-3:])
    check("VIL2h: a later plain start ask after Claude's plan sends no base", BC.before(cv, scene(7), ["Battle start"]) == "")
    cp, _bp, _lp = commander(battle=VILLAGE, name="vplanned")
    cp.tac.plan = cp.tac.default_plan(scene(1))
    BC.early(cp, scene(1))
    check("VIL2h: the start plan counts as made once the base exists (before any ask)",
          VRP.planned(cp) is True and cp.tac.last_ask is None)
finally:
    V.local_plan = _vlp

# --- 5. siege, easy, no Claude: unchanged
_fc, BFG.FIELD_CHECK_ON = BFG.FIELD_CHECK_ON, False
try:
    cs, bes, lgs = commander(battle=SIEGE, name="siege")
    for k in (1, 2, 3):
        cs.tick(scene(k))
    check("siege: no base plan, no block (no LP1 plan for sieges), the ask goes out",
          not has(lgs, "LV6: base") and not has(lgs, "LV6b: base") and all(HEAD_P not in t for t in bes.asked)
          and bes.asked, [x for x in lgs if "LV6" in x])
    finish(cs, bes)
finally:
    BFG.FIELD_CHECK_ON = _fc
ce, _be, lge = commander("easy", name="easy")
for k in (1, 2, 3):
    ce.tick(scene(k))
check("easy: LP1 as before, no LV6 or LV6b line", has(lge, "LP1: local start plan") and not any("LV6" in x for x in lge))
cn, _bn, lgn = commander(name="noclaude")
cn.no_claude = True
check("no Claude: LV6b does not lead, gate closed", BC.leads(cn) is False and BC.gate(cn) == (False, "no Claude"))

# --- 6. errors never stop the battle; full step with the switch on and off
_sp = LP.special
LP.special = lambda tac, st: (_ for _ in ()).throw(ValueError("test"))
try:
    cx, bex, lgx = commander(battle=VILLAGE, name="err")
    for k in (1, 2, 3):
        cx.tick(scene(k))
    check("error: LV6 error logged, the battle steps on with a plan", has(lgx, "LV6 error: ValueError")
          and cx.tac.plan is not None, [x for x in lgx if "LV6" in x])
    finish(cx, bex)
finally:
    LP.special = _sp
res = []
for on in (False, True):
    BC.LV6B_ON = on
    cg, beg, lgg = commander(name="guard%d" % on)
    try:
        for k in range(1, 9):
            cg.tick(scene(k))
        res.append(cg.tac.plan is not None)
    except Exception as ex:  # noqa
        res.append(repr(ex))
    finish(cg, beg)
check("full step guard: 8 Commander ticks with LV6b off and on", res == [True, True], res)

BC.LV6_ON, BC.LV6B_ON = DEF
print("LV6b: %d checks, %d failures" % (num[0], len(fails)))
raise SystemExit(len(fails))
