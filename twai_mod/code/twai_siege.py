"""twai_siege.py - sieges in both directions (package Z13s, 2026-11-06).

1. AI attacks a walled city (SiegeAttack). Phases: approach (stage out of tower range), assault (the units that
   carry siege equipment get an attack order on a wall piece or the gate, bridge order
   o=<id>,attack_building,<k>[,run|walk]; the game then sets up the ladders, docks the tower or rams the gate), breach
   (a gate is open or own men stand on the wall: the waiting infantry goes in through the gate), city (to the square).
2. Siege equipment recognition (both sides). Rome 2 has no Lua getter for it (funcs probe 05.11. and 06.11.: no
   has_siege_engine, is_attached, ...), and the equipment is no unit in army:units() (G2 state: only infantry and
   cavalry). Signals: (a) formation width: a unit with equipment stands much narrower than units of the same side
   (G2b 06.11. 16:09: E1.19 7 m of 215 men, E1.12 and E1.14 15 m of 210 men while the other levies stood 37 m);
   (b) speed: towers and rams are slower than walking infantry (DeI infantry walks 1.25 to 1.5 m/s);
   (c) behaviour: foot that walks towards the wall away from the gates. Every guess goes into the log so that the next
   game test can calibrate it (the owner sees the equipment icons on the unit cards).
3. Flaming missiles (Flaming): a bow or javelin unit that shoots at a unit with siege equipment switches to flaming
   ammunition (bridge order o=<id>,ammo,flaming|normal), and back when it shoots at anything else. In rain the game
   itself does not offer it (owner rule); the bridge cannot read the weather, the order then simply has no effect.
4. Wall mode of the defence (wall_mode): "twai" = the tactician leads every unit (default, needed for G13: if the
   docking lines work, the whole army stays with TWAI); "game" = all missile units stay with the game AI for the whole
   battle (group task release), TWAI leads infantry, cavalry and the general. Marker file twai_wall_game.txt in the
   game folder switches to "game" for the battle. Z13y: "game" also hands every infantry unit that goes onto the wall
   to the game AI; "planner" (marker twai_wall_planner.txt, needs the Z13y bridge) = TWAI still picks every wall place
   (docks, aside places), the game AI planner defends it (bridge order defend = create_ai_unit_planner, defend_position).
5. Z13y: shot types. The bridge's change_shot_type takes the shot type key of the projectile (projectile table column
   shot_type: small_arm_flaming, small_arm_default, ...), not the projectile key (G13u: bowf1 refused).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import json
import math
import os

import twai_streets as STR
import twai_strength as STR1M   # STR1 fix 09.12.: strength ratios from stats with the global switch
import twai_route as RT   # RT: routes knot by knot, street net text for Claude
import twai_mapwait as MPW   # MPW1: ram crews TWAI commanded before the siege plan
import twai_ramkeep as RK  # RM1: the ram crew keeps its ram and its gate (switch RAMKEEP_ON)
import twai_gallery as GAL  # SE2: one unit pushes each gallery to a ladder or tower wall piece (switch GAL.SE2_ON)
import twai_gatequeue as GQ  # GQ1: one unit after another through an open gate (switch ATT_GATE_QUEUE)
import twai_stageslot as STS  # STS1: waiting places side by side, out of reach of towers and missiles (switch STS.STS1_ON)
import twai_siegemiss as SGM  # SGM1: missiles keep out of tower range unless an assault works (switch SGM.SGM1_ON)
import twai_siegecav as SCV  # SCV1: the cavalry never rides ahead alone (switch SCV.SCV1_ON)
import twai_siegegenbox as SGB  # SGB1: flank guard riders help the general (switch SGB.SGB1_ON)
import twai_walldoor as WD    # WDR1: a blocked wall door: free units walk along the wall to a free one (ATT_WALL_DOOR)

# ---------------------------------------------------------------- Constants (Z13s)
SIEGE_WALL_MODE = "twai"            # "twai" | "game" | "planner" (see 4. above); the marker file wins
WALL_GAME_MARKER = "twai_wall_game.txt"
WALL_PLANNER_MARKER = "twai_wall_planner.txt"   # Z13y
FLAME_ON = True                     # flaming missiles against siege equipment
FLAME_OFF_MARKER = "twai_flaming_off.txt"
FLAME_TYPES = ("arrow", "javelin")  # missile types with a flaming projectile in missile_weapons_to_projectiles (bows, javelins)
FLAME_GAP_S = 8                     # at least this long between two ammunition switches of one unit
FLAME_EARLY_K = 1.35                # Z13z: flaming goes on once a carrier is this share of the range away (G13u2: the owner
                                    # "too late"; the towers came 1.5 m/s, the switch came only at the range edge)
FLAME_STICKY_S = 60                 # Z13t: a unit once seen as a carrier counts as one this long (G13s 19:10: E1.20 flickered
                                    # between ram and "no equipment", and the bridge now really switches the ammunition)

EQUIP_WATCH_M = 450.0               # foot units within this distance of the wall line are watched
EQUIP_SPAN_S = 6                    # motion over this many seconds
EQUIP_CLOSING_MS = 0.3              # approaching: the wall distance shrinks at least this fast
EQUIP_SLOW_MS = 1.15                # moving, but at most this fast: pushes a tower or a ram
EQUIP_MOVING_MS = 0.25              # slower than this counts as standing
EQUIP_FOOT_M = 30.0                 # at the foot of the wall: at most this far from the wall line (outside)
EQUIP_GATE_M = 45.0                 # projected point this close to a gate: the gate is the target (ram)
EQUIP_RAM_GATE_M = 32.0             # Z13u: an engine is a ram only this close (G13r: ram 26 m, tower E1.4 docked 43 m from the gate)
EQUIP_NARROW = 0.50                 # width per man below this share of the side's median: carries equipment (Z13u: was 0.65;
                                    # G13r: 15 m of 144 men next to 25 m (0.6) never climbed; G13s: 15 m next to 37 m = 0.4)
EQUIP_ENGINE_NARROW = 0.30          # ... below this share: pushes a tower or a ram (men packed behind the engine)

# Z13u (record battle G13r, claude/Befund_Aufzeichnung_G13r.md): the game's hint line 28 is the wall walkway (every
# still defender on the wall stood on it within 3.5 m), line 35 about 10 m outside is the dock line of the towers.
EQUIP_WIDTH_M = 10.0                # G13r: tower and ram carriers 7-9 m wide from the first tick, all other foot 25 m
EQUIP_DROP_WIDTH_M = 14.0           # ... a carrier stays one until its width rises above this (equipment left: 15-25 m)
TOWER_STOP_M = 15.0                 # the pushing unit stops this far outside line 35 (the deck stands on line 35)
TOWER_SPEED_MS = 1.35               # approach of a tower (net, with stops; carriers march like the other foot)
TOWER_DECK_S = 20                   # first men on the deck this long after the tower stopped
WALK_STEP_M = 4.0                   # sampling step along line 28

ATT_TOWER_RANGE_M = 190.0           # towers shoot 160 m, upgraded 190 m (owner 05.11. 18:15)
ATT_STAGE_MARGIN_M = 35.0           # staging line this much further out
ATT_STAGE_WAIT_S = 50               # the approach ends when the army stands at the staging line, at the latest after this
ATT_STAGE_NEAR_M = 60.0             # ... "stands there" = foot units at most this far from the staging point
ATT_DOCK_PIECES = 5                 # at most this many wall pieces for ladders and towers in the chosen section
ATT_DOCK_SPACING_M = 22.0           # two docking pieces at least this far apart
ATT_SECTION_M = 170.0               # docking pieces at most this far from the chosen gate
ATT_SECTION_FAR_M = 260.0           # Z13v: no docking piece within ATT_SECTION_M: look this far from the gate
ATT_GATE_GAP_MIN_M = 20.0           # ... and this close to gates and towers
ATT_DOCK_D35_M = 10.0               # Z13v: a docking piece lies at most this far from the dock line (type 35), or the
                                    # median of the straight pieces + 6 m when that is more (large maps, thick walls)
ATT_DOCK_SKIP = ("joiner", "kink", "corner", "_end", "tower", "gate")   # Z13v: no docking on these wall pieces
ATT_GATE_GAP_M = 28.0               # docking pieces at least this far from gates and towers
ATT_REFUSE_S = 15                   # a unit with an assault order that got no 10 m closer to its building: no equipment
ATT_CLIMB_WAIT_S = 45               # at the foot of the wall this long without getting up: no ladders (back to waiting)
ATT_MISSILE_COVER_M = 120.0         # own missiles cover the assault from this distance to the wall
ATT_GATE_OPEN_HEALTH = 0.05         # gate health from the bridge (b= lines) at most this: the gate is broken
ATT_SALLY_M = 120.0                 # enemies outside the city this close to own units are fought (sally)
ATT_SQUARE_M = 35.0                 # within this distance of the square's centre the square counts as reached
ATT_CLIMB_M = 8.0                   # a unit that rose this much (own height history) stands on the wall
ATT_PROBE_WAVE = 3                  # no unit looks narrow: this many of the narrowest foot units try the assault first
ATT_REFUSE_SURE_S = 60              # Z13v: the same for a unit whose width shows a tower or ram (the assault order is sent again)
ATT_TOWER_MAX_W = 8.0               # Z13v: own foot this narrow at the start pushes a siege tower (G13r: towers 7 m, ram 9 m)
ATT_DOCKED_D35_M = 18.0             # Z13v: a tower carrier whose width rose within this distance of the dock line docked
ATT_FOLLOW_UNITS = 3                # Z13v: this many waiting foot units go up through each docked tower
ATT_VEH_NEAR_M = 22.0               # Z13x: an own foot unit this close to a siege vehicle (v= lines) pushes / holds it
                                    # (Z13z: was 10 m; G13v: the crews stood 15-16 m from the v= point, so TWAI took every
                                    # vehicle for crewless and sent a second unit to it: the towers went in circles)
ATT_VEH_CREW_M = 30.0               # Z13z: no take-over of a vehicle while a narrow own unit stands this close to it
ATT_CLAIM_ON = True                 # Z13z: a carrier that does not push its vehicle first occupies it by script ...
ATT_CLAIM_S = 20                    # ... after this long without 5 m of progress (G13v: the deployed crews ignored
                                    # attack_building for 60 s, after occupy_vehicle A1.3 pushed its tower to the wall)
ATT_GAL_ON = False                  # Z13z4 (owner G13w3): galleries (vehicles without a crew at the start) go with the
                                    # (Z13z5: off; G13w4: 9 units tried 90 s each, none took a gallery, owner: they stood
                                    # still and were useless)
ATT_GAL_OUT_M = 8.0                 # ... ladders and towers: pushed to this far outside the nearest ladder/tower wall piece,
ATT_GAL_AT_M = 20.0                 # ... there when the crew is this close to the wall piece,
ATT_GAL_BEHIND_M = 12.0             # ... escorts walk this far behind it,
ATT_GAL_ESCORT = 1                  # ... this many per gallery,
ATT_GAL_GIVE_UP_S = 240             # ... no new crew for a gallery after this long
ATT_BURN_ON = True                  # Z13z4 (owner G13w3): burn a second gate ...
ATT_BURN_RATIO = 1.8                # ... with this many times the enemy's men ...
ATT_BURN_BUSY_K = 0.6               # ... or while this share of the enemy units ...
ATT_BURN_BUSY_M = 120.0             # ... stands this close to one assault point;
ATT_BURN_FAR_M = 150.0              # the gate at least this far from that point,
ATT_BURN_FREE_M = 60.0              # no enemy this close to it,
ATT_BURN_UNITS = 2                  # this many units (missile foot, cheap shielded melee foot first),
ATT_BURN_MAX_S = 240                # given up after this long
ATT_CLAIM_FIRST = True              # Z13z4: a known crew occupies its vehicle at the start of the assault (no 20 s wait)
ATT_RAM_GAME = True                 # Z13z5 (G13w4: the ram stood at the gate in melee mode and never rammed, the third test in a
                                    # row; Owner: hand units to the game where TWAI does not get on): the ram crew goes to
                                    # the game AI (release) once it holds its ram, TWAI takes it back when the gate is open
ATT_RAM_LOG_S = 30                  # ... its place and the gate's health are logged this often
ATT_CARRIER_KEEP = True             # Z13z6 (owner 09.11.: with the bat the siege engines turned round before they rolled
                                    # to the wall, maybe a march order to their own place): carriers waiting for the assault
                                    # get the bridge's pure halt (uc:halt) once (the free-form halt was a march to the own spot)
ATT_DIRECT_DOCK = True              # Z13z6 (owner rule: "just an occupy order and then, without a march order, the dock order on
                                    # the wall or for the ram on the gate; the game finds the way and brings the unit with the
                                    # engine to the right place by itself"): a known crew occupies its vehicle first (no
                                    # assault order before it), then gets one attack_building, never a move order
ATT_RAM_DIRECT = True               # ... the ram too: occupy, then attack_building on the gate (melee); the game AI (Z13z5
                                    # ATT_RAM_GAME) takes the crew only when that fails:
ATT_RAM_DIRECT_S = 40               # ... no ATT_RAM_DIRECT_GAIN_M closer to the gate in this long,
ATT_RAM_DIRECT_GAIN_M = 10.0
ATT_RAM_GATE_S = 30                 # ... or this long at the gate while the gate's health fell by less than ATT_RAM_GATE_DROP
ATT_RAM_GATE_DROP = 0.05
ATT_RAM_HANDS_OFF = True            # Z13z7 (G13w6: released after TWAI's occupy and attack_building, the crew A1.6 stood 5 min
                                    # 257 m from the gate; in the record G13r2, never commanded, the game AI broke the gate in
                                    # 50 s): the ram crew gets no order at all from the start (take_control happens only at a
                                    # unit's first order), the game AI rams; only if it did not get ATT_RAM_HANDS_GAIN_M closer
                                    # to the gate in ATT_RAM_HANDS_OFF_S after the assault began, TWAI tries attack_building
ATT_RAM_HANDS_OFF_S = 120
ATT_RAM_HANDS_GAIN_M = 10.0
ATT_OCCUPY_HELD = False             # Z13z7 (owner G13w6: "TWAI wanted to assign units to the engines again, but the game
                                    # assigns them at the deployment"): a crew that holds its engine (narrow, at its vehicle)
                                    # gets the dock order directly, no occupy order (occupy only for a crew without it)
ATT_STAY_UP = True                  # Z13z7 (owner G13w6: "units that climbed up sometimes climb down again: once up, they
                                    # must stay up"; "they do not walk along the wall (line 28) to other ways up and down"):
                                    # a unit on the wall never gets a ground order (a ground point below the walkway or the way
                                    # in through the open gate led it back down the tower): it fights enemies on the wall, else
                                    # walks along the walkway (occupy_zone on line 28) to a wall door and goes down there
ATT_PINCER_TOP_S = 90               # ... the walk along the walkway to the door top at most this long, then down at the door
                                    # nearest to where it stands (not at the far one)
ATT_FOLLOW_NEAR_KEEP = True         # Z13z7: a follower near its tower (ATT_FOLLOW_KEEP_M) or already climbing does not give up
ATT_PINCER_ON = True                # Z13z5 (owner G13w3/G13w4: after taking the wall come down by several stairs at
                                    # different sections and attack from several sides): units on the wall walk along the
                                    # walkway to other wall doors (twai_cs2 wall_door pipes) on both sides of the breach and
                                    # come down there; then they clear (clear_step) from that side
ATT_PINCER_MIN_M = 25.0             # ... doors at least this far from the breach (the door at the breach is the front way) ...
ATT_PINCER_MAX_M = 200.0            # ... and at most this far
ATT_PINCER_FOE_M = 30.0             # a unit with an enemy on the wall this close fights it first
ATT_PINCER_FOE_REACH_M = 110.0      # a door's ground end at most this far from the defenders at the breach (so the unit
                                    # comes down on their flank and clear_step, 120 m, takes it to them)
ATT_PINCER_TOP_M = 12.0             # at the door top (on the walkway): now down to its ground end
ATT_PINCER_DOWN_M = 20.0            # down: this close to the ground end and not elevated
ATT_PINCER_STAGE_S = 45             # each stage at most this long (safe end by time)
ATT_PINCER_KEEP = 1                 # this many units (nearest to the enemy) stay and fight at the breach
ATT_GATE_FIRST = True               # Z13z8 (owner G13w7: "units that come over the wall must first of all take the gate, by
#                                     standing there and defending it, then the rest of the army can come in"): while no gate is
#                                     open, units on the wall go down at the wall door nearest to the main gate (no pincer), units
#                                     inside go to the gate and hold it; they fight only enemies on their way to the gate
#                                     (ATT_GATE_WAY_M beside the way) or at the gate (ATT_GATE_FREE_M)
ATT_GATE_WAY_M = 30.0
ATT_LOCK_ON = True                  # Z13z8 (owner rule: "units that attack the walls get no new order as long as 1. the units
#                                     on the way to the gate are not destroyed and 2. the gate is not held and friendly units got
#                                     into the city"; G13w7: the triarii A1.3 came down from the wall to fight units that came out
#                                     of the city, A1.15 was sent to burn a gate while it was to follow up a tower): units on the
#                                     wall, inside, climbing or following up a tower get no sally and no burn job
ATT_CITY_CLEAR = True               # Z13z8 (owner rule: "once in the city, every unit on the way to the square must be destroyed;
#                                     other enemies in the city that are not on the way are attacked too, before the square"):
#                                     with a gate open every enemy inside on the ground gets up to ATT_CITY_PER_FOE own foot
#                                     units (enemies on the way to the square first, then by distance); only free units go to the
#                                     square
ATT_CITY_PER_FOE = 2
ATT_CITY_WAY_M = 40.0               # ... "on the way" = this close to the way from the gate to the square
ATT_RAM_RECREW = True               # Z13z8 (owner G13w7: "the ram should have been manned again to go on breaking the gate
#                                     after the crew left it"): a ram left at its gate (gate not broken) gets a new crew like a
#                                     tower outside the dock line (the dock-line rule kept it from that), from up to ATT_REOCC_RAM_M
ATT_REOCC_RAM_M = 450.0
ATT_FOLLOW_ENGAGE = False           # Z13z8 (G13w7: followers with javelins stopped 80-100 m before the wall to throw at E1.5 on
#                                     the wall, "defends slot", and never walked on): followers get no engage reflex
ATT_FOLLOW_ZONE_S = 30              # Z13z8: a follower that got no 10 m closer in this long tries occupy_zone at the dock's
#                                     walkway point (the game finds the way over the docked tower) instead of the point move
ATT_TWO_WAYS_MAX_K = 2.5           # ... the second way at most this many times as long as the first
ATT_TWO_WAYS = True                 # Z13z9 (plan 4n, owner: the square from two areas): with a gate open the units going to
#                                     the square walk along the game's street layout (hint types 21/23/27, CityModel.street_path),
#                                     every second one on a second way that leaves out the narrowest passage of the first
ATT_ROWS_BY_FRONT = True            # Z13z5 (G13w4, owner: all turned 360 degrees on the spot first): the staging rows are
                                    # filled from the front (nearest to the gate), not in list order (units crossed rows)
ATT_CLAIM_HOLD_S = 6                # ... it keeps the occupy order at least this long (the game attaches the crew) ...
ATT_CLAIM_MAX_S = 30                # ... and gets the assault order again after this long at the latest
ATT_VEH_FREE_S = 10                 # Z13x: a vehicle without a unit for this long outside the dock line gets a new crew
ATT_REOCC_M = 250.0                 # Z13x: ... from a waiting foot unit at most this far away
ATT_REOCC_MAX_S = 90                # Z13x: a new crew that has not taken it after this long gives up
ATT_UP_HOLD_S = 25                  # Z13v: on the wall counts this long after the last high sample near the wall (tower deck:
                                    # the height flickers between ground and deck, G13r A1.2 2.6 / 20.1 m)
ATT_FOLLOW_MAX_S = 240              # Z13v: a follower not on the wall after this long goes back to waiting (G13r: deck blocked 150 s)
ATT_LINE_MAX = 6                    # more foot units than this wait in two lines (the second 45 m behind)
# Z13z3 (G13w2 08.11., owner: the principes with the ram never went to the gate; troops climbed the tower ladder and came
# down again halfway, ran back and forth; marching to the square they were hit without formation). The old gate test (own
# foot inside within 60 m) flickered as units came and went: the followers were sent up the towers and called back to the
# "open" gate again and again, and seven units waited in front of the closed West gate (health 1.0) at the end.
ATT_GATE_HOLD_M = 40.0              # own foot inside this close to a gate holds it ...
ATT_GATE_FREE_M = 30.0              # ... while no enemy (not routing) is this close to the gate ...
ATT_GATE_TAKE_S = 10                # ... for this long: the gate counts taken (open) and stays so (sticky) ...
ATT_GATE_LOST_S = 20                # ... until no own foot stands inside within 60 m of it for this long ...
ATT_GATE_STUCK_S = 25               # ... or the first own unit in front of it stays outside within 25 m this long (not open)
ATT_GATE_OWNER = True               # Z13z10 (G13w8 attack: West gate counted open and not open four times in 90 s; the
#                                     gate building's owner had changed to the attacker 1 -> -1 -> 0): a gate whose owner
#                                     changed from its start owner to another side (>= 0) stays taken; and a unit within
ATT_GATE_VEH_M = 15.0               # this of a siege vehicle (the ram crew at the gate) is no unit "waiting in front of it"
ATT_GATE_ONE = True                 # Z13z10 (owner G13w8: "not only one but all went to the gate at first; one is enough as
ATT_GATE_HELP_M = 40.0              # long as it is not attacked"): while no gate is open only one unit (the nearest to the gate)
ATT_GATE_HELP_N = 2                 # takes it; an enemy within ATT_GATE_HELP_M of it brings up to ATT_GATE_HELP_N helpers; the
#                                     others fight the enemies near them or wait at their wall door
ATT_BYPASS = True                   # Z13z10: the second attacker of an enemy in the city goes there on another street way
ATT_BYPASS_MAX_K = 4.0              # ... at most this many times as long as the direct street way (Brundisium West gate to
ATT_BYPASS_MAX_M = 300.0            # the middle quarter: 98 m direct, 346 m round over the square) and at most this much longer
ATT_BYPASS_NEAR_M = 45.0            # ... and attacks directly once this close (or after ATT_BYPASS_S)
ATT_BYPASS_S = 60
ATT_BYPASS_OUT = True               # Z13z11 (owner G13w9: "does a second unit go by another street? no"; log: the pairs were set at
#                                     18:19:47 while most units still stood outside, node_at found no street node near them and
#                                     the bypass was given up for good; the four bypasses at 18:23:39 were taken over by
#                                     clear_step within 15 s): a unit outside starts its way round at the street node inside
#                                     the open gate (the way in first), a unit without a street way tries again after
#                                     ATT_BYPASS_RETRY_S, and a running bypass is not taken by clear_step
ATT_BYPASS_RETRY_S = 5
ATT_HOLD_FREE = True                # Z13z11 (owner G13w9: "once the gate is taken, the faction holds it and no enemy is there to take
ATT_HOLD_THREAT_M = 40.0            # it back, every unit may turn to something else, nobody needs to guard it"): the holder holds
#                                     a taken gate only while an enemy (not routing) is within ATT_HOLD_THREAT_M of it
ATT_GATE_RETRY_S = 60               # after "not open after all" the gate can count taken again only after this long
ATT_GATE_HOLDER_S = 30              # one own unit holds a taken gate from inside until this long after the phase city
ATT_FOLLOW_KEEP_M = 45.0            # a follower this close to its way up keeps climbing when a gate opens
ATT_RAM_WALK_S = 20                 # a ram crew that does not move with attack_building this long gets a move order ...
ATT_RAM_AT_GATE_M = 25.0            # ... to the gate (a point ATT_RAM_WALK_OUT_M outside it); within this distance of the gate
                                    # attack_building again (G13w2: the ram moved with a move order, never with
                                    # attack_building; at the end the crew stood 20 m from the gate, the ram at it)
ATT_RAM_WALK_OUT_M = 6.0
RAMKEEP_ON = True                   # RM1 (session 20261116_175936): the ram crew keeps its ram and gate (twai_ramkeep)
RAMHOLD_ON = True                   # RM1 fix 21.12. (session 20261221_011021): a unit that mounts a vehicle after its
                                    # take-over timed out gets the vehicle's job; no Sally for a take-over walker
RAMGATE_ON = True                   # RM1 fix 21.12.: the gate the game AI drives the ram to becomes the ram's gate
ATT_SPREAD = True                   # RT 11.11. 20:30: ON (owner 19:59; the ways round are walked knot by knot by
#                                     twai_route.Walker, one short stretch per order). SN (owner 11.11., session 20261111_005834: after the break-in all units took the
#                                     shortest way to the nearest enemy, 9 units in one 34 m street): twai_streets splits the
#                                     army over the street net (capacity per street side, the fastest go round by other
#                                     streets, cavalry never frontally into spears) and keeps one unit at a gate with the task
#                                     "capture gate" until it is taken and no enemy is within 40 m. ATT_HOLD_THREAT_M 50 -> 40.
ATT_CLEAR_M = 120.0                 # own foot inside or on the wall attacks enemies inside / on the wall within this distance,
ATT_CLEAR_MISSILE_M = 170.0         # ... enemy missiles within this distance (they shoot the column) ...
ATT_CLEAR_PER_FOE = 2               # ... at most this many own units per enemy while others are free; on to the square only
ATT_CLEAR_DROP_M = 200.0            # ... when none is left; a target farther than this is dropped
ATT_GATE_QUEUE = True               # GQ1 (owner 01.12.2026, session 20261201_154115: ten units piled up in the one open gate):
#                                     one unit after another through an open gate, the others climb docked towers/ladders (twai_gatequeue)
ATT_WALL_DOOR = True                # WDR1 (owner 01.12.2026, session 20261201_182202: nobody walked round the blocked
#                                     wall stairs): free units on the walkway go to the nearest free wall door (twai_walldoor)


# ---------------------------------------------------------------- Small geometry
from twai_unitq import dist_pt as dist


from twai_unitq import xz_pos as pos


def norm(dx, dz):
    L = math.hypot(dx, dz)
    return (0.0, 0.0) if L < 1e-9 else (dx / L, dz / L)


def seg_point(p, a, b):
    """Nearest point on segment a-b to p."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dz * dz
    k = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
    return (a[0] + k * dx, a[1] + k * dz)


