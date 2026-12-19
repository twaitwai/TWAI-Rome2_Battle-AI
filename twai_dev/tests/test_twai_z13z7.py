# -*- coding: utf-8 -*-
"""Z13z7 (session 20261109_100501 = G13w6 at level easy: TWAI defends Brundisium, TWAI attacks Brundisium, two field
battles; the owner's notes of 09.11. 11:49).
1. The game's street layout (hint types 21/22/30 nodes, 23 streets with kerbs, 27 connection edges) in CityModel:
   narrow passages on the way from each gate to the square (Brundisium, Tigranocerta).
2. Siege defence, wall archers (owner rule: "they do not come down when the enemy comes up but get the attack order at
   once, melee on the wall"): an enemy on the wall 10-25 m away brings them down (contact only at 10 m); a unit sent
   down gets no attack order until it has been below for SIEGE_DOWN_CONFIRM_S ticks (the stairs flicker).
3. Siege defence, phalanx (owner rule: "it stands around uselessly: onto the wall or into the street chokepoints"): an
   idle pike unit of the reserve holds the narrowest street between the attack and the square.
4. Siege defence, ships (owner rule: "they do not land on the town's beach"; a move onto the beach is enough): each ship
   sails once to the beach landing line (19) nearest to the entry (30), again if it does not move, at most 3 times.
5. Siege attack (owner rule: the ram stood still; TWAI assigned the engines again; units that were up climbed down again;
   they do not walk along the wall to other doors): the ram crew is never commanded (keep, hands_off, the commander drops
   every line for it), TWAI takes it only after ATT_RAM_HANDS_OFF_S without progress; a crew that holds its engine gets
   the dock order directly (no occupy); a unit on the wall walks along the walkway by occupy_zone and goes down at a wall
   door, never by a ground order; from the wall it attacks only enemies on the wall; a climbing follower does not give up.
6. Field (owner rule: light and free units stand around; a skirmisher ran away; the general alone was caught): idle
   cavalry charges a rear, idle missiles shoot a flank, the missiles' flank place is never shifted back, the general
   stands behind the spears while enemy cavalry is near, two free units guard him in melee, alone with a faster enemy
   he withdraws (bridge cap withdraw), a hopeless battle withdraws the units out of melee (last stand for the others),
   the general strikes no routing unit with a fighting enemy beside it.
7. Claude in objective mode (owner rule: fewer calls, long-term objectives): only fundamental reasons ask, directives
   last as objectives; system prompt; the commander filters hands-off units and writes twai_trace_log.txt.
8. Bridge mock lua_test_z13z7.lua: o=ID,withdraw = uc:withdraw(true) under the crash guard (texlua 5.3, lupa Lua 5.1).
Parts 1-5 need the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z7.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_JOB_ON = False   # scene reason (CMD4 fix, pinned 15.12.): check 'log: Free flank ... idle cavalry ... charges into the rear' expects the tactician's own idle flank rule to start the rear job after IDLE_FLANK_S; the book gives the free hammer rider its rear job on the bound foot at once and sets tac.assign, so the tactician's idle timer and its log line never fire (the general-guard check of the same file passes with the book on: no rear job while free enemy riders stand within 300 m of the general)
__import__("twai_spearblock").SPR1_ON = False   # SPR1 pin 19.12.: measures the Z13z7 passage holder alone; spear blockers hold since SPR1 (test_twai_spr1)
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_exec as X     # noqa: E402
import twai_genpos as GP   # noqa: E402
import twai_tactics as T  # noqa: E402
T.HOPELESS_STICKY = False   # Z13z8 defaults off (old rules checked here)
T.SIEGE_SHIP_ANGLE = False  # Z13z10 default off: the ship lines here are the point-only ones (test_twai_z13z10.py checks the new)
T.SIEGE_DOWN_LOCK = False   # Z13z10 default off (the old down rule is checked here)
T.GENERAL_SKIRM_STRIKE = False  # Z13z11 default off (the strike checks here are the routing-only rule)
T.SIEGE_SHIPS_LAND = True   # Z13z11 default off (the ships stay with the game AI); the landing code is still checked here
T.SIEGE_SHIP_HANDOVER = False  # Z13z11b default on (test_twai_z13z11.py checks the hand-over)
T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS:
    print("SKIP  (no twai_units.json)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
WALL, GROUND = 17.1, 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0, bearing=0.0, routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": bearing,
            "general": uid == "A1.1"}


def mkst(units, tick, vehicles=None, buildings=None, caps=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": vehicles or {}, "caps": set(CAPS if caps is None else caps)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp_of(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


# ---------------------------------------------------------------- 6. field (no maps needed)
print("--- 6. field: idle cavalry and missiles into a flank, the general near the spears, withdraw, hopeless")


def field_tac(roles, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.hammer_go = {"hammer_left": True}
    return t


def fu(uid, typ, x, z, kind="inf", **kw):
    return un(uid, typ, x, z, kind=kind, **kw)


# 6a idle hammer cavalry: after IDLE_FLANK_S it charges into the rear of an enemy in melee
LF = []
tf = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"}, LF)
tf.assign = {"A1.2": ("E1.2", 0), "A1.3": ("E1.3", 0)}
hist = []
for k in range(40):
    us = [fu("A1.1", "Rom_General", 0, -90, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0), fu("A1.3", "Rom_Hastati", 20, 0),
          fu("A1.5", "Rom_Equites", -200, -40, "cav", men=100),
          fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0), fu("E1.3", "Gal_Axemen", 20, 18, bearing=180.0)]
    tf.idle_since["A1.5"] = 0     # it has stood idle since the start (the G13w6 field 1 picture: A1.7 4 minutes)
    tf.step(mkst(us, 400 + k, caps=CAPS), {})
    hist.append(grp_of(tf.last_groups, "A1.5"))
fl = [g for g in hist if g and g["name"].startswith("Flank")]
check("idle hammer cavalry charges an enemy in melee from the rear (%s)" % (fl[-1] if fl else hist[-1]),
      fl and fl[-1].get("attack_from") == "rear" and fl[-1].get("target") in ("E1.2", "E1.3"), hist[-1])
check("log: Free flank ... idle cavalry ... charges into the rear", any("idle cavalry" in s and "rear" in s for s in LF), LF[-3:])
# with free enemy cavalry near the own general it stays (it guards him)
tf2 = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"})
tf2.assign = {"A1.2": ("E1.2", 0), "A1.3": ("E1.3", 0)}
for k in range(30):
    us = [fu("A1.1", "Rom_General", 0, -90, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0), fu("A1.3", "Rom_Hastati", 20, 0),
          fu("A1.5", "Rom_Equites", -200, -40, "cav", men=100), fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0),
          fu("E1.3", "Gal_Axemen", 20, 18, bearing=180.0), fu("E1.9", "Gal_Medium_Cav", 150, -250, "cav", men=100)]
    tf2.idle_since["A1.5"] = 0
    tf2.step(mkst(us, 500 + k, caps=CAPS), {})
g2 = grp_of(tf2.last_groups, "A1.5")
check("... not while free enemy cavalry is within %d m of the own general (%s)" % (T.FREE_CAV_GEN_M, g2 and g2["name"]),
      not (g2 and g2["name"].startswith("Flank")), g2)

# 6b idle missiles with ammunition shoot one from its flank; the flank place is a free point (no shift back)
LM = []
tm = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.8": "missile"}, LM)
tm.assign = {"A1.2": ("E1.2", 0), "A1.3": ("E1.3", 0)}
g0 = None
for k in range(3):
    us = [fu("A1.1", "Rom_General", 0, -90, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0), fu("A1.3", "Rom_Hastati", 20, 0),
          fu("A1.8", "Rom_Velites", -400, -60, "ranged", ammo=20, rng=80),
          fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0), fu("E1.3", "Gal_Axemen", 20, 18, bearing=180.0)]
    tm.step(mkst(us, 600 + k, caps=CAPS), {})
    g0 = grp_of(tm.last_groups, "A1.8")
check("missiles far out: the flank place is a free point (shape free, never shifted by the executor) (%s)" % (
    str(g0 and (g0["name"], g0.get("shape")))), g0 is not None and (g0.get("shape") == "free" or g0["task"] == "attack"), g0)
for k in range(30):
    us = [fu("A1.1", "Rom_General", 0, -90, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0), fu("A1.3", "Rom_Hastati", 20, 0),
          fu("A1.8", "Rom_Velites", -400, -60, "ranged", ammo=20, rng=80),
          fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0), fu("E1.3", "Gal_Axemen", 20, 18, bearing=180.0)]
    tm.idle_since["A1.8"] = 0
    tm.step(mkst(us, 700 + k, caps=CAPS), {})
g1 = grp_of(tm.last_groups, "A1.8")
check("idle missiles with ammunition shoot an enemy in melee from its flank (%s)" % str(g1 and (g1["name"], g1.get("attack_from"))),
      g1 is not None and g1["task"] == "attack" and (g1.get("attack_from") == "flank" or g1["name"].startswith("Missiles")), g1)
check("evade leash: skirmishers lure at most %d m from the army (was 300)" % X.EVADE_BAIT_MAX, X.EVADE_BAIT_MAX <= 200)


# 6c general: behind the spears while free enemy cavalry is near
def gen_tac(logs=None):
    t = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"}, logs)
    t.assign = {"A1.2": ("E1.2", 0), "A1.3": ("E1.3", 0)}
    return t


tg = gen_tac()
if True:
    for k in range(6):
        us = [fu("A1.1", "Rom_General", 0, -80, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0),
              fu("A1.3", "Rom_Hastati", 20, 0), fu("A1.4", "Rom_Triarii", 120, -60),
              fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0), fu("E1.3", "Gal_Axemen", 20, 18, bearing=180.0),
              fu("E1.9", "Gal_Medium_Cav", 380, -60, "cav", men=100, bearing=270.0)]
        tg.step(mkst(us, 800 + k, caps=CAPS), {})
gg = grp_of(tg.last_groups, "A1.1")
spot = tuple(gg["to"]) if gg and gg.get("to") else None
_l1 = [u for u in us if u["id"] in ("A1.2", "A1.3")]
_fw = tg.axes()[0]
_c = (sum(u["x"] for u in _l1) / len(_l1), sum(u["z"] for u in _l1) / len(_l1))
_tp = (_c[0] - _fw[0] * T.GENERAL_BACK, _c[1] - _fw[1] * T.GENERAL_BACK)
check("free enemy cavalry 380 m away: GE4 puts the general behind the centre of line 1 (%s, %s)" % (
    spot, tg.notes.get("A1.1")), "behind the centre of the line (GE4)" in str(tg.notes.get("A1.1")), tg.notes.get("A1.1"))
check("... his target is the centroid of line 1 minus fwd * GENERAL_BACK (within 15 m)",
      spot is not None and T.dist(spot, _tp) < 15, (spot, _tp))
check("GENERAL_SHADOW is off by default (owner 21.11.)", T.GENERAL_SHADOW is False)
tg0 = gen_tac()
for k in range(6):
    tg0.step(mkst(us, 800 + k, caps=CAPS), {})
check("GENERAL_SHADOW off: behind the middle of the line as before (%s)" % tg0.notes.get("A1.1"),
      "between him" not in (tg0.notes.get("A1.1") or ""))
# 6d guards: the general in melee, free units attack the enemy at him
LGd = []
tgb = gen_tac(LGd)
# PHX1 (owner 21.11.) puts the triarii (DeI role pike_inf, "spear phalanx") into the block in line 1, so this old
# reserve guard scene runs with PHX1 off (owner 22.11.: they count as hoplites and join the block; this scene keeps testing the old rule)
import twai_pikewall as _PKW  # noqa: E402
_phx, _PKW.PHX1_ON = _PKW.PHX1_ON, False
for k in range(4):
    us = [fu("A1.1", "Rom_General", 0, -80, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0), fu("A1.3", "Rom_Hastati", 20, 0),
          fu("A1.4", "Rom_Triarii", 60, -120), fu("A1.6", "Rom_Equites", -60, -140, "cav", men=100),
          fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0), fu("E1.3", "Gal_Axemen", 20, 18, bearing=180.0),
          fu("E1.9", "Gal_Medium_Cav", 8, -88, "cav", men=100)]
    tgb.roles["A1.6"] = "line2"
    tgb.step(mkst(us, 900 + k, caps=CAPS), {})
_PKW.PHX1_ON = _phx
guards = [g for g in tgb.last_groups if g["name"].startswith("Guard general")]
check("the general in melee with E1.9: up to %d free units attack it (%s)" % (T.GENERAL_BOX_N, [(g["units"][0], g["target"]) for g in guards]),
      len(guards) == T.GENERAL_BOX_N and all(g["target"] == "E1.9" for g in guards), tgb.last_groups[-3:])
check("... spears first (the triarii A1.4 is a guard)", any(g["units"] == ["A1.4"] for g in guards), guards)
# 6e alone with a faster enemy: withdraw (only with the bridge cap)
# owner 22.11. general.9 replaces G13w6: withdraw only as the last resort (GW2, twai_genstay). The general has 20 men
# (was 60: GE2's counter-charge forecast 0.6 was near the 0.7 hopeless line), no foot in time, no spears, no cavalry,
# no helper: the last resort, with the GW2 WARNING line.
LW = []
tw = gen_tac(LW)
alone = [fu("A1.1", "Rom_General", -300, -400, "cav", men=20), fu("A1.2", "Rom_Hastati", 200, 100), fu("E1.9", "Gal_Medium_Cav", -320, -300, "cav", men=100),
         fu("E1.2", "Gal_Axemen", 200, 118, bearing=180.0)]
tw.step(mkst(alone, 1000, caps=CAPS), {})
gw = grp_of(tw.last_groups, "A1.1")
check("alone (no own unit within %d m), faster cavalry 100 m away, no way to save him: the general withdraws (%s)" % (
    T.GENERAL_ALONE_M, gw and gw["task"]), gw is not None and gw["task"] == "withdraw", gw)
import twai_genstay as _GW  # noqa: E402
check("... GW2 (general.9): one 'GW2 WARNING: no way to save the general A1.1' line (GW2_ON %s)" % _GW.GW2_ON,
      not _GW.GW2_ON or sum(s.startswith("GW2 WARNING: no way to save the general A1.1") for s in LW) == 1, LW[-3:])
LW3 = []
tw3 = gen_tac(LW3)
tw3.step(mkst([dict(u, men=150) if u["id"] == "A1.1" else u for u in alone], 1000, caps=CAPS), {})
gw3 = grp_of(tw3.last_groups, "A1.1")
check("... the same scene with a full general (counter-charge not hopeless): GW2 keeps him, no withdraw (%s)" % (
    gw3 and gw3["task"]), not _GW.GW2_ON or ((gw3 is None or gw3["task"] != "withdraw") and "A1.1" not in tw3.withdrawn
                                             and any(s.startswith("GW2: general A1.1 is alone") for s in LW3)), LW3[-3:])
ex = X.Executor()
s0 = mkst(alone, 1000)
ex.set_plan({"groups": tw.last_groups}, s0)
lw = [l for l in ex.order_lines(s0, ex.step(s0)) if l.startswith("o=A1.1,")]
check("bridge line: o=A1.1,withdraw (%s)" % lw, lw == ["o=A1.1,withdraw"], lw)
s1 = mkst(alone, 1001)
lw2 = [l for l in ex.order_lines(s1, ex.step(s1)) if l.startswith("o=A1.1,")]
check("... sent once, not every tick (%s)" % lw2, lw2 == [], lw2)
tw2 = gen_tac()
tw2.step(mkst(alone, 1000, caps=CAPS - {"withdraw"}), {})
gw2 = grp_of(tw2.last_groups, "A1.1")
check("without the bridge cap withdraw: no withdraw order (%s)" % (gw2 and gw2["task"]), gw2 is None or gw2["task"] != "withdraw", gw2)
# 6f hopeless: units out of melee withdraw, units in melee fight on
LH = []
_VD, T.VERDICT_ON = T.VERDICT_ON, False   # H6: the battle state decides now; this scene checks the old men rule
import twai_giveup as _GU  # noqa: E402
_GV, _GU.GIVEUP_ON = _GU.GIVEUP_ON, False   # GU1: the give-up profile gates it now (old rule here)
th = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2"}, LH)
hope = [fu("A1.1", "Rom_General", 0, -150, "cav", men=40), fu("A1.5", "Rom_Hastati", -40, -20, men=60),
        fu("A1.4", "Rom_Hastati", 300, -300, men=50)]
hope += [fu("E1.%d" % i, "Gal_Axemen", -60 + 20 * i, 0, men=160, bearing=180.0) for i in range(2, 8)]
th.step(mkst(hope, 1100, caps=CAPS), {})
T.VERDICT_ON = _VD
_GU.GIVEUP_ON = _GV
gh = {u: grp_of(th.last_groups, u) for u in ("A1.1", "A1.4", "A1.5")}
check("hopeless (A1.2, A1.3 of the first line gone, 150 men against 960): log and Claude asked",
      getattr(th, "hopeless", False) and any("Battle hopeless" in s for s in LH) and any("Battle hopeless" in r for r in th.ask_reasons), LH[-2:])
check("A1.5 in melee makes a last stand, A1.4 and the general withdraw (%s)" % {k: v and v["task"] for k, v in gh.items()},
      gh["A1.5"] and gh["A1.5"]["task"] == "attack" and gh["A1.4"] and gh["A1.4"]["task"] == "withdraw"
      and gh["A1.1"] and gh["A1.1"]["task"] == "withdraw", gh)
# 6g the general strikes no routing unit with a fighting enemy beside it
tsk = gen_tac()
for k in range(5):
    us = [fu("A1.1", "Rom_General", 0, -60, "cav", men=100), fu("A1.2", "Rom_Hastati", -20, 0), fu("A1.3", "Rom_Hastati", 20, 0),
          fu("E1.2", "Gal_Axemen", -20, 18, bearing=180.0), fu("E1.3", "Gal_Axemen", 0, 25, men=30, routing=True)]
    tsk.step(mkst(us, 1200 + k, caps=CAPS), {})
check("routing E1.3 with the fighting E1.2 %d m beside it: no strike (%s)" % (
    round(math.hypot(20, 7)), tsk.notes.get("A1.1")), "strike" not in (tsk.notes.get("A1.1") or ""), tsk.notes.get("A1.1"))

# ---------------------------------------------------------------- 7. Claude objectives, commander filter, trace
print("--- 7. Claude in objective mode; commander: hands-off filter and trace log")
tq = field_tac({"A1.1": "general", "A1.2": "line1"})
s7 = mkst([fu("A1.1", "Rom_General", 0, -80, "cav"), fu("A1.2", "Rom_Hastati", 0, 0), fu("E1.2", "Gal_Axemen", 0, 300)], 10)
w, why = tq.want_claude(10, s7)
check("battle start asks", w and why == ["Battle start"], why)
tq.asked(10, s7)
tq.ask("Routing: E1.4")
tq.ask("idle: A1.2 has stood for 20 s, nearest enemy E1.2 300 m")
w2, why2 = tq.want_claude(60, s7)
check("objective mode: a routing unit or an idle one does not ask Claude (%s)" % why2, not w2, why2)
tq.ask("two units of the first line routed or destroyed")
w3, why3 = tq.want_claude(70, s7)
check("... the line breaking does, with the other reasons as context (%s)" % why3,
      w3 and why3[0].startswith("two units") and "Routing: E1.4" in why3, why3)
tq.asked(70, s7)
w4, why4 = tq.want_claude(70 + T.OBJ_REVIEW_S, s7)
check("review only after %d s (%s)" % (T.OBJ_REVIEW_S, why4), w4 and "Review" in why4[0], why4)
check("no review after 100 s", not tq.want_claude(170, s7)[0])
_SPO, T.STARTPLAN_ON = T.STARTPLAN_ON, False   # Package S sets 30 to 90 s now; this checks the Z13z7 objective rule
tq.set_directives([{"unit": "A1.2", "action": "move", "x": 50, "z": 40}], s7)
T.STARTPLAN_ON = _SPO
d = tq.directives.get("A1.2")
check("a directive is an objective of at least %d s (%s)" % (T.OBJ_MIN_S, d and d[1] - d[2]), d and d[1] - d[2] >= T.OBJ_MIN_S, d)
import twai_general2 as G2  # noqa: E402
sp = G2.build_system_prompt("hard", os.path.join(MOD_CODE, "rules.md"), os.path.join(MOD_CODE, "strategy.md"))
check("system prompt has the OBJECTIVE MODE paragraph", "OBJECTIVE MODE" in sp)
gdir = tempfile.mkdtemp(prefix="twai_z13z7_")
try:
    LC = []
    cm = G2.Commander(G2.NoBackend(), DB, gdir, LC.append, G2.NullDiag())
    cm.started = True
    cm.tac.hands_off.add("A1.2")
    out = []
    for k in range(6):
        s7b = mkst([fu("A1.1", "Rom_General", 0, -80, "cav"), fu("A1.2", "Rom_Hastati", 0, 0), fu("A1.3", "Rom_Hastati", 40, 0),
                    fu("E1.2", "Gal_Axemen", 0, 300)], 20 + k)
        out += cm.tick(s7b)
    check("commander: no line at all for the hands-off unit A1.2 (%d lines, %s)" % (len(out), [l for l in out if "A1.2," in l]),
          out and not any(l.startswith("o=A1.2,") for l in out), out[:4])
    tr = os.path.join(gdir, "twai_trace_log.txt")
    lines = open(tr, encoding="utf-8").read().splitlines() if os.path.exists(tr) else []
    check("twai_trace_log.txt: one line per own unit every %d ticks (%d lines: %s)" % (G2.TRACE_EVERY, len(lines), lines[:1]),
          len(lines) == 6 and all(" | task: " in l and " | doing: " in l for l in lines), lines[:2])
finally:
    shutil.rmtree(gdir, ignore_errors=True)

# ---------------------------------------------------------------- 8. bridge mock
print("--- 8. bridge mock lua_test_z13z7.lua (o=ID,withdraw under the crash guard)")
LEXP = {"ok": ["WD GAR_Militia:true", "cap=shot,zone,fire,skirmish,guard,planner,teleport,withdraw", "withdraw works",
               "Z13z7: withdraw"],
        "guard": ["off: withdraw (its first call killed the bridge last time", "WD \n"],
        "off": ["off: withdraw (twai_withdraw_off.txt)", "WD \n"]}


def lua_cases(runner, label):
    work = tempfile.mkdtemp(prefix="twai_z13z7_lua_")
    try:
        shutil.copytree(os.path.join(HERE, "testtools"), os.path.join(work, "testtools"))
        shutil.copy(os.path.join(MOD_CODE, "twai_battle4f.lua"), work)
        for case, want in LEXP.items():
            out = runner(work, case)
            miss = [w for w in want if w not in out]
            check("%s %s" % (label, case), not miss, (miss, out[-400:]))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def texlua(work, case):
    r = subprocess.run(["texlua", "testtools/lua_test_z13z7.lua", case], cwd=work, capture_output=True, text=True, timeout=60)
    return r.stdout + r.stderr


def lupa51(work, case):
    from lupa.lua51 import LuaRuntime
    old = os.getcwd()
    os.chdir(work)
    buf = []
    try:
        L = LuaRuntime()
        L.globals().print = lambda *a: buf.append(" ".join(str(x) for x in a))
        L.globals().CASE = case
        L.execute(open("testtools/lua_test_z13z7.lua", encoding="utf-8").read())
    except Exception as e:  # noqa
        buf.append("ERROR %r" % e)
    finally:
        os.chdir(old)
    return "\n".join(buf) + "\n"


if shutil.which("texlua"):
    lua_cases(texlua, "texlua (5.3)")
else:
    print("SKIP  texlua missing")
try:
    import lupa.lua51  # noqa
    lua_cases(lupa51, "lupa Lua 5.1")
except ImportError:
    print("SKIP  lupa missing")

if not os.path.isdir(KARTEN):
    print("SKIP  parts 1-5 (no twai_karten in %s)" % KARTEN)
    print("\nRESULT %s: %d errors" % ("OK" if not FAILS else "FAILED", len(FAILS)))
    sys.exit(1 if FAILS else 0)

# ---------------------------------------------------------------- 1. street layout
print("--- 1. the game's street layout: narrow passages on the way to the square")
import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
tig = S.CityModel(KARTEN, "settlement_persian_cities/persian_city_a", "small")
check("Brundisium: %d nodes, %d streets, %d connection edges, entry %s" % (len(city.nodes), len(city.streets), len(city.links),
                                                                       city.entries),
      len(city.nodes) >= 15 and len(city.streets) >= 20 and len(city.links) == 6 and city.entries == [41])
gate = {g["name"]: g for g in city.gates}
cw = city.chokes(gate["West gate"]["pos"], min_from_m=40.0)
check("West gate -> square: the narrowest passage is the street at (-41, 78), 30-38 m wide (%s)" % (
    str(cw[:1] and (tuple(round(v) for v in cw[0]["pt"]), round(cw[0]["width"] or 0)))),
      cw and math.hypot(cw[0]["pt"][0] + 41, cw[0]["pt"][1] - 78) < 8 and 30 <= (cw[0]["width"] or 0) <= 38, cw[:2])
cn = city.chokes(gate["North gate"]["pos"], min_from_m=40.0)
check("North gate -> square: the connection edge at (121, 91), 11 m (%s)" % (
    str(cn[:1] and (cn[0]["kind"], tuple(round(v) for v in cn[0]["pt"]), round(cn[0]["width"] or 0)))),
      cn and cn[0]["kind"] == "link" and math.hypot(cn[0]["pt"][0] - 121, cn[0]["pt"][1] - 91) < 5 and 9 <= cn[0]["width"] <= 13, cn[:2])
check("Tigranocerta: every gate has a passage on its way to the square (%s)" % {
    g["name"]: len(tig.chokes(g["pos"], min_from_m=40.0)) for g in tig.gates},
      all(tig.chokes(g["pos"], min_from_m=40.0) for g in tig.gates))
check("the city text for Claude names the narrow passages", "Narrow passages" in city.text(), city.text()[-300:])
check("beach landing lines (type 19) read", len(city.hint_lines.get(19, [])) == 7, len(city.hint_lines.get(19, [])))


# ---------------------------------------------------------------- 2. wall archers
print("--- 2. siege defence: wall archers come down at 10-25 m, no attack order before they are down")


def dtac(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    return t


wp = SG.walk_point(city, -158.0, 45.0)
ground = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), un("A1.4", "GAR_Gre_Armed_Citizens", 44, 33),
          un("A1.8", "GAR_Gre_Armed_Citizens", 26, 11)]
arch = un("A1.10", "GAR_Gre_Local_Archers", wp[0], wp[1], 132, 11.0, WALL, "ranged", 2000, 155)
far = [un("E1.5", "Rom_Hastati", -420, 160), un("E1.6", "Rom_Hastati", -440, 140)]


def wall_scene(close_down=True, d_enemy=18.0, ticks=3):
    T.SIEGE_WALL_CLOSE_DOWN = close_down
    LG = []
    t = dtac(LG)
    out = []
    for k in range(ticks):
        e = SG.walk_offset(city, wp, d_enemy) or (wp[0] + d_enemy, wp[1])
        foe = un("E1.3", "Rom_Principes", e[0], e[1], alt=WALL)
        st = mkst(ground + [arch, foe] + far, 50 + k)
        t.step(st, {})
        out.append((dict(t.siege_roles), grp_of(t.last_groups, "A1.10")))
    T.SIEGE_WALL_CLOSE_DOWN = True
    return t, LG, out


t2, L2, o2 = wall_scene()
check("enemy on the wall ~18 m away: the archers come down (role %s, %s)" % (o2[-1][0].get("A1.10"), o2[-1][1] and o2[-1][1]["task"]),
      o2[-1][0].get("A1.10", ("",))[0] == "inner_missile" and o2[-1][1] and o2[-1][1]["task"] == "move", o2[-1])
check("log: come down from the wall", any("A1.10 come down from the wall" in s for s in L2), [s for s in L2 if "A1.10" in s][:3])
t2o, L2o, o2o = wall_scene(close_down=False)
check("old rule (contact = 25 m) shows the G13w6 fault: stays on the wall (attack or keep in skirmish) (%s)" % (
    o2o[-1][1] and o2o[-1][1]["task"]),
      o2o[-1][1] and o2o[-1][1]["task"] in ("attack", "keep") and o2o[-1][0].get("A1.10", ("",))[0] == "wall", o2o[-1])
t2c, L2c, o2c = wall_scene(d_enemy=6.0)
check("enemy on the wall 6 m away (contact): no march order, it fights where it stands (%s)" % (o2c[-1][1] and o2c[-1][1]["task"]),
      o2c[-1][1] and o2c[-1][1]["task"] in ("attack", "keep") and o2c[-1][0].get("A1.10", ("",))[0] == "wall", o2c[-1])


def down_scene(confirm):
    T.SIEGE_DOWN_CONFIRM_S = confirm
    t = dtac()
    t.siege_roles["A1.10"] = ("inner_missile", None)
    t.siege_down["A1.10"] = ("test", 49)
    res = []
    # tick 1: the reference point flickers to the ground right at the wall; ticks 2-5: really down 40 m inside
    inside = SG.walk_point(city, -140.0, 70.0)
    nrm = SG.wall_normal_out(city, inside) or (-1.0, 0.0)
    below = (inside[0] - 40.0 * nrm[0], inside[1] - 40.0 * nrm[1])
    for k, (p, alt) in enumerate([((wp[0], wp[1]), GROUND), (below, GROUND), (below, GROUND), (below, GROUND), (below, GROUND)]):
        a = dict(arch, x=p[0], z=p[1], alt=alt)
        ow = SG.walk_offset(city, wp, 30.0)
        ladder = un("E1.3", "Rom_Principes", ow[0], ow[1], alt=WALL)   # a ladder man on the wall 30 m along the walkway
        t.step(mkst(ground + [a, ladder] + far, 60 + k), {})
        g = grp_of(t.last_groups, "A1.10")
        res.append(g and g["task"])
    T.SIEGE_DOWN_CONFIRM_S = 3
    return res


r_new = down_scene(3)
check("sent down, the height flickers to the ground at the wall: still only the move down (%s)" % r_new,
      r_new[0] == "move" and "attack" not in r_new[:3], r_new)
check("... after %d ticks below and off the wall line it may shoot (attack) (%s)" % (T.SIEGE_DOWN_CONFIRM_S, r_new),
      "attack" in r_new[3:], r_new)
r_old = down_scene(0)
check("without the confirmation (old): an attack order at the flicker tick (%s)" % r_old, r_old[0] == "attack", r_old)

# ---------------------------------------------------------------- 3. phalanx into the narrow street
print("--- 3. siege defence: an idle pike unit holds the narrowest street between the attack and the square")
LC3 = []
t3 = dtac(LC3)
pikes = [un("A1.2", "GAR_Gre_Citizen_Militia", 60, 30), un("A1.3", "GAR_Gre_Citizen_Militia", 80, 20),
         un("A1.5", "GAR_Gre_Armed_Citizens", 90, 40)]
foe3 = [un("E1.5", "Rom_Hastati", -170, 140), un("E1.6", "Rom_Hastati", -190, 120), un("E1.7", "Rom_Hastati", -180, 100)]
for k in range(4):
    t3.step(mkst(ground + pikes + foe3, 70 + k), {})
ch3 = {u: job for u, job in t3.choke.items()}
blk = [u for u, (r, g) in t3.siege_roles.items() if r == "block"]
check("one pike unit blocks the West gate (%s), the other holds a narrow street (%s)" % (blk, {u: tuple(round(v) for v in j["pt"]) for u, j in ch3.items()}),
      blk and ch3 and set(ch3) <= {"A1.2", "A1.3"} and not set(ch3) & set(blk), (blk, ch3))
cg = grp_of(t3.last_groups, next(iter(ch3))) if ch3 else None
check("... across the street at (-41, 78) with its width, facing the gate side (%s)" % str(cg and (cg["to"], cg.get("width"))),
      cg and math.hypot(cg["to"][0] + 41, cg["to"][1] - 78) < 10 and 30 <= (cg.get("width") or 0) <= 42, cg)
check("log: holds the narrow street ... (owner rule: phalanx into the chokepoints)", any("holds the narrow street" in s for s in LC3),
      [s for s in LC3 if "narrow" in s][:2])
check("the armed citizens (no pike) do not hold a passage", "A1.5" not in ch3)
# an enemy comes near the passage: the holder fights it
if ch3:
    hid, job = next(iter(ch3.items()))
    pt = job["pt"]
    intr = un("E1.8", "Rom_Hastati", pt[0] - 12, pt[1] + 5)
    t3.step(mkst(ground + pikes + foe3 + [intr], 80), {})
    g = grp_of(t3.last_groups, hid)
    check("an enemy inside 13 m from the passage: the holder attacks it (%s)" % str(g and (g["task"], g.get("target"))),
          g and g["task"] == "attack" and g.get("target") == "E1.8", g)
T.SIEGE_CHOKE_ON = False
t3o = dtac()
for k in range(4):
    t3o.step(mkst(ground + pikes + foe3, 70 + k), {})
check("SIEGE_CHOKE_ON off: no passage holder", not t3o.choke)
T.SIEGE_CHOKE_ON = True

# ---------------------------------------------------------------- 4. ships land
print("--- 4. siege defence: the ships sail to the harbour beach to land their troops")
LS = []
t4 = dtac(LS)
ship = un("A1.15", "Gre_Trireme", 380, 330, 120, kind="ship")
lines4 = []
for k in range(130):
    t4.step(mkst(ground + [arch, ship] + far, 100 + k), {})
    lines4 += [(100 + k, l) for l in t4.extra_lines if l.startswith("o=A1.15,")]
pt4 = t4.ship_land.get("A1.15", {}).get("pt")
check("landing point on the harbour beach line 19 near the quay entry (%s)" % str(pt4 and tuple(round(v) for v in pt4)),
      pt4 is not None and 230 <= pt4[0] <= 480 and 180 <= pt4[1] <= 240, pt4)
check("first move line at once, then again after %d s without moving, at most 3 (%s)" % (T.SIEGE_LAND_RETRY_S, lines4),
      len(lines4) == 3 and lines4[0][0] == 100 and lines4[1][0] - lines4[0][0] >= T.SIEGE_LAND_RETRY_S
      and all(l.endswith(",run") and ",move," in l for _k, l in lines4), lines4)
check("log: sails to the harbour beach ... to land its troops", any("sails to the harbour beach" in s for s in LS), LS[-2:])

# ---------------------------------------------------------------- 5. siege attack
print("--- 5. siege attack: the ram with the game AI, no occupy for a held engine, stay up, walk along the wall")
SPEAR = "Rom_Hastati"
LA = []
ta = T.Tactician(DB, log=LA.append)
ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 144, 9.0),
       un("A1.5", SPEAR, -380, 60, 144, 7.0)]
arm += [un("A1.%d" % i, SPEAR, -410 - 3 * (i - 7), 278 - 30 * (i - 7), 144, 30.0) for i in range(7, 14)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]
VEH = {4: {"x": -359.0, "z": 135.0}, 5: {"x": -380.0, "z": 68.0}}


def sto(units, tick, gate_h=1.0):
    return mkst(units, tick, vehicles=VEH, buildings={65: {"health": gate_h, "owner": 1.0}})


ta.step(sto(arm + foe, 1))
sa = ta.siege_attack
sa.kinds = dict(sa.kinds, **{"A1.6": "ram", "A1.5": "tower"})
sa.veh_crew, sa.veh_kind = {4: "A1.6", 5: "A1.5"}, {4: "ram", 5: "tower"}
sa.phase, sa.phase_t = "approach", 1
ga = sa.step(sto(arm + foe, 2), foe, set())
c6, c5 = grp_of(ga, "A1.6"), grp_of(ga, "A1.5")
check("approach: the ram crew gets no order (keep), the tower crew the pure halt (%s / %s)" % (c6 and c6["task"], c5 and c5["task"]),
      c6 and c6["task"] == "keep" and c5 and c5["task"] == "halt" and c5.get("pure"), (c6, c5))
check("... and is hands-off for the commander filter", "A1.6" in ta.hands_off, ta.hands_off)
sa.phase, sa.phase_t = "assault", 10
seq = []
for tk in range(10, 30):
    gs = sa.step(sto(arm + foe, tk), foe, set())
    for uid in ("A1.5", "A1.6"):
        g = grp_of(gs, uid)
        if g and (not [x for x in seq if x[0] == uid] or [x for x in seq if x[0] == uid][-1][1] != g["task"]):
            seq.append((uid, g["task"]))
check("assault: the tower crew holds its engine: the dock order directly, no occupy (%s)" % [s for s in seq if s[0] == "A1.5"],
      ("A1.5", "assault") in seq and ("A1.5", "occupy") not in seq, seq)
check("log: no occupy order (owner rule: the game assigns the engines)", any("no occupy order" in s for s in LA),
      [s for s in LA if "A1.5" in s][-2:])
check("the ram crew stays with the game AI, never commanded (%s)" % [s for s in seq if s[0] == "A1.6"],
      [s for s in seq if s[0] == "A1.6"] == [("A1.6", "keep")] and sa.jobs.get("A1.6", {}).get("hands") is not None, seq)
# the game AI does not move it: after ATT_RAM_HANDS_OFF_S TWAI takes it
t0 = sa.jobs["A1.6"]["hands"]
last = None
for tk in range(30, 10 + SG.ATT_RAM_HANDS_OFF_S + 15):
    gs = sa.step(sto(arm + foe, tk), foe, set())
    last = grp_of(gs, "A1.6")
check("no progress for %d s: TWAI takes the ram (%s), hands-off ends" % (SG.ATT_RAM_HANDS_OFF_S, last and last["task"]),
      last and last["task"] in ("assault", "occupy") and "A1.6" not in ta.hands_off
      and any("TWAI takes it" in s for s in LA), [s for s in LA if "A1.6" in s][-2:])
# a ram that the game AI pushes stays hands-off
LA.clear()
ta2 = T.Tactician(DB, log=LA.append)
ta2.battle, ta2.city, ta2.city_ok, ta2.place_fn = ta.battle, city, True, city.place_of
ta2.step(sto(arm + foe, 1))
sb = ta2.siege_attack
sb.kinds = dict(sb.kinds, **{"A1.6": "ram", "A1.5": "tower"})
sb.veh_crew, sb.veh_kind = {4: "A1.6", 5: "A1.5"}, {4: "ram", 5: "tower"}
sb.phase, sb.phase_t = "assault", 10
gpos = sb.sector["gate"]["pos"]
_RK, SG.RAMKEEP_ON = SG.RAMKEEP_ON, False   # RM1: the crew keeps its ram now (occupy); this checks the old hands-off rule
for tk in range(10, 10 + SG.ATT_RAM_HANDS_OFF_S + 20):
    f = min(1.0, (tk - 10) / 150.0)
    for u in arm:
        if u["id"] == "A1.6":
            u["x"], u["z"] = -359.0 + (gpos[0] + 359.0) * f, 128.0 + (gpos[1] - 128.0) * f
    gs = sb.step(sto(arm + foe, tk), foe, set())
g6 = grp_of(gs, "A1.6")
SG.RAMKEEP_ON = _RK
check("the game AI pushes the ram towards the gate: it stays hands-off (%s)" % (g6 and g6["task"]),
      g6 and g6["task"] == "keep" and "A1.6" in ta2.hands_off, g6)
for u in arm:
    if u["id"] == "A1.6":
        u["x"], u["z"] = -359.0, 128.0

# stay up: a unit on the wall walks along the walkway by zone and goes down at a wall door
LU = []
tu = T.Tactician(DB, log=LU.append)
tu.battle, tu.city, tu.city_ok, tu.place_fn = ta.battle, city, True, city.place_of
tu.step(sto(arm + foe, 1))
su = tu.siege_attack
su.phase, su.phase_t = "breach", 200
dock = SG.walk_point(city, -160.0, 46.0)
su.docked = {21: {"pos": (-144.0, 68.0), "to": dock, "since": 190, "by": "A1.5", "sent": 0}}
up_unit = un("A1.9", SPEAR, dock[0], dock[1], 144, 25.0, WALL)
ow9 = SG.outward(city, dock)
low = [un("A1.%d" % i, SPEAR, dock[0] + ow9[0] * (45 + 15 * j), dock[1] + ow9[1] * (45 + 15 * j) + 10 * j, 144, 30.0)
       for j, i in enumerate((7, 8))]   # own foot outside below the tower (ground samples for the height rule)
inside_foe = un("E1.4", SPEAR, 60, 60, 150, 30.0)
tasks = []
for tk in range(200, 215):
    st5 = sto([arm[0]] + low + [up_unit, inside_foe] + foe, tk)
    gs = su.step(st5, [inside_foe] + foe, set())
    g = grp_of(gs, "A1.9")
    tasks.append(g and (g["task"], g["name"]))
check("a unit on the wall with no wall enemy near walks along the walkway by occupy_zone (%s)" % tasks[-1:],
      tasks[-1] and tasks[-1][0] == "zone" and tasks[-1][1].startswith("Pincer"), tasks[-3:])
check("... never a ground order (no 'In' through the gate, no attack on the enemy inside) (%s)" % sorted(set(tasks)),
      not any(t and (t[0] in ("attack", "move") and not t[1].startswith("Pincer")) for t in tasks), tasks)
check("log: goes down inside at the wall door ..., never back over the tower", any("never back over the tower" in s for s in LU),
      [s for s in LU if "A1.9" in s][:2])
p9 = su.pincer.get("A1.9")
zt = next((g["to"] for g in gs if "A1.9" in g["units"]), None)
check("the zone point lies on the walkway (line 28) near the door top (%s)" % (zt,),
      zt is not None and p9 and math.hypot(zt[0] - p9["top"][0], zt[1] - p9["top"][1]) < 15
      and math.hypot(*[a - b for a, b in zip(SG.walk_point(city, *zt), zt)]) < 3, (zt, p9))
SG.ATT_STAY_UP = False
tu0 = T.Tactician(DB, log=None)
tu0.battle, tu0.city, tu0.city_ok, tu0.place_fn = ta.battle, city, True, city.place_of
tu0.step(sto(arm + foe, 1))
su0 = tu0.siege_attack
su0.phase, su0.phase_t, su0.docked = "breach", 200, dict(su.docked)
for tk in range(200, 205):
    st5 = sto([arm[0]] + low + [up_unit, inside_foe] + foe, tk)
    gs0 = su0.step(st5, [inside_foe] + foe, set())
g0 = grp_of(gs0, "A1.9")
check("old rule (ATT_STAY_UP off) shows the G13w6 fault: a ground order from the wall (%s)" % str(g0 and (g0["task"], g0["name"])),
      g0 and g0["task"] in ("move", "attack") and not g0["name"].startswith("Pincer"), g0)
SG.ATT_STAY_UP = True
# a follower that climbs does not give up
sf = su
sf.follow = {"A1.8": {"k": 21, "to": dock, "since": 0}}
fol = un("A1.8", SPEAR, dock[0] - 20.0, dock[1] - 15.0, 144, 30.0)
sf.update_follow(sto(arm + [fol] + foe, 300), [fol], [])
check("a follower 25 m from its tower after %d s keeps climbing (%s)" % (SG.ATT_FOLLOW_MAX_S, sorted(sf.follow)),
      "A1.8" in sf.follow and "A1.8" not in sf.no_follow, sf.follow)

print("\nRESULT %s: %d errors" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
