"""twai_exec.py - Executor (2026-11-05 early: groups with "pursue": true may pursue fleeing targets)

Executor: turns a plan (groups with tasks and reflexes) into single orders.

Modelled on rome-battle-ai (executor.py, plan.py, MIT), simplified for the Lua bridge of Rome 2.
The executor decides nothing itself. It computes slots, leads units over waypoints, repeats stuck orders
and runs only the reflexes that the plan switches on per group.

Counterpart in the game: twai/twai_battle4b.lua (understands move with angle and width, attack with melee|fire,
halt, release).

New 2026-11-04 night:
  - Every march order carries a facing (angle in degrees like bearing of the bridge). For move groups this is
    the direction towards "face", for halt the direction towards the enemy. So the units of a line face forward.
  - Cavalry attacks send "melee": javelin cavalry ride in instead of throwing. With keep_range_m "fire".
  - A new plan clears the memory of a unit only when its task changes. Before, a cavalry unit that was already
    riding in started the flanking all over again with every plan (every 4 s).

Plan format (JSON), see PLAN_SCHEMA below:
{
  "intent": "one or two sentences",
  "groups": [
    {"name": "Centre", "units": ["A1.1", "A1.2"], "task": "move", "to": [0, -150], "shape": "line",
     "face": [0, 300], "waypoints": [[0, -200]], "run": false, "engage_within_m": 60},
    {"name": "Cavalry right", "units": ["A1.7"], "task": "attack", "target": "E1.4",
     "attack_from": "rear", "on_target_lost": "nearest", "run": true},
    {"name": "Missiles", "units": ["A1.5"], "task": "attack", "target": "E1.2", "keep_range_m": 80}
  ]
}

Tasks: move (take a slot), attack (attack an enemy), halt (stand still), release (hand back to the game AI).
Shapes for move: line (line across the facing), column (column along the facing), free (positions).
Reflexes: attack_from (flank or rear), on_target_lost (nearest or halt), engage_within_m, keep_range_m.

Fixed safeguards: ships are never touched. Routing or destroyed units go to the game AI.
Attacks on own, unknown, routing or invisible units are discarded and reported.

Start for testing (reads twai_plan.json as soon as it changes):
    python twai_exec.py --dir "C:\\...\\Total War Rome II" --plan twai_plan.json"""

import sys
import twai_tripwire as TRIP   # P2b tripwires (log only)
import argparse
import json
import math
import os
import time

import twai_genfind as GF   # NG1: armies without a general (settlement garrison)
import twai_throwfirst as TF   # PJ1: pila and javelins before the charge (switch TF.PJ1_ON)
import twai_hammerside as HS   # HS1 fix 15.12.: a rear job rides round a spear front (switch HS.HS1_REAR_WAY_ON)
import twai_spearguard as SPG   # SP1: no cavalry charge into a spear front (switch SPG.SP1_ON)
import twai_cavspear as CSP   # SP2: spear flank only in melee, 5 s cycle on spears
import twai_patharound as PA   # PA1: field moves and attacks go round own and enemy units (switch PA.PA1_ON)
import twai_faceflank as FFL   # FA1: holders face flank and rear threats (switch FFL.FA1_ON)
import twai_pikes as PK   # PK1: foot does not retarget or engage into a pike front (switch PK.PK1_ON)
import twai_pilanow as PN   # PJ2: pila and javelins at any enemy in range (switch PN.PJ2_ON)
import twai_skirmcav as SK   # SK1: missile cavalry in game skirmish mode, one fire attack (switch SK.SK1_ON)
import twai_genescape as GE   # GE1: the general's escape legs bypass the 25 m resend filter (switch GE.GE1_ON)
import twai_meleemode as MM   # MM1: melee mode off when a missile rider leaves its charge (switch MM.MM1_ON)
import twai_flankround as FR   # FR1: flank and rear attacks on pikes and phalanx walk round first (switch FR.FR1_ON)
import twai_depth as DP   # DP1: pikes 5 ranks, hoplites 6 ranks deep in field battles (switch DP.DP1_ON)
import twai_spearwait as SWT   # SW1: plain spears take the charge standing, no retarget onto a threat (SWT.SW1_ON)
import twai_flankrule as FL   # FL1: no walk round a free enemy, phalanx never walks round (switch FL.FL1_ON)
import twai_meleecav as MCV   # MCAV1: no executor cycle for own melee cavalry (switch MCV.MCAV1_ON)
import twai_slotwidth as WSW   # WS1: slots by the DP1 order width, tight wall slots resent (switch WSW.WS1_ON)
import twai_oneside as OS   # OS1: a flank run-up goes to the side free of own units (switch OS.OS1_ON)
import twai_shieldside as MSH   # MSH1: shooters run up to an open shield arc, foot to half range (MSH.MSH1_ON)
import twai_recharge as RCH   # RCH1: Attila riders wait for the charge recharge before a new charge (RCH.RCH1_ON)
import twai_wallshift as WS   # WSH1: wall piece order numbers of the map as the game lists them (switch WS.WSH1_ON)
import twai_z15row as ZR   # ZR1: Z15b as a ladder row, B5/B7/B8 logged (ZR.ZR1_ON); ZR2: the ladder decides Z15b

# ---------------------------------------------------------------- Settings

RANGED_WORDS = ("archer", "bow", "toxot", "sling", "javel", "peltast", "skirm", "akont",
                "sagitt", "funditor", "velit", "levis", "hippotox", "dart",
                "armbrust", "arbal", "balest", "ballest")   # XB1 21.12.: crossbows (MK1212 armbrustschutzen, range 108)
RANGED_MIN_RANGE = 100.0   # from this range on, a foot unit counts as missiles (DeI javelins: 85); XB1 21.12.: was 110,
#                            the MK1212 crossbows (108 m) counted as foot: melee attacks, PJ1 charges, no shot
SPEAR_WORDS = ("spear", "hopl", "pike", "phalang", "sarissa", "doru", "lonch")

DEFAULT_WIDTH = 40.0       # width of a unit when the bridge reports none (only for the slot calculation)
DEFAULT_GAP = 6.0          # gap between two units in the line
COLUMN_STEP = 35.0         # spacing in the column
WAYPOINT_REACHED = 25.0    # waypoint counts as reached
SLOT_REACHED = 12.0        # slot counts as reached
FLANK_OFFSET = 45.0        # attack_from: distance of the run-up point from the target
FLANK_REACHED = 20.0       # run-up point reached -> attack
GUARD_DIRECT = True        # owner 18.11.: "Guard general" helpers attack straight (no attack_from run-up, no PA1 detour)
FLANK_CONTACT = 35.0       # this close to the target -> attack at once
FLANK_TIMEOUT = 40         # attack after this many seconds near the target at the latest
FLANK_TIMER_FROM = 150.0   # from this distance to the target on, the time limit runs
KEEP_RANGE_EXTRA = 20.0    # keep_range: retreat this far beyond the distance
EVADE_LEASH = 150.0        # keep_range: how far from the own army it may evade freely
EVADE_BAIT_MAX = 200.0     # ... further only if the pursuer is lured away too, but never further than that (Z13z7, G13w6
#                            field 1: "a skirmisher runs away from the fight": was 300)
CYCLE_CONTACT = 25.0       # cavalry this close to the target: melee has begun
CYCLE_MELEE = 8            # this many seconds in melee, then pull out
CYCLE_BACK = 100.0         # this far back for the next run-up
CYCLE_OUT_MAX = 15         # ride in again after this many seconds outside at the latest
CYCLE_RUNUP = 80.0         # from this distance to the target on, the run-up path is remembered
NO_EVADE_M = 60.0          # Z15b: an enemy cavalry this close that charges faster than we run is not evaded (and the
                           # cavalry cycle does not pull out): turning away shows it the back (G15, A1.5 run down)
LINE_DEPTH_GAP = 35.0      # two groups overlap when their slots are closer in depth than this (metres)
ENGAGE_RELEASE = 20.0      # engage_within: keep the target as long as it is only this much further away
STUCK_TICKS = 8            # standstill before an order is repeated
OCCUPY_NEAR_M = 35.0       # XB1 21.12. (sessions 20261221_154232, _162317): no occupy resend to a unit this close to its
#                            vehicle; all four take-overs attached 1-4 s after the resends (every 2-8 s) stopped
ROUTKEEP_ON = True         # RK1 21.12. (owner game test 20261221_032746, game crash): a routing unit with men stays under
#                            TWAI control (order keep) instead of a release. After a release the game AI took it into its
#                            own attack plan; TWAI taking it back after the rally crashed the game. Off: release as before
E503R_DRIFT_ON = True      # owner 09.12. (village heap 20261208_111206): a unit that walks away from the target of its unchanged
#                            move or attack order gets the order again (the game AI planner took the army and nobody noticed)
EXE_DRIFT_M = 40.0         # chosen: the distance to the target grew by more than this since the order (or the closest point)
EXE_DRIFT_GAP_S = 5        # chosen: the same unit gets its order again at most this often
EXE_DRIFT_MELEE_M = 25.0   # chosen: an enemy this close counts as melee: no drift resend
EXE_DRIFT_ROUT_ON = True   # PU2 fix 15.12. (c) (owner): a ROUTING enemy (bridge flag) does not count as melee for a rider or
                           # the general while chases are closed (twai_pursuit2.chase_ok), so the drift resend brings back a
                           # rider the game itself sends after routers (its leash and job order go out again)
ATTACK_STUCK = 40.0        # repeat the attack when the unit stands still and is further away (game test 3: 160 m, hastati stood 4 min 76 m from the target)
RESEND_MOVE = 25.0         # march order only anew when the target moves by more than this
RESEND_ANGLE = 20.0        # ... or the facing by more degrees
RESEND_WIDTH = 3.0         # Z13a: ... or the order width (formation width in metres) by more than this
ASSAULT_RESEND_M = 40.0    # Z13s: attack_building is sent again only to a unit that stands still this far from its building
                           # (a unit at the wall that sets up ladders or climbs must not get the order again)