def seg_dist(p, a, b):
    """Z13z8: distance of p to the segment a-b."""
    return dist(p, seg_point(p, a, b))


def nearest_wall_point(city, p):
    best, bd = None, 1e18
    for a, b in getattr(city, "wall_segs", None) or []:
        q = seg_point(p, a, b)
        d = dist(p, q)
        if d < bd:
            best, bd = q, d
    return best


def wall_normal_out(city, p):
    """Unit vector at the wall point p that points out of the city (None if unknown)."""
    best = None
    for a, b in getattr(city, "wall_segs", None) or []:
        q = seg_point(p, a, b)
        d = dist(p, q)
        if best is None or d < best[0]:
            best = (d, norm(b[1] - a[1], -(b[0] - a[0])))
    if best is None or best[1] == (0.0, 0.0):
        return None
    n = best[1]
    for s in (1.0, -1.0):
        q = (p[0] + s * n[0] * 20.0, p[1] + s * n[1] * 20.0)
        if city.is_inside(q[0], q[1]) is False:
            return (s * n[0], s * n[1])
    pl = getattr(city, "plaza", None)
    if pl:
        return norm(p[0] - pl[0], p[1] - pl[1])
    return None


DOOR_ZIP = "twai_mauer_objekte.zip"   # Z13z5: wall and tower models (twai\\data), read for the wall doors


def wall_doors(city):
    """Z13z5: the ways up and down of the walkway (wall_door pipes of the wall models, twai_cs2.city_doors), only those whose
    ground end lies inside the city; [] without the model zip or for a city object without map (cached on the city)."""
    cache = getattr(city, "_doors", None)
    if cache is not None:
        return cache
    out = []
    try:
        karten = getattr(city, "karten", None)
        inner = getattr(city, "city", None)
        if karten and inner is not None:
            zp = os.path.join(os.path.dirname(os.path.abspath(karten)), DOOR_ZIP)
            if os.path.exists(zp):
                import zipfile
                import twai_cs2
                with zipfile.ZipFile(zp) as zf:
                    out = [d for d in twai_cs2.city_doors(zf, inner) if city.is_inside(*d["ground"]) is not False]
    except Exception as e:  # noqa
        out = []
        try:
            city._doors_err = str(e)
        except Exception:  # noqa
            pass
    try:
        city._doors = out
    except Exception:  # noqa
        pass
    return out


def nearest_door(city, p, max_m=None):
    """Z13z5: the wall door whose top is nearest to the wall point p (None if none within max_m)."""
    best = None
    for d in wall_doors(city):
        dd = dist(d["top"], p)
        if (max_m is None or dd <= max_m) and (best is None or dd < best[0]):
            best = (dd, d)
    return best[1] if best else None


def walkable(city, p):
    """Walkable on the city grid (True if the grid is unknown)."""
    try:
        cc, rr = city._cell((p[0] + 1024.0) / 2.0, (1024.0 - p[1]) / 2.0)
        return bool(city.free[rr, cc])
    except Exception:  # noqa
        return True


def wall_mode(game_dir=None):
    """'game' or 'planner' if its marker file is in the game folder (game wins), else SIEGE_WALL_MODE."""
    if game_dir:
        try:
            if os.path.exists(os.path.join(game_dir, WALL_GAME_MARKER)):
                return "game"
            if os.path.exists(os.path.join(game_dir, WALL_PLANNER_MARKER)):
                return "planner"
        except OSError:
            pass
    return SIEGE_WALL_MODE


def flaming_enabled(game_dir=None):
    if not FLAME_ON:
        return False
    if game_dir:
        try:
            return not os.path.exists(os.path.join(game_dir, FLAME_OFF_MARKER))
        except OSError:
            pass
    return True


# ---------------------------------------------------------------- Motion of every unit
class Motion:
    """Position and height history per unit (both sides), one sample per state tick."""

    def __init__(self, keep=40):
        self.h = {}
        self.keep = keep

    def update(self, st):
        t = st["tick"]
        for u in st["units"]:
            h = self.h.setdefault(u["id"], [])
            if h and h[-1][0] == t:
                continue
            h.append((t, u["x"], u["z"], u.get("alt")))
            if len(h) > self.keep:
                del h[:len(h) - self.keep]

    def old(self, uid, span=EQUIP_SPAN_S):
        h = self.h.get(uid) or []
        if len(h) < 2:
            return None
        t1 = h[-1][0]
        older = [p for p in h if t1 - p[0] >= span]
        return older[-1] if older else h[0]

    def velocity(self, uid, span=EQUIP_SPAN_S):
        h = self.h.get(uid) or []
        p0 = self.old(uid, span)
        if p0 is None:
            return None
        t1, x1, z1 = h[-1][:3]
        dt = t1 - p0[0]
        if dt <= 0:
            return None
        return ((x1 - p0[1]) / dt, (z1 - p0[2]) / dt)

    def speed(self, uid, span=EQUIP_SPAN_S):
        v = self.velocity(uid, span)
        return None if v is None else math.hypot(v[0], v[1])

    def at(self, uid, tick):
        """Sample at or after tick (None if the history does not reach back that far)."""
        for p in self.h.get(uid) or []:
            if p[0] >= tick:
                return p
        return None


# ---------------------------------------------------------------- Equipment recognition
def width_ratios(units):
    """Width per man of each foot unit, and the median of the side (None if not enough data)."""
    r = {}
    for u in units:
        w, m = u.get("width"), u.get("men") or 0
        if w and m >= 20 and u.get("kind") in ("inf", "other"):
            r[u["id"]] = float(w) / m
    vals = sorted(r.values())
    med = vals[len(vals) // 2] if len(vals) >= 3 else None
    return r, med


def narrow_class(u, ratios, med):
    """'engine' (pushes a tower or ram), 'ladder' (narrow column), or None by the formation width."""
    if med is None or u["id"] not in ratios or med <= 0:
        return None
    q = ratios[u["id"]] / med
    if q < EQUIP_ENGINE_NARROW:
        return "engine"
    if q < EQUIP_NARROW:
        return "ladder"
    return None


def approach(city, u, motion):
    """Movement of a unit relative to the wall: dict(wd, closing m/s, speed m/s, point = projected wall point,
    gate = gate near that point or None). None if the unit is inside or too far away."""
    p = pos(u)
    wd = city.wall_dist(p[0], p[1])
    if wd is None or wd > EQUIP_WATCH_M or city.is_inside(p[0], p[1]) is True:
        return None
    v = motion.velocity(u["id"])
    sp = math.hypot(v[0], v[1]) if v else 0.0
    closing = 0.0
    p0 = motion.old(u["id"])
    if p0 is not None and motion.h[u["id"]][-1][0] > p0[0]:
        dt = motion.h[u["id"]][-1][0] - p0[0]
        closing = (city.wall_dist(p0[1], p0[2]) - wd) / dt
    point = None
    if v and sp >= EQUIP_MOVING_MS:
        d = norm(v[0], v[1])
        for s in range(5, 600, 5):
            q = (p[0] + d[0] * s, p[1] + d[1] * s)
            if city.wall_dist(q[0], q[1]) <= 8.0:
                point = nearest_wall_point(city, q) or q
                break
    if point is None:
        point = nearest_wall_point(city, p)
    gate = None
    if point is not None:
        near = [g for g in city.gates if dist(g["pos"], point) <= EQUIP_GATE_M]
        if near:
            gate = min(near, key=lambda g: dist(g["pos"], point))
    return {"wd": wd, "closing": closing, "speed": sp, "point": point, "gate": gate}


# ---------------------------------------------------------------- Z13u: walkway (line 28) and dock line (line 35)
def _lines(city, t):
    return [pl for pl in ((getattr(city, "hint_lines", None) or {}).get(t) or []) if len(pl) >= 2]


def _nearest(lines, x, z):
    """(distance, point, (ux, uz) direction of the segment, polyline index, arc length of the point) or None."""
    best = None
    for li, pl in enumerate(lines):
        s0 = 0.0
        for i in range(len(pl) - 1):
            (ax, az), (bx, bz) = pl[i], pl[i + 1]
            dx, dz = bx - ax, bz - az
            L = math.hypot(dx, dz)
            if L <= 0:
                continue
            k = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / (L * L)))
            q = (ax + k * dx, az + k * dz)
            d = math.hypot(x - q[0], z - q[1])
            if best is None or d < best[0]:
                best = (d, q, (dx / L, dz / L), li, s0 + k * L)
            s0 += L
    return best


def has_walkway(city):
    return bool(_lines(city, 28))


def walk_point(city, x, z):
    """Nearest point of the walkway (hint line 28) or None without that line."""
    n = _nearest(_lines(city, 28), x, z)
    return n[1] if n else None


def dock_dist(city, x, z):
    """Distance to the dock line (hint line 35) or None without it."""
    n = _nearest(_lines(city, 35), x, z)
    return n[0] if n else None


def outward(city, p):
    """Unit vector from the walkway point p towards the dock line (outside), or None without line 35."""
    n = _nearest(_lines(city, 35), p[0], p[1])
    if not n:
        return None
    vx, vz = n[1][0] - p[0], n[1][1] - p[1]
    L = math.hypot(vx, vz)
    if L < 1.0:
        w = _nearest(_lines(city, 28), p[0], p[1])
        if not w:
            return None
        return (-w[2][1], w[2][0])   # perpendicular (side unknown; only when p lies on line 35 itself)
    return (vx / L, vz / L)


def _samples(pl):
    out, s = [], 0.0
    for i in range(len(pl) - 1):
        (ax, az), (bx, bz) = pl[i], pl[i + 1]
        L = math.hypot(bx - ax, bz - az)
        n = max(1, int(L / WALK_STEP_M))
        for j in range(n):
            k = j / float(n)
            out.append(((ax + k * (bx - ax), az + k * (bz - az)), s + k * L))
        s += L
    out.append((tuple(pl[-1]), s))
    return out


def walk_along(city, p, avoid, min_m, max_m, taken=(), taken_m=20.0, pass_m=None):
    """Point on the walkway, on the same line as p, at most max_m along it from p, at least min_m from every point in avoid
    and taken_m from every point in taken; the one with the shortest way along the walkway. None if there is none.
    Z13z3 (G13w2: A1.28 at (45, -330) was sent to (-25, -301), past both tower docks): with pass_m, a way that passes an
    avoid point closer than pass_m to the walkway (its projection lies between p and the place) is not taken."""
    lines = _lines(city, 28)
    n = _nearest(lines, p[0], p[1])
    if not n:
        return None
    li, s_p = n[3], n[4]
    blocks = []
    if pass_m is not None:
        for a in avoid:
            na = _nearest([lines[li]], a[0], a[1])
            if na and na[0] <= pass_m:
                blocks.append(na[4])
    best = None
    for q, s in _samples(lines[li]):
        way = abs(s - s_p)
        if way > max_m:
            continue
        if any(math.hypot(q[0] - a[0], q[1] - a[1]) < min_m for a in avoid):
            continue
        if any(min(s, s_p) < sb < max(s, s_p) for sb in blocks):
            continue
        if any(math.hypot(q[0] - t[0], q[1] - t[1]) < taken_m for t in taken):
            continue
        if best is None or way < best[0]:
            best = (way, q)
    return best[1] if best else None


def walk_offset(city, p, m, taken=(), taken_m=8.0):
    """Point on the walkway about m metres along it from p (either side, the side with room first), or None."""
    lines = _lines(city, 28)
    n = _nearest(lines, p[0], p[1])
    if not n:
        return None
    li, s_p = n[3], n[4]
    cands = sorted(_samples(lines[li]), key=lambda qs: abs(abs(qs[1] - s_p) - m))
    for q, s in cands[:6]:
        if abs(abs(s - s_p) - m) > WALK_STEP_M * 1.5:
            break
        if not any(math.hypot(q[0] - t[0], q[1] - t[1]) < taken_m for t in taken):
            return q
    return cands[0][0] if cands else None


def free_wall_spot(city, focus, rng, avoid=(), avoid_m=50.0, taken=(), taken_m=20.0, here=None, ladder=(), ladder_m=45.0,
                   near_m=60.0):
    """Z13y: walkway point (line 28) for missiles near the fight: within 0.85 * rng of the focus point (they reach it),
    at least avoid_m from every dock in avoid, ladder_m from every ladder enemy and taken_m from the other wall places.
    The best one is about near_m from the focus and close to the unit (here). None without line 28 or such a point."""
    best = None
    for pl in _lines(city, 28):
        for q, _s in _samples(pl):
            d = math.hypot(q[0] - focus[0], q[1] - focus[1])
            if d > 0.85 * rng:
                continue
            if any(math.hypot(q[0] - a[0], q[1] - a[1]) < avoid_m for a in avoid):
                continue
            if any(math.hypot(q[0] - a[0], q[1] - a[1]) < ladder_m for a in ladder):
                continue
            if any(math.hypot(q[0] - t[0], q[1] - t[1]) < taken_m for t in taken):
                continue
            score = abs(d - near_m) + (0.25 * math.hypot(q[0] - here[0], q[1] - here[1]) if here else 0.0)
            if best is None or score < best[0]:
                best = (score, q)
    return best[1] if best else None


def wall_grid(city, step_m=25.0):
    """Z13z: the wall grid: places on the walkway (line 28), one every step_m along each line (owner G13u2: archers
    back "onto a grid of places on the wall"). Empty without line 28."""
    out = []
    for pl in _lines(city, 28):
        nxt = 0.0
        for q, s in _samples(pl):
            if s + 1e-6 >= nxt:
                out.append(q)
                nxt = s + step_m
    return out


def grid_spot(city, focus, rng, avoid=(), avoid_m=80.0, taken=(), taken_m=25.0, here=None, step_m=25.0):
    """Z13z: free wall grid place for a missile unit: within 0.85 * rng of focus (any place when focus is None), at least
    avoid_m from every way in (avoid) and taken_m from every other wall place; the nearest to focus, then to the unit."""
    best = None
    for q in wall_grid(city, step_m):
        d = math.hypot(q[0] - focus[0], q[1] - focus[1]) if focus is not None else 0.0
        if focus is not None and d > 0.85 * rng:
            continue
        if any(math.hypot(q[0] - a[0], q[1] - a[1]) < avoid_m for a in avoid):
            continue
        if any(math.hypot(q[0] - t[0], q[1] - t[1]) < taken_m for t in taken):
            continue
        score = d + (0.5 * math.hypot(q[0] - here[0], q[1] - here[1]) if here else 0.0)
        if best is None or score < best[0]:
            best = (score, q)
    return best[1] if best else None


def tower_eta(city, e):
    """Seconds until the first men of a tower stand on its deck (G13r: stop 15 m outside line 35, 1.35 m/s, deck 20 s
    after the stop), or None without line 35."""
    d = dock_dist(city, e["x"], e["z"])
    if d is None:
        return None
    return max(0.0, d - TOWER_STOP_M) / TOWER_SPEED_MS + TOWER_DECK_S


def foe_equipment(city, e, motion, ratios, med, foot, mem=None):
    """Guess for an enemy unit: None or dict(kind = 'tower'|'ram'|'ladder', point, eta s, why).
    Z13u: a unit narrower than EQUIP_WIDTH_M carries a tower or a ram and stays a carrier (mem) until its width rises above
    EQUIP_DROP_WIDTH_M; speed and approach alone no longer make a carrier (G13s: normal foot closing on the wall was taken
    for ladders, G13r: carriers march as fast as everybody)."""
    if not foot:
        return None
    a = approach(city, e, motion)
    if a is None:
        return None
    w = e.get("width")
    m = mem.setdefault(e["id"], {"on": False, "dropped": False, "votes": []}) if mem is not None else None
    if m is not None and w is not None:
        if w < EQUIP_WIDTH_M:
            m["on"] = True
        elif w > EQUIP_DROP_WIDTH_M and m["on"]:
            m["on"], m["dropped"] = False, True   # equipment left (tower docked or burnt, ram done): never a carrier again
    if m is not None and m["dropped"]:
        return None
    if (w is not None and w < EQUIP_WIDTH_M) or (m is not None and m["on"]):
        nc = "engine"
    else:
        nc = narrow_class(e, ratios, med)
        if nc == "engine":
            nc = "ladder"   # narrow by share only (no absolute width < 10 m): rather ladders than an engine
    at_foot = a["wd"] <= EQUIP_FOOT_M
    coming = a["closing"] >= EQUIP_CLOSING_MS
    slow = EQUIP_MOVING_MS <= a["speed"] <= EQUIP_SLOW_MS
    if not (at_foot or coming):
        if nc is None:
            return None
        # narrow and standing in front of the city: equipment that has not moved yet
    why = []
    if nc:
        why.append("narrow (%s)" % nc)
    if slow and coming:
        why.append("slow %.1f m/s" % a["speed"])
    if coming:
        why.append("closing %.1f m/s" % a["closing"])
    if at_foot:
        why.append("at the foot of the wall")
    engine = nc == "engine"
    if engine and a["gate"] is not None and dist(a["gate"]["pos"], a["point"]) > EQUIP_RAM_GATE_M:
        a = dict(a, gate=None)
    if a["gate"] is not None:
        kind = "ram" if engine else ("ladder" if nc else None)
    else:
        kind = "tower" if engine else ("ladder" if nc else None)
    if kind is None:
        return None
    if engine and m is not None:
        # tower or ram by the majority of the last 15 guesses (G13r: the projected wall point of E1.4 touched a gate for a
        # few seconds, the ram E1.6 looked like a tower while it was far out)
        m["votes"] = (m["votes"] + [kind])[-15:]
        nt, nr = m["votes"].count("tower"), m["votes"].count("ram")
        kind = "tower" if nt > nr else ("ram" if nr > nt else kind)
    eta = a["wd"] / max(a["closing"], 0.3) if not at_foot else 0.0
    if kind == "tower":
        te = tower_eta(city, e)
        if te is not None:
            eta = te
    return {"kind": kind, "point": a["point"], "eta": eta, "gate": a["gate"]["name"] if a["gate"] else None,
            "why": ", ".join(why) or "approach"}


