"""twai_landing.py - LND1: own ships in a village defence land on a safe beach near the own army (07.12.2026).

Why: owner game test 07.12. (battle D, roman_minor_port_b): "The ships landed at a beach that left them standing alone.
They were a first easy target for me. Better: a beach away from my troops, as near as possible to where the own troops
are going." Two own ships (A1.20, A1.21) got no TWAI order at all: the harbour ship logic Z13z11b (Tactician.
ship_handover) runs only in the walled siege path (siege_def), a village takes the VIL1 field path, and the village
model loads no beach lines (VillageModel.hint_lines stays empty). The game AI sailed them onto the north beach, right
behind the attacking army, 400 m from our square; both landed units died within 40 s.

What LND1 does (defender in a village battle, VIL.village, model loaded):
1. Beach lines: the game's beach landing lines (hint type 19) and beach-to-town approaches (type 36) of the village
   map, read from the model's city hints with the same conversion as twai_stadt (cached per model).
2. Pick per ship: points every LND1_STEP_M along each beach line within T.SIEGE_LAND_MAX_M of the ship. A point is
   safe when every known enemy land unit (VIS1 view, last seen spots count) is farther than its reach: foot
   LND1_SAFE_S seconds at its speed_run (unit data; else walk x 2), cavalry LND1_CAV_S seconds at its speed_run, never
   under LND1_MIN_M (fix 07.12.). Safe points are ranked by the walk from their land point to the goal (the square, or
   the centre of our land units when nearer): over the street net when the land point has a street node within
   LND1_NODE_M, else straight. No safe point: the largest margin (distance minus reach), then the shortest walk.
3. Orders: LND1 writes the pick as a Z13z11b job (tac.ship_hand: stage sail, beach point, water point
   T.SHIP_OFF_M off it, land point) and calls Tactician.ship_handover, which sails, lands (self, else game AI planner
   defend at the land point) and runs the landed troops to the army (SHIP_JOIN). No second ship state machine.
   Fix 07.12.: TWAI's own beach run never landed a ship in a game test, so an LND1 ship in that stage goes to the
   game AI planner after LND1_SELF_MAX_S (the water point lies SHIP_OFF_M off the picked beach).
4. While a ship still sails, its beach is checked every LND1_RECHECK_S: when he came within the safe distance and
   another safe beach exists, the ship turns to it (at most LND1_REPICK_MAX times). In the self or game stage the
   beach is locked.
Hook: Tactician.step, field path, right after LATE1 roles and before REAR1, so the landed troops' join group is
used first. State tac._lnd1. Log prefix "LND1:". Never raises. Switch LND1_ON (False: no state, no log, no ship
order; the game AI keeps the ships as before).
5. Fix 08.12. (3) (LND1_OWN_ON, log prefix "LND1s:"): no ship is ever released in a village or city defence (owner test
   20261208_154932: each release pulled the whole army). Tactician.hand_to_game calls own_start, the ship stays under
   TWAI's controller (stage "self"). Fix 08.12. (4): it gets the bridge's landing probe o=ID,land,<beach point on the
   landing hint line>,<land point> (twai_battle4f.lua lnd2, log "LND2probe:" in twai_log.txt); own_step waits
   LND1_PROBE_S from that order (its own clock), no landing: the ship stays at sea at its water point.
6. Fix 08.12. (5) (log prefix "LND1p:"): the ship alone to the game AI planner, now only as probe way C (item 8). The
   old general fallback LND1_OWN_PLANNER_ON / LND1_PLANNER_ON was removed 09.12. (owner), see git history.
7. Fix 08.12. (6) (LND1_ATT_ON, log prefix "LND1a:"): the attacker's own ships (village, walled city): twai_landatt.
8. Fix 08.12. (9) (owner 08.12.): the probe tries three ways per ship and stops at the first landing: A web
   ship_controller and B e3 waypoints in the bridge (lnd2), C the game AI planner for the ship alone
   (LND1_PROBE_PLANNER_ON): pull guard LND1_PROBE_PULL_N 1, one retry after
   LND1_PROBE_RETRY_S, LND1_PROBE_PLAN_MAX_S; the bridge re-takes every scripted unit every tick while one is with it.
"""
import math
import re
import types

import twai_seaport as SPT   # SEA fix 12.12.: port mode, the landing waits while the ships fight
import twai_beachside as BSD   # fix 14.12. (LND1_SIDE_ON): the water side of a village beach line
import twai_mapgate as MG   # VIL1 fix 15.12.: the one gate to the village map
import twai_lastm as LM      # fix 13.12. last metre (LND1_LAST_ON): the ship sails to the beach line before the way C hand-over

LND1_ON = True           # owner 07.12. battle D; default on (no existing test measures village ships)
LND1_SAFE_S = 60.0       # owner 07.12. (orchestrator fix): his foot needs at least this long at its run speed
LND1_CAV_S = 30.0        # owner 07.12. (orchestrator fix): his cavalry needs at least this long at its run speed
LND1_MIN_M = 150.0       # owner 07.12. (orchestrator fix): never closer than this to an enemy land unit
LND1_RUN_K = 2.0         # owner 07.12. (orchestrator fix): no speed_run in the unit data: walk speed x this
LND1_WALK_FALLBACK = 1.5  # guessed: walk speed (m/s) when the unit data has neither speed_run nor speed_walk
LND1_SELF_MAX_S = 15     # owner 07.12. (orchestrator fix): TWAI's own beach run never landed a ship in a game test:
#                          after this long at the water point the game AI planner lands the troops (sieges keep 60 s)
LND1_STEP_M = 8.0        # chosen: sample step along a beach line (as Tactician.landing_point)
LND1_NODE_M = 100.0      # chosen: a land point with a street node this close is reachable over the street net
LND1_OFF_M = 70.0        # owner 07.12.: the ships sail to about 70 m off the coast, then the game AI lands them
LND1_HANDOVER_M = 15.0   # chosen: a ship this close to its 70 m water point counts as there
LND1_RECHECK_S = 10      # chosen: a sailing ship's beach is checked this often
LND1_REPICK_MAX = 2      # chosen: at most this many beach changes per ship (no ping-pong)
LND1_FINAL_WAIT_S = 5    # owner 07.12. (2): an unsafe beach at the hand-over: the ship waits, re-checks this often
LND1_FINAL_MAX_S = 60    # owner 07.12. (2): and waits at most this long, then hands over at the largest margin
LND1_FINAL_TURNS = 1     # chosen: beach changes at the hand-over check (own count, the repick limit does not block it)
LND1_AWAY_M = 150.0      # guessed (owner 07.12. LND1c): a handed-over ship this far from its beach point is taken back
LND1_AWAY_S = 10         # owner 07.12. LND1c: no approach to the beach point for this long ...
LND1_AWAY_GROW_M = 10.0  # guessed: ... and this much farther than its closest distance since the hand-over: taken back
LND1_BACK_MAX = 2        # owner 07.12. LND1c: take-backs per ship, then the game AI keeps it (no endless loop)
LND1_PASS_ON = True      # fix 08.12. (owner game test 20261208_005524): the hand-over line reaches the game, hand-over
#                          at 70 m off the coast, the planner is checked every LND1_PLAN_CHECK_S (False: as 07.12.)
LND1_COAST_TOL_M = 5.0   # chosen: a ship this much beyond 70 m from the beach point counts as at the water point
LND1_NEAR_MAX_S = 20     # chosen: a ship that does not reach 70 m off the coast in this long is handed over where it is
LND1_PLAN_CHECK_S = 20   # brief 08.12.: a planner ship that moved less than SHIP_GAME_MOVE_M in this long ...
LND1_PLAN_RESEND = 1     # chosen: ... gets the defend line again this often, then the plain game AI (release)
LND1_REL_RETRY = 1       # chosen: a released ship that stands LND1_PLAN_CHECK_S is taken back to its water point this often
LND1_TIME_ON = True      # owner 09.12.: the beach with the shortest total time wins (sea + unload + walk to the GENERAL) among
#                          the safe ones; False: the shortest walk to the square / army centre as before
LND1_SEA_SAFE_ON = True  # owner 09.12.: a beach is unsafe when an enemy ship can reach the ship's sea way or its water point first
LND1_OFF_CITY_ON = True  # owner 09.12.: the water point lies T.SHIP_OFF_M (80, owner 09.12.) off the beach, one value for cities and villages,
#                          70 m was too far (village heap 20261208_140208: the released ship drifted to S1). False: LND1_OFF_M
LND1_CITY_ON = True      # owner 09.12.: the city ship hand-over (Z13z11b, Tactician.ship_handover) picks its beach with pick() too
LND1_SHIP_V = 5.0        # guessed: ship speed m/s (the unit data holds only the marines' land speeds; measured about 5 m/s on
#                          A1.20 in session 20261208_140208), straight sea way (no sea map)
LND1_UNLOAD_S = 20.0     # guessed: seconds the troops need to step off at the water point (ask the owner)
LND1_MARGIN_S = 10.0     # guessed: an enemy must be this many seconds later than our ship / troops at a point of their way
LND1_SEA_STEP_M = 25.0   # chosen: sample step along the sea way and the land way for the interception checks
LND1_COVER_M = 100.0     # guessed: the last stretch to the general is covered by the own army, not checked for interception
LND1_REF_V = 3.0         # chosen: m/s that turns a margin in metres into seconds when no safe beach exists (walk x run factor)
LND1_OWN_ON = True       # fix 08.12. (3) (owner test 20261208_154932: a released ship pulls the whole army): ships are never
#                          released in a village or city defence, TWAI lands them itself (own_start, own_step)
LND1_PROBE_MAX_S = 100   # fix 09.12. (12): B2 off (crash), way B 95 s + 5 s slack; was 160 (11): fix 08.12. (11): the bridge's cap for probe ways B and B2 together (twai_battle4f.lua lnd2.max_s =
#                          B wp_n 3 x wp_s 15 + idle_s 40 + after_s 10, B2 3 tries x b2_s 20 + 5 s slack, guessed; way A skipped);
#                          keep both in step with the Lua
LND1_PROBE_S = LND1_PROBE_MAX_S + 15   # the land order's own wait (from the order, not from an older start): the probe is
#                          over by then and way C's defend line (or the sea move) is not held back by the bridge
LND1_PROBE_SKIP_ON = True   # fix 09.12. (15) (owner 09.12.): no landing probe (ways B/B2 never landed a ship in the tests
#                          201253, 232317, 004451, 005044, 010139; Python then waited 115 s for nothing): way C at once on
#                          arrival. Only while the planner can take ships (_plan_can), else the old probe. False: the probe
LND1_TURN_ON = True       # fix 09.12. (15) (owner 09.12.): the water point lies LND1_TURN_M off the beach point
LND1_TURN_M = 116.0       # measured 20261209_010139: the planner sailed back to 104 m (A1.21), 106 m (A1.18), 85 m (A1.17)
#                          off the beach point before it turned and landed; owner: the farthest + 10 m
LND1_PROBE_PLANNER_ON = True   # fix 08.12. (9) (owner 08.12.): probe way C, the ship alone to the game AI planner after
#                          ways A and B (the old general fallback LND1_OWN_PLANNER_ON was removed 09.12., owner);
#                          off: a ship the probe does not land stays at sea
LND1_PROBE_PULL_N = 1    # owner 08.12.: way C, the first own land unit that drifts takes every ship out of the planner
LND1_PROBE_RETRY_S = 60  # guessed: way C is tried once more this long after an army pull, then the ship stays at sea
LND1_PROBE_PLAN_MAX_S = 90   # guessed: way C not landed this long: the ship goes back to sea under TWAI
LND1_HOLD_ALL_ON = True   # fix 09.12. (owner test 20261209_030148): before a way C hand-over every own land unit without a TWAI
#                          order gets one hold order at its own spot (the bridge re-takes only scripted units, a general
#                          with no order walked 50 m under the planner and the pull guard took the ship back)
LND1_PULL_N = 3              # guessed: this many own land units drifting off their unchanged TWAI target (the E503R drift
#                              measure of twai_exec) while a ship is with the planner = the game AI pulls the army
LND1_PULL_AFTER_S = 15       # guessed: the guard still counts drifts this long after the last ship left the planner
LND1_PLAN_SAME_M = 30.0      # chosen: two ships whose land points lie this close share the bridge's one planner defend point
LND1_SPACE_ON = True         # fix 08.12. (7): own ships keep distance (owner 08.12.: two ships drove into each other, same point)
LND1_SHIP_GAP_M = 40.0       # guessed (as LND1A_SLOT_M): own ships get beach points at least this far apart on the landing line
LND1_SHIP_NEAR_M = 30.0      # guessed: a sailing ship this close to another own ship holds (the one farther from its point)
LND1_HOLD_FREE_M = 40.0      # guessed: a held ship sails on when no other own ship is within this
LND1_HOLD_MAX_S = 60         # guessed: a hold ends after this long and does not start again for as long
LND1_ATT_ON = True           # fix 08.12. (6) (owner rules 08.12.): own transport ships of the attacker in a village or a
#                              walled city (twai_landatt, log prefix "LND1a:"); False: the game AI keeps them as before
LND1_SAIL_ON = True          # fix 08.12. (10) (owner test 20261208_204318, Taras): the sail stage watches the ship (sail_watch)
LND1_SAIL_MOVE_M = 10.0      # chosen (as Z13z11b's still check): a ship that moved less than this ...
LND1_SAIL_STILL_S = 15       # guessed: ... in this long stands still: it sails again (or, near its water point, is handed over)
LND1_SAIL_AWAY_M = 60.0      # guessed: this much farther from its water point than its closest since the order = it sails away
LND1_SAIL_BACK_M = 150.0     # guessed: then it sails first to a point this far beyond its start, against its wrong course
LND1_SAIL_VIA_M = 40.0       # chosen: that back point counts as reached this close
LND1_SAIL_RESAIL_N = 3       # guessed: re-sails per ship (stood still or sails away), then Z13z11b as before
LND1_SAIL_TOTAL_S = 300      # guessed: no re-sail, no longer sail budget after this long in the sail stage
LND1_SAIL_MORE_S = 60        # guessed: Z13z11b's 150 s timeout far off the water point gives this much more sail time
LND1_PROBE_NEAR_M = 150.0    # guessed: the landing probe starts only this close to the water point (else the ship sails on
#                              until LND1_SAIL_TOTAL_S); a ship that stands still this close is handed over at once
LND1_PROBE_RETRY_N = 3       # owner 08.12. (11): three way C tries: way C retries after an army pull
LND1_PLAN_SHARE_ON = True   # fix 09.12. (16): ships whose land points lie within LND1_PLAN_SHARE_M share the planner's one defend point
LND1_PLAN_SHARE_M = 90.0    # guessed, under the 100 m of test lnd1g G19 (village test 20261209_030148: LND1_SPACE_ON beaches >= 40 m apart left a ship waiting all battle)
LND1_PULL_OWN_ON = True     # fix 09.12. (16): a land unit whose TWAI order changed since the guard window opened is no pull
LND1_PULL_STRICT_ON = True   # fix 08.12. (10): the pull guard counts a drift only when the unit really walked away (pull_real)
LND1_PULL_AWAY_M = 30.0      # guessed (below E503R's 40 m; real pulls 180118/154932: 41 to 67 m): the unit moved this much
#                              since the guard window opened and is this much farther from the drift target than it was then
LND1_PULL_FOE_M = 5.0        # chosen: a drift target this close to an enemy is an attack order (own fight, not a pull)
LND1_ROUTE_ON = True         # fix 08.12. (12) (owner test 20261208_232317, Taras): city ships (city_target only, not twai_landatt)
#                              pick a water point they reach by sea (radar water) and sail round land over turn points
LND1_ROUTE_CELL_M = 16.0     # chosen: sea grid cell (8 map units); a cell is sea only when it and its 8 neighbours are all
#                              radar water (the route keeps one cell off the coast)
LND1_ROUTE_SNAP_M = 64.0     # chosen: a ship on no sea cell (near the coast) starts from the nearest sea cell this close
LND1_ROUTE_VIA_M = 20.0      # chosen: a moving ship has reached a turn point this close (40 m cut the corner in the test)
LND1_ROUTE_CLEAR_M = 40.0    # guessed, conservative (not a measured cutoff: (280, 629) with 26 m was reached): a water point
#                              needs radar water this far round it ((277, 287): 25 m, never reached; planner spot (368, 324): 62 m)
LND1_ROUTE_SWITCH_N = 2      # guessed: next-beach switches per ship (stands still far off after a re-sail, probe far off)
LND1_HARBOUR_ON = True       # fix 09.12. (13) (owner 09.12.: "in walled cities the harbour inside the walls must always be
#                              chosen, also when attacking"): in a walled city model pick, switch_beach and twai_landatt take
#                              only harbour beaches inside the walls (no SIEGE_LAND_MAX_M limit; a water point without a sea
#                              way snaps to the nearest reached sea cell); none at all: the old choice with one log line
LND1_BUSY_ON = True          # fix 11.12. (owner 11.12.): while a ship is with the game AI planner (way C) every own land unit
#                              executes a run move or an attack (a hold/halt/keep/no order becomes a run move to its hold
#                              point, or to a point LND1_BUSY_STEP_M beside it and back); the pull rule stays as it is
LND1_BUSY_TAIL_S = 3         # guessed (owner: about 3 s): the busy window stays open this long after the last ship left the planner
LND1_BUSY_STEP_M = 6.0       # guessed (owner: about 6 m): a unit that already stands at its hold point runs this far beside it
LND1_BUSY_HERE_M = 5.0       # guessed (owner: about 5 m): "stands at its hold point"
LND1_BUSY_ARRIVE_M = 3.0     # guessed: a busy run move counts as arrived this close (then the next leg goes out)
LND1_BUSY_FOE_M = 30.0       # guessed: a unit with an enemy this close fights: its order is not touched
LND1_HARB_NOWAIT_ON = True   # fix 11.12. (owner 11.12.): a walled city with a harbour beach inside the walls: no waiting for the
#                              walls to fall; as many ships land at once as there are free harbour places, the others wait ready
#                              (out of tower range) and take the next free place; a landed unit does not block its place
LND1_NOW_ON = True           # fix 11.12. (owner 11.12.): water attack: the ships land at once when most of the land power is still
#                              aboard or there are fewer than LND1_NOW_MIN_N own land units (no waiting for troops that are not there)
LND1_NOW_ABOARD_K = 0.5      # fix 11.12. (owner 11.12.): land power still aboard above this share of the total: land now
LND1_NOW_MIN_N = 3           # fix 11.12. (owner 11.12.): fewer own land units than this: land now
LND1_GATHER_ON = True        # fix 11.12. (owner 11.12.): landed troops of an attack gather where the ships flipped (twai_landatt),
#                              then attack together; False: each landed unit runs alone to the army point as before
LND1_GATHER_INLAND_M = 60.0  # fix 11.12. (owner 11.12.: about 60 m): the gather point lies this far inland of the flip centroid
LND1_GATHER_LATE_S = 90      # guessed (owner: 90 s): the gather opens when the last ship is this long behind the first flip
LND1_GATHER_FRAC = 0.6       # fix 11.12. (owner 11.12.: 60 %): the gather opens when this share of the power is at the point
LND1_GATHER_NEAR_M = 30.0    # guessed: a landed unit this close to the gather point is "there"
LND1_SILENT_LOG_ON = True    # fix 11.12. (owner 11.12.): one log line for each branch of the attack ship logic that returns silently
LND1_RULEB_ON = True         # fix 13.12. (owner 13.12., rule B, test 20261212_234828: the planner commands the whole army, so the pull
#                              guard always called the ships back): R1 main force on land: the way C hand-over starts at once, the
#                              guard watches the pulled land units and aborts only for an IMPORTANT unit with an enemy land unit within
#                              LND1_ABORT_FOE_M; R2 main force on water and the player has ships: the war ships fight (NV), the
#                              transports land far from his ships; R3 main force on water, no player ships: landing has priority,
#                              no abort. False: today's guard (every pull calls the ships back), no gate
LND1_WATER_SHARE = 0.5       # owner 13.12.: own power on ships (ships plus the troops aboard) at least this share of all own power = the main force is on water
LND1_ABORT_FOE_M = 100.0     # owner 13.12.: a pulled important unit with an enemy land unit this close aborts the landing
LND1_RB_NO_RETRY_ON = True   # owner 13.12. (test 20261213_155308: 4 aborts, the army pulled 4 times): a rule B abort (an important
#                              unit pulled with an enemy near) ends the landing for this battle, no way C retry (the enemy only comes
#                              closer). The war ships (no transports) then fight the player's ships (NV, twai_seaport.led_ids); a
#                              transport stays at its water point. False: the LND1_PROBE_RETRY_N retries as before
LND1_BUNDLE_S = 20           # guessed (owner 13.12.): a ship that is ready waits at most this long for ships still sailing to their turn
#                              point, so the army goes to the planner once
LND1_RB_WITHDRAW_ON = True   # fix 13.12. (owner 13.12., rule B case 5): the army gives up (tac.hopeless): every own ship that is still a
#                              ship (at sea, sailing to the beach, with the game AI planner) gets o=ID,withdraw, a planner ship leaves
#                              the planner first. A landed unit is a land unit and follows the army. False: old behaviour
LND1_RB_WD_RESEND_S = 20     # guessed: the ship's withdraw line goes out again after this many seconds while it is still a ship
LND1_RB_RESEND_ON = True     # fix 15.12. (owner 15.12., test 20261214_160005 battle 3: the planner pulled the army to its defend point while
#                              the ships were not yet landing, E503R resent only once): rule B R1 (main force on land), while ships are with the
#                              planner (busy window) every land unit that E503R saw drifting gets its own TWAI order EVERY tick (not once), until
#                              the window ends. A unit TWAI itself runs in the busy window (busy_run) is not resent. False: as before
LND1_RB_CALM_ON = True       # fix 15.12. (owner 15.12.): rule B R1: while the land situation is bad or worsening the ships wait at sea (no
#                              hand-over), a ship with the planner that has not beached is taken back at its water point (a beached ship
#                              stays); calm again (none of the signals for LND1_RB_CALM_S) = hand-over as before. False: as before
LND1_RB_RATIO = 1.0          # owner 15.12.: army power ratio (twai_posture.ratio) under this AND falling over LND1_RB_FALL_S = bad
LND1_RB_FALL_S = 20          # owner 15.12.
LND1_RB_LOSE_R = 1.0         # owner 15.12.: an own line 1 unit in melee whose local strength (twai_caution.ratio_of, built on twai_gangpower.strength) is under this = losing
LND1_RB_CALM_S = 10          # guessed (owner 15.12.): none of the bad signals for this many seconds = calm
LND1_RB_NEED_ON = True       # fix 15.12. (owner 15.12.): rule B R1: the land ratio (own land army over his army, walls counted) says whether the
#                              ship troops are needed. Not needed (ratio from LND1_RB_NEED_R up): they hand over only when the land situation is calm
#                              (no bad signal and no important own unit with an enemy within LND1_ABORT_FOE_M for LND1_RB_CALM_S s). Needed: at once,
#                              wait only while bad; under LND1_RB_FAR_R: no wait, the ships land at the beach farthest from the enemy land units.
#                              False: only the bad signals (LND1_RB_CALM_ON), as the first version
LND1_RB_NEED_R = 1.2         # owner 15.12.: land ratio at or above this = the ship troops are not needed
LND1_RB_NEED_LOW = 1.1       # chosen (orchestrator, owner may veto): after a not needed phase "needed" again only under this (no flapping at 1.2)
LND1_RB_FAR_R = 1.0          # owner 15.12.: land ratio under this = needed most: no wait for calm, land far
LND1_RB_WALLS_K = 1.3        # owner 15.12.: the own land army inside a walled city (tac.siege_def) counts this many times
LND1_EARLY_ON = False        # OFF by owner 13.12. after test 20261213_140229: the planner picked its own beach next to the ship
#                              (battle 1, rammed by the player's ships) and took the army in all 3 battles anyway. Was: fix 13.12. (owner 13.12.): way C hands the ship over EARLY, while it still sails: within LND1_EARLY_M of its
#                              beach point, no halt at the turn point, no bundle wait (move_to_position leaves the army with TWAI). Only a
#                              ship with a landing job; not in a walled city (the ship must be at the harbour entrance first) and not while a
#                              turn point of its sea route is left. False: the hand-over at the water point as before
LND1_EARLY_M = 200.0         # owner 13.12.: the early hand-over distance from the beach point (metres)
LND1_FOE_SHIPS_ON = True     # fix 13.12. (owner 13.12.): an enemy ship within LND1_FOE_SHIP_M of a landing ship: no "keeps distance" stop,
#                              no bundle wait, no hold at the coast (no stop under fire). False: as before
LND1_FOE_SHIP_M = 250.0      # owner 13.12.: enemy ships this close to the own ship count as near (metres)
LND1_FAR_BEACH_ON = True     # fix 13.12. (owner 13.12.): with enemy ships the beach pick takes the safe beach farthest from them (twai_seaport.far_first,
#                              as the attacker's land far), within LND1_FAR_EXTRA_S of the fastest safe beach; the safety log says "no enemy land unit"
#                              instead of 1000000000 m. False: as before
LND1_FAR_EXTRA_S = 60        # guessed: a far beach may take at most this many seconds more (sea, unload, walk) than the fastest safe beach
LND1_ROW_ON = True           # fix 13.12. (owner request 13.12.): a landing ship tries its Row Hard ability (twai_naval2 row data, the bridge's
#                              o=ID,ability,KEY line) every tick from LND1_ROW_M of its beach point until it reads active or is handed over;
#                              handed over anyway when it is not ready. False: no row line
LND1_ROW_M = 300.0           # guessed: Row Hard is tried within this distance of the beach point (metres)
LND1_ROW_BLIND_S = 10        # guessed: the state has no own ability read-back: the row line goes out at most this often (seconds)
LND1_LAST_ON = True          # fix 13.12. (owner idea "last metre", twai_lastm): before the way C hand-over TWAI sails the ship itself to the
#                              map's beach landing line (hint type 19), facing it at 90 degrees: first a stage point, then the slot on the line.
#                              The planner then only has the last few metres to make (the army is pulled for seconds, not a minute).
#                              Only when a type 19 line lies within LND1_LAST_NEAR_M of the chosen beach point. False: hand-over as before
LND1_LAST_NEAR_M = 120.0     # guessed: a type 19 line must lie this close to the chosen beach point (field coasts without maps: no change)
LND1_LAST_GAP_M = 30.0       # measured 13.12. (5 landings, 2 maps): the game's landed ships lay 30 to 39 m apart (22 to 36 m along the line)
LND1_LAST_STAGE_M = 60.0     # guessed: the stage point lies this far out from the line along the water side normal
LND1_LAST_STAGE_TOL_M = 15.0  # guessed: the ship counts as at the stage point within this distance (then the slot leg starts)
LND1_LAST_HAND_M = 12.0      # guessed: hand-over when the ship is this close to its hand point (slot + LND1_LAST_STANDOFF_M out) and faces the line
LND1_LAST_STANDOFF_M = 27.0  # measured 13.12.: a landing ship's centre lies 24 to 29 m off the type 19 line, 0 to 2 deg off 90 (soldiers 1 to 2 m off it)
LND1_LAST_ANG_DEG = 25.0     # guessed: the facing may differ this much from "straight at the line" (90 degrees to it)
LND1_LAST_STILL_M = 20.0     # guessed: a ship that stands still (2 ticks) within this distance of its hand point is handed over
LND1_LAST_MAX_S = 60         # guessed: fallback, hand-over after this long in the last-metre legs
LND1_LAST_RESEND_S = 10      # guessed: a ship that stands still far from its slot gets the current leg again, at most twice
LND1_BEACH_ON = True         # fix 14.12. (owner game test 20261214_005304 battle 2, owner rule 14.12.): a ship that runs onto the beach cannot
#                              leave any more and the game's landing script runs. While the ship is with the planner (way C) twai_lastm.beach
#                              watches for that; when EVERY ship with the planner has beached (and no other ship is still sailing in) the busy
#                              window ends and the pull guard stops: the army is TWAI's again seconds before the "landed" flip. Off = as before.
LND1_BEACH_M = 35.0          # owner 14.12.: 35 m confirmed for the game test, maybe 30 m later (first said about 25 m): the ship's distance from the beach landing line (measured
#                              along the water normal). Battle 2: the ships hold 37 m off, then drive in to about 27 m (= LND1_LAST_STANDOFF_M)
#                              and flip; 25 m would never be reached, 35 m lies between the hold and the rest position
LND1_BEACH_ANG_DEG = 35.0    # guessed: the ship faces the line within this many degrees of "straight at it" (battle 2: 8 to 15 deg)
LND1_BEACH_TICKS = 3         # guessed: the distance must fall over this many ticks in a row ...
LND1_BEACH_STEP_M = 0.3      # guessed: ... by at least this much per tick ...
LND1_BEACH_FALL_M = 2.0      # guessed: ... and by at least this much in total (the hold drifts 0.3 m/s at most, the run-in 1 to 3 m/s)


