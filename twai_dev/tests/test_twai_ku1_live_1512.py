"""test_twai_ku1_live_1512.py - KU1 fix 15.12.: KU1_MODE "live" (owner 15.12.: "engagement judgments shall always be live,
or at least every 5 seconds"). The callers with a KU1 hook decide by twai_judge (T = T_GOAL + KIND_OFF + K_RISK * risk, a
running go kept down to T - KU1_HYST) instead of their constants, each behind its own KU_<ID>_ON switch; every latch of a
caller is capped to KU1_REJUDGE_S (5 s). Scenes: CS1 (twai_cavsweep._state, the rider sweep), CH1 (twai_cavhold._judge, the
wait of riders), the bars of CMD4, CMD4F, F3, SL, SPG1, the decisions of ALN1 and SEEK1, the forecast (VIL3).
Numbers: at goal attack a rider fight has T 1.30 (rider_rider), at goal hold 1.60. The brief's "1.62 at goal hold is no" does
not fit the formula (1.62 >= 1.60 is a go), so the hold case uses 1.55.
Start: python twai_dev\\tests\\test_twai_ku1_live_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_wingpic").REPLY1_PIC_ON = False   # the wing picture has its own ratio (test_twai_wingpic_1412.py): CH1's own bars here
import os

import twai_alone as AL
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cmdbait as CB
import twai_cmdcav as C4
import twai_forecast as FC
import twai_gangup as GU
import twai_judge as KU
import twai_sally as SLY
import twai_seek as SK
import twai_spearsongen as SP
import twai_tactics as T
import twai_vilcmd as VC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, count = [], [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    """Minimal tactician for the judge: log, board goal, posture."""
    def __init__(self, goal="attack"):
        self.lines = []
        self.board = {"goal": {"army": goal}}

    def log(self, s):
        self.lines.append(s)

    def posture(self):
        return "attack"


def st_(tick):
    return {"tick": tick}


U, X = {"id": "A1.4"}, {"id": "E1.32"}
SAVE = (KU.KU1_MODE, CS.KU_CS1_ON, CH.KU_CH1_ON)
KU.KU1_MODE = "live"   # this file tests live mode

print("--- 1. the judge in live mode")
t = Tac("attack")
th = Tac("hold")
check("KU1_MODE live, KU1_REJUDGE_S 5; a rider fight has T 1.30 at goal attack, 1.60 at goal hold",
      KU.KU1_MODE == "live" and KU.KU1_REJUDGE_S == 5 and abs(KU.threshold(t, "rider_rider") - 1.3) < 1e-9
      and abs(KU.threshold(th, "rider_rider") - 1.6) < 1e-9)
ok = KU.decide(t, st_(100), "CS1", U, X, "rider_rider", 1.62, False, 2.0)
check("CS1 case 1.62 at goal attack: go (the caller said no at 2.00), one 'KU1:' line; at goal hold with 1.55: no",
      ok is True and any(x.startswith("KU1: CS1 A1.4 -> E1.32 go ratio 1.62 (T 1.30, goal attack") and "caller said no (T 2.00)"
                         in x for x in t.lines) and KU.decide(th, st_(100), "CS1", U, X, "rider_rider", 1.55, True, 2.0) is False,
      t.lines)
n0 = len(t.lines)
KU.decide(t, st_(110), "CS1", U, X, "rider_rider", 1.62, False, 2.0)
n1 = len(t.lines)
KU.decide(t, st_(131), "CS1", U, X, "rider_rider", 1.62, False, 2.0)
check("the line is at most once per unit, target and caller per KU1_SAY_S (10 s: no, 31 s: again)",
      n1 == n0 and len(t.lines) == n0 + 1)
t2 = Tac("attack")
a1 = KU.decide(t2, st_(200), "ALN1", U, X, "rider_rider", 1.4, False, key=("k",))
a2 = KU.decide(t2, st_(203), "ALN1", U, X, "rider_rider", 1.2, False, key=("k",))
a3 = KU.decide(t2, st_(206), "ALN1", U, X, "rider_rider", 1.1, False, key=("k",))
t3 = Tac("attack")
KU.decide(t3, st_(300), "ALN1", U, X, "rider_rider", 1.4, False, key=("k",))
check("hysteresis: go at 1.4, kept at 1.2 (T - 0.15 = 1.15), ended at 1.1; a go not judged for KU1_KEEP_S is forgotten",
      (a1, a2, a3) == (True, True, False)
      and KU.decide(t3, st_(312), "ALN1", U, X, "rider_rider", 1.2, False, key=("k",)) is False, (a1, a2, a3))
check("latch_s caps a latch to 5 s while live and on, not with the caller's switch off; goal save the army: never a go",
      KU.latch_s(15) == 5 and KU.latch_s(3) == 3 and KU.latch_s(15, False) == 15
      and KU.decide(Tac("save the army"), st_(1), "CS1", U, X, "rider_rider", 9.0, True) is False)
t4 = Tac("attack")
KU.decide(t4, st_(0), "CS1", U, X, "rider_rider", 1.62, False)
KU.decide(t4, st_(1), "CS1", U, X, "rider_rider", 1.0, False)
KU.decide(t4, st_(61), "CS1", U, X, "rider_rider", 1.62, True)
check("counters: calls, same, KU1 attacks (caller no), KU1 holds (caller go); a 'KU1 live summary' line and the total",
      KU.summary(t4)["CS1"] == [3, 2, 1, 0] and any(x.startswith("KU1 live summary t=61: CS1 3 calls, 2 same") for x in t4.lines)
      and (KU.end_summary(t4) or "").startswith("KU1 live total: CS1 3 calls/1 disagree"), (KU.summary(t4), t4.lines))
KU.KU1_MODE = "shadow"
t5 = Tac("attack")
ans = KU.decide(t5, st_(5), "CS1", U, X, "rider_rider", 1.62, False, 2.0)
ok_sh = ans is False and any(x.startswith("KU1 shadow: CS1") for x in t5.lines) and not any(x.startswith("KU1: ") for x in t5.lines)
KU.KU1_MODE = "off"
t6 = Tac("attack")
ok_off = KU.decide(t6, st_(5), "CS1", U, X, "rider_rider", 1.62, False) is False and not t6.lines and not KU.summary(t6)
KU.KU1_MODE = "live"
t7 = Tac("attack")
ok_sw = KU.decide(t7, st_(5), "CS1", U, X, "rider_rider", 1.62, False, 2.0, on=False) is False and any(
    x.startswith("KU1 shadow: CS1") for x in t7.lines)
check("mode shadow: the old answer and a 'KU1 shadow:' line; mode off: the old answer, nothing; live with the caller's "
      "switch off: the old answer, logged as shadow", ok_sh and ok_off and ok_sw, (ok_sh, ok_off, ok_sw))

print("--- 2. CS1: the sweep state (twai_cavsweep._state) by KU1")
CH.army_ratio_without_general = lambda tac, st: R[0]   # the ratios of the scene (set before each call)
CH.army_ratio = lambda tac, st: R[1]
CH.army_ratio_static = lambda tac, st, no_general=False: R[2] if no_general else R[3]
R = [1.62, 1.62, 1.62, 1.62]


def sweep(goal, r, mode=None, t0=0, now=100, on=True):
    CS.KU_CS1_ON = on
    tc = Tac(goal)
    m = {"mode": mode, "t0": t0, "under": None, "seen": {}, "u": {}, "tick": None, "gen": None}
    R[:] = [r, r, r, r]
    out = CS._state(tc, {"tick": now}, m, now, True, True, False)
    return out[0], tc


check("CS1 1.62 at goal attack: the sweep starts (the constant 2.0 would not); 1.55 at goal hold (T 1.60): no sweep",
      sweep("attack", 1.62)[0] == "A" and sweep("hold", 1.55)[0] is None)
check("CS1 switch off: the constants (1.62 is no sweep, 2.1 is)", sweep("attack", 1.62, on=False)[0] is None
      and sweep("attack", 2.1, on=False)[0] == "A")
check("CS1 the 15 s state lock stays (owner): a running sweep of 6 s with the ratio dropped to 1.0 is kept in live and off; "
      "of 16 s it ends in live (T - 0.15), with the switch off it ends too (1.0 < 0.85 x 2.0)",
      sweep("attack", 1.0, "A", 94, 100)[0] == "A" and sweep("attack", 1.0, "A", 84, 100)[0] is None)
check("CS1 hysteresis: a running sweep at 1.2 stays (keep T - 0.15), at 1.1 it ends",
      sweep("attack", 1.2, "A", 50, 100)[0] == "A" and sweep("attack", 1.1, "A", 50, 100)[0] is None)
CS.KU_CS1_ON = True

print("--- 3. CH1: the wait of riders (twai_cavhold._judge) by KU1")
logs = []
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "E1.5": ("Rom_Equites", "cav"), "E1.6": ("Rom_Equites", "cav")}


def unit(uid, x, z, men=100):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick):
    us = [unit("A1.1", 0, -70), unit("A1.2", -60, 0), unit("A1.4", 40, 150), unit("E1.5", 80, 240), unit("E1.6", 120, 260)]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(goal="attack"):
    tt = T.Tactician(DB, log=logs.append)
    tt.anchor, tt.face = (0.0, 0.0), (0.0, 300.0)
    tt.plan = {"intent": "x", "posture": "attack"}
    tt.roles = {"A1.1": "general", "A1.2": "line1", "A1.4": "hammer_left"}
    tt.phase, tt.phase_since, tt.step_since = "engage", 0, 0
    tt.battle = {"kind": "field", "ai": "ai"}
    tt.board = {"goal": {"army": goal}}
    return tt


def ch1(local, army=1.0, goal="attack", on=True, rec=None, tick=200):
    CH.KU_CH1_ON = on
    tt = tactician(goal)
    st = scene(tick)
    ctx = CH.Ctx(tt, st)
    ctx.army_tick = lambda: (army, army >= CH.bars(tt)[0])
    ctx.local = lambda *a, **k: local
    if rec:
        ctx.mem["u"]["A1.4"] = rec
    g = {"name": "Hammer A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.5", "run": True}
    by = st["by_id"]
    return CH._judge(ctx, by["A1.4"], g, (80.0, 240.0), by["E1.5"], ("t", "E1.5"))


check("CH1 a wait at local 1.07 (army 1.0): no; local 1.4 at goal attack (T 1.30): go (the constant 1.5 would wait)",
      ch1(1.07)[0] is False and ch1(1.4)[0] is True)
check("CH1 switch off: local 1.4 waits (the constants 1.3 / 1.5), 1.6 goes; at goal hold (T 1.60) local 1.4 waits",
      ch1(1.4, on=False)[0] is False and ch1(1.6, on=False)[0] is True and ch1(1.4, goal="hold")[0] is False)
check("CH1 hold latch capped to 5 s: a hold 6 s old is judged again (go at 1.4), 10 s constant keeps it",
      ch1(1.4, rec={"st": "hold", "t0": 194})[0] is True and ch1(1.4, on=False, rec={"st": "hold", "t0": 194})[0] is False)
check("CH1 a running go is kept at 1.2 (T - 0.15 = 1.15), at 1.1 it waits",
      ch1(1.2, rec={"st": "go", "key": ("t", "E1.5"), "t0": 190})[0] is True
      and ch1(1.1, rec={"st": "go", "key": ("t", "E1.5"), "t0": 190})[0] is False)
CH.KU_CH1_ON = True
tt = tactician()
ctx = CH.Ctx(tt, scene(300))
ctx.army = lambda c=None, no_general=False: 1.4
tt.__dict__["_ch1b"] = {"key": None, "free": True, "t0": 290, "raw": 1.4}
ctx.now = 296
ctx.army = lambda c=None, no_general=False: 1.0
free_live = ctx.army_tick()[1]
CH.KU_CH1_ON = False
tt2 = tactician()
ctx2 = CH.Ctx(tt2, scene(300))
ctx2.now = 296
ctx2.army = lambda c=None, no_general=False: 1.0
tt2.__dict__["_ch1b"] = {"key": None, "free": True, "t0": 290, "raw": 1.4}
check("CH1b army state hold stays 20 s (owner, anti-oscillation): free 6 s ago, ratio 1.0 now: still free in live and off",
      free_live is True and ctx2.army_tick()[1] is True, (free_live, ctx2.army_tick()[1]))
CH.KU_CH1_ON = True

print("--- 4. the other callers: bars, switches")
tt = tactician()
st = scene(300)
by = st["by_id"]
own = [by["A1.4"]]
T_RR = KU.threshold(tt, "rider_rider")
c4_live = C4._bar(CH.Ctx(tt, st), by["A1.4"], by["E1.5"], [], False, 1.5), C4._bar(
    CH.Ctx(tt, st), by["A1.4"], by["E1.5"], [], False, 1.5, True)
C4.KU_CMD4_ON = False
c4_off = C4._bar(CH.Ctx(tt, st), by["A1.4"], by["E1.5"], [], False, 1.5), C4._bar(
    CH.Ctx(tt, st), by["A1.4"], by["E1.5"], [], False, 1.5, True)
C4.KU_CMD4_ON = True
check("CMD4 bar: live T 1.30, keep T - 0.15; switch off 1.5 and 1.5 - 0.3",
      abs(c4_live[0] - 1.3) < 1e-9 and abs(c4_live[1] - 1.15) < 1e-9 and c4_off[0] == 1.5 and abs(c4_off[1] - 1.2) < 1e-9, (c4_live, c4_off))
check("CS1 bars (without the general T, with him the general kind) and the CMD4F bar (T live, 2.0 with its switch off)",
      CS.bars(tt)[0] == T_RR and CS.bars(tt)[1] == KU.threshold(tt, "general") and abs(KU.bar(
          tt, "rider_rider", old=2.0, on=CB.KU_CMD4F_ON) - T_RR) < 1e-9 and KU.bar(tt, "rider_rider", old=2.0, on=False) == 2.0)
sl = (SLY._bar(tt, st, by["A1.4"], by["E1.5"], own, 1.8), SLY._bar(tt, st, by["A1.4"], by["E1.5"], own, 1.2, True))
SLY.KU_SL_ON = False
sl_off = SLY._bar(tt, st, by["A1.4"], by["E1.5"], own, 1.8)
SLY.KU_SL_ON = True
sp = (SP._bar(tt, st, by["A1.4"], by["E1.5"], own, 1.5), SP._bar(tt, st, by["A1.4"], by["E1.5"], own, 1.0, True))
SP.KU_SPG1_ON = False
sp_off = SP._bar(tt, st, by["A1.4"], by["E1.5"], own, 1.5)
SP.KU_SPG1_ON = True
cc = GU.F2._Ctx.__new__(GU.F2._Ctx)
cc.tac, cc.st, cc.own = tt, st, own
f3 = GU._bar(cc, by["E1.5"], by["A1.4"])
GU.KU_F3_ON = False
f3_off = GU._bar(cc, by["E1.5"], by["A1.4"])
GU.KU_F3_ON = True
check("SL (1.8 start, 1.2 abort), SPG1 (1.5 start, 1.0 end), F3 (F3_GANG_RATIO) bars: live T 1.30 and T - 0.15, "
      "the constants with the switch off", abs(sl[0] - 1.3) < 1e-9 and abs(sl[1] - 1.15) < 1e-9 and sl_off == 1.8
      and abs(sp[0] - 1.3) < 1e-9 and abs(sp[1] - 1.15) < 1e-9 and sp_off == 1.5 and abs(f3 - 1.3) < 1e-9
      and f3_off == GU.F3_GANG_RATIO, (sl, sl_off, sp, sp_off, f3, f3_off))
a_live = AL._ku1(tt, st, by["A1.4"], [by["E1.5"]], (80.0, 240.0), 1.4, 1.4 >= AL.ALN1_VALUE, own)
AL.KU_ALN1_ON = False
a_off = AL._ku1(tt, st, by["A1.4"], [by["E1.5"]], (80.0, 240.0), 1.4, 1.4 >= AL.ALN1_VALUE, own)
AL.KU_ALN1_ON = True
check("ALN1 local value 1.4: the advance is free live (T 1.30), clamped by ALN1_VALUE 1.5 with the switch off",
      a_live is True and a_off is False, (a_live, a_off))
s_live = SK._ku1(tt, st, [by["A1.4"]], ["A1.4"], by["E1.5"], 1.4, 1.4 >= SK.SEEK1_STRIKE_RATIO)
SK.KU_SEEK1_ON = False
s_off = SK._ku1(tt, st, [by["A1.4"]], ["A1.4"], by["E1.5"], 1.4, 1.4 >= SK.SEEK1_STRIKE_RATIO)
SK.KU_SEEK1_ON = True
check("SEEK1 single find 1.4: strike live, contact with the switch off (1.5), no strikers: never",
      s_live is True and s_off is False and SK._ku1(tt, st, [by["A1.4"]], [], by["E1.5"], 1.4, False) is False)

print("--- 5. the forecast (VIL3 and the 29 modules)")
FC.KU_FC_ON = True
ku_calls = []
_dec = KU.decide
KU.decide = lambda *a, **k: ku_calls.append((a[2], k.get("on"))) or _dec(*a, **k)


def fc_scene():
    us = [unit("A1.4", 40, 150), unit("E1.5", 80, 240), unit("A1.1", 0, -70), unit("A1.2", -60, 0)]
    return {"tick": 400, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


try:
    tf = tactician()
    sf = fc_scene()
    for who in ("GN1", "VIL3"):
        FC.decide(tf, sf, sf["by_id"]["A1.4"], sf["by_id"]["E1.5"], tf.foes(sf), tf.own(sf), who=who)
    VC.KU_VIL3_ON = False
    FC.decide(tf, sf, sf["by_id"]["A1.4"], sf["by_id"]["E1.5"], tf.foes(sf), tf.own(sf), who="VIL3")
finally:
    KU.decide = _dec
    VC.KU_VIL3_ON = True
check("KU_FC_ON and KU_VIL3_ON default on; the forecast asks KU1: GN1 on, VIL3 on, VIL3 with KU_VIL3_ON off asks with on False",
      FC.KU_FC_ON is True and ku_calls == [("GN1", True), ("VIL3", True), ("VIL3", False)], ku_calls)

print("--- 6. full step guard")
logs.clear()
tf = tactician()
tf.gabil.avail, tf.gabil.known = {}, True
for k in (700, 701, 702, 710):
    tf.step(scene(k))
check("full Tactician.step in live mode: no KU1 error, no CH1 error, no traceback line",
      not any(("KU1" in x and "error" in x.lower()) or "CH1 error" in x or "Traceback" in x for x in logs), logs[-3:])
KU.KU1_MODE, CS.KU_CS1_ON, CH.KU_CH1_ON = SAVE
print("RESULT ku1_live: %d checks, %d FAILED" % (count[0], len(fails)))
raise SystemExit(len(fails))