# ---------------------------------------------------------------- Flaming missiles
_AMMO = None
AMMO_PATH = None     # Z18d: twai_ammo_<SET>.json of the mod set in use (set_ammo_file); None = twai_ammo.json here
_AMMO_JSON = None


def ammo_json():
    """Z18d: the whole ammunition table of the mod set in use (units, shots, proj), loaded once."""
    global _AMMO_JSON
    if _AMMO_JSON is None:
        _AMMO_JSON = {}
        for p in (AMMO_PATH, os.path.join(os.path.dirname(os.path.abspath(__file__)), "twai_ammo.json")):
            if not p:
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    _AMMO_JSON = json.load(f)
                break
            except (OSError, ValueError):
                continue
    return _AMMO_JSON


def set_ammo_file(path):
    """Z18d: use this mod set's twai_ammo_<SET>.json (None or a missing file: twai_ammo.json next to this file).
    Clears the cached tables."""
    global AMMO_PATH, _AMMO_JSON, _AMMO, _SHOTS
    AMMO_PATH = path if path and os.path.exists(path) else None
    _AMMO_JSON = _AMMO = _SHOTS = None
    return AMMO_PATH


def ammo_table():
    """Z13x: twai_ammo.json next to this file: every missile unit type -> {d: default projectile,
    flaming/whistling/heavy/poison: projectile} (DeI tables; only 764 of 5589 missile unit types have a flaming
    projectile, mostly bowf1-4, not arrow_flaming). Z18d: the mod set's file if set_ammo_file named one."""
    global _AMMO
    if _AMMO is None:
        _AMMO = ammo_json().get("units", {})
    return _AMMO


def flaming_projectile(utype, mtype=None):
    """(flaming projectile, default projectile) of a unit type; (None, None) when it has no flaming ammunition.
    Without the table the old guess by missile type."""
    a = ammo_table().get(utype)
    if a is not None:
        return a.get("flaming"), a.get("d")
    # unknown type (not in the DeI tables): the old guess by missile type
    return {"arrow": "arrow_flaming", "javelin": "javelin_fire"}.get(mtype), None


_SHOTS = None


def shot_table():
    """Z13y: twai_ammo.json 'shots': projectile -> shot type (projectiles tables of data.pack and DeI)."""
    global _SHOTS
    if _SHOTS is None:
        _SHOTS = ammo_json().get("shots", {})
    return _SHOTS


def shot_type(proj, flaming):
    """Z13y: shot type key for the bridge (change_shot_type): from the table, else by the name of the projectile."""
    s = shot_table().get(proj or "")
    if s:
        return s
    if flaming or (proj and ("flam" in proj or "fire" in proj)):
        return "small_arm_flaming"
    return "small_arm_default"


class Flaming:
    """Switches flaming ammunition on while a missile unit shoots at siege equipment, off otherwise.
    Z13y: a unit without an attack order (missiles on the wall shoot at will) burns while a carrier is within its range."""

    def __init__(self):
        self.no_fire = set()   # Z13x: unit types without flaming ammunition (logged once)
        self.on = {}
        self.t = {}
        self.seen = {}   # Z13t: enemy id -> (tick last seen as a carrier, carrier info)

    def lines(self, tac, st, groups, carriers):
        now = st["tick"]
        out = []
        for eid, c in (carriers or {}).items():
            self.seen[eid] = (now, c)
        tgt = {}
        skip = set()
        for g in groups:
            for uid in g.get("units") or []:
                if g.get("task") == "attack" and g.get("target"):
                    tgt[uid] = g["target"]
                elif g.get("task") == "release":
                    skip.add(uid)
        foes = tac.foes(st)
        seen_e = [e for e in st["units"] if (e.get("side") or e["id"][:1]) == "E" and e.get("kind") != "ship"
                  and (e.get("men") or 0) > 0 and not e.get("routing")]   # Z13z: also unseen
        for u in tac.own(st):
            uid = u["id"]
            if uid in skip:
                continue
            m = tac.db.get(u["type"]).get("missile") or {}
            if m.get("type") not in FLAME_TYPES:
                continue
            fproj, dproj = flaming_projectile(u["type"], m.get("type"))
            if not fproj:
                if u["type"] not in self.no_fire:
                    self.no_fire.add(u["type"])
                    tac.log("Flaming: %s (%s) has no flaming ammunition in the unit data" % (uid, u["type"]))
                continue
            if u.get("ammo") is not None and u["ammo"] <= 0:
                continue
            t = tgt.get(uid)
            if t is None:
                rng = m.get("range") or u.get("range") or 120
                early = [e for e in seen_e if dist(pos(e), pos(u)) <= FLAME_EARLY_K * rng and (
                    e["id"] in carriers or now - self.seen.get(e["id"], (-9999, None))[0] <= FLAME_STICKY_S)]
                inr = [e for e in foes if dist(pos(e), pos(u)) <= rng]
                if early:
                    # Z13y: shoots at will, a carrier is in range; Z13z: or comes into range soon (loaded in time)
                    t = min(early, key=lambda e: dist(pos(e), pos(u)))["id"]
                elif inr:
                    t = min(inr, key=lambda e: dist(pos(e), pos(u)))["id"]
                elif self.on.get(uid, False):
                    continue   # Z13z: nothing to shoot at: keep the ammunition (G13u2: flaming on and off every 8 s)
            want = t is not None and (t in carriers or now - self.seen.get(t, (-9999, None))[0] <= FLAME_STICKY_S)
            if want == self.on.get(uid, False):
                continue
            if now - self.t.get(uid, -99) < FLAME_GAP_S:
                continue
            self.on[uid] = want
            self.t[uid] = now
            # Z13x: the unit's own flaming projectile and back to its own default projectile (twai_ammo.json);
            # Z13y: as shot types (G13u: change_shot_type refused the projectile key bowf1)
            out.append("o=%s,ammo,flaming,%s" % (uid, shot_type(fproj, True)) if want else
                       "o=%s,ammo,normal,%s" % (uid, shot_type(dproj, False)))
            if want:
                c = carriers.get(t) or self.seen[t][1]
                tac.log("Flaming: %s shoots %s (%s, %s), flaming missiles on" % (uid, t, c["kind"], c["why"]))
            else:
                tac.log("Flaming: %s back to normal missiles (target %s carries no siege equipment)" % (uid, t or "-"))
        return out