STUCK_REPORT_TICKS = 12    # for the situation report: a march order this long ...
STUCK_REPORT_DIST = 8.0    # ... and less progress -> STUCK
ROUT_ON = False            # WF1 11.11. 15:42 (owner rule: withdraw again, forced when ordered): False = o=ID,withdraw, and
#                            o=ID,rout only for a group with "force" (twai_withdraw: the unit did not obey). True = R1:
#                            R1 2026-11-11 (owner rule: "what I want is like a rout"): a withdraw task goes out as o=ID,rout
#                            (uc:morale_behavior_rout, the unit flees off the field like a routed one); without cap rout the
#                            old o=ID,withdraw. uc:withdraw(true) was accepted but the units stood (session 20261111_023630)
HALT_AS_MOVE = True        # halt of the bridge is untested: march to the own position instead
ZONE_RESEND_M = 40.0       # Z13y: a zone order is sent again to a unit that stands still this far from the zone point ...
ZONE_RESEND_TICKS = 15     # ... this many ticks after the last one (the walk to the stairs and up takes a while)
TASKS = ("move", "attack", "halt", "release", "assault", "occupy", "zone", "keep", "defend",
         "withdraw")   # Z13y: zone, keep, defend; Z13z7: withdraw (uc:withdraw, the unit leaves the battlefield)
CAV_MELEE = True           # cavalry attacks as melee (javelin cavalry ride in)
PATH_CHECK = True          # Z13z8 (owner G13w7: "once the javelin cavalry ran frontally into my phalanx, the general once
#                            too; maybe they wanted to attack a unit behind it: always check whether something is in the way
#                            and rather go round the units"): an attack order of cavalry or the general first checks the
#                            straight line to the target; an enemy unit on it (not the target) means a detour point beside
#                            that unit, then the attack. A spear / pike target that faces the attacker is not charged into
#                            its front either: first a point at its side.
PATH_MIN_M = 45.0          # ... only from this distance to the target on (closer the contact comes anyway)
PATH_CLEAR_M = 20.0        # ... a unit blocks when the line passes within its half width plus this
PATH_DETOUR_M = 45.0       # ... detour point this far beside the blocker (plus its half width)
PATH_SPEAR_FRONT_DEG = 70.0  # ... a spear target counts as facing us when we come within this angle of its front
PATH_DETOUR_MAX_S = 40     # ... after this many seconds on detours the attack goes straight
PATH_SPEAR_CLEAR_M = 35.0  # Z13z11 (owner G13w9: "when spears are on the direct way, first ride a few metres beside them, then
PATH_SPEAR_DETOUR_M = 55.0  # attack"): a spear / pike blocker blocks within its half width plus PATH_SPEAR_CLEAR_M, its detour
#                            point lies PATH_SPEAR_DETOUR_M beside it
WB1_ON = True              # WB1 (session 20261122_194728, E501 x11 "Line 1 pike wall: slots lay on those of H2 A1.3, shifted
#                            back by 40 m"): resolve_overlaps takes "Line 1 pike wall" groups first and never shifts them back;
#                            the overlapping other group moves. False = old order (earlier group wins, any group shifts).
E503R_ON = True            # E503R (owner game test 07.12., battle C: one orders file was lost with E503 and its orders never
#                            went out again): Executor.forget drops the lost units from last, so their orders go out next tick.
#                            False = the lost orders stay lost until they change.
WB1_WALL = "Line 1 pike wall"  # name prefix of the PKW1 wall groups (twai_pikewall.WALL)

# Angle like bearing of the bridge: 0 = facing +z (north). Whether 90 degrees is east (+x) or west is not
# calibrated yet. If a line stands mirrored after the first test (facing backwards and sideways), set False here.
BEARING_CLOCKWISE = True

STALE_SECONDS = 10.0
START_MOVING = 3

# JSON schema for claude -p --json-schema (step 4). Deliberately flat so that the model hits it reliably.
PLAN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["intent", "groups"],
    "properties": {
        "intent": {"type": "string"},
        "groups": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "units", "task"],
                "properties": {
                    "name": {"type": "string"},
                    "units": {"type": "array", "items": {"type": "string"}},
                    "task": {"type": "string", "enum": ["move", "attack", "halt", "release", "assault", "occupy"]},
                    "target": {"type": "string"},
                    "to": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                    "shape": {"type": "string", "enum": ["line", "column", "free"]},
                    "face": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                    "gap": {"type": "number"},
                    "width": {"type": "number"},
                    "positions": {"type": "array", "items": {
                        "type": "object", "additionalProperties": False, "required": ["unit", "x", "z"],
                        "properties": {"unit": {"type": "string"}, "x": {"type": "number"}, "z": {"type": "number"}}}},
                    "waypoints": {"type": "array", "items": {
                        "type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}},
                    "run": {"type": "boolean"},
                    "attack_from": {"type": "string", "enum": ["flank", "rear"]},
                    "on_target_lost": {"type": "string", "enum": ["nearest", "halt"]},
                    "engage_within_m": {"type": "number"},
                    "keep_range_m": {"type": "number"},
                    "cycle": {"type": "boolean"},
                    "building": {"type": "integer"},
                    "building_pos": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                    "free_form": {"type": "boolean"},
                },
            },
        },
    },
}

# ---------------------------------------------------------------- Geometry


from twai_unitq import dist_pt as dist


def norm(dx, dz):
    d = math.hypot(dx, dz)
    return (dx / d, dz / d) if d > 0.01 else (0.0, 0.0)


def centroid(points):
    pts = list(points)
    if not pts:
        return (0.0, 0.0)
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


from twai_unitq import xz_pos as pos


def bearing_of(dx, dz):
    """Facing (dx, dz) as an angle in degrees like bearing of the bridge. None without a direction."""
    if abs(dx) < 0.01 and abs(dz) < 0.01:
        return None
    a = math.degrees(math.atan2(dx if BEARING_CLOCKWISE else -dx, dz))
    return a % 360.0


def bearing_towards(a, b):
    return bearing_of(b[0] - a[0], b[1] - a[1])


def angle_diff(a, b):
    if a is None or b is None:
        return 0.0 if a is b else 180.0
    return abs((a - b + 180.0) % 360.0 - 180.0)


# ---------------------------------------------------------------- Reading the state

def _bool(s):
    if s == "true":
        return True
    if s == "false":
        return False
    return None


from twai_unitq import to_float as _num   # P2b T07 s8


