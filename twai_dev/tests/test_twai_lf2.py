"""test_twai_lf2.py - LF2: one front for line 1, flank and rear threats to line 2 and the reserve (twai_onefront.py,
owner rule 2026-11-25). FC1 group faces for Line 1 and Line 2, the line 1 front sector of LC1 (verdict, pair_ok),
the cover jobs of line 2 (spears first against riders, a face to each threat, also backwards), the hit unit without
line 2, the line 1 facing spread and the log with the battle state, the FLD7 overlap wing hysteresis, switch off.
Synthetic scenes in metres (x east, z north), types from twai_units.json, and scene 1 of the IV3 runner.
Start: python twai_dev\\tests\\test_twai_lf2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import sys

import twai_scene as S   # first: sets a temp TWAI_GAME before the runtime imports
import twai_arbclaim as AC
import twai_frontface as FC
import twai_linekeep as LK
import twai_onefront as OF
import twai_tactics as T

DB = S.DB
fails = []
SWORD, SPEAR, CAV = "Gal_Shortswordsmen", "Car_Libyan_Spears", "Car_Cav"


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def deg(v):
    """Bearing of a vector in degrees (0 north, 90 east, 180 south)."""
    return math.degrees(math.atan2(v[0], v[1])) % 360.0


def u(uid, typ, kind, x, z, men=160, bearing=0.0):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 0, "general": False, "width": 40.0,
            "hidden": False, "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False}


def own(line2=True):
    out = [u("A1.%d" % (i + 2), SWORD, "inf", x, -200.0) for i, x in enumerate((-200, -100, 0, 100, 200))]
    if line2:
        out += [u("A1.7", SWORD, "inf", 100, -260), u("A1.8", SPEAR, "inf", 160, -260)]
    return out


def state(foe, tick=200, line2=True):
    units = own(line2) + foe
    return {"tick": tick, "units": units, "by_id": {x["id"]: x for x in units}, "phase": "battle"}


def front():
    return [u("E1.%d" % (i + 2), SWORD, "inf", x, -120.0) for i, x in enumerate((-150, -50, 50, 150))]


def tac(line2=True, phase="engage"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 7)}
    if line2:
        t.roles.update({"A1.7": "line2", "A1.8": "line2"})
    t.anchor = (0.0, -170.0)
    t.face = (0.0, 130.0)   # straight north
    t.phase = phase
    return t, logs


def run(t, st):
    t.tick = st["tick"]
    FC.update(t, st, t.with_role(st, "line1"), t.foes(st))


def gface(t, st, name, c, units=("A1.6",)):
    g = t.line_group(name, [st["by_id"][x] for x in units], c, 40.0)
    return deg((g["face"][0] - c[0], g["face"][1] - c[1]))


def groups_of(st, line2=True):
    gs = [{"name": "Line 1", "units": ["A1.%d" % k for k in range(2, 7)], "task": "move", "to": [0.0, -200.0],
           "shape": "line", "face": [0.0, 100.0], "run": False}]
    if line2:
        gs.append({"name": "Line 2", "units": ["A1.7", "A1.8"], "task": "move", "to": [130.0, -260.0], "shape": "line",
                   "face": [130.0, 40.0], "run": False})
    return gs


def cover(gs):
    return {g["name"]: g for g in gs if str(g.get("name")).startswith("LF2 cover")}


RIGHT_END = (150.0, -200.0)
rider = u("E1.8", CAV, "cav", 290, -210)

# ---------------------------------------------------------------- threat frame
t, _ = tac()
st = state(front() + [rider])
fr = OF.frame(t, st)
check("frame: foot in front is no threat, the rider beyond our right end is a flank threat, his unit behind is rear",
      OF.threat_kind(fr, (50.0, -120.0)) is None and OF.threat_kind(fr, (290.0, -210.0)) == "flank"
      and OF.threat_kind(fr, (0.0, -330.0)) == "rear" and OF.threat_kind(fr, (700.0, -210.0)) is None,
      (fr, OF.threat_kind(fr, (290.0, -210.0)), OF.threat_kind(fr, (0.0, -330.0))))

# ---------------------------------------------------------------- 1. Line 1 front: FC1 group face
t, logs = tac()
st = state([rider] + [u("E1.2", SWORD, "inf", 0, 200)])
run(t, st)
a_on = gface(t, st, "Line 1", RIGHT_END)
check("line 1: a single flank rider near the right end does not turn Line 1 (line 2 exists), it faces his foot ahead",
      a_on > 330.0 or a_on < 30.0, a_on)
OF.LF2_ON = False
t0, _ = tac()
run(t0, st)
a_off = gface(t0, st, "Line 1", RIGHT_END)
OF.LF2_ON = True
check("switch off: today's FC1 turns Line 1 to the rider (about east)", 75.0 < a_off < 105.0, a_off)
st_nb = state([rider] + [u("E1.2", SWORD, "inf", 0, 200)], line2=False)
t1, _ = tac(line2=False)
run(t1, st_nb)
a_nb = gface(t1, st_nb, "Line 1", RIGHT_END)
check("no line 2, no reserve: Line 1 turns to the rider as FC1 says", 75.0 < a_nb < 105.0, a_nb)
t2, _ = tac()
st2 = state(front() + [rider])
run(t2, st2)
a_ff = gface(t2, st2, "Line 1", RIGHT_END)
check("line 1: with his foot in front and a rider on the flank, Line 1 faces only the front foot (spread small)",
      a_ff < 40.0 or a_ff > 320.0, a_ff)
# hysteresis: his foot faced at 50 deg drifts to 70 deg (kept up to LF2_KEEP_DEG), then leaves: the facing stays
t3, _ = tac()
k1 = state([u("E1.2", SWORD, "inf", 150 + 92, -200 + 77)], tick=200)
run(t3, k1)
a_k1 = gface(t3, k1, "Line 1", RIGHT_END)
k2 = state([u("E1.2", SWORD, "inf", 150 + 113, -200 + 41)], tick=201)
run(t3, k2)
a_k2 = gface(t3, k2, "Line 1", RIGHT_END)
t4, _ = tac()
run(t4, k1)
gface(t4, k1, "Line 1", RIGHT_END)
k3 = state([u("E1.2", SWORD, "inf", 150 + 400, -200 + 41)], tick=201)
run(t4, k3)
a_k3 = gface(t4, k3, "Line 1", RIGHT_END)
check("line 1: his foot faced at 50 deg is kept at 70 deg; gone at 50 deg, the group keeps its facing (no snap back)",
      45.0 < a_k1 < 55.0 and 65.0 < a_k2 < 75.0 and 45.0 < a_k3 < 55.0, (a_k1, a_k2, a_k3))

# ---------------------------------------------------------------- 1. Line 2 faces one threat, no mean
t, logs = tac()
behind = u("E1.9", SWORD, "inf", 60, -380)
st = state([u("E1.2", SWORD, "inf", -60, -150), behind])
run(t, st)
a2 = gface(t, st, "Line 2", (0.0, -280.0), ("A1.7",))
want = deg((60.0, -100.0))
check("line 2: faces the single rear threat (backwards, not the mean with the foot in front), the FC1 log names it",
      abs(a2 - want) < 1.0 and 90.0 < a2 < 270.0 and "FC1: Line 2 faces E1.9 (rear threat)" in logs, (a2, want, logs))

# ---------------------------------------------------------------- 1. line 1 jobs: front sector only (LC1 hooks)
t, logs = tac()
flank_foot = u("E1.9", SWORD, "inf", 330, -190)
st = state(front() + [flank_foot])
a6 = st["by_id"]["A1.6"]
why = OF.off_front(t, st, a6, flank_foot)
check("line 1 job: a flank foot target is outside the front sector (line 2 exists), the foot in front is fine",
      bool(why) and "E1.9" in why and OF.off_front(t, st, a6, st["by_id"]["E1.5"]) is None, why)
check("LC1: pair_ok refuses the flank pair, verdict names LF2", not LK.pair_ok(t, st, a6, flank_foot)
      and "LF2" in (LK.verdict(t, st, a6, {"name": "Pair A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.9"})
                     or ""), LK.verdict(t, st, a6, {"name": "Pair A1.6", "task": "attack", "target": "E1.9"}))
hit = u("E1.9", CAV, "cav", 200, -225)   # a rider in his back
st_h = state(front() + [hit], line2=False)
t_h, _ = tac(line2=False)
ang = OF._deg((0.0, 1.0), (0.0, -25.0))
st_m = state(front() + [dict(hit, x=200.0, z=-215.0)])
st_far = state(front() + [dict(hit, x=200.0, z=-300.0)])
check("hit unit: without line 2 it may turn more than 90 deg (rider in its back); with line 2 only in melee",
      ang > 90.0 and OF.off_front(t_h, st_h, st_h["by_id"]["A1.6"], hit) is None
      and OF.off_front(t, st_m, st_m["by_id"]["A1.6"], st_m["by_id"]["E1.9"]) is None
      and OF.off_front(t, st_far, st_far["by_id"]["A1.6"], st_far["by_id"]["E1.9"]) is not None, ang)

# ---------------------------------------------------------------- 2. flank and rear threats to line 2
t, logs = tac()
st = state(front() + [rider])
gs = groups_of(st)
OF.apply(t, st, gs, t.foes(st))
cv = cover(gs)
g8 = cv.get("LF2 cover A1.8")
check("line 2: the flanking rider is taken by the plain spear first (A1.8, not the nearer sword A1.7), one log line",
      list(cv) == ["LF2 cover A1.8"] and g8["units"] == ["A1.8"] and g8["task"] == "move"
      and any(x.startswith("LF2: A1.8 takes the flank rider E1.8") for x in logs), (list(cv), logs))
fa = deg((g8["face"][0] - g8["to"][0], g8["face"][1] - g8["to"][1]))
wa = deg((290.0 - g8["to"][0], -210.0 - g8["to"][1]))
check("line 2: the cover faces the rider (its own facing) and stands between it and the line end",
      abs(fa - wa) < 1.0 and 200.0 < g8["to"][0] < 290.0, (fa, wa, g8["to"]))
check("line 2: the cover unit left the Line 2 group, an LF2 claim is written, FLD7 may not take it",
      "A1.8" not in next(g for g in gs if g["name"] == "Line 2")["units"]
      and (AC.claim_of(t, "A1.8", 200) or {}).get("src") == "LF2" and not AC.may_take(t, "A1.8", "FLD7", 200),
      AC.claim_of(t, "A1.8", 200))
back = u("E1.8", CAV, "cav", 120, -420)
st_b = state(front() + [back])
t_b, _ = tac()
gs_b = groups_of(st_b)
OF.apply(t_b, st_b, gs_b, t_b.foes(st_b))
gb = list(cover(gs_b).values())
fb = deg((gb[0]["face"][0] - gb[0]["to"][0], gb[0]["face"][1] - gb[0]["to"][1])) if gb else None
check("line 2: a rider in the rear is faced backwards (back to the own army)", gb and 150.0 < fb < 210.0, (gb, fb))
st2 = state(front() + [dict(rider, x=285.0)], tick=201)
gs2 = groups_of(st2)
OF.apply(t, st2, gs2, t.foes(st2))
check("line 2: the job is kept next tick (same unit, same threat, no churn)", list(cover(gs2)) == ["LF2 cover A1.8"]
      and t._lf2["jobs"]["A1.8"]["e"] == "E1.8", t._lf2.get("jobs"))
t_r, _ = tac()
gs_r = groups_of(st) + [{"name": "Reserve against E1.8", "units": ["A1.9"], "task": "attack", "target": "E1.8"}]
OF.apply(t_r, st, gs_r, t_r.foes(st))
check("taken: a threat the reserve rule fends off gets no second unit", not cover(gs_r), list(cover(gs_r)))

# ---------------------------------------------------------------- 4. spread and log line with the battle state
t, logs = tac()
st = state(front() + [rider], tick=300)
for x, b in zip(("A1.2", "A1.3", "A1.4", "A1.5", "A1.6"), (350.0, 355.0, 0.0, 5.0, 8.0)):
    st["by_id"][x]["bearing"] = b
check("spread: circular range of line 1 facings (350 to 8 deg is 18 deg)", abs(OF.spread(t, st) - 18.0) < 1e-6,
      OF.spread(t, st))
t.verdict.last_log = 300
OF.apply(t, st, groups_of(st), t.foes(st))
check("log: with the battle state line one LF2 line, spread and the rear threats taken",
      "LF2: line 1 facing spread 18 deg, rear threats taken by A1.8 (E1.8)" in logs, logs)

# ---------------------------------------------------------------- 3. FLD7 keeps the overlap wing
t, logs = tac()
m = {}


def ks(now, need_r, need_l, centre=0.0, width=240.0):
    """Both wings overlapped by line 1 (FLD7 'line'); need = how far line 1 lacks to pass his end (negative: beyond)."""
    plans = {1: (100.0, 0.0, ["A1.6"]), -1: (-100.0, 0.0, ["A1.2"])}
    info = {}
    edge = {1: centre + width / 2.0, -1: centre - width / 2.0}
    hi, lo = edge[1] - need_r, edge[-1] + need_l
    his = [(None, centre - width / 2.0 + 20, 0, 40), (None, centre + width / 2.0 - 20, 0, 40)]
    skip = OF.keep_side(t, m, plans, info, edge, lo, hi, his, now)
    return skip, plans, info


skip, plans, info = ks(0, -30.0, -10.0)
w_free = OF.skip_wing(m, -1)
m["jobs"] = {"A1.8": {"e": "E1.5", "wing": 1}}
w_block, w_right = OF.skip_wing(m, -1), OF.skip_wing(m, 1)
m.pop("jobs")
check("FLD7: first choice is the wing that overlaps more (right), plans kept; the left gets no wrap only while the "
      "right is wrapped", skip == -1 and sorted(plans) == [-1, 1] and not info and not w_free and w_block
      and not w_right, (skip, plans, info, w_free, w_block, w_right))
sides = [m["lf2"]["side"] for k in range(1, 31) for _ in [ks(k, -10.0 if k % 6 < 3 else -40.0, -35.0)]]
check("FLD7: the overlap side does not flip when the other wing is better only for a few seconds", set(sides) == {1},
      sides)
for k in range(31, 47):
    ks(k, -10.0, -40.0)
check("FLD7: the other wing clearly better for 15 s: the side switches once, logged",
      m["lf2"]["side"] == -1 and any(x.startswith("LF2: FLD7 overlap wing right -> left") for x in logs), (m["lf2"], logs))
ks(48, -60.0, -10.0, centre=80.0)
check("FLD7: his line moved 80 m: the choice is made again at once", m["lf2"]["side"] == 1, m["lf2"])
p_two = {1: (100.0, 0.0, []), -1: (-100.0, 0.0, [])}
OF.keep_side(t, m, p_two, {}, {1: 120.0, -1: -120.0}, -100.0, 100.0, [(None, 0.0, 0, 40)], 49)
check("FLD7: two wings that need units both keep their plan (FLD7 lengthens both)", sorted(p_two) == [-1, 1], p_two)

# ---------------------------------------------------------------- switch off
OF.LF2_ON = False
t, logs = tac()
st = state(front() + [rider])
gs = groups_of(st)
OF.apply(t, st, gs, t.foes(st))
p_off = {1: (100.0, 0.0, ["A1.6"]), -1: (-100.0, 0.0, ["A1.2"])}
off_ok = (not cover(gs) and OF.off_front(t, st, st["by_id"]["A1.6"], flank_foot) is None
          and OF.keep_side(t, {}, p_off, {}, {1: 120.0, -1: -120.0}, -150.0, 150.0, [(None, 0.0, 0, 40)], 0) is None
          and sorted(p_off) == [-1, 1] and "_lf2" not in t.__dict__)
OF.LF2_ON = True
check("switch off: no cover job, no sector refusal, FLD7 plans untouched, no LF2 memory", off_ok)

# ---------------------------------------------------------------- scene 1 with LF2 on and off
r_on = S.run_scene(1)
with S.switches_off(S.resolve(["twai_onefront.LF2_ON"])):
    r_off = S.run_scene(1)
check("scene 1: no LF2 error, no run error, invariants not worse than with LF2 off",
      not any("LF2" in x for x in r_on["logged_errors"]) and not r_on["errors"]
      and sum(r_on["invariants"].values()) <= sum(r_off["invariants"].values()),
      (r_on["logged_errors"], r_on["errors"], r_on["invariants"], r_off["invariants"]))

print("all checks passed" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails)))
sys.exit(len(fails))
