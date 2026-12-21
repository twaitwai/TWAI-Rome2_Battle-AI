"""twai_village.py - VIL1 (owner rules settlement.10, settlement.11 and common.10 in twai_dev/docs/karte): village and
fort battles, a settlement without walls (old packages D1 village model, D2 defence, D3 attack).

Why: a village battle (pb.battle_type settlement_unfortified; the campaign also says pb.seige_battle=true, so
battle_kind gives kind "siege") ran as a plain field battle (default plan: form a line, advance), because the city
model (twai_stadt.CityModel) never loaded a minor_* map: those maps have no loading_screen_radar.jpg, so CityModel
fails on all 28 of them and the radar recognition never offers them.

Parts:
  VillageModel     twai_stadt.CityModel for a minor_* map without the radar grid: the street graph of the game's AI
                   hint lines (nodes, streets, links, entries), the house blocks, the village centre (the minor capture
                   point). gaps: every entry node without wall (hint type 30) is a gap between houses or in the
                   palisade; entries closer than VIL1_MERGE_M are one gap; width from its street kerbs, else its
                   outline; out = the direction away from the village. ring: the gap points around the centre.
  pick             once after the deployment the minor map whose deployment zones hold both sides (the game deploys
                   only there), whose ring holds the defenders and whose houses hold no unit is taken, only when it
                   leads every other layout by VIL1_PICK_MARGIN (a wrong map is worse than the field step; loader
                   thread, the tick never waits). It lives in tac._vil1, never in tac.city: walled sieges, SO1, the
                   street net and the switch off stay as they were.
  defence          common.10: field check power ratio own / enemy (tac.power, as F1) >= VIL1_FIELD_RATIO 1.5: fight in
                   the open in front of the houses (settlement.11): no VIL1 group, an anchor inside the ring is moved
                   VIL1_FIELD_OUT_M in front of the outermost gap towards the enemy. Else stay and block
                   (settlement.10): the gaps ranked by threat (his power by distance), one holder each in the order
                   pikes, hoplites, spears, swords (twai_pikes.pike and label, settlement.5), the best to the gaps his
                   strongest units face; a second pike or hoplite where the gap is wider than VIL1_ONE_UNIT_M or the
                   threat is highest; one spare foot unit stays as reserve (common.10 "a spare unit for help now and
                   then"). The holder plan is fixed once; a gap whose holders fell or ran gets the best spare.
                   Holders stand VIL1_HOLD_IN_M inside, face out, fight only enemies at their gap. Missiles
                   stand behind the two most threatened gaps and shoot what is in range. The reserve and the riders
                   wait between the centre and the main gap; a reserve unit helps a gap whose holders are outnumbered,
                   reserve and riders (from the rear) attack an enemy that broke into the ring. The general stays at
                   the centre, out of the fight. The hold check (each gap holder at least "even" by
                   twai_startplan.verdict against his strongest foot) is logged.
  attack           (settlement.10 "by mass: mass on all gaps, quality through one gap"): quality when the cost per
                   man ratio is at least twai_sitprofile.QUAL_HIGH or he has more men, else mass. Mass: every gap gets
                   foot (nearest gaps first when there are more gaps than foot units). Quality: all foot through the gap
                   with the fewest of his men, the strongest first (fixed once). The groups stage VIL1_STAGE_M outside their gap
                   and all go at once (all ready, VIL1_STAGE_WAIT_S or contact), through the gap, then attack the
                   nearest enemy or walk to the centre (settlement.6: fight through to the square). Missiles shoot from
                   behind the main gap, riders lurk outside another gap and fall on the rear of an enemy that fights
                   our foot (settlement.7), the general stays behind. When less than VIL1_INSIDE_SHARE of his foot
                   stands in the ring or on a gap (VILO1) the field step leads (he came out).
  local_plan       level easy (twai_localplan.step hook): the start plan in Claude's answer format from the same rules.
Arbiter (twai_arbclaim): a unit is taken only when may_take allows "VIL1" (class task, twai_arbiter.OWNERS row
"VIL1 "); the claims are rewritten each tick and released when VIL1 lets the unit go.
Not built (owner questions): fall back street by street (settlement.5); VIL4e (twai_vilsquare) holds the square's
street entries when there are too few holders for the gaps. Fort battles (settlement.9) are twai_fort
(FORT1): it reuses the holder plan, the gap attack and the claims here with its own state (src FORT1).
Switch VIL1_ON: off, nothing changes (no group, no
claim, no log, no loader). Never raises ("VIL1 error: ..."). No import of twai_tactics. Numbers marked guessed are
guessed; VIL1_FIELD_RATIO is the owner's (common.10).
VIL1b (switch VIL1B_ON): the map pick first tries the village map remembered for the campaign region of
twai_prebattle.txt (VIL1B_FILE in twai_karten, learned from sure deployment picks; _regionen.json stays for walled
cities); the deployment must agree. A sure pick (region map the deployment agrees with, or a deployment pick that
leads every other layout by VIL1B_SURE_MARGIN) is settlement evidence for SO1 (so1_evidence, twai_battlefield.check,
also at level easy); a weak pick is not. prompt_kind: a village (siege, settlement_unfortified) gets the settlement
prompt (twai_startplan.build_system_prompt).
VIL2 (switch VIL2_ON, session 20261130_231709): when the AI attacks, the defenders are the player's units; before he
deploys them the game puts them as one block on the capture point (there: 11 garrison units, block centre 19 m from
it). Ring, zones and the binary centre point (any defender within 120 m) cannot tell two layouts apart whose centres
lie 40 m apart (lead 0.19, no map, SO1 made it a field battle). block_centre: all defenders within VIL2_BLOCK_R of
their centre. tie_break (fix 06.12., only a plus: the block on the capture point is one sample): only when the two
best layouts both have their centre near the block and every farther layout is already behind by VIL1B_SURE_MARGIN,
each map gets up to VIL2_PZ_W points for the block on its capture point (0 at VIL2_PZ_R); the best stays the best
and its lead only grows. Else, spread defenders, an AI defender and the region map: the pick as before.
VIL2d (switch VIL2D_ON, session 20261206_185149, Consentia): the garrison block stood 88 m and 98 m from the capture
points of two different layouts (3.51 against 3.50), VIL2 could not act, no map, and SO1 played a field battle in a
village. Copies of one village already count as one (layout(); house overlap and gap match of all 28 maps agree), so
such a tie is between different villages and stays "no map". New SO1 evidence, only a plus (so1_evidence): the
game's own battle setup (AUTO_GENERATOR_INPUT of the resume save, read as TERR2 does, once per battle in a thread)
says a settlement type (VIL2D_TYPES) and the save belongs to this battle (newer than twai_prebattle.txt in the game
folder, both at most twai_battlemap.FRESH_MAX_S old). Without such a save: the AI attacks in the campaign and the best
and the next other layout both pass the pick rules with zones (two villages fit, VIL2D_FIT2). A save that says a land
type gives no evidence. The village then stays a village (role as the campaign said) even without a sure map.
VIL2e (switch VIL2E_ON, Consentia 06.12.): the settlement map follows the culture of the settlement's main building
(owner; it changes when a new owner converts the main building), not the owner faction. The battle setup VIL2d reads
holds it as level<N>_<culture> (Consentia: level1_rom_Roman, Roman houses on the map). The loader waits for that read
(at most VIL2E_WAIT_S) and, when the culture has a map family (VIL2E_FAMILY) whose best map passes the pick rules
within VIL1B_SURE_MARGIN of the best map, picks among that family's maps only (lead over the family's next other
layout); a region map of another family is not recalled. Else the pick as before.
VIL4a (switch VIL4A_ON, game test 20261207_011840 battle B): the attack's one-unit stage, through and to-the-centre
groups are sent as single free points (shape "free", one position each, the same point as "to"). The executor's
resolve_overlaps never shifts a free group, so the points sent are the points VIL1 computed: the "ready" test of the
go measures against the real orders (before: stage points 15 m apart lay within LINE_DEPTH_GAP 35 m of each other,
the executor pushed them 25 to 200 m back, "all ready" never came and the 60 s timeout fired).
VIL4c (switch VIL4C_ON, same battle): VIL1 acts while it knows an enemy (twai_enemyview known view: visible units,
hidden shooters and ghosts at their last seen spot), not only while one is visible. Before, a tick with every
defender out of sight in the streets built no group, and _release_old freed every VIL1 claim for that tick (owner
changes, units looked every which way). Attack and fight targets still come from the visible enemies only.

VIL4b (switch VIL4B_ON, same battle B): the attack missiles of a village (not FORT1) follow the lead foot of their gap
group (behind the stage column before the go, VIL4B_BACK_M behind the lead after it, inside the street once the lead is
through) and shoot the nearest visible enemy within VIL4B_SHOOT_K x the range of the unit itself (kept while within its
full range). Before, they stood 65 m outside the main gap and shot only enemies within range of that spot: A1.13 kept
792 arrows all battle, and A1.4 waited behind it in the street. Every "VIL1 missiles" group (attack and defence) stays
VIL1's: MS1 and ML1 (twai_mcover) skip it, so ML1 no longer clamps it to the field line (VIL1's claim outranks MS1:
ARB1 refused MS1 22 times in battles B and C).

VIL4d (switch VIL4D_ON, same battle B, owner decision 07.12. through the orchestrator): the village attack mode by
settlement.6. Quality (one gap, step by step) with fewer men than his whole garrison (every living defender unit of
the deployment, hidden ones too: the pre-battle screen shows them; their positions are never used), whatever the cost
per man; mass with as many men or more (fix 07.12., critic M3, owner decision through the orchestrator: fewer men
never split; before, fewer men with cpm under QUAL_HIGH gave mass). It is decided anew every tick until the go (a change needs a VIL4D_HYST margin), then fixed. Mass splits the foot over 2 to 3 gaps (VIL4D_GAPS_MAX,
at least VIL4D_PER_GAP melee units each) whose ways (SB2's street net search, twai_chokepick) lead to where his known
foot stands, from several sides (bearings VIL4D_SIDE_DEG apart); the heaviest (pikes, hoplites, then unit value) take
the main gap, the next heavy ones the side gaps (dealt round robin). A gap with a shorter way in stages farther out
(at most VIL4D_STAGE_ADD_MAX_M) so the groups arrive together, and the go waits for the side groups (march time, at most
VIL4D_WAIT_MAX_S). Before, mass put one unit on every gap and quality won even with more men (battle B: 10 foot
through one gap). FORT1 (src FORT1, also FORT2's in/out decision) keeps the old rule.
VIL4g (switch VIL4G_ON, owner 07.12., game test 20261207_114542 battle B: "the nearest way did not attack"): a gap
attack unit within VIL1_READY_M of its inner point counts as through (the East gap's inner point lies outside the ring
and 57 m from the gap point: A1.3 stood on it for minutes with a "through" move to where it stood, never the attack
branch). The attacking general and the lurking riders get free single points (VIL4a's _pt, no MX3 shift): the general
VIL1_REAR_M behind the last slot of the main gap's stage column (its VIL4d staging distance), the riders VIL1_LURK_M
out beside the gap axis (VIL4G_RIDER_GAP_M right and left, off the stage column); before, the general sat on A1.2's
stage point and MX3 shifted him 65 m, the riders 35-70 m (switch VIL4G_FREE_ON). ALN1c's own-lead measure lives in twai_alone (switch VIL4G_ALN_ON).
Logs "VIL4g:".
"""
import itertools
import json
import math
import os
import re
import sys
import threading
import time
import twai_strength as STR1M   # STR1 fix 09.12.
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_vilattr as VA   # VIL4d fix (owner 09.12.): attack mode by melee units and quality, attrition, withdraw
import twai_vilarrive as VAR   # VIL4d fix 09.12.: gaps dealt by arrival time, the go does not idle
import twai_vilpush as VP   # VIL4a/VIL4g/VIL1 fix 09.12.: own column points, whole-attack team, early approach
import twai_genhome as GH   # GE4 fix 14.12.: every general behind his own gap group, normal general behaviour
import twai_bleedgo as BG   # BLG1 20.12.: a bleeding army (men lost at range, no melee) goes
import twai_vilring as VR   # VIL4g fix 15.12. (VIL sides step 2): outside legs to the own gap, pass fights another group holds
import twai_vilfill as VF   # VIL4d fix 15.12. (VIL sides step 4): late units fill the weakest gap, a 4th side for big masses
import twai_vilrider as VRS   # VIL4d fix 15.12. (VIL sides step 3): riders on 2 sides, mouth strike behind the pin gate, one job
import twai_vilout as VO   # VILO1 16.12.: a defender on the gaps is still in the village; the field line starts at our foot

VIL1_ON = True
VIL1_BATTLE_TYPES = ("settlement_unfortified",)   # campaign battle types of a settlement without walls
VIL1_FIELD_RATIO = 1.5      # common.10 field check (owner): power own / enemy at or over this: fight in the open; owner 09.12.: 1.5 on stats ratios
VIL1_FULL_ON = True         # fix 16.12. (session 20261216_184550): the field check counts his full army (ARMY1), not only the units in sight
VIL1_MERGE_M = 30.0         # guessed: entries closer than this are one gap
VIL1_DEFAULT_GAP_M = 20.0   # guessed: width of a gap without kerbs and outline
VIL1_ONE_UNIT_M = 30.0      # guessed: a gap wider than this gets a second holder (settlement.10: 1 to 2 per gap)
VIL1_HOLD_IN_M = 4.0        # guessed: holders stand this far inside the gap
VIL1_FIGHT_M = 30.0         # guessed: a holder fights only enemies this close to its gap (no chase out)
VIL1_MISSILE_BACK_M = 20.0  # guessed: missiles stand this far behind the holders
VIL1_LEASH_ON = True        # critic L1 fix 07.12.: missile leash with hysteresis (no shoot / walk flip at one distance)
VIL1_MSL_CONTACT_ON = True  # fix 08.12. (test vil4e_fix M1a): a missile unit in contact (enemy within 1.4 x CONTACT) gets no
#                             walk back to its spot; it fights the enemy in contact (never out of melee, critic M1)
VIL1_LEASH_IN_M = 20.0      # guessed (orchestrator example): a walking missile unit starts to shoot this close to its spot
VIL1_LEASH_OUT_M = 35.0     # guessed (orchestrator example): a shooting missile unit walks back only beyond this
VIL1_RESERVE_SHARE = 0.4    # guessed: the reserve waits this share of the way from the centre to the main gap
VIL1_FIELD_OUT_M = 60.0     # guessed: settlement.11, the line forms this far in front of the outermost gap
VIL1_STAGE_M = 40.0         # guessed: attack, the staging point this far outside the gap
VIL1_STAGE_STEP_M = 15.0    # guessed: units of one gap group stand this far behind each other
VIL1_READY_M = 30.0         # guessed: a unit this close to its staging point is ready
VIL1_STAGE_WAIT_S = 60.0    # guessed: at most this long until every gap group stands ready, then all go at once
VIL1_THROUGH_M = 15.0       # guessed: a unit this close to the gap point has passed it
VIL1_NEAR_FOE_M = 150.0     # guessed: inside, attack the nearest enemy this close, else walk to the centre
VIL7_RESERVE_ON = True      # owner 17.12. Q4 (city: SIEGE_RESERVE_REACT_M 150): the reserve reacts only to enemies within VIL1_NEAR_FOE_M
VIL7_BEHIND_ON = True       # owner 17.12. Q3 (city Z13z11f): missiles and the general one block behind the fight (missile_spot, general_spot)
VIL7_DEPTH_M = 15.0         # owner 17.12.: holders of a narrow street block stand one behind the other, this far apart
VIL1_LURK_M = 60.0          # guessed: riders lurk this far outside a gap
VIL1_REAR_M = 80.0          # guessed: the attacking general waits this far behind the main staging point
VIL1_QUIET_M = 80.0         # guessed: quality, his men within this of a gap count against it
VIL1_INSIDE_SHARE = 0.5     # guessed: attack, at least this share of his foot in the ring, else the field step
VIL1_FIT_MIN = 0.6          # guessed: map pick, at least this share of the defenders in the ring
VIL1_HOUSE_MAX = 0.1        # guessed: map pick, at most this share of all units inside a house block
VIL1_ZONE_TOL_M = 10.0      # guessed: map pick, a unit this close to its deployment zone counts as inside
VIL1_ZONE_MIN = 0.9         # guessed: map pick, at least this share of all units in the deployment zone of their side
VIL1_PICK_MARGIN = 0.3      # guessed: map pick, the best map leads the next other layout by this many points
VIL1_PZ_W = 0.2             # guessed: map pick, points for a defender at the centre (capture point)
VIL1_SPREAD_M = 20.0        # units closer together than this: placeholder before the deployment (as check_city)
VIL1B_ON = True             # VIL1b: village map by the region key, a sure pick counts for SO1, settlement prompt
VIL1B_FILE = "_villages.json"   # in twai_karten: campaign region -> village map (learned from sure picks)
VIL1B_SURE_MARGIN = 0.6     # guessed: a deployment pick that leads every other layout by this many points is sure
VIL1B_WAIT_S = 20.0         # guessed: SO1 waits at most this long for the village map pick
PENDING = "pending"         # so1_evidence: the pick is still to come, SO1 looks again later
VIL2_ON = True              # VIL2: the player's undeployed defender block on the capture point tells layouts apart
VIL2_BLOCK_R = 80.0         # guessed: all defenders within this of their centre stand as one block (231709: 43 m)
VIL2_BLOCK_MIN = 4          # guessed: at least this many defender units make a block
VIL2_PZ_R = 45.0            # guessed: block centre to the capture point: points fall to 0 here
VIL2_PZ_W = 1.0             # guessed: points for a block right on the capture point
VIL2_NEAR_M = 60.0          # guessed: the block decides only between two layouts whose centres both lie this close
VIL2D_ON = True             # VIL2d: the game's battle setup (or two fitting villages) keeps a village for SO1
VIL2D_TYPES = ("settlement_",)   # battle setup types fought on a settlement map (resume save, AUTO_GENERATOR_INPUT)
VIL2D_FIT2 = True           # VIL2d fallback without a usable save: AI attacker, best and next layout pass the rules
VIL2D_RESUME = None         # path of the resume save; None: twai_battlemap.default_resume() (tests set a file)
VIL2E_ON = True             # VIL2e: the main building culture of the battle setup picks the map family on a near tie
VIL2E_FAMILY = {            # game culture key (data.pack db cultures_tables) -> minor map family (<family>_minor_*)
    "rom_Roman": "roman",   # owner 06.12. (Consentia: level1_rom_Roman, Roman houses, roman_minor_city_a)
    "rom_Hellenistic": "greek|egyptian",   # owner 06.12.: greek maps; its subcultures include Egypt, so both (a|b)
    "rom_Barbarian": "barbarian",          # owner 06.12.
    "rom_Eastern": "persian",              # owner 06.12.
}
VIL2E_WAIT_S = 3.0          # guessed: the loader waits at most this long for the battle setup read (about 0.4 s)