def parse_state(txt):
    """Reads the content of twai_state.txt (bridge 3 with 10, bridge 4 with 17, bridge 4c with 18 fields)."""
    if not txt or "\nend" not in txt:
        return None  # half written
    st = {"tick": None, "last_seq": None, "units": [], "buildings": {}, "vehicles": {}, "caps": None, "phase": None,
          "end": None}
    for line in txt.splitlines():
        if line.startswith("tick="):
            st["tick"] = int(_num(line[5:]) or 0)
        elif line.startswith("end="):
            # SPD2 (bridge SPD2, cap end): battle over, end=1[,<winner>]; twai_gamespeed.battle_end reads it
            st["end"] = line[4:].strip() or None
        elif line.startswith("phase="):
            # Z26a (bridge Z26a): deploy until the battle starts, then battle (game phase events, fallback by movement)
            st["phase"] = line[6:].strip() or None
        elif line.startswith("cap="):
            # Z13y (bridge Z13y): calls that are on: zone (occupy_zone), fire, skirmish, guard, planner, shot (shot types)
            st["caps"] = {x.strip() for x in line[4:].split(",") if x.strip()}
        elif line.startswith("b="):
            # Z13s (bridge 4f Z13s): building state b=<k>,<health 0..1>,<owner alliance>, every 5 s, gates, towers, wall pieces
            p = line[2:].split(",")
            k = _num(p[0]) if p else None
            if k is not None:
                st["buildings"][int(k)] = {"health": _num(p[1]) if len(p) > 1 else None,
                                           "owner": _num(p[2]) if len(p) > 2 else None}
        elif line.startswith("v="):
            # Z13x: siege vehicle v=<i>,<x>,<z> (bm:assault_equipment():vehicle_item(i)), every 5 s
            p = line[2:].split(",")
            if len(p) >= 3 and _num(p[0]) is not None and _num(p[1]) is not None and _num(p[2]) is not None:
                st["vehicles"][int(_num(p[0]))] = {"x": _num(p[1]), "z": _num(p[2])}
        elif line.startswith("last_seq="):
            st["last_seq"] = line[9:]
        elif line.startswith("wd="):
            st["wd"] = int(_num(line[3:]) or 0)   # WDG1: how often the bridge watchdog gave the units back to the game AI
        elif line.startswith("u="):
            p = line[2:].split(",")
            if len(p) < 10:
                continue
            p = p + ["nil"] * (20 - len(p))
            x, z = _num(p[3]), _num(p[4])
            if x is None or z is None:
                continue
            u = {"id": p[0], "side": p[0][:1], "kind": p[1], "type": p[2], "x": x, "z": z,
                 "bearing": _num(p[5]), "men": int(_num(p[6]) or 0),
                 "routing": p[7] == "true", "moving": p[8] == "true", "ctl": p[9] == "1",
                 "hidden": _bool(p[10]), "visible": _bool(p[11]), "under_fire": _bool(p[12]),
                 "ammo": _num(p[13]), "range": _num(p[14]), "width": _num(p[15]), "idle": _bool(p[16]),
                 "alt": _num(p[18]),   # 19th field (bridge 4f): height of the unit in metres
                 "ability": None if p[19] in ("nil", "-", "") else p[19],   # Z13z4: 20th field, enemy special ability
                 "sa_read": p[19] not in ("nil", "")}   # PH4: the bridge read the field ("-" = no ability active)
            t = u["type"].lower()
            if u["kind"] in ("inf", "other"):
                if any(w in t for w in RANGED_WORDS) or (u["range"] or 0) >= RANGED_MIN_RANGE:
                    u["kind"] = "ranged"
            u["spear"] = any(w in t for w in SPEAR_WORDS)
            u["general"] = "general" in t or p[17] == "true"   # 18th field from bridge 4c
            u["gen_flag"] = p[17] == "true"   # NG1 fix 14.12. (b): the bridge flag alone (rally/inspire ability)
            st["units"].append(u)
    if st["tick"] is None:
        return None
    if GF.NOGEN_ON:   # NG1: general unit, garrison without a general, else unit 1 (twai_genfind.py)
        GF.mark(st)
        st["by_id"] = {u["id"]: u for u in st["units"]}
        return st
    # General: if the bridge reports none, it is unit 1 of every army (the owner's experience, 2026-11-04)
    armies = {}
    for u in st["units"]:
        armies.setdefault(u["id"].rsplit(".", 1)[0], []).append(u)
    for key, us in armies.items():
        if not any(u["general"] for u in us):
            for u in us:
                if u["id"] == key + ".1":
                    u["general"] = True
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def read_state(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return parse_state(f.read())
    except OSError:
        return None


from twai_unitq import alive_strict as alive


def visible_foes(st):
    """Enemies that the AI sees. If the field is missing (old bridge), all count as visible."""
    return [u for u in st["units"] if u["side"] == "E" and alive(u) and u["visible"] is not False]


def own_units(st):
    return [u for u in st["units"] if u["side"] == "A"]


# ---------------------------------------------------------------- Checking the plan

def normalize_plan(plan, st):
    """Checks the plan against the state. Returns (groups, warnings). Warnings go back to Claude."""
    warn = []
    groups = []
    seen = set()
    by_id = st["by_id"]
    for i, g in enumerate(plan.get("groups") or []):
        name = str(g.get("name") or "Group %d" % (i + 1))
        task = g.get("task")
        if task not in TASKS:
            warn.append("%s: unknown task %r, group skipped" % (name, task))
            continue
        units = []
        for uid in g.get("units") or []:
            u = by_id.get(uid)
            if u is None or u["side"] != "A":
                warn.append("%s: %s is not an own unit" % (name, uid))
            elif u["kind"] == "ship":
                warn.append("%s: %s is a ship, stays with the game AI" % (name, uid))
            elif uid in seen:
                warn.append("%s: %s is already in another group" % (name, uid))
            else:
                units.append(uid)
                seen.add(uid)
        if not units:
            warn.append("%s: no valid units" % name)
            continue
        grp = {"name": name, "task": task, "units": units, "run": bool(g.get("run", False)),
               "shape": g.get("shape") or "line", "gap": float(g.get("gap") or DEFAULT_GAP),
               "to": g.get("to"), "face": g.get("face"), "positions": g.get("positions") or [],
               "width": g.get("width"),
               "waypoints": [tuple(w) for w in (g.get("waypoints") or []) if len(w) == 2],
               "target": g.get("target"), "attack_from": g.get("attack_from"),
               "on_target_lost": g.get("on_target_lost") or "nearest",
               "engage_within_m": g.get("engage_within_m"), "keep_range_m": g.get("keep_range_m"),
               "cycle": g.get("cycle"), "pursue": bool(g.get("pursue")),
               "building": g.get("building"), "building_pos": g.get("building_pos"),
               "free_form": bool(g.get("free_form")), "vehicle": g.get("vehicle"),
               "radius": g.get("radius"), "pure": bool(g.get("pure")), "melee": bool(g.get("melee")),
               "force": bool(g.get("force")),   # WF1: withdraw not obeyed, the rout line goes out
               "waf1": g.get("waf1"),   # WAF1: the point of the run away from his units before the withdraw line
               "hc1": g.get("hc1"),   # HC1: missile riders of a hammer charge that throw on the run-in (twai_hammercharge)
               "ge1": g.get("ge1"),   # GE1: the general's escape legs always go out (GE.resend)
               "rn1b": g.get("rn1b"),   # RN1b: ids of this move group that run although the group walks (twai_formrun)
               "order": g.get("order")}   # Package S: line order left to right (twai_startplan.line_order)
        if task in ("zone", "defend") and not (isinstance(grp["to"], (list, tuple)) and len(grp["to"]) == 2):
            # Z13y: zone = occupy_zone at the point (onto the wall), defend = game AI planner defends the point
            warn.append("%s: %s without a point 'to', group holds" % (name, task))
            grp["task"] = "halt"
        if task == "assault":
            # Z13s: attack order on a building (wall piece or gate, number k as in bm:buildings():item(k)); the game
            # uses the siege equipment of the unit (ladders, tower, ram)
            try:
                grp["building"] = int(grp["building"])
            except (TypeError, ValueError):
                warn.append("%s: assault without a building number, group holds" % name)
                grp["task"] = "halt"
        if task == "occupy":
            # Z13x: take over siege vehicle i of bm:assault_equipment() (tower, ram, ladder)
            try:
                grp["vehicle"] = int(grp["vehicle"])
            except (TypeError, ValueError):
                warn.append("%s: occupy without a vehicle number, group holds" % name)
                grp["task"] = "halt"
        if task == "attack":
            t = by_id.get(grp["target"] or "")
            problem = None
            if t is None:
                problem = "Target %s unknown" % grp["target"]
            elif t["side"] != "E":
                problem = "Target %s is an own unit" % grp["target"]
            elif not alive(t) and not (grp["pursue"] and t["men"] > 0):
                problem = "Target %s is routing or destroyed" % grp["target"]
            elif t["visible"] is False:
                problem = "Target %s is not visible" % grp["target"]
            if problem:
                if grp["on_target_lost"] == "nearest":
                    warn.append("%s: %s, attacks the nearest enemy instead" % (name, problem))
                    grp["target"] = None
                else:
                    warn.append("%s: %s, group holds" % (name, problem))
                    grp["task"] = "halt"
        if task == "move":
            if grp["shape"] == "free":
                known = {p.get("unit") for p in grp["positions"]}
                missing = [u for u in units if u not in known]
                if missing:
                    warn.append("%s: no position for %s, these units hold" % (name, ", ".join(missing)))
            elif not (isinstance(grp["to"], (list, tuple)) and len(grp["to"]) == 2):
                warn.append("%s: move without target 'to', group holds" % name)
                grp["task"] = "halt"
        groups.append(grp)
    missing = [u["id"] for u in own_units(st) if u["kind"] != "ship" and alive(u) and u["id"] not in seen]
    if missing:
        warn.append("not in the plan, holding: %s" % ", ".join(missing))
        groups.append({"name": "no task", "task": "halt", "units": missing, "run": False,
                       "engage_within_m": None, "keep_range_m": None, "waypoints": [],
                       "on_target_lost": "halt", "attack_from": None, "target": None, "implicit": True})
    return groups, warn


# ---------------------------------------------------------------- Computing slots

def default_face(st, center):
    foes = visible_foes(st)
    if foes:
        return centroid(pos(e) for e in foes)
    # no enemy visible: facing away from the own centre of mass, i.e. in marching direction
    mc = centroid(pos(u) for u in own_units(st) if alive(u))
    d = norm(center[0] - mc[0], center[1] - mc[1])
    if d == (0.0, 0.0):
        d = (0.0, 1.0)
    return (center[0] + d[0] * 100.0, center[1] + d[1] * 100.0)


def group_forward(grp, st, center):
    """Facing of a group as a unit vector."""
    face = grp["face"] if grp.get("face") and len(grp["face"]) == 2 else default_face(st, center)
    fwd = norm(face[0] - center[0], face[1] - center[1])
    return fwd if fwd != (0.0, 0.0) else (0.0, 1.0)


def compute_slots(grp, st):
    """Slot (x, z) per unit for a move group. Order chosen so that the paths do not cross."""
    by_id = st["by_id"]
    units = grp["units"]
    if grp["shape"] == "free":
        p = {q["unit"]: (float(q["x"]), float(q["z"])) for q in grp["positions"] if "unit" in q}
        return {u: p[u] for u in units if u in p}
    center = (float(grp["to"][0]), float(grp["to"][1]))
    fwd = group_forward(grp, st, center)
    lat = (-fwd[1], fwd[0])
    if grp["shape"] == "column":
        order = sorted(units, key=lambda u: -((by_id[u]["x"] - center[0]) * fwd[0] + (by_id[u]["z"] - center[1]) * fwd[1]))
        n = len(order)
        return {u: (center[0] + fwd[0] * COLUMN_STEP * ((n - 1) / 2 - k),
                    center[1] + fwd[1] * COLUMN_STEP * ((n - 1) / 2 - k)) for k, u in enumerate(order)}
    order = sorted(units, key=lambda u: (by_id[u]["x"] - center[0]) * lat[0] + (by_id[u]["z"] - center[1]) * lat[1])
    if grp.get("order"):
        # Package S: the units of the given order (left to right) take the places of these units in the sorted line, in
        # that order (the line here runs right to left); the other units keep their places
        want = [u for u in grp["order"] if u in units]
        idx = [k for k, u in enumerate(order) if u in want]
        for k, u in zip(idx, reversed(want)):
            order[k] = u
    widths = [(WSW.width(by_id[u], st) or DEFAULT_WIDTH) for u in order]   # WS1: DP1 order width, else the bridge
    total = sum(widths) + grp["gap"] * (len(order) - 1)
    off = -total / 2
    slots = {}
    for u, w in zip(order, widths):
        c = off + w / 2
        slots[u] = (center[0] + lat[0] * c, center[1] + lat[1] * c)
        off += w + grp["gap"]
    return slots


def resolve_overlaps(groups, st):
    """Pushes a move group back when its slots lie on those of an earlier group.
    2026-11-04: Claude placed cavalry and a second line 20 to 30 m behind a 270 m wide line, right inside it.
    Returns hints for Claude."""
    warn = []
    by_id = st["by_id"]
    done = []
    wall = lambda g: WB1_ON and str(g.get("name") or "").startswith(WB1_WALL)   # WB1: the pike wall never yields
    for g in (sorted(groups, key=lambda g: not wall(g)) if WB1_ON else groups):
        if g["task"] != "move" or not g.get("slots") or g["shape"] == "free":
            if g["task"] == "move" and g.get("slots"):
                done.append(g)
            continue
        fwd = group_forward(g, st, (float(g["to"][0]), float(g["to"][1])))
        lat = (-fwd[1], fwd[0])

        def clash(shift):
            for o in done:
                for uo, po in o["slots"].items():
                    wo = WSW.width(by_id[uo], st) or DEFAULT_WIDTH   # WS1
                    for ug, pg in g["slots"].items():
                        wg = WSW.width(by_id[ug], st) or DEFAULT_WIDTH   # WS1
                        dx, dz = pg[0] - fwd[0] * shift - po[0], pg[1] - fwd[1] * shift - po[1]
                        dl = abs(dx * lat[0] + dz * lat[1])
                        df = abs(dx * fwd[0] + dz * fwd[1])
                        if dl < (wo + wg) / 2 + DEFAULT_GAP and df < LINE_DEPTH_GAP:
                            return o["name"]
            return None

        other = None if wall(g) else clash(0.0)
        if other:
            shift = 0.0
            while clash(shift) and shift < 200.0:
                shift += 5.0
            g["slots"] = {u: (p[0] - fwd[0] * shift, p[1] - fwd[1] * shift) for u, p in g["slots"].items()}
            g["to"] = [g["to"][0] - fwd[0] * shift, g["to"][1] - fwd[1] * shift]
            warn.append("%s: slots lay on those of %s, shifted back by %d m" % (g["name"], other, shift))
        done.append(g)
    return warn


def group_angle(grp, st):
    """Facing angle for all march orders of a group, or None (face the enemy per unit)."""
    if grp["task"] == "move" and grp["shape"] != "free" and grp.get("to"):
        center = (float(grp["to"][0]), float(grp["to"][1]))
        f = group_forward(grp, st, center)
        return bearing_of(f[0], f[1])
    if grp["task"] == "move" and grp.get("face") and len(grp["face"]) == 2 and grp.get("slots"):
        c = centroid(grp["slots"].values())
        return bearing_towards(c, grp["face"])
    return None


def facing_of(target, st, exclude=()):
    """Facing of the target, estimated: towards the nearest own unit, not counting the attacking group
    (otherwise the target always faces the cavalry that flank it). bearing is not calibrated yet."""
    mine = [u for u in own_units(st) if alive(u) and u["kind"] != "ship" and u["id"] not in exclude]
    if not mine:
        mine = [u for u in own_units(st) if alive(u) and u["kind"] != "ship"]
    if not mine:
        return (0.0, -1.0)
    near = min(mine, key=lambda a: dist(pos(a), pos(target)))
    return norm(near["x"] - target["x"], near["z"] - target["z"])


def same_job(old_g, new_g):
    """Same task for a unit: then its memory stays (phase while flanking, time limit)."""
    if old_g is None:
        return False
    for k in ("task", "target", "attack_from", "keep_range_m", "engage_within_m", "cycle"):
        if old_g.get(k) != new_g.get(k):
            return False
    return True


# ---------------------------------------------------------------- Executor

class Executor:
    def __init__(self):
        self.groups = []
        self.intent = ""
        self.warnings = []
        self.plan_tick = None
        self.mem = {}       # id -> memory per unit for this plan
        self.last = {}      # id -> last order sent
        self.sent = {}      # id -> tick of the last order sent
        self.track = {}     # id -> (tick, x, z) at the start of the current march order
        self.status = {}    # id -> short text for the situation report and display
        self.stuck = set()
        self._foe_pos = {}
        self._veh_pos = {}       # XB1 21.12.: own vehicle i -> (x, z) of this tick (occupy resend)
        self._foe_rout = set()   # PU2 fix 15.12. (c): routing enemy ids of this tick
        self.pu2_closed = False  # PU2 fix 15.12. (c): set each tick by twai_pursuit2.engine_step
        self.speeds = {}    # id -> [speed_run, speed_charge] from the tactician (Z15b)
        self.pj1 = TF.ThrowFirst()   # PJ1: remembers throwers per battle
        self.pj2 = PN.PilaNow()   # PJ2: throw target per unit
        self.sk1 = SK.SkirmCav()   # SK1: skirmishing missile cavalry per battle
        self.mm1 = MM.MeleeMode()   # MM1: riders TWAI put into melee mode per battle
        self.drift = {}     # id -> [closest distance to the order target since it was sent, tick of the last drift resend, point]
        self.drift_msgs = []   # one text per resent unit of this tick (the commander logs them as one line)
        self.walk = {}      # id -> current street knot of a unit that walks the street net (twai_route.lead, RT fix 09.12.)

    # --- take over the plan
    def set_plan(self, plan, st):
        groups, warn = normalize_plan(plan, st)
        if plan.get("speeds") is not None:
            self.speeds = dict(plan["speeds"])
        self.intent = str(plan.get("intent") or "")
        self.warnings = warn
        self.plan_tick = st["tick"]
        old = self.mem
        self.mem = {}
        for g in groups:
            if g["task"] == "move":
                g["slots"] = compute_slots(g, st)
        warn += resolve_overlaps(groups, st)
        for g in groups:
            if g["task"] == "move":
                center = centroid(g["slots"].values()) if g["slots"] else None
                for uid in g["units"]:
                    slot = g["slots"].get(uid)
                    if slot is None:
                        u = st["by_id"][uid]
                        self.mem[uid] = {"home": pos(u), "route": []}
                        continue
                    off = (slot[0] - center[0], slot[1] - center[1])
                    route = [(w[0] + off[0], w[1] + off[1]) for w in g["waypoints"]] + [slot]
                    self.mem[uid] = {"home": slot, "route": route}
            else:
                for uid in g["units"]:
                    self.mem[uid] = {"home": pos(st["by_id"][uid]), "route": []}
            g["angle"] = group_angle(g, st)
            for uid in g["units"]:
                prev = old.get(uid)
                if prev is not None and same_job(prev.get("group"), g):
                    keep = {k: prev.get(k) for k in ("target", "phase", "since", "engaged", "retreat",
                                                     "cyc", "contact", "runup", "out", "out_since",
                                                     "detour_for", "detour_t0")}
                    if g["task"] == "halt" and prev.get("home"):
                        keep["home"] = prev["home"]   # hold the same spot, do not wander
                    if FR.FR1M_ON:   # FR1m: FR1's walk round and FR2's latch outlive a new plan with the same job
                        keep.update({k: prev[k] for k in FR.MEM_KEYS if k in prev})
                    self.mem[uid].update(keep)
                    self.mem[uid]["group"] = g
                else:
                    self.mem[uid].update({"group": g, "target": g.get("target"), "phase": None,
                                          "since": st["tick"], "engaged": None, "retreat": False})
        self.groups = groups
        return warn

    # --- one step
    def step(self, st):
        """Returns {id: order} for all own land units. Orders: ('move', x, z, 'run'|'walk', angle),
        ('attack', target, 'melee'|'fire'|None), ('halt', x, z, angle), ('release',),
        ('attack_building', k, 'run'|'walk') (Z13s)."""
        orders = {}
        foes = visible_foes(st)
        self.status = {}
        for u in own_units(st):
            uid = u["id"]
            if u["kind"] == "ship":
                continue
            if not alive(u):
                orders[uid] = ("keep",) if ROUTKEEP_ON and u["routing"] and (u.get("men") or 0) > 0 else ("release",)   # RK1
                self.status[uid] = "routing" if u["routing"] else "destroyed"
                continue
            m = self.mem.get(uid)
            if m is None:
                continue  # no plan yet: stays with the game AI
            o = self.sk1.order(self, u, m, foes, st) if SK.SK1_ON else None   # SK1: skirmish + one fire attack
            if o is not None:   # no kiting, PA1, PJ1/PJ2 or resend while the game skirmishes
                orders[uid] = o
                continue
            orders[uid] = self.unit_order(u, m, foes, st)
            if DP.DP1_ON:   # DP1: the st["dp1_width"] width in facing moves and halts (none in sieges)
                orders[uid] = DP.apply(u, orders[uid], st)
            if TF.PJ1_ON:   # PJ1: throw mode while ammo lasts, one melee resend when it is spent
                orders[uid] = self.pj1.adjust(u, m.get("group") or {}, orders[uid], st, CYCLE_CONTACT)
                if PN.PJ2_ON:   # PJ2: fire at any enemy in range, the unit's order again when spent or out of range
                    orders[uid] = self.pj2.adjust(self, u, m, orders[uid], st)
                if uid not in self.pj2.active:
                    self.status[uid] = self.status.get(uid, "") + self.pj1.status(u)
        self.update_stuck(st, orders)
        return orders

    @staticmethod
    def face_foe(here, foes):
        """Facing angle towards the centre of mass of the nearest enemies."""
        if not foes:
            return None
        near = sorted(foes, key=lambda e: dist(here, pos(e)))[:3]
        return bearing_towards(here, centroid(pos(e) for e in near))

    def unit_order(self, u, m, foes, st):
        g = m["group"]
        uid = u["id"]
        gait = "run" if g["run"] or (g["task"] == "move" and uid in (g.get("rn1b") or ())) else "walk"   # RN1b per unit
        here = pos(u)
        nearest = min(foes, key=lambda e: dist(here, pos(e))) if foes else None

        if g["task"] == "release":
            self.status[uid] = "game AI"
            return ("release",)

        if g["task"] == "assault":
            self.status[uid] = "assaults building %d" % g["building"]
            # Z13z4 (owner G13w3: a gate burns only with melee attack selected; with fire mode the order does
            # nothing): foot and cavalry assault in melee mode (bridge Z13z4 sets uc:melee(true) first)
            mel = "melee" if (u.get("kind") in ("inf", "ranged", "cav") or g.get("melee")) else None
            bk, bat = g["building"], g.get("at")
            if WS.WSH1_ON:   # WSH1: a wall piece the game lists under another number goes out under it, with its spot and name
                bk, bat = WS.out(bk, bat)
            if bat:   # WSC1: a wall piece goes with its spot and name (twai_wallkey)
                return ("attack_building", bk, gait, mel, tuple(bat))
            return ("attack_building", bk, gait, "melee") if mel else ("attack_building", bk, gait)

        if g["task"] == "occupy":
            self.status[uid] = "takes over siege vehicle %d" % g["vehicle"]
            return ("occupy", g["vehicle"], gait)

        if g["task"] == "withdraw":
            if g.get("waf1"):   # WAF1: first the run away from his units (twai_withdrawaway), the withdraw line follows
                self.status[uid] = "moves away from the enemy before it withdraws (WAF1)"
                return ("move", float(g["waf1"][0]), float(g["waf1"][1]), "run")
            if (ROUT_ON or g.get("force")) and "rout" in (st.get("caps") or ()):
                self.status[uid] = "flees from the battlefield (rout%s)" % ("" if ROUT_ON else ", withdraw not obeyed")
                return ("rout",)
            self.status[uid] = "withdraws from the battlefield"
            return ("withdraw",)

        if g["task"] == "keep":
            # Z13y: no order at all (a unit docked on the wall by occupy_zone keeps every man in his slot)
            self.status[uid] = "keeps its place"
            return ("keep",)

        if g["task"] == "zone":
            to = g["to"]
            self.status[uid] = "onto the wall section at (%.0f, %.0f)" % (float(to[0]), float(to[1]))
            return ("zone", float(to[0]), float(to[1]), gait)

        if g["task"] == "defend":
            to = g["to"]
            self.status[uid] = "game AI defends (%.0f, %.0f)" % (float(to[0]), float(to[1]))
            return ("defend", float(to[0]), float(to[1]), float(g.get("radius") or 40.0))

        # Reflex keep_range_m: retreat, except in a melee attack or when surrounded
        kr = g.get("keep_range_m")
        melee_attack = g["task"] == "attack" and u["kind"] != "ranged" and not (u["kind"] == "cav" and kr)
        dry = ZR.dry_hold(self, u, g, nearest, kr) if kr and not melee_attack else None   # ZR1 fix 09.12.
        if dry is not None:   # a dry foot missile on a shoot order holds (no walk in, no B5 evade loop)
            return dry
        if kr and nearest and not melee_attack:
            dn = dist(here, pos(nearest))
            catcher = self.catcher_near(u, foes) if (dn < kr or m["retreat"]) else None
            if ZR.ZR2_ON and catcher is not None:   # ZR2: the ladder's Z15b row decides (riders 60 m, foot 30/20 m, H)
                catcher = ZR.verdict(self, st, u, catcher, "fight")   # None: a foot missile runs (B5, m["retreat"])
            if catcher is not None:
                # Z15b (G15): javelin cavalry turned away from shock cavalry 1 s before contact and was hit in the back.
                # Who cannot outrun the charge turns and fights it (cavalry in melee, missiles shoot it).
                m["retreat"] = False
                self.status[uid] = "turns to fight %s (it charges faster than we run)" % catcher["id"]
                if ZR.ZR1_ON:   # ZR1: the Z15b row (60 m) to the ladder, log only
                    ZR.rec(self, st, uid, "Z15b", "fight", catcher["id"], NO_EVADE_M)
                return ("attack", catcher["id"], "melee" if u["kind"] == "cav" and CAV_MELEE else None)
            if dn < kr or (m["retreat"] and dn < kr + KEEP_RANGE_EXTRA - 5):
                close = [e for e in foes if dist(here, pos(e)) < kr + KEEP_RANGE_EXTRA]
                away = [norm(u["x"] - e["x"], u["z"] - e["z"]) for e in close]
                vx, vz = sum(a[0] for a in away), sum(a[1] for a in away)
                if math.hypot(vx, vz) >= 0.5 * len(away):  # not surrounded
                    d = norm(vx, vz)
                    # 2026-11-04: slingers fled up to 330 m behind the army. Now a leash: up to EVADE_LEASH
                    # from the army freely away from the enemy. Further only as long as the pursuer himself is far from the army
                    # (he is lured away, that helps), but never beyond EVADE_BAIT_MAX. Otherwise towards the army.
                    army = [a for a in own_units(st) if alive(a) and a["kind"] in ("inf", "other")
                            and a["id"] != uid]
                    if army:
                        ac = centroid(pos(a) for a in army)
                        far = dist(here, ac)
                        bait = dist(pos(nearest), ac) > EVADE_LEASH
                        if far > EVADE_BAIT_MAX or (far > EVADE_LEASH and not bait):
                            h = norm(ac[0] - here[0], ac[1] - here[1])
                            b = norm(d[0] + 2 * h[0], d[1] + 2 * h[1])
                            if b != (0.0, 0.0) and b[0] * d[0] + b[1] * d[1] > -0.2:
                                d = b
                        elif far > EVADE_LEASH:
                            self.status[uid] = "lures %s away" % nearest["id"]
                    step = kr + KEEP_RANGE_EXTRA - dn + 10
                    m["retreat"] = True
                    if not self.status.get(uid, "").startswith("lures"):
                        self.status[uid] = "evades %s" % nearest["id"]
                    if ZR.ZR1_ON:   # ZR1: B5 evade logged (A6), log only
                        ZR.rec(self, st, uid, "B5", "evade", nearest["id"])
                    return ("move", u["x"] + d[0] * step, u["z"] + d[1] * step, "run",
                            bearing_of(-d[0], -d[1]))   # backwards, facing the enemy
            m["retreat"] = False

        # Reflex engage_within_m: with move and halt, defend the own slot
        ew = g.get("engage_within_m")
        if ew and g["task"] in ("move", "halt") and foes:
            home = m["home"]
            cur = st["by_id"].get(m["engaged"] or "")
            if cur and alive(cur) and cur["visible"] is not False and dist(home, pos(cur)) < ew + ENGAGE_RELEASE and PA.may_engage(u, cur, st):
                self.status[uid] = "defends slot against %s" % cur["id"]
                if ZR.ZR1_ON:   # ZR1: B7 own slot defence logged (A6), log only
                    ZR.rec(self, st, uid, "B7", "defend", cur["id"])
                return ("attack", cur["id"], self.attack_mode(u, g))
            close = [e for e in foes if dist(home, pos(e)) < ew and PA.may_engage(u, e, st)]
            if close:
                t = min(close, key=lambda e: dist(home, pos(e)))
                m["engaged"] = t["id"]
                self.status[uid] = "defends slot against %s" % t["id"]
                if ZR.ZR1_ON:   # ZR1: B7 own slot defence logged (A6), log only
                    ZR.rec(self, st, uid, "B7", "defend", t["id"])
                return ("attack", t["id"], self.attack_mode(u, g))
            m["engaged"] = None

        if g["task"] == "attack":
            return self.attack_order(u, m, foes, st, gait)

        if g["task"] == "halt" and g.get("pure"):
            # Z13y: the bridge's own halt (unitcontroller:halt): takes control and stops the unit where it stands, without a
            # march order that would pull a docked unit out of its wall slots
            self.status[uid] = "holds (halt)"
            return ("halt",)
        if g["task"] == "halt" and g.get("free_form"):
            # Z13u: point only (goto_location without facing and width): the game docks a unit on the wall walkway itself
            self.status[uid] = "holds"
            return ("halt", m["home"][0], m["home"][1], None, None)
        if g["task"] == "halt":
            self.status[uid] = "holds"
            fc = g.get("face")
            if fc and len(fc) == 2:
                angle = bearing_towards(m["home"], (float(fc[0]), float(fc[1])))   # fixed facing (units on the wall)
            else:
                angle = FFL.face(u, st, self.face_foe(m["home"], foes), self.status)   # FA1: flank or rear threat
            if HALT_AS_MOVE:
                return ("halt", m["home"][0], m["home"][1], angle, self.order_width(g))
            return ("halt",)

        # move: over the waypoints to the slot
        route = m["route"]
        while len(route) > 1 and dist(here, route[0]) < WAYPOINT_REACHED:
            route.pop(0)
        if not route:
            self.status[uid] = "holds (no slot)"
            return ("halt", m["home"][0], m["home"][1], self.face_foe(m["home"], foes))
        tgt = route[0]
        if len(route) == 1 and dist(here, tgt) < WSW.reach(g, SLOT_REACHED):   # WS1: a wall member within 4 m
            self.status[uid] = "on slot"
        else:
            self.status[uid] = "marching" + (" (waypoint)" if len(route) > 1 else " to the slot")
        if g.get("free_form"):
            # Z13u: point only (see halt): G13r, the player's units took 5-13 m on the walkway by themselves, TWAI's with a
            # fixed width kept 21-45 m
            return ("move", tgt[0], tgt[1], gait, None, None)
        angle = g.get("angle")
        if angle is None:
            angle = self.face_foe(tgt, foes)
        if len(route) == 1 and dist(here, tgt) < SLOT_REACHED:
            angle = FFL.face(u, st, angle, self.status)   # FA1: on its slot, faces a flank or rear threat
        return PA.move(self, u, m, tgt, foes, st, gait) or (   # PA1: round unit blocks to the waypoint or slot
            "move", tgt[0], tgt[1], gait, angle, self.order_width(g))

    @staticmethod
    def order_width(g):
        """Z13a: width in metres for the facing order (goto_location_angle_width), or None = the bridge keeps the unit's
        current width. Only meaningful with a facing; the tactician sets it for units on the wall."""
        w = g.get("width")
        try:
            w = float(w)
        except (TypeError, ValueError):
            return None
        return w if w > 0 else None

    def catches_us(self, u, e):
        """Z15b: enemy cavalry e charges at least as fast as u runs (data from the tactician; unknown = False)."""
        if e.get("kind") != "cav":
            return False
        su, se = self.speeds.get(u["id"]), self.speeds.get(e["id"])
        if not su or not se or not su[0] or not se[1]:
            return False
        return se[1] >= su[0]

    def catcher_near(self, u, foes, radius=NO_EVADE_M):
        here = pos(u)
        c = [e for e in foes if dist(here, pos(e)) < radius and self.catches_us(u, e)]
        return min(c, key=lambda e: dist(here, pos(e))) if c else None

    @staticmethod
    def attack_mode(u, g):
        """Fighting mode for the bridge: cavalry in melee, unless the group is to keep its distance."""
        if u["kind"] == "ranged" and g.get("melee"):
            # L4c (session 20261111_005834): archer elephants/chariots count as ranged (range 180 m); with the group
            # flag melee (twai_large.melee_groups) they charge instead of shooting from where they stand
            return "melee"
        if u["kind"] == "ranged" and not g.get("melee"):
            # Z13z4: an assault in melee mode (ram, burning a gate) leaves the bridge's melee mode on: missile foot gets
            # fire mode back with every attack order
            return "fire"
        if u["kind"] != "cav" or not CAV_MELEE:
            return None
        return "fire" if g.get("keep_range_m") else "melee"

    def attack_order(self, u, m, foes, st, gait):
        uid = u["id"]
        g = m["group"]
        t = st["by_id"].get(m["target"] or "")
        chase = g.get("pursue") and t is not None and t["men"] > 0 and t["routing"]
        if t is None or (not alive(t) and not chase) or t["visible"] is False:
            pool = PK.no_front(u, SPG.no_front(u, foes, st) if SPG.SP1_ON else foes, st) if foes else []   # PK1
            pool = SWT.pool(u, pool, st)   # SW1: a plain spear is not retargeted onto a threat it waits for
            if g["on_target_lost"] == "nearest" and pool:   # PK1: foot skips pike fronts, only pikes left: halt
                t = min(pool, key=lambda e: dist(pos(u), pos(e)))
                m["target"] = t["id"]
                m["phase"] = None
                m["since"] = st["tick"]
                if ZR.ZR1_ON:   # ZR1: B8 retarget logged (A6), log only
                    ZR.rec(self, st, uid, "B8", "retarget", t["id"])
            else:
                self.status[uid] = "target lost, holds"
                if ZR.ZR1_ON:   # ZR1: B8 hold logged (A6), log only
                    ZR.rec(self, st, uid, "B8", "hold")
                return ("halt", u["x"], u["z"], self.face_foe(pos(u), foes))
        direct = GUARD_DIRECT and str(g.get("name") or "").startswith("Guard general")   # helps the general: straight in
        fl = None if direct else FL.gate(self, u, m, t, foes, st, g)   # FL1: free target or phalanx mover: frontal or wait
        if fl is not None and fl != "frontal":
            return fl
        fr = None if direct or fl else FR.order(self, u, m, t, foes, st, gait)   # FR1: pikes and phalanx: walk round first
        if fr == "go":
            m["phase"] = "charge"
        elif fr is not None:
            return fr
        o = HS.rear_way(self, u, m, t, foes, st, g) if HS.HS1_REAR_WAY_ON and not direct else None   # HS1 fix: no front charge
        if o is not None:
            return o
        if g.get("attack_from") and m["phase"] != "charge" and not direct and not fl:
            p = self.flank_point(u, t, g["attack_from"], m, st)
            if p is not None:
                self.status[uid] = "flanks %s (%s)" % (t["id"], "flank" if g["attack_from"] == "flank" else "rear")
                return PA.via(self, u, m, p, t, foes, st, gait) or ("move", p[0], p[1], gait, bearing_towards(p, pos(t)))
            m["phase"] = "charge"
        o = MSH.approach(self, u, m, t, foes, st, gait) if MSH.MSH1_ON and not direct else None   # MSH1: half range
        if o is not None:
            return o
        p = None if direct else FL.route(self, u, m, t, foes, st) if fl else self.path_detour(u, t, foes, m, st)
        if p is not None:
            return ("move", p[0], p[1], PA.gait(u, gait, st), bearing_towards(p, pos(t)))   # PA1: foot keeps its gait
        if u["kind"] == "cav" and g.get("cycle") is not False and not g.get("keep_range_m") \
                and MCV.exec_cycle(u, t, st):   # MCAV1: melee cavalry stays in the melee (SP2 spears keep 5 s)
            o = self.cycle_order(u, m, t, st)
            if o is not None:
                return o
        if not self.status.get(uid, "").startswith("stays in melee"):
            self.status[uid] = "attacks %s" % t["id"]
        o = SPG.guard(u, m, t, foes, st, g, self.status) if SPG.SP1_ON else None   # SP1: spear front, spear block
        o = o or (None if fl else CSP.guard(self, u, m, t, foes, st, g))   # SP2: no flank charge while the spears are not in melee
        return o or ("attack", t["id"], self.attack_mode(u, g))

    def path_detour(self, u, t, foes, m, st):
        """Z13z8 (PATH_CHECK): detour point for an attack of cavalry or the general, or None (attack straight). (1) An
        enemy unit other than the target stands on the straight line to the target (its half width plus PATH_CLEAR_M):
        a point PATH_DETOUR_M beside it, on the side the line passes. (2) The target carries spears or pikes, does not
        rout and faces us (within PATH_SPEAR_FRONT_DEG of its bearing): a point at its side. At most PATH_DETOUR_MAX_S
        seconds of detours per target, then the attack goes straight."""
        if PA.active(st):   # PA1 (field): all units, own and enemy blocks, never straight through (own spot = hold)
            return PA.attack_point(self, u, m, t, foes, st)
        if not PATH_CHECK or not (u["kind"] == "cav" or u.get("general")):
            return None
        here, tp = pos(u), pos(t)
        d = dist(here, tp)
        if d < PATH_MIN_M:
            return None
        if m.get("detour_for") != t["id"]:
            m["detour_for"], m["detour_t0"] = t["id"], st["tick"]
        if st["tick"] - (m.get("detour_t0") or st["tick"]) > PATH_DETOUR_MAX_S:
            return None
        dx, dz = (tp[0] - here[0]) / d, (tp[1] - here[1]) / d
        best = None
        for e in foes:
            if e["id"] == t["id"] or not alive(e) or TRIP.rt(e, "T01-167", "twai_exec.Executor.path_detour") or e.get("visible") is False:
                continue
            rx, rz = e["x"] - here[0], e["z"] - here[1]
            along = rx * dx + rz * dz
            if along < 0.05 * d or along > d - 15.0:
                continue
            cross = dx * rz - dz * rx            # > 0: the blocker lies left of the line
            half = 0.5 * float(e.get("width") or 30.0)
            clear = PATH_SPEAR_CLEAR_M if e.get("spear") else PATH_CLEAR_M
            if abs(cross) < half + clear and (best is None or along < best[0]):
                best = (along, e, cross, half)
        if best is not None:
            _along, e, cross, half = best
            side = -1.0 if cross > 0 else 1.0    # pass on the other side of the blocker
            nx, nz = -dz, dx                     # left normal of the line
            dm = PATH_SPEAR_DETOUR_M if e.get("spear") else PATH_DETOUR_M
            p = (e["x"] + side * nx * (half + dm), e["z"] + side * nz * (half + dm))
            if dist(here, p) < WAYPOINT_REACHED:
                return None
            self.status[u["id"]] = "goes round %s on the way to %s (it stands in the way)" % (e["id"], t["id"])
            return p
        b = t.get("bearing")
        if t.get("spear") and not t.get("routing") and b is not None:
            fx, fz = math.sin(math.radians(b)), math.cos(math.radians(b))
            to_me = norm(here[0] - tp[0], here[1] - tp[1])
            cosang = max(-1.0, min(1.0, fx * to_me[0] + fz * to_me[1]))
            if math.degrees(math.acos(cosang)) < PATH_SPEAR_FRONT_DEG:
                lx, lz = -fz, fx
                side = 1.0 if (lx * to_me[0] + lz * to_me[1]) >= 0 else -1.0
                half = 0.5 * float(t.get("width") or 30.0)
                p = (tp[0] + side * lx * (half + PATH_DETOUR_M), tp[1] + side * lz * (half + PATH_DETOUR_M))
                if dist(here, p) < WAYPOINT_REACHED:
                    return None
                self.status[u["id"]] = "goes round to the side of %s (spears face us)" % t["id"]
                return p
        return None

    def cycle_order(self, u, m, t, st):
        """Repeated cavalry attacks without Claude: ride in, fight CYCLE_MELEE s, go CYCLE_BACK m back on the
        run-up path, ride in again. Until the target flees or Claude orders something else. None = attack."""
        here, tp, now = pos(u), pos(t), st["tick"]
        catcher = self.catcher_near(u, visible_foes(st), NO_EVADE_M + 20)
        if ZR.ZR2_ON and catcher is not None:   # ZR2: the ladder's Z15b row decides (riders keep 80 m, H)
            catcher = ZR.verdict(self, st, u, catcher, "stay")   # m["cyc"] below follows the verdict
        if m.get("cyc") == "out" and catcher is not None:
            m["cyc"], m["contact"], m["runup"] = None, None, here   # Z15b: do not show the back to faster cavalry
            if ZR.ZR1_ON:   # ZR1: the Z15b row (80 m cycle) to the ladder, log only
                ZR.rec(self, st, u["id"], "Z15b", "stay", catcher["id"], NO_EVADE_M + 20)
        if m.get("cyc") == "out":
            out = m["out"]
            reached = dist(here, out) < WAYPOINT_REACHED or now - m["out_since"] > CYCLE_OUT_MAX
            if reached and not RCH.ready(m["out_since"], now):   # RCH1: waits at the out point for the charge bonus
                RCH.queue(self, u["id"], m["out_since"], now, "at its out point")
                self.status[u["id"]] = "waits at the out point for the charge bonus (%d s)" % RCH.wait_left(m["out_since"], now)
                return ("move", out[0], out[1], "run", bearing_towards(out, tp))
            if reached:
                m["cyc"], m["contact"], m["runup"] = None, None, here
            else:
                self.status[u["id"]] = "pulls back to %s for a new run-up" % t["id"]
                return ("move", out[0], out[1], "run", bearing_towards(out, tp))
        d, lim = dist(here, tp), CSP.melee_s(t, st, CYCLE_MELEE)   # SP2: 5 s on spears or pikes
        if d > CYCLE_RUNUP:
            m["runup"] = here
            m["contact"] = None
        elif d < CYCLE_CONTACT:
            if m.get("contact") is None:
                m["contact"] = now
            elif now - m["contact"] >= lim and catcher is not None:
                self.status[u["id"]] = "stays in melee with %s (%s would catch it on the way out)" % (t["id"], catcher["id"])
                if ZR.ZR1_ON:   # ZR1: the Z15b row (80 m cycle) to the ladder, log only
                    ZR.rec(self, st, u["id"], "Z15b", "stay", catcher["id"], NO_EVADE_M + 20)
                return None
            elif now - m["contact"] >= lim:
                ref = m.get("runup")
                if ref is None or dist(ref, tp) < 1.0:
                    mine = [a for a in own_units(st) if alive(a) and a["id"] != u["id"]]
                    ref = centroid(pos(a) for a in mine) if mine else (here[0], here[1] - 1.0)
                back = norm(ref[0] - tp[0], ref[1] - tp[1])
                m["out"] = (tp[0] + back[0] * CYCLE_BACK, tp[1] + back[1] * CYCLE_BACK)
                m["cyc"], m["out_since"] = "out", now
                self.status[u["id"]] = "pulls back to %s for a new run-up" % t["id"]
                return ("move", m["out"][0], m["out"][1], "run", bearing_towards(m["out"], tp))
        self.status[u["id"]] = "attacks %s (run-up %s)" % (t["id"], "running" if m.get("contact") is None else "in melee")
        return None

    def flank_point(self, u, t, how, m, st):
        """HS1 fix 15.12. (session 20261215_083702): the run-up point of _flank_point, moved out of a house in a village
        (twai_hammerside.open_point; the old point when no open one exists or the model is not published)."""
        p = Executor._flank_point(self, u, t, how, m, st)   # also called unbound (self None) by tests
        if p is None or not HS.HS1_HOUSE_ON:
            return p
        q = HS.open_point(st, t, u, p)
        return q if q is not None else p

    def _flank_point(self, u, t, how, m, st):
        """Run-up point beside or behind the target. None if the attack is to happen now."""
        if MSH.MSH1_ON and MSH.shooter(u, m.get("group") or {}):   # MSH1: shooters go to an open shield arc
            return MSH.flank_point(self, u, t, m, st)
        here, tp = pos(u), pos(t)
        if dist(here, tp) > FLANK_TIMER_FROM:
            m["since"] = st["tick"]  # the time limit only counts near the target
        if dist(here, tp) < FLANK_CONTACT or st["tick"] - m["since"] > FLANK_TIMEOUT:
            return None
        f = facing_of(t, st, exclude=m["group"]["units"])
        lat = (-f[1], f[0])
        rel = (here[0] - tp[0], here[1] - tp[1])
        side = 1 if rel[0] * lat[0] + rel[1] * lat[1] >= 0 else -1
        side = OS.flank_side(st, t, u, m["group"]["units"], lat, side)   # OS1: the side free of own units
        flank = (tp[0] + lat[0] * side * FLANK_OFFSET, tp[1] + lat[1] * side * FLANK_OFFSET)
        if how == "rear":
            rear = (tp[0] - f[0] * FLANK_OFFSET, tp[1] - f[1] * FLANK_OFFSET)
            in_front = rel[0] * f[0] + rel[1] * f[1] > 0
            if m["phase"] != "rear" and in_front and dist(here, flank) > FLANK_REACHED:
                m["phase"] = "around"
                return flank
            m["phase"] = "rear"
            return None if dist(here, rear) < FLANK_REACHED else rear
        return None if dist(here, flank) < FLANK_REACHED else flank

    # --- stuck units for the situation report
    def update_stuck(self, st, orders):
        self.stuck = set()
        for uid, o in orders.items():
            u = st["by_id"][uid]
            if o[0] != "move":
                self.track.pop(uid, None)
                continue
            tr = self.track.get(uid)
            if tr is None or dist((tr[3], tr[4]), (o[1], o[2])) > RESEND_MOVE:
                self.track[uid] = (st["tick"], u["x"], u["z"], o[1], o[2])
                continue
            if st["tick"] - tr[0] >= STUCK_REPORT_TICKS:
                if dist((tr[1], tr[2]), pos(u)) < STUCK_REPORT_DIST and dist(pos(u), (o[1], o[2])) > SLOT_REACHED:
                    self.stuck.add(uid)
                self.track[uid] = (st["tick"], u["x"], u["z"], o[1], o[2])

    # --- send changed orders only
    def changed(self, uid, o, u, tick):
        if o[0] == "keep":
            return False
        prev = self.last.get(uid)
        if prev is None:
            return o[0] != "release"
        if prev[0] != o[0]:
            return True
        if E503R_DRIFT_ON and u and self.drifting(uid, o, u, tick):
            return True
        if u and not u["moving"] and tick - self.sent.get(uid, tick) >= STUCK_TICKS:
            if o[0] == "move" and math.hypot(u["x"] - o[1], u["z"] - o[2]) > 15:
                return True
            if o[0] == "attack" and o[1] in self._foe_pos and dist(pos(u), self._foe_pos[o[1]]) > ATTACK_STUCK:
                return True
        if o[0] == "move" and GE.resend((self.mem.get(uid) or {}).get("group"), prev, o):
            return True   # GE1: an escape leg of the general goes out even when it moved less than RESEND_MOVE
        if o[0] == "move" and WSW.resend(self.mem.get(uid), prev, o):
            return True   # WS1: a wall slot that moved more than 3 m goes out again
        if o[0] == "move" and getattr(sys.modules.get("twai_landing"), "busy_send", lambda *a: False)(uid, o, prev):
            return True   # LND1 fix 12.12. (3): the busy run leg (6 m) goes out during the planner window
        if o[0] == "move":
            return (math.hypot(prev[1] - o[1], prev[2] - o[2]) > RESEND_MOVE or prev[3] != o[3]
                    or angle_diff(_get(prev, 4), _get(o, 4)) > RESEND_ANGLE
                    or width_changed(_get(prev, 5), _get(o, 5)))
        if o[0] == "halt":
            if len(o) > 1 and len(prev) < 3:
                return True   # Fix 22.11. (E901 IndexError): a pure halt before, a halt with a place now
            return len(o) > 1 and (math.hypot(prev[1] - o[1], prev[2] - o[2]) > RESEND_MOVE
                                   or angle_diff(_get(prev, 3), _get(o, 3)) > RESEND_ANGLE
                                   or width_changed(_get(prev, 4), _get(o, 4)))
        if o[0] == "attack":
            return prev[1] != o[1] or _get(prev, 2) != _get(o, 2)
        if o[0] == "zone":
            if math.hypot(prev[1] - o[1], prev[2] - o[2]) > RESEND_MOVE or prev[3] != o[3]:
                return True
            return bool(u and not u["moving"] and tick - self.sent.get(uid, tick) >= ZONE_RESEND_TICKS
                        and math.hypot(u["x"] - o[1], u["z"] - o[2]) > ZONE_RESEND_M)
        if o[0] == "defend":
            return math.hypot(prev[1] - o[1], prev[2] - o[2]) > RESEND_MOVE or abs(prev[3] - o[3]) > 5.0
        if o[0] == "occupy":
            # Z13x: again only to a unit that stands still (it did not get to the vehicle)
            vp = getattr(self, "_veh_pos", {}).get(o[1])   # XB1 21.12.: not while it stands at its vehicle (boarding)
            return prev[1] != o[1] or bool(u and not u["moving"] and tick - self.sent.get(uid, tick) >= STUCK_TICKS
                                           and not (vp and math.hypot(u["x"] - vp[0], u["z"] - vp[1]) <= OCCUPY_NEAR_M))
        if o[0] == "attack_building":
            if prev[1] != o[1] or prev[2] != o[2]:
                return True
            m = self.mem.get(uid) or {}
            bp = (m.get("group") or {}).get("building_pos")
            return bool(u and bp and not u["moving"] and tick - self.sent.get(uid, tick) >= STUCK_TICKS
                        and math.hypot(u["x"] - bp[0], u["z"] - bp[1]) > ASSAULT_RESEND_M)
        return False

    def drifting(self, uid, o, u, tick):
        """E503R drift fix 09.12.: the order is unchanged but the unit walks away from its target (the distance grew by
        more than EXE_DRIFT_M over the closest one since the order), not in melee, not routing, not a ship: True once per
        EXE_DRIFT_GAP_S. The game AI took units over without a word (village heap): the order goes out again."""
        if o[0] not in ("move", "attack") or u.get("kind") == "ship" or u.get("routing"):
            return False
        tp = (o[1], o[2]) if o[0] == "move" else self._foe_pos.get(o[1])
        tp = self.walk.get(uid, tp)   # RT fix 09.12.: a street walk is measured against its current knot, not the end
        if tp is None:
            return False
        d = dist(pos(u), tp)
        dr = self.drift.get(uid)
        if dr is None or (uid in self.walk and dist(dr[2], tp) > 1.0):   # RT fix 09.12.: the next knot, a new record
            self.drift[uid] = [d, tick, tp]
            return False
        dr[0] = min(dr[0], d)
        if d - dr[0] <= EXE_DRIFT_M or tick - dr[1] < EXE_DRIFT_GAP_S:
            return False
        rf = EXE_DRIFT_ROUT_ON and self.pu2_closed and (u.get("kind") == "cav" or u.get("general"))   # PU2 fix 15.12. (c)
        if any(dist(pos(u), p) < EXE_DRIFT_MELEE_M for k, p in self._foe_pos.items() if not (rf and k in self._foe_rout)):
            return False
        self.drift[uid] = [d, tick, tp]
        self.drift_msgs.append("%s %.0f m from (%.0f, %.0f) after %.0f m" % (uid, d, tp[0], tp[1], d - dr[0]))
        return True

    def resend_all(self, tac, st, orders):
        """E503R drift fix 09.12.: the tick after a ship hand-over or release line every own land unit with an order gets
        it again once (units the game AI took over). Returns the number of units."""
        t = getattr(tac, "resend_at", None)
        if not E503R_DRIFT_ON or t is None or st["tick"] < t:
            return 0
        tac.resend_at = None
        n = 0
        for uid, o in orders.items():
            if o[0] not in ("keep", "release") and self.last.pop(uid, None) is not None:
                n += 1
        return n

    def forget(self, lines):
        """E503R: the orders file with these lines was not written: forget them as sent, so the same orders go out
        again next tick. Returns the number of units forgotten."""
        keys = {str(k): k for k in self.last}
        n = 0
        for line in lines or ():
            if not line.startswith("o="):
                continue
            k = keys.get(line[2:].split(",", 1)[0])
            if k is not None and self.last.pop(k, None) is not None:
                n += 1
        return n

    def order_lines(self, st, orders):
        """Order lines for twai_orders.txt, only for changed orders. Remembers what was sent."""
        self._foe_pos = {u["id"]: pos(u) for u in st["units"] if u["side"] == "E"}
        self._veh_pos = {i: (v["x"], v["z"]) for i, v in (st.get("vehicles") or {}).items()
                         if isinstance(v, dict) and v.get("x") is not None}   # XB1 21.12.
        self._foe_rout = {u["id"] for u in st["units"] if u["side"] == "E" and u.get("routing")}   # PU2 fix 15.12. (c)
        lines = []
        for uid, o in orders.items():
            if o[0] == "keep":
                self.last.pop(uid, None)   # Z13y: the next real order (even the same zone order) goes out again
                continue
            if self.changed(uid, o, st["by_id"].get(uid), st["tick"]):
                lines.append(fmt(uid, o))
                self.sent[uid] = st["tick"]
                self.drift.pop(uid, None)
                if o[0] == "release":
                    self.last.pop(uid, None)
                else:
                    self.last[uid] = o
        if SK.SK1_ON:
            lines += self.sk1.lines(st)   # SK1: o=ID,skirmish,1|0 after the unit's order line
        if MM.MM1_ON:
            lines += self.mm1.lines(self, st, orders, lines)   # MM1: o=ID,melee,0 when a rider leaves its charge
        return lines

    # --- display
    def feed_groups(self):
        out = []
        for g in self.groups:
            st = [self.status.get(u, "") for u in g["units"]]
            counts = {}
            for s in st:
                key = s.split(" ")[0] if s else "?"
                counts[key] = counts.get(key, 0) + 1
            task = describe_task(g)
            detail = ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items(), key=lambda x: -x[1]))
            out.append({"name": g["name"], "task": "%s (%s)" % (task, detail) if detail else task})
        return out


