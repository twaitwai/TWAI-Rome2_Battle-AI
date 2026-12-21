"""test_twai_gw2.py - GW2 (owner 22.11., karte general.9): the general leaves the field only when there is no prospect
to save him (twai_genstay.py C). In a field battle not lost the
Z13z7 "alone" withdraw happens only when (a) no own foot is reachable in time, (b) no spear rescue and no meeting with
own cavalry, (c) no own unit reaches the chaser first and (d) GE2's counter-charge forecast is hopeless; then the line
"GW2 WARNING". GW2 runs where GE2 does not decide (hook last_resort in twai_genfight.decides). Also: lost battle,
Claude's withdraw, siege and the switch off unchanged, no raise.
Synthetic scenes, types from twai_units.json, full Tactician.step plus executor. Start: python test_twai_gw2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_withdrawaway as _WAFX
_WAFX.WAF1_ON = False   # WAF1 off here (this file checks the first withdraw line, WAF1 puts a run move before it; test_twai_waf1.py checks WAF1)
import os

import twai_exec as X
import twai_genclaude as GC
import twai_genstay as GW
import twai_tactics as T
import twai_retreat as _RT_PIN   # noqa: E402
_RT_PIN.CLAUDE_WD_BAL, _RT_PIN.CLAUDE_WD_LOSS = 100.0, 0.0   # owner 08.12.: Claude's withdraw plausibility check pinned open here

GC.GW3_ON = False   # GW3 (Claude's withdraw only as the last resort) has its own test; here the old withdraw is pinned

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
CHECKS = [0]
SWITCH, ALONE, FOOT = GW.GW2_ON, GW.GW1_ALONE, GW._foot_way   # restored at the end


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def kind(bt="land_normal"):
    return T.battle_kind(kv={"pb.battle_type": bt, "pb.seige_battle": "false", "pb.naval_battle": "false",
                             "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})


FIELD = kind()
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Gal_Axewarriors", "inf"), "A1.5": ("Rom_Equites", "cav"), "A1.6": ("Gre_Light_Cav", "cav"),
         "A1.7": ("Rom_Hastati", "inf"), "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav"),
         "E1.7": ("Rom_Equites", "cav"), "E1.9": ("Gal_Medium_Cav", "cav")}
CAPS = {"withdraw", "rout", "shot", "fire", "skirmish", "guard"}
LINE = {"A1.3": (-30, 0), "A1.4": (30, 0), "E1.3": (0, 22)}   # the line fights at z = 0..22, far from the general


def unit(uid, x, z, men=120):
    typ, kd = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kd, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, *v, **({"men": men[k]} if men and k in men else {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": set(CAPS)}


def tac(level="even", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
               "A1.7": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = set(CAPS), True
    t.battle = FIELD
    t.verdict.level, t.verdict.lost = level, level == "lost"
    t.verdict.update = lambda *a, **kw: None   # the scene keeps its verdict level
    return t


def run(t, pos, men=None, ticks=2, t0=100):
    """Full step plus executor: (A1.1 tasks, executor lines for A1.1)."""
    ex = X.Executor()
    tasks, lines = [], []
    for k in range(ticks):
        st = scene(t0 + k, pos, men)
        plan, _ab = t.step(st)
        if plan:
            ex.set_plan(plan, st)
        lines += [x for x in ex.order_lines(st, ex.step(st)) if x.startswith("o=A1.1,")]
        g = next((g for g in t.last_groups if "A1.1" in g["units"]), None) or {}
        tasks.append(g.get("task"))
    return tasks, lines


def case(pos, men=None, level="even", ticks=2):
    L = []
    t = tac(level, L)
    tasks, lines = run(t, pos, men, ticks)
    out = "A1.1" in t.withdrawn or "withdraw" in tasks or any(",withdraw" in x for x in lines)
    return t, out, [x for x in L if x.startswith("GW2")], tasks, lines


GW.GW2_ON, GW.GW1_ALONE = True, False
check("defaults: GW2_ON on, GW1_ALONE off, hopeless under GN1_END_R 0.7 (GE2's 'no advantage any more')",
      SWITCH is True and ALONE is False and abs(GW.hopeless_r() - 0.7) < 1e-9, (SWITCH, ALONE, GW.hopeless_r()))

# ---------------------------------------------------------------- (a) own foot reachable
print("--- (a) alone, a faster rider 140 m behind him, own foot 300 m ahead reachable in time")
POS_A = dict(LINE, **{"A1.1": (0, -300), "E1.6": (0, -440)})
t, out, gl, tasks, lines = case(POS_A)
check("foot reachable: no withdraw, no withdraw line (%s)" % tasks, not out, (tasks, lines))
check("... log 'GW2: ... no withdraw, a way to save him: own foot A1.3 in time'",
      any("a way to save him: own foot A1.3 in time" in x for x in gl), gl)

# ---------------------------------------------------------------- (b) spears, own cavalry
print("--- (b) spears (foot check stubbed, as test_twai_ge5) and a meeting with own cavalry")
GW._foot_way = lambda *a, **kw: None   # (a) off: the spear pick of GE3 / GE5 decides
POS_S = dict(LINE, **{"A1.1": (0, -300), "E1.6": (0, -440), "A1.7": (0, -40)})
t, out, gl, tasks, lines = case(POS_S)
GW._foot_way = FOOT
check("free spears A1.7 260 m ahead: no withdraw (%s)" % tasks, not out, (tasks, lines))
check("... log 'a way to save him: spears A1.7 in time'", any("a way to save him: spears A1.7 in time" in x for x in gl),
      gl)
# the chaser stands between him and the line (GE1 skips that foot), own cavalry 300 m behind him
POS_C = dict(LINE, **{"A1.1": (0, -500), "E1.6": (0, -360), "A1.5": (0, -800)})
t, out, gl, tasks, lines = case(POS_C)
check("chaser between him and the line, own cavalry A1.5 300 m behind him: no withdraw (%s)" % tasks, not out,
      (tasks, lines))
check("... log 'a way to save him: cavalry A1.5 meets him at (0, -650)'",
      any("a way to save him: cavalry A1.5 meets him at (0, -650)" in x for x in gl), gl)

# ---------------------------------------------------------------- (c) a helper reaches the chaser first
print("--- (c) an own rider 255 m from him and 115 m from the chaser")
POS_H = dict(LINE, **{"A1.1": (0, -500), "E1.7": (0, -360), "A1.6": (0, -245)})
t, out, gl, tasks, lines = case(POS_H)
check("helper A1.6 reaches E1.7 before E1.7 reaches him: no withdraw (%s)" % tasks, not out, (tasks, lines))
check("... log 'a way to save him: A1.6 reaches E1.7 first'",
      any("a way to save him: A1.6 reaches E1.7 first" in x for x in gl), gl)

# ---------------------------------------------------------------- (d) counter-charge not hopeless / truly nothing
print("--- (d) nothing but the counter-charge: a weak rider (not hopeless) and a strong one (hopeless)")
POS_D = dict(LINE, **{"A1.1": (0, -500), "E1.6": (0, -360)})
WEAK = {"A1.1": 120, "E1.6": 40}
t, out, gl, tasks, lines = case(POS_D, WEAK)
check("full general against a weak light rider: no withdraw (%s)" % tasks, not out, (tasks, lines))
check("... log 'a way to save him: counter-charge on E1.6 not hopeless (ratio'",
      any("counter-charge on E1.6 not hopeless (ratio" in x for x in gl), gl)
POS_N = dict(LINE, **{"A1.1": (0, -500), "E1.9": (0, -360)})
STRONG = {"A1.1": 20, "E1.9": 120}
t, out, gl, tasks, lines = case(POS_N, STRONG)
check("truly nothing (20 men against a medium rider, no foot, no cavalry, no helper): he withdraws (%s)" % lines,
      out and "o=A1.1,withdraw" in lines, (tasks, lines))
warn = [x for x in gl if x.startswith("GW2 WARNING")]
check("... one 'GW2 WARNING: no way to save the general A1.1 from E1.9 (no foot in time, ...)' line",
      len(warn) == 1 and "no way to save the general A1.1 from E1.9 (no foot in time, no spears, no cavalry" in warn[0]
      and "counter-charge ratio" in warn[0] and "the AI failed to protect him" in warn[0], gl)

# ---------------------------------------------------------------- unchanged paths
print("--- lost battle, Claude's withdraw, siege, switch off")
t, out, gl, tasks, lines = case(POS_D, WEAK, level="lost")
check("battle lost: the same not hopeless scene withdraws him, no GW2 line (%s)" % tasks, out and not gl,
      (tasks, gl))
L = []
t = tac("even", L)
t.set_directives([{"unit": "A1.1", "action": "withdraw"}], scene(99, POS_A))
tasks, lines = run(t, POS_A)
check("Claude's withdraw directive in an even battle with foot in reach: he still withdraws (%s)" % lines,
      "A1.1" in t.withdrawn and "o=A1.1,withdraw" in lines, (t.withdrawn, lines))
res = {}
for on in (True, False):
    GW.GW2_ON = on
    t = tac("even")
    t.siege_def = lambda: True
    st = scene(100, POS_D, WEAK)
    g = st["by_id"]["A1.1"]
    grp = t.general_withdraw(st, g, t.foes(st), t.own(st))
    res[on] = (grp and grp.get("task"), sorted(t.withdrawn), GW.gw2_applies(t, g))
GW.GW2_ON = True
check("siege defence: Z13z7 identical with GW2 on and off (the old withdraw, GW2 does not apply) (%s)" % res,
      res[True] == res[False] and res[True][0] == "withdraw" and res[True][2] is False, res)
GW.GW2_ON = False
t, out, gl, tasks, lines = case(POS_D, WEAK)
check("GW2_ON off: the not hopeless scene withdraws him as before, no GW2 line (%s)" % lines,
      out and "o=A1.1,withdraw" in lines and not gl, (tasks, lines, gl))
GW.GW1_ALONE = True
t, out, gl, tasks, lines = case(POS_N, STRONG)
check("GW2_ON off, GW1_ALONE on: the old GW1 rule, he stays even with no way (%s)" % tasks, not out and not gl,
      (tasks, gl))
GW.GW2_ON, GW.GW1_ALONE = True, False
t = tac("even")
st = scene(100, POS_N, STRONG)
check("other rules pass through: last_resort for 'endgame cautious' is False with GW2 on",
      GW.last_resort(t, st, st["by_id"]["A1.1"], t.foes(st), "endgame cautious") is False)
check("ways(): (d) gives the chaser and the reason text, (a) the foot way",
      GW.ways(t, st, st["by_id"]["A1.1"], t.foes(st))[1] is None
      and GW.ways(t, scene(100, POS_A), scene(100, POS_A)["by_id"]["A1.1"],
                  t.foes(scene(100, POS_A)))[1]["text"].startswith("own foot A1.3"))

# ---------------------------------------------------------------- the way is taken (coordinator review 22.11.)
print("--- orders: the ride to far foot, the helper, the claims")
import math  # noqa: E402
import twai_arbclaim as ACL  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
L = []
t = tac("even", L)
pos = dict(POS_A)
first, out, ex = None, False, X.Executor()
for k in range(70):
    st = scene(100 + k, pos)
    plan, _ab = t.step(st)
    g = next((x for x in t.last_groups if "A1.1" in x["units"]), None) or {}
    first = first or g.get("name")
    out = out or g.get("task") == "withdraw" or "A1.1" in t.withdrawn
    if g.get("task") == "move" and g.get("to"):
        gx, gz = pos["A1.1"]
        dx, dz = g["to"][0] - gx, g["to"][1] - gz
        n = math.hypot(dx, dz)
        s_ = min(n, 6.5)          # speed_run of Rom_General per tick
        pos["A1.1"] = (gx + dx / n * s_, gz + dz / n * s_) if n > 1e-6 else (gx, gz)
    if any("arrived behind A1.3" in x for x in L):
        break
check("far foot: 'General GW2 to A1.3' at a run, he rides there and arrives behind A1.3, never withdrawn (%s, %d s)"
      % (first, k), first == "General GW2 to A1.3" and not out and any("GW2: general A1.1 saved by own foot A1.3" in x
                                                                      for x in L)
      and any("GW2: rescue of general A1.1 by A1.3 over (arrived behind A1.3)" in x for x in L),
      (first, out, [x for x in L if x.startswith("GW2")][-3:]))
L = []
t = tac("even", L)
for k in range(3):
    t.step(scene(100 + k, POS_H))
hg = next((x for x in t.last_groups if x["name"] == "Guard general GW2 A1.6"), None)
gg = next((x for x in t.last_groups if "A1.1" in x["units"]), None) or {}
check("helper: 'Guard general GW2 A1.6' attacks E1.7, the general holds (%s, %s)" % (hg and hg.get("task"),
                                                                                   gg.get("name")),
      hg is not None and hg["task"] == "attack" and hg["target"] == "E1.7" and gg.get("name") == "General GW2 holds"
      and any("GW2: A1.6 attacks E1.7, the rider at the general A1.1" in x for x in L), (hg, gg, L[-3:]))
cl = (ACL.claim_of(t, "A1.6", 102) or {}, ACL.claim_of(t, "A1.1", 102) or {})
check("claims: helper and general emergency, 'General GW2' owner GW2 emergency, 'Guard general GW2' emergency (%s)"
      % [c.get("cls") for c in cl], cl[0].get("cls") == "emergency" and cl[1].get("cls") == "emergency"
      and ARB.owner_of("General GW2 to A1.3") == ("GW2", "emergency")
      and ARB.owner_of("Guard general GW2 A1.6")[1] == "emergency", (cl, ARB.owner_of("General GW2 holds")))

# ---------------------------------------------------------------- H5 strike untouched
print("--- H5: the general's strike on a skirmisher (scene of test_twai_gstrike.py) with GW2 on and off")
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_gstrike.py"), encoding="utf-8").read()
_gs = {"__file__": os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_gstrike.py"), "__name__": "gs"}
exec(compile(_src[:_src.index('print("--- 1.')], "test_twai_gstrike.py", "exec"), _gs)   # its scene helpers only
hs = {}
for on in (True, False):
    GW.GW2_ON = on
    hs[on] = _gs["run"]()
GW.GW2_ON = True
check("H5 strike (commit on): the 70 ticks are identical with GW2 on and off, no GW2 line, no GW2 job (%s)"
      % (hs[True][0][:1],), hs[True][0] == hs[False][0] and not any("GW2" in x for x in hs[True][1])
      and any(r[1] == "General strike" for r in hs[True][0]), [x for x in hs[True][1] if "GW2" in x])

# ---------------------------------------------------------------- never raises
print("--- errors")
bad = {"id": "A1.1", "x": 0.0, "z": 0.0, "type": "nope"}
check("keeps_alone and last_resort on a broken tactician: False, no exception",
      GW.keeps_alone(object(), {}, bad, "alone") is False and GW.last_resort(object(), {}, bad, [], "alone") is False)
t = tac("even")
st = scene(100, POS_N, STRONG)
st["by_id"]["E1.9"]["type"] = "no_such_unit"   # unknown unit data: no speed
try:
    r = GW.last_resort(t, st, st["by_id"]["A1.1"], t.foes(st), "alone")
    ok = r in (True, False)
except Exception as ex:  # noqa
    ok, r = False, ex
check("an unknown enemy type: last_resort answers, no exception (%s)" % r, ok, r)

GW.GW2_ON, GW.GW1_ALONE, GW._foot_way = SWITCH, ALONE, FOOT
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
if fails:
    print("RESULT gw2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gw2: OK (0 errors)")