VIL4A_ON = True             # VIL4a: attack stage, through and centre points as free single points (never shifted)
VIL4C_ON = True             # VIL4c: the groups gate counts known enemies (ghosts too), claims survive a hidden tick
VIL4B_ON = True             # VIL4b: attack missiles follow the lead foot of their gap and shoot in their own range
VIL4B_BACK_M = 40.0         # guessed: a missile unit follows this far behind the lead foot of its gap (the next +15 m)
VIL4B_SHOOT_K = 0.95        # a visible enemy within this share of the unit's own range is shot
VIL4A_WP_ON = True          # round 2 H4 fix 07.12.: a through unit gets no gap waypoint within VIL4A_WP_M of the gap
VIL4A_WP_M = 40.0           # point or inside the ring (the executor re-adds a passed waypoint on every new plan: the
#                             unit swung between gap point and inner point); inside the ring it counts as through
VIL4B_KEEP_K = 1.0          # hysteresis: the target of the last tick is kept while within this share of the range
VIL4D_ON = True             # VIL4d: mass (at least his garrison's men) on 2 to 3 gaps from several sides, decided at the go
VIL4F_ON = True             # VIL4f (critic 07.12., H1): field pike wall, BO1 and the H2 veto leave VIL1/FORT1 units alone
VIL4F_LF1_ON = True         # VIL4f fix 15.12. (VIL sides step 1): LF1 (twai_linefront) leaves village and fort plan units alone
VIL4F_BF1_ON = True         # VIL6 guard fix 17.12. (game test 20261217_115610): BF1's flankers and H4's relievers leave a live VIL1 gap holder alone
VIL4D_GAPS_MAX = 3          # owner decision 07.12. (orchestrator): mass splits over 2 to 3 gaps
VIL4D_PER_GAP = 2           # owner decision 07.12. (orchestrator): at least this many melee units per gap
VIL4D_SIDE_DEG = 60.0       # guessed: side gaps lie at least this far apart in bearing from his centre
VIL4D_APPROACH_K = 0.5      # guessed: gap score = way to his centre + this x our walk to its staging point
VIL4D_WAY_K = 2.0           # guessed: a side gap's way to his centre at most this times the main gap's ...
VIL4D_WAY_ADD_M = 150.0     # guessed: ... or the main gap's plus this, whichever is longer
VIL4D_STAGE_ADD_MAX_M = 80.0   # guessed: a gap with a shorter way in stages at most this much farther out
VIL4D_WALK_MPS = 5.0        # guessed: march speed for the go wait of the side groups
VIL4D_WAIT_MAX_S = 180.0    # guessed: the go waits at most this long for every gap group (mass on several gaps)
VIL4D_HYST = 1.1            # guessed: before the go the mode changes only when men and cpm pass the line by 10 %
VIL4D_UNITS_ON = True       # VIL4d fix (owner 09.12.): mass / attrition / withdraw by melee units and STR1 quality (off: men)
VIL4D_KNOT_ON = True        # VIL4d fix 09.12. (owner): in attrition riders and elephants wait at a street knot (twai_vilattr.knot)
VIL4D_PREP_ON = True        # W1.1 (owner 13.12.): attrition below army power ratio VIL4D_PREP_PR: up to VIL4D_PREP_S s of missile
#                             fire on the gap holders before the assault (off: the old go, no preparation)
VIL4D_PREP_S = 60           # owner 13.12.: the longest missile preparation before the assault
VIL4D_PREP_PR = 0.8         # owner 13.12.: the army power ratio (s["va_pr"], set by twai_vilattr.attack_mode) below which it applies
VIL4G_ON = True             # VIL4g (owner 07.12.): a gap attack unit at its inner point counts as through
VIL4G_FREE_ON = False       # VIL4g: the attack's general and lurking riders as free single points (no MX3 shift); off:
#                             the Consentia proxy (vil4a_fix) got worse, own lost 175 -> 305, his 748 -> 645 (owner to test)
VIL4G_ALN_ON = False        # VIL4g: ALN1c measures a gap unit's own lead, not its target's (twai_alone._gap_free); off:
#                             the Consentia proxy got worse, own lost 175 -> 316, his 748 -> 541 (owner to test)
VIL4G_DEAL_ON = True        # owner 07.12. ("fewer men lost is a success, turn it on"); VIL4g fix: VIL4d deals each round of units to the gaps by their walk from where they stand;
#                             off: battle B proxy (vil4f) own lost 566 -> 418 but his lost 764 -> 654, beyond the noise band
VIL4G_DEAL_K = 1.5          # coordinator 07.12. ("about 1.5"): a walk over this x the unit's best only when the round needs it
VIL4G_SPEED_ON = True       # VIL4g fix: the go wait takes each unit's json speed_run (else speed_walk), not VIL4D_WALK_MPS
VIL4G_RIDER_GAP_M = 30.0    # chosen by us: lurking riders stand this far sideways of the gap axis (the stage column)
VIL4A_COL_ON = True         # VIL4a fix 09.12. (owner, session 20261209_103058): each through / centre unit its own column
#                             point along the street (twai_vilpush.spots); off: one shared inner point and the plaza
VIL4G_TEAM_ON = True        # VIL4g fix 09.12.: ALN1c's team of a VIL1 attack unit is the whole village attack (twai_vilpush.team)
VIL1_EARLY_ON = True        # VIL1 fix 09.12.: a sure village map: the gap approach starts at the battle start (twai_vilpush.early)

SRC = "VIL1"
MISSILE_FOOT = ("missile_inf", "javelin_inf")
RIDERS = ("shock_cav", "melee_cav")
HOLDER_WORD = ("pikes", "hoplites", "spears", "swords")
RADAR = "loading_screen_radar.jpg"
_MODELS = {}                # (karten, tile, size) -> VillageModel (minor maps load once per run)


# ---------------------------------------------------------------- small helpers

def _S():
    return sys.modules.get("twai_stadt") or __import__("twai_stadt")


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _vc():
    """VIL3 (twai_vilcmd): the rider force check before a VIL1 rider strike (VIL3_ON off: always True)."""
    return sys.modules.get("twai_vilcmd") or __import__("twai_vilcmd")


def _vm():
    """VIL2f (twai_vilmove): the map proof by movement through houses (VIL2F_ON off: no effect)."""
    return sys.modules.get("twai_vilmove") or __import__("twai_vilmove")


def _vh():
    """VIL2g (twai_vilheight): the map tie-break by live heights (VIL2G_ON off: no effect)."""
    return sys.modules.get("twai_vilheight") or __import__("twai_vilheight")


def _cd():
    """SN5a (twai_cavdefence): the village rider slot behind no own plug (CD_VIL_LURK_ON off: the slot as before)."""
    return sys.modules.get("twai_cavdefence") or __import__("twai_cavdefence")


def _vhi():
    """VILH1 (twai_vilhigh): missile units on the plaza wall or the high ground in reach of the street (VILH1_ON off: no effect)."""
    return sys.modules.get("twai_vilhigh") or __import__("twai_vilhigh")


def _vfp():
    """VIL1 fix 15.12. (twai_mapfp): the map from the game's buildings (VIL1_MAPFP_ON off: no effect)."""
    return sys.modules.get("twai_mapfp") or __import__("twai_mapfp")


def _vr():
    """VIL2i (twai_vilrecheck): a second map check on the positions of the battle start (VIL2I_ON off: no effect)."""
    return sys.modules.get("twai_vilrecheck") or __import__("twai_vilrecheck")


def plan_owned(g):
    """VIL4f: True when group g belongs to the village or fort plan (owner VIL1 or FORT1 by the ARB OWNERS row: gap
    holders, gap attack, VIL4d gap groups, VIL4e square holders). The field rules PKW1/PHX1 (and BO1 inside it) and H2
    leave such a unit alone until the plan releases it. A village without a map has no VIL1 group: the field rules
    stay. Switch VIL4F_ON. Never raises."""
    try:
        return bool(VIL4F_ON and g and (sys.modules.get("twai_arbiter") or __import__("twai_arbiter")).owner_of(
            g.get("name"))[0] in ("VIL1", "FORT1"))
    except Exception:  # noqa
        return False


def lf1_skips(g):
    """VIL4f fix 15.12. (VIL sides step 1): True when LF1 (twai_linefront.candidates, "back level with the phalanx block")
    must leave group g alone: the village or fort plan owns it (plan_owned). Switch VIL4F_LF1_ON (and VIL4F_ON). Never raises."""
    return bool(VIL4F_LF1_ON and plan_owned(g))


def holder_taken(tac, uid, g=None):
    """VIL6 guard fix 17.12. (switch VIL4F_BF1_ON and VIL4F_ON): True while unit uid is a live VIL1 gap holder (s["hplan"] or a
    VIL4e entry holder) in a village defence, or its group g belongs to the plan (plan_owned): BF1 (twai_bindfirst._pool) and
    the H4 relief pool (twai_relief2._free) must leave it alone. Never raises."""
    try:
        if not (VIL4F_ON and VIL4F_BF1_ON):
            return False
        if plan_owned(g):
            return True
        s = tac.__dict__.get("_vil1")
        if not s or _src(s) != SRC or (getattr(tac, "battle", None) or {}).get("ai") != "defender" or not village(tac):
            return False
        ids = {x for v in ((s.get("hplan") or {}).get("plan") or {}).values() for x in v}
        return uid in ids or uid in (((s.get("vil4e") or {}).get("hold")) or {})
    except Exception:  # noqa
        return False


def _vt6():
    """VIL6 (twai_vilthreat): the village gap holders by his direction; VIL6b (twai_vilway) the street blocks."""
    return sys.modules.get("twai_vilthreat") or __import__("twai_vilthreat")


def _vdf():
    """VIL4h (twai_vildef): village defence follow-ups (street walk, lend, general side step and hammer)."""
    return sys.modules.get("twai_vildef") or __import__("twai_vildef")


def _vs():
    """SN fix 09.12. (twai_streets, twai_siegecav): the street net in a village attack (SN_VIL_ON, SCV1_VIL_ON, HV1_VIL_ON)."""
    return sys.modules.get("twai_streets") or __import__("twai_streets")


def _vsc():
    return sys.modules.get("twai_siegecav") or __import__("twai_siegecav")


def _vwalk(tac, st, s, m, foes, used, out, now, want, free):
    """SN fix 09.12.: the units that took the gaps walk the village's street net like a walled city's attackers (the foot
    inside the ring: twai_streets fronts, width, ways round knot by knot, HV1; the riders: SCV1, with the gaps as entries).
    Returns the ids that got an order here; the old VIL1 orders skip them. Never raises (an error: the old orders)."""
    got = set()

    def add(g, why):
        g = dict(g)
        nm, uid = g.pop("name"), g.pop("units")[0]
        _group(tac, s, out, used, uid, nm, now, **g)
        tac.notes[uid] = why
        got.add(uid)      # also on an error below: a unit that has its group here must not get a second one
        VRS.offer_last(tac, st, out, uid, now)   # VIL4d fix 15.12.: the rider owner weighs it
    try:
        S = _vs()
        if S.SN_VIL_ON:
            inside = [u for us in want.values() for u in us if s["through"].get(u["id"]) or m.is_inside(*_pos(u))]
            for u in inside:
                s["through"][u["id"]] = True
            S.vil_foot(tac, m, st, foes, inside, used, add)
        C = _vsc()
        if C.SCV1_VIL_ON:
            riders = [u for u in free if u["id"] not in used and _role(tac, u) in RIDERS and _is_cav(tac, u)
                      and not VRS.striking(s, u["id"], now)]   # VIL4d fix 15.12.: a rear strike keeps its rider
            VRS.scv_keep(s, C.vil_riders(tac, m, st, foes, riders, used, add, VRS.kept(s, now), VRS.side_names(s)), now)
    except Exception as ex:  # noqa
        tac.log("VIL1 attack: street net error %s: %s (the old orders go on)" % (type(ex).__name__, ex))
    return got


def _spr():
    """SPR1 (twai_spearblock): a spear holder holds its post in the village defence, no charge."""
    return sys.modules.get("twai_spearblock") or __import__("twai_spearblock")


def _vsq():
    """VIL4e (twai_vilsquare): too few holders for the gaps: hold the square's street entries (VIL4E_ON off: None)."""
    return sys.modules.get("twai_vilsquare") or __import__("twai_vilsquare")


def _v8():
    """VIL8 (twai_vilseal): seal the wide gaps (a narrower spot inside or more holders side by side; VIL8_ON off: as dealt)."""
    return sys.modules.get("twai_vilseal") or __import__("twai_vilseal")


def post_of(s, m, name):
    """The post dict of a holder plan name: a VIL8 post (moved inside or widened), else a VIL6b street block, else the gap."""
    return _v8().posts(s).get(name) or ((s or {}).get("vil6") or {}).get("pseudo", {}).get(name) or next(
        (g for g in m.gaps if g["name"] == name), None)


from twai_unitq import contact_m as _contact   # P2b T07 M1


from twai_unitq import xz_float as _pos


from twai_unitq import dist_pt as _d


def _norm(dx, dz):
    L = math.hypot(dx, dz)
    return (dx / L, dz / L) if L > 1e-6 else (0.0, 0.0)


from twai_unitq import add_scaled1 as _add


from twai_unitq import mean_point as _mean


from twai_unitq import point_in_poly as _pip   # P2b T12 M1


def _segd(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dz)


def in_zone(p, polys, tol=0.0):
    """True when p lies in a deployment zone given as polygons (even-odd: the attacker zone of a village is the whole
    map minus a hole around the houses), or within tol metres of one of its borders."""
    if sum(1 for q in polys if _pip(p[0], p[1], q)) % 2 == 1:
        return True
    return tol > 0 and any(_segd(p, q[k], q[(k + 1) % len(q)]) <= tol for q in polys for k in range(len(q)))


def state(tac):
    s = tac.__dict__.get("_vil1")
    if s is None:
        s = tac.__dict__["_vil1"] = {"model": None, "load": None, "tries": 0, "said": set(), "mine": set(),
                                     "mine_now": set(), "mode": None, "amode": None, "go": False, "t0": None,
                                     "through": {}, "open": False, "anchor_moved": False}
    return s


from twai_unitq import say_once as _say


from twai_unitq import role as _role


from twai_unitq import is_general as _is_general


from twai_unitq import is_cav as _is_cav


from twai_unitq import power as _power


from twai_unitq import holder_rank
from twai_unitq import release_old as _release_old_u   # P2b B release


def _alive(u):
    return u.get("men", 0) > 0 and not u.get("routing") and u.get("kind") != "ship"


def _his(st, tac=None):
    """All his living units, also those out of sight (their last position). tac (VIL4c): updates the VIS1 cache."""
    return [u for u in VI.units(tac, st) if u.get("side") == "E" and _alive(u)]


# ---------------------------------------------------------------- village model (old D1)