def _get(t, i):
    return t[i] if len(t) > i else None


def width_changed(a, b):
    """Z13a: order width changed (None = not set; set <-> not set counts as a change)."""
    if a is None or b is None:
        return (a is None) != (b is None)
    return abs(a - b) > RESEND_WIDTH


def describe_task(g):
    t = g["task"]
    if t == "move":
        txt = {"line": "line", "column": "column", "free": "single slots"}.get(g.get("shape"), "line")
        if g.get("to"):
            txt += " at (%.0f, %.0f)" % (g["to"][0], g["to"][1])
    elif t == "attack":
        txt = "attack on %s" % (g.get("target") or "nearest enemy")
        if g.get("attack_from"):
            txt += " from " + ("the flank" if g["attack_from"] == "flank" else "behind")
    elif t == "halt":
        txt = "hold"
    elif t == "assault":
        txt = "assault on building %s" % g.get("building")
    elif t == "occupy":
        txt = "takes over siege vehicle %s" % g.get("vehicle")
    elif t == "zone":
        txt = "onto the wall at (%.0f, %.0f)" % (g["to"][0], g["to"][1]) if g.get("to") else "onto the wall"
    elif t == "keep":
        txt = "keeps its place"
    elif t == "defend":
        txt = "game AI defends (%.0f, %.0f)" % (g["to"][0], g["to"][1]) if g.get("to") else "game AI defends"
    else:
        txt = "game AI"
    if g.get("engage_within_m"):
        txt += ", defends within %.0f m" % g["engage_within_m"]
    if g.get("keep_range_m"):
        txt += ", distance %.0f m" % g["keep_range_m"]
    return txt