def _T():
    import twai_tactics as T
    return T


def off_m():
    """Water point distance off the beach: the city path's T.SHIP_OFF_M (owner 09.12.), else the old LND1_OFF_M."""
    if LND1_TURN_ON:   # fix 09.12. (15): the planner's turn distance + 10 m
        return LND1_TURN_M
    return _T().SHIP_OFF_M if LND1_OFF_CITY_ON else LND1_OFF_M


def state(tac):
    s = tac.__dict__.get("_lnd1")
    if s is None:
        s = tac._lnd1 = {"lines": None, "mid": None, "pick": {}, "said": set()}
    return s


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


from twai_unitq import unit_dxz0 as _norm


from twai_unitq import say_once as _say


def beach_lines(m, s=None):
    """(type 19 lines, type 36 lines) of the village model m in game coordinates, cached in s per model."""
    if s is not None and s.get("mid") == id(m) and s.get("lines") is not None:
        return s["lines"]
    hl = getattr(m, "hint_lines", None) or {}
    if hl.get(19):   # a city model (game coordinates already; a village model has none, its city holds the raw hints)
        res = ([pl for pl in hl[19] if len(pl) >= 2], [pl for pl in hl.get(36) or [] if len(pl) >= 2])
        if s is not None:
            s["lines"], s["mid"] = res, id(m)
        return res
    import twai_stadt as S
    out = {19: [], 36: []}
    c = getattr(m, "city", None)
    for _f, val in (getattr(c, "hints", None) or {}).items():
        try:
            _nm, raw, types = val
        except (TypeError, ValueError):
            continue
        for t, ix in (types or {}).items():
            if t in out:
                out[t].extend([[S.to_game(x, y) for x, y in pl] for i in ix for pl in raw[i] if len(pl) >= 2])
    res = (out[19], out[36])
    if s is not None:
        s["lines"], s["mid"] = res, id(m)
    return res


def _samples(pl):
    for k in range(len(pl) - 1):
        a, b = pl[k], pl[k + 1]
        L = _d(a, b)
        for i in range(int(L / LND1_STEP_M) + 1):
            t = 0.0 if L <= 0 else min(1.0, i * LND1_STEP_M / L)
            yield (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), (a, b)


