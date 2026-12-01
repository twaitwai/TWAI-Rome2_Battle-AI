"""test_twai_h6.py - H6: battle state in percent of both armies and the decision "lost" (twai_verdict.py) and its hooks in
twai_tactics.py (VERDICT_ON, VERDICT_SHADOW). Scenes: synthetic ones and the four battles of the session
20261109_222132 (unit types, men and positions from the briefings in twai_plans_log.txt).
Start: PYTHONPATH=. python3 test_twai_h6.py (exit code = number of fails)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_tactics as T
import twai_verdict as V
import twai_lostcheck as LC
LC.LOST1_ON = False       # LOST1 off here (this file checks the H6 verdict path; test_twai_lost1.py checks the CMD5c lost by signs)
V.HL1_ON = False            # HL1 default off here (this file checks the H6 votes; test_twai_1111b.py checks the threshold)
T.WD_FORCE_ON = False       # WF1 default off here (the old withdraw groups; test_twai_1111b.py checks the enforced withdraw)
__import__("twai_giveup").GIVEUP_ON = False   # GU1 off here (H6 votes and the old hopeless groups; test_twai_gu1.py checks the profiles)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TY = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
      "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
      "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("AOR_9_Campanian_Cav", "cav"), "A1.7": ("AOR_9_Campanian_Cav", "cav"),
      "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
      "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"), "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "inf")}


def unit(uid, x, z, men, routing=False, bearing=None):
    typ, kind = TY[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men, "routing": routing,
            "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False,
            "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False, "alt": 2.0}


def scene(tick, rows, mul=1):
    us = [unit(r[0], r[1], r[2], r[3] * mul, *r[4:]) for r in rows]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "phase": "battle", "caps": set(CAPS)}


class Tac:
    """The few things twai_verdict uses of the tactician."""
    db = DB

    def __init__(self, phase="engage"):
        self.phase, self.logs, self.asks = phase, [], []

    def log(self, t):
        self.logs.append(t)

    def ask(self, t):
        self.asks.append(t)

    @staticmethod
    def is_general(u):
        return u["id"].endswith(".1")


START = [("A1.1", 7, -260, 75), ("A1.2", -7, -195, 150), ("A1.3", 14, -218, 150), ("A1.4", 29, -197, 150),
         ("A1.5", -31, -196, 75), ("E1.1", 8, 244, 75), ("E1.2", 81, 229, 192), ("E1.3", 38, 244, 225), ("E1.4", 53, 275, 132)]
# briefings of the session (tick, rows); a routing unit has True as its fifth value
B1_277 = [("A1.1", 1, -4, 24, True), ("A1.2", 17, 61, 150), ("A1.3", 41, 56, 115), ("A1.4", 55, 50, 103), ("A1.5", 19, 16, 75),
          ("E1.1", 43, 16, 68), ("E1.2", 64, 56, 189), ("E1.3", 29, 69, 167), ("E1.4", 52, 73, 115)]
B2_256 = [("A1.1", 19, -65, 28, True), ("A1.2", 40, 20, 115), ("A1.3", 46, 20, 86), ("A1.4", 22, -11, 142), ("A1.5", -4, 19, 72),
          ("E1.1", 64, -44, 61), ("E1.2", 51, 27, 174), ("E1.3", 8, 14, 157), ("E1.4", 96, -4, 132)]
B2_583 = [("A1.1", 3, -118, 24), ("A1.2", 34, -14, 81), ("A1.3", -260, -542, 36, True), ("A1.4", 145, -110, 14, True),
          ("A1.5", 33, -81, 37), ("E1.1", 8, -114, 37), ("E1.2", 39, -8, 164), ("E1.3", -96, 95, 121)]
B3_275 = [("A1.1", 55, -9, 42), ("A1.2", 63, 40, 145), ("A1.3", 64, 2, 128), ("A1.4", 63, 41, 150), ("A1.5", -32, 45, 75),
          ("E1.1", 92, 93, 75), ("E1.2", 79, 44, 168), ("E1.3", 43, 75, 225), ("E1.4", 74, 67, 118)]
B3_401 = [("A1.1", 50, -75, 35), ("A1.2", 59, 42, 101, True), ("A1.3", 56, -7, 128), ("A1.4", 63, 37, 84, True),
          ("A1.5", 82, 32, 53), ("E1.1", 11, 55, 62), ("E1.2", 71, 38, 148), ("E1.3", 48, 4, 212), ("E1.4", 4, 177, 77, True)]
B4_257 = [("A1.1", 22, -35, 75), ("A1.2", 29, 27, 90), ("A1.3", 27, 7, 150), ("A1.4", 43, 10, 150), ("A1.5", 70, 46, 75),
          ("E1.1", 70, -48, 74), ("E1.2", 38, 32, 183), ("E1.3", 38, 49, 225), ("E1.4", 68, 44, 91)]


def run(frames, start=START, mul=1, hold=25, phase="engage"):
    """Start scene at tick 0, then every frame for `hold` ticks from its tick on. Returns (verdict, tac)."""
    v, t = V.Verdict(), Tac(phase)
    v.update(t, scene(0, start, mul))
    for tick, rows in frames:
        for k in range(tick, tick + hold):
            v.update(t, scene(k, rows, mul))
    return v, t


print("--- 1. measure: everything in percent of each army's starting power")
v, t = run([])
i = v.ind
check("start: both armies fight with 100 %% (%.0f / %.0f)" % (i["own"]["fight"], i["foe"]["fight"]),
      abs(i["own"]["fight"] - 100) < 0.01 and abs(i["foe"]["fight"] - 100) < 0.01)
check("start: level even, not lost", v.level == "even" and not v.lost)
check("power is men x value per man: the Roman army weighs more than the Epirote one (balance %.0f)" % i["balance"],
      55 < i["balance"] < 70, i["balance"])
check("line body = melee foot only (own %.0f %%, enemy %.0f %% of the power)" % (i["own"]["body"], i["foe"]["body"]),
      40 < i["own"]["body"] < 55 and 40 < i["foe"]["body"] < 50, (i["own"]["body"], i["foe"]["body"]))
va, _ = run([(401, B3_401)])
vb, _ = run([(401, B3_401)], mul=3)
check("three times the men on both sides gives the same percentages and the same level",
      va.level == vb.level and abs(va.ind["own"]["fight"] - vb.ind["own"]["fight"]) < 0.01
      and abs(va.ind["balance"] - vb.ind["balance"]) < 0.01, (va.ind["own"], vb.ind["own"]))
check("a routing unit counts as routing, not as fighting (own routing %.0f %%)" % va.ind["own"]["rout"],
      15 < va.ind["own"]["rout"] < 25, va.ind["own"])
gone = [r for r in B3_401 if r[0] not in ("A1.2", "A1.4")]
vg, _ = run([(401, gone)])
check("a unit that left the state counts as dead or gone (%.0f %%)" % vg.ind["own"]["dead"],
      vg.ind["own"]["dead"] > va.ind["own"]["dead"] + 15 and vg.ind["own"]["rout"] < 0.01, vg.ind["own"])

print("--- 2. the session 20261109_222132")
v1, t1 = run([(277, B1_277)])
check("battle 1 at 22:29:47 (TWAI won it later): critical, NOT lost (%s)" % v1.level, v1.level == "critical" and not v1.lost,
      v1.line())
check("... Claude is asked with the numbers", any(a.startswith("Battle state critical: balance") for a in t1.asks), t1.asks)
v2, _ = run([(256, B2_256)])
check("battle 2 at 22:38:21 (general routed, four units still fight): critical, not lost (%s)" % v2.level,
      v2.level == "critical", v2.line())
v2b, t2b = run([(256, B2_256), (583, B2_583)])
check("battle 2 at 22:43:36: lost (%s)" % v2b.level, v2b.lost, v2b.line())
v3, t3 = run([(275, B3_275), (401, B3_401)])
check("battle 3 at 22:49:49: lost, 99 s before the old 0.3 men rule (22:51:28) (%s)" % v3.level, v3.lost, v3.line())
check("... two core indicators at -2 and none for us (%s)" % v3.ind["core"],
      sorted(v3.ind["core"].values())[1] == -2 and max(v3.ind["core"].values()) <= 0, v3.ind["core"])
check("... the ask text starts with 'Battle hopeless' (a reason Claude is asked for)",
      any(a.startswith("Battle hopeless: ") for a in t3.asks) and "Battle hopeless".startswith(T.OBJ_REASONS)
      and "Battle state critical".startswith(T.OBJ_REASONS), t3.asks)
v4, _ = run([(257, B4_257)])
check("battle 4 at 22:56:03 (all units fight, 92 %% against 94 %%): not lost, not critical (%s)" % v4.level,
      v4.level in ("even", "ahead", "behind"), v4.line())

print("--- 3. rules of the decision")
v, t = run([(401, B3_401)], hold=V.HOLD_S - 2)
check("lost counts only after HOLD_S = %d s" % V.HOLD_S, not v.lost and v.level == "even", v.level)
v, t = run([(275, B3_275), (401, B3_401), (460, B4_257)])
check("lost is final (a better picture later does not take it back)", v.lost and v.level == "lost", v.level)
v, t = run([(401, B3_401)], phase="advance")
check("no level change outside the engage and pursuit phases", v.level == "even" and not v.lost and not t.asks, v.level)
# cavalry army: the only foot unit is gone, three cavalry units are whole and free
CAV0 = [("A1.1", 0, -200, 75), ("A1.4", 0, -150, 150), ("A1.5", -80, -150, 75), ("A1.6", 80, -150, 75), ("A1.7", 0, -230, 75),
        ("E1.1", 8, 244, 75), ("E1.2", 81, 229, 192), ("E1.3", 38, 244, 225)]
CAV1 = [("A1.1", 0, -200, 75), ("A1.4", 0, -100, 60, True), ("A1.5", -80, -50, 75), ("A1.6", 80, -50, 75), ("A1.7", 0, -230, 75),
        ("E1.1", 8, 100, 70), ("E1.2", 30, 60, 180), ("E1.3", -20, 60, 200)]
v, t = run([(300, CAV1)], start=CAV0)
check("cavalry army: the foot is routed, the cavalry is whole: not lost (%s, line body %.0f %% of its power)" % (
    v.level, v.ind["own"]["body"]), not v.lost and v.ind["own"]["body"] < V.BODY_MIN, v.line())
check("... its line does not vote (no line to break)", v.ind["core"]["coherence"] == 0, v.ind["core"])
# mirror: the enemy in the state of battle 3 = won
MIR = {"A1.1": "E1.1", "A1.2": "E1.2", "A1.3": "E1.3", "E1.1": "A1.1", "E1.2": "A1.2", "E1.3": "A1.3"}
M0 = [("A1.1", 0, -200, 75), ("A1.2", -20, -150, 150), ("A1.3", 20, -150, 150), ("E1.1", 0, 200, 75), ("E1.2", -20, 150, 192),
      ("E1.3", 20, 150, 225)]
M1 = [("A1.1", 0, -60, 75), ("A1.2", -20, 0, 140), ("A1.3", 20, 0, 140), ("E1.1", 60, 200, 20, True), ("E1.2", -20, 18, 60),
      ("E1.3", 20, 120, 80, True)]
v, t = run([(300, M1)], start=M0)
check("mirror: the enemy line is broken and he bleeds faster: won (%s)" % v.level, v.won and v.level == "won", v.line())
vr, tr = run([(300, [("A1.1", 0, -60, 10), ("A1.2", -20, 0, 20), ("A1.3", 20, 200, 20), ("E1.1", 60, 0, 75), ("E1.2", -20, 18, 190),
                     ("E1.3", 20, 18, 220)])], start=M0)
check("balance at or below %d %% alone is lost (balance %.0f)" % (V.BAL_ROUT, vr.ind["balance"]),
      vr.lost and vr.ind["balance"] <= V.BAL_ROUT, vr.line())

print("--- 4. text, shadow, faults")
ln = v3.line()
check("state line names the level, the balance and every indicator",
      ln.startswith("Battle state LOST") and all(k in ln for k in ("balance of power", "lost per minute", "line coherence",
                                                                   "free (not in contact)", "general in the fight", "votes:")), ln)
vs, ts = V.Verdict(), Tac()
vs.update(ts, scene(0, START), shadow=True)
for k in range(275, 300):
    vs.update(ts, scene(k, B3_275), shadow=True)
for k in range(401, 470):
    vs.update(ts, scene(k, B3_401), shadow=True)
check("shadow: the level is measured and logged, Claude is not asked", vs.level == "lost" and not ts.asks
      and any("(shadow, no effect) Battle state LOST" in s for s in ts.logs), (vs.level, ts.asks, ts.logs[-2:]))
check("the state line goes to the log every %d s during the fight" % V.LOG_EVERY_S,
      sum(1 for s in ts.logs if "Battle state" in s) >= 4, len(ts.logs))


class BadDB:
    def get(self, typ):
        raise KeyError(typ)


tb = Tac()
tb.db = BadDB()
vb2 = V.Verdict()
lv = [vb2.update(tb, scene(k, START)) for k in range(3)]
check("a fault inside never raises: logged once, level stays even", lv == ["even"] * 3 and len(tb.logs) == 1
      and "switched off after an error" in tb.logs[0], (lv, tb.logs))

print("--- 5. hooks in twai_tactics.py")
check("VERDICT_ON and VERDICT_SHADOW are on by default", T.VERDICT_ON is True and T.VERDICT_SHADOW is True)
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left"}


def field(on, shadow=True):
    T.VERDICT_ON, T.VERDICT_SHADOW = on, shadow
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (40.0, -40.0), (40.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.hammer_go = {"hammer_left": True}
    t.step(scene(1, START), {})
    for k in range(275, 295):
        t.step(scene(k, B3_275), {})
    t.phase = "engage"
    for k in range(401, 425):
        t.step(scene(k, B3_401), {})
    return t, logs


def grp(t, uid):
    return next((g for g in (t.last_groups or []) if uid in (g.get("units") or [])), None)


t_on, l_on = field(True)
check("switch on: battle 3 at 22:49:49 is hopeless by the battle state (log)",
      getattr(t_on, "hopeless", False) and any("Battle hopeless (battle state)" in s for s in l_on), l_on[-4:])
g3, g5, g1 = grp(t_on, "A1.3"), grp(t_on, "A1.5"), grp(t_on, "A1.1")
check("... the general withdraws (%s)" % (g1 and g1.get("task")), g1 is not None and "A1.1" in t_on.withdrawn, g1)
check("... A1.3 (128 men, not surrounded) and A1.5 withdraw instead of dying (%s / %s)" % (g3 and g3.get("task"), g5 and g5.get("task")),
      "A1.3" in t_on.withdrawn and "A1.5" in t_on.withdrawn, (g3, g5))
br = t_on.briefing(scene(425, B3_401), "test")
check("... the briefing has the state line", "Battle state LOST (percent of each army's starting power" in br, br[:300])
t_off, l_off = field(False)
check("switch off: the old 0.3 men rule decides (not hopeless here: 216 men against 422)",
      not getattr(t_off, "hopeless", False) and not t_off.withdrawn, l_off[-3:])
check("... shadow writes the state to the log, the briefing has no state line",
      any("(shadow, no effect) Battle state LOST" in s for s in l_off)
      and "Battle state" not in t_off.briefing(scene(425, B3_401), "test"), l_off[-3:])
t_no, l_no = field(False, shadow=False)
check("both switches off: no state line anywhere", not any("Battle state" in s for s in l_no) and not t_no.verdict.ind)
T.VERDICT_ON, T.VERDICT_SHADOW = False, True

print("\n%d checks, %d fails" % (count[0], len(fails)))
sys.exit(len(fails))