def _move_line(uid, x, z, gait, angle, width=None):
    if angle is None:
        return "o=%s,move,%.1f,%.1f,%s" % (uid, x, z, gait)
    if width is None:
        return "o=%s,move,%.1f,%.1f,%s,%.0f" % (uid, x, z, gait, angle)
    return "o=%s,move,%.1f,%.1f,%s,%.0f,%.0f" % (uid, x, z, gait, angle, width)


def fmt(uid, o):
    if o[0] == "move":
        return _move_line(uid, o[1], o[2], o[3], _get(o, 4), _get(o, 5))
    if o[0] == "attack":
        mode = _get(o, 2)
        return "o=%s,attack,%s%s" % (uid, o[1], ("," + mode) if mode else "")
    if o[0] == "attack_building":
        return "o=%s,attack_building,%d,%s%s%s" % (uid, o[1], o[2], ",melee" if _get(o, 3) == "melee" else "",
                                                   __import__("twai_wallkey").field(_get(o, 4)))   # WSC1
    if o[0] == "occupy":
        return "o=%s,occupy,%d,%s" % (uid, o[1], o[2])
    if o[0] == "zone":
        return "o=%s,zone,%.1f,%.1f,%s" % (uid, o[1], o[2], o[3])
    if o[0] == "defend":
        return "o=%s,defend,%.1f,%.1f,%.0f" % (uid, o[1], o[2], o[3])
    if o[0] == "halt":
        if len(o) > 1:  # safe substitute: march to the own spot
            return _move_line(uid, o[1], o[2], "walk", _get(o, 3), _get(o, 4))
        return "o=%s,halt" % uid
    return "o=%s,%s" % (uid, o[0])