def _wall_lines(c):
    """VILH1: the game's wall walkway (hint type 28, the siege_wall_edge lines of a plateau village) as polylines in game
    coordinates, [] without that line. Kept in VillageModel.wall_lines, NOT in hint_lines: no walled-city module and not
    twai_landing may see a wall in a village (hint_lines stays empty)."""
    S, out = _S(), []
    try:
        for _f, (_nm, polys, types) in (getattr(c, "hints", None) or {}).items():
            for i in types.get(28, ()):
                out += [[S.to_game(x, y) for x, y in pl] for pl in polys[i] if len(pl) >= 2]
    except Exception:  # noqa
        return []
    return out


class VillageModel(_S().CityModel):
    """CityModel for a minor_* map: street graph, gaps, ring, houses. No radar grid (the minor maps have no radar
    picture); is_inside answers by the gap ring. city: a loaded twai_stadt.City or a bare one (tests)."""

    def __init__(self, karten, tile, size, city=None, xf=None):
        S = _S()
        self.karten, self.tile, self.size = karten, tile, size
        c = city if city is not None else S.City(karten, tile, size).load(S.categories())
        # VIL1 fix 15.12. (rotated village maps): xf = (angle deg, ox, oz) of the tile as the game placed it; the city data
        # are turned once (twai_stadt.turn_city), so the whole model and every reader of self.city are in battle coordinates
        self.xf = S.xf_norm(xf)
        self.city0, self.base = c, None
        self.city = S.turn_city(c, self.xf) if self.xf else c
        self.inside = None
        self._build()

    def turned(self, xf):
        """VIL1 fix 15.12.: the model of this map placed turned by xf (a new model, cached; this model's cache entry stays
        unturned). No turn, the identity or VIL1_MAPROT_ON off: the unturned model."""
        b = getattr(self, "base", None) or self
        xf = _S().xf_norm(xf)
        if xf is None or not getattr(_vfp(), "VIL1_MAPROT_ON", False):
            return b
        key = (self.karten, self.tile, self.size, xf)
        if key not in _MODELS:
            m = VillageModel(self.karten, self.tile, self.size, city=getattr(b, "city0", b.city), xf=xf)
            m.base = b
            _MODELS[key] = m
        return _MODELS[key]

    def _build(self):
        S = _S()
        c = self.city
        self.hint_lines, self.routes = {}, {}
        self.wall_lines = _wall_lines(c)   # VILH1: type 28 lines for twai_vilhigh only (see _wall_lines)
        try:
            self._street_graph()
        except Exception:  # noqa
            self.nodes, self.streets, self.links, self.entries = {}, [], [], []
        self.walled, self.gates, self.points, self.wall_segs, self.tower_pts, self.n_towers = False, [], [], [], [], 0
        self.inside, self.free, self.inside_src = None, None, None
        bidx = {id(b): i + 1 for i, b in enumerate(c.buildings)}
        self.pieces = [{"k": bidx[id(b)], "key": b.get("key"), "cat": b.get("cat"), "pos": S.to_game(b["x"], b["y"]),
                        "map": (b["x"], b["y"])} for b in c.buildings if b.get("cat") == "fort_wall"]   # palisade
        self.n_blocks = len(c.blocks)
        self.houses = []
        for p in c.blocks:
            if len(p) > 2:
                g = [S.to_game(x, y) for x, y in p]
                xs, zs = [q[0] for q in g], [q[1] for q in g]
                self.houses.append((min(xs), max(xs), min(zs), max(zs), g))
        pts = [p for zs in (c.deploy or {}).values() for z in zs for p in z]
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            gx0, gz1 = S.to_game(min(xs), min(ys))
            gx1, gz0 = S.to_game(max(xs), max(ys))
            self.bounds = (gx0, gx1, gz0, gz1)
        else:
            self.bounds = (-1000.0, 1000.0, -1000.0, 1000.0)
        self.zones = {al: [[S.to_game(x, y) for x, y in q] for q in qs if len(q) >= 3]
                      for al, qs in (c.deploy or {}).items()}
        cap =[p for p in c.capture if p.get("type") == "CAPTURE_LOCATION_MINOR"] or \
              [p for p in c.capture if p.get("type") == "CAPTURE_LOCATION_MAJOR"]
        ents = [self.nodes[i]["c"] for i in self.entries if i in self.nodes]
        if cap:
            self.plaza, self.plaza_r = S.to_game(cap[0]["x"], cap[0]["y"]), 2 * (cap[0].get("radius") or 0)
        else:
            hc = _mean([((h[0] + h[1]) / 2.0, (h[2] + h[3]) / 2.0) for h in self.houses])
            self.plaza, self.plaza_r = (hc or _mean(ents) or (0.0, 0.0)), 0
        self.finish()

    def finish(self):
        """Deployment zone of the defender, gaps and ring from nodes, entries, streets, plaza and zones."""
        dz = [al for al, qs in self.zones.items() if in_zone(self.plaza, qs)]
        self.def_zone = dz[0] if len(dz) == 1 and len(self.zones) >= 2 else None   # the zone that holds the centre
        self.gaps = find_gaps(self)
        self.ring = [g["pt"] for g in sorted(self.gaps, key=lambda g: math.atan2(g["pt"][0] - self.plaza[0],
                                                                                g["pt"][1] - self.plaza[1]))]
        self.ring_r = max([g["dist"] for g in self.gaps] or [0.0])

    def is_inside(self, x, z):
        """True inside the gap ring, False outside, None without a ring (fewer than 3 gaps)."""
        if len(self.ring) < 3:
            return None
        return _pip(x, z, self.ring)

    def in_house(self, x, z):
        return any(h[0] <= x <= h[1] and h[2] <= z <= h[3] and _pip(x, z, h[4]) for h in self.houses)

    def text(self):
        L = ["VILLAGE MAP from the game data: map %s %s, no wall. Centre (capture point) at (%d,%d)." % (
            self.tile.split("/")[-1], self.size, round(self.plaza[0]), round(self.plaza[1]))]
        L.append("Gaps between the houses (the only ways in): " + "; ".join(
            "%s (%d,%d) %d m wide" % (g["name"], round(g["pt"][0]), round(g["pt"][1]), round(g["width"]))
            for g in self.gaps) + ".")
        return "\n".join(L)


def find_gaps(m):
    """The gaps of a village model: entry nodes (hint type 30), merged within VIL1_MERGE_M. Each gap: name (direction
    from the centre), pt, width, out (unit vector away from the village), inner (the next street knot inside), dist."""
    S = _S()
    edges = list(getattr(m, "streets", []) or []) + list(getattr(m, "links", []) or [])
    c = m.plaza
    raw = []
    for i in getattr(m, "entries", []) or []:
        n = m.nodes.get(i)
        if not n:
            continue
        adj = [e for e in edges if i in (e.get("a"), e.get("b"))]
        ws = [e["width"] for e in adj if e.get("width")]
        if ws:
            w = min(ws)
        else:
            poly = n.get("poly") or []
            if len(poly) >= 3:
                xs, zs = [p[0] for p in poly], [p[1] for p in poly]
                w = max(4.0, min(max(xs) - min(xs), max(zs) - min(zs)))
            else:
                w = VIL1_DEFAULT_GAP_M
        inner = None
        if adj:
            e = min(adj, key=lambda e: e.get("len") or 0.0)
            other = e["b"] if e["a"] == i else e["a"]
            inner = m.nodes.get(other, {}).get("c")
        out = _norm(n["c"][0] - inner[0], n["c"][1] - inner[1]) if inner else (0.0, 0.0)
        away = _norm(n["c"][0] - c[0], n["c"][1] - c[1])
        if out == (0.0, 0.0) or out[0] * away[0] + out[1] * away[1] < 0:
            out = away
        raw.append({"nodes": [i], "pt": tuple(n["c"]), "width": float(w), "out": out,
                    "inner": tuple(inner) if inner else tuple(c)})
    merged = []
    for g in raw:
        hit = next((h for h in merged if any(_d(g["pt"], q) < VIL1_MERGE_M for q in h["pts"])), None)
        if hit is None:
            merged.append(dict(g, pts=[g["pt"]], widths=[g["width"]], outs=[g["out"]], inners=[g["inner"]]))
        else:
            hit["nodes"] += g["nodes"]
            hit["pts"].append(g["pt"])
            hit["widths"].append(g["width"])
            hit["outs"].append(g["out"])
            hit["inners"].append(g["inner"])
    out = []
    for h in merged:
        pt = _mean(h["pts"])
        spread = max([_d(a, b) for a in h["pts"] for b in h["pts"]] or [0.0])
        o = _norm(sum(v[0] for v in h["outs"]), sum(v[1] for v in h["outs"]))
        if o == (0.0, 0.0):
            o = _norm(pt[0] - c[0], pt[1] - c[1]) or (0.0, 1.0)
        out.append({"nodes": h["nodes"], "pt": pt, "width": max(h["widths"]) + spread, "out": o,
                    "inner": _mean(h["inners"]), "dist": _d(pt, c),
                    "dir": S._dir_idx(pt[0] - c[0], pt[1] - c[1])})
    out.sort(key=lambda g: (g["dir"], g["dist"]))
    cnt = {}
    for g in out:
        cnt[g["dir"]] = cnt.get(g["dir"], 0) + 1
    seen = {}
    for g in out:
        nm = S.NAME8[g["dir"]] + " gap"
        if cnt[g["dir"]] > 1:
            seen[g["dir"]] = seen.get(g["dir"], 0) + 1
            nm += " %d" % seen[g["dir"]]
        g["name"] = nm
    return out


def minor_maps(karten):
    """(tile, size) of every minor_* settlement map in the map dump."""
    try:
        return [(t, z) for t, z in _S().all_cities(karten) if "_minor_" in t.split("/")[-1] or t.endswith("_minor")]
    except Exception:  # noqa
        return []


def load(karten, tile, size, xf=None):
    """The village model of a minor map (cached); xf (VIL1 fix 15.12.): the map as the game placed it turned, see turned."""
    key = (karten, tile, size)
    if key not in _MODELS:
        _MODELS[key] = VillageModel(karten, tile, size)
    return _MODELS[key] if xf is None else _MODELS[key].turned(xf)


def zone_share(m, defenders, attackers):
    """Share of all units inside the deployment zone of their side (the game deploys only there), None without zones."""
    dz = getattr(m, "def_zone", None)
    n_all = len(defenders) + len(attackers)
    if dz is None or not n_all:
        return None
    other = [qs for al, qs in m.zones.items() if al != dz]
    n = sum(1 for p in defenders if in_zone(p, m.zones[dz], VIL1_ZONE_TOL_M))
    n += sum(1 for p in attackers if any(in_zone(p, qs, VIL1_ZONE_TOL_M) for qs in other))
    return n / float(n_all)


def layout(m):
    """Maps with the same layout (copies under another name) count as one in the pick."""
    return (round(m.plaza[0] / 5.0), round(m.plaza[1] / 5.0), len(m.gaps))


def block_centre(defenders):
    """VIL2: centre of the defenders when they stand as one block (at least VIL2_BLOCK_MIN units, all within
    VIL2_BLOCK_R of their centre), else None (also with the switch off)."""
    if not VIL2_ON or len(defenders) < VIL2_BLOCK_MIN:
        return None
    c = _mean(defenders)
    return c if max(_d(p, c) for p in defenders) <= VIL2_BLOCK_R else None


def defender_block(tac, defenders):
    """VIL2: the block centre only when the AI attacks (the defenders are the player's units, the game's default block
    on the capture point until he deploys them); an AI defender may stand anywhere before its own deployment."""
    return block_centre(defenders) if (getattr(tac, "battle", None) or {}).get("ai") == "attacker" else None


def fit(m, defenders, attackers):
    """(score, defenders in the ring, attackers outside, units in houses, units in their deployment zone or None,
    a defender at the centre 1 or 0)."""
    if len(getattr(m, "ring", [])) < 3 or not defenders:
        return (-9.0, 0.0, 0.0, 1.0, None, 0.0)
    din = sum(1 for p in defenders if m.is_inside(*p)) / float(len(defenders))
    aout = (sum(1 for p in attackers if not m.is_inside(*p)) / float(len(attackers))) if attackers else 1.0
    allp = list(defenders) + list(attackers)
    hs = sum(1 for p in allp if m.in_house(*p)) / float(len(allp))
    zs = zone_share(m, defenders, attackers)
    pr = max(40.0, (getattr(m, "plaza_r", 0) or 0) + 20.0)
    pz = 1.0 if any(_d(p, m.plaza) <= pr for p in defenders) else 0.0
    return (din + 0.5 * aout + 2.0 * (din if zs is None else zs) + VIL1_PZ_W * pz - 2.0 * hs, din, aout, hs, zs, pz)


def block_points(m, block):
    """VIL2: points for the defender block on the capture point of m (VIL2_PZ_W right on it, 0 at VIL2_PZ_R)."""
    return VIL2_PZ_W * max(0.0, 1.0 - _d(block, m.plaza) / VIL2_PZ_R)


def tie_break(rows, block):
    """VIL2 (fix 06.12.: only a plus): the block decides only between the two best layouts when both capture points
    lie near it (best within VIL2_PZ_R, the next within VIL2_NEAR_M) and every layout whose centre lies farther is
    already behind by VIL1B_SURE_MARGIN; the best stays the best and its lead only grows. rows: sorted (fit, model).
    (new lead, text) or None: the old pick stands unchanged."""
    f, best = rows[0]
    rival = next((r for r in rows[1:] if layout(r[1]) != layout(best)), None)
    if block is None or rival is None or not rules_ok(f):
        return None
    d0, dr = _d(block, best.plaza), _d(block, rival[1].plaza)
    if d0 > VIL2_PZ_R or dr > VIL2_NEAR_M:
        return None
    far = [r[0][0] for r in rows if layout(r[1]) != layout(best) and _d(block, r[1].plaza) > VIL2_NEAR_M]
    if far and f[0] - max(far) < VIL1B_SURE_MARGIN:
        return None
    new = sorted(((r[0][0] + block_points(r[1], block), r[1]) for r in rows), key=lambda r: -r[0])
    nb = new[0][1]
    nr = next((r for r in new[1:] if layout(r[1]) != layout(nb)), None)
    lead = (new[0][0] - nr[0]) if nr else 9.0
    old = f[0] - rival[0][0]
    if layout(nb) != layout(best) or lead <= old:
        return None
    return lead, ", VIL2 defender block %.0f m from its centre, %.0f m from the next: lead %.2f -> %.2f" % (
        d0, dr, old, lead)


def rules_ok(f, need_zone=False):
    """The pick rules on a fit() tuple: defenders in the ring, few units in houses, units in their deployment zone."""
    if need_zone and f[4] is None:
        return False
    return not (f[1] < VIL1_FIT_MIN or f[3] > VIL1_HOUSE_MAX or (f[4] is not None and f[4] < VIL1_ZONE_MIN))


def layouts(rows, best):
    """The sure layouts of the fit rows (best first): one model per layout, within VIL1B_SURE_MARGIN of best, passing the pick rules."""
    out, seen = [], set()
    for f, m in rows:
        lay = layout(m)
        if lay in seen or best - f[0] >= VIL1B_SURE_MARGIN:
            continue
        seen.add(lay)
        if rules_ok(f):
            out.append({"model": m, "lay": lay, "points": f[0]})
    return out


def family(m):
    """VIL2e: map family of a minor map (roman_minor_city_a -> roman), a model or a tile path; None for another name."""
    name = str(getattr(m, "tile", m) or "").replace("\\", "/").split("/")[-1]
    return name.split("_minor")[0] if "_minor" in name else None


def main_culture(main):
    """VIL2e: culture key of the battle setup's main building string level<N>_<culture> (level1_rom_Roman ->
    rom_Roman), None for anything else."""
    mo = re.match(r"^level\d+_(rom_\w+)$", main) if isinstance(main, str) else None
    return mo.group(1) if mo else None


def fam_in(f, fam):
    """VIL2e: True when map family f belongs to fam (one family or several joined by |)."""
    return bool(f) and bool(fam) and f in fam.split("|")


def family_rows(rows, fam):
    """VIL2e: (rows, text). Only the rows of map family fam when its best map passes the pick rules and lies within
    VIL1B_SURE_MARGIN of the best map (a pick that unsure follows the main building); else the rows unchanged."""
    fr = [r for r in rows if fam_in(family(r[1]), fam)]
    if not fam or not fr:
        return rows, "VIL2e: main building %s, no such map, pick unchanged" % fam
    gap = rows[0][0][0] - fr[0][0][0]
    if not rules_ok(fr[0][0]) or gap >= VIL1B_SURE_MARGIN:
        return rows, "VIL2e: main building %s, its best map %s %.2f %s, pick unchanged" % (
            fam, _short(fr[0][1]), fr[0][0][0], "breaks the pick rules" if not rules_ok(fr[0][0])
            else "is %.2f behind" % gap)
    return fr, "VIL2e: main building %s, only %s maps (best other map %s %.2f)" % (
        fam, fam, _short(rows[0][1]) if rows[0][1] is not fr[0][1] else "-", rows[0][0][0])


