"""test_twai_ws1.py - WS1 (game test 20261130_000308 battle 2, W2a): the phalanx wall slots use the DP1 order width.
A1.3, A1.2 and A1.6 stood "on slot" 14 to 15 m apart (need 25 to 26 m): the slots came from the bridge widths 12 and
13 m before DP1 widened the units to 28, 22 and 21 m, were never computed again (no widths in the plan signature),
and a slot that moved by 11 m was never sent (resend 25 m, on slot 12 m). Module twai_slotwidth.py, hooks in
twai_exec (compute_slots, resolve_overlaps, changed, the on slot status), twai_linekeep.width and Tactician.step.
Synthetic scenes in metres. Start: python twai_dev\\tests\\test_twai_ws1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_blockorder as BO
import twai_exec as X
import twai_linekeep as LK
import twai_pikewall as PKW
import twai_slotwidth as WS
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites"
DP1W = {"A1.2": 21.5, "A1.3": 28.0, "A1.6": 20.6}   # W2a: DP1 order widths (bridge 12/13/12 at Claude's plan 1)


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, width, men=160):
    return {"id": uid, "side": uid[0], "type": typ, "kind": "inf", "x": float(x), "z": float(z), "bearing": 180.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick=100, pos=None, dp1=True, widths=None):
    """W2a: the block A1.2 (pike), A1.3 and A1.6 (hoplites) facing south, bridge widths 12/13/12 m."""
    p = {"A1.2": (30, 150), "A1.3": (45, 150), "A1.6": (60, 150)}
    p.update(pos or {})
    w = {"A1.2": 12.0, "A1.3": 13.0, "A1.6": 12.0}
    us = [unit("A1.2", HOP, *p["A1.2"], width=w["A1.2"]), unit("A1.3", PIKE, *p["A1.3"], width=w["A1.3"]),
          unit("A1.6", HOP, *p["A1.6"], width=w["A1.6"]), unit("E1.4", HOP, 45, -200, 30.0)]
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if dp1:
        st["dp1_width"] = dict(widths or DP1W)
    return st


def wall(to=(45.0, 150.0), gap=PKW.PKW1_GAP_M, name=PKW.WALL):
    return {"name": name, "units": ["A1.2", "A1.3", "A1.6"], "task": "move", "shape": "line", "gap": gap,
            "to": list(to), "face": [to[0], to[1] - 300.0], "order": ["A1.2", "A1.3", "A1.6"], "run": False}


def spacing(sl):
    ks = ["A1.2", "A1.3", "A1.6"]
    return [math.hypot(sl[ks[i]][0] - sl[ks[i + 1]][0], sl[ks[i]][1] - sl[ks[i + 1]][1]) for i in range(2)]


def slots(g, st):
    gg, _ = X.normalize_plan({"intent": "t", "groups": [g]}, st)
    return X.compute_slots(gg[0], st)


def lines_for(ex, st, uid):
    return [ln for ln in ex.order_lines(st, ex.step(st)) if ln.startswith("o=%s," % uid)]


class Tac(object):
    def __init__(self):
        self.logs = []

    def log(self, s):
        self.logs.append(s)


print("--- 1. slots by the DP1 order width (W2a)")
check("1a: switch WS1_ON on by default, values 3 m gap, 3 m resend, 4 m on slot, 2 m log",
      WS.WS1_ON is True and (WS.WS1_GAP_M, WS.WS1_RESEND_M, WS.WS1_SLOT_M, WS.WS1_LOG_M) == (3.0, 3.0, 4.0, 2.0))
st = scene()
sp = spacing(slots(wall(), st))
check("1b: DP1 widths 21.5 / 28 / 20.6 m: slot centres %.2f and %.2f m apart (26.75 and 26.3 m)" % tuple(sp),
      abs(sp[0] - 26.75) < 0.01 and abs(sp[1] - 26.3) < 0.01, sp)
WS.WS1_ON = False
sp0 = spacing(slots(wall(), st))
WS.WS1_ON = True
check("1c: switch off: the bridge widths 12 / 13 / 12 m as in the session: %.2f and %.2f m (14.5 m)" % tuple(sp0),
      abs(sp0[0] - 14.5) < 0.01 and abs(sp0[1] - 14.5) < 0.01, sp0)
st_s = scene(dp1=False)
sp_s = spacing(slots(wall(), st_s))
check("1d: siege or street (no st['dp1_width']): the bridge widths, as before (%.2f m)" % sp_s[0],
      abs(sp_s[0] - 14.5) < 0.01 and abs(sp_s[1] - 14.5) < 0.01, sp_s)
st_p = scene(widths={"A1.3": 28.0})
sp_p = spacing(slots(wall(), st_p))
check("1e: a unit without a DP1 width keeps its bridge width (12 + 28: %.1f m)" % sp_p[0],
      abs(sp_p[0] - 22.0) < 0.01 and abs(sp_p[1] - 22.0) < 0.01, sp_p)

print("--- 2. LK.width (PKW1 wall, BA2 and LH1 lanes, BO1) reads the DP1 mark")
st = scene()
n = WS.mark(st)
u3 = st["by_id"]["A1.3"]
check("2a: mark() puts width_dp1 on the 3 members; LK.width(A1.3) = 28 m (bridge 13 m)",
      n == 3 and LK.width(u3) == 28.0 and u3["width"] == 13.0, (n, LK.width(u3)))
WS.WS1_ON = False
w_off = LK.width(u3)
WS.WS1_ON = True
check("2b: switch off: LK.width is the bridge width again (%.0f m); an enemy (no mark) keeps its own" % w_off,
      w_off == 13.0 and LK.width(st["by_id"]["E1.4"]) == 30.0 and WS.mark(scene(dp1=False)) == 0, w_off)
offs, bw = PKW._block([st["by_id"][x] for x in ("A1.2", "A1.3", "A1.6")], PKW.PKW1_GAP_M)
check("2c: the PKW1 block is 21.5 + 28 + 20.6 + 2 x 2 = 74.1 m wide (%.1f m); offsets match the executor's slots" % bw,
      abs(bw - 74.1) < 0.01 and abs((offs["A1.3"] - offs["A1.2"]) - 26.75) < 0.01, (offs, bw))
st2 = scene()
WS.mark(st2)
t = T.Tactician(DB, log=None)
t.phase, t.phase_since, t.plan = "advance", 0, {"intent": "x", "posture": "attack"}
t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
t.anchor, t.face, t.front_ref = (45.0, 150.0), (45.0, -150.0), None
t.init_men = {u["id"]: u["men"] for u in st2["units"]}
t.notes, t.tick, t.step_since = {}, 100, 0
t._bo1 = {"order": ["A1.2", "A1.3", "A1.6"], "tick": 100, "said": {}}
sl = {x: BO.slot_lat(t, st2, x, {"bc": 0.0}) for x in ("A1.2", "A1.3", "A1.6")}
check("2d: BO1 slot laterals 26.75 and 26.3 m apart (got %s)" % sl, None not in sl.values()
      and abs(abs(sl["A1.3"] - sl["A1.2"]) - 26.75) < 0.01 and abs(abs(sl["A1.6"] - sl["A1.3"]) - 26.3) < 0.01, sl)

print("--- 3. resolve_overlaps with the DP1 widths")
st = scene()
behind = {"name": "Line 2", "units": ["A1.2"], "task": "move", "shape": "line", "to": [45.0 + 30.0, 150.0 + 20.0],
          "face": [75.0, -150.0]}
wl = {"name": "Line 1", "units": ["A1.3", "A1.6"], "task": "move", "shape": "line", "to": [45.0, 150.0],
      "face": [45.0, -150.0]}


def overlap_warn(stt):
    gs, _ = X.normalize_plan({"intent": "t", "groups": [dict(wl), dict(behind)]}, stt)
    for g in gs:
        g["slots"] = X.compute_slots(g, stt)
    return X.resolve_overlaps(gs, stt)


w_on = overlap_warn(st)
WS.WS1_ON = False
w_off = overlap_warn(st)
WS.WS1_ON = True
check("3a: a group 20 m behind the wall end overlaps the 28 m wide DP1 unit and is shifted back (%s); with the "
      "bridge widths it was not (%s)" % (w_on, w_off), len(w_on) == 1 and "shifted back" in w_on[0] and not w_off,
      (w_on, w_off))

print("--- 4. the plan signature carries the rounded DP1 widths")
tac = Tac()
s1 = WS.sig(tac, scene(), [])
s2 = WS.sig(tac, scene(widths=dict(DP1W, **{"A1.3": 31.5})), [])
s3 = WS.sig(tac, scene(widths=dict(DP1W, **{"A1.3": 28.2})), [])
check("4a: a new DP1 width changes the signature (new plan, new slots); 0.2 m of rounding noise does not",
      s1.startswith("|WS1 ") and s1 != s2 and s1 == s3, (s1, s2, s3))
WS.WS1_ON = False
s_off = WS.sig(tac, scene(), [])
WS.WS1_ON = True
check("4b: switch off or no DP1 widths (siege): empty part, the signature is the old one",
      s_off == "" and WS.sig(tac, scene(dp1=False), []) == "", (s_off,))

print("--- 5. W2a: a recomputed wall slot goes out, the tight on slot test")
ex = X.Executor()
st = scene(widths={"A1.2": 12.0, "A1.3": 13.0, "A1.6": 12.0})   # DP1 still at the bridge widths
ex.set_plan({"intent": "t", "groups": [wall()]}, st)
first = lines_for(ex, st, "A1.6")
st = scene()   # DP1 widened the units: the plan goes again (4a), the slots are computed anew
ex.set_plan({"intent": "t", "groups": [wall()]}, st)
mv = math.hypot(ex.mem["A1.6"]["home"][0] - ex.last["A1.6"][1], ex.mem["A1.6"]["home"][1] - ex.last["A1.6"][2])
again = lines_for(ex, st, "A1.6")
check("5a: A1.6's slot moved %.1f m (about 11 m as in the session) and its order goes out again" % mv,
      len(first) == 1 and 9.0 < mv < 13.0 and len(again) == 1, (first, again, mv))
def shift_case(gap, dx, name=PKW.WALL, on=True):
    WS.WS1_ON = on
    try:
        e = X.Executor()
        stt = scene()
        e.set_plan({"intent": "t", "groups": [wall(gap=gap, name=name)]}, stt)
        lines_for(e, stt, "A1.3")
        e.set_plan({"intent": "t", "groups": [wall(to=(45.0 + dx, 150.0), gap=gap, name=name)]}, stt)
        return lines_for(e, stt, "A1.3")
    finally:
        WS.WS1_ON = True


check("5b: switch off: an 11 m move of the wall slot is never sent (the session's bug: 25 m resend)",
      shift_case(2.0, 11.0, on=False) == [] and len(shift_case(2.0, 11.0)) == 1)
check("5c: a 4 m shift of the wall slot goes out again (gap 2 m)", len(shift_case(2.0, 4.0)) == 1)
check("5d: a 4 m shift of a normal line (gap 6 m) is not resent (25 m rule unchanged)",
      shift_case(6.0, 4.0, name="Line 1") == [])
check("5e: a 2 m shift of the wall is not resent; switch off: a 4 m shift is not resent",
      shift_case(2.0, 2.0) == [] and shift_case(2.0, 4.0, on=False) == [])
ex = X.Executor()
st = scene()
ex.set_plan({"intent": "t", "groups": [wall()]}, st)
lines_for(ex, st, "A1.3")
n_churn = 0
for k in range(6):
    st = scene(tick=101 + k)
    n_churn += len([ln for ln in ex.order_lines(st, ex.step(st)) if ln.startswith("o=A1.")])
check("5f: no churn: 6 steady ticks send no wall order (%d lines)" % n_churn, n_churn == 0, n_churn)
ex = X.Executor()
st = scene()
ex.set_plan({"intent": "t", "groups": [wall()]}, st)
h = ex.mem["A1.3"]["home"]
st = scene(pos={"A1.3": (h[0] + 6.0, h[1])})
ex.step(st)
s_far = ex.status.get("A1.3")
st = scene(pos={"A1.3": (h[0] + 3.0, h[1])})
ex.step(st)
s_near = ex.status.get("A1.3")
ex2 = X.Executor()
ex2.set_plan({"intent": "t", "groups": [wall(gap=6.0, name="Line 1")]}, scene())
h2 = ex2.mem["A1.3"]["home"]
ex2.step(scene(pos={"A1.3": (h2[0] + 6.0, h2[1])}))
check("5g: a wall member 6 m off its slot is still marching, 3 m off it is on slot; a normal line member 6 m off is "
      "on slot (12 m)", s_far.startswith("marching") and s_near == "on slot"
      and ex2.status.get("A1.3") == "on slot", (s_far, s_near, ex2.status.get("A1.3")))

print("--- 6. the WS1 slot log line")
tac = Tac()
st = scene(tick=200)
g = wall()
WS.sig(tac, st, [g])
WS.sig(tac, scene(tick=201), [g])
first = [x for x in tac.logs if x.startswith("WS1: slots")]
check("6a: one line 'WS1: slots A1.2 x,z A1.3 x,z A1.6 x,z | widths ...' (no repeat on the same slots): %s" % (
      first[:1]), len(first) == 1 and first[0].startswith("WS1: slots A1.2 ")
      and "| widths A1.2 21.5 A1.3 28 A1.6 20.6" in first[0], first)
WS.sig(tac, scene(tick=205), [wall(to=(46.0, 150.0))])
WS.sig(tac, scene(tick=206), [wall(to=(50.0, 150.0))])
WS.sig(tac, scene(tick=207), [wall(to=(55.0, 150.0))])
more = [x for x in tac.logs if x.startswith("WS1: slots")]
check("6b: a 1 m move gives no line, a 5 m move one line, the next within 3 s none (got %d lines)" % len(more),
      len(more) == 2 and "A1.2 76," in more[1], more)
WS.sig(tac, scene(tick=211), [wall(to=(55.0, 150.0))])
more = [x for x in tac.logs if x.startswith("WS1: slots")]
check("6c: after 3 s the pending move is logged (%d lines)" % len(more), len(more) == 3 and "A1.2 81," in more[2],
      more)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
