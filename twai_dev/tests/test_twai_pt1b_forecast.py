import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
"""test_twai_pt1b_forecast.py - PT1b (fix 06.12., game test 20261206_000910 battle 2): the forecast (twai_forecast._decide)
counts as own only units that will really come: no DG1 withdraw, no withdrawn or retreating unit, no wavering unit,
the general only without a CMD4/GE4/GN2 hold, a helper only when the CMD5a loan book lets it go.
(The file test_twai_pt1b.py is the older PT1 briefing fix of 19.11.) Start: python twai_dev/tests/test_twai_pt1b_forecast.py"""
import os
import types

import twai_cmdcav as C4
import twai_cmdhelp as CH
import twai_disengage as DG
import twai_exec as X
import twai_forecast as FC
import twai_general2 as G2
import twai_genescape as GE
import twai_genplus as GNP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = FC.PT1B_ON
GE.GE1_ON = True
GNP.GN1_ON = True


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf")}
# line 1 round (-60, 0), his place behind the centre about (-60, -70); his general E1.1 270 m off at (200, 100) in melee
# with A1.5; A1.4 rides at him, our general A1.1 comes from (140, 20)
BASE = {"A1.1": (140, 20, 75), "A1.2": (-80, 0, 150), "A1.3": (-40, 0, 150), "A1.4": (130, 90, 120),
        "A1.5": (200, 94, 100), "E1.1": (200, 100, 75), "E1.2": (-100, 400, 192)}


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, drop=()):
    pos = dict(BASE, **(pos or {}))
    us = [unit(k, *v) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, levels=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right",
               "A1.6": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def run(on=True, pos=None, levels=None, dg1=("A1.5",), prep=None, drop=(), tick=100, u="A1.4", mates=()):
    """(go, ratio, forecast line, PT1b line, logs) of A1.4 (or u) against E1.1."""
    FC.PT1B_ON = on
    logs = []
    t = tactician(logs, levels)
    st = scene(tick, pos, drop)
    t.tick = tick
    t.observe(st)
    if dg1:
        DG.publish(types.SimpleNamespace(tac=t), {"rec": {k: {} for k in dg1}}, tick - 1)
    if prep:
        prep(t, st)
    go, r = FC.decide(t, st, st["by_id"][u], st["by_id"]["E1.1"], t.foes(st), t.own(st), mates=mates, who="LR1")
    FC.PT1B_ON = SWITCH
    fl = next((x for x in logs if x.startswith("LR1: forecast")), "")
    pl = next((x for x in logs if x.startswith("PT1b: forecast")), "")
    return go, r, fl, pl, logs


NEAR = {"E1.1": (0, 10, 75), "A1.5": (0, 4, 100)}   # E1.1 100 m from his place: inside GN2

# ---- 1. the game scene: A1.5 withdraws (DG1), the general is held at his place (GN2)
g0, r0, f0, p0, _l = run(on=False)
check("switch off: the old forecast counts A1.5 and the general (the game line)",
      "A1.4+A1.5" in f0 and "(+A1.1 in" in f0 and p0 == "", (f0, p0))
g1, r1, f1, p1, l1 = run()
check("switch on: PT1b line drops A1.5 (withdraws) and A1.1 (held GN2)",
      p1.startswith("PT1b: forecast A1.4 vs E1.1 drops A1.5 (withdraws), A1.1 (held GN2): ratio "), p1)
check("switch on: the forecast line counts A1.4 alone", "own A1.4," in f1 and "A1.5" not in f1.split("enemy")[0]
      and "A1.1" not in f1.split("enemy")[0], f1)
check("switch on: ratio lower than with the dropped units, no go (one against one)",
      r1 < r0 and g1 is False and f1.endswith("no (one against one)") and p1.endswith(": no"), (r0, r1, f1))
check("no forecast error and no PT1b error in the log", not any("error" in x for x in l1), l1)

# ---- 2. DG1 publish and reader, through the real Commander.disengage (DG1 repeat)
def bridge():
    """A1.5 in melee with E1.1, a move order 300 m away, losing men: DG1 keeps a withdraw record and publishes it."""
    t = tactician([])
    com = types.SimpleNamespace(ex=X.Executor(), tac=t, log=lambda s: None, _dis_t={}, _dis_n={}, _dis_prev={})
    order = ("move", 0.0, -300.0, "run", 300.0, None)
    for k in range(6):
        us = [unit("A1.5", 0, 0, 100 - 3 * k), unit("E1.1", 0, 9, 75)]
        st = {"tick": k, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        lines = []
        if k == 0:
            com.ex.last["A1.5"], com.ex.sent["A1.5"] = order, 0
            lines = [X.fmt("A1.5", order)]
        G2.Commander.disengage(com, st, lines)
    return t


tb = bridge()
check("DG1 publish: Commander.disengage publishes the withdraw record; withdrawing reads it within 3 s, empty when "
      "older or without a tactician", DG.withdrawing(tb, 5) == {"A1.5"} and DG.withdrawing(tb, 9) == set()
      and DG.withdrawing(tactician([]), 5) == set() and DG.publish(types.SimpleNamespace(tac=None), {"rec": {}}, 1)
      is None, tb.__dict__.get("_dg1_pub"))

# ---- 3. the other "leaves the fight" reasons for a unit in the fight
_g, _r, _f, p, _l = run(dg1=(), prep=lambda t, st: t.withdrawn.add("A1.5"))
check("tac.withdrawn (WF1 / Z13z7) unit dropped as withdraws", "A1.5 (withdraws)" in p, p)
_g, _r, _f, p, _l = run(dg1=(), prep=lambda t, st: setattr(t, "retreating", {"A1.5": 1}))
check("retreating unit dropped as withdraws", "A1.5 (withdraws)" in p, p)
_g, _r, f, p, _l = run(dg1=(), levels={"A1.5": 4})
check("friend already in melee at H1 level 4 (wavering) stays on the own side", "A1.5" not in p and "A1.4+A1.5" in f,
      (f, p))
_g, _r, f, p, _l = run(dg1=(), levels={"A1.5": 3, "A1.4": 5}, pos=NEAR)
check("general near his place, the rider itself at level 5: all counted, no PT1b line", p == "" and "A1.4+A1.5" in f
      and "(+A1.1 in" in f, (f, p))


def rescue(levels, dg1=()):
    """GN1 (twai_genplus._pick_cav): our general A1.1 helps the friend A1.5 in melee with E1.1."""
    logs = []
    t = tactician(logs, levels)
    st = scene(100, dict(NEAR, **{"A1.1": (40, -20, 75)}), ("A1.3", "A1.4"))   # alone the general gives no
    t.tick = 100
    t.observe(st)
    if dg1:
        DG.publish(types.SimpleNamespace(tac=t), {"rec": {k: {} for k in dg1}}, 99)
    GNP._load()
    return GNP._pick_cav(t, st, st["by_id"]["A1.1"], t.foes(st), t.own(st)), logs


pk, lg = rescue({"A1.5": 4}, ("A1.5",))
check("GN1 rescue of the wavering friend A1.5 (in a DG1 withdraw too) still goes: the friend is a mate",
      pk is not None and pk[0]["id"] == "E1.1" and pk[1]["id"] == "A1.5" and not any(x.startswith("PT1b") for x in lg),
      (pk and (pk[0]["id"], pk[1]["id"], pk[2]), [x for x in lg if "forecast" in x]))

# ---- 4. general holds



def ge4(t, st):
    t.last_groups = [{"name": "General", "units": ["A1.1"]}]
    t.notes = {"A1.1": "behind the centre (GE4)"}


_g, _r, _f, p, _l = run(dg1=(), prep=ge4)
check("general on his GE4 slot and out of the GN2 radius: held GE4", "A1.1 (held GE4)" in p, p)
_g, _r, f, p, _l = run(dg1=(), prep=ge4, pos=NEAR)
check("general on his GE4 slot but the target inside the radius: he comes", "(+A1.1 in" in f and p == "", (f, p))
old_hg = C4.holds_general
C4.holds_general = lambda tac, st, g, foes, now=None: True
_g, _r, _f, p, _l = run(dg1=(), pos=NEAR, prep=lambda t, st: t.__dict__.update(_cmd4={"tgt": "E1.2"}))
check("CMD4 group holds the general on another target: held CMD4", "A1.1 (held CMD4)" in p, p)
_g, _r, f, p, _l = run(dg1=(), pos=NEAR, prep=lambda t, st: t.__dict__.update(_cmd4={"tgt": "E1.1"}))
check("CMD4 group with the general on the same target: he comes", "(+A1.1 in" in f and p == "", (f, p))
C4.holds_general = old_hg

# ---- 5. loan book (CMD5a) for helpers in N s
HELP = dict(NEAR, **{"A1.6": (60, -60, 120)})


def loan(t, st):
    t.__dict__["_h4"] = {"jobs": {"A1.3": {"rel": "A1.6", "foe": "E1.2", "t0": 90}}}
    CH._mem(t, 100)


_g, _r, f0h, p, _l = run(dg1=(), pos=HELP, drop=("A1.1",))
check("free helper A1.6 joins in N s without a loan", "(+A1.6 in" in f0h and p == "", (f0h, p))
_g, _r, f, p, _l = run(dg1=(), pos=HELP, drop=("A1.1",), prep=loan)
check("helper on loan (H4 to A1.3) is dropped", "A1.6 (on loan H4 to A1.3)" in p and "(+A1.6" not in f, (f, p))
old_core = CH._core
CH._core = lambda tac, uid, writer, now: "BF1 core on E1.1" if uid in ("A1.6", "A1.4") else None
_g, _r, f, p, _l = run(dg1=(), pos=HELP, drop=("A1.1",))
check("a core shared with the rider is no bar", "(+A1.6 in" in f and p == "", (f, p))
CH._core = lambda tac, uid, writer, now: "BF1 core on E1.2" if uid == "A1.6" else None
_g, _r, f, p, _l = run(dg1=(), pos=HELP, drop=("A1.1",))
check("a helper that is the core of another task is dropped", "A1.6 (BF1 core on E1.2)" in p, p)
CH._core = old_core
_g, _r, f, p, _l = run(dg1=(), pos=HELP, drop=("A1.1",), levels={"A1.6": 4})
check("a wavering helper that still has to come is dropped", "A1.6 (wavering)" in p and "(+A1.6" not in f, (f, p))

# ---- 6. error path and switch
old_gone = FC._gone
FC._gone = lambda tac, m, now: 1 / 0
g, r, f, p, l = run()
FC._gone = old_gone
check("PT1b error: logged once, the forecast counts as before (no forecast error)",
      any(x.startswith("PT1b: error") for x in l) and "A1.4+A1.5" in f and not any("forecast error" in x for x in l),
      l)
g2, r2 = run(on=False)[:2]
check("switch off: same result as before (repeatable)", (g2, round(r2, 3)) == (g0, round(r0, 3)), (g0, r0, g2, r2))
check("escape_ok still gives a bool", isinstance(FC.escape_ok(tactician([]), scene(5), scene(5)["by_id"]["A1.4"],
                                                               scene(5)["by_id"]["E1.1"], [], []), bool))

# ---- 7. Tactician.step guard: whole steps with the switch on and off (GN1 asks the forecast), no error lines
real, calls = FC.really, [0]


def counted(*a, **k):
    calls[0] += 1
    return real(*a, **k)


FC.really = counted
for on in (True, False):
    FC.PT1B_ON = on
    logs, calls[0] = [], 0
    t = tactician(logs, {"A1.5": 4})
    ok, err = True, ""
    try:
        for k in range(8):
            st = scene(200 + k, dict(NEAR, **{"A1.1": (40, -20, 75)}))
            if k == 3:
                DG.publish(types.SimpleNamespace(tac=t), {"rec": {"A1.5": {}}}, 202)
            t.step(st, {})
    except Exception as e:  # noqa
        ok, err = False, "%s: %s" % (type(e).__name__, e)
    FC.PT1B_ON = SWITCH
    check("Tactician.step 8 ticks, switch %s: the forecast runs, no exception, no forecast or PT1b error"
          % ("on" if on else "off"), ok and calls[0] > 0 and not any("forecast error" in x or "PT1b: error" in x
                                                                     for x in logs),
          (err, calls[0], [x for x in logs if "error" in x][:3]))
FC.really = real

print("RESULT %d FAIL" % len(fails) if fails else "RESULT all OK")
raise SystemExit(len(fails))