def pick(models, defenders, attackers, full=False, block=None, fam=None):
    """(best model or None, text for the log). None when the best map breaks a rule or another layout is as good.
    full (VIL1b): (model, text, lead over the next other layout, 9.0 without one). block (VIL2): centre of the
    player's defender block; it can only raise the lead of the best map (tie_break), never take a map away.
    fam (VIL2e): map family of the main building; family_rows may keep only its maps."""
    rows = sorted(((fit(m, defenders, attackers), m) for m in models), key=lambda r: -r[0][0])
    if rows and fam:
        rows = family_rows(rows, fam)[0]
    if not rows:
        return (None, "no minor map in the map dump", 0.0) if full else (None, "no minor map in the map dump")
    f, best = rows[0]
    rival = next((r for r in rows[1:] if layout(r[1]) != layout(best)), None)
    lead = (f[0] - rival[0][0]) if rival else 9.0
    txt = "%s %s: points %.2f, defenders in the ring %.0f %%, attackers outside %.0f %%, units in their zone %s, " \
          "units in houses %.0f %%%s" % (
              best.tile.split("/")[-1], best.size, f[0], 100 * f[1], 100 * f[2],
              "?" if f[4] is None else "%.0f %%" % (100 * f[4]), 100 * f[3],
              (" (next %s %.2f)" % (rival[1].tile.split("/")[-1], rival[0][0])) if rival else "")
    tb = tie_break(rows, block) if block is not None else None
    if tb is not None:
        lead, txt = tb[0], txt + tb[1]
    if not rules_ok(f):
        best = None
    elif lead < VIL1_PICK_MARGIN:
        best, txt = None, txt + ", too close to the next map"
    return (best, txt, lead) if full else (best, txt)


def _short(m):
    return "%s %s" % (m.tile.split("/")[-1], m.size)


def recall(path, region):
    """VIL1b: the village map remembered for the campaign region ({"tile", "size", ...}) or None."""
    if not path or not region:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        hit = d.get(region) if isinstance(d, dict) else None
        return hit if isinstance(hit, dict) and hit.get("tile") and hit.get("size") else None
    except (OSError, ValueError):
        return None


def remember(path, region, m):
    """VIL1b: remember region -> village map after a sure deployment pick (written atomically). True when written."""
    if not path or not region or m is None:
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    old = d.get(region) or {}
    if (old.get("tile"), old.get("size")) == (m.tile, m.size):
        return False
    d[region] = {"tile": m.tile, "size": m.size, "seen": time.strftime("%Y-%m-%d %H:%M")}
    return _save_json(path, d)


def _save_json(path, d):
    """P2b T12 M3: write d to path atomically (temp file, then replace). True when written."""
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def choose(models, defenders, attackers, region=None, mem=None, block=None, fam=None):
    """The loader result {"model", "text", "n", "sure", "lead"}. VIL1b: the map remembered for the region is taken when
    the deployment agrees with it (pick rules on that map, zones needed; sure "region"); else the pick over all maps,
    sure "deployment" when it leads every other layout by VIL1B_SURE_MARGIN (then remembered for the region).
    block (VIL2): centre of the player's defender block for the pick over all maps. fam (VIL2e): map family of the
    main building (a region map of another family is not taken; the pick prefers the family)."""
    n, note = len(models), ""
    hit = recall(mem, region) if VIL1B_ON else None
    v2e = family_rows(sorted(((fit(m, defenders, attackers), m) for m in models), key=lambda r: -r[0][0]),
                      fam)[1] if fam and models else None
    vf = _vm().info(models, defenders, attackers, fam, region, mem)   # VIL2f: candidate layouts (None: switch off)
    if hit and fam and not fam_in(family(hit["tile"]), fam):   # VIL2e: the main building was converted since
        note, hit = ", VIL2e: the map %s remembered for the region %s is no %s map, not taken" % (
            hit["tile"].split("/")[-1], region, fam), None
    if hit:
        rm = next((m for m in models if (m.tile, m.size) == (hit["tile"], hit["size"])), None)
        f = fit(rm, defenders, attackers) if rm is not None else None
        if f is not None and rules_ok(f, need_zone=True):
            return {"model": rm, "n": n, "sure": "region", "lead": None, "vil2e": v2e, "vil2f": vf,
                    "text": "%s from the region %s, the deployment agrees (defenders in the ring %.0f %%, units in "
                            "their zone %.0f %%, units in houses %.0f %%)" % (
                                _short(rm), region, 100 * f[1], 100 * f[4], 100 * f[3])}
        note = ", the map %s %s remembered for the region %s %s" % (
            hit["tile"].split("/")[-1], hit["size"], region,
            "does not fit the deployment" if rm is not None else "is not in the map dump")
    m, txt, lead = pick(models, defenders, attackers, full=True, block=block, fam=fam)
    sure = "deployment" if VIL1B_ON and m is not None and lead >= VIL1B_SURE_MARGIN else None
    if sure:
        txt += ", sure (lead %.2f)" % lead
        if region and remember(mem, region, m):
            txt += ", remembered for the region %s" % region
    return {"model": m, "text": txt + note, "n": n, "sure": sure, "lead": lead, "vil2e": v2e, "vil2f": vf,
            "fit2": two_fit(models, defenders, attackers) if VIL2D_ON else None}


def from_game(m, line, models, region=None, mem=None):
    """VIL1 fix 15.12.: the loader result for the map the game's buildings name (twai_mapfp.match): sure "buildings", decisive
    (VIL2f, VIL2g and VIL2i never overturn a sure pick), remembered for the region."""
    txt = "%s from the game's buildings" % _short(m)
    xf = getattr(m, "xf", None)
    if xf:   # VIL1 fix 15.12.: a turned map; VIL1b keeps no angle, so it is not remembered for the region
        txt += ", turned by %.0f deg, offset (%.0f, %.0f) m" % xf
    elif VIL1B_ON and region and remember(mem, region, m):
        txt += ", remembered for the region %s" % region
    return {"model": m, "text": txt, "n": len(models), "sure": "buildings", "lead": None, "vil2e": None, "vil2f": None,
            "fit2": None, "mapfp": line}


def two_fit(models, defenders, attackers):
    """VIL2d: (best, next other layout) short names when both pass the pick rules with their deployment zones (two
    villages fit the deployment, a near tie the pick cannot break), else None."""
    rows = sorted(((fit(m, defenders, attackers), m) for m in models), key=lambda r: -r[0][0])
    if not rows or not rules_ok(rows[0][0], need_zone=True):
        return None
    rival = next((r for r in rows[1:] if layout(r[1]) != layout(rows[0][1])), None)
    if rival is None or not rules_ok(rival[0], need_zone=True):
        return None
    return _short(rows[0][1]), _short(rival[1])


def _loader(s, karten, defenders, attackers, region=None, block=None):
    """Thread body: load every minor map, pick the one that fits the deployment (VIL1b: the region map first; VIL2:
    block = centre of the player's defender block or None; VIL2e: the main building's map family of the battle setup,
    waited for at most VIL2E_WAIT_S)."""
    try:
        t0 = time.time()
        while VIL2E_ON and s.get("vil2d") == "running" and time.time() - t0 < VIL2E_WAIT_S:
            time.sleep(0.05)
        fam = setup_family(s.get("vil2d"))
        models = []
        for tile, size in minor_maps(karten):
            try:
                models.append(load(karten, tile, size))
            except Exception:  # noqa
                continue
        fm, fl = _vfp().match(models, (s.get("vil2g_live") or (None, None))[1])   # VIL1 fix 15.12.: the map from the game first
        ld = from_game(fm, fl, models, region, os.path.join(karten, VIL1B_FILE)) if fm is not None else \
            dict(choose(models, defenders, attackers, region, os.path.join(karten, VIL1B_FILE), block, fam), mapfp=fl)
        lv, gd = s.get("vil2g_live") or (None, None)   # VIL2g: live heights break a tie (x, z, alt; game folder)
        _vh().refine(ld, models, lv, s.get("vil2d"), gd, fam, defenders, attackers, region,
                     os.path.join(karten, VIL1B_FILE))
        s["load"] = ld
        cu = main_culture(s["vil2d"].get("main")) if VIL2E_ON and isinstance(s.get("vil2d"), dict) else None
        if cu and not fam:
            s["load"]["vil2e"] = "VIL2e: main building culture %s has no map family, pick unchanged" % cu
    except Exception as ex:  # noqa
        s["load"] = {"model": None, "text": "loader failed: %s: %s" % (type(ex).__name__, ex), "n": 0}


def model(tac, st, s=None):
    """The village model of this battle or None (still loading, no map fits, no map dump). Starts the loader once
    after the deployment; a model set by a test (state(tac)["model"]) is used as it is."""
    s = s or state(tac)
    if s["model"] is not None:
        return s["model"]
    ld = s.get("load")
    if isinstance(ld, dict):
        if s.get("loaded_said") is None:
            s["loaded_said"] = True
            tac.log("VIL1: village map %s (%d minor maps checked)" % (
                ("picked " + ld["text"]) if ld.get("model") else ("not found: " + ld["text"]), ld.get("n", 0)))
            if ld.get("mapfp"):
                tac.log(ld["mapfp"])   # VIL1 fix 15.12.: the fingerprint line of the loader
            if ld.get("vil2e"):
                tac.log(ld["vil2e"])
            if ld.get("vil2g"):
                tac.log(ld["vil2g"])   # VIL2g: the heights line of the loader
        s["model"] = ld.get("model")
        return s["model"]
    if ld == "running" or s["tries"]:
        return None
    gd = getattr(tac, "game_dir", None)
    if not gd:
        return None
    side = (tac.battle or {}).get("ai")
    dside = "A" if side == "defender" else "E"
    d = [_pos(u) for u in st["units"] if u.get("side") == dside and _alive(u)]
    a = [_pos(u) for u in st["units"] if u.get("side") != dside and _alive(u)]
    if len(d) < 2:
        s["placeholder"] = True    # VIL1b: the defenders may not be in the state yet (so1_evidence waits)
        return None
    xs, zs = [p[0] for p in d], [p[1] for p in d]
    if max(xs) - min(xs) < VIL1_SPREAD_M and max(zs) - min(zs) < VIL1_SPREAD_M:
        s["placeholder"] = True
        return None    # placeholder before the deployment
    import twai_paths as P
    region = _region(gd) if VIL1B_ON else None   # VIL1b: campaign region of twai_prebattle.txt
    block = defender_block(tac, d)               # VIL2: the player's defender block (None: switch off, AI defends)
    if VIL2E_ON:
        game_setup(tac, s)                       # VIL2e: the main building of the battle setup (one read, VIL2d)
    s["tries"], s["load"] = 1, "running"
    s["vil2g_live"] = ([(u["x"], u["z"], u["alt"]) for u in st["units"] if _alive(u) and u.get("alt") is not None
                        and u.get("kind") != "ship"], gd)   # VIL2g: live unit heights at deployment
    threading.Thread(target=_loader, args=(s, P.data_path(gd, "twai_karten"), d, a, region, block),
                     daemon=True).start()
    return None


def _region(gd):
    """VIL1b: region key of the settlement of this battle (twai_terrain.siege_region of twai_prebattle.txt) or None."""
    try:
        tt = sys.modules.get("twai_terrain") or __import__("twai_terrain")
        return tt.siege_region(tt.read_prebattle(gd))
    except Exception:  # noqa
        return None


def so1_evidence(tac, st, now):
    """VIL1b, SO1 hook (twai_battlefield.check): text of a sure village map pick (the region map the deployment agrees
    with, or a deployment pick far ahead of every other layout); PENDING while the pick is still to come (placeholder
    positions or loader running, at most VIL1B_WAIT_S); else None (a weak pick or none: SO1 decides as before).
    Starts the pick already in the deployment (model), so the level easy start plan finds the map.
    VIL2d (VIL2D_ON): without a sure pick, the game's battle setup saying a settlement (at once, the pick need not
    finish) or, without a usable save, two fitting villages while the AI attacks are evidence too (vil2d_evidence)."""
    if not (VIL1_ON and VIL1B_ON) or not st or not st.get("units") or not village(tac):
        return None
    s = state(tac)
    gs = game_setup(tac, s) if VIL2D_ON else None   # VIL2d: the save is read once per battle in a thread
    try:
        m = model(tac, st, s)
    except Exception as ex:  # noqa
        tac.log("VIL1 error: %s: %s (no village evidence for the sally check)" % (type(ex).__name__, ex))
        return None
    ld = s.get("load")
    if m is not None or isinstance(ld, dict):
        sure = ld.get("sure") if isinstance(ld, dict) and ld.get("model") is m else None
        if m is None or not sure:
            return vil2d_evidence(tac, s, gs, ld, now)
        return "VIL1 village map %s %s" % (_short(m), "from the region" if sure == "region" else
                                           "from the game's buildings" if sure == "buildings" else "sure from the deployment")
    if setup_text(gs):
        return setup_text(gs)                     # VIL2d: the game says settlement, the pick need not finish
    if ld != "running" and not s.get("placeholder"):
        return vil2d_evidence(tac, s, gs, ld, now)
    t0 = s.setdefault("so1_t0", now)
    if now - t0 <= VIL1B_WAIT_S:
        return PENDING
    _say(tac, s, "so1wait", "VIL1: village map pick not ready after %.0f s, the sally check decides without it"
         % VIL1B_WAIT_S)
    return None


def battle_setup_type(gd, resume=None, now=None):
    """VIL2d: {"type", "why"}: the battle type of the game's own battle setup (AUTO_GENERATOR_INPUT of the resume save,
    twai_battlemap.battle_setup as TERR2 reads it) when the save belongs to this battle: newer than twai_prebattle.txt
    in the game folder gd, which is at most twai_battlemap.FRESH_MAX_S old. Else type None and why not."""
    BM = sys.modules.get("twai_battlemap") or __import__("twai_battlemap")
    now = time.time() if now is None else now
    rp = resume or VIL2D_RESUME or BM.default_resume()
    try:
        pmt = os.path.getmtime(os.path.join(gd, BM.PREBATTLE))
    except (OSError, TypeError):
        return {"type": None, "why": "no twai_prebattle.txt"}
    try:
        rmt = os.path.getmtime(rp)
    except (OSError, TypeError):
        return {"type": None, "why": "no resume save"}
    if now - pmt > BM.FRESH_MAX_S:
        return {"type": None, "why": "twai_prebattle.txt older than %.0f min" % (BM.FRESH_MAX_S / 60)}
    if rmt <= pmt:
        return {"type": None, "why": "resume save older than twai_prebattle.txt"}
    b = BM.battle_setup(rp)
    return {"type": (b or {}).get("type") or None, "why": "" if b else "no battle setup in the resume save",
            "main": (b or {}).get("main"), "share": (b or {}).get("share"), "folder": (b or {}).get("folder")}


def setup_family(gs):
    """VIL2e: map family of the main building in the battle setup gs (VIL2E_FAMILY of main_culture), else None."""
    if not VIL2E_ON or not isinstance(gs, dict):
        return None
    return VIL2E_FAMILY.get(main_culture(gs.get("main")))


def _setup_loader(s, gd):
    try:
        s["vil2d"] = battle_setup_type(gd)
    except Exception as ex:  # noqa
        s["vil2d"] = {"type": None, "why": "resume save unreadable (%s: %s)" % (type(ex).__name__, ex)}


def game_setup(tac, s):
    """VIL2d: the game's battle setup of this battle: "running" while a thread reads the save (once per battle, about
    0.4 s, the tick never waits), else {"type", "why"}."""
    gs = s.get("vil2d")
    if gs is None:
        gd = getattr(tac, "game_dir", None)
        if not gd:
            s["vil2d"] = gs = {"type": None, "why": "no game folder"}
        else:
            s["vil2d"] = gs = "running"
            threading.Thread(target=_setup_loader, args=(s, gd), daemon=True).start()
    return gs


def setup_text(gs):
    """VIL2d: SO1 evidence text when the game's battle setup says a settlement type (VIL2D_TYPES), else None."""
    t = gs.get("type") if isinstance(gs, dict) else None
    if VIL2D_ON and t and any(t.startswith(k) for k in VIL2D_TYPES):
        return "VIL2d: the game's battle setup says %s (resume save of this battle)" % t
    return None


def vil2d_evidence(tac, s, gs, ld, now):
    """VIL2d, the pick gave no sure map: the setup text; PENDING while the save is read (on the VIL1B_WAIT_S clock);
    a save of this battle with another type (a land battle): None; no usable save: "two villages fit" when the AI
    attacks in the campaign and the best and the next other layout both pass the pick rules (VIL2D_FIT2); else None."""
    if not VIL2D_ON:
        return None
    txt = setup_text(gs)
    if txt:
        return txt
    if gs == "running":
        if now - s.setdefault("so1_t0", now) <= VIL1B_WAIT_S:
            return PENDING
        _say(tac, s, "vil2dwait", "VIL2d: battle setup not read after %.0f s, no evidence from it" % VIL1B_WAIT_S)
        return None
    if isinstance(gs, dict) and gs.get("type"):
        _say(tac, s, "vil2d", "VIL2d: the game's battle setup says %s: no village evidence from it" % gs["type"])
        return None
    two = ld.get("fit2") if isinstance(ld, dict) else None
    if VIL2D_FIT2 and two and (getattr(tac, "battle", None) or {}).get("ai") == "attacker":
        return "VIL2d: two villages fit the deployment (%s, %s; no battle setup of this battle: %s)" % (
            two[0], two[1], gs.get("why") if isinstance(gs, dict) else "-")
    return None


