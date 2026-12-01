"""test_twai_fr2.py - FR2: FR1 blocked both ways round a bound pike block, the unit attacks the nearest enemy that is in
melee with an own unit (twai_flankfall.py, hook in twai_flankround.order). Synthetic states (metres, bearing 0 = facing
+z), the FR1 "both ways blocked" scene (pikes E1.2, E1.3 and E1.4 beside them). Start: python twai_dev/tests/test_twai_fr2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_flankfall as FF
import twai_flankround as FR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE = "Gre_Bronze_Shield_Pike"
FR.FR1_ON = True
FF.FR2_ON = True   # the test pins the switch (S checks off)
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, typ=None, width=40.0, bearing=0.0, men=120):
    return {"id": uid, "side": uid[0], "type": typ or "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


FIELD = {"pa1_field": True, "phase": "battle", "fr1_blocks": {"E1.2": "pike"}}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(FIELD if extra is None else extra)
    return st


def att(uid, tgt, how="rear"):
    return {"name": "D " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "cycle": False,
            "attack_from": how}


def base(binders=True, mover=("A1.5", "cav", -30, 60)):
    """FR1's both-ways-blocked scene; A1.3 fights the pike front, A1.4 fights E1.3."""
    us = [unit("E1.2", "inf", 0, 0, typ=PIKE, width=60.0), unit("E1.3", "inf", -44, 8), unit("E1.4", "inf", 44, 8),
          unit(*mover)]
    if binders:
        us += [unit("A1.3", "inf", 0, 25, bearing=180.0), unit("A1.4", "inf", -44, 35, bearing=180.0)]
    return us


def run(units, ticks=1, extra=None, uid="A1.5"):
    """Executor ticks without movement; returns (orders per tick for uid, executor, FR lines)."""
    FR.flush(None)
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": [att(uid, "E1.2")]}, scene(1, units, extra))
    out = []
    for tick in range(1, ticks + 1):
        out.append(ex.step(scene(tick, units, extra)).get(uid))
    return out, ex, FR.flush(None)


LINE = "FR2: A1.5 both ways round blocked: attacks E1.3 (in melee with A1.4)"

# --- A. the A1.7 case: both ways blocked, the pikes are bound: attack the bound neighbour E1.3
o, ex, lines = run(base(), ticks=3)
check("A1 both ways blocked, target bound: attacks E1.3 (bound by A1.4)", o[0][:2] == ("attack", "E1.3"), o)
check("A2 status FR2 and the log line", ex.status["A1.5"].startswith("FR2: both ways round E1.2 blocked, attacks E1.3")
      and LINE in lines, (ex.status.get("A1.5"), lines))
check("A3 the log line once in 3 ticks, the attack stays", lines.count(LINE) == 1
      and all(x and x[:2] == ("attack", "E1.3") for x in o), (lines, o))
check("A4 never the pike front: no attack on E1.2", all(x[1] != "E1.2" for x in o if x and x[0] == "attack"), o)

res = []
for mv in (("A1.5", "cav", -30, 60), ("A1.7", "inf", -30, 60)):   # walk in toward E1.3: a way round opens at ~18 m
    us = base(mover=mv)
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": [att(mv[0], "E1.2")]}, scene(1, us))
    mu = [x for x in us if x["id"] == mv[0]][0]
    for tk, (x, z) in enumerate([(-30, 60), (-35, 45), (-40, 35), (-42, 26), (-43, 20)], 1):
        mu["x"], mu["z"] = float(x), float(z)
        res.append((mv[0], tk, ex.step(scene(tk, us)).get(mv[0])))
check("A5 latch: the attack on E1.3 goes on to contact (no flip back to FR1's walk), rider and foot",
      all(r[2] and r[2][:2] == ("attack", "E1.3") for r in res), res)

# --- S. switch off: FR1's hold exactly as before, no FR2 memory, no FR2 line
FF.FR2_ON = False
try:
    o_off, ex_off, l_off = run(base(), ticks=2)
finally:
    FF.FR2_ON = True
check("S1 switch off: FR1 holds (halt, 'FR1: holds, both ways')", all(x and x[0] == "halt" for x in o_off)
      and ex_off.status["A1.5"].startswith("FR1: holds, both ways"), (o_off, ex_off.status.get("A1.5")))
check("S2 switch off: no FR2 memory and no FR2 line", "fr2" not in ex_off.mem["A1.5"]
      and not any(s.startswith("FR2") for s in l_off), (ex_off.mem["A1.5"].keys(), l_off))

# --- B. no work: target free, lane through an own body, line 1 member, far enemy
o, ex, lines = run(base(binders=False) + [unit("A1.4", "inf", -44, 35, bearing=180.0)])
check("B1 target pikes free (FL1): no FR2 attack, no FR2 line", not (o[0] and o[0][0] == "attack")
      and not any(s.startswith("FR2") for s in lines), (o, lines))