# ---------------------------------------------------------------- Files

def write_orders(path, seq, lines, hb=None):
    """hb: WDG1 heartbeat (Python's step tick), an extra line hb=<n> after seq=; an old bridge ignores it."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("seq=%d\n%s%s\nend\n" % (seq, "" if hb is None else "hb=%d\n" % hb, "\n".join(lines)))
    os.replace(tmp, path)


def write_feed(path, data):
    data = dict(data, updated=time.time())
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


class BattleWatch:
    """Safeguards from twai_brain.py: outdated file, new battle, start of battle."""

    def __init__(self):
        self.last_tick = None
        self.roster = None
        self.started = False
        self.how = None   # Z26a: how the start was seen (phase line or movement)

    def update(self, st):
        """Returns 'same', 'new' or 'old_tick'."""
        if st["tick"] == self.last_tick:
            return "old_tick"
        sig = {u["id"] for u in st["units"]}
        new = self.roster is not None and (not self.roster <= sig
                                           or (self.last_tick is not None and st["tick"] < self.last_tick))
        first = self.roster is None
        self.roster = sig
        self.last_tick = st["tick"]
        if new or first:
            self.started = False
            return "new"
        return "same"

    def check_start(self, st):
        """Z26a: with the bridge's phase line the battle runs from phase=battle on (G13r: 4 carriers moved during the whole
        deployment, the old rule of START_MOVING moving units started TWAI at tick 1 of the deployment). Without the line
        (older bridge, twai_phase_off.txt, events not registered) the old rule."""
        if not self.started:
            ph = st.get("phase")
            if ph is not None:
                self.started = ph == "battle"
                self.how = "phase line" if self.started else None
            elif sum(1 for u in st["units"] if u["moving"]) >= START_MOVING:
                self.started = True
                self.how = "%d units moving (no phase line)" % START_MOVING
        return self.started

    @staticmethod
    def in_deployment(st):
        """Z26a: True only when the bridge says phase=deploy (teleport allowed)."""
        return st.get("phase") == "deploy"


# ---------------------------------------------------------------- Test loop with a plan file

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".", help="game folder with twai_state.txt")
    ap.add_argument("--plan", default="twai_plan.json", help="plan file, re-read when it changes")
    ap.add_argument("--every", type=float, default=1.0)
    ap.add_argument("--dry", action="store_true", help="only display, write no orders")
    args = ap.parse_args()
    state_path = os.path.join(args.dir, "twai_state.txt")
    orders_path = os.path.join(args.dir, "twai_orders.txt")
    feed_path = os.path.join(args.dir, "twai_feed.json")
    plan_path = args.plan if os.path.isabs(args.plan) else os.path.join(args.dir, args.plan)
    ex, watch = Executor(), BattleWatch()
    plan_mtime = None
    seq = int(time.time())
    print("twai_exec: waiting for", state_path, "and", plan_path)
    while True:
        time.sleep(args.every)
        try:
            if time.time() - os.path.getmtime(state_path) > STALE_SECONDS:
                continue
        except OSError:
            continue
        st = read_state(state_path)
        if not st:
            continue
        r = watch.update(st)
        if r == "old_tick":
            continue
        if r == "new":
            ex, plan_mtime = Executor(), None
            print("new battle")
        if not watch.check_start(st):
            write_feed(feed_path, {"phase": "waiting", "status": "Deployment, executor waiting"})
            continue
        try:
            mt = os.path.getmtime(plan_path)
        except OSError:
            mt = None
        if mt and mt != plan_mtime:
            try:
                with open(plan_path, "r", encoding="utf-8") as f:
                    warn = ex.set_plan(json.load(f), st)
                plan_mtime = mt
                print("tick %d: new plan, %d groups" % (st["tick"], len(ex.groups)))
                for w in warn:
                    print("   Warning:", w)
            except (OSError, ValueError) as e:
                print("Plan not readable:", e)
        orders = ex.step(st)
        write_feed(feed_path, {"phase": "battle", "source": "Executor (plan file)", "battle_time": st["tick"],
                               "latency": None, "intent": ex.intent, "groups": ex.feed_groups(), "usage": None})
        lines = ex.order_lines(st, orders)
        if lines:
            seq += 1
            print("tick %d: %d orders" % (st["tick"], len(lines)))
            for l in lines:
                print("   ", l)
            if not args.dry:
                write_orders(orders_path, seq, lines)


if __name__ == "__main__":
    main()