# ---------------------------------------------------------------- gate and decisions

def village(tac):
    """True in a village or fort battle: campaign battle type settlement_unfortified (kind settlement or siege), side
    known, no sally out, no walled siege mode."""
    b = getattr(tac, "battle", None) or {}
    if b.get("battle_type") not in VIL1_BATTLE_TYPES and b.get("kind") != "settlement":
        return False
    if b.get("sally") or b.get("kind") not in ("settlement", "siege"):
        return False
    try:
        if tac.siege_def() or tac.siege_att():
            return False
    except Exception:  # noqa
        pass
    return b.get("ai") in ("defender", "attacker")


def prompt_kind(battle):
    """VIL1b, twai_startplan.build_system_prompt: the battle kind for the strategy files. A village (kind siege, battle
    type settlement_unfortified, no sally) gets "settlement" (strategy_field.md + strategy_settlement.md), not the
    siege files; everything else keeps its kind."""
    b = battle or {}
    if (VIL1_ON and VIL1B_ON and b.get("kind") == "siege" and b.get("battle_type") in VIL1_BATTLE_TYPES
            and not b.get("sally")):
        return "settlement"
    return b.get("kind")


def _full():
    return sys.modules.get("twai_fullarmy") or __import__("twai_fullarmy")


def power_ratio(tac, st):
    own = [u for u in st["units"] if u.get("side") == "A" and _alive(u)]
    his = _his(st)
    po, ph = sum(_power(tac, u) for u in own), sum(_power(tac, u) for u in his)
    if VIL1_FULL_ON:   # ARMY1 rule: his whole army counts, hidden units too (type and men only, never their place)
        ph = max(ph, _full().his_power(tac, st) or 0.0)
    return (po / ph) if ph > 0 else 99.0


def hold_check(tac, st, gaps, holders):
    """common.10 hold check: every gap gets a holder at least "even" against his strongest foot. (yes, text).
    VIL6: VIL1's own gap list counts only its hot posts."""
    gaps = _vt6().only_hot(tac, gaps)
    his = _full().all_his(st, _his(st)) if VIL1_FULL_ON else _his(st)   # his strongest foot, hidden or not
    foot = [e for e in his if not _is_cav(tac, e) and _role(tac, e) not in MISSILE_FOOT]
    if not foot or not gaps:
        return True, "no enemy foot"
    top = max(foot, key=lambda e: _power(tac, e))
    SP = sys.modules.get("twai_startplan") or __import__("twai_startplan")
    good = 0
    for u in holders:   # fix 07.12. (critic L3): an error no longer counts every holder as lost, silently
        try:
            good += SP.verdict(tac, u, top)[0] in ("wins", "even")
        except Exception as ex:  # noqa
            good += 1   # unknown match-up: counted as even, so an error never switches VIL4e on by itself
            _say(tac, state(tac), "hcerr", "VIL1: hold check error %s: %s (%s against %s counted as even)" % (
                type(ex).__name__, ex, u.get("id"), top.get("id")))
    return good >= len(gaps), "%d of %d gaps with a holder at least even against %s" % (
        min(good, len(gaps)), len(gaps), top["id"])


def defence_mode(tac, st, s=None):
    """"field" (settlement.11, common.10 field check) or "hold"; decided once."""
    s = s or state(tac)
    if s["mode"] is None:
        r = power_ratio(tac, st)
        s["mode"], s["ratio"] = ("field" if r >= VIL1_FIELD_RATIO else "hold"), r
    return s["mode"]


def _garrison(st):
    """VIL4d: his whole garrison, every living defender unit of the deployment (hidden ones too: the pre-battle screen
    shows them). Only men and value are used, never a hidden position."""
    return [u for u in st["units"] if u.get("side") == "E" and _alive(u)]


def attack_mode(tac, st, s=None):
    """"mass" (all gaps at once) or "quality" (through one gap); decided once. VIL4d (VIL1 only): mass with at least
    the men of his whole garrison, else quality (one gap, step by step) whatever the cost per man (fix 07.12., critic
    M3: fewer men never split); decided anew each tick until the go, a change needs the VIL4D_HYST margin."""
    s = s or state(tac)
    v4 = VIL4D_ON and _src(s) == SRC
    if v4 and VIL4D_UNITS_ON:   # VIL4d fix: melee units and stats quality decide (twai_vilattr)
        return VA.attack_mode(tac, st, s)
    if s["amode"] is None or (v4 and not s.get("go")):
        own = [u for u in st["units"] if u.get("side") == "A" and _alive(u)]
        his = _garrison(st) if v4 else _his(st)
        mo, mh = sum(u.get("men", 0) for u in own), sum(u.get("men", 0) for u in his)
        po, ph = sum(_power(tac, u) for u in own), sum(_power(tac, u) for u in his)
        cpm = ((po / mo) / (ph / mh)) if mo and mh and ph else 1.0
        try:
            qh = float(__import__("twai_sitprofile").QUAL_HIGH)
        except Exception:  # noqa
            qh = 1.25
        if v4:   # VIL4d: quality with fewer men (any cpm, fix M3), mass with as many or more; a change needs a margin
            k = {None: 1.0, "mass": VIL4D_HYST, "quality": 1.0 / VIL4D_HYST}[s["amode"]]
            mode = "quality" if mo * k < mh else "mass"
        else:
            mode = "quality" if (cpm >= qh or mo < mh) else "mass"
        if v4 and s["amode"] is not None and mode != s["amode"] and not s.get("bleed"):   # VIL4d: a new mode before the go: plan anew (BLG1: not when bleeding)
            s["aplan"], s["t0"] = None, None
            s.pop("stage_m", None)
            s.pop("wait_s", None)
            s["said"].discard("amode")
            tac.log("VIL4d: attack mode now %s (men %d vs %d of his garrison, cost per man %.2f)" % (mode, mo, mh, cpm))
        s["amode"] = mode
        s["cpm"], s["men"] = cpm, (mo, mh)
    return s["amode"]


# ---------------------------------------------------------------- claims

def _src(s):
    """Writer name of a state dict: "VIL1", or the module that reuses this code with its own state (FORT1)."""
    return (s or {}).get("src") or SRC


def _place(s):
    return (s or {}).get("place") or "village"


def _may(tac, uid, now, src=SRC):
    try:
        return bool(_acl().may_take(tac, uid, src, now, log=True))
    except Exception:  # noqa
        return True


def _group(tac, s, out, used, uid, name, now, **g):
    g = dict(g, name=_src(s) + " " + name, units=[uid])
    out.append(g)
    used.add(uid)
    try:
        _acl().write(tac, uid, _src(s), name, now)
    except Exception:  # noqa
        pass
    s["mine_now"].add(uid)


def _release_old(tac, s):
    _release_old_u(tac, s, _acl, lambda x: x == _src(s))


def _free(tac, st, used, now, src=SRC):
    return [u for u in tac.own(st) if u["id"] not in used and _may(tac, u["id"], now, src)]


def _threat(tac, his, g):
    import twai_portdef as PD   # PORTDEF fix 14.12.: his ships count for the beach gaps (switch PD.PORTDEF_GAP_ON)
    return sum(_power(tac, e) / max(30.0, _d(_pos(e), g["pt"])) for e in his) + PD.gap_bonus(tac, g)


def _nearest(u, foes, near=None, within=1e9):
    p = near or _pos(u)
    c = [e for e in foes if _d(_pos(e), p) <= within]
    return min(c, key=lambda e: _d(_pos(e), p)) if c else None


from twai_unitq import unit_range as _range


def _shoot_or_stand(tac, s, out, used, u, spot, face, foes, name, now, place=None, keep=False, prefer=()):
    """A missile unit shoots the nearest enemy in range of its spot, else walks to its spot. Fix 07.12. (critic L1,
    the executor's keep_range retreat carried it past the old 25 m leash and the next tick walked it back: 10 changes
    in 10 s): hysteresis, a shooting unit walks back only beyond VIL1_LEASH_OUT_M of its spot, a walking unit starts
    to shoot only within VIL1_LEASH_IN_M (switch VIL1_LEASH_ON; off: the old 25 m both ways).
    Round 2 (VIL4e square missiles only): place = the move's shape (H1, a free single point; default line); keep (L0)
    keeps last tick's target while it stands within VIL4B_KEEP_K x range of the unit or of its spot."""
    wo = _vhi().order(s, u, spot, tac)   # VILH1: a unit on its wall spot (zone, then keep: it shoots at will), on its way the zone order
    if wo is not None:
        _group(tac, s, out, used, u["id"], name + " wall", now, **wo)
        return
    keep = keep or _vhi().keeps(s, u["id"])   # VILH1: wall archers keep the target (the rim is 45 to 70 m from the street)
    rng = _range(tac, u)
    km = s.setdefault("sqkeep", {})
    e = next((x for x in foes if x["id"] == km.get(u["id"]) and min(_d(_pos(x), _pos(u)), _d(_pos(x), spot))
              <= rng * VIL4B_KEEP_K), None) if keep else None
    pe = _nearest(u, [x for x in prefer if _d(_pos(x), spot) <= rng * 0.95], near=spot) if prefer else None   # VIL7: chasers first
    e = pe or e or _nearest(u, foes, near=spot, within=rng * 0.95)
    sh = s.setdefault("leash", set())
    lim = (VIL1_LEASH_OUT_M if u["id"] in sh else VIL1_LEASH_IN_M) if VIL1_LEASH_ON else 25.0
    if e is None or _d(_pos(u), spot) >= lim:
        sh.discard(u["id"])
    else:
        sh.add(u["id"])
    if e is not None and _d(_pos(u), spot) < lim:
        km[u["id"]] = e["id"]
        _group(tac, s, out, used, u["id"], name + " shoot", now, task="attack", target=e["id"],
               keep_range_m=_range(tac, u) * 0.8, on_target_lost="halt")
    elif VIL1_MSL_CONTACT_ON and _nearest(u, foes, within=_contact() * 1.4) is not None:
        c = _nearest(u, foes, within=_contact() * 1.4)   # in contact: no walk out of melee, fight the enemy at hand
        km[u["id"]] = c["id"]
        _group(tac, s, out, used, u["id"], name + " contact", now, task="attack", target=c["id"], on_target_lost="halt")
    else:
        km.pop(u["id"], None)
        _group(tac, s, out, used, u["id"], name, now, task="move", to=list(spot), face=list(face),
               run=_d(_pos(u), spot) > 60.0, **(place or {"shape": "line"}))


def _lead(s, g, us, m):
    """VIL4b: (lead foot unit of a gap group, through): the one through the gap nearest the centre, else the one
    nearest the gap point; (None, False) without foot."""
    th = [u for u in us if s["through"].get(u["id"])]
    if th:
        return min(th, key=lambda u: _d(_pos(u), m.plaza)), True
    if us:
        return min(us, key=lambda u: _d(_pos(u), g["pt"])), False
    return None, False


def _follow_shoot(tac, s, out, used, u, g, us, m, foes, k, now):
    """VIL4b: missile unit u of the gap g (foot us, k-th missile there) shoots the nearest visible enemy in its own
    range, else follows the lead foot of its gap (a free single point, never shifted)."""
    uid, rng = u["id"], _range(tac, u)
    mem = s.setdefault("vil4b", {})
    e = next((x for x in foes if x["id"] == mem.get(uid) and _d(_pos(x), _pos(u)) <= rng * VIL4B_KEEP_K), None)
    e = e or _nearest(u, foes, within=rng * VIL4B_SHOOT_K)
    if e is not None:
        if mem.get(uid) != e["id"]:
            tac.log("VIL4b: %s shoots %s (%d m, range %d m)" % (uid, e["id"], round(_d(_pos(e), _pos(u))), round(rng)))
        mem[uid] = e["id"]
        _group(tac, s, out, used, uid, "missiles %s shoot" % uid, now, task="attack", target=e["id"],
               keep_range_m=rng * 0.8, on_target_lost="halt")
        return
    mem.pop(uid, None)
    lead, through = _lead(s, g, us, m)
    back = VIL4B_BACK_M + k * VIL1_STAGE_STEP_M
    if not s["go"] or lead is None:      # behind the stage column of its gap
        spot = _add(g["pt"], g["out"], _stage_m(s, g["name"]) + (len(us) + k) * VIL1_STAGE_STEP_M)
        spot = VF.wait_spot(tac, s, u, g, us, spot, _add(g["pt"], g["out"], _stage_m(s, g["name"])))   # VIL4b fix 15.12.: not alone ahead of its foot
    elif through and _d(_pos(lead), g["pt"]) > back:   # inside the street, behind the lead on its way in
        lp = _pos(lead)
        spot = _add(lp, _norm(g["pt"][0] - lp[0], g["pt"][1] - lp[1]), back)
    elif through:                        # the lead just passed the gap: behind the gap point
        spot = _add(g["pt"], g["out"], back - _d(_pos(lead), g["pt"]))
    else:
        spot = _add(_pos(lead), g["out"], back)
    face = _pos(lead) if lead is not None else g["pt"]
    _group(tac, s, out, used, uid, "missiles %s" % uid, now, task="move", to=list(spot), face=list(face),
           run=_d(_pos(u), spot) > 60.0, **_pt(uid, spot))


# ---------------------------------------------------------------- defence (old D2, settlement.10 and .11)

def _field_out(tac, st, s, m, his):
    """settlement.11: no VIL1 group; an anchor inside the ring goes in front of the houses towards the enemy."""
    hc = _mean(_pos(e) for e in his)
    if hc is None:
        return
    v = _norm(hc[0] - m.plaza[0], hc[1] - m.plaza[1])
    fp = _add(m.plaza, v, (m.ring_r or 100.0) + VIL1_FIELD_OUT_M)
    _say(tac, s, "field", "VIL1: mass advantage (power %.2f >= %.1f, common.10): fight in the open in front of the "
         "houses (settlement.11), the field step leads" % (s.get("ratio", 0), VIL1_FIELD_RATIO))
    a = getattr(tac, "anchor", None)
    if not s["anchor_moved"] and a is not None and (m.is_inside(*a) or _d(a, m.plaza) < (m.ring_r or 0)):
        s["anchor_moved"] = True
        tac.anchor, tac.face = (fp[0], fp[1]), (hc[0], hc[1])
        tac.log("VIL1: anchor (%d, %d) inside the houses moved in front of them to (%d, %d)" % (
            round(a[0]), round(a[1]), round(fp[0]), round(fp[1])))


def assign_holders(tac, st, gaps, units, s=None):
    """settlement.10 holder order: {gap name: [uid, ...]} and the spare/rest lists. gaps ranked by threat first.
    s (VIL6): VIL1's state, else the old deal."""
    his = _his(st)
    ranked = sorted(gaps, key=lambda g: -_threat(tac, his, g))
    hold = sorted([u for u in units if holder_rank(tac, u) is not None],
                  key=lambda u: (holder_rank(tac, u), -_power(tac, u), u["id"]))
    other_foot = [u for u in units if holder_rank(tac, u) is None and not _is_cav(tac, u) and not _is_general(tac, u)
                  and _role(tac, u) not in MISSILE_FOOT and _role(tac, u) not in ("artillery", "elephant", "chariot")]
    spare = []
    if not other_foot and len(hold) > 1:
        spare = [hold.pop()]          # common.10: a spare unit for help now and then
    r6 = _vt6().deal(tac, st, gaps, units, hold, spare, s)   # VIL6 (VIL1 only, switch VIL6_ON): hot gaps, walk fit, watchers
    if r6 is not None:
        return r6
    plan = {g["name"]: [] for g in ranked}
    for g in ranked:
        if hold:
            plan[g["name"]].append(hold.pop(0))
    for i, g in enumerate(ranked):
        if hold and holder_rank(tac, hold[0]) <= 1 and (g["width"] > VIL1_ONE_UNIT_M or i == 0):
            plan[g["name"]].append(hold.pop(0))
    return ranked, plan, spare + hold


def gap_fight(u, g, foes):
    """VIL1's gap fight: the enemy within 1.4 x CONTACT of the holder u and within VIL1_FIGHT_M of the gap g, or None."""
    cm = _contact()
    return next((e for e in foes if _d(_pos(e), _pos(u)) < cm * 1.4 and _d(_pos(e), g["pt"]) <= VIL1_FIGHT_M), None)


def inside_foes(m, foes, tac=None):
    """VIL1's enemies inside: inside the village ring and farther than VIL1_FIGHT_M from every gap point. VIL6b (tac given):
    not those between a gap and its street block."""
    vw = sys.modules.get("twai_vilway") or __import__("twai_vilway")   # VIL6b: not those between a gap and its street block
    return [e for e in foes if m.is_inside(*_pos(e)) and min(_d(_pos(e), g["pt"]) for g in m.gaps) > VIL1_FIGHT_M
            and not (tac is not None and (vw.before_pick(tac, m, e) or _v8().before(tac, m, e)))]   # VIL8: or its inner spot