mid = [unit("A1.6", "inf", -37, 52)]
o, ex, lines = run(base() + mid, ticks=25)
said = [s for s in lines if s.startswith("FR2: A1.5 both ways round E1.2 blocked: no reachable enemy")]
check("B2 an own unit midway on the lane: holds (FR1 halt)", all(x and x[0] == "halt" for x in o), o)
check("B3 no candidate: one FR2 line per 20 s (ticks 1 and 21)", len(said) == 2, lines)
o, ex, lines = run(base(), extra=dict(FIELD, lh1_line=["A1.2", "A1.5"]))
check("B4 line 1 member of the closed line (st lh1_line): FR2 does nothing", o[0] and o[0][0] == "halt"
      and not any(s.startswith("FR2") for s in lines), (o, lines))

# --- C. candidates and lane (direct)
us = base()
st = scene(1, us)
u = st["by_id"]["A1.5"]
ids = [e["id"] for _d, e, _b in FF.candidates(u, st)]
check("C1 candidates: E1.3 (bound), not E1.2 (front of the pikes), not E1.4 (free)", ids == ["E1.3"], ids)
st_b = scene(1, [dict(x, z=-50.0) if x["id"] == "A1.5" else x for x in us])
ids_b = [e["id"] for _d, e, _b in FF.candidates(st_b["by_id"]["A1.5"], st_b)]
check("C2 behind the pikes: E1.2 counts (no frontal attack)", "E1.2" in ids_b, ids_b)
check("C3 lane: the binder beside E1.3 does not block, a unit midway does",
      FF.lane_blocker(u, st["by_id"]["E1.3"], st) is None
      and FF.lane_blocker(u, st["by_id"]["E1.3"], scene(1, us + mid)) == "A1.6", None)
ff = us + [unit("E1.6", "inf", -80, 40, bearing=90.0)]   # a free enemy foot unit facing the lane from the side
st_ff = scene(1, ff)
ff_b = [dict(x, bearing=270.0) if x["id"] == "E1.6" else x for x in ff]   # the same unit facing away
st_fb = scene(1, ff_b)
check("C8 the lane passes the front of a free enemy foot unit: no candidate; past its back: E1.3",
      FF.candidates(st_ff["by_id"]["A1.5"], st_ff) == [] and FF.free_front(u, st["by_id"]["E1.3"], st_ff) == "E1.6"
      and [e["id"] for _d, e, _b in FF.candidates(st_fb["by_id"]["A1.5"], st_fb)] == ["E1.3"], None)
far = [dict(x, x=x["x"] - 200.0) if x["id"] in ("E1.3", "A1.4") else x for x in us]
st_f = scene(1, far)
check("C4 a bound enemy beyond FR2_MAX_M is no candidate", FF.candidates(st_f["by_id"]["A1.5"], st_f) == [], far)
hi = [dict(x, alt=30.0) if x["id"] == "E1.3" else dict(x, alt=0.0) for x in us]
st_h = scene(1, hi)
check("C5 another level (alt 30 m against 0): no candidate", FF.candidates(st_h["by_id"]["A1.5"], st_h) == [], None)
rt = [dict(x, routing=True) if x["id"] == "E1.3" else x for x in us]
st_r = scene(1, rt)
check("C6 a routing enemy is no candidate", FF.candidates(st_r["by_id"]["A1.5"], st_r) == [], None)
check("C7 binder: a group mate binds only within FL1_MATE_M", FF.binder(st, st["by_id"]["E1.3"], u) == "A1.4"
      and FF.binder(st, st["by_id"]["E1.3"], u, mates={"A1.4"}) is None, None)

# --- D. latch, mode, errors
us2 = base()
m = {"group": att("A1.5", "E1.2")}
ex = X.Executor()
st = scene(1, us2)
o1 = FF.blocked(ex, st["by_id"]["A1.5"], m, st["by_id"]["E1.2"], st)
us3 = us2 + [unit("E1.9", "inf", -30, 50), unit("A1.9", "inf", -30, 25)]   # a bound E1.9 nearer than E1.3
st3 = scene(2, us3)
o2 = FF.blocked(ex, st3["by_id"]["A1.5"], m, st3["by_id"]["E1.2"], st3)
check("D1 latch: E1.3 kept while still a candidate though E1.9 is nearer", o1[:2] == ("attack", "E1.3")
      and o2[:2] == ("attack", "E1.3"), (o1, o2))
us4 = base(mover=("A1.7", "inf", -30, 60))
st4 = scene(1, us4)
o4 = FF.blocked(X.Executor(), st4["by_id"]["A1.7"], {"group": att("A1.7", "E1.2")}, st4["by_id"]["E1.2"], st4)
check("D2 foot mover: attack with the executor's mode (None for foot)", o4 == ("attack", "E1.3", None), o4)
check("D3 a broken call never raises: None", FF.blocked(X.Executor(), {"id": "A1.5"}, None, None, {}) is None)

# --- E. one way still open: FR1 walks round, FR2 stays out
us5 = [x for x in base() if x["id"] != "E1.4"]
o, ex, lines = run(us5)
check("E1 one way open: FR1 goes round (move), no FR2 attack", o[0] and o[0][0] == "move"
      and not any(s.startswith("FR2") for s in lines), (o, lines))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