# ---------------------------------------------------------------- Attack
class SiegeAttack:
    """The AI attacks a walled city. Created by the tactician once the city map is checked."""

    def __init__(self, tac):
        self.tac = tac
        self.phase = None
        self.phase_t = 0
        self.sector = None
        self.jobs = {}          # uid -> dict(job, k, pos, since, start_d)
        self.no_equip = set()   # own units that showed they carry nothing
        self.kinds = {}         # uid -> 'ladder' | 'engine' (guess from the width at the start)
        self.logged = set()
        self.open_gates = set()
        self.docked = {}        # Z13v: wall piece k -> dict(pos, walk, since, by) for towers that reached the wall
        self.follow = {}        # Z13v: uid -> dict(k, to, since) foot going up through a docked tower
        self.no_follow = set()  # Z13v: followers that did not get up in ATT_FOLLOW_MAX_S
        self.last_up = {}       # Z13v: uid -> tick of the last high sample
        self.veh_kind = {}      # Z13x: vehicle i -> 'tower' | 'ram' | 'engine' (kind of its first crew)
        self.veh_job = {}       # Z13x: vehicle i -> job of its last crew (wall piece or gate)
        self.veh_free = {}      # Z13x: vehicle i -> tick since no own unit is near it
        self.reocc = {}         # Z13x: uid -> dict(i, since): goes to take over vehicle i
        self.veh_crew = {}      # Z13z: vehicle i -> id of its crew (first narrow unit at it, or the unit that took it over)
        self.no_reocc = set()   # Z13x: units that did not take over a vehicle in ATT_REOCC_MAX_S
        self.gal = {}           # Z13z4: vehicle i without a crew at the start (gallery) -> dict(uid, since, k, pos, escort)
        self.burn = None        # Z13z4: dict(gate, k, pos, units, since) while units burn a second gate
        self.burn_done = set()  # Z13z4: gates tried already
        self.gate_state = {}    # Z13z3: gate name -> dict(hold, taken, away, front, retry, since): taken from inside (sticky)
        self.holder = None      # Z13z3: (uid, gate name): the unit that holds a taken gate from inside
        self.clear = {}         # Z13z3: uid -> enemy id: own foot inside clears the enemies before it goes to the square
        self.pincer = {}        # Z13z5: uid -> dict(door, stage top|down, t, side): comes down at another wall door
        self.pincer_done = set()
        self.hands_tried = set()  # Z13z7: ram crews left to the game AI once (ATT_RAM_HANDS_OFF)

    # --- planning
    def choose_sector(self, st):
        """Main gate and docking pieces next to it. Cost: distance of the army, towers that cover the approach,
        length of the way from the gate to the square."""
        c = self.tac.city
        own = self.tac.own(st)
        if not own or not c.gates:
            return None
        ac = (sum(u["x"] for u in own) / len(own), sum(u["z"] for u in own) / len(own))
        best = None
        for g in c.gates:
            go = g.get("outside") or g["pos"]
            cover = sum(1 for t in c.tower_pts if dist(t, go) <= ATT_TOWER_RANGE_M - 30.0)
            rl = (g.get("route") or {}).get("m") or 400
            cost = dist(ac, go) + 60.0 * cover + 0.5 * rl
            if best is None or cost < best[0]:
                best = (cost, g, cover)
        _cost, gate, cover = best
        cands = self.dock_candidates(gate, ac, ATT_SECTION_M, ATT_GATE_GAP_M)
        if not cands:
            # Z13v: wide maps (survey of all 96 walled maps): look further from the gate and closer to the towers
            cands = self.dock_candidates(gate, ac, ATT_SECTION_FAR_M, ATT_GATE_GAP_MIN_M)
        cands.sort(key=lambda x: x[0])
        docks = []
        for _d, p, front in cands:
            if all(dist(p["pos"], q["pos"]) >= ATT_DOCK_SPACING_M for q, _f in docks):
                docks.append((p, front))
            if len(docks) >= ATT_DOCK_PIECES:
                break
        stage = self.stage_point(gate, ac)
        sec = {"gate": gate, "cover": cover, "docks": docks, "stage": stage, "army": ac}
        self.tac.log("Siege attack: main gate %s (towers covering the approach %d, way to the square %s m), %d docking "
                     "pieces %s, staging at (%.0f, %.0f)" % (
                         gate["name"], cover, (gate.get("route") or {}).get("m", "?"), len(docks),
                         ", ".join("%d (%.0f, %.0f)" % (p["k"], p["pos"][0], p["pos"][1]) for p, _f in docks),
                         stage[0], stage[1]))
        return sec

    def dock_candidates(self, gate, ac, section_m, gap_m):
        """Wall pieces a tower or ladder can be set against: [(distance of the front point to the army, piece, front)].
        Z13v: with the dock line (hint type 35, a closed ring ~10 m outside the wall on all walled maps) a piece counts
        when it lies within ATT_DOCK_D35_M of that line, and the front point lies 15 m outside of the line; without it
        the old rule (straight pieces, front 18 m along the wall normal)."""
        c = self.tac.city
        avoid = [p for p in c.tower_pts] + [gg["pos"] for gg in c.gates]
        l35 = _lines(c, 35)
        lim = ATT_DOCK_D35_M
        if l35:
            # Z13v: large maps have thicker walls (pieces 13-16 m from the dock line instead of 4-6 m)
            ds = sorted(_nearest(l35, p["pos"][0], p["pos"][1])[0] for p in getattr(c, "pieces", []) or []
                        if p.get("cat") == "fort_wall" and "straight" in p["key"])
            if ds:
                lim = max(ATT_DOCK_D35_M, ds[len(ds) // 2] + 6.0)
        out = []
        for p in getattr(c, "pieces", []) or []:
            key = p["key"]
            if p.get("cat") != "fort_wall" or any(w in key for w in ATT_DOCK_SKIP):
                continue
            if not l35 and "straight" not in key:
                continue
            if dist(p["pos"], gate["pos"]) > section_m or any(dist(p["pos"], a) < gap_m for a in avoid):
                continue
            front = None
            if l35:
                nb = _nearest(l35, p["pos"][0], p["pos"][1])
                if nb is None or nb[0] > lim:
                    continue
                q = nb[1]
                n = norm(q[0] - p["pos"][0], q[1] - p["pos"][1]) if nb[0] > 1.0 else wall_normal_out(c, p["pos"])
                if n and n != (0.0, 0.0):
                    front = (q[0] + n[0] * 15.0, q[1] + n[1] * 15.0)
            else:
                n = wall_normal_out(c, p["pos"])
                if n is not None:
                    front = (p["pos"][0] + n[0] * 18.0, p["pos"][1] + n[1] * 18.0)
            if front is None or c.is_inside(front[0], front[1]) is True or not walkable(c, front):
                continue
            out.append((dist(front, ac), p, front))
        return out

    def stage_point(self, gate, ac):
        """Point on the way from the gate to the army, out of reach of every tower."""
        c = self.tac.city
        go = gate.get("outside") or gate["pos"]
        d = norm(ac[0] - go[0], ac[1] - go[1])
        if d == (0.0, 0.0):
            d = norm(go[0] - c.plaza[0], go[1] - c.plaza[1])
        need = STS.tower_range(self)[0] + ATT_STAGE_MARGIN_M   # STS1: the range of the loaded data (190 m was Rome II)
        ok = lambda p: (all(dist(p, t) >= need for t in c.tower_pts) and walkable(c, p)
                        and c.is_inside(p[0], p[1]) is not True and max(abs(p[0]), abs(p[1])) < 1000)
        for k in range(120, 800, 10):
            p = (go[0] + d[0] * k, go[1] + d[1] * k)
            if ok(p):
                return p
        # Z13v: nothing on the straight line (survey: 13 maps, towers all round): other directions, nearest to the army
        best = None
        for deg in range(-90, 91, 15):
            a = math.radians(deg)
            dd = (d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a))
            for k in range(120, 800, 10):
                p = (go[0] + dd[0] * k, go[1] + dd[1] * k)
                if ok(p):
                    if best is None or dist(p, ac) < dist(best, ac):
                        best = p
                    break
        if best is not None:
            return best
        return (go[0] + d[0] * 300.0, go[1] + d[1] * 300.0)

    def start_kind(self, u, r, med):
        """Z13v: equipment by the absolute width at the start (G13r: tower pushers 7 m, ram 9 m, other foot 15-25 m):
        'tower', 'ram', else the old share rule ('engine', 'ladder')."""
        w = u.get("width")
        if u.get("kind") in ("inf", "ranged") and w and w < EQUIP_WIDTH_M and not self.tac.is_general(u):   # XB1b
            return "tower" if w <= ATT_TOWER_MAX_W else "ram"
        return narrow_class(u, r, med)

    # --- state of the city
    def gate_open(self, st, g):
        """Gate broken (bridge health) or taken from inside (Z13z3: sticky state of gate_update)."""
        if self.gate_broken(st, g):
            return True
        s = self.gate_state.get(g["name"])
        return bool(s and s.get("taken"))

    def gate_broken(self, st, g):
        b = (st.get("buildings") or {}).get(g.get("k"))
        return bool(b and b.get("health") is not None and b["health"] <= ATT_GATE_OPEN_HEALTH)

    def gate_update(self, st, foes):
        """Z13z3 (G13w2): once per step. A gate is taken when own foot stands inside within ATT_GATE_HOLD_M of it (really
        behind the wall, not on it) while no enemy is within ATT_GATE_FREE_M, for ATT_GATE_TAKE_S. Taken stays (no flicker)
        until no own foot is inside within 60 m for ATT_GATE_LOST_S, or the first own unit in front of the gate stays
        outside within 25 m of it for ATT_GATE_STUCK_S (then the game did not open it: "not open after all")."""
        tac, c, now = self.tac, self.tac.city, st["tick"]
        foot = [u for u in tac.own(st) if u.get("kind") == "inf"]
        live = [e for e in foes if not e.get("routing")]
        for g in c.gates:
            s = self.gate_state.setdefault(g["name"], {"hold": None, "taken": False, "away": None, "front": None,
                                                       "retry": -9999, "since": None})
            if self.gate_broken(st, g):
                continue
            own_now = False
            if ATT_GATE_OWNER:
                b = (st.get("buildings") or {}).get(g.get("k")) or {}
                ow = b.get("owner")
                if ow is not None and s.get("owner0") is None and not s["taken"]:
                    s["owner0"] = ow
                o0 = s.get("owner0")
                own_now = ow is not None and o0 is not None and ow >= 0 and ow != o0
                if own_now and not s["taken"]:
                    s.update(taken=True, away=None, front=None, since=now)
                    tac.log("Siege attack: %s taken: its owner changed %g -> %g (the attacker holds it, it counts open)" % (
                        g["name"], o0, ow))
                    continue
            gp = g["pos"]
            behind = [u for u in foot if c.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True
                      and (c.wall_dist(u["x"], u["z"]) or 0.0) >= 12.0]
            if not s["taken"]:
                ins = [u for u in behind if dist(pos(u), gp) < ATT_GATE_HOLD_M]
                free = not any(dist(pos(e), gp) < ATT_GATE_FREE_M for e in live)
                if ins and free and now - s["retry"] >= ATT_GATE_RETRY_S:
                    if s["hold"] is None:
                        s["hold"] = now
                    if now - s["hold"] >= ATT_GATE_TAKE_S:
                        s.update(taken=True, away=None, front=None, since=now)
                        tac.log("Siege attack: %s taken from inside (%s held it %d s, no enemy within %d m): it counts "
                                "open" % (g["name"], ", ".join(u["id"] for u in ins), now - s["hold"], int(ATT_GATE_FREE_M)))
                else:
                    s["hold"] = None
                continue
            if any(dist(pos(u), gp) < 60.0 for u in behind):
                s["away"] = None
            elif s["away"] is None:
                s["away"] = now
            outp = g.get("outside") or gp
            waiting = [u for u in foot if c.is_inside(u["x"], u["z"]) is not True and tac.elevated(u) is not True
                       and dist(pos(u), gp) < 25.0 and dist(pos(u), outp) <= dist(pos(u), gp) + 25.0]
            if ATT_GATE_OWNER:
                vs = [(v["x"], v["z"]) for v in (st.get("vehicles") or {}).values() if v.get("x") is not None]
                waiting = [u for u in waiting if not any(dist(pos(u), q) <= ATT_GATE_VEH_M for q in vs)]
                if own_now:
                    waiting = []      # the owner says the attacker holds the gate: no "not open after all"
            if RAMKEEP_ON:
                waiting = [u for u in waiting if not RK.ram_crew(self, st, u)]   # RM1: kept ram crew
            waiting = [u for u in waiting if not GQ.held(self, u["id"])]   # GQ1c: it waits for its wave at the gate
            fr = min(waiting, key=lambda u: dist(pos(u), gp))["id"] if waiting else None
            if fr is None:
                s["front"] = None
            elif s["front"] is None or s["front"][0] != fr:
                s["front"] = (fr, now)
            why = None
            if s["away"] is not None and now - s["away"] >= ATT_GATE_LOST_S and not own_now:
                why = "no own foot inside at it for %d s" % ATT_GATE_LOST_S
            elif s["front"] is not None and now - s["front"][1] >= ATT_GATE_STUCK_S:
                why = "%s waits in front of it for %d s" % (s["front"][0], ATT_GATE_STUCK_S)
                s["retry"] = now
            if why:
                s.update(taken=False, hold=None, away=None, front=None)
                tac.log("Siege attack: %s is not open (any more): %s" % (g["name"], why))

    def up(self, u):
        """On the wall: by height against the ground nearby, or (no ground sample nearby) the unit itself climbed at
        least ATT_CLIMB_M within its recorded history (ladder or tower)."""
        h = self.tac.elevated(u)
        if h is not None:
            return h
        alts = [p[3] for p in self.tac.siege_motion.h.get(u["id"], []) if p[3] is not None]
        return bool(alts) and alts[-1] - min(alts) >= ATT_CLIMB_M

    def climbing(self, u):
        """Z13z7: the unit stands at least 3 m above its lowest recorded height (on a ladder or a tower floor)."""
        alts = [p[3] for p in self.tac.siege_motion.h.get(u["id"], []) if p[3] is not None]
        return bool(alts) and u.get("alt") is not None and u["alt"] - min(alts) >= 3.0

    def is_up(self, u, now):
        """Z13v: up(), held ATT_UP_HOLD_S after the last high sample while the unit stays near the wall."""
        if self.up(u):
            self.last_up[u["id"]] = now
            return True
        t = self.last_up.get(u["id"])
        return t is not None and now - t <= ATT_UP_HOLD_S and self.tac.city.wall_dist(u["x"], u["z"]) <= 25.0

    def on_wall(self, st):
        return [u for u in self.tac.own(st) if self.is_up(u, st["tick"])]

    # --- one step
    def set_phase(self, p, now, why):
        if p != self.phase:
            self.tac.log("Siege attack: phase %s -> %s (%s)" % (self.phase, p, why))
            if self.phase is not None:
                self.tac.ask("Siege attack phase %s (%s)" % (p, why))   # Z13z7: a fundamental change for Claude
            self.phase = p
            self.phase_t = now

    def step(self, st, foes, used):
        tac, c, now = self.tac, self.tac.city, st["tick"]
        tac.update_ground(st)
        if self.sector is None:
            if tac.city_ok is not True:
                return []     # positions are placeholders until the deployment check of the city map (check_city)
            self.sector = self.choose_sector(st)
            if self.sector is None:
                return []
            r, med = width_ratios([u for u in tac.own(st)])
            for u in tac.own(st):
                k = self.start_kind(u, r, med)
                if k:
                    self.kinds[u["id"]] = k
            if self.kinds:
                tac.log("Siege attack: equipment guess by formation width (narrow = carries equipment): %s" % ", ".join(
                    "%s %s" % (uid, k) for uid, k in sorted(self.kinds.items())))
            self.set_phase("approach", now, "battle start")
        sec = self.sector
        __import__("twai_wallshift").plan(tac)   # WSH1: the game's numbers of the wall pieces (cached per battle)
        gate = sec["gate"]
        stage = sec["stage"]
        own = [u for u in tac.own(st) if u["id"] not in used]
        if not own:
            return []
        from twai_tactics import is_cav, is_missile
        role = {u["id"]: tac.eff_role(u) for u in own}
        general = [u for u in own if tac.is_general(u)]
        cav = [u for u in own if u not in general and (is_cav(role[u["id"]]) or role[u["id"]] in ("elephant", "chariot"))]
        art = [u for u in own if role[u["id"]] == "artillery"]
        miss = [u for u in own if u not in general and u not in cav and u not in art and is_missile(role[u["id"]])]
        foot = [u for u in own if u not in general and u not in cav and u not in art and u not in miss]
        outside_foes = [e for e in foes if c.is_inside(e["x"], e["z"]) is not True and tac.elevated(e) is not True]
        self.gate_update(st, foes)
        opened = [g for g in c.gates if self.gate_open(st, g)]
        for g in opened:
            if g["name"] not in self.open_gates:
                tac.log("Siege attack: %s is open (%s)" % (g["name"], "broken" if self.gate_broken(st, g) else "taken"))
        self.open_gates = {g["name"] for g in opened}
        up = self.on_wall(st)
        fwd = norm(gate["pos"][0] - stage[0], gate["pos"][1] - stage[1])
        lat = (fwd[1], -fwd[0])
        # phase changes
        if self.phase == "approach":
            near = [u for u in foot if dist(pos(u), stage) <= ATT_STAGE_NEAR_M + 40.0]
            if now - self.phase_t >= ATT_STAGE_WAIT_S or (foot and len(near) >= 0.8 * len(foot)):
                self.set_phase("assault", now, "army at the staging line" if len(near) >= 0.8 * len(foot) else
                               "%d s waited" % ATT_STAGE_WAIT_S)
        if self.phase == "assault" and (opened or up):
            self.set_phase("breach", now, "gate %s open" % opened[0]["name"] if opened else
                           "own men on the wall: %s" % ", ".join(u["id"] for u in up))
        if self.phase == "breach":
            inside = [u for u in foot if c.is_inside(u["x"], u["z"]) is True]
            if foot and len(inside) >= 0.5 * len(foot):
                self.set_phase("city", now, "half of the foot is inside")
            elif SCV.rh_city(self, st):    # SCV1 fix 12.12.: a rider army has no foot to wait for
                self.set_phase("city", now, "rider army: no fit foot, the gate is open")
        groups = []

        def add(g, why):
            groups.append(g)
            for uid in g["units"]:
                used.add(uid)
                tac.notes[uid] = why

        # sally: enemies outside the city close to own units are fought by the nearest units (never by the carriers)
        busy = set()
        locked = self.locked(st) if ATT_LOCK_ON else set()
        for e in outside_foes:
            near = [u for u in foot + cav if u["id"] not in busy and u["id"] not in self.jobs
                    and not (RAMHOLD_ON and u["id"] in self.reocc)   # RM1 fix 21.12.: a take-over walker is a carrier
                    and u["id"] not in locked and dist(pos(u), pos(e)) <= ATT_SALLY_M and not SCV.burner(self, u["id"])]
            near = SCV.sally(self, st, near, e, foes, cav)     # SCV1: a rider only when the force check allows it
            for u in sorted(near, key=lambda u: dist(pos(u), pos(e)))[:2]:
                busy.add(u["id"])
                add({"name": "Sally %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                     "run": True, "on_target_lost": "halt"}, "fights %s, who came out of the city" % e["id"])
        self._sgb1_foot = foot   # SGB1b: the foot the hook below may use as helpers
        for g, why in SGB.groups(self, st, foes, cav, busy, now, general):   # SGB1 (owner 21.12.): free riders help the general
            add(g, why)
        foot = [u for u in foot if u["id"] not in busy]
        cav = [u for u in cav if u["id"] not in busy]
        import twai_cityatt as CA     # SG1 city.11: all siege equipment lost, no gate open: withdraw or burn a gate
        if CA.step(self, st, [u for u in own if u["id"] not in used], foes, add):
            return groups
        # --- assault jobs: who carries equipment
        if self.phase in ("assault", "breach", "city"):
            import twai_enginelost as SE1     # SE1: crew of a lost engine back to the staging line (switch SE1_ON)
            SE1.release(self, st, foot)
            self.update_jobs(st, foot, gate)
        MPW.rams(self, st, foot, gate)   # MPW1: ram crews TWAI commanded before get their gate job at once
        if self.phase == "approach":
            # Z13v: carriers keep their equipment and get no formation order (a width order may make them leave it)
            for u in foot:
                if self.kinds.get(u["id"]) in ("tower", "ram", "engine") and u["id"] not in used and not MPW.leads(self, u["id"]):
                    if ATT_RAM_HANDS_OFF and self.kinds.get(u["id"]) == "ram" and not MPW.commanded(tac, u["id"]):
                        self.hands_off(u["id"], True)
                        add({"name": "Ram %s" % u["id"], "units": [u["id"]], "task": "keep"},
                            "ram crew with the game AI from the start (never commanded, the game rams)")
                        continue
                    if ATT_CARRIER_KEEP:
                        # pure halt = the bridge's uc:halt() (takes control, stops where it stands): no march order; with
                        # no order at all the game AI would push the engine to the wall alone (no take_control yet)
                        add({"name": "Carrier %s" % u["id"], "units": [u["id"]], "task": "halt", "pure": True},
                            "keeps its siege equipment (%s) until the assault, halt without a march order (a march order "
                            "turns the engine)" % self.kinds[u["id"]])
                        continue
                    add({"name": "Carrier %s" % u["id"], "units": [u["id"]], "task": "halt", "free_form": True},
                        "keeps its siege equipment (%s) until the assault" % self.kinds[u["id"]])
        carriers = [u for u in foot if u["id"] in self.jobs]
        for u in carriers:
            self._carrier_group(u, add, c)
        up_ids = {u["id"] for u in up}
        # Z13v: own foot down inside the city (over the wall) goes for the gate like the men on the wall
        inside = [u for u in foot if u["id"] not in up_ids and c.is_inside(u["x"], u["z"]) is True
                  and u["id"] not in self.jobs and u["id"] not in used]
        up = up + inside
        up_ids |= {u["id"] for u in inside}
        rest = [u for u in foot if u["id"] not in self.jobs and u["id"] not in used and u["id"] not in up_ids]
        # --- the others
        entry = None
        if opened:
            entry = min(opened, key=lambda g: dist(g["pos"], stage))
        # Z13x: siege vehicles without crew (v= lines of the bridge) get a new one from the waiting foot
        __import__("twai_misscrew").step(self, st)   # MSC1 (owner 21.12.): a missile crew drops its vehicle first
        __import__("twai_towersync").step(self, st, foes)   # TS1 (owner 21.12.): towers and ladders set off together
        self.update_vehicles(st, rest)
        for u in rest:
            r = self.reocc.get(u["id"])
            if r and __import__("twai_crewnudge").step(self, st, u, r, add):
                continue   # CN1 (owner tests 21.12.): a short push shows whether the new crew holds the tower
            if r:
                add({"name": "Crew %s" % u["id"], "units": [u["id"]], "task": "occupy", "vehicle": r["i"], "run": True},
                    "takes over the %s (vehicle %d) that lost its crew" % (self.veh_kind.get(r["i"], "equipment"), r["i"]))
        rest = [u for u in rest if u["id"] not in used]
        # Z13z4 (owner G13w3: the galleries stood unused; they go with the ladders and towers, more units walk right
        # behind them under cover)
        if GAL.SE2_ON:
            GAL.step(self, st, rest, add)     # SE2: in place of gallery_step (one crew, no escort, SE1 when lost)
        else:
            self.gallery_step(st, rest, add)
        rest = [u for u in rest if u["id"] not in used]
        # Z13z4 (owner G13w3: with a clear superiority, or while most defenders are busy at one wall section, burn
        # another gate with shielded melee units of little value or missile units, in melee mode)
        SCV.rh_burn(self, st, foot, cav)    # SCV1 fix 12.12.: a rider army with no foot gate taker burns the gate (burn_step carries it on)
        self.burn_step(st, rest, foes, gate, add)
        rest = [u for u in rest if u["id"] not in used]
        # Z13v: foot goes up through the docked towers while no gate is open (G13r: the game AI fed three units over
        # the deck once the defenders gave way)
        self.update_follow(st, rest, opened)
        if ATT_GATE_QUEUE and opened and self.phase in ("breach", "city"):   # GQ1 (owner 01.12.2026)
            GQ.step(self, st, foes, rest, opened, stage, min(opened, key=lambda g: dist(g["pos"], stage)), add,
                    [u for u in cav if u["id"] not in used])   # GQ1c fix 21.12. f: riders may support a second gate
        elif ATT_GATE_QUEUE and GQ.GQW_ON and not opened and self.phase in ("assault", "breach"):
            GQ.forward(self, st, foes, rest, stage, add)   # GQ1c (owner 21.12.): ready at the gate when the ram breaks it
        for u in rest:
            f = self.follow.get(u["id"])
            if f:
                if f.get("zone") and tac.zone_ok():
                    add({"name": "Follow %s" % u["id"], "units": [u["id"]], "task": "zone", "to": list(f["to"]), "run": True},
                        "goes up over the docked tower at wall piece %d (occupy_zone on the walkway)" % f["k"])
                    continue
                g = {"name": "Follow %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(f["to"]), "shape": "free",
                     "positions": [{"unit": u["id"], "x": f["to"][0], "z": f["to"][1]}], "run": True, "free_form": True}
                if ATT_FOLLOW_ENGAGE:
                    g["engage_within_m"] = 30
                add(g, "goes up through the docked tower at wall piece %d" % f["k"])
        rest = [u for u in rest if u["id"] not in used]
        __import__("twai_towerwalk").step(self, st, rest, add)   # TW1 (owner 21.12.): melee foot walks behind the towers
        rest = [u for u in rest if u["id"] not in used]
        # Z13z3: one own unit holds a taken gate from inside while the army comes in (else the gate test flickered)
        self.update_holder(st, entry, [u for u in up if u["id"] not in used], add)
        # Z13z3 (owner G13w2: not to the square first; kill the troops or go clearly round them, else they hit the
        # column on the march without formation): own foot inside or on the wall first fights the enemies near it
        gate_first = ATT_GATE_FIRST and entry is None and self.phase in ("breach", "city")
        team = self.gate_team(st, [u for u in up if u["id"] not in used], foes, gate) if (gate_first and ATT_GATE_ONE) else None
        if self.phase in ("breach", "city"):
            if ATT_PINCER_ON or ATT_STAY_UP:
                self.pincer_step(st, foes, [u for u in up if u["id"] not in used], add,
                                 gate_door=self.inner_target(gate) if gate_first else None, team=team)
            if ATT_SPREAD:
                # SN: capture gate, then the ways round by other streets; what is left gets the old orders below
                self.spread = getattr(self, "spread", None) or STR.Spread()
                self.spread.step(self, st, foes, [u for u in up + rest if u["id"] not in used], used, add, gate, entry, team)
            if team is None:
                self.clear_step(st, foes, [u for u in up if u["id"] not in used], used, add,
                                way_to=self.inner_target(gate) if gate_first else None, gate=gate if gate_first else None)
            else:
                # Z13z10: only the gate team keeps to the way to the gate; the others clear the enemies near them
                self.clear_step(st, foes, [u for u in up if u["id"] not in used and u["id"] in team], used, add,
                                way_to=self.inner_target(gate), gate=gate)
                self.clear_step(st, foes, [u for u in up if u["id"] not in used and u["id"] not in team], used, add)
        rest = [u for u in rest if u["id"] not in used]
        self._foot_groups(entry, rest, add, used, stage, fwd, gate, up, tac, team, st, foes, c)
        return self._other_groups(sec, foes, tac, miss, used, stage, fwd, lat, add, gate, c, art, st, opened, entry, cav, general, groups)

    def _carrier_group(self, u, add, c):
        """SPLIT2: SiegeAttack.step part, one unit with a siege job: gallery, hands on the engine, game control, walk to the engine, claim, assault order."""
        j = self.jobs[u["id"]]
        if j.get("gallery"):
            if j.get("walk") is not None:
                p = tuple(j["out"])
                add({"name": "Gallery %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                     "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": False, "free_form": True},
                    "pushes its gallery to wall piece %d (cover for the units behind it)" % j["k"])
            else:
                add({"name": "Gallery %s" % u["id"], "units": [u["id"]], "task": "halt", "free_form": True},
                    "holds its gallery at wall piece %d as cover" % j["k"])
            return
        if j.get("hands") is not None:
            add({"name": "Ram %s" % u["id"], "units": [u["id"]], "task": "keep"},
                "ram crew with the game AI from the start (never commanded): it rams %s %d" % (j["what"], j["k"]))
            return
        if __import__("twai_towersync").hold(self, j, u, add):   # TS1: together, no tower far ahead (not in bow reach)
            return
        __import__("twai_recrewdock").step(self, j, u)   # RCD1: a take-over crew occupies its tower again first, a tower that did not start goes to the game AI
        if __import__("twai_ladgame").hand(self, j, u, max(1, j.get("since") or 1)):   # LG1
            add({"name": "Ladder %s" % u["id"], "units": [u["id"]], "task": "release"},
                "sets up its %s at wall piece %d with the game AI (LG1)" % (self.kinds.get(u["id"]) or "equipment", j["k"]))
            return
        if j.get("game"):
            add({"name": "Ram %s" % u["id"], "units": [u["id"]], "task": "release"},
                "rams %s %d with the game AI (TWAI takes it back when the gate is open)" % (j["what"], j["k"]))
            return
        if j.get("walk") is not None:
            # Z13z3: the ram crew pushes the ram to the gate by a move order (point only: a width order may make it
            # leave the ram)
            g0 = next((g for g in c.gates if g.get("k") == j["k"]), None)
            p = tuple(j["pos"])
            if g0 is not None and g0.get("outside"):
                gx, gz = g0["pos"]
                ox, oz = g0["outside"]
                ln = math.hypot(ox - gx, oz - gz) or 1.0
                p = (gx + (ox - gx) * ATT_RAM_WALK_OUT_M / ln, gz + (oz - gz) * ATT_RAM_WALK_OUT_M / ln)
            add({"name": "Ram %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                 "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": False, "free_form": True},
                "pushes its %s to %s %d by a move order (attack_building did not move it)" % (
                    self.kinds.get(u["id"]) or "ram", j["what"], j["k"]))
            return
        if j.get("claim"):
            add({"name": "Crew %s" % u["id"], "units": [u["id"]], "task": "occupy", "vehicle": j["claim"][0],
                 "run": False}, "occupies its %s (vehicle %d) by script before the assault" % (
                self.kinds.get(u["id"]) or "equipment", j["claim"][0]))
            return
        add({"name": "Assault %s" % u["id"], "units": [u["id"]], "task": "assault", "building": j["k"],
             "building_pos": [j["pos"][0], j["pos"][1]], "run": False,
             "at": __import__("twai_wallkey").at(self.tac, j["k"])},   # WSC1: the wall piece's spot and name for the bridge
            "assault with siege equipment on %s %d at (%.0f, %.0f)" % (j["what"], j["k"], j["pos"][0], j["pos"][1]))

    def _foot_groups(self, entry, rest, add, used, stage, fwd, gate, up, tac, team, st, foes, c):
        """SPLIT2: SiegeAttack.step part, foot without a siege job and men on the wall: wait at the staging line or on the wall, or go in through the way in and to the square."""
        if self.phase in ("approach", "assault") or entry is None:
            # wait in line at the staging point (out of tower range), facing the gate
            if ATT_CARRIER_KEEP:
                # Z13z6: a carrier without a job yet (second ram, no free dock) waits where it is, no march order
                for u in [u for u in rest if self.kinds.get(u["id"]) in ("tower", "ram", "engine")
                          and u["id"] not in self.no_equip]:
                    add({"name": "Carrier %s" % u["id"], "units": [u["id"]], "task": "halt", "pure": True},
                        "keeps its siege equipment (%s), waits for a free dock or gate (halt, no march order)" % self.kinds[u["id"]])
                rest = [u for u in rest if u["id"] not in used]
            if rest:
                if ATT_ROWS_BY_FRONT:
                    rest = sorted(rest, key=lambda u: -((u["x"] - stage[0]) * fwd[0] + (u["z"] - stage[1]) * fwd[1]))
                rows = [rest] if len(rest) <= ATT_LINE_MAX else [rest[:(len(rest) + 1) // 2], rest[(len(rest) + 1) // 2:]]
                for i, row in enumerate(rows):
                    p = (stage[0] - fwd[0] * 45.0 * i, stage[1] - fwd[1] * 45.0 * i)
                    p = STS.foot_row(self, st, row, p, fwd, gate, foes, i)     # STS1: out of reach with the whole line
                    add({"name": "Stage foot %d" % (i + 1), "units": [u["id"] for u in row], "task": "move",
                         "to": list(p), "shape": "line", "face": list(gate["pos"]), "engage_within_m": 50},
                        "waits out of tower range at the staging line")
            for u in up:
                if u["id"] not in used and ATT_STAY_UP and tac.elevated(u) is True:
                    # Z13z7: on the wall: no ground order (it is sent along the walkway to a door from the breach on)
                    add({"name": "Wall %s" % u["id"], "units": [u["id"]], "task": "keep"},
                        "on the wall: stays up (no ground order), down only at a wall door")
                    continue
                if u["id"] not in used and team is not None and u["id"] not in team:
                    # Z13z10 (owner G13w8: one unit at the gate is enough while it is not attacked): the others wait
                    # where they came down and fight what comes near
                    add({"name": "Wait %s" % u["id"], "units": [u["id"]], "task": "halt", "engage_within_m": 40},
                        "inside: waits near its wall door, %s takes %s" % (self.gate_taker, gate["name"]))
                    continue
                if u["id"] not in used:
                    tg = self.inner_target(gate)
                    add({"name": "Wall %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(tg),
                         "shape": "free", "positions": [{"unit": u["id"], "x": tg[0], "z": tg[1]}], "run": True,
                         "engage_within_m": 40}, "on the wall: goes down inside to %s to take it" % gate["name"])
        else:
            # breach or city: in through the open gate and on to the square
            g = entry or gate
            way = self.way_in(g)
            if ATT_CITY_CLEAR and entry is not None:
                self.city_clear(st, foes, [u for u in rest + up if u["id"] not in used], entry, add)
            ways = self.square_ways(g) if (ATT_TWO_WAYS and entry is not None) else []
            n_in = 0
            for u in rest + [u for u in up if u["id"] not in used]:
                if u["id"] in used:
                    continue
                if ATT_STAY_UP and tac.elevated(u) is True:
                    # Z13z7 (G13w6: the way in through the open gate led units on the wall back down the tower)
                    add({"name": "Wall %s" % u["id"], "units": [u["id"]], "task": "keep"},
                        "on the wall: stays up (no ground order), down only at a wall door")
                    continue
                at_sq = dist(pos(u), c.plaza) <= ATT_SQUARE_M
                wps = [] if c.is_inside(u["x"], u["z"]) is True else [list(p) for p in way[:-1]]
                why = "holds the square" if at_sq else "goes in through %s to the square" % g["name"]
                sqw = (self.__dict__.get("_gqn_sq") or {}).get(u["id"]) if entry is not None else None
                if sqw and not at_sq:
                    wps = [list(p) for p in sqw]      # GQ1c fix 21.12. g: by free streets only
                    why += " by the free streets"
                elif ways and not at_sq:
                    k = n_in % len(ways)
                    n_in += 1
                    # only the street points still ahead of the unit (nearer to the square than it)
                    dsq = dist(pos(u), c.plaza)
                    wps += [list(p) for p in ways[k] if dist(p, c.plaza) < dsq - 10.0]
                    why += " along the streets (way %d of %d)" % (k + 1, len(ways))
                add({"name": "In %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(c.plaza),
                     "shape": "free", "positions": [{"unit": u["id"], "x": c.plaza[0], "z": c.plaza[1]}],
                     "waypoints": wps, "run": not at_sq, "engage_within_m": 45}, why)

    def _other_groups(self, sec, foes, tac, miss, used, stage, fwd, lat, add, gate, c, art, st, opened, entry, cav, general, groups):
        """SPLIT2: SiegeAttack.step part, missiles (cover the docking pieces), artillery (the ram's gate), cavalry and the general; returns all groups."""
        # missiles: cover the docking pieces from ATT_MISSILE_COVER_M, shoot the defenders on the wall there
        cover = self.cover_point(sec)
        wall_foes = [e for e in foes if tac.elevated(e) is True]
        STS.begin(self, st, groups, {u["id"] for u in list(miss) + list(cav) + list(general)}, stage)   # STS1
        for i, u in enumerate(miss):
            if u["id"] in used:
                continue
            if self.phase == "approach":
                fo, o = SGM.duel_order(self, st, u, miss, gate, foes)     # SGM1 (owner 21.12.): a missile duel they win
                if o is not None:
                    add(o[0], o[1])
                    continue
                p = STS.missiles(self, st, u, miss, stage, fwd, lat, gate, fo, used)
                add({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                     "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "face": list(gate["pos"])},
                    "missiles in front of the staging line")
                continue
            o = SGM.missile_order(self, st, u, i, miss, stage, fwd, lat, gate, foes, opened) if SGM.SGM1_ON else None
            if o is not None:     # SGM1 (owner 21.12.): no move-up into tower range without a working assault
                add(o[0], o[1])
                continue
            rng = (tac.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or 120
            tg = [e for e in wall_foes + [e for e in foes if c.is_inside(e["x"], e["z"]) is True]
                  if dist(pos(e), pos(u)) <= rng]
            if tg:
                e = min(tg, key=lambda f: dist(pos(f), cover))
                add({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                     "on_target_lost": "halt"}, "covers the assault, shoots %s" % e["id"])
            else:
                p = (cover[0] + lat[0] * (i - len(miss) / 2.0) * 35.0, cover[1] + lat[1] * (i - len(miss) / 2.0) * 35.0)
                add({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                     "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "face": list(gate["pos"])},
                    "moves up to cover the assault (%d m from the wall)" % ATT_MISSILE_COVER_M)
        # artillery: shoots the main gate
        # Z24: once a gate is open: the towers covering the gate and the docking pieces, then enemies outside
        arty = getattr(tac, "arty", None)
        for u in art:
            if u["id"] not in used:
                job = arty.siege_job(self, st, u, gate, opened, foes) if arty is not None else None
                if job is not None:
                    add(job[0], job[1])
                    continue
                add({"name": "Artillery %s" % u["id"], "units": [u["id"]], "task": "assault", "building": gate["k"],
                     "building_pos": list(gate["pos"]), "run": False, "at": __import__("twai_wallkey").at(self.tac, gate["k"])},
                    "artillery shoots %s" % gate["name"])   # WSC1: the gate's spot and name
        # cavalry: flanks of the staging line, into the city only when a gate is open and the foot is inside
        cin = SCV.cav_in(self, st, foes, entry)   # SCV1 fix 21.12. b: phase city, or a too weak foot takes the riders along
        gq = GQ.mounted(self, st, foes, cav, [g for g in general if self.phase == "city"], entry, add) if (   # GQ1b: riders
            ATT_GATE_QUEUE and cin) else None   # and the general only through a free gate, riders one at a time
        cq = SCV.ready(self, st, foes, cav, gq, entry, used, add)   # SCV1: admitted riders gather, then ride together
        if ATT_SPREAD and cin and getattr(self, "spread", None) is not None:
            self.spread.cav_step(self, st, foes, [u for u in cav if cq is None or u["id"] in cq], used, add, entry)  # SN
        if SCV.SCV1_ON and cin:   # SCV1: no run to the square, the rider waits
            SCV.after(self, st, foes, cav, cq, entry, used, add)
        for i, u in enumerate(cav):
            if u["id"] in used:
                continue
            if cin and (cq is None or u["id"] in cq):
                way = self.way_in(entry)
                add({"name": "Cavalry %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(c.plaza),
                     "shape": "free", "positions": [{"unit": u["id"], "x": c.plaza[0], "z": c.plaza[1]}],
                     "waypoints": [list(p) for p in way[:-1]], "run": True, "engage_within_m": 40},
                    "follows the foot through %s to the square" % entry["name"])
            else:
                p = STS.rider(self, st, u, cav, stage, fwd, lat, gate, foes, used)   # STS1: one slot per rider
                add({"name": "Cavalry %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                     "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "face": list(gate["pos"]),
                     "engage_within_m": SCV.guard_m(self, st, u, p, foes)}, "guards the flank of the staging line against sallies")
        # general: behind the staging line, later behind the foot
        for u in general:
            if u["id"] in used:
                continue
            if self.phase == "city" and entry is not None and (gq is None or u["id"] in gq):
                p = (entry.get("outside") or entry["pos"]) if gq is None else GQ.hold_point(entry, stage, c.is_inside)
                why = "follows to the gate %s" % entry["name"]
            else:
                p = STS.general(self, st, u, stage, fwd, lat, gate, foes)
                why = "General behind the staging line"
            add({"name": "General %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                 "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "face": list(gate["pos"]),
                 "engage_within_m": 40}, why)
        __import__("twai_misswide").widen(self, st, groups)   # MWD1 (owner 21.12.): missiles wide with a few ranks
        __import__("twai_missloose").step(self, st)   # LSF1 (owner 21.12.): missiles outside in loose formation
        return groups

    def square_ways(self, gate):
        """Z13z9 (ATT_TWO_WAYS): one or two point lists through the street layout from inside the gate to the square: the
        shortest way, and the shortest second one that leaves out one edge of it (at most ATT_TWO_WAYS_MAX_K as long).
        Cached per gate."""
        cache = self.__dict__.setdefault("_ways", {})
        if gate["name"] in cache:
            return cache[gate["name"]]
        c = self.tac.city
        out = []
        try:
            a = c.node_at(*self.inner_target(gate), near_m=120.0)
            b = c.node_at(*c.plaza, near_m=120.0)
            p1 = c.street_path(a, b) if getattr(c, "nodes", None) else None
        except Exception:  # noqa
            p1 = None
        if p1:
            out.append([tuple(e["pt"]) for e in p1] + [tuple(c.nodes[b]["c"])])
            L1 = sum(e["len"] for e in p1)
            alt = []
            for e1 in p1:                 # leave out one edge of the first way at a time, take the shortest other way
                p2 = c.street_path(a, b, avoid={e1["id"]})
                if p2:
                    alt.append((sum(e["len"] for e in p2), p2))
            if alt:
                L2, p2 = min(alt, key=lambda x: x[0])
                pts2 = [tuple(e["pt"]) for e in p2] + [tuple(c.nodes[b]["c"])]
                if L2 <= ATT_TWO_WAYS_MAX_K * L1 and pts2 != out[0]:
                    out.append(pts2)
            self.tac.log("Siege attack: %d way(s) to the square from %s along the streets (%s)" % (
                len(out), gate["name"], "; ".join("%d points" % len(w) for w in out)))
        cache[gate["name"]] = out
        return out

    def locked(self, st):
        """Z13z8 (ATT_LOCK_ON): ids of own units committed to the wall assault: on the wall or held as up, inside the
        city, climbing, following up a tower or down a wall door, until the gate is held and other own foot got in."""
        tac, c, now = self.tac, self.tac.city, st["tick"]
        out = set()
        for u in tac.own(st):
            uid = u["id"]
            if (uid in self.follow or uid in self.pincer or uid in self.last_up or self.climbing(u)
                    or (c.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True)):
                out.add(uid)
        if self.open_gates:
            inside = [u for u in tac.own(st) if u["id"] not in out and c.is_inside(u["x"], u["z"]) is True]
            if inside:
                return set()      # the gate is held and the army gets in: free again
        return out

    def city_clear(self, st, foes, units, entry, add):
        """Z13z8 (ATT_CITY_CLEAR): with a gate open every enemy inside on the ground (not routing) gets up to
        ATT_CITY_PER_FOE own foot units, the nearest free ones; enemies on the way from the gate to the square first
        (ATT_CITY_WAY_M), then the others by distance to the gate. Units without an enemy go on to the square. Returns the
        ids that got an attack."""
        tac, c = self.tac, self.tac.city
        inside = [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
                  and c.is_inside(e["x"], e["z"]) is True and tac.elevated(e) is not True]
        self._gqn_sq = {}
        if not inside:
            self.city_tg = {}
            return set()
        way = [tuple(entry.get("outside") or entry["pos"])] + [tuple(p) for p in self.tac.gate_route(entry)]
        if len(way) < 2:
            way = [tuple(entry["pos"]), tuple(c.plaza)]

        def way_d(e):
            return min(seg_dist(pos(e), way[k], way[k + 1]) for k in range(len(way) - 1))
        order = sorted(inside, key=lambda e: (0 if way_d(e) <= ATT_CITY_WAY_M else 1, dist(pos(e), entry["pos"])))
        by = {e["id"]: e for e in inside}
        free = {u["id"]: u for u in units if not (ATT_STAY_UP and tac.elevated(u) is True)}
        old = getattr(self, "city_tg", {}) or {}
        tg, count = {}, {}
        if GQ.GQP_ON:     # GQ1c fix 21.12. (owner): by power per way (hold / beat the first enemy), else all onto one
            busy, ob = {}, {u["id"]: u for u in tac.own(st)}
            for uid, eid in (getattr(self, "clear", None) or {}).items():   # clear_step's fighters count on their enemy
                if uid not in free and uid in ob and eid in by:
                    busy[eid] = busy.get(eid, 0.0) + GQ._pw(tac, ob[uid])
            gw = GQ.ways(self, st, list(free.values()), foes, entry)     # per way on the street net (None: no net)
            wok, wm = GQ.way_fn(gw)
            far = {e["id"]: min([wm(u, e) for u in free.values() if wok(u, e)] or [1e9]) for e in inside}
            if gw is not None:
                order = sorted(inside, key=lambda e: (0 if way_d(e) <= ATT_CITY_WAY_M else 1, far[e["id"]], e["id"]))
            tg = GQ.teams(tac, list(free.values()), order, busy=busy, old=old, ok=wok, way=wm,
                          mem=self.__dict__.setdefault("_gqp_city", {}), why="in the city")
            self._gqn_sq = {}
            for uid, u in sorted(free.items()):       # not needed on a way: a free way to the square, else to the nearest team
                if uid in tg or gw is None:
                    continue
                sq = GQ.square_way(self, st, u, foes, entry)
                near = [e for e in order if e["id"] in tg.values() and wok(u, e)]
                if sq is False and near:
                    tg[uid] = min(near, key=lambda e: (wm(u, e), e["id"]))["id"]
                elif sq:
                    self._gqn_sq[uid] = sq
            for uid, eid in sorted(tg.items()):
                if old.get(uid) != eid:
                    tac.log("Siege attack: %s attacks %s in the city (%s) before the square (owner rule: every enemy in "
                            "the city first, enough power per way)" % (
                                uid, eid, "on the way to the square" if way_d(by[eid]) <= ATT_CITY_WAY_M else "off the way"))
        for uid, eid in ([] if GQ.GQP_ON else old.items()):   # keep a target while it lives (no flicker)
            if uid in free and eid in by and count.get(eid, 0) < ATT_CITY_PER_FOE:
                tg[uid] = eid
                count[eid] = count.get(eid, 0) + 1
        for e in ([] if GQ.GQP_ON else order):
            while count.get(e["id"], 0) < ATT_CITY_PER_FOE:
                cands = [u for k, u in free.items() if k not in tg]
                if not cands:
                    break
                u = min(cands, key=lambda w: dist(pos(w), pos(e)))
                tg[u["id"]] = e["id"]
                count[e["id"]] = count.get(e["id"], 0) + 1
                tac.log("Siege attack: %s attacks %s in the city (%s) before the square (owner rule: every enemy in the city "
                        "first)" % (u["id"], e["id"], "on the way to the square" if way_d(e) <= ATT_CITY_WAY_M else "off the way"))
        self.city_tg = tg
        nth = {}
        units_by = {u["id"]: u for u in units}
        for uid, eid in sorted(tg.items()):
            nth[eid] = nth.get(eid, 0) + 1
            if ATT_BYPASS and not ATT_SPREAD and nth[eid] >= 2 and uid in units_by:   # RT: with SN the ways round are its job
                g = self.bypass_group(st, units_by[uid], by[eid], entry)
                if g is not None:
                    add(g[0], g[1])
                    continue
            if GQ.GQP_ON:
                GQ.attack(self, st, units_by[uid], by[eid], gw, foes, add, "City %s" % uid,
                          "attacks %s in the city before the square" % eid)
                continue
            add({"name": "City %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
                 "on_target_lost": "halt"}, "attacks %s in the city before the square" % eid)
        return set(tg)

    def bypass_running(self, uid, now):
        """Z13z11: True while uid walks its way round (a street way, not done, within ATT_BYPASS_S)."""
        r = (self.__dict__.get("bypass") or {}).get(uid)
        return bool(r) and bool(r.get("pts")) and not r.get("done") and now - r["t"] < ATT_BYPASS_S

    def bypass_group(self, st, u, e, entry=None):
        """Z13z10 (owner G13w8: "only one way; take several ways down below to the square, and when other defenders
        block one way, go round them on another"): the second attacker of an enemy in the city walks there along another
        street way (the shortest street path that leaves out one edge of the direct one and arrives over another last
        edge, at most ATT_BYPASS_MAX_K as long), so that it hits from another side; within ATT_BYPASS_NEAR_M of the enemy,
        after ATT_BYPASS_S or without such a way it attacks directly. Returns (group, why) or None."""
        tac, c, now = self.tac, self.tac.city, st["tick"]
        bp = self.__dict__.setdefault("bypass", {})
        r = bp.get(u["id"])
        if r is not None and (r["eid"] != e["id"] or now - r["t"] >= ATT_BYPASS_S):
            if r["eid"] == e["id"]:
                r["done"] = True
            else:
                r = bp[u["id"]] = None
        if r is not None and r.get("done"):
            return None
        if r is not None and r.get("retry") is not None:
            if now < r["retry"]:
                return None
            r = bp[u["id"]] = None
        if dist(pos(u), pos(e)) <= ATT_BYPASS_NEAR_M or not getattr(c, "nodes", None):
            return None
        if r is None:
            pre = []
            try:
                a = c.node_at(*pos(u), near_m=80.0)
                if a is None and ATT_BYPASS_OUT and entry is not None:
                    # Z13z11: still outside: the way round starts at the street node inside the open gate
                    a = c.node_at(*self.inner_target(entry), near_m=120.0)
                    pre = [tuple(p) for p in self.way_in(entry)[:2]]
                b = c.node_at(*pos(e), near_m=80.0)
                p1 = c.street_path(a, b) if (a is not None and b is not None and a != b) else None
            except Exception:  # noqa
                a, p1 = None, None
            if p1 is None and ATT_BYPASS_OUT and a is None:
                bp[u["id"]] = {"eid": e["id"], "t": now, "pts": None, "retry": now + ATT_BYPASS_RETRY_S}
                return None
            pts = None
            if p1:
                L1 = sum(x["len"] for x in p1)
                alt = []
                for e1 in p1:
                    p2 = c.street_path(a, b, avoid={e1["id"]})
                    if p2 and p2[-1]["id"] != p1[-1]["id"]:
                        alt.append((sum(x["len"] for x in p2), p2))
                if alt:
                    L2, p2 = min(alt, key=lambda x: x[0])
                    if L2 <= ATT_BYPASS_MAX_K * L1 and L2 - L1 <= ATT_BYPASS_MAX_M:
                        pts = pre + [tuple(x["pt"]) for x in p2]
                        tac.log("Siege attack: %s goes round by another street to attack %s from the other side (%.0f m "
                                "instead of %.0f m, owner: round the blockers)" % (u["id"], e["id"], L2, L1))
            r = bp[u["id"]] = {"eid": e["id"], "t": now, "pts": pts, "done": pts is None}
            if pts is None:
                return None
        # only the street points not reached yet (a resend with a passed point would walk it back)
        k = r.get("k", 0)
        while k < len(r["pts"]) and dist(pos(u), r["pts"][k]) < 20.0:
            k += 1
        r["k"] = k
        wps = [list(p) for p in r["pts"][k:] if dist(p, pos(e)) > ATT_BYPASS_NEAR_M * 0.5]
        g = {"name": "Round %s" % u["id"], "units": [u["id"]], "task": "move", "to": [e["x"], e["z"]], "shape": "free",
             "positions": [{"unit": u["id"], "x": e["x"], "z": e["z"]}], "waypoints": wps, "run": True,
             "engage_within_m": 30}
        return g, "goes round by another street to attack %s from the other side" % e["id"]

    def update_holder(self, st, entry, up, add):
        """Z13z3: the own unit inside nearest to the taken gate holds it from inside (move to the point 15 m behind it, it
        fights within 35 m) until ATT_GATE_HOLDER_S after the phase city; not for a broken gate."""
        tac, now = self.tac, st["tick"]
        if entry is None or self.gate_broken(st, entry) or (self.phase == "city" and now - self.phase_t >= ATT_GATE_HOLDER_S):
            if self.holder is not None and entry is not None and self.phase == "city":
                tac.log("Siege attack: %s no longer holds %s (the army is in)" % self.holder)
            self.holder = None
            return
        own = {u["id"]: u for u in up}
        if self.holder is not None and (self.holder[1] != entry["name"] or self.holder[0] not in own):
            self.holder = None
        if ATT_HOLD_FREE:
            foes = [e for e in st["units"] if e["side"] == "E" and e["men"] > 0 and not e.get("routing")
                    and e.get("kind") != "ship" and e.get("visible") is not False]
            if not any(dist(pos(e), entry["pos"]) <= ATT_HOLD_THREAT_M for e in foes):
                if self.holder is not None or getattr(self, "hold_free_said", None) != entry["name"]:
                    tac.log("Siege attack: %s is taken and no enemy is within %d m: nobody guards it, %s turns to the "
                            "fight (owner rule)" % (entry["name"], ATT_HOLD_THREAT_M,
                                                   self.holder[0] if self.holder else "every unit"))
                    self.hold_free_said = entry["name"]
                self.holder = None
                return
            self.hold_free_said = None
        if self.holder is None:
            cands = [u for u in own.values() if tac.city.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True]
            if not cands:
                return
            u = min(cands, key=lambda w: dist(pos(w), entry["pos"]))
            self.holder = (u["id"], entry["name"])
            tac.log("Siege attack: %s holds %s from inside until the army is in" % self.holder)
        uid = self.holder[0]
        tg = self.inner_target(entry)
        add({"name": "Hold %s" % entry["name"], "units": [uid], "task": "move", "to": list(tg), "shape": "free",
             "positions": [{"unit": uid, "x": tg[0], "z": tg[1]}], "run": True, "engage_within_m": 35},
            "holds %s from inside so that the army gets in" % entry["name"])

    def clear_step(self, st, foes, units, used, add, way_to=None, gate=None):
        """Z13z3: own foot inside the city or on the wall attacks the enemies inside or on the wall near it (foot within
        ATT_CLEAR_M, missiles within ATT_CLEAR_MISSILE_M), at most ATT_CLEAR_PER_FOE per enemy while others are free; the
        target is kept until it routs, dies or is farther than ATT_CLEAR_DROP_M. Only units without such an enemy go on."""
        tac, c = self.tac, self.tac.city
        from twai_tactics import is_missile

        def reach(e):
            try:
                ms = is_missile(tac.foe_role(e))
            except Exception:  # noqa
                ms = False
            return ATT_CLEAR_MISSILE_M if ms else ATT_CLEAR_M
        bad = [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
               and (c.is_inside(e["x"], e["z"]) is True or tac.elevated(e) is True)]
        by = {e["id"]: e for e in bad}

        def on_way(u, e):
            """Z13z8 (ATT_GATE_FIRST): only enemies on the way from u to the gate, or at the gate, while it is not open."""
            if way_to is None:
                return True
            if gate is not None and dist(pos(e), gate["pos"]) <= ATT_GATE_FREE_M + 10.0:
                return True
            return seg_dist(pos(e), pos(u), way_to) <= ATT_GATE_WAY_M
        mine = {u["id"]: u for u in units if c.is_inside(u["x"], u["z"]) is True or tac.elevated(u) is True}
        ids_in = {u["id"] for u in units}
        for uid in list(self.clear):
            if uid not in ids_in and by.get(self.clear[uid]) is not None:
                continue           # Z13z10: clear_step runs twice (gate team, others): keep the other call's targets
            u, e = mine.get(uid), by.get(self.clear[uid])
            if u is None or e is None or dist(pos(u), pos(e)) > ATT_CLEAR_DROP_M:
                self.clear.pop(uid)
        count, pend, was = {}, [], {}
        gw = GQ.ways(self, st, [u for uid, u in mine.items() if uid not in used], foes) if GQ.GQP_ON else None
        wok, wm = GQ.way_fn(gw)
        if GQ.GQP_ON:      # GQ1c fix 21.12.: teams that fell below the hold bar on several enemies are teamed anew
            pw, ob = {}, {u["id"]: u for u in tac.own(st)}
            for uid, eid in self.clear.items():
                if uid in ob and eid in by:
                    pw[eid] = pw.get(eid, 0.0) + GQ._pw(tac, ob[uid])
            if len(pw) > 1 and any(p < GQ.GQP_HOLD * GQ._pw(tac, by[eid]) for eid, p in pw.items()):
                was = {uid: eid for uid, eid in self.clear.items() if uid in mine and uid not in used}
                for uid in was:
                    self.clear.pop(uid)
        for eid in self.clear.values():
            count[eid] = count.get(eid, 0) + 1
        for uid, u in sorted(mine.items()):
            if uid in used:
                continue
            if ATT_BYPASS_OUT and self.bypass_running(uid, st["tick"]):
                self.clear.pop(uid, None)
                continue      # Z13z11: it walks round by another street (city_clear sends that order)
            eid = self.clear.get(uid)
            up_now = tac.elevated(u) is True
            if ATT_STAY_UP and up_now and eid is not None and tac.elevated(by[eid]) is not True:
                self.clear.pop(uid)            # Z13z7: from the wall only enemies on the wall (else down by a door first)
                count[eid] = max(0, count.get(eid, 1) - 1)
                eid = None
            if eid is not None and not on_way(u, by[eid]):
                self.clear.pop(uid)            # Z13z8: the gate first, the rest later
                count[eid] = max(0, count.get(eid, 1) - 1)
                eid = None
            if eid is None:
                near = [e for e in bad if (dist(pos(u), pos(e)) <= reach(e) or was.get(uid) == e["id"]) and on_way(u, e)
                        and not (ATT_STAY_UP and up_now and tac.elevated(e) is not True)]
                if not near:
                    continue
                if GQ.GQP_ON:      # GQ1c fix 21.12.: the units without target are teamed by power below
                    pend.append(u)
                    continue
                free = [e for e in near if count.get(e["id"], 0) < ATT_CLEAR_PER_FOE]
                e = min(free or near, key=lambda f: dist(pos(u), pos(f)))
                eid = e["id"]
                self.clear[uid] = eid
                count[eid] = count.get(eid, 0) + 1
                tac.log("Siege attack: %s clears the way first: attacks %s (%.0f m away, %s) before it goes on%s" % (
                    uid, eid, dist(pos(u), pos(e)), "on the wall" if tac.elevated(e) is True else "inside",
                    " to take %s" % gate["name"] if gate is not None else ""))
            if GQ.GQP_ON:
                GQ.attack(self, st, u, by[eid], gw, foes, add, "Clear %s" % uid,
                          "clears %s before it goes on to the gate or the square" % eid)
                continue
            add({"name": "Clear %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
                 "on_target_lost": "halt"}, "clears %s before it goes on to the gate or the square" % eid)
        if pend:   # GQ1c fix 21.12. (owner): enough power per enemy (hold / beat bars, GQ.teams), else all onto one
            ob, busy = {u["id"]: u for u in tac.own(st)}, {}
            for uid, eid in self.clear.items():
                if uid in ob and eid in by:
                    busy[eid] = busy.get(eid, 0.0) + GQ._pw(tac, ob[uid])

            def may(u, e):
                return ((dist(pos(u), pos(e)) <= reach(e) or was.get(u["id"]) == e["id"]) and on_way(u, e) and wok(u, e)
                        and not (ATT_STAY_UP and tac.elevated(u) is True and tac.elevated(e) is not True))
            order = sorted(bad, key=lambda e: (min(wm(u, e) for u in pend), e["id"]))
            tg = GQ.teams(tac, pend, order, busy=busy, ok=may, way=wm, old=was, mem=self.__dict__.setdefault("_gqp_clear", {}),
                          rest="near", why="near them")
            for u in pend:
                eid = tg.get(u["id"])
                if eid is None:
                    continue
                e = by[eid]
                self.clear[u["id"]] = eid
                if was.get(u["id"]) != eid:
                    tac.log("Siege attack: %s clears the way first: attacks %s (%.0f m away, %s) before it goes on%s" % (
                        u["id"], eid, dist(pos(u), pos(e)), "on the wall" if tac.elevated(e) is True else "inside",
                        " to take %s" % gate["name"] if gate is not None else ""))
                GQ.attack(self, st, u, e, gw, foes, add, "Clear %s" % u["id"],
                          "clears %s before it goes on to the gate or the square" % eid)

    def gate_team(self, st, units, foes, gate):
        """Z13z10 (ATT_GATE_ONE): ids of the units that go for the gate while no gate is open: one taker (the unit on the
        wall or inside nearest to the gate's inner side, kept while it lives) and, while an enemy (not routing) is within
        ATT_GATE_HELP_M of the taker, up to ATT_GATE_HELP_N helpers (the nearest others)."""
        tac = self.tac
        own = {u["id"]: u for u in units if not u.get("routing")}
        if not own:
            return set()
        tg = self.inner_target(gate)
        t = getattr(self, "gate_taker", None)
        if t not in own:
            t = min(own.values(), key=lambda u: dist(pos(u), tg))["id"]
            if t != getattr(self, "gate_taker", None):
                tac.log("Siege attack: %s alone takes %s, the others wait or fight near them (owner rule: one is enough as "
                        "long as it is not attacked)" % (t, gate["name"]))
            self.gate_taker = t
        tu = own[t]
        threat = [e for e in foes if not e.get("routing") and e.get("kind") != "ship"
                  and dist(pos(e), pos(tu)) <= ATT_GATE_HELP_M]
        help_old = getattr(self, "gate_help", set()) or set()
        hp = set()
        if threat:
            cands = sorted((u for k, u in own.items() if k != t), key=lambda u: dist(pos(u), pos(tu)))
            hp = {u["id"] for u in cands[:ATT_GATE_HELP_N]}
            new = hp - help_old
            if new:
                tac.log("Siege attack: %s is attacked at %s by %s: %s come to help" % (
                    t, gate["name"], threat[0]["id"], ", ".join(sorted(new))))
        self.gate_help = hp
        return {t} | hp

    def pincer_step(self, st, foes, units, add, gate_door=None, team=None):
        """Z13z5: pincer over several wall doors. In the phases breach and city, while enemies stand inside or on the wall,
        own units on the wall (elevated) without an enemy on the wall within ATT_PINCER_FOE_M walk along the walkway to the
        top of a wall door ATT_PINCER_MIN_M..ATT_PINCER_MAX_M from the breach, on alternating sides, one unit per door, then
        down to its ground end; there they are done and clear_step leads them against the nearest enemy (from that side).
        ATT_PINCER_KEEP units nearest to the enemy stay at the breach. Each stage ends after ATT_PINCER_STAGE_S.
        Z13z7 (owner G13w6: they did not walk along the wall, and climbed back down the tower): the walk along the
        walkway is occupy_zone on line 28 at the door top (a point move under the walkway led them down to the ground);
        the walk ends after ATT_PINCER_TOP_S at the latest, then down at the door nearest to the unit; with ATT_STAY_UP
        every other unit on the wall without a wall enemy near goes down at its nearest wall door the same way (kind
        "down"), never back over the tower."""
        tac, c, now = self.tac, self.tac.city, st["tick"]
        doors = wall_doors(c)
        if not doors:
            return
        bad = [e for e in foes if not e.get("routing") and e.get("kind") != "ship"
               and (c.is_inside(e["x"], e["z"]) is True or tac.elevated(e) is True)]
        own = {u["id"]: u for u in units}
        for uid in list(self.pincer):
            if uid not in own:
                self.pincer.pop(uid)
                self.pincer_done.add(uid)
        if not bad:
            for uid in [k for k, p in self.pincer.items() if p.get("kind") != "down"]:
                self.pincer.pop(uid)
                self.pincer_done.add(uid)
        wall_bad = [e for e in bad if tac.elevated(e) is True]
        pts = [tuple(d["to"]) for d in self.docked.values()]
        high = [u for u in units if tac.elevated(u) is True]
        if not pts and high:
            pts = [walk_point(c, *pos(high[0])) or pos(high[0])]
        if gate_door is not None:
            # Z13z8 (ATT_GATE_FIRST): no pincer while no gate is open; every unit on the wall goes down at the wall door
            # nearest to the main gate's inner side and takes the gate first
            for uid in [k for k, p in self.pincer.items() if p.get("kind") == "pincer"]:
                self.pincer.pop(uid)
        if bad and pts and ATT_PINCER_ON and gate_door is None:
            cen = (sum(pos(u)[0] for u in high) / len(high), sum(pos(u)[1] for u in high) / len(high)) if high else pts[0]
            bp = min(pts, key=lambda p: dist(p, cen))
            n = wall_normal_out(c, bp)
            tan = (-n[1], n[0]) if n is not None else (1.0, 0.0)

            def side(d):
                return 1 if (d["top"][0] - bp[0]) * tan[0] + (d["top"][1] - bp[1]) * tan[1] >= 0 else -1
            near = [e for e in bad if dist(pos(e), bp) <= ATT_PINCER_MAX_M] or bad
            fc = (sum(e["x"] for e in near) / len(near), sum(e["z"] for e in near) / len(near))
            # doors that bring the unit down on a flank of the defenders: away from the breach, near the enemy
            cands = [d for d in doors if ATT_PINCER_MIN_M <= dist(d["top"], bp) <= ATT_PINCER_MAX_M
                     and dist(d["ground"], fc) <= ATT_PINCER_FOE_REACH_M]
            busy = {p["door"] for p in self.pincer.values() if p.get("kind") != "down"}
            # keep the units nearest to the enemy at the breach
            keep = set(u["id"] for u in sorted(high, key=lambda u: min(dist(pos(u), pos(e)) for e in bad))[:ATT_PINCER_KEEP])
            nside = {1: 0, -1: 0}
            for p in self.pincer.values():
                if p.get("kind") != "down":
                    nside[p["side"]] += 1
            for u in sorted(high, key=lambda u: u["id"]):
                uid = u["id"]
                if uid in self.pincer or uid in self.pincer_done or uid in keep or uid in self.clear:
                    continue
                if any(dist(pos(u), pos(e)) <= ATT_PINCER_FOE_M for e in wall_bad):
                    continue
                free = [d for d in cands if d["k"] not in busy]
                if not free:
                    break
                want = 1 if nside[1] <= nside[-1] else -1
                pick = [d for d in free if side(d) == want] or free
                d = min(pick, key=lambda q: dist(q["ground"], fc))
                sd = side(d)
                busy.add(d["k"])
                nside[sd] += 1
                self.pincer[uid] = {"door": d["k"], "top": tuple(d["top"]), "ground": tuple(d["ground"]), "stage": "top",
                                    "t": now, "side": sd, "kind": "pincer"}
                tac.log("Siege attack: pincer: %s walks along the walkway to the wall door at building %d (%.0f, %.0f), %.0f m "
                        "%s of the breach at (%.0f, %.0f), and comes down there" % (
                            uid, d["k"], d["top"][0], d["top"][1], dist(d["top"], bp), "one side" if sd > 0 else "the other side",
                            bp[0], bp[1]))
        if ATT_STAY_UP:
            # Z13z7: every other unit on the wall without an enemy on the wall near it goes down at its nearest wall door
            for u in sorted(high, key=lambda u: u["id"]):
                uid = u["id"]
                if uid in self.pincer or uid in self.clear:
                    continue
                if any(dist(pos(u), pos(e)) <= ATT_PINCER_FOE_M for e in wall_bad):
                    continue
                if gate_door is not None and (team is None or uid in team):
                    d = min(doors, key=lambda q: dist(q["ground"], gate_door) + 0.25 * dist(q["top"], pos(u)))
                else:
                    d = min(doors, key=lambda q: dist(q["top"], pos(u)))
                self.pincer_done.discard(uid)
                stage = "down" if dist(pos(u), d["top"]) <= ATT_PINCER_TOP_M else "top"
                self.pincer[uid] = {"door": d["k"], "top": tuple(d["top"]), "ground": tuple(d["ground"]), "stage": stage,
                                    "t": now, "side": 0, "kind": "down"}
                tac.log("Siege attack: %s is on the wall: goes down inside at the wall door of building %d (%.0f m along the "
                        "walkway), never back over the tower (owner rule: once up, stay up)%s" % (
                            uid, d["k"], dist(pos(u), d["top"]),
                            "; the door nearest to the gate: the gate first (owner rule)" if gate_door is not None
                            and (team is None or uid in team) else ""))
        if ATT_WALL_DOOR:     # WDR1 (owner 01.12.2026): a blocked wall door: free units walk along the wall to a free one
            WD.step(self, st, foes, own, doors)
        for uid, p in sorted(self.pincer.items()):
            u = own.get(uid)
            if u is None:
                continue
            if p["stage"] == "top":
                if p.get("kind") != "down" and any(dist(pos(u), pos(e)) <= ATT_PINCER_FOE_M for e in wall_bad):
                    self.pincer.pop(uid)
                    self.pincer_done.add(uid)
                    tac.log("Siege attack: pincer: %s meets an enemy on the walkway, fights it first" % uid)
                    continue
                at_top = dist(pos(u), p["top"]) <= ATT_PINCER_TOP_M
                top_s = ATT_PINCER_TOP_S if ATT_STAY_UP else ATT_PINCER_STAGE_S
                if at_top or now - p["t"] >= top_s:
                    if not at_top and ATT_STAY_UP:
                        # Z13z7: not at the far door in time: down at the door nearest to where it stands
                        d = min(doors, key=lambda q: dist(q["top"], pos(u)))
                        p["door"], p["top"], p["ground"] = d["k"], tuple(d["top"]), tuple(d["ground"])
                    p["stage"], p["t"] = "down", now
                    tac.log("Siege attack: %s %s %s the wall door at building %d, goes down to (%.0f, %.0f)" % (
                        "pincer:" if p.get("kind") != "down" else "on the wall:", uid,
                        "at" if at_top else "%.0f m from" % dist(pos(u), p["top"]), p["door"], p["ground"][0], p["ground"][1]))
            elif p["stage"] == "down":
                down = tac.elevated(u) is not True and dist(pos(u), p["ground"]) <= ATT_PINCER_DOWN_M
                if down or now - p["t"] >= ATT_PINCER_STAGE_S:
                    self.pincer.pop(uid)
                    self.pincer_done.add(uid)
                    tac.log("Siege attack: %s %s %s at the wall door of building %d: attacks from there" % (
                        "pincer:" if p.get("kind") != "down" else "down from the wall:", uid,
                        "is down" if down else "did not get down in %d s" % ATT_PINCER_STAGE_S, p["door"]))
                    continue
            if p["stage"] == "top" and ATT_STAY_UP and tac.zone_ok():
                wp = walk_point(c, *p["top"]) if has_walkway(c) else None
                to = tuple(wp) if wp is not None else p["top"]
                add({"name": "Pincer %s" % uid, "units": [uid], "task": "zone", "to": list(to), "run": True},
                    "%s along the walkway (occupy_zone on line 28) to the wall door at building %d (%.0f, %.0f)" % (
                        "pincer:" if p.get("kind") != "down" else "on the wall:", p["door"], to[0], to[1]))
                continue
            to = p["top"] if p["stage"] == "top" else p["ground"]
            add({"name": "Pincer %s" % uid, "units": [uid], "task": "move", "to": list(to), "shape": "free",
                 "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "run": True, "free_form": True,
                 "engage_within_m": 20},
                "pincer: %s the wall door at building %d (%.0f, %.0f)" % (
                    "along the walkway to" if p["stage"] == "top" else "down through", p["door"], to[0], to[1]))

    def inner_target(self, gate):
        """Point inside behind the gate (to take the gate from inside)."""
        try:
            return self.tac.inner_spot(gate, 15.0)
        except Exception:  # noqa
            return tuple(self.tac.city.plaza)

    def way_in(self, g):
        """Points from in front of the gate through the gate to the square."""
        pts = []
        if g.get("outside"):
            pts.append(tuple(g["outside"]))
        pts += self.tac.gate_route(g)
        return pts

    def cover_point(self, sec):
        docks = sec["docks"]
        c = self.tac.city
        if docks:
            mx = sum(f[0] for _p, f in docks) / len(docks)
            mz = sum(f[1] for _p, f in docks) / len(docks)
            base = (mx, mz)
        else:
            base = sec["gate"].get("outside") or sec["gate"]["pos"]
        wp = nearest_wall_point(c, base) or base
        n = wall_normal_out(c, wp) or norm(sec["stage"][0] - wp[0], sec["stage"][1] - wp[1])
        return (wp[0] + n[0] * ATT_MISSILE_COVER_M, wp[1] + n[1] * ATT_MISSILE_COVER_M)

    def update_jobs(self, st, foot, gate):
        """Assault jobs: the units that carry equipment (guess) get a wall piece or the gate. A unit that does not move
        towards its building in ATT_REFUSE_S, or stands at the foot of the wall without getting up for
        ATT_CLIMB_WAIT_S, carries nothing: it waits with the others."""
        tac, now = self.tac, st["tick"]
        by = {u["id"]: u for u in foot}
        for uid, j in list(self.jobs.items()):
            self._update_job(by, uid, j, tac, now, st)
        return self._new_jobs(foot, tac, gate, st, now)

    def _update_job(self, by, uid, j, tac, now, st):
        """SPLIT2: update_jobs part, one existing job per tick: gallery, gate, up on the wall, docked, claim, ram, walk, refused."""
        u = by.get(uid)
        if u is None:
            self.jobs.pop(uid)
            return
        d = dist(pos(u), j["pos"])
        if j.get("gallery"):
            # Z13z4: a gallery is pushed to its wall piece by a move order and stays there as cover
            if self.open_gates:
                self.jobs.pop(uid)
                self.no_equip.add(uid)
                tac.log("Siege attack: %s leaves its gallery, a gate is open" % uid)
            elif j.get("walk") is not None and d <= ATT_GAL_AT_M:
                j.pop("walk")
                j["at_gate"] = now
                tac.log("Siege attack: %s has its gallery at wall piece %d: it stays there as cover" % (uid, j["k"]))
            elif j.get("walk") is not None and (u.get("width") or 99) >= EQUIP_DROP_WIDTH_M:
                self.jobs.pop(uid)
                self.no_equip.add(uid)
                tac.log("Siege attack: %s left its gallery on the way to wall piece %d, waits with the others" % (
                    uid, j["k"]))
            return
        if j["what"] == "gate":
            if self._job_gate(tac, j, st, u, uid, d, now):
                return
        if self.is_up(u, now) or __import__("twai_ladback").inside(self, j, u, now):   # LG2: climbed with the game AI, stands inside
            if not j.get("up"):
                j["up"] = now
                tac.log("Siege attack: %s is on the wall (climbed at %s %d)" % (uid, j["what"], j["k"]))
            if j["what"] == "wall piece":
                self.dock_reached(j, u, now)
                # Z13v: equipment used: from now on it fights on the wall like the others (no new assault order)
                self.jobs.pop(uid)
                self.no_equip.add(uid)
                dk = self.docked.get(j["k"])
                if dk:
                    self.follow[uid] = {"k": j["k"], "to": dk["to"], "since": now}
            return
        if __import__("twai_ladgame").keep(j):   # LG1: with the game AI until it is on the wall
            return
        if j.get("docked"):
            return
        w = u.get("width")
        if j["what"] == "wall piece" and self.kinds.get(uid) in ("tower", "engine") and w and w > EQUIP_DROP_WIDTH_M:
            d35 = dock_dist(tac.city, u["x"], u["z"])
            near = d35 <= ATT_DOCKED_D35_M if d35 is not None else d <= EQUIP_FOOT_M
            if near:
                self.dock_reached(j, u, now)
                return
            self.jobs.pop(uid)
            self.no_equip.add(uid)
            tac.log("Siege attack: %s left its %s %.0f m before the dock line (width %.0f m: burnt or lost), waits "
                    "with the others" % (uid, self.kinds.get(uid), d35 if d35 is not None else d, w))
            return
        if j.get("claim"):
            ci, t0 = j["claim"]
            v = (st.get("vehicles") or {}).get(ci)
            at = v is not None and dist(pos(u), (v["x"], v["z"])) <= ATT_VEH_NEAR_M and (w or 99) < EQUIP_WIDTH_M
            if (at and now - t0 >= ATT_CLAIM_HOLD_S) or now - t0 >= ATT_CLAIM_MAX_S:
                j.pop("claim")
                j["since"], j["start_d"] = now, d
                if ATT_RAM_DIRECT and j["what"] == "gate" and at:
                    j["direct"] = now
                    tac.log("Siege attack: %s holds its ram (vehicle %d): attack_building on the gate %d directly, in "
                            "melee mode (the game AI takes it only if that fails)" % (uid, ci, j["k"]))
                    return
                if ATT_RAM_GAME and j["what"] == "gate" and at:
                    j["game"] = now
                    tac.log("Siege attack: %s holds its ram (vehicle %d): handed to the game AI for the gate %d "
                            "(owner rule: let the game do what TWAI does not manage; attack_building never rammed)" % (
                                uid, ci, j["k"]))
                    return
                tac.log("Siege attack: %s %s vehicle %d, assault on %s %d again" % (
                    uid, "holds" if at else "did not get to", ci, j["what"], j["k"]))
            return
        first = (ATT_CLAIM_FIRST and uid in self.veh_crew.values() and now - j["since"] <= 2
                 and j["start_d"] - d < 5.0 and d > 30.0)
        if first and not ATT_OCCUPY_HELD:
            ci0 = self.vehicle_of(st, u)
            if ci0 is not None and self.holds_vehicle(st, u, ci0):
                first = False      # Z13z7: it holds its engine; occupy only after ATT_CLAIM_S without progress
        if (ATT_CLAIM_ON and self.kinds.get(uid) in ("tower", "ram", "engine") and not j.get("claimed")
                and (first or now - j["since"] >= ATT_CLAIM_S) and j["start_d"] - d < 5.0 and d > 30.0):
            ci = self.vehicle_of(st, u)
            if ci is not None:
                j["claim"], j["claimed"] = (ci, now), True
                if first:
                    # Z13z4 (G13w3, owner: ladders and ram turned round 360 degrees before they set off; G13v and
                    # G13w3: the crews moved only after occupy_vehicle): occupy first, then one assault order
                    tac.log("Siege attack: %s occupies its %s (vehicle %d) by script first, then the assault on %s %d"
                            % (uid, self.kinds.get(uid), ci, j["what"], j["k"]))
                else:
                    tac.log("Siege attack: %s did not push its %s towards %s %d in %d s: occupies vehicle %d by script "
                            "first, then the assault again" % (uid, self.kinds.get(uid), j["what"], j["k"], ATT_CLAIM_S, ci))
                return
        # Z13z3 (G13w2: A1.6 held the ram, attack_building on the gate did not move it for 60 s, it was dropped as "no
        # siege equipment"; a move order later pushed the ram to the gate): the crew of a ram pushes it by a move order
        # to the gate, at the gate attack_building again
        crew = uid in self.veh_crew.values() and (w or 99) < EQUIP_WIDTH_M
        if (ATT_RAM_DIRECT and j["what"] == "gate" and crew and j.get("direct") is None and not j.get("claim")
                and not (j.get("pushed") and j.get("walk"))):   # MPW1: it pushes the ram by a move order
            j["direct"], j["start_d"] = now, d
            tac.log("Siege attack: %s holds its ram: attack_building on the gate %d directly, in melee mode (no march "
                    "order)" % (uid, j["k"]))
        if ATT_RAM_DIRECT and j["what"] == "gate" and j.get("direct") is not None:
            self._job_ram_direct(st, j, d, now, tac, uid, crew, w)
            return
        if ATT_RAM_GAME and not ATT_RAM_DIRECT and j["what"] == "gate" and crew and not j.get("claim"):
            j["game"] = now
            tac.log("Siege attack: %s holds its ram: handed to the game AI for the gate %d (owner rule: let the game do "
                    "what TWAI does not manage; attack_building never rammed)" % (uid, j["k"]))
            return
        if j.get("walk") is not None:
            if d <= ATT_RAM_AT_GATE_M and MPW.pushed_home(j, d, now):   # MPW1: a push goes on until the ram stands
                j.pop("walk")
                j["since"], j["start_d"], j["at_gate"] = now, d, now
                tac.log("Siege attack: %s stands at %s %d with its %s: attack_building again (ram it)" % (
                    uid, j["what"], j["k"], self.kinds.get(uid) or "equipment"))
            elif MPW.push_failed(self, j, d, now, uid, ATT_RAM_DIRECT_GAIN_M):   # MPW1
                pass
            elif not crew and now - j["walk"] >= ATT_RAM_WALK_S:
                self.jobs.pop(uid)
                self.no_equip.add(uid)
                tac.log("Siege attack: %s lost its %s on the way to %s %d (width %s m), waits with the others" % (
                    uid, self.kinds.get(uid) or "equipment", j["what"], j["k"], "%.0f" % w if w else "?"))
            return
        if (j["what"] == "gate" and crew and not j.get("at_gate") and now - j["since"] >= ATT_RAM_WALK_S
                and j["start_d"] - d < 5.0 and d > ATT_RAM_AT_GATE_M):
            j["walk"] = now
            tac.log("Siege attack: %s does not move its %s with attack_building in %d s: pushes it to %s %d by a move "
                    "order first" % (uid, self.kinds.get(uid) or "ram", ATT_RAM_WALK_S, j["what"], j["k"]))
            return
        if j.get("at_gate") and crew:
            return      # at the gate with the ram: it stays on the gate until the gate breaks or it loses the ram
        wait = ATT_REFUSE_SURE_S if self.kinds.get(uid) in ("tower", "ram") else ATT_REFUSE_S
        if now - j["since"] >= wait and j["start_d"] - d < 10.0 and d > 30.0:
            if __import__("twai_ladgame").refuse(self, j, uid, now, "did not move in %d s" % wait):   # LG1
                return
            self.jobs.pop(uid)
            self.no_equip.add(uid)
            if self.kinds.get(uid) == "unknown":
                self.kinds.pop(uid)
            tac.log("Siege attack: %s did not move towards %s %d in %d s: no siege equipment, waits with the others" % (
                uid, j["what"], j["k"], wait))
            return
        if j["what"] == "wall piece":
            if d <= EQUIP_FOOT_M:
                j.setdefault("foot", now)
                if now - j["foot"] >= ATT_CLIMB_WAIT_S:
                    if __import__("twai_ladgame").refuse(self, j, uid, now, "stood %d s at the wall" % ATT_CLIMB_WAIT_S):
                        return   # LG1
                    self.jobs.pop(uid)
                    self.no_equip.add(uid)
                    if self.kinds.get(uid) == "unknown":
                        self.kinds.pop(uid)
                    tac.log("Siege attack: %s stood %d s at the wall piece %d without getting up: no ladders, waits "
                            "with the others" % (uid, ATT_CLIMB_WAIT_S, j["k"]))

    def _job_gate(self, tac, j, st, u, uid, d, now):
        """SPLIT2: update_jobs part, a job on a gate: gate open, ram keep (RM1), hands on the ram, game control. True = done with this job for this tick."""
        if RAMGATE_ON and (j.get("hands") is not None or j.get("game")):
            d = RK.follow_gate(self, st, j, u, d)   # RM1 fix 21.12.: the game AI's gate becomes the ram's gate
        g = next((g for g in tac.city.gates if g.get("k") == j["k"]), None)
        if g is not None and self.gate_open(st, g) and not (RAMKEEP_ON and RK.keep(self, st, u, j, g)):
            self.hands_off(uid, False)
            self.jobs.pop(uid)
            tac.log("Siege attack: %s is done at %s (open), goes in with the others%s" % (
                uid, g["name"], " (TWAI takes it back from the game AI)" if j.get("game") else ""))
            return True
        if RAMKEEP_ON and RK.tend(self, st, u, j, g, d):
            return True      # RM1: the ram crew is kept on its ram (melee, take-back, no second hand-over)
        if j.get("hands") is not None:
            # Z13z7: never commanded, the game AI pushes the ram; TWAI steps in only if it does not move
            b = (st.get("buildings") or {}).get(j["k"]) or {}
            if now - j.get("glog", -999) >= ATT_RAM_LOG_S:
                j["glog"] = now
                tac.log("Siege attack: ram crew %s with the game AI (never commanded) at (%.0f, %.0f), %.0f m from %s, "
                        "gate health %s" % (uid, u["x"], u["z"], d, g["name"] if g is not None else j["k"],
                                            "%.2f" % b["health"] if b.get("health") is not None else "?"))
            gained = j["start_d"] - d >= ATT_RAM_HANDS_GAIN_M or d <= ATT_RAM_AT_GATE_M
            if gained:
                j["hands_moved"] = True
            elif not j.get("hands_moved") and now - j["hands"] >= ATT_RAM_HANDS_OFF_S:
                j.pop("hands")
                self.hands_off(uid, False)
                j["since"], j["start_d"] = now, d
                MPW.takeover(self, st, u, j)   # MPW1: occupy at once if it is off its ram
                tac.log("Siege attack: the game AI did not move the ram of %s %.0f m towards %s in %d s: TWAI takes "
                        "it (attack_building on the gate in melee mode)" % (
                            uid, ATT_RAM_HANDS_GAIN_M, g["name"] if g is not None else j["k"], ATT_RAM_HANDS_OFF_S))
            return True
        if j.get("game"):
            # Z13z5: with the game AI; only its place and the gate are logged
            if now - j.get("glog", -999) >= ATT_RAM_LOG_S:
                j["glog"] = now
                b = (st.get("buildings") or {}).get(j["k"]) or {}
                tac.log("Siege attack: ram crew %s with the game AI at (%.0f, %.0f), %.0f m from %s, gate health %s" % (
                    uid, u["x"], u["z"], d, g["name"] if g is not None else j["k"],
                    "%.2f" % b["health"] if b.get("health") is not None else "?"))
            return True
        return False

    def _job_ram_direct(self, st, j, d, now, tac, uid, crew, w):
        """SPLIT2: update_jobs part, a ram crew under direct orders: at the gate, broken gate, refused order, walk back. True = done with this job for this tick."""
        b = (st.get("buildings") or {}).get(j["k"]) or {}
        h = b.get("health")
        if d <= ATT_RAM_AT_GATE_M:
            if j.get("gate_t") is None:
                j["gate_t"], j["gate_h"] = now, h
                tac.log("Siege attack: %s is at the gate %d with its ram (gate health %s)" % (
                    uid, j["k"], "%.2f" % h if h is not None else "?"))
            elif h is not None and j.get("gate_h") is not None and j["gate_h"] - h >= ATT_RAM_GATE_DROP:
                j["gate_t"], j["gate_h"] = now, h      # it rams: the clock starts again
            elif now - j["gate_t"] >= ATT_RAM_GATE_S:
                j["game"] = now
                tac.log("Siege attack: %s stood %d s at the gate %d with its ram, gate health %s -> %s: handed to the "
                        "game AI" % (uid, ATT_RAM_GATE_S, j["k"], j.get("gate_h"), h))
        elif MPW.push(self, j, d, now, uid, crew):   # MPW1: attack_building does not move it, a move order does
            return
        elif now - j["direct"] >= ATT_RAM_DIRECT_S and j["start_d"] - d < ATT_RAM_DIRECT_GAIN_M:
            j["game"] = now
            tac.log("Siege attack: %s did not move its ram %.0f m towards the gate %d in %d s with attack_building: "
                    "handed to the game AI" % (uid, ATT_RAM_DIRECT_GAIN_M, j["k"], ATT_RAM_DIRECT_S))
        elif not crew and now - j["direct"] >= ATT_RAM_WALK_S:
            self.jobs.pop(uid)
            self.no_equip.add(uid)
            tac.log("Siege attack: %s lost its ram on the way to the gate %d (width %s m), waits with the others" % (
                uid, j["k"], "%.0f" % w if w else "?"))
        return

    def _new_jobs(self, foot, tac, gate, st, now):
        """SPLIT2: update_jobs part, hand out new assault jobs (free docks and the gate) to units that carry equipment."""
        if RAMGATE_ON and RK.RM_OWN_ON and self.phase in ("assault", "breach", "city"):
            RK.own_gate(self, st, foot, gate)   # RM1 fix 21.12.: a second ram the game AI drives gets its gate as job
        if self.phase not in ("assault", "breach"):
            return
        taken = {j["k"] for j in self.jobs.values()}
        free_docks = [(p, f) for p, f in self.sector["docks"] if p["k"] not in taken]
        gate_taken = any(j["what"] == "gate" and (not RAMGATE_ON or j["k"] == gate["k"])   # RM1 fix 21.12.: a ram
                         for j in self.jobs.values())                                       # that took another gate
        if not self.kinds and not self.jobs and self.phase == "assault":
            # nobody looks narrow: the narrowest foot units try first, the next ones when they turn out empty
            r, _med = width_ratios(foot)
            wave = sorted((u for u in foot if u["id"] not in self.no_equip and u["id"] in r), key=lambda u: r[u["id"]])
            for u in wave[:ATT_PROBE_WAVE]:
                self.kinds[u["id"]] = "unknown"
            if self.kinds:
                tac.log("Siege attack: no unit looks narrow, assault wave by width: %s" % ", ".join(sorted(self.kinds)))
        cands = [u for u in foot if u["id"] not in self.jobs and u["id"] not in self.no_equip and u["id"] in self.kinds]
        # engines first (they are slow), then the narrowest: the first one to the gate (ram), further ones to wall
        # pieces (towers, ladders)
        rr, _m = width_ratios(foot)
        order = {"ram": 0, "tower": 1, "engine": 2, "unknown": 3}
        cands.sort(key=lambda u: (order.get(self.kinds[u["id"]], 4), rr.get(u["id"], 9.0), dist(pos(u), gate["pos"])))
        for u in cands:
            kind = self.kinds[u["id"]]
            if self.phase == "breach" and (kind != "ram" or self.gate_open(st, gate)):
                continue      # Z13z3: in the breach only a ram goes (again) for the main gate while it is not open
            if kind == "ram" and gate_taken:
                continue      # Z13v: one ram per gate, a second one waits
            if kind in ("ram", "engine", "unknown") and not gate_taken:
                self.jobs[u["id"]] = {"what": "gate", "k": gate["k"], "pos": tuple(gate["pos"]), "since": now,
                                      "start_d": dist(pos(u), gate["pos"])}
                gate_taken = True
                if (ATT_RAM_HANDS_OFF and kind == "ram" and u["id"] not in self.hands_tried
                        and not MPW.commanded(tac, u["id"])):   # MPW1: the game AI does not lead a commanded crew
                    self.hands_tried.add(u["id"])
                    self.hands_off(u["id"], True)
                    self.jobs[u["id"]]["hands"] = now
                    tac.log("Siege attack: %s (ram by width) rams %s (building %d) with the game AI: TWAI gives it no order "
                            "(record G13r2: the game AI breaks the gate in 50 s)" % (u["id"], gate["name"], gate["k"]))
                    continue
                tac.log("Siege attack: %s (equipment: %s by width) attacks %s (building %d)" % (
                    u["id"], kind, gate["name"], gate["k"]))
                self.direct_claim(st, u, kind)
                continue
            if not free_docks:
                continue
            # TWX1 (owner test 20261221_195615): towers go to their pieces side by side (may swap two jobs), else the nearest
            p, f = __import__("twai_towerorder").pick(self, st, u, free_docks) or min(free_docks, key=lambda pf: dist(pos(u), pf[1]))
            free_docks.remove((p, f))
            self.jobs[u["id"]] = {"what": "wall piece", "k": p["k"], "pos": tuple(p["pos"]), "since": now,
                                  "start_d": dist(pos(u), p["pos"])}
            tac.log("Siege attack: %s (equipment: %s by width) attacks wall piece %d at (%.0f, %.0f)" % (
                u["id"], kind, p["k"], p["pos"][0], p["pos"][1]))
            self.direct_claim(st, u, kind)

    def direct_claim(self, st, u, kind):
        """Z13z6 (owner 09.11.): a new job of a known crew starts with the occupy order on its vehicle (no assault
        order before it); after ATT_CLAIM_HOLD_S at the vehicle it gets one attack_building (dock or gate)."""
        if not (ATT_DIRECT_DOCK and kind in ("tower", "ram", "engine") and u["id"] in self.veh_crew.values()):
            return
        j = self.jobs.get(u["id"])
        ci = self.vehicle_of(st, u)
        if j is None or ci is None:
            return
        if not ATT_OCCUPY_HELD and self.holds_vehicle(st, u, ci):
            j["claimed"] = True
            self.tac.log("Siege attack: %s holds its %s (vehicle %d) since the deployment: the %s order on %s %d directly, no "
                         "occupy order (owner rule: the game assigns the engines)" % (
                             u["id"], kind, ci, "ram" if j["what"] == "gate" else "dock", j["what"], j["k"]))
            return
        j["claim"], j["claimed"] = (ci, st["tick"]), True
        self.tac.log("Siege attack: %s occupies its %s (vehicle %d) first, then directly the %s order on %s %d (no march "
                     "order: the game finds the way, owner)" % (u["id"], kind, ci, "ram" if j["what"] == "gate" else "dock",
                                                                    j["what"], j["k"]))

    def holds_vehicle(self, st, u, ci):
        """Z13z7: the unit is narrow (carries) and stands at vehicle ci."""
        v = (st.get("vehicles") or {}).get(ci)
        return (v is not None and (u.get("width") or 99) < EQUIP_WIDTH_M
                and dist(pos(u), (v["x"], v["z"])) <= ATT_VEH_NEAR_M)

    def hands_off(self, uid, on):
        """Z13z7: units TWAI must never send an order (the game AI keeps them): tac.hands_off, filtered in the commander."""
        ho = self.tac.hands_off
        if on:
            ho.add(uid)
        else:
            ho.discard(uid)

    def update_vehicles(self, st, rest):
        """Z13x: own siege vehicles from the bridge (v=<i>,<x>,<z>): which unit holds which vehicle, and a new crew for
        a tower or ram whose crew left it outside the dock line (G13r: A1.3 left its tower 22 m before the line).
        The new crew gets the occupy order; once it stands at the vehicle and is narrow (< EQUIP_WIDTH_M) it is a carrier
        with the job of the old crew."""
        veh = st.get("vehicles") or {}
        if not veh:
            return
        tac, c, now = self.tac, self.tac.city, st["tick"]
        own = {u["id"]: u for u in tac.own(st) if u.get("kind") in ("inf", "ranged")}   # XB1b: crossbows push towers
        for i, v in veh.items():
            p = (v["x"], v["z"])
            # only a narrow unit pushes or holds it (G13r: A1.3 stood wide next to the tower it had left for 75 s)
            cid = self.crew_at(own, p, None, veh, i)
            if cid is not None:
                u = own[cid]
                if self.veh_crew.get(i) != cid and cid not in self.veh_crew.values():
                    self.veh_crew[i] = cid    # Z13z: the vehicle's crew (kept while it stays narrow and near)
                k = self.kinds.get(u["id"])
                if i not in self.veh_kind and k in ("tower", "ram", "engine") and (u.get("width") or 99) < EQUIP_WIDTH_M:
                    self.veh_kind[i] = k
                    tac.log("Siege attack: vehicle %d is a %s, crew %s" % (i, k, u["id"]))
                if u["id"] in self.jobs:
                    self.veh_job[i] = dict(self.jobs[u["id"]])
                elif RAMHOLD_ON:
                    RK.adopt_holder(self, st, i, u)   # RM1 fix 21.12.: mounted after its take-over timed out
                self.veh_free.pop(i, None)
            else:
                self.veh_free.setdefault(i, now)
        for uid, r in list(self.reocc.items()):
            u, v = own.get(uid), veh.get(r["i"])
            if u is None or v is None:
                self.reocc.pop(uid)
                continue
            crew = self.crew_at(own, (v["x"], v["z"]), uid, veh, r["i"])
            if crew is not None:
                # Z13z (G13v): the vehicle has its crew again: TWAI's take-over would fight the crew (towers in circles)
                self.reocc.pop(uid)
                tac.log("Siege attack: %s stops taking over vehicle %d: %s holds it" % (uid, r["i"], crew))
                continue
            if dist(pos(u), (v["x"], v["z"])) <= ATT_VEH_CREW_M and (u.get("width") or 99) < EQUIP_WIDTH_M:
                # CN1 21.12.: the designated taker within ATT_VEH_CREW_M (A1.3 stood 23 m from its tower, test 162317)
                self.reocc.pop(uid)
                self.veh_crew[r["i"]] = uid
                kind = self.veh_kind.get(r["i"], "tower")
                self.kinds[uid] = kind
                self.no_equip.discard(uid)
                j = self.veh_job.get(r["i"])
                if j:
                    self.jobs[uid] = {"what": j["what"], "k": j["k"], "pos": j["pos"], "since": now,
                                      "start_d": dist(pos(u), j["pos"])}
                tac.log("Siege attack: %s took over vehicle %d (%s)%s" % (
                    uid, r["i"], kind, " and goes on to %s %d" % (j["what"], j["k"]) if j else ""))
                __import__("twai_recrewdock").took_over(self, uid, r["i"], now)   # RCD1: a take-over crew, not a deployment crew
            elif now - r["since"] >= ATT_REOCC_MAX_S:
                self.reocc.pop(uid)
                self.no_reocc.add(uid)
                if RAMHOLD_ON:
                    RK.late(self, uid, r["i"])   # RM1 fix 21.12.: it may still mount it (adopt_holder)
                tac.log("Siege attack: %s did not take over vehicle %d in %d s, waits again" % (uid, r["i"], ATT_REOCC_MAX_S))
        if self.open_gates or self.phase not in ("assault", "breach"):
            return
        busy = {r["i"] for r in self.reocc.values()}
        for i, since in sorted(self.veh_free.items()):
            if RAMKEEP_ON and (i in busy or now - since >= ATT_VEH_FREE_S) and RK.crew_able(self, st, i):
                continue      # RM1: its crew is alive and able and takes the ram again: no take-over by another unit
            if i not in self.veh_kind or i in busy or now - since < ATT_VEH_FREE_S or i not in veh:
                continue
            if self.veh_kind.get(i) == "gallery":
                continue      # Z13z4: galleries get their crew from gallery_step
            p = (veh[i]["x"], veh[i]["z"])
            if c.is_inside(p[0], p[1]) is True:
                continue
            d35 = dock_dist(c, p[0], p[1])
            ram = ATT_RAM_RECREW and self.veh_kind.get(i) == "ram"
            if ram:
                g0 = min(c.gates, key=lambda q: dist(q["pos"], p)) if c.gates else None
                if g0 is None or self.gate_broken(st, g0) or self.gate_open(st, g0):
                    continue  # the gate is open: the ram is done
            elif d35 is not None and d35 <= ATT_DOCKED_D35_M:
                continue      # docked at the wall: the way up for the followers, no crew needed
            if self.crew_at(own, p, None, veh, i) is not None or any(j.get("claim", (None,))[0] == i for j in self.jobs.values()):
                continue      # Z13z: it has a crew (or its crew occupies it by script): no second unit (G13v)
            cands = [u for u in rest if u["id"] not in self.no_reocc and u["id"] not in self.reocc
                     and u["id"] not in self.follow and u["id"] not in self.tac.hands_off
                     and not (self.burn and u["id"] in self.burn["units"])
                     and u["id"] not in self.veh_crew.values() and (u.get("width") or 99) >= EQUIP_WIDTH_M   # CN1 21.12.
                     and dist(pos(u), p) <= (ATT_REOCC_RAM_M if ram else ATT_REOCC_M)]
            if ram:
                # a fresh melee unit (the old crew left it, maybe because it was attacked): no missiles
                cands = [u for u in cands if u.get("kind") == "inf"] or cands
            if __import__("twai_misscrew").MSC1_ON:   # MSC1 (owner 21.12.): never a missile unit for any vehicle
                cands = [u for u in cands if __import__("twai_misscrew").melee(self.tac, u)]
            if not cands:
                continue
            u = min(cands, key=lambda w: dist(pos(w), p))
            self.reocc[u["id"]] = {"i": i, "since": now}
            busy.add(i)
            tac.log("Siege attack: %s goes to take over the %s (vehicle %d) at (%.0f, %.0f), %.0f m from the dock line" % (
                u["id"], self.veh_kind[i], i, p[0], p[1], d35 if d35 is not None else -1))

    def gallery_step(self, st, rest, add):
        """Z13z4: vehicles that had no crew when the assault began are galleries (the bridge gives no vehicle type; G13w3:
        7 vehicles, 3 ladders and a ram with crews, 3 galleries without). The nearest waiting foot unit occupies one and
        pushes it by a move order to the wall piece of the nearest ladder or tower job (ATT_GAL_OUT_M outside); ATT_GAL_ESCORT
        waiting units walk ATT_GAL_BEHIND_M behind it until it is there."""
        if not ATT_GAL_ON:
            return
        veh = st.get("vehicles") or {}
        tac, c, now = self.tac, self.tac.city, st["tick"]
        if not veh or self.phase not in ("assault", "breach") or self.open_gates:
            for g in self.gal.values():
                g["escort"] = []
            return
        own = {u["id"]: u for u in tac.own(st) if u.get("kind") in ("inf", "ranged")}   # XB1b: crossbows push towers
        walls = [j for j in self.jobs.values() if j["what"] == "wall piece" and not j.get("gallery")]
        walls += [dict(j) for j in self.veh_job.values() if j.get("what") == "wall piece"]
        for i, v in sorted(veh.items()):
            if i in self.veh_kind or i in self.gal or not walls:
                continue
            p = (v["x"], v["z"])
            if c.is_inside(p[0], p[1]) is True or self.crew_at(own, p, None, veh, i) is not None:
                continue
            j = min(walls, key=lambda w: dist(tuple(w["pos"]), p))
            wp = tuple(j["pos"])
            ov = outward(c, wp)
            out_pt = (wp[0] + ov[0] * ATT_GAL_OUT_M, wp[1] + ov[1] * ATT_GAL_OUT_M) if ov is not None else wp
            self.gal[i] = {"uid": None, "since": now, "k": j["k"], "pos": wp, "out": out_pt, "escort": []}
            self.veh_kind[i] = "gallery"
            tac.log("Siege attack: vehicle %d at (%.0f, %.0f) has no crew: a gallery, it goes with the assault on wall piece %d"
                    % (i, p[0], p[1], j["k"]))
        busy = {g["uid"] for g in self.gal.values() if g["uid"]} | {x for g in self.gal.values() for x in g["escort"]}
        free = [u for u in rest if u["id"] not in busy and u["id"] not in self.no_reocc and u["id"] not in self.reocc
                and u["id"] not in self.follow and u["id"] not in self.jobs]
        for i, g in sorted(self.gal.items()):
            v = veh.get(i)
            if v is None:
                continue
            p = (v["x"], v["z"])
            uid = g["uid"]
            if uid is not None and uid not in own:
                g["uid"], uid = None, None
            if uid is None:
                cands = [u for u in free if dist(pos(u), p) <= ATT_REOCC_M]
                if not cands or now - g["since"] > ATT_GAL_GIVE_UP_S:
                    continue
                u = min(cands, key=lambda w: dist(pos(w), p))
                free.remove(u)
                g["uid"], g["t"] = u["id"], now
                tac.log("Siege attack: %s goes to push the gallery (vehicle %d) at (%.0f, %.0f)" % (u["id"], i, p[0], p[1]))
                uid = u["id"]
            u = own[uid]
            if uid not in self.jobs:
                if dist(pos(u), p) <= ATT_VEH_NEAR_M and (u.get("width") or 99) < EQUIP_WIDTH_M:
                    self.veh_crew[i] = uid
                    self.kinds[uid] = "gallery"
                    self.jobs[uid] = {"what": "wall piece", "k": g["k"], "pos": g["pos"], "since": now,
                                      "start_d": dist(pos(u), g["pos"]), "walk": now, "gallery": i, "out": g["out"]}
                    tac.log("Siege attack: %s holds the gallery (vehicle %d), pushes it to wall piece %d" % (uid, i, g["k"]))
                elif now - g.get("t", now) > ATT_REOCC_MAX_S:
                    self.no_reocc.add(uid)
                    g["uid"] = None
                    tac.log("Siege attack: %s did not take the gallery (vehicle %d) in %d s" % (uid, i, ATT_REOCC_MAX_S))
                    continue
                else:
                    add({"name": "Crew %s" % uid, "units": [uid], "task": "occupy", "vehicle": i, "run": True},
                        "takes the gallery (vehicle %d)" % i)
                    continue
            j = self.jobs.get(uid)
            if not j or j.get("walk") is None:
                g["escort"] = []
                continue
            # escort: right behind the moving gallery (away from its wall piece)
            while len(g["escort"]) < ATT_GAL_ESCORT and free:
                e = min(free, key=lambda w: dist(pos(w), p))
                free.remove(e)
                g["escort"].append(e["id"])
                tac.log("Siege attack: %s walks behind the gallery (vehicle %d) to wall piece %d" % (e["id"], i, g["k"]))
            vx, vz = g["pos"][0] - p[0], g["pos"][1] - p[1]
            ln = math.hypot(vx, vz) or 1.0
            bp = (p[0] - vx / ln * ATT_GAL_BEHIND_M, p[1] - vz / ln * ATT_GAL_BEHIND_M)
            for eid in list(g["escort"]):
                if eid not in own:
                    g["escort"].remove(eid)
                    continue
                add({"name": "Escort %s" % eid, "units": [eid], "task": "move", "to": list(bp), "shape": "free",
                     "positions": [{"unit": eid, "x": bp[0], "z": bp[1]}], "run": False, "free_form": True},
                    "walks behind the gallery (vehicle %d) under cover" % i)

    def burn_step(self, st, rest, foes, gate, add):
        """Z13z4: burn a second gate. Starts in the assault or breach phase while no gate is open, when own land men are
        ATT_BURN_RATIO times the visible enemy men, or ATT_BURN_BUSY_K of the enemy land units (at least 3) stand within
        ATT_BURN_BUSY_M of one assault point. The gate farthest from that point (at least ATT_BURN_FAR_M, no enemy within
        ATT_BURN_FREE_M); ATT_BURN_UNITS waiting units: missile foot and cheap shielded melee foot first. attack_building
        goes out in melee mode (twai_exec / bridge Z13z4). Ends when the gate is open, after ATT_BURN_MAX_S, or without
        units."""
        if not ATT_BURN_ON:
            return
        tac, c, now = self.tac, self.tac.city, st["tick"]
        own = {u["id"]: u for u in tac.own(st)}
        b = self.burn
        if b is not None:
            g = next((g for g in c.gates if g.get("k") == b["k"]), None)
            units = [x for x in b["units"] if x in own and not TRIP.rt(own[x], "T01-470", "twai_siege.SiegeAttack.burn_step")]
            if g is None or self.gate_open(st, g) or self.open_gates or not units or now - b["since"] > ATT_BURN_MAX_S:
                hb = ((st.get("buildings") or {}).get(b["k"]) or {}).get("health")
                tac.log("Siege attack: burning %s ends (%s), gate health %s, burners at %s" % (
                    b["gate"], "a gate is open" if (self.open_gates or (g is not None and self.gate_open(st, g)))
                    else "no units" if not units else "time", "%.2f" % hb if hb is not None else "?",
                    ", ".join("%s %.0f m" % (x, dist(pos(own[x]), b["pos"])) for x in units) or "-"))
                self.burn = None
                return
            b["units"] = units
            for x in units:
                add({"name": "Burn %s" % x, "units": [x], "task": "assault", "building": b["k"],
                     "building_pos": list(b["pos"]), "run": True, "melee": True,
                     "at": __import__("twai_wallkey").at(self.tac, b["k"])},   # WSC1: the gate's spot and name
                    "sets %s on fire (melee mode)" % b["gate"])
            return
        if self.phase not in ("assault", "breach") or self.open_gates or not rest:
            return
        if not (self.docked or any(j.get("at_gate") for j in self.jobs.values())):
            return   # the defenders are busy only once a ladder or tower docked or a ram stands at its gate
        fl = [e for e in foes if e.get("kind") != "ship" and not e.get("routing")]
        if not fl:
            return
        pts = [tuple(j["pos"]) for j in self.jobs.values()] + [tuple(d["pos"]) for d in self.docked.values()]
        if not pts:
            return
        busy, nb = None, 0
        for p in pts:
            n = sum(1 for e in fl if dist(pos(e), p) <= ATT_BURN_BUSY_M)
            if n > nb:
                busy, nb = p, n
        men_own = sum(STR1M.ratio_power(tac, u) for u in own.values() if u.get("kind") != "ship" and not TRIP.rt(u, "T01-472", "twai_siege.SiegeAttack.burn_step"))
        men_foe = sum(STR1M.ratio_power(tac, e) for e in fl)
        strong = men_foe > 0 and men_own >= ATT_BURN_RATIO * men_foe
        tied = nb >= 3 and nb >= ATT_BURN_BUSY_K * len(fl)
        if not (strong or tied) or busy is None:
            return
        cands = [g for g in c.gates if g.get("k") is not None and g["name"] not in self.burn_done
                 and g["name"] != gate["name"] and dist(g["pos"], busy) >= ATT_BURN_FAR_M
                 and not any(dist(pos(e), g["pos"]) < ATT_BURN_FREE_M for e in fl)]
        if not cands:
            return
        g = max(cands, key=lambda q: dist(q["pos"], busy))
        locked = self.locked(st) if ATT_LOCK_ON else set()
        free = [u for u in rest if u["id"] not in self.jobs and u["id"] not in self.follow and u["id"] not in self.reocc
                and u["id"] not in locked and u.get("kind") in ("inf", "ranged")]
        if not free:
            return

        def rank(u):
            d = tac.db.get(u["type"])
            miss = u.get("kind") == "ranged"
            shield = (d.get("shield_def") or 0) > 0
            return (0 if miss else 1 if shield else 2, d.get("cost") or 9999, dist(pos(u), g["pos"]))
        pick = sorted(free, key=rank)[:ATT_BURN_UNITS]
        self.burn_done.add(g["name"])
        self.burn = {"gate": g["name"], "k": g["k"], "pos": tuple(g["pos"]), "units": [u["id"] for u in pick], "since": now}
        tac.log("Siege attack: %s while %s: %s go to burn %s (%.0f m from the fight at (%.0f, %.0f)), melee mode" % (
            "clear superiority (%d against %d men)" % (men_own, men_foe) if strong else "the enemy is busy",
            "%d of %d enemy units stand at the assault" % (nb, len(fl)), ", ".join(u["id"] for u in pick), g["name"],
            dist(g["pos"], busy), busy[0], busy[1]))

    def crew_at(self, own, p, but=None, veh=None, i=None):
        """Z13z: the crew of the vehicle at p (number i): its known crew while that stays narrow (< EQUIP_WIDTH_M) within
        ATT_VEH_CREW_M; else a narrow own foot unit within ATT_VEH_NEAR_M that is no other vehicle's known crew and whose
        nearest vehicle this is (the crew of a tower beside it does not count). None: nobody holds it."""
        if i is None:
            i = next((k for k, v in (veh or {}).items() if abs(v["x"] - p[0]) < 0.01 and abs(v["z"] - p[1]) < 0.01), None)
        narrow = lambda u: (u.get("width") or 99) < EQUIP_WIDTH_M   # noqa: E731
        k = self.veh_crew.get(i) if i is not None else None
        cu = own.get(k) if k else None
        if cu is not None and k != but and narrow(cu) and dist(pos(cu), p) <= ATT_VEH_CREW_M:
            return k
        others = {c for j, c in self.veh_crew.items() if j != i and c in own and narrow(own[c])
                  and (veh or {}).get(j) is not None and dist(pos(own[c]), (veh[j]["x"], veh[j]["z"])) <= ATT_VEH_CREW_M}
        vs = [(v["x"], v["z"]) for v in (veh or {}).values()]
        near = [u for u in own.values() if u["id"] != but and u["id"] not in others and dist(pos(u), p) <= ATT_VEH_NEAR_M
                and narrow(u) and all(dist(pos(u), q) >= dist(pos(u), p) - 0.5 for q in vs)]
        return min(near, key=lambda w: dist(pos(w), p))["id"] if near else None

    def vehicle_of(self, st, u):
        """Z13z: the vehicle nearest to a carrier within ATT_VEH_CREW_M, or None.
        Z13z4 (G13w3: A1.6, the ram crew, was sent three times to occupy vehicle 2, A1.3's ladder): the vehicle whose known
        crew it is comes first; a vehicle with another known crew is never taken."""
        veh = st.get("vehicles") or {}
        mine = [i for i, c in self.veh_crew.items() if c == u["id"] and i in veh]
        if mine:
            return min(mine, key=lambda i: dist(pos(u), (veh[i]["x"], veh[i]["z"])))
        near = [(dist(pos(u), (v["x"], v["z"])), i) for i, v in veh.items() if dist(pos(u), (v["x"], v["z"])) <= ATT_VEH_CREW_M
                and self.veh_crew.get(i) in (None, u["id"])]
        return min(near)[1] if near else None

    def crew_busy(self, uid):
        """Z13z (G13v: Claude's move and assault directives to the crews made the towers go back and forth): reason why
        a directive for this unit is refused, or None."""
        j = self.jobs.get(uid)
        k = self.kinds.get(uid)
        if j and k in ("tower", "ram", "engine", "gallery") and not j.get("docked") and not j.get("up"):
            return "%s pushes its %s to %s %d; the engine leads it until it docks" % (uid, k, j["what"], j["k"])
        r = self.reocc.get(uid)
        if r:
            return "%s takes over the %s (vehicle %d); the engine leads it" % (uid, self.veh_kind.get(r["i"], "equipment"), r["i"])
        if k in ("tower", "ram", "engine") and uid not in self.no_equip and self.phase in (None, "approach"):
            return "%s keeps its %s until the assault" % (uid, k)
        f = self.follow.get(uid)
        if f is not None and uid not in self.last_up:
            # Z13z3 (G13w2: Claude's attack directives for followers on the tower ladder made them climb down halfway)
            return "%s goes up through the docked tower at wall piece %d; the engine leads it until it is on the wall" % (
                uid, f["k"])
        if self.holder and self.holder[0] == uid:
            return "%s holds %s from inside so that the army gets in; the engine leads it" % (uid, self.holder[1])
        if ATT_GATE_QUEUE:      # GQ1b: no directive into the city for a rider or the general waiting at a blocked gate
            return GQ.directive_busy(self, uid)
        return None

    def dock_reached(self, j, u, now):
        """Z13v: a carrier reached its wall piece (tower docked, or up a ladder): followers can go up there."""
        if j.get("docked"):
            return
        j["docked"] = now
        c = self.tac.city
        to = walk_point(c, u["x"], u["z"]) if has_walkway(c) else tuple(j["pos"])
        if j["k"] not in self.docked:
            self.docked[j["k"]] = {"pos": tuple(j["pos"]), "to": to, "since": now, "by": u["id"], "sent": 0}
            self.tac.log("Siege attack: %s reached wall piece %d (%s), the way up is at (%.0f, %.0f)" % (
                u["id"], j["k"], self.kinds.get(u["id"]) or "equipment", to[0], to[1]))

    def update_follow(self, st, rest, opened):
        """Z13v: up to ATT_FOLLOW_UNITS waiting foot units per docked tower go up there (point order on the walkway
        behind the dock, the game takes the way over the tower), at most twice that many per tower in total."""
        tac, now, c = self.tac, st["tick"], self.tac.city
        own = {u["id"]: u for u in tac.own(st)}
        for uid, f in list(self.follow.items()):
            u = own.get(uid)
            if u is None or (c.is_inside(u["x"], u["z"]) is True and not self.is_up(u, now)):
                self.follow.pop(uid)      # dead, or down inside the city: goes for the gate with the others inside
            elif uid in self.last_up:
                continue                  # got up once: stays with its tower (the deck height flickers)

            elif opened and not ATT_GATE_QUEUE and dist(pos(u), f["to"]) > ATT_FOLLOW_KEEP_M:   # GQ1: keeps climbing
                self.follow.pop(uid)      # a gate is open: in through the gate instead (Z13z3: not while it climbs)
            elif now - f["since"] >= ATT_FOLLOW_MAX_S and ATT_FOLLOW_NEAR_KEEP and (
                    dist(pos(u), f["to"]) <= ATT_FOLLOW_KEEP_M or self.climbing(u)):
                if not f.get("kept"):
                    f["kept"] = True
                    tac.log("Siege attack: %s is still climbing at the tower of wall piece %d after %d s: keeps going up "
                            "(owner rule: once up, stay up)" % (uid, f["k"], ATT_FOLLOW_MAX_S))
            elif now - f["since"] >= ATT_FOLLOW_MAX_S:
                self.follow.pop(uid)
                self.no_follow.add(uid)
                tac.log("Siege attack: %s did not get up through the tower at wall piece %d in %d s, waits again" % (
                    uid, f["k"], ATT_FOLLOW_MAX_S))
        for uid, f in self.follow.items():
            u = own.get(uid)
            if u is None or f.get("zone") or not ATT_FOLLOW_ZONE_S or uid in self.last_up or dist(pos(u), f["to"]) <= 40.0:
                continue
            # Z13z8: no 10 m progress in ATT_FOLLOW_ZONE_S: occupy_zone at the walkway point instead of the point move
            p0 = f.get("p0")
            if p0 is None or dist(pos(u), p0) >= 10.0:
                f["p0"], f["t0"] = pos(u), now
            elif now - f["t0"] >= ATT_FOLLOW_ZONE_S:
                f["zone"] = True
                tac.log("Siege attack: %s does not get on towards the tower at wall piece %d (%.0f m away, %d s no "
                        "progress): occupy_zone at the walkway point instead" % (uid, f["k"], dist(pos(u), f["to"]),
                                                                                ATT_FOLLOW_ZONE_S))
        if opened or self.phase not in ("assault", "breach", "city"):
            return
        for k, dk in sorted(self.docked.items()):
            have = sum(1 for f in self.follow.values() if f["k"] == k)
            free = [u for u in rest if u["id"] not in self.follow and u["id"] not in self.no_follow
                    and not (self.burn and u["id"] in self.burn["units"])]
            free.sort(key=lambda u: dist(pos(u), dk["to"]))
            for u in free[:max(0, min(ATT_FOLLOW_UNITS - have, 2 * ATT_FOLLOW_UNITS - dk["sent"]))]:
                self.follow[u["id"]] = {"k": k, "to": dk["to"], "since": now}
                dk["sent"] += 1
                tac.log("Siege attack: %s goes up through the docked tower at wall piece %d (to (%.0f, %.0f))" % (
                    u["id"], k, dk["to"][0], dk["to"][1]))

    def text(self, st):
        """Briefing lines for Claude."""
        sec = self.sector
        if not sec:
            return "SIEGE ATTACK: the assault plan follows once the deployment has been checked against the city map."
        g = sec["gate"]
        jobs = ", ".join("%s on %s %d" % (uid, j["what"], j["k"]) for uid, j in sorted(self.jobs.items())) or "none yet"
        return ("SIEGE ATTACK (you attack the city, phase %s). Main gate %s at (%.0f, %.0f); staging line out of tower range "
                "(%d m) at (%.0f, %.0f). Siege equipment is known from the formation width at the start (up to %.0f m: "
                "siege tower, up to %.0f m: ram); a ram attacks the main gate, every tower its own wall piece at the dock "
                "line, the game pushes the equipment there. Jobs: %s. Units with equipment get no other order and no "
                "formation while they push. When a tower is docked, up to %d waiting infantry units go up over it; units "
                "on the wall or inside the city go for the gate from inside. Units without equipment wait at the staging "
                "line until a gate is open, then they go in through the gate to the square. A gate counts open when it is "
                "broken or own foot held it from inside for %d s with no enemy within %d m; one unit then holds it from "
                "inside. Own foot inside or on the wall first fights the enemies near it (within %d m, missiles within %d m) "
                "and goes on to the gate or the square only when none is left. Units climbing a docked tower and the gate "
                "holder take no directives. Missiles cover the assault and "
                "shoot the defenders on the wall. Open gates: %s. Docked towers at wall pieces: %s. Own men on the wall: %s. "
                "You may send a unit with the directive action \"assault\" and x, z to the wall piece or gate nearest to "
                "that point." % (
                    self.phase, g["name"], g["pos"][0], g["pos"][1], int(STS.tower_range(self)[0]), sec["stage"][0],
                    sec["stage"][1], ATT_TOWER_MAX_W, EQUIP_WIDTH_M, jobs, ATT_FOLLOW_UNITS,
                    ATT_GATE_TAKE_S, int(ATT_GATE_FREE_M), int(ATT_CLEAR_M), int(ATT_CLEAR_MISSILE_M),
                    ", ".join(sorted(self.open_gates)) or "none",
                    ", ".join(str(k) for k in sorted(self.docked)) or "none",
                    ", ".join(u["id"] for u in self.on_wall(st)) or "none")) + (RT.text(self, st) if ATT_SPREAD else "")


def nearest_building(city, x, z):
    """Wall piece or gate nearest to (x, z): (k, pos, what) or None."""
    best = None
    for g in city.gates:
        d = dist(g["pos"], (x, z))
        if best is None or d < best[0]:
            best = (d, g["k"], tuple(g["pos"]), "gate")
    for p in getattr(city, "pieces", []) or []:
        if p.get("cat") not in ("fort_wall",):
            continue
        d = dist(p["pos"], (x, z))
        if best is None or d < best[0]:
            best = (d, p["k"], tuple(p["pos"]), "wall piece")
    return None if best is None else best[1:]