def _holder_plan(tac, st, s, m, free, foes=()):
    """The gap holders, fixed once (no back and forth when he moves): (ranked gaps, {gap: [free holders]}, the free
    holder units left over). A gap whose holders all fell or ran gets the best free holder of the rest (the spare).
    Fix 07.12. (critic M1): never a spare in contact (an enemy of foes within 1.4 x CONTACT): the gap waits."""
    rank = lambda u: (holder_rank(tac, u), -_power(tac, u), u["id"])
    hp = s.get("hplan")
    if hp is None:
        ranked, plan, _rest = assign_holders(tac, st, m.gaps, free, s)
        ranked, plan, _rest = _v8().seal(tac, st, s, m, ranked, plan, _rest)   # VIL8: a narrower spot inside or more holders
        hp = s["hplan"] = {"ranked": [g["name"] for g in ranked], "lost": set(),
                           "plan": {k: [u["id"] for u in v] for k, v in plan.items()}}
    else:
        _vt6().recheck(tac, st, s, m, hp, free, foes)   # VIL6: a quiet gap that turns hot gets a holder
        _v8().recheck(tac, st, s, m, hp, free, foes)   # VIL8: ... and is sealed like the first deal
        live = {u["id"] for u in st["units"] if u.get("side") == "A" and _alive(u)}
        for k in hp["ranked"]:
            had = hp["plan"][k]
            hp["plan"][k] = [x for x in had if x in live]
            if had and not hp["plan"][k]:
                hp["lost"].add(k)
                _vt6().fell(tac, s, k, st.get("tick") or 0)   # VIL7: a hot block fell (the VIL4e city.7 trigger)
        planned = {x for v in hp["plan"].values() for x in v}
        spare = sorted([u for u in free if u["id"] not in planned and holder_rank(tac, u) is not None
                        and _nearest(u, foes, within=_contact() * 1.4) is None], key=rank)   # M1: not out of melee
        done = _vsq().passed_gaps(tac, s, m, foes)   # round 2 H3: no refill of a gap his foot already passed
        for k in [k for k in hp["ranked"] if k in hp["lost"]]:
            if spare and k in done:
                _say(tac, s, "passed " + k, "%s: the %s is passed (his foot is inside), the spare stays in the "
                     "reserve" % (_src(s), k))
            elif spare:
                u = spare.pop(0)
                hp["plan"][k].append(u["id"])
                hp["lost"].discard(k)
                tac.log("%s: the holders of the %s are gone, %s (%s) takes the gap" % (
                    _src(s), k, u["id"], HOLDER_WORD[holder_rank(tac, u)]))
    by_id = {u["id"]: u for u in free}
    gl = {g["name"]: g for g in m.gaps}
    gl.update((s.get("vil6") or {}).get("pseudo") or {})   # VIL6b: the street blocks are posts too
    gl.update(_v8().posts(s))   # VIL8: a moved (inner spot) or widened post under the gap's name
    planned = {x for v in hp["plan"].values() for x in v}
    ranked = [gl[k] for k in hp["ranked"] if k in gl]
    plan = {g["name"]: [by_id[x] for x in hp["plan"][g["name"]] if x in by_id] for g in ranked}
    rest = sorted([u for u in free if u["id"] not in planned and holder_rank(tac, u) is not None], key=rank)
    return ranked, plan, rest


def _defend(tac, st, s, m, foes, used, now):
    his = _his(st)
    if defence_mode(tac, st, s) == "field":
        _field_out(tac, st, s, m, his)
        return []
    out = []
    free = _free(tac, st, used, now)
    sq = _vsq().groups(tac, st, s, m, foes, used, now, free)   # VIL4e: too few holders: the square's street entries
    if sq is not None:
        return sq
    ranked, plan, rest = _holder_plan(tac, st, s, m, free, foes)
    if "hold" not in s["said"]:
        ok, why = hold_check(tac, st, m.gaps, _vt6().hot_units(tac, s, plan))   # VIL6: the holders of the hot posts
        _say(tac, s, "hold", "VIL1: village defence, power %.2f < %.1f (common.10): stay and block the gaps; hold "
             "check %s (%s)" % (s.get("ratio", 0), VIL1_FIELD_RATIO, "yes" if ok else "no", why))
        _say(tac, s, "plan", "VIL1: gap holders " + "; ".join(
            "%s %d m: %s" % (g["name"], round(g["width"]), ", ".join(
                "%s (%s)" % (u["id"], HOLDER_WORD[holder_rank(tac, u)] if holder_rank(tac, u) is not None else "missiles")
                for u in plan[g["name"]]) or "open")
            for g in ranked))
    cm = _contact()
    top = ranked[0] if ranked else None
    by = {g["name"]: g for g in ranked}
    fighting = {}
    for name, us in plan.items():
        g = by[name]
        face = _add(g["pt"], g["out"], 60.0)
        for k, u in enumerate(us):
            spot = holder_spot(g, k, len(us))   # VIL7: one behind the other in a narrow street block
            e = gap_fight(u, g, foes)
            if e is not None:
                fighting.setdefault(name, []).append(e)
                hb = _spr().hold(tac, st, u, e, spot, "gap") if _src(s) == SRC else None   # SPR1: VIL1 only (not FORT1)
                if hb is not None:   # SPR1: a spear gap holder holds its spot facing e, no charge
                    _group(tac, s, out, used, u["id"], "hold %s %s" % (name, u["id"]), now, **hb)
                    continue
                _group(tac, s, out, used, u["id"], "hold %s %s fight" % (name, u["id"]), now, task="attack",
                       target=e["id"], on_target_lost="halt")
            else:
                _group(tac, s, out, used, u["id"], "hold %s %s" % (name, u["id"]), now, task="move", to=list(spot),
                       face=list(face), shape="line", run=_d(_pos(u), spot) > 60.0)
    if top is None:
        return out
    centre = m.plaza
    rpt = _add(centre, (top["pt"][0] - centre[0], top["pt"][1] - centre[1]), VIL1_RESERVE_SHARE)
    inside = inside_foes(m, foes, tac)
    helped = set()
    left, gens = [], []
    bb_ref = by[max(fighting, key=lambda n: len(fighting[n]))] if fighting and VIL7_BEHIND_ON else top   # VIL7 Q3: the fight
    for u in rest + [u for u in free if u["id"] not in used and holder_rank(tac, u) is None]:
        if u["id"] in used:
            continue
        r = _role(tac, u)
        if _is_general(tac, u):
            gens.append(u)
        elif r in MISSILE_FOOT:
            left.append(("m", u))
        elif r in RIDERS and _is_cav(tac, u):
            left.append(("c", u))
        elif not _is_cav(tac, u) and r not in ("artillery", "elephant", "chariot"):
            left.append(("f", u))
    for u in gens:   # VIL7 Q3: the general one block behind the fight (behind the missiles), else the centre
        gp = general_spot(tac, st, s, m, u, bb_ref, sum(1 for k_, _u in left if k_ == "m"), foes) or centre
        _group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move", to=list(gp),
               face=list(top["pt"]), shape="line", run=_d(_pos(u), gp) > 80.0)
    mi = 0
    for kind, u in left:
        if kind == "m":
            g = bb_ref if VIL7_BEHIND_ON else ranked[min(mi % 2, len(ranked) - 1)]
            spot = missile_spot(tac, s, m, g, mi, foes, u=u, now=now)   # VIL7: one function (VILH1: with the unit)
            mi += 1
            _shoot_or_stand(tac, s, out, used, u, spot, _add(g["pt"], g["out"], 60.0), foes,
                            "missiles %s %s" % (g["name"], u["id"]), now)
            continue
        ins_u = react(u, inside)   # VIL7 Q4: only what is within VIL1_NEAR_FOE_M of the reserve unit
        e = _nearest(u, ins_u)
        if e is None and kind == "f":
            for name, es in fighting.items():
                hm = sum(STR1M.ratio_power(tac, x) for x in plan[name])
                es_r = react(u, es)
                em = sum(STR1M.ratio_power(tac, x) for x in es)
                if name not in helped and em > hm and es_r:
                    helped.add(name)
                    e = min(es_r, key=lambda x: _d(_pos(x), _pos(u)))
                    break
        if e is not None and kind == "c" and not _vc().rider_go(tac, st, u, e, foes):   # VIL3: force check, else waits
            e = None
        how, v5 = ("rear" if kind == "c" else None), sys.modules.get("twai_vil5") or __import__("twai_vil5")
        if v5.keep_on():   # VIL5 fix 08.12.: OS1 judges the target here once, the pick is kept (no attack/hold flips)
            e, how = v5.reserve_pick(tac, st, s, u, e, ins_u, foes, how, lambda x, u=u, k=kind: k != "c" or
                                     _vc().rider_go(tac, st, u, x, foes), now)
        if e is not None:
            extra = dict({"attack_from": how} if how else {}, **({"vil5_kept": True} if v5.keep_on() else {}))
            _group(tac, s, out, used, u["id"], "%s %s on %s" % ("riders" if kind == "c" else "reserve", u["id"],
                                                                 e["id"]), now, task="attack", target=e["id"],
                   on_target_lost="halt", **extra)
        else:
            rp = _cd().rider_slot(tac, st, m, u, rpt) if kind == "c" else rpt   # SN3a fix 17.12.: a rider waits off the plateau behind own plugs
            _group(tac, s, out, used, u["id"], "%s %s" % ("riders" if kind == "c" else "reserve", u["id"]), now,
                   task="move", to=list(rp), face=list(top["pt"]), shape="line", run=_d(_pos(u), rp) > 80.0)
    return out


# ---------------------------------------------------------------- attack (old D3, settlement.10 and .6)

def _attack_plan(tac, st, s, m, his, foot):
    """Which foot goes through which gap, fixed once (no swing when he moves): (gaps, {gap: [free foot]}, all gaps by
    distance). Mass: every gap one unit, the nearest gaps first, the rest round robin. Quality: all through the gap
    with the fewest of his men. A foot unit not in the plan (freed later) joins the main gap."""
    attack_mode(tac, st, s)   # VIL4d: a new mode before the go drops the old plan first
    ap = s.get("aplan")
    if VF.maybe_big(tac, s, ap, len(foot)):   # VIL4d fix 15.12.: late units made the foot a big mass: the mass plan again (once)
        ap = None
    if ap is None:
        bg = None
        tac.__dict__.pop("_vil_hold", None)   # VIL4d fix 14.12.: the holder shares are those of this plan only
        mc = _mean(_pos(u) for u in foot)
        near = sorted(m.gaps, key=lambda g: _d(_add(g["pt"], g["out"], VIL1_STAGE_M), mc))
        want = None
        md = attack_mode(tac, st, s)
        if md in ("attrition", "withdraw"):   # VIL4d fix: one gap, the least of his known stats power near it
            gs = [VA.gap(tac, his, near, mc)]
        elif md == "quality":
            gs = [min(near, key=lambda g: (sum(e["men"] for e in his if _d(_pos(e), g["pt"]) <= VIL1_QUIET_M),
                                           _d(g["pt"], mc)))]
        elif VIL4D_ON and _src(s) == SRC:   # VIL4d: 2 to 3 gaps towards his men, the heaviest on the main gap
            gs, want = _mass_plan(tac, s, m, his, foot, mc)
            bg = VF.big(len(foot))
        else:
            gs = near[:len(foot)]
        if want is None:
            want = {g["name"]: [] for g in gs}
            pool = list(foot)
            for g in gs:            # every gap one unit, the nearest
                if pool:
                    u = min(pool, key=lambda u: _d(_pos(u), g["pt"]))
                    pool.remove(u)
                    want[g["name"]].append(u["id"])
            for k, u in enumerate(pool):          # the rest round robin, nearest gaps first
                want[gs[k % len(gs)]["name"]].append(u["id"])
        ap = s["aplan"] = {"gaps": [g["name"] for g in gs], "near": [g["name"] for g in near], "want": want, "big": bg}
    planned = {x for v in ap["want"].values() for x in v}
    by_id = {u["id"]: u for u in foot}
    gl = {g["name"]: g for g in m.gaps}
    for u in foot:
        if u["id"] not in planned:   # VIL4d fix 15.12.: the gap with the lowest own power vs his holders (VF), else the main gap
            ap["want"][VF.late_gap(tac, s, ap, by_id, gl, his, u, m) or ap["gaps"][0]].append(u["id"])
    VF.stuck(tac, st, s, ap, by_id, gl, his, m)   # VIL4d fix 15.12. c/d (session 20261215_193043): a unit that cannot reach its way is dealt again (not the PA1 queue)
    gs = [gl[k] for k in ap["gaps"]]
    want = {k: [by_id[x] for x in ap["want"][k] if x in by_id] for k in ap["gaps"]}
    return gs, want, [gl[k] for k in ap["near"]]


def _way_m(m, hc):
    """VIL4d: {gap name: metres from the gap to his centre hc} over the street net (SB2's search, twai_chokepick),
    straight line for a gap the net does not reach."""
    lb = {}
    try:
        CP = sys.modules.get("twai_chokepick") or __import__("twai_chokepick")
        n = m.node_at(hc[0], hc[1], near_m=80.0)
        lb = CP._to_target(CP._adj(m), n) if n is not None else {}
    except Exception:  # noqa
        lb = {}
    out = {}
    for g in m.gaps:
        ds = [lb[i] for i in g["nodes"] if i in lb]
        out[g["name"]] = min(ds) if ds else _d(g["pt"], hc)
    return out


