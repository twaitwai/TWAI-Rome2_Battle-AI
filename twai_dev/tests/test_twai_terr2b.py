"""test_twai_terr2b.py - TERR2b: the attacker's choice of hill or flat way (twai_attackpos.py).
Synthetic height fields on a game grid of 300 x 300 samples of 8 m (+-1200 m) with the live unit heights matching it
(the map passes the TERR1 fit check): a hill to the side that TWAI reaches first, a steep plateau the player reaches
first (flat way round it), a steep wall without a gap inside the detour cap, flat ground without a map, a defender, a
siege, a weak army, no enemy seen, Claude's own anchor and the switch off.
Start: python twai_dev\\tests\\test_twai_terr2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import time

import twai_attackpos as AQ
AQ.HILL1_ON = False   # HILL1 pinned off: this test measures the exact TERR2b take (only-better rule)
import twai_mapfiles as M
import twai_tactics as T
import twai_terrainmap as TM

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Principes_Early_Allied", "inf"), "A1.6": ("Gre_Royal_Cav", "cav"),
         "A1.7": ("3c_Aux_Archers", "ranged"), "A1.8": ("3c_Aux_Archers", "ranged")}
for k in range(1, 9):
    TYPES["E1.%d" % k] = ("Gre_Bronze_Shield_Pike", "inf")
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal", "text": "Field battle (test)."}
EFF = {"stat": {}, "move": {}, "enum": {0: ["forest"], 1: ["grass"], 6: ["deep_water"]}, "from": {}, "packs": [],
       "height": {"melee_height_damage_modifier_max_coefficient": 0.1, "melee_height_damage_modifier_max_difference": 1.0,
                  "relative_melee_height_delta_divisor": 0.04, "missile_height_damage_modifier_max_coefficient": 0.1,
                  "missile_height_damage_modifier_max_difference": 20.0}}
N, CELL = 300, 8.0   # x = -1200 + 8 ix, z = 1200 - 8 iy


def game(fh):
    hv, wv, gv = [], [], []
    for iy in range(N):
        for ix in range(N):
            hv.append(fh(-1200 + CELL * (ix + 0.5), 1200 - CELL * (iy + 0.5)))
            wv.append(-1000.0)
            gv.append(1)
    tile = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, wv), M.Grid(N, N, gv, 1.0), None, CELL)
    return tile, {"x0": -1200.0, "z0": 1200.0, "rot": 0.0, "cell": CELL, "dh": 0.0}


def unit(uid, x, z, fh, men=150, visible=True):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": visible, "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": fh(x, z), "ability": None}


def army(fh, oz=-400.0, ez=500.0, ex=0.0, emen=150, enemy=True):
    own = [unit("A1.1", 0, oz - 80, fh), unit("A1.6", 150, oz - 30, fh),
           unit("A1.7", -20, oz - 50, fh), unit("A1.8", 20, oz - 50, fh)]
    own += [unit("A1.%d" % (k + 2), -75 + 50 * k, oz, fh) for k in range(4)]
    his = [unit("E1.%d" % (k + 1), ex - 140 + 40 * k, ez, fh, men=emen) for k in range(8)] if enemy else []
    return own + his


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def run(fh, us, g=True, battle=FIELD, on=True):
    AQ.TERR2B_ON = on
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(battle)
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    if g:
        t.tr1_game = game(fh)
    st = scene(1, us)
    TM.update(t, st)
    return t, st, logs


def plan(fh, us, g=True, battle=FIELD, on=True):
    tac, st, logs = run(fh, us, g, battle, on)
    dp = tac.default_plan(st)
    AQ.TERR2B_ON = True
    return tac, st, logs, dp


def t2b(logs):
    return [s for s in logs if s.startswith("TERR2b")]


def ang(a, b):
    d = abs(math.degrees(math.atan2(a[0], a[1]) - math.atan2(b[0], b[1]))) % 360
    return min(d, 360 - d)


def side_hill(x, z):
    return 20.0 * math.exp(-(((x - 250.0) ** 2 + (z + 200.0) ** 2) / 90.0 ** 2))   # hill top at (250, -200)


def plateau(x, z):
    r = math.hypot(x, z - 150.0)                                                   # flat top 40 m, steep sides 0.5
    return 40.0 if r < 100.0 else max(0.0, 40.0 - 0.5 * (r - 100.0))


def wall(x, z):
    return 30.0 * max(0.0, 1.0 - abs(z) / 40.0) if x < 600.0 else 0.0          # steep ridge at z = 0, gap x > 600


def flat(x, z):
    return 0.0


check("switch TERR2B_ON default on", AQ.TERR2B_ON is True)

# --- 1. a hill to the side that TWAI reaches first: take it, face him
us = army(side_hill)
t0 = time.time()
tac, st, logs, dp = plan(side_hill, us)
dt = time.time() - t0
s = tac.__dict__.get("_terr2b") or {}
his = [u for u in us if u["side"] == "E"]
hc = T.centroid(T.pos(e) for e in his)
check("hill first: mode take, the plan anchor on the hill top (250, -200)",
      s.get("mode") == "take" and T.dist(dp["anchor"], (250.0, -200.0)) < 45.0, (s.get("mode"), dp["anchor"], t2b(logs)))
f = (dp["face"][0] - dp["anchor"][0], dp["face"][1] - dp["anchor"][1])
check("hill first: faces his centre, lead at least 10 s, posture attack",
      ang(f, (hc[0] - dp["anchor"][0], hc[1] - dp["anchor"][1])) < 5.0 and s.get("lead", -1) >= AQ.TERR2B_LEAD_S
      and dp["posture"] == "attack", (s.get("lead"), dp["posture"]))
check("hill first: log line 'takes hill at' with height, lead and the load order bonus (melee 10 %% per 25 m)",
      any(x.startswith("TERR2b: takes hill at (") and "lead" in x and "melee +" in x and "missiles +" in x
          for x in t2b(logs)), t2b(logs))
check("hill first: the choice takes under 2 s (%.2f s)" % dt, dt < 2.0)
bl = AQ.brief_lines(tac, st)
check("briefing: one TERRAIN ATTACK line about the hill", len(bl) == 1 and "take the hill" in bl[0], bl)

# --- 2. the form phase holds on the hill: walk, then at most 60 s, then advance (the real update_phase)
tac.set_plan(None, st)
line1 = [u for u in tac.own(st) if tac.roles.get(u["id"]) == "line1"]
walking = {u["id"]: "moving" for u in line1}
on_slot = {u["id"]: "on slot" for u in line1}
st2 = scene(80, us)
tac.update_phase(st2, line1, tac.foes(st2), None, walking)
p_walk = tac.phase
st3 = scene(100, us)
tac.update_phase(st3, line1, tac.foes(st3), None, on_slot)
p_arr = tac.phase
st4 = scene(159, us)
tac.update_phase(st4, line1, tac.foes(st4), None, on_slot)
p_59 = tac.phase
st5 = scene(160, us)
tac.update_phase(st5, line1, tac.foes(st5), None, on_slot)
check("take: still forming while walking after 79 s (normal form would end after 60 s)", p_walk == "form", p_walk)
check("take: formed on the hill, waits (phase form at +0 s and +59 s)", p_arr == "form" and p_59 == "form",
      (p_arr, p_59))
check("take: after 60 s on the hill the normal advance starts",
      tac.phase == "advance" and any("advance from the hill (waited 60 s)" in x for x in t2b(logs)),
      (tac.phase, t2b(logs)[-3:]))
dp2 = tac.default_plan(scene(161, us))
check("take done: a later default plan keeps the normal anchor (no second wait)",
      T.dist(dp2["anchor"], (250.0, -200.0)) > 45.0 or AQ.hold(tac, scene(162, us), True, None) is False)

# --- 3. the wait ends early when an enemy comes into reach
tac, st, logs, dp = plan(side_hill, us)
tac.set_plan(None, st)
AQ.hold(tac, scene(20, us), True, None)
r_far = AQ.hold(tac, scene(30, us), True, 400.0)
r_near = AQ.hold(tac, scene(31, us), True, 140.0)
check("take: the wait ends at once when an enemy is within 150 m of the line", r_far is True and r_near is False
      and any("an enemy within 150 m" in x for x in t2b(logs)), (r_far, r_near, t2b(logs)))

# --- 4. a steep plateau the player reaches first: flat way round it, at most 1.3 x the straight way
us = army(plateau, oz=-500.0, ez=450.0)
tac, st, logs, dp = plan(plateau, us)
s = tac.__dict__.get("_terr2b") or {}
check("player first: mode flat, log 'player first, flat way'",
      s.get("mode") == "flat" and any(x.startswith("TERR2b: player first, flat way via") for x in t2b(logs)),
      (s.get("mode"), s.get("first"), s.get("why"), t2b(logs)))
wps, start, goal = list(s.get("wps") or []), tuple(dp["anchor"]), s.get("ref") or (0.0, 450.0)
bt = __import__("twai_position").source(tac)[0]
pts = [start] + list(wps) + [goal]
clear = all(AQ._clear(bt, pts[k], pts[k + 1], start, goal) for k in range(len(pts) - 1))
check("flat way: the straight way crosses steep ground, the waypoints avoid it",
      not AQ._clear(bt, start, goal, start, goal) and wps and clear, (wps, clear))
check("flat way: the detour is at most 1.3 x and the waypoints go round the plateau (more than 100 m off its centre)",
      1.0 < s.get("ratio", 9) <= AQ.TERR2B_DETOUR and all(T.dist(w, (0.0, 150.0)) > 100.0 for w in wps),
      (s.get("ratio"), wps))
check("flat way: the anchor and the posture are unchanged (only the way changes)",
      dp["posture"] == "attack" and T.dist(dp["anchor"], plan(plateau, us, on=False)[3]["anchor"]) < 1.0)
tac.set_plan(None, st)
tac.set_phase("advance", st)
fc = T.centroid(T.pos(e) for e in tac.foes(st))
aim = AQ.step_to(tac, st, fc)
w0 = wps[0]
leg = (w0[0] - tac.anchor[0], w0[1] - tac.anchor[1])
check("advance step: aims beyond the first waypoint (130 m on the leg), not at his centre",
      T.dist(aim, fc) > 50.0 and ang((aim[0] - tac.anchor[0], aim[1] - tac.anchor[1]), leg) < 2.0, (aim, w0))
for w in list(wps):
    tac.anchor = w
    tac.face = T.add(w, T.norm(fc[0] - w[0], fc[1] - w[1]), 300.0)
    aim = AQ.step_to(tac, st, fc)
check("advance step: each waypoint reached in turn, then straight at him",
      aim == fc and any("flat way done" in x for x in t2b(logs)) and sum("reached" in x for x in t2b(logs)) == len(wps),
      t2b(logs))

# --- 5. a steep wall whose gap is beyond the detour cap: straight
us = army(wall, oz=-600.0, ez=200.0)
tac, st, logs, dp = plan(wall, us)
s = tac.__dict__.get("_terr2b") or {}
check("wall without a gap within 1.3 x: straight, log names the cap",
      s.get("mode") == "straight" and any(x.startswith("TERR2b: straight (") and "within 1.3 x" in x for x in t2b(logs)),
      (s.get("mode"), t2b(logs)))

# --- 6. unknown heights (no map, flat live heights): straight, plan as before
us = army(flat)
tac, st, logs, dp = plan(flat, us, g=False)
dp_off = plan(flat, us, g=False, on=False)[3]
s = tac.__dict__.get("_terr2b") or {}
check("unknown heights count as flat: straight, anchor as with the switch off",
      s.get("mode") == "straight" and T.dist(dp["anchor"], dp_off["anchor"]) < 1.0 and dp["face"] == dp_off["face"],
      (s.get("mode"), s.get("why")))

# --- 7. defender, siege and a weak army: untouched
us = army(side_hill)
bad = []
for b in ({"kind": "field", "ai": "defender", "battle_type": "land_normal", "text": "Field battle (test)."},
          {"kind": "siege", "ai": "attacker", "battle_type": "settlement_standard", "text": "Siege (test)."}):
    tac, st, logs, dp = plan(side_hill, us, battle=b)
    dp_off = plan(side_hill, us, battle=b, on=False)[3]
    if t2b(logs) or "_terr2b" in tac.__dict__ or dp["anchor"] != dp_off["anchor"] or AQ.brief_lines(tac, st):
        bad.append((b["kind"], b["ai"], t2b(logs)))
check("defender and siege: no TERR2b choice, plan as with the switch off", not bad, bad)
weak = army(side_hill, emen=600)
tac, st, logs, dp = plan(side_hill, weak)
dp_off = plan(side_hill, weak, on=False)[3]
check("weak army: the posture stays the ratio's (no attack), no TERR2b choice",
      dp["posture"] == dp_off["posture"] == "defend" and "_terr2b" not in tac.__dict__, (dp["posture"], t2b(logs)))

# --- 8. no enemy seen at the plan: no choice, then at the first advance step with him in sight
us0 = army(side_hill, enemy=False)
tac, st, logs, dp = plan(side_hill, us0)
s0 = dict(tac.__dict__.get("_terr2b") or {})
tac.set_plan(None, st)
tac.set_phase("advance", st)
us1 = army(side_hill)
st1 = scene(30, us1)
TM.update(tac, st1)
fc = T.centroid(T.pos(e) for e in tac.foes(st1))
tac.update_phase(st1, [u for u in tac.own(st1) if tac.roles.get(u["id"]) == "line1"], tac.foes(st1), None, {})
s1 = tac.__dict__.get("_terr2b") or {}
check("no enemy seen: no choice at the plan, one 'straight (no enemy known yet' line",
      s0.get("mode") == "wait" and sum("no enemy known yet" in x for x in t2b(logs)) == 1, (s0.get("mode"), t2b(logs)))
check("enemy seen during the advance: the choice is made then (hill first: form on the hill)",
      s1.get("mode") == "take" and tac.phase == "form" and T.dist(tac.anchor, (250.0, -200.0)) < 45.0,
      (s1.get("mode"), tac.phase, tac.anchor))

# --- 9. Claude's own anchor overrides TERR2b
us = army(side_hill)
tac, st, logs, dp = plan(side_hill, us)
tac.set_plan({"intent": "Claude: hold the centre", "posture": "attack", "anchor": [0.0, -350.0],
              "face": [0.0, 0.0], "roles": dp["roles"]}, st)
check("Claude's own anchor: the hill hold and the flat way steps do not act",
      AQ.hold(tac, scene(20, us), True, None) is False and AQ.step_to(tac, st, (0.0, 500.0)) == (0.0, 500.0)
      and tuple(tac.anchor) == (0.0, -350.0))

# --- 10. switch off: as before
tac, st, logs, dp = plan(side_hill, us, on=False)
AQ.TERR2B_ON = False
r = (AQ.hold(tac, st, True, None), AQ.step_to(tac, st, (1.0, 2.0)), AQ.brief_lines(tac, st))
AQ.TERR2B_ON = True
check("switch off: no choice, no log, the hooks give the old values",
      "_terr2b" not in tac.__dict__ and not t2b(logs) and r == (False, (1.0, 2.0), [])
      and T.dist(dp["anchor"], (250.0, -200.0)) > 45.0, (r, t2b(logs), dp["anchor"]))

print("TERR2b: %d failures" % len(fails))
raise SystemExit(len(fails))