def target(ship, q, seg, apps, om=None):
    """(beach point q, water point off_m() (or om) off it on the ship's side, land point SHIP_INLAND_M inland): the same
    geometry as Tactician.beach_target, for a beach point picked by LND1."""
    T = _T()
    if seg is not None and _d(seg[0], seg[1]) > 0.5:
        t = _norm(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
        n = (-t[1], t[0])
        if (ship[0] - q[0]) * n[0] + (ship[1] - q[1]) * n[1] < 0:
            n = (-n[0], -n[1])
    else:
        n = _norm(ship[0] - q[0], ship[1] - q[1])
    om = off_m() if om is None else om   # fix 09.12. (15): LND1_TURN_M; before: SHIP_OFF_M (80) or LND1_OFF_M (70)
    off = (q[0] + n[0] * om, q[1] + n[1] * om)
    land = None
    for ap in apps:
        for a_end, b_end in ((ap[0], ap[1]), (ap[-1], ap[-2])):
            if _d(a_end, q) <= T.SIEGE_LAND_LINK_M:
                dv = _norm(b_end[0] - a_end[0], b_end[1] - a_end[1])
                cand = (a_end[0] + dv[0] * T.SHIP_INLAND_M, a_end[1] + dv[1] * T.SHIP_INLAND_M)
                if land is None or _d(a_end, q) < land[0]:
                    land = (_d(a_end, q), cand)
    land = land[1] if land is not None else (q[0] - n[0] * T.SHIP_INLAND_M, q[1] - n[1] * T.SHIP_INLAND_M)
    return q, off, land


def reach(tac, e):
    """Metres one of his land units covers before our troops are off the beach: foot LND1_SAFE_S s, cavalry LND1_CAV_S s,
    at its speed_run (unit data; else walk x LND1_RUN_K), never under LND1_MIN_M."""
    T = _T()
    cav = e.get("kind") == "cav" or T.is_cav(tac.db.role_of(e))
    v = _v_run(tac, e)
    return max(LND1_MIN_M, (LND1_CAV_S if cav else LND1_SAFE_S) * v)


def _v_run(tac, e):
    """Run speed (m/s) of a unit from the unit data; walk x LND1_RUN_K, else the walk fallback x LND1_RUN_K."""
    d = tac.db.get(e.get("type")) if e else None
    d = d or {}
    return float(d.get("speed_run") or 0.0) or LND1_RUN_K * float(d.get("speed_walk") or LND1_WALK_FALLBACK)


def slack(tac, q, his):
    """(metres of the closest call: distance minus reach, the smallest over his units; that unit's reach)."""
    best = (1e9, 0.0)
    for e in his:
        r = reach(tac, e)
        m = _d(q, _p(e)) - r
        if m < best[0]:
            best = (m, r)
    return best


def _node(m, p):
    nodes = getattr(m, "nodes", None) or {}
    if not nodes:
        return None, None
    i = min(nodes, key=lambda k: _d(nodes[k]["c"], p))
    return i, _d(nodes[i]["c"], p)


def walk(m, a, b, cache=None):
    """Foot metres from a to b: over the street net when both ends have a street node within LND1_NODE_M, else
    straight. None when a has no street node near and the net exists (not reachable on foot)."""
    na, da = _node(m, a)
    if na is None:
        return _d(a, b)
    if da > LND1_NODE_M:
        return None
    nb, db_ = _node(m, b)
    if nb is None or db_ > LND1_NODE_M:
        return da + _d(m.nodes[na]["c"], b)
    key = (na, nb)
    if cache is not None and key in cache:
        L = cache[key]
    else:
        try:
            r = m.street_path(na, nb)
        except Exception:  # noqa: BLE001
            r = None
        L = None if r is None else sum(e.get("len") or 0.0 for e in r)
        if cache is not None:
            cache[key] = L
    if L is None:
        return da + _d(m.nodes[na]["c"], b)
    return da + L + db_


def goals(tac, st, m):
    """Where the own troops are going in a village defence: the square, and the centre of our land units."""
    out = []
    pz = getattr(m, "plaza", None)
    if pz is not None:
        out.append(tuple(pz))
    own = [u for u in st["units"] if u.get("side") == "A" and u.get("kind") != "ship" and (u.get("men") or 0) > 0
           and not u.get("routing")]
    if own:
        out.append((sum(u["x"] for u in own) / len(own), sum(u["z"] for u in own) / len(own)))
    return out


def general_pos(st):
    """Owner 09.12.: position of our general (own land unit flagged general), or None."""
    for u in st["units"]:
        if (u.get("side") == "A" and u.get("general") and u.get("kind") != "ship" and (u.get("men") or 0) > 0
                and not u.get("routing")):
            return _p(u)
    return None


def _line_slack_s(pts_own, enemies, tac, ship_enemy):
    """Smallest (enemy time - own time) in seconds over the samples (point, own time s); 1e9 without enemies."""
    best = 1e9
    for e in enemies:
        ve = LND1_SHIP_V if ship_enemy else max(0.1, _v_run(tac, e))
        pe = _p(e)
        for p, t_own in pts_own:
            best = min(best, _d(pe, p) / ve - t_own)
    return best


def sea_slack_s(tac, ship, off, eships):
    """Owner 09.12.: seconds of margin of the ship's sea way (straight, ship speed LND1_SHIP_V) and its stay at the water
    point (unloading LND1_UNLOAD_S) against his ships: the smallest (his time to a point - our time there); 1e9 when he has
    no ship (the water is safe)."""
    if not eships:
        return 1e9
    L = _d(ship, off)
    n = max(1, int(L / LND1_SEA_STEP_M))
    pts = [((ship[0] + (off[0] - ship[0]) * i / n, ship[1] + (off[1] - ship[1]) * i / n), L * i / n / LND1_SHIP_V)
           for i in range(n + 1)]
    pts.append((off, L / LND1_SHIP_V + LND1_UNLOAD_S))
    return _line_slack_s(pts, eships, tac, True)


def land_slack_s(tac, land, goal, walk_m, v_troop, his):
    """Owner 09.12.: seconds of margin of the troops' way from the landing point to the goal (unload first, then the street
    walk at their run speed, spread along the straight line) against his land units; 1e9 without enemies."""
    if not his:
        return 1e9
    L = _d(land, goal)
    n = max(1, int(L / LND1_SEA_STEP_M))
    pts = [((land[0] + (goal[0] - land[0]) * i / n, land[1] + (goal[1] - land[1]) * i / n),
            LND1_UNLOAD_S + walk_m * i / n / v_troop) for i in range(n + 1)]
    pts = [x for x in pts if _d(x[0], goal) > LND1_COVER_M] or pts[:1]
    return _line_slack_s(pts, his, tac, False)


def _his_ships(tac, st):
    import twai_enemyview as VI
    return [e for e in VI.units(tac, st) if e.get("side") == "E" and e.get("kind") == "ship" and (e.get("men") or 0) > 0
            and not e.get("routing")]


# ---- fix 08.12. (12): sea routes over the radar water (owner test 20261208_232317, Taras: the straight sail order to the
# water point (277, 287) ran over the headland; the ships stood 340 to 400 m off at its north coast; 204318: the game AI
# planner sailed round the headland but put the ship at (368, 324), 99 m short of that water point in the inner bay)
_NB = ((0, 1, 1.0), (1, 0, 1.0), (0, -1, 1.0), (-1, 0, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142),
       (-1, -1, 1.4142))


def sea_grid(tac, m, s=None):
    """Radar water of the city model m: dict(fine = 4 m cells, coarse = LND1_ROUTE_CELL_M cells that are all water, k),
    cached in s; None without a radar picture (the straight way as before)."""
    s = state(tac) if s is None else s
    g = s.get("sea")
    if g is not None and g.get("mid") == id(m):
        return g if g.get("fine") is not None else None
    g = s["sea"] = {"mid": id(m), "fine": None}
    c = getattr(m, "city", None)
    if c is None or not hasattr(c, "file"):
        return None
    try:
        import twai_stadt as S
        fine = S.water_grid(c, 2.0)
        k = max(1, int(round(LND1_ROUTE_CELL_M / 4.0)))
        n = fine.shape[0] // k
        g.update(fine=fine, coarse=sea_cells(fine[:n * k, :n * k].reshape(n, k, n, k).all(axis=(1, 3))), k=k)
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 error (sea grid): %s: %s" % (type(e).__name__, e))
        g["fine"] = None
        return None
    return g


def sea_cells(coarse):
    """Sea cells: all-water cells whose 8 neighbours are all-water too (one cell off the coast)."""
    import numpy as np
    n0, n1 = coarse.shape
    pad = np.pad(coarse, 1, constant_values=False)
    e = coarse.copy()
    for dr in (0, 1, 2):
        for dc in (0, 1, 2):
            e &= pad[dr:dr + n0, dc:dc + n1]
    return e


def _rc(p, cm, n):
    r, c = int((1024.0 - p[1]) // cm), int((p[0] + 1024.0) // cm)
    return (r, c) if 0 <= r < n and 0 <= c < n else None


def _xz(rc, cm):
    return ((rc[1] + 0.5) * cm - 1024.0, 1024.0 - (rc[0] + 0.5) * cm)


def sea_clear(g, p, r_m=None):
    """True when all radar cells within r_m (LND1_ROUTE_CLEAR_M) of p are water (a water point the ships reach)."""
    import numpy as np
    r_m = LND1_ROUTE_CLEAR_M if r_m is None else r_m
    fine = g["fine"]
    n = fine.shape[0]
    rc = _rc(p, 4.0, n)
    k = int(math.ceil(r_m / 4.0))
    if rc is None or rc[0] - k < 0 or rc[1] - k < 0 or rc[0] + k >= n or rc[1] + k >= n:
        return False
    yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
    win = fine[rc[0] - k:rc[0] + k + 1, rc[1] - k:rc[1] + k + 1]
    return bool(win[(yy * yy + xx * xx) * 16.0 <= r_m * r_m].all())


def _snap(sea, p, cm):
    n = len(sea)
    rc = _rc(p, cm, n)
    if rc is not None and sea[rc[0]][rc[1]]:
        return rc
    k = int(math.ceil(LND1_ROUTE_SNAP_M / cm))
    r0, c0 = int((1024.0 - p[1]) // cm), int((p[0] + 1024.0) // cm)
    best = None
    for r in range(r0 - k, r0 + k + 1):
        for c in range(c0 - k, c0 + k + 1):
            if 0 <= r < n and 0 <= c < n and sea[r][c]:
                dd = _d(p, _xz((r, c), cm))
                if dd <= LND1_ROUTE_SNAP_M and (best is None or dd < best[0]):
                    best = (dd, (r, c))
    return best[1] if best else None


def sea_field(tac, m, p, s=None):
    """Sea metres from p over the coarse sea grid (8 neighbours, no corner cut): dict or None (no radar water, or no sea
    cell within LND1_ROUTE_SNAP_M of p)."""
    import heapq
    g = sea_grid(tac, m, s)
    if g is None:
        return None
    sea = g["coarse"].tolist()
    n, cm = len(sea), 4.0 * g["k"]
    s0 = _snap(sea, p, cm)
    if s0 is None:
        return None
    dist, prev = {s0: _d(p, _xz(s0, cm))}, {s0: None}
    h = [(dist[s0], s0)]
    while h:
        dd, rc = heapq.heappop(h)
        if dd > dist[rc]:
            continue
        r, c = rc
        for dr, dc, wk in _NB:
            r2, c2 = r + dr, c + dc
            if not (0 <= r2 < n and 0 <= c2 < n) or not sea[r2][c2] or (dr and dc and not (sea[r][c2] and sea[r2][c])):
                continue
            nd = dd + wk * cm
            if nd < dist.get((r2, c2), 1e18):
                dist[(r2, c2)], prev[(r2, c2)] = nd, rc
                heapq.heappush(h, (nd, (r2, c2)))
    return {"g": g, "sea": sea, "cm": cm, "d": dist, "prev": prev, "start": s0, "p": tuple(p)}


def _end(F, off):
    """The reached sea cell of off: its own cell, else the nearest reached one of its 8 neighbours (off near the coast
    margin), else None."""
    rc = _rc(off, F["cm"], len(F["sea"]))
    if rc is None or rc in F["d"]:
        return rc
    nb = [(rc[0] + dr, rc[1] + dc) for dr, dc, _w in _NB if (rc[0] + dr, rc[1] + dc) in F["d"]]
    return min(nb, key=lambda c: _d(_xz(c, F["cm"]), off)) if nb else None


def sea_dist(F, off):
    """Sea metres from the field's start to off, None when off is no sea cell the ship reaches."""
    rc = _end(F, off)
    if rc is None:
        return None
    return F["d"][rc] + _d(_xz(rc, F["cm"]), off)


def _los(sea, a, b):
    L = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
    for i in range(int(L * 4) + 1):
        t = 0.0 if L == 0 else i / (L * 4.0)
        r, c = int(round(a[0] + (b[0] - a[0]) * t)), int(round(a[1] + (b[1] - a[1]) * t))
        if not sea[r][c]:
            return False
    return True


def sea_route(F, off):
    """Turn points from the field's start to off (off itself not in it): [] = the straight way is sea, None = off not
    reached. Each leg is the farthest point of the grid path in straight sea sight."""
    rc = _end(F, off)
    if rc is None:
        return None
    path = []
    while rc is not None:
        path.append(rc)
        rc = F["prev"][rc]
    path.reverse()
    out, i = [], 0
    while i < len(path) - 1:
        j = len(path) - 1
        while j > i + 1 and not _los(F["sea"], path[i], path[j]):
            j -= 1
        out.append(path[j])
        i = j
    return [_xz(c, F["cm"]) for c in out[:-1]]


def _on_line(p, pl, r):
    for a, b in zip(pl, pl[1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dz * dz
        t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
        if _d(p, (a[0] + dx * t, a[1] + dz * t)) <= r:
            return True
    return False


def walled_model(m):
    """Fix 09.12. (13): a city model with walls and an inside test (LND1_HARBOUR_ON)."""
    return bool(LND1_HARBOUR_ON and m is not None and getattr(m, "walled", False) and callable(getattr(m, "is_inside", None)))


def harbour_in(m, q, seg):
    """Fix 09.12. (13): the beach point q (on seg) is a harbour beach inside the walls: q itself is inside, or a point
    T.SHIP_INLAND_M inland on either side of the beach line is (greek_port_a: the beach cells are water in the inside mask,
    the quay behind them is inside)."""
    try:
        if m.is_inside(q[0], q[1]) is True:
            return True
        if seg is None or _d(seg[0], seg[1]) <= 0.5:
            return False
        t = _norm(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
        k = _T().SHIP_INLAND_M
        return any(m.is_inside(q[0] - t[1] * k * sg, q[1] + t[0] * k * sg) is True for sg in (1.0, -1.0))
    except Exception:  # noqa: BLE001
        return False


def has_harbour(m, s=None):
    """Fix 09.12. (13): any beach point of the walled model m is a harbour beach inside the walls (cached in s)."""
    if s is not None and s.get("hin_mid") == id(m):
        return s["hin"]
    lines, _apps = beach_lines(m, s)
    res = any(harbour_in(m, q, seg) for pl in lines for q, seg in _samples(pl))
    if s is not None:
        s["hin"], s["hin_mid"] = res, id(m)
    return res


def _snap_off(F, off):
    """Fix 09.12. (13): the reached sea cell nearest to off: (point, sea metres) or None."""
    best = None
    for rc, dd in F["d"].items():
        p = _xz(rc, F["cm"])
        e = _d(p, off)
        if best is None or e < best[0]:
            best = (e, p, dd)
    return (best[1], best[2]) if best else None


def pick(tac, st, m, ship, his, s=None, u=None, city=False, avoid=(), sea=False, skip=(), near=False):
    """Fix 09.12. (13): in a walled city model with a harbour beach inside the walls only those beaches (row "hin");
    none inside at all: the old choice below with one log line."""
    hin = bool(city and walled_model(m))
    if hin and not has_harbour(m, s):
        hin = False
        if s is not None and not s.get("hin_said"):
            s["hin_said"] = True
            tac.log("LND1: walled city: no harbour beach inside the walls on this map, the old beach choice (fix 09.12. (13))")
    return _pick(tac, st, m, ship, his, s, u, city, avoid, sea, skip, near, hin)


def _pick(tac, st, m, ship, his, s=None, u=None, city=False, avoid=(), sea=False, skip=(), near=False, hin=False, side=True):
    """Best beach for the ship: dict(q, off, land, walk, margin, safe, t_total, sea_s, land_s) or None (no beach line
    within reach). Owner 09.12. (LND1_TIME_ON): safe beaches are ranked by total time (sea + unload + walk to the general
    at the troops' run speed); LND1_SEA_SAFE_ON adds the enemy ship check; none safe: the largest margin.
    Fix 08.12. (12) (sea, only city_target and switch_beach; twai_landatt as before): the sea way over the radar water
    instead of the straight line, water points without LND1_ROUTE_CLEAR_M of water round them or with no sea way are out
    (none left: the straight way as before); skip = beach points whose whole line is out; near = rank by sea way only."""
    T = _T()
    lines, apps = beach_lines(m, s)
    if not lines:
        return None
    F = sea_field(tac, m, ship, s) if (sea and LND1_ROUTE_ON) else None
    if sea and s is not None:
        s["sea_f"] = F
    g_gen = general_pos(st) if LND1_TIME_ON else None
    gs = [g_gen] if g_gen is not None else goals(tac, st, m)
    eships = _his_ships(tac, st) if LND1_SEA_SAFE_ON else []
    vt = _v_run(tac, u) if u is not None else LND1_RUN_K * LND1_WALK_FALLBACK
    cache = {}
    best, far = None, None
    safe_rows = []   # fix 13.12. (LND1_FAR_BEACH_ON): every safe beach, for the pick away from his ships
    side_skip = 0
    for pl in lines:
        if skip and any(_on_line(k, pl, LND1_SHIP_GAP_M) for k in skip):   # fix (12): a given-up line
            continue
        for q, seg in _samples(pl):
            if hin and not harbour_in(m, q, seg):   # fix 09.12. (13): only the harbour inside the walls
                continue
            if _d(q, ship) > T.SIEGE_LAND_MAX_M and not hin:
                continue
            if avoid and any(_d(q, a) < LND1_SHIP_GAP_M for a in avoid):   # fix 08.12. (7): its own beach point
                continue
            if side and BSD.LND1_SIDE_ON and not hin and not walled_model(m) and BSD.ship_on_land_side(ship, q, seg, apps):
                side_skip += 1   # fix 14.12.: the ship is on the approach path's (land) side of this beach line: no straight run
                continue
            q, off, land = target(ship, q, seg, apps)
            sea_m = _d(ship, off)
            snapped = False
            if F is not None:
                sea_m = sea_dist(F, off) if sea_clear(F["g"], off) else None
                if sea_m is None and LND1_TURN_ON:   # fix 09.12. (15): no open water at the turn point: the old 80 m
                    off = target(ship, q, seg, apps, om=_T().SHIP_OFF_M)[1]
                    sea_m = sea_dist(F, off) if sea_clear(F["g"], off) else None
                if sea_m is None and hin:   # fix 09.12. (13): the reached sea point nearest to the inside beach
                    sn = _snap_off(F, off)
                    if sn is not None:
                        off, sea_m, snapped = sn[0], sn[1], True
                if sea_m is None:
                    continue
            margin, R = slack(tac, q, his)
            wl = [(walk(m, land, g, cache), g) for g in gs]
            if city:   # a city beach outside the walls may have no street node near: straight line then
                wl = [(w if w is not None else _d(land, g), g) for w, g in wl]
            wl = [(w, g) for w, g in wl if w is not None]
            if not wl:
                continue
            w, g = min(wl, key=lambda x: x[0])
            row = {"q": q, "off": off, "land": land, "walk": w, "margin": margin, "safe": margin >= 0.0, "r": R,
                   "sea_s": 1e9, "land_s": 1e9, "sea_m": sea_m, "routed": F is not None, "hin": hin, "snap": snapped}
            row["t_total"] = sea_m / LND1_SHIP_V + LND1_UNLOAD_S + w / vt
            if LND1_TIME_ON:
                row["land_s"] = land_slack_s(tac, land, g, w, vt, his)
                row["safe"] = row["safe"] and row["land_s"] >= LND1_MARGIN_S
            if LND1_SEA_SAFE_ON:
                row["sea_s"] = sea_slack_s(tac, ship, off, eships)
                row["safe"] = row["safe"] and row["sea_s"] >= LND1_MARGIN_S
            key = sea_m if near else (row["t_total"] if LND1_TIME_ON else w)
            row["key"] = key
            if row["safe"]:
                row["i"] = len(safe_rows)
                safe_rows.append(row)
            if row["safe"] and (best is None or key < best["key"]):
                best = row
            row["score"] = min(margin / LND1_REF_V, row["land_s"], row["sea_s"])
            if far is None or (row["score"], -w) > (far["score"], -far["walk"]):
                far = row
    if side_skip and best is None and far is None:   # fix 14.12.: every beach lies across land from the ship: the old pick
        if s is not None and not s.get("side_said"):
            s["side_said"] = True
            tac.log("LND1 side: every beach point has its approach path on the ship's side (%d skipped): the old pick" % side_skip)
        return _pick(tac, st, m, ship, his, s, u, city, avoid, sea, skip, near, hin, side=False)
    if best is None and far is None and F is not None:   # fix (12): no water point the ships reach: as before
        return _pick(tac, st, m, ship, his, s, u, city, avoid, sea=False, skip=skip, near=near, hin=hin)
    if LND1_FAR_BEACH_ON and not near and len(safe_rows) > 1:
        foes = eships   # (LND1_SEA_SAFE_ON off: his ships are ignored, as in the safety check)
        if LND1_RB_NEED_ON and ((tac.__dict__.get("_lnd1") or {}).get("rb_cal") or {}).get("far"):   # fix 15.12.: needed most: far from his land units
            foes = _his(tac, st) or foes
        if foes:   # enemy ships: the safe beach farthest from them (twai_seaport.far_first, as the attacker), not much slower
            t_min = min(r["t_total"] for r in safe_rows)
            ok = [r for r in safe_rows if r["t_total"] <= t_min + LND1_FAR_EXTRA_S]
            best = SPT.far_first(ok, foes)[0]
    return best or far


def _his(tac, st):
    import twai_enemyview as VI
    return [e for e in VI.units(tac, st) if e.get("side") == "E" and e.get("kind") != "ship"
            and (e.get("men") or 0) > 0 and not e.get("routing")]


# ---- fix 13.12. (early hand-over, enemy ships, far beach, row hard): only ships with a landing job (tac.ship_hand, stage sail); the
# ships NV leads (port mode, rule B R2) have no such job and are not touched
def foe_near(tac, st, u):
    """LND1_FOE_SHIPS_ON: an enemy ship within LND1_FOE_SHIP_M of the landing ship u (no stop, no wait then)."""
    if not LND1_FOE_SHIPS_ON or u.get("kind") != "ship" or u["id"] not in (getattr(tac, "ship_hand", None) or {}):
        return False
    p = _p(u)
    return any(_d(p, _p(e)) <= LND1_FOE_SHIP_M for e in _his_ships(tac, st))


def turns_left(tac, j, uid):
    """A turn point of the ship's sea route is left (sail_watch's via legs, or the route stored by the city pick)."""
    w = j.get("sw") or {}
    rt = state(tac).get("route", {}).get(uid)
    return bool(w.get("via") is not None or w.get("rt") or (rt and rt.get("vias")))


def early_ok(tac, st, m, u, j):
    """LND1_EARLY_ON: the ship (stage sail, landing job) is within LND1_EARLY_M of its beach point, the way C hand-over can start
    now (planner free, not pulled), the city is not walled and no turn point is left: hand it over while it still sails."""
    if not (LND1_EARLY_ON and LND1_OWN_ON and LND1_PROBE_SKIP_ON and j.get("stage") == "sail" and j.get("q") and j.get("off")
            and u.get("kind") == "ship"):
        return False
    return (_d(_p(u), j["q"]) <= LND1_EARLY_M and not walled_model(m) and not turns_left(tac, j, u["id"])
            and _probe_c() and _plan_can(tac, st["tick"]) and _plan_free(tac, j))


def _row_sea(tac):
    """The twai_naval2 Sea object for the ships file of this battle's unit set (its row data), built once; None without a file."""
    s = state(tac)
    if "row_sea" not in s:
        s["row_sea"] = None
        if not getattr(tac, "game_dir", None):
            return None
        try:
            import twai_naval2 as NV
            cmd = types.SimpleNamespace(tac=tac, dir=getattr(tac, "game_dir", None))
            s["row_sea"] = NV.Sea(NV.load_ships(NV.ships_path(cmd)), getattr(tac, "db", None), tac.log)
        except Exception as e:  # noqa: BLE001
            s["row_sea"] = None
            tac.log("LND1 fix error: row data: %r" % (e,))
    return s["row_sea"]


def row_try(tac, st, u, j, s):
    """LND1_ROW_ON: a landing ship (stage sail, near or wait) within LND1_ROW_M of its beach point tries its Row Hard ability (the ships file's
    ability key, the bridge line o=ID,ability,KEY as twai_naval2) every tick until the state reads it active (the own ability
    field; without a read-back every LND1_ROW_BLIND_S). Never raises."""
    try:
        if not LND1_ROW_ON or j.get("stage") not in ("sail", "near", "wait") or not j.get("q") or _d(_p(u), j["q"]) > LND1_ROW_M:
            return
        sea = _row_sea(tac)
        r = sea.info(u).row if sea is not None else None
        if not r or not r.get("ability"):
            return
        uid, now = u["id"], st["tick"]
        e = s.setdefault("row", {}).setdefault(uid, {"on": False, "t": -10 ** 6})
        if e["on"]:
            return   # fix 13.12.: the game took it (row_seen or the state): no more lines
        if str(u.get("ability") or "").lower() == str(r["ability"]).lower():
            if not e["on"]:
                e["on"] = True
                tac.log("LND1 fix: %s row hard on" % uid)
            return
        if not u.get("sa_read", True) and now - e["t"] < LND1_ROW_BLIND_S:
            return
        e["t"] = now
        tac.extra_lines.append("o=%s,ability,%s" % (uid, r["ability"]))
    except Exception as ex:  # noqa: BLE001
        tac.log("LND1 fix error: row_try: %r" % (ex,))


def row_seen(tac, unit, key, ok):
    """Fix 13.12. (test 20261213_140229): a ship's current_special_ability reads "none" even while Row Hard runs, so the
    bridge log line "ability <id> <key>" (twai_general2 gtail) is the proof: the game took it, row_try stops sending. Never raises."""
    try:
        e = ((state(tac).get("row") or {}).get(unit)) if ok and LND1_ROW_ON else None
        if e is not None and not e["on"] and str(key).startswith("hard_"):
            e["on"] = True
            tac.log("LND1 fix: %s row hard on (the game took %s)" % (unit, key))
    except Exception as ex:  # noqa: BLE001
        tac.log("LND1 fix error: row_seen: %r" % (ex,))


def row_end(tac, uid, s):
    """The ship was handed over: one log line when it tried Row Hard and it was not active."""
    e = (s.get("row") or {}).get(uid)
    if e is not None and not e.get("on") and not e.get("said"):
        e["said"] = True
        tac.log("LND1 fix: %s row hard not ready at the hand-over (the game did not take it yet, e.g. the start cooldown)" % uid)


def foe_txt(margin, r):
    """The safety text of a beach: the closest enemy land unit, or none (LND1_FAR_BEACH_ON: not 1000000000 m)."""
    if LND1_FAR_BEACH_ON and margin >= 1e8:
        return "no enemy land unit"
    return "closest enemy %.0f m beyond his reach of %.0f m" % (margin, r)


def final(tac, st, m, u, j, his, s):
    """Fix 07.12. (2): the beach check at the hand-over. Still safe: the game AI gets the ship. Else another safe beach
    (once, the repick limit does not block it), else the ship waits at its water point (stage "wait", Z13z11b leaves it
    alone), re-checks every LND1_FINAL_WAIT_S and hands over after LND1_FINAL_MAX_S at the largest margin."""
    uid, now = u["id"], st["tick"]
    fs = s.setdefault("final", {}).setdefault(uid, {"turns": 0, "t0": None, "chk": -9999})
    if j.get("stage") == "wait" and now - fs["chk"] < LND1_FINAL_WAIT_S:
        return
    fs["chk"] = now
    waited = "" if fs["t0"] is None else " after %d s waiting" % (now - fs["t0"])
    near, R = slack(tac, j["q"], his)
    if near >= 0.0:
        tac.log("LND1: ship %s hand-over check: the beach (%.0f, %.0f) is safe%s, %s" % (
            uid, j["q"][0], j["q"][1], waited, foe_txt(near, R)))
        tac.hand_to_game(st, u, j, "is %.0f m off the coast (LND1, %.0f m from its water point)" % (
            _d(_p(u), j["q"]), _d(_p(u), j["off"])))
        return
    r = pick(tac, st, m, _p(u), his, s, u, city=walled_model(m))   # fix 09.12. (13): walled: inside only
    if r is not None and r["safe"] and _d(r["q"], j["q"]) >= 30.0 and fs["turns"] < LND1_FINAL_TURNS:
        fs["turns"] += 1
        j.update(stage="sail", q=r["q"], off=r["off"], land=r["land"], n=0, t=now, chk=now, pc=_p(u))
        tac.log("LND1: ship %s hand-over check: he is %.0f m inside his reach of %.0f m at the beach, turns to the safe "
                "beach (%.0f, %.0f), %.0f m walk to the army" % (uid, -near, R, r["q"][0], r["q"][1], r["walk"]))
        return
    if fs["t0"] is None:
        fs["t0"] = now
        j["stage"] = "wait"
        tac.log("LND1: ship %s hand-over check: he is %.0f m inside his reach of %.0f m at the beach (%.0f, %.0f), no other "
                "safe beach: waits at its water point, checks every %d s, at most %d s" % (
                    uid, -near, R, j["q"][0], j["q"][1], LND1_FINAL_WAIT_S, LND1_FINAL_MAX_S))
        return
    if now - fs["t0"] < LND1_FINAL_MAX_S:
        tac.log("LND1: ship %s waits at its water point (%d s): he is still %.0f m inside his reach at the beach" % (
            uid, now - fs["t0"], -near))
        return
    if r is not None and r["margin"] > near:
        j.update(q=r["q"], off=r["off"], land=r["land"])
        near = r["margin"]
    tac.log("LND1: ship %s waited %d s, no safe beach: hands over at the largest margin, the beach (%.0f, %.0f), he is "
            "%.0f m inside his reach" % (uid, now - fs["t0"], j["q"][0], j["q"][1], -near))
    tac.hand_to_game(st, u, j, "waited %d s at its water point (LND1, largest margin %.0f m)" % (now - fs["t0"], near))


def watch(tac, st, u, j, s):
    """LND1c: a ship with the game AI (stage "game") that still carries its troops. If the game AI takes it away from
    the picked beach (farther than LND1_AWAY_M from q, or no approach for LND1_AWAY_S and LND1_AWAY_GROW_M farther than
    its closest), TWAI takes it back: stage "sail" to its water point, final() checks the beach again and hands over.
    At most LND1_BACK_MAX take-backs per ship."""
    uid, now = u["id"], st["tick"]
    d = _d(_p(u), j["q"])
    w = j.get("lnd_w")
    if w is None:
        w = j["lnd_w"] = {"dmin": d, "tmin": now}
    if d < w["dmin"] - 1.0:
        w["dmin"], w["tmin"] = d, now
    if d > LND1_AWAY_M:
        why = "%.0f m from the beach point (more than %d m)" % (d, LND1_AWAY_M)
    elif now - w["tmin"] >= LND1_AWAY_S and d > w["dmin"] + LND1_AWAY_GROW_M:
        why = "%.0f m from the beach point, no approach for %d s (closest %.0f m)" % (d, now - w["tmin"], w["dmin"])
    else:
        return
    nb = s.setdefault("back", {})
    if nb.get(uid, 0) >= LND1_BACK_MAX:
        _say(tac, s, "keep" + uid, "LND1: the game AI takes ship %s away from the beach (%s) after %d take-backs: TWAI "
             "leaves it to the game AI" % (uid, why, LND1_BACK_MAX))
        return
    nb[uid] = nb.get(uid, 0) + 1
    tac.hands_off.discard(uid)
    j.pop("lnd_w", None)
    j.update(stage="sail", n=0, t=now, chk=now, pc=_p(u), p0=_p(u), far=0.0)
    fs = s.setdefault("final", {}).get(uid)
    if fs is not None:
        fs["t0"], fs["chk"] = None, -9999
    tac.log("LND1: the game AI takes ship %s away (%s): TWAI takes it back (%d of %d), sails it to its water point "
            "(%.0f, %.0f), checks the beach again and hands it over there" % (
                uid, why, nb[uid], LND1_BACK_MAX, j["off"][0], j["off"][1]))


def near_coast(tac, st, u, j):
    """Fix 08.12.: Z13z11b's 30 m arrival handed the ships over 82 to 94 m off the beach point. The ship keeps its
    move order to the water point (stage "near", Z13z11b leaves it alone) until it is within LND1_HANDOVER_M of it or
    within LND1_OFF_M (+ tolerance) of the beach point, at most LND1_NEAR_MAX_S. True: keep sailing, no hand-over yet."""
    now = st["tick"]
    if u.get("kind") != "ship":
        j["stage"] = "sail"        # landed on the way: Z13z11b's land stage takes it this tick
        return True
    dq, do = _d(_p(u), j["q"]), _d(_p(u), j["off"])
    if j.get("stage") != "near":
        j["near_t"] = now
    if dq <= off_m() + LND1_COAST_TOL_M or do <= LND1_HANDOVER_M or now - j["near_t"] >= LND1_NEAR_MAX_S:
        j["stage"] = "sail"
        return False
    j["stage"] = "near"
    tac.notes[u["id"]] = "ship sails on to %d m off the beach at (%.0f, %.0f)" % (off_m(), j["q"][0], j["q"][1])
    return True


def planner_check(tac, st, u, j):
    """Fix 08.12.: a ship with the game AI planner is checked every LND1_PLAN_CHECK_S (Z13z11b checked once after 60 s
    from the hand-over spot, so a ship that drifted 18 m and then stood stayed with an idle planner for minutes). Moved
    less than SHIP_GAME_MOVE_M: the defend line again (LND1_PLAN_RESEND times), then the plain game AI (release)."""
    T, uid, now = _T(), u["id"], st["tick"]
    rel = j.get("how") == "release"   # owner 09.12.: no planner, a released ship is checked
    if j.get("how") != "planner" and not rel:
        return
    pc = j.get("plan_c")
    if pc is None or pc["since"] != j["t"]:
        pc = j["plan_c"] = {"t": now, "p": _p(u), "since": j["t"], "n": pc["n"] if pc else 0}
        return
    if now - pc["t"] < LND1_PLAN_CHECK_S:
        return
    moved = _d(_p(u), pc["p"])
    pc["t"], pc["p"] = now, _p(u)
    j["t"], j["pg"] = now, _p(u)   # Z13z11b's own 60 s check never fires for this ship
    pc["since"] = now
    if moved >= T.SHIP_GAME_MOVE_M:
        return
    land = j["land"]
    if rel:   # one own sail order to the water point (stage "sail", final() hands it over again), at most once
        if j.get("rel_n", 0) >= LND1_REL_RETRY:
            return
        j["rel_n"] = j.get("rel_n", 0) + 1
        tac.hands_off.discard(uid)
        if hasattr(tac, "ship_self"):
            tac.ship_self.add(uid)   # fix 09.12.: the ship stands at its water point, Z13z11e must not start its own beach run
        j.update(stage="sail", n=0, t=now, chk=now, pc=_p(u), p0=_p(u), far=0.0)
        tac.log("LND1: ship %s moved %.0f m in %d s after the release: TWAI sails it to its water point (%.0f, %.0f) "
                "again and releases it once more" % (uid, moved, LND1_PLAN_CHECK_S, j["off"][0], j["off"][1]))
        return
    if pc["n"] < LND1_PLAN_RESEND:
        pc["n"] += 1
        line = "o=%s,defend,%.1f,%.1f,%.0f" % (uid, land[0], land[1], T.SHIP_DEFEND_R)
        tac.log("LND1: ship %s moved %.0f m in %d s with the game AI planner: defend (%.0f, %.0f) sent again (%d of %d)" % (
            uid, moved, LND1_PLAN_CHECK_S, land[0], land[1], pc["n"], LND1_PLAN_RESEND))
    else:
        line = "o=%s,release" % uid
        j["how"] = "release"
        tac.log("LND1: ship %s moved %.0f m in %d s with the game AI planner after %d resends: released to the plain "
                "game AI" % (uid, moved, LND1_PLAN_CHECK_S, LND1_PLAN_RESEND))
    tac.extra_lines.append(line)
    tac.line_pass.add(line)


def _own_move(tac, u, to, a, b):
    """One run move of the ship to `to`, facing from a to b (as the Z13z11b sail move)."""
    import twai_exec as X
    T = _T()
    ang = X.bearing_towards(a, b) or 0.0
    wid = max(float(u.get("width") or 0.0), T.SIEGE_SHIP_WIDTH_M)
    tac.extra_lines.append("o=%s,move,%.1f,%.1f,run,%.0f,%.0f" % (u["id"], to[0], to[1], ang, wid))


def own_start(tac, st, u, j, why):
    """Fix 08.12. (3), Tactician.hand_to_game hook (LND1_OWN_ON): no release. The ship stays under TWAI's controller in
    stage "self" (Z13z11b reads its kind there) and gets the bridge's landing probe once (fix 08.12. (4)): the beach
    point j["q"] lies on the map's landing hint line (type 19, picked by pick()), the land point j["land"] behind it.
    Fix 08.12. (12): a sailing ship farther than LND1_PROBE_NEAR_M from its water point takes the nearest beach it
    reaches by sea instead (switch_beach); the probe starts from there."""
    uid, now = u["id"], st["tick"]
    early = j.pop("early", False)   # fix 13.12. (LND1_EARLY_ON): handed over while sailing: no switch to a nearer beach
    row_end(tac, uid, state(tac))
    if (LND1_ROUTE_ON and j.get("stage") == "sail" and j.get("off") and _d(_p(u), j["off"]) > LND1_PROBE_NEAR_M
            and not early and switch_beach(tac, st, u, j, why, near=True)):
        return
    tac.hands_off.discard(uid)
    if getattr(tac, "ship_known", None) is None:   # Z13z11d as in hand_to_game: later new land units are landed troops
        tac.ship_known = {x["id"] for x in st["units"] if x["side"] == "A"}
    j.update(stage="self", t=now, own={"step": "probe", "t": now, "t0": now, "p": _p(u)})
    q, land = j["q"], j["land"]
    if LND1_PROBE_SKIP_ON and _probe_c() and _plan_can(tac, now):   # fix 09.12. (15): no probe, way C at once
        why2 = ("is still sailing, %.0f m off the beach point (early hand-over)" if early else
                "is at its turn point %.0f m off the beach point: probe ways B/B2 skipped (they never landed a ship)") % _d(_p(u), q)
        if LND1_LAST_ON and not early and LM.start(tac, st, u, j, j["own"], why2):   # fix 13.12. last metre, way_c follows
            return
        way_c(tac, st, u, j, why2)
        return
    tac.extra_lines.append("o=%s,land,%.1f,%.1f,%.1f,%.1f" % (uid, q[0], q[1], land[0], land[1]))
    tac.log("LND1s: ship %s %s: TWAI lands it itself, no release: landing probe at (%.0f, %.0f), %.0f m from the beach "
            "point (%.0f, %.0f) on the landing line, land point (%.0f, %.0f), up to %d s" % (
                uid, why, u["x"], u["z"], _d(_p(u), q), q[0], q[1], land[0], land[1], LND1_PROBE_S))


def way_c(tac, st, u, j, why2):
    """The way C hand-over of a ship in step "probe" or "last": the planner when it is free and rule B lets the ship land, else the ship
    waits at sea (step "sea", wait) and own_step retries. Was the inline block of own_start (the same code, fix 13.12.)."""
    o, uid = j["own"], u["id"]
    free = _plan_free(tac, j)
    if free and rb_gate(tac, st, u, j):   # fix 13.12. rule B gate (a wait here is logged by the gate)
        _plan_start(tac, st, u, j, o, why2)
    else:
        o.update(step="sea", wait=True)
        if LND1_RB_CALM_ON and rb_calm(tac, st):
            o["rb_held"] = True   # fix 15.12.: held for the land situation: the last metre starts anew when it is released
        if not free:
            tac.log("LND1s: ship %s %s; it waits there until the game AI planner is free (another ship with another "
                    "land point has it)" % (uid, why2))


def own_step(tac, st, u, j):
    """Fix 08.12. (3), Tactician.ship_handover hook for stage "self" (LND1_OWN_ON). The kind flip (troops landed) is
    Z13z11b's. Here (fix 08.12. (4)): the bridge's landing probe leads the ship (other orders for it wait there), TWAI
    sends nothing. LND1_PROBE_S after the land order (its own clock, not the rest of an older budget) one move back to
    the water point: the ship stays at sea under TWAI (step "sea", no release, no take-back loop). Fix 08.12. (5)
    (way C, LND1_PROBE_PLANNER_ON): instead of the sea move the ship alone goes to the game AI planner (step "planner"), under
    the pull guard (pull_check); a second ship with another land point waits at sea until the planner is free."""
    uid, now = u["id"], st["tick"]
    o = j.get("own")
    if o is None:
        own_start(tac, st, u, j, "is in the self stage")
        return
    pull_check(tac, st)
    if o["step"] == "last":   # fix 13.12. (LND1_LAST_ON): the last metre to the beach line, then way_c
        LM.step(tac, st, u, j, o)
        return
    if o["step"] == "planner":
        _plan_step(tac, st, u, j, o)
        return
    if o["step"] == "sea":
        if LND1_RB_CALM_ON and o.get("wait") and rb_calm(tac, st):
            o["rb_held"] = True   # fix 15.12.: waiting for the land situation (the last metre starts anew when it is released)
        if o.get("wait") and _plan_can(tac, now) and _plan_free(tac, j) and rb_gate(tac, st, u, j):
            if o.pop("rb_held", False) and LND1_LAST_ON and LM.start(tac, st, u, j, o, "the land situation allows the hand-over"):
                return   # fix 15.12.: from its water point the ship sails the last metre again
            _plan_start(tac, st, u, j, o, "retry after the army pull" if o.get("retry")
                        else "waited at sea until the game AI planner was free")
            return
        tac.notes[uid] = "ship stays at sea at its water point (%.0f, %.0f) under TWAI (no release)" % tuple(j["off"])
        return
    tac.notes[uid] = "TWAI lands the ship itself (landing probe) at the beach (%.0f, %.0f)" % (j["q"][0], j["q"][1])
    if now - o["t"] < LND1_PROBE_S:
        return
    moved, waited = _d(_p(u), o["p"]), now - o["t"]   # fix 08.12. (9): the wait is read before o["t"] moves to now
    wait = _plan_can(tac, now)
    if wait and _plan_free(tac, j) and rb_gate(tac, st, u, j):
        _plan_start(tac, st, u, j, o, "did not land in %d s of the landing probe (moved %.0f m)" % (waited, moved))
        return
    o.update(step="sea", t=now, wait=wait)
    _own_move(tac, u, j["off"], j["off"], j["q"])
    tac.log("LND1s: ship %s did not land in %d s of the landing probe (moved %.0f m, %.0f m from the beach point): it "
            "stays at sea at its water point (%.0f, %.0f) under TWAI, no release (owner 08.12.)%s" % (
                uid, waited, moved, _d(_p(u), j["q"]), j["off"][0], j["off"][1],
                "; it waits there until the game AI planner is free (another ship with another land point has it)"
                if wait else ""))


def _sail(tac, st, u, j, w, to, face):
    """Fix 08.12. (10): one run move of a sailing ship to `to` (facing to `face`), a new leg for sail_watch's checks and
    for Z13z11b's 40 s still window."""
    p, now = _p(u), st["tick"]
    _own_move(tac, u, to, to, face)
    w.update(mt=now, mp=p, dmin=_d(p, j["off"]), sp=p, went=False)
    j.update(n=max(1, j.get("n", 0)), chk=now, pc=p)


def _vias(tac, st, u, j):
    """Fix 08.12. (12): turn points of the sea route from the ship to its water point: None (no radar water: as before),
    False (no sea way to that water point, or too little water round it), [] (the straight way is sea) or the list."""
    m = getattr(tac, "city", None)
    if m is None or not j.get("off"):
        return None
    F = sea_field(tac, m, _p(u), state(tac))
    if F is None:
        return None
    off = tuple(j["off"])
    r = sea_route(F, off) if sea_clear(F["g"], off) else None
    return False if r is None else r


def _way(p, vias, off):
    pts = [tuple(p)] + [tuple(v) for v in vias] + [tuple(off)]
    return sum(_d(a, b) for a, b in zip(pts, pts[1:]))


def _route_go(tac, st, u, j, w, vias, why, d):
    """Fix 08.12. (12): the ship sails its sea route: turn point after turn point (sail_watch's via legs), then the water
    point."""
    vias = [tuple(v) for v in vias]
    w.update(via=vias[0], rt=vias[1:], kind="route")
    _sail(tac, st, u, j, w, vias[0], vias[1] if len(vias) > 1 else j["off"])
    tac.notes[u["id"]] = "ship sails round land over (%.0f, %.0f) to its water point (%.0f, %.0f)" % (
        vias[0][0], vias[0][1], j["off"][0], j["off"][1])
    tac.log("LND1s: ship %s %s it sails round over %s to its water point (%.0f, %.0f), %.0f m off, sea way %.0f m "
            "(fix 08.12. (12))" % (u["id"], why, ", ".join("(%.0f, %.0f)" % v for v in vias), j["off"][0], j["off"][1],
                                   d, _way(_p(u), vias, j["off"])))
    return ""


def switch_beach(tac, st, u, j, why, near=False, far=False):
    """Fix 08.12. (12): the ship gives its beach line up and takes the next beach it reaches by sea from where it stands
    (near: the nearest by sea way; else pick's total time; other own ships' beach points kept clear), at most
    LND1_ROUTE_SWITCH_N times per ship. True: it sails there, the sail stage starts anew (Z13z11b's clock and counters,
    sail_watch's budget); False: as before."""
    m = getattr(tac, "city", None)
    if not LND1_ROUTE_ON or m is None or j.get("swn", 0) >= LND1_ROUTE_SWITCH_N or not j.get("q"):
        return False
    uid, p, now, s = u["id"], _p(u), st["tick"], state(tac)
    tried = list(j.get("tried") or []) + ([] if far else [tuple(j["q"])])   # fix 15.12. far: the current beach may stay the pick
    others = [tuple(x["q"]) for k, x in (getattr(tac, "ship_hand", None) or {}).items()
              if k != uid and x.get("q") and x.get("stage") in ("sail", "self", "game")]
    try:
        r = pick(tac, st, m, p, _his(tac, st), s, u, city=True, avoid=others, sea=True, skip=tried, near=near)
        F = s.get("sea_f")
        if r is None or not r.get("routed") or F is None or (far and _d(r["q"], j["q"]) < 1.0):
            return False
        vias = [tuple(v) for v in (sea_route(F, r["off"]) or [])]
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 error (switch): %s: %s" % (type(e).__name__, e))
        return False
    old = j["q"]
    if r.get("hin"):
        _say_hin(tac, uid, r, " (switch)")
    j["tried"], j["swn"] = tried, j.get("swn", 0) + 1
    j.update(q=r["q"], off=r["off"], land=r["land"], stage="sail", t=now, n=1, chk=now, pc=p)
    j.pop("own", None)
    w = j["sw"] = {"off": tuple(r["off"]), "t0": now, "mt": now, "mp": p, "dmin": _d(p, r["off"]), "sp": p, "n": 0,
                   "via": None, "vias": 1, "rt": []}
    if vias:
        w.update(via=vias[0], rt=vias[1:], kind="route")
        _sail(tac, st, u, j, w, vias[0], vias[1] if len(vias) > 1 else r["off"])
    else:
        _sail(tac, st, u, j, w, r["off"], r["q"])
    tac.notes[uid] = "ship sails to the %s beach at (%.0f, %.0f) it reaches by sea" % (
        "nearest" if near else "next", r["q"][0], r["q"][1])
    tac.log("LND1s: ship %s %s: it gives the beach line of (%.0f, %.0f) up and takes the %s beach (%.0f, %.0f) it reaches "
            "by sea: water point (%.0f, %.0f), sea way %.0f m%s, %.0f m walk (switch %d of %d, fix 08.12. (12))" % (
                uid, why, old[0], old[1], "nearest" if near else "next", r["q"][0], r["q"][1], r["off"][0],
                r["off"][1], r["sea_m"], (" round over " + ", ".join("(%.0f, %.0f)" % v for v in vias)) if vias else
                " straight", r["walk"], j["swn"], LND1_ROUTE_SWITCH_N))
    return True


def sail_watch(tac, st, u, j, d):
    """Fix 08.12. (10), Tactician.ship_handover hook in the sail stage (owner test 20261208_204318, city Taras: the first
    sail order took both ships 400 m WEST, away from their water point, where they stood 60 s unseen by Z13z11b's 40 s
    still window; the landing probe then started 687 m off. The same move from there sailed them east: the game's sea
    path, not the order). d = distance to the water point. Returns "" (an order went out or the back leg runs: Z13z11b
    does nothing more this tick), a reason (hand the ship over now) or None (Z13z11b as before)."""
    if not LND1_SAIL_ON or not j.get("off"):
        return None
    T, uid, now, p = _T(), u["id"], st["tick"], _p(u)
    w = j.get("sw")
    if w is None or w.get("off") != tuple(j["off"]):   # the first tick (Z13z11b sends the order) or a new beach
        old = w or {}
        j["sw"] = {"off": tuple(j["off"]), "t0": old.get("t0", now), "mt": now, "mp": p, "dmin": d, "sp": p,
                   "n": old.get("n", 0), "via": None, "vias": old.get("vias", 0)}
        rt = state(tac).setdefault("route", {}).pop(uid, None) if LND1_ROUTE_ON else None
        if rt and rt.get("off") == tuple(j["off"]) and rt.get("vias"):   # fix (12): the straight way crosses land
            return _route_go(tac, st, u, j, j["sw"], rt["vias"], "starts, the straight way crosses land:", d)
        return None
    if uid not in state(tac)["pick"]:   # fix 13.12.: a city ship (no final() check): Row Hard, then the early hand-over
        row_try(tac, st, u, j, state(tac))
        if early_ok(tac, st, getattr(tac, "city", None), u, j):
            j["early"] = True
            return "is still sailing, %.0f m off the beach point (early hand-over, LND1 fix 13.12.)" % _d(p, j["q"])
    if j.get("hold") is not None:   # fix (7): a ship that keeps distance stands on purpose
        w.update(mt=now, mp=p)
        return None
    if _d(p, w["mp"]) >= LND1_SAIL_MOVE_M:
        w.update(mt=now, mp=p, went=True)
    w["dmin"] = min(w["dmin"], d)
    still = now - w["mt"] >= LND1_SAIL_STILL_S * (1 if w.get("went") else 2)   # a ship turns slowly after an order
    young = now - w["t0"] < LND1_SAIL_TOTAL_S
    via = w.get("via")
    if via is not None:
        if _d(p, via) > (LND1_ROUTE_VIA_M if w.get("kind") == "route" else LND1_SAIL_VIA_M) and not still and young:
            tac.notes[uid] = "ship sails round over (%.0f, %.0f) to its water point (%.0f, %.0f)" % (
                via[0], via[1], j["off"][0], j["off"][1])
            return ""
        rt = w.get("rt") or []
        if w.get("kind") == "route" and still and young and _d(p, via) > LND1_SAIL_VIA_M and d > LND1_PROBE_NEAR_M:
            why = "stands still %d s at (%.0f, %.0f), %.0f m short of its turn point (%.0f, %.0f)" % (
                now - w["mt"], p[0], p[1], _d(p, via), via[0], via[1])
            if w["n"] < 1:   # fix (12): once more to the same turn point (no straight goto over land)
                w["n"] += 1
                _sail(tac, st, u, j, w, via, rt[0] if rt else j["off"])
                tac.log("LND1s: ship %s %s: it sails to it again (re-sail %d of %d)" % (uid, why, w["n"],
                                                                                      LND1_SAIL_RESAIL_N))
                return ""
            if switch_beach(tac, st, u, j, why + " after re-sail %d" % w["n"]):
                return ""
        if rt and young:   # fix (12): the next turn point of its sea route
            w["via"] = rt.pop(0)
            _sail(tac, st, u, j, w, w["via"], rt[0] if rt else j["off"])
            tac.log("LND1s: ship %s %s the turn point (%.0f, %.0f): it sails on over (%.0f, %.0f) to its water point "
                    "(%.0f, %.0f)" % (uid, "stands still short of" if still else "reached", via[0], via[1],
                                      w["via"][0], w["via"][1], j["off"][0], j["off"][1]))
            return ""
        w["via"], w["rt"] = None, []
        _sail(tac, st, u, j, w, j["off"], j["q"])
        tac.log("LND1s: ship %s %s the %s point (%.0f, %.0f): it sails to its water point (%.0f, %.0f), %.0f m" % (
            uid, "stands still short of" if still else ("reached" if young else "gives up"),
            "turn" if w.get("kind") == "route" else "back", via[0], via[1], j["off"][0], j["off"][1], d))
        return ""
    if d <= T.SHIP_ARRIVE_M:
        return None
    if still and d <= LND1_PROBE_NEAR_M:
        return "stands still %d s, %.0f m from its water point (near enough, LND1 fix 08.12. (10))" % (now - w["mt"], d)
    left = w["n"] < LND1_SAIL_RESAIL_N and young
    if still and LND1_ROUTE_ON and getattr(tac, "city", None) is not None:   # fix (12): no repeat of a dead goto
        why = "stands still %d s at (%.0f, %.0f), %.0f m from its water point (%.0f, %.0f)" % (
            now - w["mt"], p[0], p[1], d, j["off"][0], j["off"][1])
        vias = _vias(tac, st, u, j)
        if vias and left:   # the straight way crosses land: round over the sea route (a re-sail)
            w["n"] += 1
            return _route_go(tac, st, u, j, w, vias, why + ", the straight way crosses land (re-sail %d of %d):" % (
                w["n"], LND1_SAIL_RESAIL_N), d)
        if (vias is False or w["n"] >= 1) and switch_beach(tac, st, u, j, why + (
                ", no sea way there" if vias is False else " after re-sail %d" % w["n"])):
            return ""
    if still and left:
        w["n"] += 1
        _sail(tac, st, u, j, w, j["off"], j["q"])
        tac.log("LND1s: ship %s stands still %d s at (%.0f, %.0f), %.0f m from its water point (%.0f, %.0f): it sails "
                "again (re-sail %d of %d)" % (uid, LND1_SAIL_STILL_S, p[0], p[1], d, j["off"][0], j["off"][1], w["n"],
                                              LND1_SAIL_RESAIL_N))
        return ""
    if d - w["dmin"] >= LND1_SAIL_AWAY_M and left:
        w["n"] += 1
        vias = _vias(tac, st, u, j) if LND1_ROUTE_ON and getattr(tac, "city", None) is not None else None
        if vias:   # fix (12): the sea route from here instead of a back point
            return _route_go(tac, st, u, j, w, vias, "sails away from its water point (%.0f m off, closest %.0f m), the "
                             "straight way crosses land (re-sail %d of %d):" % (d, w["dmin"], w["n"],
                                                                              LND1_SAIL_RESAIL_N), d)
        dx, dz = _norm(p[0] - w["sp"][0], p[1] - w["sp"][1])
        if w["vias"] < 1 and (dx or dz):   # once per ship: back past its start, against the wrong course
            b = (w["sp"][0] - dx * LND1_SAIL_BACK_M, w["sp"][1] - dz * LND1_SAIL_BACK_M)
            cl = getattr(tac, "clamp_to_map", None)
            b = tuple(cl(b)) if callable(cl) else b
            w["vias"] += 1
            _sail(tac, st, u, j, w, b, j["off"])
            w["via"] = b
            tac.log("LND1s: ship %s sails away from its water point (%.0f, %.0f): %.0f m off, closest %.0f m: it sails "
                    "back over (%.0f, %.0f), %.0f m beyond its start against its wrong course, then to the water point "
                    "(re-sail %d of %d)" % (uid, j["off"][0], j["off"][1], d, w["dmin"], b[0], b[1], LND1_SAIL_BACK_M,
                                            w["n"], LND1_SAIL_RESAIL_N))
        else:
            _sail(tac, st, u, j, w, j["off"], j["q"])
            tac.log("LND1s: ship %s sails away from its water point (%.0f, %.0f) again: %.0f m off: the sail order goes "
                    "out again (re-sail %d of %d)" % (uid, j["off"][0], j["off"][1], d, w["n"], LND1_SAIL_RESAIL_N))
        return ""
    if now - j["t"] >= T.SHIP_SAIL_MAX_S and d > LND1_PROBE_NEAR_M and young:
        more = max(1, min(LND1_SAIL_MORE_S, w["t0"] + LND1_SAIL_TOTAL_S - now))
        j["t"] = now - T.SHIP_SAIL_MAX_S + more   # Z13z11b's timeout comes again in `more` s (not past the total)
        tac.log("LND1s: ship %s is still %.0f m from its water point (%.0f, %.0f) after %d s: no landing probe this far "
                "out, it sails on (%d s more, at most %d s in all)" % (uid, d, j["off"][0], j["off"][1], now - w["t0"],
                                                                      more, LND1_SAIL_TOTAL_S))
    return None


def _plan_ships(tac):
    """Fix 08.12. (5): id -> job of every own ship that is with the game AI planner now (stage self, own step planner;
    the kind flip moves a landed ship to stage land)."""
    return {uid: j for uid, j in tac.ship_hand.items()
            if j.get("stage") == "self" and (j.get("own") or {}).get("step") == "planner"}


def _probe_c():
    """Fix 08.12. (9): the planner runs as probe way C (LND1_PROBE_PLANNER_ON; the owner's old general fallback
    was removed 09.12.): pull guard LND1_PROBE_PULL_N, one retry, LND1_PROBE_PLAN_MAX_S."""
    return bool(LND1_PROBE_PLANNER_ON)


def _plan_can(tac, now=None):
    """Fix 08.12. (5): switch on (fix (9): or probe way C), the bridge has the planner call, no army pull was seen in this
    battle (way C: before its one retry, not before LND1_PROBE_RETRY_S after the pull), and the pull guard can see (the
    E503R drift measure of twai_exec is on)."""
    import twai_exec as X
    cap = getattr(tac, "cap", None)
    s = state(tac)
    return bool(LND1_PROBE_PLANNER_ON and X.E503R_DRIFT_ON and cap and cap("planner")
                and not s.get("pulled") and (now is None or now >= s.get("retry_at", -1)))


def _plan_free(tac, j):
    """The bridge keeps one planner for the alliance (Z13y fix 09.12.), its defend point holds for every ship in it: a
    ship joins only when no ship with another land point (more than LND1_PLAN_SAME_M away) is with it."""
    lim = LND1_PLAN_SHARE_M if LND1_PLAN_SHARE_ON else LND1_PLAN_SAME_M   # fix 09.12. (16)
    return all(_d(x["land"], j["land"]) <= lim for x in _plan_ships(tac).values() if x is not j)


def _plan_land(tac, j):
    """Fix 09.12. (16): the defend point of a ship that joins the planner: the first ship's land point (one point for all)."""
    if LND1_PLAN_SHARE_ON:
        for x in _plan_ships(tac).values():
            if x is not j:
                return x["land"]
    return j["land"]


def _plan_start(tac, st, u, j, o, why):
    """Fix 08.12. (5): the ship alone goes to the game AI planner (the existing o=ID,defend = the bridge's planner_defend
    at the land point, as Z13z11b's hand_to_game), never a release. The stage stays "self", so Z13z11b's planner release,
    planner_check and watch() never act on it; the kind flip (troops landed) is Z13z11b's as before."""
    T, uid, now = _T(), u["id"], st["tick"]
    s, land = state(tac), _plan_land(tac, j)
    if not _plan_ships(tac) and now > s.get("plan_until", -1):   # a new guard window: drifts after this tick count
        s["plan_t0"] = now
        s["own_t"], s["own_chg"] = {}, set()   # fix 09.12. (16): TWAI's own order changes since the window opened
        s["p0"] = {x["id"]: _p(x) for x in st["units"]   # fix 08.12. (10): where the land units stood (pull_real)
                   if x.get("side") == "A" and x.get("kind") != "ship"}
        s["p0_r"] = {x["id"] for x in st["units"] if x["id"] in s["p0"] and x.get("routing")}   # start where it rallies
    line = "o=%s,defend,%.1f,%.1f,%.0f" % (uid, land[0], land[1], T.SHIP_DEFEND_R)
    tac.extra_lines.append(line)
    tac.line_pass.add(line)
    tac.hands_off.add(uid)
    LM.hand(tac, st, uid)   # fix 13.12.: the start of the pull window (the landed-after log)
    o.update(step="planner", t=now, p=_p(u), wait=False)
    s["plan_until"] = now + LND1_PULL_AFTER_S
    tac.resend_at = now + 1   # E503R drift fix 09.12.: every land order goes out again next tick
    if LND1_HOLD_ALL_ON:
        s["hold_due"] = True   # hold_all (commander hook, same tick) gives the order-less land units a hold
    c = _probe_c()
    tac.log("LND1p: ship %s %s%s: handed to the game AI planner (defend the land point (%.0f, %.0f), the ship only, no "
            "release); the pull guard watches the land units (%d drifting = the ship back to TWAI)%s" % (
                uid, "way C: " if c else "", why, land[0], land[1], LND1_PROBE_PULL_N if c else LND1_PULL_N,
                "; the bridge re-takes every scripted unit every tick" if c else ""))


def _plan_out(tac, st, u, j, o):
    """The ship leaves the planner: one run move to its water point (a move is the bridge's planner-out order,
    planner_drop), step "sea" under TWAI, no release."""
    uid = u["id"]
    tac.hands_off.discard(uid)
    o.update(step="sea", t=st["tick"], wait=False)
    _own_move(tac, u, j["off"], j["off"], j["q"])
    tac.line_pass.add(tac.extra_lines[-1])
    return uid


def _plan_step(tac, st, u, j, o):
    """Fix 08.12. (5): a ship with the planner. The guard window stays open; not landed in LND1_PROBE_PLAN_MAX_S: back to
    sea under TWAI (a planner that holds the ship forever would keep the pull risk and block the other ship)."""
    uid, now, s = u["id"], st["tick"], state(tac)
    if LND1_BEACH_ON and LM.beach(tac, st, u, j, o):   # fix 14.12.: beached, it cannot leave: no planner timeout
        if uid not in beach_back(tac, st):   # the army is still with the planner (another ship): the guard window stays open
            s["plan_until"] = now + LND1_PULL_AFTER_S
        tac.notes[uid] = "ship has beached with the game AI planner (defend (%.0f, %.0f)), the game lands its troops" % tuple(j["land"])
        return
    if LND1_RB_CALM_ON and LND1_RULEB_ON and rb_mode(tac, st)["mode"] == "r1" and rb_calm(tac, st):
        _plan_out(tac, st, u, j, o)   # fix 15.12.: the land situation is bad and the ship has not beached: back at its water point
        o["wait"] = True   # (own_step re-hands it when rb_gate says calm)
        tac.resend_at = now + 1
        tac.log("LND1 fix rule B: ship %s taken back from the game AI planner at its water point (%.0f, %.0f): the land situation "
                "is bad, it waits at sea (a beached ship stays)" % (uid, j["off"][0], j["off"][1]))
        return
    s["plan_until"] = now + LND1_PULL_AFTER_S
    tac.notes[uid] = "ship with the game AI planner (defend (%.0f, %.0f)), lands its troops; LND1p guard on" % tuple(
        j["land"])
    mx = LND1_PROBE_PLAN_MAX_S   # fix 08.12. (9): way C has its own time
    if now - o["t"] < mx:
        return
    moved = _d(_p(u), o["p"])
    _plan_out(tac, st, u, j, o)
    tac.log("LND1p: ship %s did not land in %d s with the game AI planner (moved %.0f m): back to TWAI at its water point "
            "(%.0f, %.0f), it stays at sea (no release)" % (uid, mx, moved, j["off"][0], j["off"][1]))


def _pending(tac, st, uid=None):
    """Rule B's "another ship is still sailing in" list (was inline in rb_gate, same code): ids other than uid whose job is stage
    "sail" or whose own step is "last", still ships with men."""
    by = st.get("by_id") or {x["id"]: x for x in st["units"]}
    return sorted(x for x, jj in tac.ship_hand.items() if x != uid and (jj.get("stage") == "sail"
                                                                        or (jj.get("own") or {}).get("step") == "last")
                  and (by.get(x) or {}).get("kind") == "ship" and (by.get(x) or {}).get("men", 0) > 0)


def beach_back(tac, st):
    """Fix 14.12. (LND1_BEACH_ON, owner 14.12.): the ship ids whose beaching gives the army back to TWAI: only when EVERY ship that is
    with the planner has beached (a ship that landed is gone from the planner set) and no other ship still sails in (rule B's _pending,
    the army is taken once). The first ship that beaches changes nothing. Empty otherwise and with the switch off. Never raises."""
    try:
        if not LND1_BEACH_ON:
            return set()
        plan, bs = _plan_ships(tac), LM.beached(tac)
        if not plan or any(k not in bs for k in plan) or _pending(tac, st):
            return set()
        return set(plan)
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 last metre error (beach_back): %r" % (e,))
        return set()


def hold_all(tac, ex, st, orders):
    """Fix 09.12. (LND1_HOLD_ALL_ON), commander hook before ex.order_lines: after a way C hand-over (hold_due, set by
    _plan_start) every own land unit that has no TWAI order yet (not in ex.last, not in this tick's orders) gets one
    walk order to its own spot, so the bridge has a scripted controller and re-takes it from the planner. Never raises."""
    try:
        s = tac.__dict__.get("_lnd1")
        _own_note(s, ex, st, orders)
        if not LND1_HOLD_ALL_ON or s is None or not s.pop("hold_due", False):
            return _busy_all(tac, ex, st, orders)
        ids = []
        for u in st["units"]:
            uid = u["id"]
            if (u.get("side") != "A" or u.get("kind") == "ship" or u.get("routing") or uid in orders
                    or uid in ex.last or uid in (getattr(tac, "ship_hand", None) or {})):
                continue
            orders[uid] = ("halt", float(u["x"]), float(u["z"]))
            ids.append(uid)
        if ids:
            tac.log("LND1p: %d units without an order get a hold before the hand-over (%s)" % (len(ids), ", ".join(ids[:8])))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1p error: hold_all: %r" % (e,))
    return _busy_all(tac, ex, st, orders)


BUSY_SENT = {}   # LND1 fix 12.12. (3): uid -> the busy run order of this tick (the executor sends it, see busy_send)


def busy_send(uid, o, prev=None):
    """LND1 fix 12.12. (3) (owner session 20261212_192130: the busy legs are LND1_BUSY_STEP_M 6 m, below the executor's
    RESEND_MOVE 25 m, so they never left the executor and the standing general was taken by the planner): True when o is
    the busy run order busy_run wrote for uid this tick and its target differs from the last sent order (prev) by more
    than 0.5 m (the same leg is not sent again every tick)."""
    if o is None or BUSY_SENT.get(uid) is not o:
        return False
    return prev is None or len(prev) < 3 or math.hypot(prev[1] - o[1], prev[2] - o[2]) > 0.5


def busy_run(tac, ex, st, orders):
    """Fix 11.12. (LND1_BUSY_ON, owner 11.12.), the last writer before the executor's order lines (called by hold_all):
    while a ship is with the game AI planner (way C) and LND1_BUSY_TAIL_S after the last one left it (flipped or taken
    back), every own land unit must execute a run move or an attack. A unit whose order is a hold, a halt, a keep or none
    gets a run move to its hold point; one that already stands there (LND1_BUSY_HERE_M) runs to a point LND1_BUSY_STEP_M
    beside it toward its facing and back, each time it arrives. Attack and other active orders stay. The pull rule is not
    touched (these orders are not counted as the tactician's own order change, see _own_note). Never raises."""
    try:
        s = tac.__dict__.get("_lnd1")
        if not LND1_BUSY_ON or s is None:
            return orders
        now = st["tick"]
        ships = _plan_ships(tac)
        b = s.setdefault("busy", {"until": -1, "on": False, "u": {}, "last": {}, "sent": 0, "ships": 0})
        back = beach_back(tac, st)   # fix 14.12.: every ship with the planner has beached: no busy ships, no tail
        if back:
            ships = {k: v for k, v in ships.items() if k not in back}
            b["until"] = -1
        if ships:
            b["until"] = now + LND1_BUSY_TAIL_S
            b["ships"] = max(b["ships"], len(ships))
        on = bool(ships) or now <= b["until"]
        if not on:
            if b["on"]:
                b["on"] = False
                tac.log("LND1 fix: busy window off (the %d ships flipped or are back with TWAI, %d busy orders sent, the land "
                        "units get their normal orders again)" % (b["ships"], b["sent"]))
                b["u"], b["last"], b["sent"], b["ships"] = {}, {}, 0, 0
            return orders
        b["live"] = now   # fix 15.12.: the busy window is open this tick (rb_resend reads it)
        hands = getattr(tac, "hands_off", None) or ()
        hand = getattr(tac, "ship_hand", None) or {}
        el = getattr(tac, "elevated", None)
        foes = [(u["x"], u["z"]) for u in st["units"] if u.get("side") == "E" and u.get("men", 1) > 0]
        last = getattr(ex, "last", None) or {}
        n = 0
        for u in st["units"]:
            uid = u["id"]
            if (u.get("side") != "A" or u.get("kind") == "ship" or u.get("men", 1) <= 0 or u.get("routing")
                    or uid in hands or uid in hand):
                continue
            o = orders.get(uid)
            if o is not None and o[0] not in ("keep", "halt", "move"):
                continue   # an attack (or zone, defend, release, occupy, attack_building): active or not ours, as it is
            if (el is not None and el(u) is True) or any(_d(_p(u), f) < LND1_BUSY_FOE_M for f in foes):
                continue   # on a wall, or in a fight: no jitter
            rec = b["u"].get(uid)
            ang, spot = None, None
            if o is None or o[0] == "keep":
                pv = last.get(uid)
                if pv is not None and pv is not b["last"].get(uid) and pv[0] in ("halt", "move") and len(pv) > 2:
                    spot = (pv[1], pv[2])
                    ang = pv[3] if pv[0] == "halt" and len(pv) > 3 else (pv[4] if len(pv) > 4 else None)
            elif o[0] == "halt":
                if len(o) > 2:
                    spot, ang = (o[1], o[2]), (o[3] if len(o) > 3 else None)
            else:   # a move: active while it has not arrived; at its target it is a hold point
                if _d(_p(u), (o[1], o[2])) > LND1_BUSY_HERE_M:
                    continue
                spot, ang = (o[1], o[2]), (o[4] if len(o) > 4 else None)
            if spot is None:   # no place of its own: where it stood when the window found it (stable while it runs)
                spot = rec["spot"] if rec else _p(u)
            if rec is None or _d(rec["spot"], spot) > 1.0:
                rec = b["u"][uid] = {"spot": spot, "tgt": None, "step": False,
                                     "ang": ang if ang is not None else u.get("bearing")}
            elif ang is not None:
                rec["ang"] = ang
            ang = rec["ang"]
            fx, fz = (math.sin(math.radians(ang)), math.cos(math.radians(ang))) if ang is not None else (0.0, 1.0)
            step = (spot[0] + fx * LND1_BUSY_STEP_M, spot[1] + fz * LND1_BUSY_STEP_M)
            if rec["tgt"] is None:
                rec["step"] = _d(_p(u), spot) <= LND1_BUSY_HERE_M
            elif _d(_p(u), rec["tgt"]) <= LND1_BUSY_ARRIVE_M:
                rec["step"] = not rec["step"]
            rec["tgt"] = step if rec["step"] else spot
            no = ("move", rec["tgt"][0], rec["tgt"][1], "run", ang)
            orders[uid] = no
            b["last"][uid] = no
            BUSY_SENT[uid] = no   # fix 12.12. (3): the executor sends it (busy_send)
            n += 1
        b["sent"] += n
        if not b["on"]:
            b["on"] = True
            tac.log("LND1 fix: busy window on (%d land units run while %d ships are with the planner)" % (n, len(ships)))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix error: busy_run: %r" % (e,))
    return orders


def _own_note(s, ex, st, orders):
    """Fix 09.12. (16) (city 20261209_030148: A1.8 sent east by TWAI, judged against its old target): while the guard window
    is open, remember each unit whose TWAI order changed (another move or attack target, ARB0b's order compare). The first
    order seen is compared with the executor's last order. Never raises."""
    try:
        if not LND1_PULL_OWN_ON or s is None or s.get("plan_t0") is None:
            return
        import twai_arbiter as ARB
        ot, chg = s.setdefault("own_t", {}), s.setdefault("own_chg", set())
        for uid, o in (orders or {}).items():
            if not o or o[0] == "keep" or uid[:1] != "A":
                continue
            prev = ot.get(uid) or (getattr(ex, "last", None) or {}).get(uid)
            if prev is not None and prev is ((s.get("busy") or {}).get("last") or {}).get(uid):
                prev = None   # fix 11.12.: LND1_BUSY_ON's run move is not a TWAI order change (the pull rule stays as it is)
            if prev is not None and prev[0] != "release" and not ARB._same(prev, o):
                chg.add(uid)
            ot[uid] = o
    except Exception:  # noqa: BLE001
        pass


def drift_seen(tac, st, msgs):
    """Fix 08.12. (5), commander hook (twai_general2, after the executor's order lines): msgs are this tick's E503R drift
    resends ("<id> <m> m from (x, z) after <m> m", twai_exec.Executor.drifting). While the pull guard's window is open
    (a ship with the planner, LND1_PULL_AFTER_S after) each id is kept with its tick. Never raises."""
    try:
        s = tac.__dict__.get("_lnd1")
        if msgs and s is not None:
            rb_note_drift(tac, st, s, msgs)   # fix 15.12. (LND1_RB_RESEND_ON): the drifted units get their order every tick
        if not msgs or s is None or s.get("plan_t0") is None:
            return
        now = st["tick"]
        if now <= s["plan_t0"] or now > s.get("plan_until", -1):
            return
        dr = s.setdefault("drift", {})
        for m in msgs:
            uid = str(m).split(" ", 1)[0]
            if LND1_PULL_OWN_ON and uid in s.get("own_chg", ()):
                tac.log("LND1p: the pull guard ignores the drift of %s: TWAI sent it a new order target (no pull)" % uid)
                continue
            why = pull_real(tac, st, s, uid, str(m)) if LND1_PULL_STRICT_ON else None
            if why:
                tac.log("LND1p: the pull guard ignores the drift of %s: %s" % (uid, why))
                continue
            dr[uid] = now
    except Exception as e:  # noqa: BLE001
        tac.log("LND1p error: drift_seen: %r" % (e,))


def _p0_rally(s, st):
    """Fix 08.12. (10): a unit that routes inside the guard window (or routed when it opened) gets the place where it
    rallies as its start point for pull_real (a rallied unit walking back past a street knot is no pull)."""
    p0 = s.get("p0")
    if not p0 or not LND1_PULL_STRICT_ON:
        return
    r = s.setdefault("p0_r", set())
    for x in st.get("units", ()):
        uid = x.get("id")
        if uid not in p0:
            continue
        if x.get("routing"):
            r.add(uid)
        elif uid in r:
            r.discard(uid)
            p0[uid] = _p(x)


_DRIFT_RE = re.compile(r"from \((-?\d+(?:\.\d+)?), (-?\d+(?:\.\d+)?)\)")


def pull_real(tac, st, s, uid, msg):
    """Fix 08.12. (10) (owner test 20261208_204318: guard N=1 fired twice on no pull): E503R's drift record keeps its
    closest distance across a new TWAI target (A1.2: a new street cav knot 60 m off, "after 56 m" while it stood still),
    and a street walk is measured against a knot the unit already passed (A1.7: on its way to its slot). A drift is a
    pull only when the unit moved LND1_PULL_AWAY_M since the guard window opened AND is that much farther from the drift
    target than it was then, and the target is no enemy (an attack is its own fight). Returns the reason to ignore it, or
    None (it counts; also when the message or the start position is unknown)."""
    g = _DRIFT_RE.search(msg)
    u = (st.get("by_id") or {}).get(uid) or next((x for x in st.get("units", ()) if x.get("id") == uid), None)
    p0 = (s.get("p0") or {}).get(uid)
    if g is None or u is None or p0 is None:
        return None
    tp, p = (float(g.group(1)), float(g.group(2))), _p(u)
    if any(x.get("side") != u.get("side") and _d(_p(x), tp) <= LND1_PULL_FOE_M for x in st.get("units", ())):
        return "its target is an enemy at (%.0f, %.0f) (an attack, its own fight)" % tp
    moved = _d(p, p0)
    if moved < LND1_PULL_AWAY_M:
        return "it moved only %.0f m since the guard window opened (a new TWAI target, no pull)" % moved
    away = _d(p, tp) - _d(p0, tp)
    if away < LND1_PULL_AWAY_M:
        return "it is only %.0f m farther from (%.0f, %.0f) than when the guard window opened (on its way, no pull)" % (
            away, tp[0], tp[1])
    return None


LND1_PULL_TEST_FILE = "twai_lnd1_pullfree_on.txt"   # owner 12.12. (test only): while this file is in the game or exchange
#                              folder the pull guard only logs, the ships stay with the planner (default: no file, guard as before)


def _pull_free(tac, st):
    """Owner 12.12. (test only): True while LND1_PULL_TEST_FILE exists (checked every 10 ticks). Never raises."""
    try:
        s = state(tac)
        if st["tick"] - s.get("pf_t", -99) >= 10:
            import os
            import twai_paths
            dirs = [twai_paths.game_dir(), os.path.join(os.environ.get("APPDATA", ""), "The Creative Assembly", "Rome2", "twai")]
            s["pf_t"], s["pf"] = st["tick"], any(d and os.path.isfile(os.path.join(d, LND1_PULL_TEST_FILE)) for d in dirs)
        return bool(s.get("pf"))
    except Exception:  # noqa: BLE001
        return False


# ---- rule B (fix 13.12., owner 13.12.): hand-over gate, ship fight, abort for important pulled units ------------------------
def _rb_say(tac, key, uid, text):
    """One log line per ship (or per unit) whenever its decision `key` changes. Never raises."""
    try:
        said = state(tac).setdefault("rb_said", {})
        if said.get(uid) != key:
            said[uid] = key
            tac.log("LND1 fix rule B: " + text)
    except Exception:  # noqa: BLE001
        pass


def rb_mode(tac, st):
    """Once per tick: {"mode": off|r1|r2|r3, "share", "n_foe", "trn"}. r1 main force on land; r2 main force on water and he has
    ships (port mode knows the transports, our fleet is not weak): war ships fight, transports land far; r3 main force on
    water, no ships of his (or weak, or no port state): landing has priority. Power from tac.power (STR1) via
    twai_landatt._aboard: ships (the troops aboard) over all own power. Never raises."""
    s = state(tac)
    c = s.get("rb")
    if c is not None and c["tick"] == st.get("tick"):
        return c
    c = {"tick": st.get("tick"), "mode": "off", "share": 0.0, "n_foe": 0, "trn": set()}
    try:
        if LND1_RULEB_ON:
            import twai_landatt as LA
            ap, lp = LA._aboard(tac, st, LA._ships(st))
            tot = ap + lp
            c["share"] = ap / tot if tot > 0 else 0.0
            c["n_foe"] = len(_his_ships(tac, st))
            sp = SPT.state(tac) if SPT.fresh(tac, st) else None
            if tot <= 0 or c["share"] < LND1_WATER_SHARE:
                c["mode"] = "r1"
            elif c["n_foe"] and sp is not None and sp.get("trn") is not None and not SPT.weak(tac, st):
                c["mode"], c["trn"] = "r2", set(sp["trn"])
            else:
                c["mode"] = "r3"
            if s.get("rb_mode") != c["mode"]:
                s["rb_mode"] = c["mode"]
                tac.log("LND1 fix rule B: %s: own power on ships %.0f%% of all (water share %.0f%%), player has %d ships%s" % (
                    c["mode"], 100.0 * c["share"], 100.0 * LND1_WATER_SHARE, c["n_foe"],
                    {"r1": ": main force on land, hand-over at once, abort only for an important pulled unit near an enemy",
                     "r2": ": main force on water, the war ships fight (NV), the transports land far from his ships",
                     "r3": ": main force on water, landing has priority, no abort"}[c["mode"]]))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_mode: %r" % (e,))
    s["rb"] = c
    return c


def rb_gate(tac, st, u, j):
    """True when ship u may go to the game AI planner now (way C start; the three call sites). Off: always True. Blocks:
    the army gives up (tac.hopeless, no new hand-over); R2 and a war ship (NV leads it); the bundle wait (a ship still
    sails to its turn point, the first ready ship waits at most LND1_BUNDLE_S so the army is taken once). Never raises."""
    if not LND1_RULEB_ON:
        return True
    try:
        uid, now, s = u["id"], st["tick"], state(tac)
        c = rb_mode(tac, st)
        if getattr(tac, "hopeless", False):
            _rb_say(tac, "hopeless", uid, "ship %s waits at its water point: the army gives up (hopeless battle), no new hand-over" % uid)
            return False
        if LND1_RB_CALM_ON and c["mode"] == "r1" and rb_calm(tac, st):   # fix 15.12. (owner 15.12.): the land situation is bad
            _rb_say(tac, "calm", uid, "ship %s waits at its water point: the land situation is bad, hand-over when it is calm" % uid)
            return False
        if c["mode"] == "r2" and uid not in c["trn"]:
            _rb_say(tac, "fight", uid, "ship %s fights: main force on water (%.0f%% of the power), player has %d ships" % (
                uid, 100.0 * c["share"], c["n_foe"]))
            return False
        if _plan_ships(tac):
            s.pop("rb_first", None)   # the army is taken already: later ships join
        else:
            pend = _pending(tac, st, uid)   # fix 14.12.: the same list, now a function (beach_back reads it too)
            first = s.setdefault("rb_first", now)
            if pend and now - first < LND1_BUNDLE_S and not LND1_EARLY_ON and not foe_near(tac, st, u):   # fix 13.12.
                _rb_say(tac, "bundle", uid, "ship %s waits up to %d s for %s (still sailing to the turn point): the army is "
                        "taken once" % (uid, LND1_BUNDLE_S, ", ".join(pend)))
                return False
            s.pop("rb_first", None)
        _rb_say(tac, "go:" + c["mode"], uid, "ship %s hand-over to the planner: %s" % (uid, {
            "r1": "main force on land, no wait; the guard watches the pulled units",
            "r2": "transport of a fleet that is not fighting, lands far from his ships",
            "r3": "landing has priority"}.get(c["mode"], c["mode"])))
        return True
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_gate: %r" % (e,))
        return True


def _rb_bad_why(tac, st):
    """Fix 15.12. (LND1_RB_CALM_ON, owner 15.12.): the reasons why the land situation is bad or worsening NOW, from existing measures
    only, joined by "; " ("" = calm). (1) the army power ratio (twai_posture.ratio) under LND1_RB_RATIO and below its value
    LND1_RB_FALL_S s ago (the history is kept here, every tick); (2) an own line 1 unit in melee whose local strength
    (twai_caution.ratio_of over twai_gangpower.strength) is under LND1_RB_LOSE_R; (3) UF1's loss signal (twai_underfire._lossy) on at
    least UF1_MIN_UNITS own units out of melee; (4) GU2: the give-up profile allows a hopeless verdict (twai_giveup.allows on the
    verdict's last measurement, GIVEUP_ON). tac.hopeless itself is rb_gate's and rb_giveup's. Never raises."""
    why = []
    now, s = st["tick"], state(tac)
    try:
        r = _land_ratio(tac, st)[0]
        if r is not None:
            h = s.setdefault("rb_rh", [])
            if h and h[-1][0] == now:
                h.pop()
            h.append((now, r))
            while len(h) > 2 and now - h[1][0] >= LND1_RB_FALL_S:
                h.pop(0)
            if r < LND1_RB_RATIO and now - h[0][0] >= LND1_RB_FALL_S and r < h[0][1]:
                why.append("army power ratio %.2f, falling (%.2f %d s ago)" % (r, h[0][1], now - h[0][0]))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: ratio: %r" % (e,))
    try:
        foes = _his(tac, st)
        if foes:
            import twai_caution as CA
            for u in tac.with_role(st, "line1"):
                cs = tac.contacts(u, foes)
                if not cs:
                    continue
                e = min(cs, key=lambda x: _d(_p(x), _p(u)))
                k = CA.ratio_of(tac, st, u, e, "rider_foot", foes)
                if k is not None and k < LND1_RB_LOSE_R:
                    why.append("%s in melee, losing (strength %.2f)" % (u["id"], k))
                    break
        import twai_underfire as UF
        n = sum(1 for u in tac.own(st) if UF._lossy(tac, u, now) and not tac.contacts(u, foes))
        if n >= UF.UF1_MIN_UNITS:
            why.append("%d units lose men under fire (UF1)" % n)
        import twai_giveup as GU
        ind = getattr(getattr(tac, "verdict", None), "ind", None)
        if GU.GIVEUP_ON and ind and GU.allows(GU.profile(tac), ind) and GU.contact_ok(tac, st):
            why.append("GU2: balance %.2f, own losses %.0f %% (a give-up would be allowed)" % (ind["balance"], GU.own_losses(ind)))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: signals: %r" % (e,))
    return "; ".join(why)


def _land_ratio(tac, st):
    """Fix 15.12. (LND1_RB_NEED_ON, owner 15.12.): (ratio, walls) of the own LAND army (units not on ships) against the player's army,
    once per tick: twai_posture.ratio (stats power, the PS1 / posture ratio; his full army). Inside a walled city (tac.siege_def, the
    existing siege defence flag) the own power counts LND1_RB_WALLS_K times. (None, walls) without a ratio. Never raises."""
    s = state(tac)
    c = s.get("rb_lr")
    if c is not None and c[0] == st["tick"]:
        return c[1], c[2]
    r, walls = None, False
    try:
        import twai_posture as PO
        r = PO.ratio(tac, st)
        sd = getattr(tac, "siege_def", None)
        walls = bool(LND1_RB_NEED_ON and callable(sd) and sd())
        if r is not None and walls:
            r *= LND1_RB_WALLS_K
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: land ratio: %r" % (e,))
    s["rb_lr"] = (st["tick"], r, walls)
    return r, walls


def _rb_near(tac, st):
    """Fix 15.12.: "" or the text of an own important unit (rb_role, as the rule B abort) with an enemy land unit within LND1_ABORT_FOE_M. Never raises."""
    try:
        foes = _his(tac, st)
        if not foes:
            return ""
        for u in tac.own(st):
            role = rb_role(tac, st, u, foes)
            if role:
                d = min(_d(_p(u), _p(e)) for e in foes)
                if d <= LND1_ABORT_FOE_M:
                    return "%s (%s) has an enemy %.0f m away" % (u["id"], role, d)
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: near: %r" % (e,))
    return ""


def rb_calm(tac, st):
    """Fix 15.12. (LND1_RB_CALM_ON and LND1_RB_NEED_ON, owner 15.12.), once per tick (Tactician.step hook in groups / attack, plus rb_gate,
    _plan_step and the last metre's may_land): True while the ships must wait at sea in rule B R1. Needs rule B, mode r1 and an own
    ship with a landing job (else False, nothing kept). Two inputs, both with LND1_RB_CALM_S s hysteresis:
    bad = a bad or worsening land signal (_rb_bad_why); near = an important own unit with an enemy land unit within LND1_ABORT_FOE_M.
    The land ratio (_land_ratio) decides how much they count: needed (under LND1_RB_NEED_R, hysteresis LND1_RB_NEED_LOW after a not
    needed phase): land at once, wait only while bad, and with a ratio under LND1_RB_FAR_R (needed most) never wait but land far
    (s["rb_cal"]["far"], read by pick and rb_far_ships). Not needed: wait while bad or near, hand over when calm. Logs each change
    once. NEED off: the bad signals only (the first version). Never raises."""
    s, now = state(tac), st["tick"]
    c = s.setdefault("rb_cal", {"tick": -1, "hold": False, "far": False, "nn": False, "bad": None, "near": None, "key": None})
    if c["tick"] == now:
        return c["hold"]
    c["tick"] = now
    try:
        if not (LND1_RB_CALM_ON and LND1_RULEB_ON) or not getattr(tac, "ship_hand", None) or rb_mode(tac, st)["mode"] != "r1":
            c.update(hold=False, far=False)
            return False
        r, walls = _land_ratio(tac, st)
        nn = False
        if LND1_RB_NEED_ON and r is not None:
            nn = r >= (LND1_RB_NEED_LOW if c["nn"] else LND1_RB_NEED_R)
        far = bool(LND1_RB_NEED_ON and r is not None and not nn and r < LND1_RB_FAR_R)
        c.update(nn=nn, far=far)
        key = ("far" if far else "nn" if nn else "need") if LND1_RB_NEED_ON and r is not None else None
        if key != c["key"] and key is not None:
            c["key"] = key
            tac.log("LND1 fix rule B: land ratio %.2f (walls x%.1f: %s): %s" % (r, LND1_RB_WALLS_K, "yes" if walls else "no", {
                "far": "needed most, ships land far from the fight (no wait for calm)",
                "nn": "not needed, ships land when calm",
                "need": "needed, ships land at once (wait only while the situation is bad)"}[key]))
        why = _rb_bad_why(tac, st)
        if why:
            c["bad"] = now
        near = _rb_near(tac, st) if nn else ""
        if near:
            c["near"] = now
        held_bad = c["bad"] is not None and now - c["bad"] < LND1_RB_CALM_S
        held_near = nn and (bool(near) or (c["near"] is not None and now - c["near"] < LND1_RB_CALM_S))
        hold = (held_bad and not far) or held_near
        if hold and not c["hold"]:
            tac.log("LND1 fix rule B: %s: ships wait at sea" % (
                ("land situation bad (%s)" % why) if held_bad and not far else
                ("land ratio %.2f, not needed, enemy near (%s)" % (r, near))))
        elif c["hold"] and not hold:
            tac.log("LND1 fix rule B: land situation calm again (no bad signal%s for %d s): hand-over" % (
                " and no enemy near" if nn else "", LND1_RB_CALM_S))
        c["hold"] = hold
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_calm: %r" % (e,))
        c.update(hold=False, far=False)
    return c["hold"]


def rb_far_ships(tac, st):
    """Fix 15.12. (owner 15.12.): the ratio is under LND1_RB_FAR_R (rb_calm's far): every own ship that has not handed over (stage sail,
    or at sea waiting under TWAI) and did not get this once yet takes the beach farthest from the enemy land units (pick reads the
    far flag; switch_beach far=True may keep its current beach if that is the farthest). A ship already in its last metre or with the
    planner is not touched. Never raises."""
    try:
        s = state(tac)
        if not (s.get("rb_cal") or {}).get("far"):
            return
        by = st.get("by_id") or {x["id"]: x for x in st["units"]}
        for uid, j in sorted((getattr(tac, "ship_hand", None) or {}).items()):
            u = by.get(uid)
            o = j.get("own") or {}
            if (u is None or u.get("kind") != "ship" or (u.get("men") or 0) <= 0 or j.get("far")
                    or not (j.get("stage") == "sail" or (j.get("stage") == "self" and o.get("step") == "sea" and o.get("wait")))):
                continue
            j["far"] = True
            switch_beach(tac, st, u, j, "lands far from the fight (land ratio under %.1f, needed most)" % LND1_RB_FAR_R, far=True)
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_far_ships: %r" % (e,))


def rb_note_drift(tac, st, s, msgs):
    """Fix 15.12. (LND1_RB_RESEND_ON), called by drift_seen with this tick's E503R drift msgs: while the busy window is open in rule B
    R1 every drifted unit is kept in s["rb_drift"] (first drift tick); rb_resend sends it its order every tick. Never raises."""
    try:
        if not LND1_RB_RESEND_ON or not LND1_RULEB_ON or (s.get("busy") or {}).get("live") != st["tick"]:
            return
        if rb_mode(tac, st)["mode"] != "r1":
            return
        d = s.setdefault("rb_drift", {})
        for m in msgs:
            uid = str(m).split(" ", 1)[0]
            if uid not in d:
                d[uid] = st["tick"]
                tac.log("LND1 fix rule B: %s drifted while the ships are with the planner: it gets its own order every tick "
                        "until the busy window ends" % uid)
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_note_drift: %r" % (e,))


def rb_resend(tac, ex, st, orders):
    """Fix 15.12. (LND1_RB_RESEND_ON, owner 15.12.), after busy_run in the same hook (hold_all): while the busy window is open every
    unit in s["rb_drift"] has its entry in ex.last dropped, so the executor sends its current order again this tick (as resend_all
    does once). Not for a unit busy_run itself ordered this tick, a ship, a unit in hands_off, one with an enemy within LND1_BUSY_FOE_M
    (a fight), or one without an order (keep, release). The set is cleared when the window ends. Never raises."""
    try:
        s = tac.__dict__.get("_lnd1")
        if not LND1_RB_RESEND_ON or s is None or not s.get("rb_drift"):
            return orders
        if (s.get("busy") or {}).get("live") != st["tick"]:
            tac.log("LND1 fix rule B: busy window over: %d drifted units got their order every tick (%d resends)" % (
                len(s["rb_drift"]), s.get("rb_rs", 0)))
            s.pop("rb_drift", None)
            s["rb_rs"] = 0
            return orders
        by = st.get("by_id") or {x["id"]: x for x in st["units"]}
        hands, hand = getattr(tac, "hands_off", None) or (), getattr(tac, "ship_hand", None) or {}
        foes = [_p(x) for x in st["units"] if x.get("side") == "E" and (x.get("men") or 0) > 0]
        last = getattr(ex, "last", None)
        if last is None:
            return orders
        for uid in sorted(s["rb_drift"]):
            u, o = by.get(uid), orders.get(uid)
            if (u is None or o is None or o[0] in ("keep", "release") or (u.get("men") or 0) <= 0 or u.get("routing")
                    or u.get("kind") == "ship" or uid in hands or uid in hand or o is BUSY_SENT.get(uid)
                    or any(_d(_p(u), f) < LND1_BUSY_FOE_M for f in foes)):
                continue
            if last.pop(uid, None) is not None:
                s["rb_rs"] = s.get("rb_rs", 0) + 1
            (getattr(ex, "drift", None) or {}).pop(uid, None)   # E503R's drift record starts new
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_resend: %r" % (e,))
    return orders


def _busy_all(tac, ex, st, orders):
    """Fix 15.12.: busy_run, then rb_resend (the same hook, hold_all's two exits)."""
    return rb_resend(tac, ex, st, busy_run(tac, ex, st, orders))


def rb_giveup(tac, st):
    """Rule B case 5 (LND1_RB_WITHDRAW_ON), Tactician.step hook (groups, every tick): once the army gives up (tac.hopeless, sticky)
    every own ship still afloat gets a withdraw due. A ship with the game AI planner leaves it first (the existing _plan_out
    move), its withdraw is due one tick later. Log once per ship. Never raises."""
    try:
        if not LND1_RB_WITHDRAW_ON or not getattr(tac, "hopeless", False):
            return
        s, now = state(tac), st["tick"]
        wd = s.setdefault("rb_wd", {})
        for u in st["units"]:
            uid = u["id"]
            if u.get("side") != "A" or u.get("kind") != "ship" or (u.get("men") or 0) <= 0 or uid in wd or uid in LM.beached(tac):
                continue   # fix 14.12.: a beached ship cannot withdraw any more
            j = (getattr(tac, "ship_hand", None) or {}).get(uid) or {}
            if uid in _plan_ships(tac):
                _plan_out(tac, st, u, j, j["own"])
                j["own"]["wait"] = True
                wd[uid] = {"due": now + 1, "next": 0, "ho": False}
                where = "with the game AI planner, leaves it first (one move to its water point)"
            else:
                wd[uid] = {"due": now, "next": 0, "ho": False}
                where = "sailing to the beach" if j.get("stage") in ("sail", "wait", "near") else "at sea"
            tac.log("LND1 fix rule B: give-up: ship %s withdraws, the army gave up (%s)" % (uid, where))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_giveup: %r" % (e,))


def rb_wd_lines(tac, st, out):
    """Rule B case 5, Commander.tick hook after the sea / port lines: `out` without any other line for a ship that withdraws, plus
    its o=ID,withdraw line (first when due, then every LND1_RB_WD_RESEND_S s while it is still a ship). The ship goes into
    hands_off. A unit that landed (kind no longer ship) leaves the list and hands_off: it is a land unit now. Never raises."""
    try:
        s = tac.__dict__.get("_lnd1")
        wd = (s or {}).get("rb_wd")
        if not LND1_RB_WITHDRAW_ON or not wd:
            return out
        now, by = st["tick"], st.get("by_id") or {x["id"]: x for x in st["units"]}
        cap = getattr(tac, "cap", None)
        mine = set()
        for uid in sorted(wd):
            e, u = wd[uid], by.get(uid)
            if u is None or u.get("kind") != "ship" or (u.get("men") or 0) <= 0:
                if e["ho"]:
                    tac.hands_off.discard(uid)
                wd.pop(uid)
                if u is not None and (u.get("men") or 0) > 0:
                    tac.log("LND1 fix rule B: give-up: %s landed, it is a land unit now and follows the army" % uid)
                continue
            if now >= e["due"]:
                mine.add(uid)
        if not mine:
            return out
        out = [l for l in out if l[2:].split(",", 1)[0] not in mine]
        for uid in sorted(mine):
            e = wd[uid]
            if e["ho"] and now < e["next"]:
                continue
            if cap and not cap("withdraw"):
                continue
            out.append("o=%s,withdraw" % uid)
            e.update(next=now + LND1_RB_WD_RESEND_S, ho=True)
            tac.hands_off.add(uid)
        return out
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_wd_lines: %r" % (e,))
        return out


def rb_role(tac, st, u, foes):
    """The important role of own land unit u (what the commander board and the tactician call it), else None: the general,
    the general's guard (roles guard, GE3 memory), line 1 (tac.roles), a wall, block, street or door holder or a unit on the
    wall (twai_genabil.GA3_IMPORTANT_*, GA3's own list), a unit in melee (twai_detail.in_melee). Reserve, waiting riders and
    skirmishers not in contact are not important. Never raises."""
    try:
        uid = u["id"]
        if tac.is_general(u):
            return "general"
        r = (getattr(tac, "roles", None) or {}).get(uid)
        if r in ("guard", "general") or uid in (getattr(tac, "ge3", None) or {}):
            return "guard"
        import twai_genabil as GA
        if r in GA.GA3_IMPORTANT_ROLES:
            return r
        sr = (getattr(tac, "siege_roles", None) or {}).get(uid, ("",))[0]
        if sr in GA.GA3_IMPORTANT_SIEGE:
            return sr
        if tac.elevated(u) is True:
            return "wall"
        import twai_detail as DET
        if DET.in_melee(tac, st, u, foes):
            return "melee"
    except Exception:  # noqa: BLE001
        pass
    return None


def rb_fighters(tac, st, trn):
    """Owner 13.12. (LND1_RB_NO_RETRY_ON): after a final rule B abort the own war ships with a landing job (not the transports
    `trn`, not one the planner holds) fight the player's ships: twai_seaport.led_ids adds them. Never raises."""
    try:
        if not (LND1_RULEB_ON and LND1_RB_NO_RETRY_ON and state(tac).get("rb_final")):
            return set()
        by = st.get("by_id") or {x["id"]: x for x in st["units"]}
        return {x for x, j in (getattr(tac, "ship_hand", None) or {}).items()
                if (by.get(x) or {}).get("kind") == "ship" and (by.get(x) or {}).get("men", 0) > 0 and x not in (trn or set())
                and (j.get("own") or {}).get("step") != "planner"}
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix error: rb_fighters: %r" % (e,))
        return set()


def rb_abort_ids(tac, st, ids):
    """Rule B for the pull guard: of the pulled land units `ids` the ones that abort the landing (R1 only: an important unit
    with an enemy land unit within LND1_ABORT_FOE_M). The others get one log line per unit and reason: the landing goes on.
    R2 and R3 never abort. Never raises."""
    out = []
    try:
        c = rb_mode(tac, st)
        by = st.get("by_id") or {x["id"]: x for x in st["units"]}
        foes = _his(tac, st)
        for uid in ids:
            u = by.get(uid)
            if u is None or (u.get("men") or 0) <= 0:
                continue
            if c["mode"] != "r1":
                _rb_say(tac, "w:" + uid, "p" + uid, "%s pulled, main force on water: landing has priority, no abort: landing goes on" % uid)
                continue
            role = rb_role(tac, st, u, foes)
            d = min((_d(_p(u), _p(e)) for e in foes), default=None)
            if role and d is not None and d <= LND1_ABORT_FOE_M:
                tac.log("LND1 fix rule B: abort, %s (%s) pulled with enemy %.0f m" % (uid, role, d))
                out.append(uid)
            else:
                _rb_say(tac, "go:%s:%s" % (bool(role), d is not None and d <= LND1_ABORT_FOE_M), "p" + uid,
                        "%s pulled, not important or no enemy within %.0f m: landing goes on" % (uid, LND1_ABORT_FOE_M))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 fix rule B error: rb_abort_ids: %r" % (e,))
    return out


def pull_check(tac, st):
    """Fix 08.12. (5), the pull guard (owner 08.12.: the planner must not send the land army to one spot, 20261208_111206):
    LND1_PULL_N or more own land units (ships and landed troops on their join walk not counted) drifted off their
    unchanged TWAI target since the planner hand-over: every ship with the planner gets one move to its water point
    (planner out), the land orders go out again (resend_at), and no ship goes to the planner again in this battle."""
    s = state(tac)
    t0 = s.get("plan_t0")
    if s.get("pulled") or t0 is None:
        return
    _p0_rally(s, st)
    if beach_back(tac, st):   # fix 14.12.: every ship with the planner has beached: nothing can leave, the guard is off
        return
    skip = set(tac.ship_hand) | set(getattr(tac, "ship_join", None) or {})
    ids = sorted(x for x, k in (s.get("drift") or {}).items() if k > t0 and x not in skip
                 and not (LND1_PULL_OWN_ON and x in s.get("own_chg", ())))
    c = _probe_c()   # fix 08.12. (9): way C, the first drifting land unit is the pull, one retry
    if len(ids) < (LND1_PROBE_PULL_N if c else LND1_PULL_N):
        return
    if _pull_free(tac, st):   # owner 12.12. (test only): log the pull, keep the ships with the planner
        key = tuple(ids)
        if s.get("pf_said") != key:
            s["pf_said"] = key
            tac.log("LND1 test: pull seen (%s drifted since the hand-over), guard off by %s: the ships stay with the planner"
                    % (", ".join(ids), LND1_PULL_TEST_FILE))
        return
    if LND1_RULEB_ON:   # fix 13.12. rule B: only an important pulled unit near an enemy aborts, else the landing goes on
        ids = rb_abort_ids(tac, st, ids)
        if not ids:
            return
    retry = c and s.get("c_pulls", 0) < LND1_PROBE_RETRY_N   # fix 08.12. (10): was one retry
    if LND1_RULEB_ON and LND1_RB_NO_RETRY_ON:   # owner 13.12.: a rule B abort (important unit, enemy near) is final
        retry, s["rb_final"] = False, True
    s["c_pulls"] = s.get("c_pulls", 0) + 1
    by = st.get("by_id") or {x["id"]: x for x in st["units"]}
    bch = LM.beached(tac)   # fix 14.12.: a beached ship cannot leave (empty with LND1_BEACH_ON off)
    jobs = [(x, j) for x, j in sorted(_plan_ships(tac).items()) if (by.get(x) or {}).get("kind") == "ship" and x not in bch]
    back = [_plan_out(tac, st, by[x], j, j["own"]) for x, j in jobs]
    tac.resend_at = st["tick"] + 1
    if retry:
        s.update(plan_t0=None, drift={}, retry_at=st["tick"] + LND1_PROBE_RETRY_S)
        for _x, j in jobs:
            j["own"].update(wait=True, retry=True)
        tac.log("LND1p: army pulled: %d own land unit(s) left their unchanged TWAI targets (%s) since the way C hand-over: "
                "ship %s back to TWAI at its water point (no release), the land orders go out again; way C is tried once "
                "more in %d s" % (len(ids), ", ".join(ids[:6]), ", ".join(back) or "(none left)", LND1_PROBE_RETRY_S))
        return
    s["pulled"] = True
    tac.log("LND1p: army pulled: %d own land units left their unchanged TWAI targets (%s) since the planner hand-over: "
            "ship %s back to TWAI at its water point (no release), the land orders go out again, no ship goes to the "
            "game AI planner again in this battle%s" % (len(ids), ", ".join(ids[:6]), ", ".join(back) or "(none left)",
                                                        " (rule B abort with an enemy near: final, owner 13.12.; war ships fight "
                                                        "the player's ships if he has any)" if s.get("rb_final") else ""))


def _say_hin(tac, uid, r, why=""):
    """Fix 09.12. (13): the log line of a pick in a walled city."""
    tac.log("LND1: walled city: harbour beach inside the walls (%.0f, %.0f) for ship %s%s: water point (%.0f, %.0f)%s, "
            "sea way %.0f m, %.0f m walk, in all %.0f s (owner 09.12., fix 09.12. (13))" % (
                r["q"][0], r["q"][1], uid, why, r["off"][0], r["off"][1],
                " (no water point with a sea way at this beach: the nearest sea point the ship reaches)" if r.get("snap")
                else "", r["sea_m"], r["walk"], r["t_total"]))


def say_harbour(tac, q, n=0):
    """Fix 09.12. (13): twai_landatt's log lines of the attacker's landing places in a walled city (LND1 prefix here)."""
    if q is None:
        tac.log("LND1: walled city: no harbour beach inside the walls on this map, the old beach choice (fix 09.12. (13))")
    else:
        tac.log("LND1: walled city: harbour beach inside the walls (%.0f, %.0f) first of %d inside landing places "
                "(attack, fix 09.12. (13))" % (q[0], q[1], n))


def city_target(tac, st, u):
    """Owner 09.12.: the city ship hand-over (Tactician.ship_handover, Z13z11b) takes its beach from pick() too: (beach
    point, water point T.SHIP_OFF_M off it, land point) or None (then the old Tactician.beach_target decides)."""
    if not (LND1_ON and LND1_CITY_ON):
        return None
    try:
        m = getattr(tac, "city", None)
        if m is None:
            return None
        s = state(tac)
        r = pick(tac, st, m, _p(u), _his(tac, st), s, u, city=True, sea=LND1_ROUTE_ON)
        if r is None:
            return None
        if r.get("hin"):
            _say_hin(tac, u["id"], r)
        tac.log("LND1: city ship %s picks the beach (%.0f, %.0f): %s, %.0f m walk, in all %.0f s, sea margin %s s, %s "
                "(owner 09.12.)" % (
                    u["id"], r["q"][0], r["q"][1], "safe" if r["safe"] else "no safe beach, the largest margin", r["walk"],
                    r["t_total"], "none" if r["sea_s"] >= 1e8 else "%.0f" % r["sea_s"], foe_txt(r["margin"], r["r"]) if
                    LND1_FAR_BEACH_ON and r["margin"] >= 1e8 else "closest enemy %.0f m beyond his reach" % r["margin"]))
        if r.get("routed") and s.get("sea_f") is not None:   # fix 08.12. (12): sail_watch sends the route
            vias = [tuple(v) for v in (sea_route(s["sea_f"], r["off"]) or [])]
            s.setdefault("route", {})[u["id"]] = {"off": tuple(r["off"]), "vias": vias}
            tac.log("LND1: city ship %s: sea way %.0f m to its water point (%.0f, %.0f) over the radar water, %s, at "
                    "least %.0f m of water round the point (fix 08.12. (12))" % (
                        u["id"], _way(_p(u), vias, r["off"]), r["off"][0], r["off"][1],
                        ("round land over " + ", ".join("(%.0f, %.0f)" % v for v in vias)) if vias else "straight",
                        LND1_ROUTE_CLEAR_M))
        elif LND1_ROUTE_ON:
            tac.log("LND1: city ship %s: no water point with %.0f m of radar water and a sea way, straight sail as before (fix "
                    "08.12. (12))" % (u["id"], LND1_ROUTE_CLEAR_M))
        return r["q"], r["off"], r["land"]
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 error (city): %s: %s" % (type(e).__name__, e))
        return None


def gather_point(tac, st, uid):
    """Fix 11.12. (LND1_GATHER_ON), Tactician.start_join hook: the gather point of a landed ship unit of an attack, or None."""
    if not (LND1_GATHER_ON and LND1_ATT_ON and LND1_OWN_ON):
        return None
    import twai_landatt as LA
    return LA.gather_point(tac, st, uid)


def gather_step(tac, st, uid, r):
    """Fix 11.12. (LND1_GATHER_ON), Tactician.join_groups hook: True = this landed unit leaves the gather and attacks."""
    import twai_landatt as LA
    return LA.gather_step(tac, st, uid, r)


def attack(tac, st, foes, used):
    """Fix 08.12. (6), Tactician.siege_attack_finish hook (before SiegeAttack.step): the attacker's ships in a walled
    city (twai_landatt); their bridge lines leave through attack_lines()."""
    import twai_landatt as LA
    rb_giveup(tac, st)   # fix 13.12. rule B case 5 (the siege attack path does not run groups)
    rb_calm(tac, st)   # fix 15.12.: the land situation signals every tick (history for the ratio)
    rb_far_ships(tac, st)   # fix 15.12.: land ratio under 1.0: the ships take the far beach
    return LA.groups(tac, st, foes, used, capture=True)


def attack_lines(tac):
    """Fix 08.12. (6), Tactician.siege_attack_finish hook: the ship lines of attack() for the ability lines."""
    import twai_landatt as LA
    return LA.lines(tac)


def groups(tac, st, foes, used):
    """Tactician.step hook (field path, after LATE1 roles, before REAR1): ship jobs for Z13z11b, its join groups."""
    rb_giveup(tac, st)   # fix 13.12. rule B case 5: the army gave up, the own ships withdraw (planner ships leave the planner first)
    rb_calm(tac, st)   # fix 15.12.: the land situation signals every tick (history for the ratio)
    rb_far_ships(tac, st)   # fix 15.12.: land ratio under 1.0: the ships take the far beach
    if LND1_ATT_ON and (tac.battle or {}).get("ai") == "attacker":   # fix 08.12. (6): the attacker's ships (twai_landatt)
        import twai_landatt as LA
        return LA.groups(tac, st, foes, used)
    if not LND1_ON:   # fix 11.12.: a switch gate (off = no state, no log, as before), not a branch that needs a log line
        return []
    try:
        return _groups(tac, st, used)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("LND1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return []


def _taken(tac, uid):
    """Fix 08.12. (7): beach points of the other own ships that still land here (LND1_SPACE_ON)."""
    if not LND1_SPACE_ON:
        return ()
    return [x["q"] for k, x in tac.ship_hand.items() if k != uid and x.get("q") and x.get("stage") not in ("done", "land")]


def _space_land(tac, uid, r):
    """Fix 08.12. (7): two ships on one approach road got the same land point: it moves by the beach points' offset,
    so the land points are neighbours on the line as the beach points are (LND1_SPACE_ON)."""
    if LND1_SPACE_ON and r:
        for k, x in tac.ship_hand.items():
            if k != uid and x.get("q") and x.get("land") and x.get("stage") not in ("done", "land")                     and _d(r["land"], x["land"]) < LND1_SHIP_GAP_M:
                r["land"] = (x["land"][0] + r["q"][0] - x["q"][0], x["land"][1] + r["q"][1] - x["q"][1])
    return r


def keep_distance(tac, st, ships, s):
    """Fix 08.12. (7) (LND1_SPACE_ON): a sailing ship within LND1_SHIP_NEAR_M of another own ship holds (one move to its
    own spot) when it is the one farther from its water point (the rear one; the other keeps going or waits at its point),
    until no own ship is within LND1_HOLD_FREE_M or LND1_HOLD_MAX_S passed; then Z13z11b sails it on (n back to 0)."""
    if not LND1_SPACE_ON:
        return
    now = st["tick"]
    for u in ships:
        uid = u["id"]
        j = tac.ship_hand.get(uid)
        if not j or j.get("stage") != "sail" or uid not in s["pick"]:
            continue
        near = []
        for o in ships:
            if o["id"] != uid:
                dd = _d(_p(u), _p(o))
                oj = tac.ship_hand.get(o["id"]) or {}
                mine = _d(_p(u), j["off"])
                his_d = _d(_p(o), oj["off"]) if oj.get("off") else 0.0
                if dd < (LND1_HOLD_FREE_M if j.get("hold") else LND1_SHIP_NEAR_M) and (mine, uid) > (his_d, o["id"]):
                    near.append((dd, o["id"]))
        foe = (bool(near) or j.get("hold") is not None) and foe_near(tac, st, u)   # fix 13.12. (LND1_FOE_SHIPS_ON): no stop
        if foe:                                                                  # under fire from enemy ships
            near = []
        h = j.get("hold")
        if h is None:
            if near and now - j.get("hold_end", -10 ** 6) >= LND1_HOLD_MAX_S:
                dd, oid = min(near)
                j["hold"] = now
                _own_move(tac, u, _p(u), _p(u), j["q"])
                tac.log("LND1s: ship %s keeps distance: %.0f m from %s, it stops here until the gap is over %.0f m (at most "
                        "%d s), beach point (%.0f, %.0f), water point (%.0f, %.0f)" % (
                            uid, dd, oid, LND1_HOLD_FREE_M, LND1_HOLD_MAX_S, j["q"][0], j["q"][1], j["off"][0], j["off"][1]))
        elif not near or now - h >= LND1_HOLD_MAX_S:
            j.pop("hold", None)
            j.update(n=0, hold_end=now, chk=now)
            tac.log("LND1s: ship %s keeps distance: %s, it sails on to the water point (%.0f, %.0f)" % (
                uid, "enemy ships within %.0f m, no stop" % LND1_FOE_SHIP_M if foe else
                "gap is enough" if not near else "hold time over", j["off"][0], j["off"][1]))
        else:
            j.update(n=max(1, j.get("n", 0)), chk=now, t=j["t"] + 1)   # no still check, no sail budget used up


def _groups(tac, st, used):
    import twai_village as V
    if st.get("phase") == "deploy" or not V.VIL1_ON or not V.village(tac) or (tac.battle or {}).get("ai") != "defender":
        return []
    ships = sorted((u for u in st["units"] if u.get("side") == "A" and u.get("kind") == "ship" and (u.get("men") or 0) > 0
                    and not u.get("routing")), key=lambda u: u["id"])
    if not ships and not tac.ship_hand:
        return []
    s = state(tac)
    m = MG.confirmed_model(tac, "LND1", st)   # VIL1 fix 15.12.: only VIL1's confirmed map (twai_mapgate)
    if m is None:   # a map withdrawn while jobs ran (MG released them): they end without map data, no new job starts
        return tac.ship_handover(st, used) if tac.ship_hand else []
    now = st["tick"]
    his = None
    for u in ships:
        uid = u["id"]
        j = tac.ship_hand.get(uid)
        if j is None:
            if SPT.fight_on(tac, st):   # SEA port 12.12.: the ships fight first, no landing job starts
                _say(tac, s, "nojob" + uid, "LND1: ship %s gets no landing job: port mode, the ships fight (SEA port)" % uid)
                continue
            his = _his(tac, st) if his is None else his
            tk = _taken(tac, uid)
            r = pick(tac, st, m, _p(u), his, s, u, avoid=tk) or (pick(tac, st, m, _p(u), his, s, u) if tk else None)
            _space_land(tac, uid, r)
            if r is None:
                tac.ship_hand[uid] = {"stage": "done", "t": now}
                _say(tac, s, "none" + uid, "LND1: ship %s finds no beach line within %d m, stays with the game AI" % (
                    uid, _T().SIEGE_LAND_MAX_M))
                continue
            tac.ship_hand[uid] = {"stage": "sail", "t": now, "q": r["q"], "off": r["off"], "land": r["land"],
                                  "p0": _p(u), "chk": now, "pc": _p(u), "n": 0, "far": 0.0, "up": 0}
            s["pick"][uid] = {"t": now, "n": 0}
            tac.log("LND1: ship %s lands at the beach (%.0f, %.0f): %s, %.0f m walk to the army, %s" % (
                uid, r["q"][0], r["q"][1], "safe" if r["safe"] else "no safe beach, the largest margin", r["walk"],
                foe_txt(r["margin"], r["r"]))
                    + (" (in all %.0f s: sea %.0f, unload %.0f, walk; owner 09.12.)" % (
                        r["t_total"], _d(_p(u), r["off"]) / LND1_SHIP_V, LND1_UNLOAD_S) if LND1_TIME_ON else ""))
        elif j.get("stage") == "sail" and uid in s["pick"]:
            pk = s["pick"][uid]
            if now - pk["t"] < LND1_RECHECK_S or pk["n"] >= LND1_REPICK_MAX:
                continue
            pk["t"] = now
            his = _his(tac, st) if his is None else his
            near, R = slack(tac, j["q"], his)
            if near >= 0.0:
                continue
            r = _space_land(tac, uid, pick(tac, st, m, _p(u), his, s, u, avoid=_taken(tac, uid)))
            if r is None or not r["safe"] or _d(r["q"], j["q"]) < 30.0:
                tac.log("LND1: ship %s keeps the beach (%.0f, %.0f): he is %.0f m inside his reach, no other safe beach "
                        "(checked again at the water point)" % (uid, j["q"][0], j["q"][1], -near))
                continue
            pk["n"] += 1
            j.update(q=r["q"], off=r["off"], land=r["land"], n=0, t=now, chk=now, pc=_p(u))
            tac.log("LND1: ship %s turns to the beach (%.0f, %.0f): he is %.0f m inside his reach of %.0f m at the old one, "
                    "%.0f m walk to the army" % (uid, r["q"][0], r["q"][1], -near, R, r["walk"]))
    keep_distance(tac, st, ships, s)
    if not tac.ship_hand:
        return []
    known = getattr(tac, "ship_known", None)
    if known is not None:   # the Z13z11d new-unit join is for sieges: here a late own land unit keeps LATE1 / REAR1
        known.update(u["id"] for u in st["units"] if u.get("side") == "A" and u.get("kind") != "ship")
    # fix 07.12. (2): Z13z11b takes a ship at SHIP_ARRIVE_M (30 m), before the 15 m here: LND1 decides first
    reach_m = max(LND1_HANDOVER_M, _T().SHIP_ARRIVE_M)
    if LND1_PASS_ON:   # fix 08.12.: ship_handover clears line_pass; this tick's hand-over lines are kept below
        tac.line_pass = set()
        for uid, j in tac.ship_hand.items():   # landed during "near": Z13z11b's land stage needs "sail"
            x = st["by_id"].get(uid)
            if j.get("stage") == "near" and (x is None or x.get("kind") != "ship"):
                j["stage"] = "sail"
    for u in ships:   # owner 07.12.: at the water point 70 m off the coast the game AI lands them (no own beach run)
        j = tac.ship_hand.get(u["id"])
        early = bool(j) and u["id"] in s["pick"] and early_ok(tac, st, m, u, j)   # fix 13.12.: hand over while it sails
        if j and u["id"] in s["pick"]:
            row_try(tac, st, u, j, s)   # fix 13.12. (LND1_ROW_ON): Row Hard before the hand-over
        if j and u["id"] in s["pick"] and (j.get("stage") in ("wait", "near") or early or (
                j.get("stage") == "sail" and _d(_p(u), j["off"]) <= reach_m)):
            if LND1_PASS_ON and j.get("stage") != "wait" and not early and not foe_near(tac, st, u) and near_coast(tac, st, u, j):
                continue
            his = _his(tac, st) if his is None else his
            j["early"] = early   # own_start: no switch to a nearer beach, the way C text
            final(tac, st, m, u, j, his, s)
            j.pop("early", None)
            continue
        if j and j.get("stage") == "game" and u["id"] in s["pick"]:
            watch(tac, st, u, j, s)
            if LND1_PASS_ON and j.get("stage") == "game":
                planner_check(tac, st, u, j)
            continue
        if j and j.get("stage") == "self" and now - j["t"] >= LND1_SELF_MAX_S and u["id"] in s["pick"] and not LND1_OWN_ON:
            tac.hand_to_game(st, u, j, "did not land by itself in %d s (LND1, %.0f m from the beach point)" % (
                now - j["t"], _d(_p(u), j["q"])))
    pull_check(tac, st)   # fix 08.12. (5): also after the last planner ship landed (own_step no longer runs for it)
    mine = set(tac.line_pass) if LND1_PASS_ON else set()
    out = tac.ship_handover(st, used)
    tac.line_pass |= mine   # fix 08.12.: the defend line of final() / planner_check reaches the game
    return out