def _mass_plan(tac, s, m, his, foot, mc):
    """VIL4d: (gaps, {gap: [uid]}) of a mass attack: 2 to 3 gaps whose ways lead to his known foot, from several
    sides, at least VIL4D_PER_GAP units each, the heaviest dealt first (main gap first). Sets s["stage_m"] (arrival
    match) and s["wait_s"] (the go waits for the side groups)."""
    hf = [e for e in his if not _is_cav(tac, e)] or his
    hc = _mean(_pos(e) for e in hf) or m.plaza
    wm = _way_m(m, hc)
    app = {g["name"]: _d(_add(g["pt"], g["out"], VIL1_STAGE_M), mc) for g in m.gaps}
    weak = VA.VIL4D_WEAK_ON and _vs().SN_VIL_ON   # (SN_VIL_ON off: no holder term at all, as vil_hold_m)
    hold = (lambda g: VA.weak_cost(tac, s, hf, g, VIL1_QUIET_M)) if weak else (
        lambda g: _vs().vil_hold_m(hf, g, lambda e: _power(tac, e), VIL1_QUIET_M))   # VIL4d fix 14.12.: weak gaps first
    ranked = sorted(m.gaps, key=lambda g: (wm[g["name"]] + VIL4D_APPROACH_K * app[g["name"]] + hold(g), g["name"]))
    # SN fix 09.12.: his holders by stats count (VIL4d fix 14.12.: melee power on the same scale as the way, missile less)
    n = max(1, min(VIL4D_GAPS_MAX, len(foot) // VIL4D_PER_GAP, len(ranked)))
    n4 = VF.gaps_max(n, VIL4D_GAPS_MAX, len(foot), len(ranked))   # VIL4d fix 15.12.: a big mass may add a 4th gap on a free side
    gs = [ranked[0]]
    lim = max(wm[gs[0]["name"]] * VIL4D_WAY_K, wm[gs[0]["name"]] + VIL4D_WAY_ADD_M)
    bear = lambda g: math.degrees(math.atan2(g["pt"][0] - hc[0], g["pt"][1] - hc[1]))
    for sep in (VIL4D_SIDE_DEG, 0.0):   # other sides first, then any gap with a short way
        for g in ranked[1:]:
            if len(gs) < (n4 if sep else n) and g not in gs and wm[g["name"]] <= lim and all(
                    abs((bear(g) - bear(x) + 180.0) % 360.0 - 180.0) >= sep for x in gs):
                gs.append(g)
    heavy = sorted(foot, key=lambda u: (0 if holder_rank(tac, u) <= 1 else 1, -_power(tac, u), u["id"]))
    by = {u["id"]: u for u in foot}
    sp = (lambda u: _speed(tac, u)) if VIL4G_SPEED_ON else (lambda u: VIL4D_WALK_MPS)   # VIL4g fix: its own speed

    def redo(gl):   # stage match and deal for the gap list gl (VIL4d fix: again after a gap lost its group)
        dmax = max(wm[g["name"]] for g in gl)
        s["stage_m"] = {g["name"]: VIL1_STAGE_M + min(VIL4D_STAGE_ADD_MAX_M, dmax - wm[g["name"]]) for g in gl}
        w = _deal(tac, s, m, gl, heavy) if VIL4G_DEAL_ON else None   # VIL4g fix: by the walk from where each stands
        if w is None:
            w = {g["name"]: [] for g in gl}
            for i, u in enumerate(heavy):
                w[gl[i % len(gl)]["name"]].append(u["id"])
        return w
    eta = lambda x, g: _walk_way(m, _pos(by[x]), g, _stage_m(s, g["name"])) / sp(by[x])
    side_keep = (lambda g, gl: VF.VIL4D_SIDE_KEEP_ON and VF.big(len(foot)) and all(   # VIL4d fix 15.12.: a lone side stays
        abs((bear(g) - bear(x) + 180.0) % 360.0 - 180.0) >= VIL4D_SIDE_DEG for x in gl if x is not g))
    gs, want = VAR.prune(tac, gs, redo, eta, keep=side_keep)   # VIL4d fix 09.12.: no group for a gap that arrives much later (switch there)
    far = max([_d(_pos(by[x]), _add(g["pt"], g["out"], s["stage_m"][g["name"]])) / sp(by[x])
               for g in gs for x in want[g["name"]]] or [0.0])
    s["wait_s"] = min(VIL4D_WAIT_MAX_S, max(VIL1_STAGE_WAIT_S, far + 15.0))
    tac.log("VIL4d: mass on %d gap%s towards his foot at (%d, %d), men %d vs %d of his garrison: %s; go wait %d s" % (
        len(gs), "s" if len(gs) > 1 else "", round(hc[0]), round(hc[1]), s["men"][0], s["men"][1], "; ".join(
            "%s%s (way %d m, stage %d m): %s" % (g["name"], " main" if k == 0 else "", round(wm[g["name"]]),
                                                 round(s["stage_m"][g["name"]]), ", ".join(
                "%s (%s)" % (x, HOLDER_WORD[holder_rank(tac, by[x])]) for x in want[g["name"]]))
            for k, g in enumerate(gs)), round(s["wait_s"])))
    hd = (s.get("va") or {}).get("hold") if weak else None
    if hd:   # VIL4d fix 14.12.: the holder shares behind the ranking (his foot's stats power on each gap, missile at a quarter)
        tac.log("VIL4d: gap holders by stats (weak gaps first): " + "; ".join(
            "%s %.2f" % (g["name"], hd.get(g["name"], 0.0)) for g in ranked))
    return gs, want


def _speed(tac, u):
    """VIL4g fix: march speed m/s of u for the go wait: json speed_run (stage moves over 80 m run), else speed_walk,
    else VIL4D_WALK_MPS."""
    try:
        r = tac.db.get(u.get("type")) or {}
        v = float(r.get("speed_run") or r.get("speed_walk") or 0.0)
    except Exception:  # noqa
        v = 0.0
    return v if v > 0.3 else VIL4D_WALK_MPS


def _vwalk_mps(tac, u):
    """VIL4d fix 09.12.: walk speed m/s of u (json speed_walk), else 0 (no pacing for it)."""
    try:
        return float((tac.db.get(u.get("type")) or {}).get("speed_walk") or 0.0)
    except Exception:  # noqa
        return 0.0


def _clear(m, a, b, step=10.0):
    """VIL4g fix: the straight line a-b stays outside the village ring (checked every step metres)."""
    n = max(1, int(_d(a, b) / step))
    return not any(m.is_inside(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n))


def react(u, foes):
    """VIL7 (VIL7_RESERVE_ON, owner Q4): the enemies a reserve unit may react to: within VIL1_NEAR_FOE_M of it (the city's
    SIEGE_RESERVE_REACT_M). Switch off: all of them."""
    return [e for e in foes if _d(_pos(e), _pos(u)) <= VIL1_NEAR_FOE_M] if VIL7_RESERVE_ON else foes


def holder_spot(g, k, n):
    """The spot of holder k of n at post g (a gap or a VIL6b street block / the VIL7 middle line). VIL7 (owner 17.12.): on a
    pseudo post narrower than 2 x VIL1_ONE_UNIT_M the holders stand one behind the other along the street axis
    (VIL7_DEPTH_M steps, the first at the post), else side by side as before (VIL6B_ON off: always side by side).
    VIL8: a moved or widened post spreads its holders evenly across its seal width (twai_vilseal.spot)."""
    if g.get("vil8"):
        return _v8().spot(g, k, n)
    spot0 = _add(g["pt"], g["out"], -VIL1_HOLD_IN_M)
    if n > 1 and g.get("pseudo") and g["width"] < 2 * VIL1_ONE_UNIT_M and _vt6()._VW().VIL6B_ON:
        return _add(spot0, g["out"], -VIL7_DEPTH_M * k)
    off = 0.0 if n == 1 else (-1 if k == 0 else 1) * min(g["width"] / 4.0, 20.0)
    return _add(spot0, (g["out"][1], -g["out"][0]), off)


def _bb(name, default):
    """A constant of the walled defence's "behind the next blockade" rule (twai_tactics SIEGE_BB_*), read lazily."""
    t = sys.modules.get("twai_tactics")
    return getattr(t, name, default) if t is not None else default


def behind_point(tac, m, pt, d, foes, clear_m):
    """VIL7 (Q3): the point d metres behind pt on the street way to the plaza (twai_streets.path; straight when pt is off the
    net), at least clear_m from every enemy of foes (farther on when one is too near), the plaza at the end. The village
    version of Tactician.behind_block (Z13z11f), which needs the siege map grid a village model has not."""
    import twai_streets as STR
    try:
        import twai_streetcav as SC
        import twai_chokepick as CP
        n0 = _vsq()._shr()._sq_node(tac, m)
        k, src = SC._src(m, pt)
        r = STR.path(m, src, n0) if (n0 is not None and src) else None
        pts = [tuple(pt)] + (CP._poly(m, r[1]) if r else []) + [tuple(m.plaza)]
    except Exception:  # noqa: BLE001
        pts = [tuple(pt), tuple(m.plaza)]
    i0 = min(range(len(pts) - 1), key=lambda i: STR._seg_d(pt, pts[i], pts[i + 1])) if len(pts) > 2 else 0
    pts = [tuple(pt)] + pts[i0 + 1:]
    tot, c = [0.0], pts[0]
    for q in pts[1:]:
        tot.append(tot[-1] + _d(c, q))
        c = q

    def along(x):
        for i in range(1, len(pts)):
            if tot[i] >= x:
                f = (x - tot[i - 1]) / ((tot[i] - tot[i - 1]) or 1.0)
                return (pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f)
        return pts[-1]
    x = d
    while x < tot[-1]:
        p = along(x)
        if all(_d(p, _pos(e)) >= clear_m for e in foes):
            return p
        x += 5.0
    return tuple(m.plaza)


def missile_spot(tac, s, m, g, slot, foes, face=None, u=None, now=None):
    """THE missile unit's spot at post g (a gap, block, line or square entry dict with "pt" or "slot"), slot = 0, 1, 2 ... for
    the units at that post. VIL7 (VIL7_BEHIND_ON, owner Q3): one block behind the fight, the city rule: VIL1_HOLD_IN_M +
    SIEGE_BB_MISSILE_M behind the post along the street to the plaza, the next unit SIEGE_BB_STEP_M further back, at least
    SIEGE_FOE_MIN_M from every enemy. Off: behind the holders along the gap axis, spread sideways, as before.
    EXTENSION POINT (VILH1, twai_vilhigh): a wall or high-ground spot in reach of the street for archers and other missiles
    goes in front of the street spot below (u and now given: the callers use only this function)."""
    pt = g.get("pt") or g["slot"]
    if not VIL7_BEHIND_ON:
        lat = (g["out"][1], -g["out"][0])
        if "slot" in g and "pt" not in g:   # a VIL4e square entry: the old square spot (behind the holder, sideways from the second row)
            return _add(_add(pt, g["out"], -VIL1_MISSILE_BACK_M), lat, (slot - 0.5) * 15.0 if slot >= 1 else 0.0)
        return _add(_add(pt, g["out"], -(VIL1_HOLD_IN_M + VIL1_MISSILE_BACK_M)), lat, (slot // 2) * 15.0)
    if u is not None:   # VILH1: a wall or high-ground spot in reach of the street (None: the street spot below)
        hs = _vhi().spot(tac, s, m, g, foes, u, now)
        if hs is not None:
            return hs
    d = (VIL1_HOLD_IN_M if "slot" not in g else 0.0) + _bb("SIEGE_BB_MISSILE_M", 20.0) + _bb("SIEGE_BB_STEP_M", 15.0) * slot
    return behind_point(tac, m, pt, d, foes, _bb("SIEGE_FOE_MIN_M", 25.0))


def general_spot(tac, st, s, m, g, ref, nmiss, foes):
    """VIL7 (VIL7_BEHIND_ON, owner Q3): the general's spot one block behind the fight: SIEGE_BB_GEN_M (at least behind the
    last missile unit) behind post ref along the street to the plaza, at least SIEGE_BB_GEN_CLEAR_M from every enemy; None
    when the general is busy (a strike, VIL4h's hammer: GA.step_busy) or the rule is off (the old spot, the plaza)."""
    if not VIL7_BEHIND_ON or ref is None:
        return None
    try:
        if (sys.modules.get("twai_genabil") or __import__("twai_genabil")).step_busy(tac):
            return None
        d = max(_bb("SIEGE_BB_GEN_M", 45.0), _bb("SIEGE_BB_MISSILE_M", 20.0) + _bb("SIEGE_BB_STEP_M", 15.0) * nmiss + 10.0)
        return behind_point(tac, m, ref.get("pt") or ref["slot"], d, foes, _bb("SIEGE_BB_GEN_CLEAR_M", 50.0))
    except Exception:  # noqa: BLE001
        return None


def _walk_way(m, p, g, sm):
    """VIL4g fix: metres from p to gap g's staging point (sm out), walked outside the village (the street net covers
    only the inside): straight when the line stays outside the ring, else straight to the best clear staging point of
    another gap and round the ring from there (arc about the square)."""
    to = _add(g["pt"], g["out"], sm)
    if _clear(m, p, to):
        return _d(p, to)
    best = None
    for e in m.gaps:
        se = _add(e["pt"], e["out"], sm)
        if e is g or not _clear(m, p, se):
            continue
        c = m.plaza
        ang = abs((math.atan2(se[1] - c[1], se[0] - c[0]) - math.atan2(to[1] - c[1], to[0] - c[0]) + math.pi)
                  % (2 * math.pi) - math.pi)
        w = _d(p, se) + ang * (_d(se, c) + _d(to, c)) / 2.0
        best = w if best is None else min(best, w)
    return best if best is not None else _d(p, to)


def _deal(tac, s, m, gs, heavy):
    """VIL4g fix: {gap: [uid]} dealt round by round like VIL4d's round robin (one unit per gap and round, heaviest
    first, the very heaviest on the main gap), but inside a round each unit goes where the round's walk (_walk_way) is
    shortest; a walk over VIL4G_DEAL_K x the unit's best gap only when the round needs it."""
    names = [g["name"] for g in gs]
    way = {u["id"]: {g["name"]: _walk_way(m, _pos(u), g, _stage_m(s, g["name"])) for g in gs} for u in heavy}

    def cost(u, k):
        w = way[u["id"]]
        return (1 if w[k] > VIL4G_DEAL_K * max(1.0, min(w.values())) else 0, w[k])
    want = {k: [] for k in names}
    for r in range(0, len(heavy), len(names)):
        rnd, best = heavy[r:r + len(names)], None
        for perm in itertools.permutations(names, len(rnd)):
            if r == 0 and perm[0] != names[0]:
                continue   # the very heaviest stays on the main gap (VIL4d)
            c = [cost(u, k) for u, k in zip(rnd, perm)]
            key = (sum(x[0] for x in c), sum(x[1] for x in c), perm)
            best = key if best is None or key < best else best
        for u, k in zip(rnd, best[2]):
            want[k].append(u["id"])
    rr = sum(way[u["id"]][names[i % len(names)]] for i, u in enumerate(heavy))
    now = sum(way[x][k] for k in names for x in want[k])
    tac.log("VIL4g: gaps dealt by the walk from where each unit stands: %d m in all (round robin by weight %d m)"
            % (round(now), round(rr)))
    return want


def _stage_m(s, name):
    """Staging distance of a gap: FORT2 (twai_fort2.attack_prep) puts it out of tower range, else VIL1_STAGE_M."""
    return (s.get("stage_m") or {}).get(name, VIL1_STAGE_M)


def _pt(uid, p):
    """VIL4a: the shape of a one-unit attack move to p: a free single point (resolve_overlaps skips it), else column."""
    if VIL4A_ON:
        return {"shape": "free", "positions": [{"unit": uid, "x": float(p[0]), "z": float(p[1])}]}
    return {"shape": "column"}


def _free_pt(uid, p):
    """VIL4g: a free single point for the attack's general and lurking riders (VIL4a's shape), else the old line."""
    return _pt(uid, p) if VIL4G_FREE_ON and VIL4A_ON else {"shape": "line"}


def _lurk(g, k):
    """VIL4g: the k-th lurking rider's point: VIL1_LURK_M outside gap g as before, VIL4G_RIDER_GAP_M x (k // 2 + 1)
    beside the gap axis, right and left in turn (the stage column stands on the axis)."""
    lat = (g["out"][1], -g["out"][0])
    return _add(_add(g["pt"], g["out"], VIL1_LURK_M), lat, (k // 2 + 1) * (1 if k % 2 == 0 else -1) * VIL4G_RIDER_GAP_M)


def _prep_hold(tac, s, mode, free, gs, foes, now, go_c, hit):
    """W1.1 (switch VIL4D_PREP_ON): attrition below army power ratio VIL4D_PREP_PR (s["va_pr"], the one twai_vilattr
    computes): the assault waits up to VIL4D_PREP_S s while the missiles fire on the gap holders. The clock starts when
    a missile unit first has a holder in range or when the go would first come. Ends early on contact, without missile
    units, without ammunition or without holders. True: the go must wait. Never raises."""
    try:
        pr = s.get("va_pr")
        p = s.setdefault("vprep", {"t0": None, "end": False})
        if p["end"] or _src(s) != SRC:
            return False
        if mode != "attrition" or pr is None or pr >= VIL4D_PREP_PR:   # not (or no longer) this case
            if p["t0"] is not None:   # the mode or the ratio changed during the preparation: it ends, the go is as before
                p["end"] = True
                tac.log("VIL4D prep: end after %d s, the assault goes (mode or ratio changed)" % (now - p["t0"]))
            return False
        hold = [e for e in foes if any(_d(_pos(e), g["pt"]) <= VIL1_QUIET_M for g in gs)]
        msl = [u for u in free if _role(tac, u) in MISSILE_FOOT]
        arm = [u for u in msl if u.get("ammo") is None or u["ammo"] > 0]
        why = "contact" if hit else ("no missile units" if not msl else (
            "no ammunition" if not arm else ("no gap holders" if not hold else None)))
        if why is None and p["t0"] is None and not (go_c or any(
                _nearest(u, hold, within=_range(tac, u) * VIL4B_SHOOT_K) for u in arm)):
            return False   # the clock has not started: no holder in range, the go not yet due
        if why is None and p["t0"] is None:
            p["t0"] = now
            tac.log("VIL4D prep: start, army power ratio %.2f, %d missile units on %d gap holders, up to %d s" % (
                pr, len(arm), len(hold), VIL4D_PREP_S))
        if why is None and now - p["t0"] >= VIL4D_PREP_S:
            why = "%d s passed" % VIL4D_PREP_S
        if why is not None:
            if p["t0"] is not None:   # one end line per battle
                p["end"] = True
                tac.log("VIL4D prep: end after %d s, the assault goes (%s)" % (now - p["t0"], why))
            return False
        return go_c
    except Exception as ex:   # never raises
        tac.log("VIL4D prep error: %s: %s" % (type(ex).__name__, ex))
        return False


def _prep_shoot(tac, s, out, used, u, gs, foes, now):
    """W1.1: during the preparation a missile unit is tasked on the nearest gap holder (it walks into its own range).
    True when the order is given. Never raises."""
    try:
        p = s.get("vprep")
        if not (VIL4D_PREP_ON and p and p["t0"] is not None and not p["end"]) or s["go"]:
            return False
        if u.get("ammo") is not None and u["ammo"] <= 0:
            return False
        e = _nearest(u, [x for x in foes if any(_d(_pos(x), g["pt"]) <= VIL1_QUIET_M for g in gs)])
        if e is None:
            return False
        _group(tac, s, out, used, u["id"], "missiles %s prep shoot" % u["id"], now, task="attack", target=e["id"],
               keep_range_m=_range(tac, u) * 0.8, on_target_lost="halt")
        return True
    except Exception as ex:
        tac.log("VIL4D prep error: %s: %s" % (type(ex).__name__, ex))
        return False


def _attack(tac, st, s, m, foes, used, now):
    his = _his(st)
    hf = [e for e in his if not _is_cav(tac, e)]
    share = (sum(1 for e in hf if VO.in_village(m, _pos(e))) / float(len(hf))) if hf else (   # VILO1: gaps count
        1.0 if s.get("early") is True else 0.0)   # VIL1 fix 09.12.: early approach, none known: he holds the village
    w, pl = _src(s), _place(s)
    if VA.withdraw_now(tac, st, s):   # VIL4d fix: the village attack is given up (the hopeless path)
        return VA.withdraw(tac, st, s, foes, used)
    if s["open"] and share >= VIL1_INSIDE_SHARE + 0.1:
        s["open"] = False
        tac.log("%s: he is back in the %s (%.0f %% of his foot), the gap attack leads again" % (w, pl, 100 * share))
    elif not s["open"] and share < VIL1_INSIDE_SHARE and not s.get("forced"):
        s.pop("vo_clock", None)
        s["open"] = True
        tac.log("%s: only %.0f %% of his foot in the %s, he came out: the field step leads" % (w, 100 * share, pl))
        VO.reanchor(tac, [_pos(u) for u in tac.own(st) if holder_rank(tac, u) is not None], [_pos(e) for e in hf])
    if s["open"] and not VO.must_attack(tac, s, [_pos(u) for u in tac.own(st) if holder_rank(tac, u) is not None],
                                       [_pos(e) for e in foes], _contact() * 1.4, now):
        return []
    free = _free(tac, st, used, now, w)
    foot = sorted([u for u in free if holder_rank(tac, u) is not None], key=lambda u: (-_power(tac, u), u["id"]))
    if not foot:
        return []
    gs, want, near = _attack_plan(tac, st, s, m, his, foot)
    mode = attack_mode(tac, st, s)
    out = []
    _say(tac, s, "amode", "%s: %s attack by %s (cost per man %.2f, men %d vs %d): %s" % (
        w, pl, mode, s.get("cpm", 0), s["men"][0], s["men"][1],
        "mass on %d gaps at once" % len(gs) if mode == "mass" else VA.mode_text(mode, gs[0]["name"])))   # VIL4d fix text
    cm = _contact()
    _vsc().pin_tick(tac, st, foes)   # SCV1 fix 15.12.: the live pin clock runs every village tick
    by = {g["name"]: g for g in gs}
    if s["t0"] is None or VP.hold_go(tac, s, gs, want, now):   # VIL1 fix 09.12.: no go clock on the early march
        s["t0"] = now
    tmax = None
    if not s["go"]:
        ready = all(_d(_pos(u), _add(by[n]["pt"], by[n]["out"], _stage_m(s, n) + i * VIL1_STAGE_STEP_M)) <= VIL1_READY_M
                    for n, us in want.items() for i, u in enumerate(us))
        hit = any(_nearest(u, foes, within=cm * 2.0) for u in foot)
        wait = s.get("wait_s") or VIL1_STAGE_WAIT_S   # VIL4d: longer for side groups (mass on several gaps)
        dst = [_d(_pos(u), _add(by[n]["pt"], by[n]["out"], _stage_m(s, n) + i * VIL1_STAGE_STEP_M))
               for n, us in want.items() for i, u in enumerate(us)]
        etas = [x / _speed(tac, u) for x, u in zip(dst, [u for us in want.values() for u in us]) if x > VIL1_READY_M]
        tmax, soon = max(etas or [0.0]), VAR.soon(etas)   # VIL4d fix 09.12.: all arrive within seconds / pace of the fast
        go_c = ready or hit or soon or now - s["t0"] >= wait
        if VIL4D_PREP_ON and _prep_hold(tac, s, mode, free, gs, foes, now, go_c, hit):   # W1.1: missile preparation
            go_c = False
        if not go_c and BG.force(tac, st, s, foes, now, cm * 1.4):   # BLG1: losing men at range without melee: go now
            go_c = True
        if go_c:
            s["go"] = True
            tac.log("%s: all gap groups go at once (%s)" % (w, "all ready" if ready else (
                "contact" if hit else "all arrive within %d s" % VAR.VIL4D_GO_WINDOW_S if soon else "%d s waited" % wait)))
    att, ww = VA.attrition(tac, st, s, m, foes, used, out, now, gs, want, mode)   # VIL4d fix: relief by turns
    walk = att | (_vwalk(tac, st, s, m, foes, used, out, now, ww, free) if s["go"] and w == SRC else set())   # SN fix 09.12.
    sp = VP.spots(tac, st, s, m, gs, want, walk)   # VIL4a fix 09.12.: own column points ({}: the shared ones)
    rc = VR.ctx(tac, s, m, want, foes, now)   # VIL4g fix 15.12.: outside legs and passing held fights (None: switch off)
    for n, us in want.items():
        g = by[n]
        for i, u in enumerate(us):
            uid = u["id"]
            if uid in walk:
                continue
            stage = _add(g["pt"], g["out"], _stage_m(s, n) + i * VIL1_STAGE_STEP_M)
            e = _nearest(u, VR.walk_foes(rc, u, n, g["pt"], foes), within=cm * 1.4)   # VIL4g fix 15.12.: a fight another group holds is passed
            if e is not None:
                _group(tac, s, out, used, uid, "%s %s fight" % (n, uid), now,
                       task="attack", target=e["id"], on_target_lost="nearest")
                continue
            if not s["go"]:
                _group(tac, s, out, used, uid, "%s %s stage" % (n, uid), now, task="move",
                       to=list(stage), face=list(g["pt"]), run=_d(_pos(u), stage) > 80.0 and not VAR.pace(
                           s, uid, _d(_pos(u), stage), _vwalk_mps(tac, u), tmax), **_pt(uid, stage),
                       **VR.wp(rc, u, n, stage, now))   # VIL4d fix 09.12.; VIL4g fix 15.12.: outside legs
                continue
            ins = VIL4A_WP_ON and m.is_inside(*_pos(u))   # round 2 H4: inside the ring = through the gap
            if VIL4G_ON and not ins and not s["through"].get(uid) and _d(_pos(u), g["inner"]) <= VIL1_READY_M:
                ins = True   # VIL4g: at its inner point = through (an inner point may lie outside the ring)
                tac.log("VIL4g: %s at the inner point of the %s: through" % (uid, n))
            if s["through"].get(uid) or _d(_pos(u), g["pt"]) <= VIL1_THROUGH_M or ins:
                s["through"][uid] = True
            if not s["through"].get(uid):
                nowp = s.setdefault("nowp", set())   # H4: latched, so PA1's detours round own units never bring it back
                if VIL4A_WP_ON and _d(_pos(u), g["pt"]) <= VIL4A_WP_M:
                    nowp.add(uid)
                wp = [] if VIL4A_WP_ON and uid in nowp else [list(g["pt"])]
                wp = VR.through_wp(rc, u, n, stage, now, wp)   # VIL4g fix 15.12.: outside legs first
                ip = sp.get(uid, g["inner"])   # VIL4a fix 09.12.
                _group(tac, s, out, used, uid, "%s %s through" % (n, uid), now, task="move",
                       to=list(ip), waypoints=wp, face=list(m.plaza), run=True, **_pt(uid, ip))
                continue
            e = _nearest(u, foes, within=VIL1_NEAR_FOE_M)
            if e is not None:
                _group(tac, s, out, used, uid, "%s %s attack" % (n, uid), now, task="attack",
                       target=e["id"], on_target_lost="nearest", run=True)
            else:
                cp = sp.get(uid, m.plaza)   # VIL4a fix 09.12.
                _group(tac, s, out, used, uid, "%s %s to the centre" % (n, uid), now,
                       task="move", to=list(cp), face=list(m.plaza), run=True, **_pt(uid, cp))
    main = gs[0]
    others = [g for g in near if g is not main] or [main]
    engaged = [e for e in foes if any(_d(_pos(e), _pos(u)) < cm * 1.4 for u in foot)]
    engaged = _vsc().rh_engaged(tac, st, engaged, foes)   # SCV1 fix 12.12.: a rider army's riders see every live enemy
    mi = ri = 0
    rs = VRS.sides(tac, st, s, m, gs, engaged, [u for u in free if _role(tac, u) in RIDERS and _is_cav(tac, u)
                                                and not _is_general(tac, u)], now)   # VIL4d fix 15.12.: riders on 2 sides
    GH.publish_gaps(tac, s, gs, want, now)   # GE4 fix 14.12.: the gap groups of this tick (homes of the generals)
    for u in [u for u in free if u["id"] not in used]:
        r = _role(tac, u)
        if _is_general(tac, u):
            if GH.vil_skip(tac, st, u):   # GE4 fix 14.12.: no VIL1 group or claim, general_groups leads him by his group
                continue
            back = VIL1_STAGE_M if not VIL4G_FREE_ON else (   # VIL4g: behind the main gap's whole stage column
                _stage_m(s, main["name"]) + max(0, len(want.get(main["name"]) or ()) - 1) * VIL1_STAGE_STEP_M)
            rear = _add(main["pt"], main["out"], back + VIL1_REAR_M)
            _group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move", to=list(rear),
                   face=list(main["pt"]), run=_d(_pos(u), rear) > 80.0, **_free_pt(u["id"], rear))   # VIL4g
        elif r in MISSILE_FOOT and VIL4B_ON and w == SRC:   # VIL4b: follow the lead foot of its gap, shoot in range
            g = gs[mi % len(gs)]
            if not (VIL4D_PREP_ON and _prep_shoot(tac, s, out, used, u, gs, foes, now)):   # W1.1: prep fire on holders
                _follow_shoot(tac, s, out, used, u, g, want[g["name"]], m, foes, mi // len(gs), now)
            mi += 1
        elif r in MISSILE_FOOT:
            lat = (main["out"][1], -main["out"][0])
            spot = _add(_add(main["pt"], main["out"], VIL1_STAGE_M + 25.0), lat, (mi - 0.5) * 20.0)
            mi += 1
            _shoot_or_stand(tac, s, out, used, u, spot, main["pt"], foes, "missiles %s" % u["id"], now)
        elif r in RIDERS and _is_cav(tac, u):
            e = _nearest(u, engaged, within=300.0)
            if e is not None and not _vc().rider_go(tac, st, u, e, foes):   # VIL3: force check, else it lurks
                e = None
            if e is not None and w == SRC and _vsc().SCV1_VIL_ON and m.is_inside(*_pos(e)) and not VRS.mouth(
                    tac, st, s, e, gs, now):
                e = None   # SCV1 fix 09.12.: a target inside the ring is reached by the street net once a gap is open
            if e is not None and VRS.strike_no(tac, st, s, u["id"], e, now):
                e = None   # VIL4d fix 15.12.: a spear unit only after the pin gate (live clock), else it waits at its lurk point
            if e is not None:
                _group(tac, s, out, used, u["id"], "riders %s on %s" % (u["id"], e["id"]), now, task="attack",
                       target=e["id"], attack_from="rear", on_target_lost="halt", run=True)
                VRS.strike_start(s, u["id"], e["id"], now)
                VRS.offer_last(tac, st, out, u["id"], now)
            else:
                g, gk = VA.rider_gap(s, gs, others, main), rs.get(u["id"])   # VIL4d fix 14.12.: the weakest held gap first
                g = gk[0] if gk else g   # VIL4d fix 15.12.: its side's gap of the two
                lurk = _add(g["pt"], g["out"], VIL1_LURK_M)
                if VIL4G_FREE_ON:   # VIL4g: beside the stage column of its gap, free points
                    lurk = _lurk(g, gk[1] if gk else ri)
                    ri += 1
                kp = VA.knot(tac, st, s, m, foes, mode, u)   # VIL4d fix 09.12.: attrition: a street knot, no queue
                lurk = kp or lurk
                _group(tac, s, out, used, u["id"], "riders %s lurk" % u["id"], now, task="move", to=list(lurk),
                       face=list(g["pt"] if kp is None else m.plaza), run=_d(_pos(u), lurk) > 80.0,
                       **(_pt(u["id"], lurk) if kp else _free_pt(u["id"], lurk)), **VRS.legs(rc, u, g, lurk, now, kp))
                VRS.offer_last(tac, st, out, u["id"], now)
        elif _role(tac, u) == "elephant" and VA.knot(tac, st, s, m, foes, mode, u):   # VIL4d fix 09.12. (EL2 strikes
            kp = VA.knot(tac, st, s, m, foes, mode, u)                             # run before VIL1)
            _group(tac, s, out, used, u["id"], "elephants %s wait" % u["id"], now, task="move", to=list(kp),
                   face=list(m.plaza), run=_d(_pos(u), kp) > 80.0, **_pt(u["id"], kp))
    return out


# ---------------------------------------------------------------- hook

def groups(tac, st, foes, used):
    """Tactician.step hook (after AM1, before the lines): VIL1 groups; their units join used."""
    if not VIL1_ON or not village(tac):
        return []
    st["vil1"] = True   # PA1 fix 09.12. (regression 0.1.7): a village tick (twai_patharound PA1_DEB_ON acts only here)
    s = state(tac)
    s["mine_now"] = set()
    out = []
    used0 = set(used)
    try:
        if st.get("phase") != "deploy":
            _vr().step(tac, st, s)   # VIL2i: undecided at the battle start: the pick once more on the final positions
            _vm().step(tac, st, s)   # VIL2f: clear house walks drop wrong layouts of a tie (switch in twai_vilmove)
            m = model(tac, st, s)
            st["vil1_model"] = m   # HS1 fix 15.12.: the executor's side and rear points avoid houses (twai_hammerside)
            ghosts = not foes and VIL4C_ON and m is not None and bool(_his(st, tac))   # VIL4c: known, not seen
            if ghosts:
                _say(tac, s, "vil4c", "VIL4c: no enemy in sight, VIL1 keeps its groups on his known units (last seen)")
            early = VP.early(tac, st, s, m, foes)   # VIL1 fix 09.12.: a sure map, no enemy known yet
            if m is not None and m.gaps and (foes or ghosts or early):
                now = st.get("tick") or 0
                if (tac.battle or {}).get("ai") == "defender":
                    import twai_portdef as PD   # PORTDEF fix 14.12.: ships of his: beach gaps rank, slots out of their missile reach
                    PD.prepare(tac, st, m)
                    out = _defend(tac, st, s, m, foes, used, now)
                    _vdf().through(tac, st, out)   # VIL4h (a): its units pass own units in PA1 (street walk)
                    out = PD.apply(tac, st, m, out)
                else:
                    out = _attack(tac, st, s, m, foes, used, now)
            elif m is not None and not m.gaps:
                _say(tac, s, "nogap", "VIL1: village map %s has no gaps, the field step leads" % m.tile)
    except Exception as ex:  # noqa
        out = []
        used.intersection_update(used0)
        tac.log("VIL1 error: %s: %s (the engine leads this tick)" % (type(ex).__name__, ex))
    _release_old(tac, s)
    return out


# ---------------------------------------------------------------- level easy (twai_localplan.step hook)

def local_plan(tac, st):
    """Start plan in Claude's answer format for a village or fort battle at level easy, or None (switch off, no
    village, no units, no village map picked yet: the default plan as today). The groups come from groups() each
    tick; the plan sets posture, anchor and face."""
    if not VIL1_ON or not village(tac):
        return None
    own = tac.own(st)
    his = _his(st)
    s = state(tac)
    m = s.get("model")
    if not own or not his or m is None or not m.gaps:
        return None
    side = (tac.battle or {}).get("ai")
    hc = _mean(_pos(e) for e in his)
    centre, rr = m.plaza, m.ring_r or 100.0
    if side == "defender":
        v = _norm(hc[0] - centre[0], hc[1] - centre[1])
        if defence_mode(tac, st, s) == "field":
            fp = _add(centre, v, rr + VIL1_FIELD_OUT_M)
            intent = ("Local plan (village, VIL1): mass advantage, power %.2f >= %.1f (common.10): fight in the open "
                      "in front of the houses (settlement.11)." % (s["ratio"], VIL1_FIELD_RATIO))
            plan = {"intent": intent, "keep_plan": False, "posture": "defend", "anchor": [fp[0], fp[1]],
                    "face": [hc[0], hc[1]], "min_reserve": 0}
        else:
            intent = ("Local plan (village, VIL1): stay; holders (pikes, hoplites, spears, swords) on the gaps between "
                      "the houses (settlement.10), or on the street entries of the square when there are too few "
                      "holders for the gaps (VIL4e, settlement.5); missiles and a reserve inside, the general behind; "
                      "no withdraw.")
            plan = {"intent": intent, "keep_plan": False, "posture": "defend", "anchor": [centre[0], centre[1]],
                    "face": [hc[0], hc[1]], "min_reserve": 1}
    else:
        oc = _mean(_pos(u) for u in own)
        v = _norm(oc[0] - centre[0], oc[1] - centre[1])
        ap = _add(centre, v, rr + VIL1_STAGE_M + 40.0)
        mode = attack_mode(tac, st, s)
        intent = ("Local plan (village, VIL1): attack by %s (settlement.10): %s, then fight through to the centre."
                  % (mode, ("mass on 2 to 3 gaps from several sides at once" if VIL4D_ON else "mass on all gaps at once")
                         if mode == "mass" else "quality through one gap"))
        intent = VA.plan_text(mode) or intent   # VIL4d fix text 09.12.: attrition and withdraw say their mode
        plan = {"intent": intent, "keep_plan": False, "posture": "attack", "anchor": [ap[0], ap[1]],
                "face": [centre[0], centre[1]], "min_reserve": 0}
    return plan
