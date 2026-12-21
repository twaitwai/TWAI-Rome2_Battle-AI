"""twai_tactics.py - Tactics core of the general (M2). Executes a battle plan on its own, Claude only rarely.

Layers:
  1. Battle plan (Claude, rarely): posture, anchor point of the line, facing, role of each unit, key terrain.
  2. Tactician (this module, every second): builds group orders for the executor (twai_exec.py) and
     ability commands for the bridge from it. It decides only within the plan.
  3. Executor and bridge as before.

What the tactician does on its own:
  - Lines: first line, second line 50 m behind it, reserve 130 m behind the centre, general 95 m behind the centre.
  - Advance in steps (the line stays together), hold when defending.
  - Pairings by values from twai_units.json (rock-paper-scissors, attack, defence, armour, bonuses), without
    crossings: own and enemy units are ordered along the front and assigned in order.
    A pairing holds at least HOLD_S seconds; after that it only changes for a clearly better result.
  - Flank: hammer groups go in a wide arc around the end of the enemy line (distance to all enemies),
    then to a point behind the target. Attack only inside the rear or flank cone of the target (real facing,
    calibrated 2026-11-05: degrees, clockwise from +z). The hammer starts only when the first line has contact.
  - Relief: when a unit of the first line is clearly losing, a unit of the second line takes over its target,
    then the old one pulls back and becomes second line.
  - Reserve: stands and is committed only on a gap, a breakthrough or an enemy on the own flank.
  - General: behind the line, evades when enemies come near. Fights only in short rescue actions.
  - Abilities: phalanx, defensive formation, shield wall, testudo, wedge, close ranks, Cantabrian circle
    by fixed rules. The tactician remembers the state (on/off) itself (the game does not report it).
  - Reasons to ask Claude: battle start, reinforcements, two units of the first line routed, general dead,
    enemy unanswered in the rear, phase stuck; small changes at most every SOFT_GAP_S seconds (rarer
    while Claude answers 'plan stays'); otherwise at most every REVIEW_S seconds.
"""

import twai_tripwire as TRIP   # P2b tripwires (log only)
import json
import math
import os
import time

import twai_siege as SG   # Z13s: siege attack, siege equipment recognition, flaming missiles, wall mode
import twai_route as RT        # RT: routes through the street net (siege attack)
import twai_genabil as GA   # Z23: abilities of the general (rally, inspire, war cry, ...)
import twai_artillery as ART   # Z24: ammunition choice, artillery placement and targets
import twai_fatigue as FA   # B1b: fatigue estimate (B1a) used in the briefing, relief and gait
import twai_verdict as VD   # H6: battle state in percent of both armies, decision "lost"
import twai_startplan as SP   # Package S: start plan (battle order, pairings, focus, escort, hunt for his general)
import twai_defrun as RUN1   # RUN1: defenders in villages and cities always run
import twai_strength as STR   # STR1: Tactician.power from stats, men, fatigue and morale
import twai_large as LG   # L4c: elephants and chariots charge (melee mode) and count their mass in matchup
import twai_hopeless_cav as HCAV  # R2
import twai_elephant as EL   # E1: elephants by their own rules (stay in the melee, pikes only from the side, no cavalry chase)
import twai_reserve as RS    # RS1: the reserve follows the fight and reinforces a losing line
import twai_mcover as MC     # MS1: missile foot goes ahead only with cover (escort or behind own melee foot)
import twai_withdraw as WF   # WF1: withdraw instead of rout, enforced (nothing cancels it, forced when not obeyed)
import twai_withdrawaway as WAF   # WAF1: a unit that gets the withdraw first runs 100 m away from his units (switch WAF.WAF1_ON)
import twai_giveup as GU     # GU1: give-up profile per battle type and side (switch GU.GIVEUP_ON in twai_giveup.py)
import twai_genfind as GF    # NG1: armies without a general (switch GF.NOGEN_ON in twai_genfind.py)
import twai_retreat as RW    # RW1: leave the field only by withdraw (switch RW.RETREAT_WD_ON in twai_retreat.py)
import twai_rwsiege as RWS   # RW1g: the general of a siege or settlement attack never withdraws alone (RWS.RW1G_ON)
import twai_phalanx as PH    # PH1: phalanx formation by belief (switch PHALANX2_ON)
import twai_streetcav as SC  # SN3a: street cavalry hit and run in the siege defence (switch STREETCAV_ON)
import twai_cavdefence as CD  # SN5a: no frontal cavalry charge in the defence, re-plan after a fall back (CD.CD_ON)
import twai_sally as SL  # SN5b: cavalry sortie out of the city to isolated enemies outside (SL.SL_ON)
import twai_streetnet as SNN  # SN3b: Claude reads and uses the street net (switch STREETNET_ON)
import twai_relief2 as R2    # H4: relieve clearly losing foot (switch RELIEF2_ON)
import twai_combatstate as CS  # H1+B2a: combat state 1..5 and break score 0..100 per unit (switch H1_ON)
import twai_genstrike as GS  # H5: general rear strike on a breaking enemy in melee at the front (switch H5_ON)
import twai_front2 as F2     # H2: one unit per enemy side, gaps, suicide check (switch FRONT2_ON)
import twai_flankrule as FL  # FL1b: hammers never arc round a free target (switch FL.FL1B_ON)
import twai_cavcycle as CC  # F5+H3: cavalry cycle and disengage, foot back to its line spot (switch F5_ON)
import twai_breakuse as BU  # B2b: H1 break score in hammer target, hammer start, flank and rally (switch B2B_ON)
import twai_gangup as GNG  # F3: one pursuer per router, two angles, cavalry gang up (switch F3_ON)
import twai_pilawall as PW  # PW1: pila foot does not throw at the wall in the siege attack (PW.PILAWALL_ON)
import twai_galdrop as GD  # GAL1: gallery crews let go of their gallery, bridge o=ID,drop (GD.GAL1_ON)
import twai_rearguard as RG  # RG1: rear cover of the street blockades in the siege defence (RG.RG_ON)
import twai_spearguard as SPG  # SP1: cavalry charges in melee, never into a spear front (SPG.SP1_ON)
import twai_flankround as FR  # FR1: flank and rear attacks on pikes and phalanx walk round first (FR.FR1_ON)
import twai_cavspear as CSP  # SP2: cavalry against spears and pikes (CSP.SP2_ON)
import twai_faceflank as FFL  # FA1: holders face flank and rear threats (FFL.FA1_ON)
import twai_farfoes as FE  # FE1: far enemies ignored for targets, hunt on an uncovered enemy general
import twai_support as SU  # SU1: early support, job lock, the general covers (SU1_ON)
import twai_pikes as PK  # PK1: no lone frontal fight against pikes (switch PK.PK1_ON)
import twai_pikeback as PKB  # PK4: no foot grind into a pike front (switch PKB.PK4_ON)
import twai_wedge as WG  # WG1: wedge on well before the charge, kept through the cycle (WG.WG1_ON)
import twai_hammercharge as HC  # HC1: run-in fire, committed charges, early hammer start (HC.HC1_ON)
import twai_hammercommit as HCC  # HC1c: a rider in contact attacks, shock riders charge from 60 m (HCC.HC1C_ON)
import twai_hammerside as HS  # HS1: Claude says who on whom, TWAI's rear job rides; no far line ends (HS.HS1_ON)
import twai_advhint as ADH  # ADV45: Claude's missile and rider orders are hints for TWAI's roles (ADH.ADV45_ON)
import twai_churnfix as FXC  # FX1: general evade hysteresis, dry missile flank hold (FXC.FX1_GE_ON, FXC.FX1_DRY_ON)
import twai_genplus as GNP  # GN1: 2 against 1, enemy general, hunt, general not on free pikes (GNP.GN1_ON)
import twai_genescape as GE  # GE1: the general's escape to own foot, GN1 / SU1 / DG1 / forecast repairs (GE.GE1_ON)
import twai_genfight as GX   # GE2: no withdraw or endgame move-away from a faster closing rider unless lost (GX.GE2_ON)
import twai_plantask as PT  # PT1: Claude's plan tasks carried out and protected (switch PT.PT1_ON)
import twai_plancheck as PTC  # PT2/PT3: plan task check, ask, briefing, schema (switch PT.PT1_ON)
import twai_detail as DD  # DD1: two enemy groups far apart: one delay unit, a holding line, merge (DD.DETAIL_ON)
import twai_blockhold as SB  # SB1: a street blockade holds against a clear superiority instead of rescuing (SB.SB1_ON)
import twai_spearblock as SPR  # SPR1: a spear blocker in a settlement holds its post, no charge (SPR.SPR1_ON)
import twai_shieldwait as UFC  # UF2c: shield formations by distance, a waiting shield unit takes the charge (UFC.UF2C_ON)
import twai_chokepick as CP  # SB2: street blockade at the merge of the enemy's ways, not on one of them (CP.SB2_ON)
import twai_skirmevade as SV  # SV1: missile cavalry with ammunition always skirmishes and evades in time (SV.SV1_ON)
import twai_skirmfoot as SKF  # SK2: missile foot skirmishes like missile cavalry while covered (SKF.SK2_ON)
import twai_stayin as SD  # SD1: the siege defence stays inside the walls, owner rules W1 and W2 (SD.SD1_ON)
import twai_citycmd as CTY  # CTY1: city board in walled sieges (sectors, blockades, goal), measure only (CTY.CTY1_ON)
import twai_citycounter as CB  # CTY1b: the city board lends siege reserves to a counter-attack (CB.CTY1B_ON)
import twai_guardmode as GDM  # GRD1: guard mode for city holders while they hold (GDM.GRD1_ON)
import twai_citywall2 as CW  # SG1: walled city rules city.3 to city.7 (doors, holder order, choke point) (CW.SG1_ON)
import twai_cityfire as CF  # SG1: missile targets in a walled city defence, city.3/5/6 (CW.SG1_FIRE_ON, SG1_WALLFIRE_ON)
import twai_arbiter as ARB  # ARB0: order churn meter, logs units with 3+ owners in 10 s, changes nothing (ARB.ARB0_ON)
import twai_arbhold as AH  # MX2: a unit taken by a rule keeps it at least 8 s against equal or lower classes (AH.MX2_ON)
import twai_line2help as L2H  # MX1: idle line 2 stands behind the hardest fighting line 1 unit (L2H.MX1_ON)
import twai_terrrecheck as TRC  # MX4: TERR1 once more when the TERR2 battle map attaches (TRC.MX4_ON)
import twai_command as CMD  # CMD1: sectors and formations board tac.board, measure only (CMD.CMD1_ON)
import twai_genguard as GG  # GE3: sticky guards on the rider at the general, keep-away from faster riders (GG.GE3_ON)
import twai_genfire as GFR  # GE1 fix: the general leaves the range of missile units that hit him (GFR.GE1_FIRE_ON)
import twai_fireshelter as FSH  # UF3: settlement defence under unanswered fire: shelter or sortie (FSH.UF3_ON)
import twai_genpos as GP  # GE4: the general behind the centre, the escort only when a threat goes for him (GP.GE4_ON)
import twai_genhome as GH  # GE4 fix 14.12.: every general behind his own line or gap group (GH.GE4_MULTI_ON)
import twai_linekeep as LK  # LC1: a side job takes a line 1 unit only where it is effective (LK.LC1_ON)
import twai_pikewall as PKW  # PKW1: own pikes as one unbroken wall in line 1 (PKW.PKW1_ON)
import twai_formation as CO  # CO1: line 1 and 2 advance closed, at most 10 s of march ahead (CO.CO1_ON)
import twai_dplthru as DPT  # DPL6: a rider-heavy army with no way round the traps rides through them (DPT.DPL6_ON)
import twai_lineintact as LH  # LH1: the line stays intact until every enemy land unit is engaged (LH.LH1_ON)
import twai_advtell as ADV  # ADV3: engine refusals told to Claude, LH1-held units not offered (ADV.ADV3_ON)
import twai_pairfront as PRF  # PR1: frontal pairing of line 1 from 100 m, contact by distance (PRF.PR1_ON)
import twai_depth as DP  # DP1: pikes 5 ranks, hoplites 6 ranks deep in field battles (DP.DP1_ON)
import twai_engineposture as PS  # PS1: engine-only field posture by power ratio (PS.PS1_ON)
import twai_defwait as DW  # DW1: the battle defender waits for the timer, ratio re-check, keep away (DW.DW1_ON)
import twai_underfire as UF  # UF1: under missile fire several units without testudo end the defence (UF.UF1_ON)
import twai_formrun as RN  # RN1: forming phase at a run (RN.RN1_ON)
import twai_standoff as SO  # SO1: stand-off breaker for the attacker (SO.SO1_ON)
import twai_defattack as DA  # DA1: with clear superiority the waiting army attacks (DA.DA1_ON)
import twai_posturesync as PSY  # PS2: posture and phase agree after a new plan (PSY.PS2_ON)
import twai_spearwait as SWT  # SW1: plain spears take the charge standing, strike back after 5 s (SWT.SW1_ON)
import twai_bracecharge as BRC  # BR1: spears, hoplites, pikes brace for a charge, Reform the Line once (BRC.BR1_ON)
import twai_anchorpace as AP  # AP1: the anchor waits while it is more than 40 m ahead of the line (AP.AP1_ON)
import twai_cavhold as CH  # CH1: cavalry waits behind own spears while outnumbered (CH.CH1_ON)
import twai_cavsweep as CSW  # CS1: cavalry superiority sweep (CSW.CS1_ON)
import twai_mcavprey as MCP  # MCP1: the hammer hunt chases enemy missile riders by the speed/strength matrix (MCP.MCP1_ON)
import twai_cmdcav as CMDC  # CMD4: cavalry leader, the riders and the mounted general as one group (CMDC.CMD4_ON)
import twai_cmdbait as BT  # CMD4f: cavalry bait plan; fix: a sortie keeps its rider (BT.CMD4F_FIX_ON)
import twai_gamespeed as SPD  # SPD1: ticks per Python step at every battle speed (SPD.SPD1_ON)
import twai_idlerider as IR  # IR1: an idle shock or melee rider gets a job (IR.IR1_ON)
import twai_missilestick as MS  # MS3: a flank-shot missile unit keeps its target 10 s (MS.MS3_ON)
import twai_situation as SI  # SIT1: the order arbiter weighs a claim by the situation (SI.SIT1_ON)
import twai_ambush2 as AM  # AM1: ambush battles: strike at once, column to two lines, hidden enemies (AM.AM1_ON)
import twai_forestdet as FD  # FD1: hidden forest detachment, walk unseen, wait, strike (FD.FD1_ON)
import twai_grouporder as GO  # ADV7c: Claude's group orders become hints, must = old path (GO.ADV7_ON)
import twai_groupbrief as GB  # ADV7b: Claude's briefing in group form (twai_grouporder.ADV7_ON)
import twai_village as VIL  # VIL1: village and fort battles: gaps, block holders, mass or quality attack (VIL.VIL1_ON)
import twai_vildef as VDF  # VIL4h: village defence lend, rest point, general side step and hammer
import twai_fort as FT  # FORT1: fort battles (fortify stance): pikes in the gaps, riders out (FT.FORT1_ON)
import twai_vilbrief as VB  # VIL2j: VILLAGE MAP block for Claude, village place names in "via" (VB.VIL2J_ON)
import twai_vilcity as VCY  # CTY1 fix 09.12.: village defence gets SN3a, RG1, SN5a and the CTY1 board (*_VIL_ON)
import twai_river as RV  # RIV1: river battles: ford blocks, let him cross, broad crossing, bridgehead (RV.RIV1_ON)
import twai_linealign as LA  # LA1: before contact line 1 faces the enemy foot line, not his centre (LA.LA1_ON)
import twai_linewait as LW  # LA1c: the line waits for a bait fighter or a laggard before far runs (LW.LA1C_ON)
import twai_frontface as FC  # FC1: the line faces his heavy foot before contact, idle line groups in engage (FC.FC1_ON)
import twai_faceguard as FG  # FACE1: start face without a seen enemy, facing safety net before contact (FACE1_ON)
import twai_refront as RF  # GT2 RF1: a new front when his main foot stands off the line 1 front (RF.RF1_ON)
import twai_slotwidth as WSW  # WS1: slots by the DP1 order width, widths in the plan signature (WSW.WS1_ON)
import twai_pivot as PV  # PV1: a turn about a far anchor pivots the line on itself (PV.PV1_ON)
import twai_twofront as TW  # TWO1: his army from two sides: split into two fronts or beat one first (TW.TWO1_ON)
import twai_detailstrike as DS  # DD2: alone small groups beaten in detail, his general hunted (DS.DD2_ON, DD2G_ON)
import twai_genmass as GM  # GH2: all free riders (the general at CMD4_GEN_R) mass on his far general (GM.GH2_ON)
import twai_supattack as SA  # DEF2: a superior battle defender attacks (SA.DEF2_ON)
import twai_enemyview as VI  # VIS1: known enemies (visible, hidden shooters, ghosts at the last seen spot)
import twai_briefseen as BS  # VIS1b: hidden shooters and last seen enemies in Claude's briefing
import twai_fullarmy as FAR  # ARMY1: his full army (types and men of all his units, reinforcements still to come)
import twai_backtoback as BB  # FC2: a small encircled remnant stands back to back (BB.FC2_ON)
import twai_seek as SK  # SEEK1: the attacker combs the area for hidden enemies, contact, gather (SK.SEEK1_ON)
import twai_shooterfoe as SF  # VIS1c: a hidden shooter is a normal foe, attacks on it walk to its spot (SF.VIS1C_ON)
import twai_farshooter as FS  # VIS1e: a defender goes for far archers, the general for hidden shooters (FS.VIS1E_ON)
import twai_chaserun as WR  # WR1: a rider that moves away from an enemy rider runs (WR.WR1_ON)
import twai_escape as ESC  # ESC1: no back turned to a faster or closer pursuer (ESC.ESC1_ON)
import twai_gen4 as G4  # GEN4: guard jobs of missile riders shoot, the general pulls out of pike reach (G4.GEN4_ON)
import twai_riderexit as RX  # RX1: rider exit after a hammer, the general's escape toward his troops (RX.RX1_ON)
import twai_meleecav as MCV  # MCAV1: melee cavalry stays in the melee, st["mcav1"] for the executor (MCV.MCAV1_ON)
import twai_onefront as OF  # LF2: one front for line 1, flank and rear threats to line 2 and the reserve (OF.LF2_ON)
import twai_genrear as GR3  # GEN3: the general strikes the flank or rear of bound foot (GR3.GEN3_ON)
import twai_pursuit2 as P2  # PU2 fix 14.12.: no chase of routers before the player is hopeless (P2.chase_ok)
import twai_javgeneral as JG  # JG1: javelin riders hunt the enemy general when reachable and safe (JG.JG1_ON)
import twai_bindfirst as BF  # BF1: one unit binds a spear or pike front, the next walks round (BF.BF1_ON)
import twai_pikefront as PF  # PIKE1: against a pike front other units first, no way through the pikes (PF.PIKE1_ON)
import twai_cmdline as CL  # CMD6a: line 1, line 2 and reserve leaders steer by the sector goal (CL.CMD6A_ON)
import twai_cmdmiss as CM7  # CMD7a: the missile leader shoots and stands for the sector goal (CM7.CMD7A_ON)
import twai_cmdskirm as CM7B  # CMD7b: skirmish line, missile duel, empty units, ML1 relax (CM7B.CMD7B_ON)
import twai_cmdshoot as CM7C  # CMD7c: the stand-off shoot task from a covered spot (CM7C.CMD7C_ON)
import twai_shieldside as MSH  # MSH1: shields shot from the open side, foot from half range (MSH.MSH1_ON)
import twai_missiletarget as MT  # MTP1: missile riders first after contact, his general a little, cover (MT.MTP1_ON)
import twai_missiletype as MTY  # MTY1: javelin, sling, bow target classes (MTY.MTY1_ON)
import twai_cmdchar as C9B  # CMD9b: the chariot leader commits by the sector goal (C9B.CMD9B_ON)
import twai_cmdlead as LD  # CMD6b: the line 1 leader, one owner per unit, advance, hold, close up (LD.CMD6B_ON)
import twai_terrainmap as TM  # TR1: one terrain interface: game grid, vision grid, live heights (TM.TR1_ON)
import twai_terraintac as TT  # TR1: high ground, anchored flanks, missiles on edges, cavalry round forest (TM.TR1_ON)
import twai_position as TP  # TERR1: terrain position advice from the heights, default plan and briefing (TP.TERR1_ON)
import twai_attackpos as AQ  # TERR2b: attacker takes the best hill when first, else the flat way (AQ.TERR2B_ON)
import twai_convexline as CV  # FC3: less mass: convex line, wings turned back, ring when encircled (CV.FC3_ON)
import twai_oneside as OS  # OS1: never attack from the side an own unit fights from, unless it loses (OS.OS1_ON)
import twai_spearsongen as SOG  # SPG1: spears on his mounted general, losing riders behind spears (SOG.SPG1_ON)
import twai_linedirect as PAD  # PA2: a closed line member walks straight to the enemy in front of its slot
import twai_slingele as SLE  # SLE1: slingers prefer free enemy elephants within sling range (SLE.SLE1_ON)
import twai_huntleash as HLS  # GH6: the general held back by his leash: his hunt group re-checks (HLS.GH6_ON)
import twai_gather as GTR  # GATHER1: own reinforcements far away: both parts meet half way, one line (GTR.GATHER1_ON)
import twai_framer as FRM  # ARB6: one army frame write per tick after GATHER1 (FRM.FRAME_MODE "live")
import twai_late as LT  # LATE1: late own or allied units get their role at once, Claude asked (LT.LATE1_ON)
import twai_reararrive as RA  # REAR1: own arrivals behind his lines attack his rear at once (RA.REAR1_ON)
import twai_landing as LND  # LND1: own ships in a village defence land on a safe beach (LND.LND1_ON)
import twai_seaport as SPT  # SEA fix 12.12.: port mode (ships fight, the landing waits; switch SPT.SEA_PORT_ON)
import twai_armycensus as AC  # MULTI1a: army census log, arrivals per army key (AC.MULTI1A_ON), no behaviour
import twai_giveupall as GUA  # GUA1: give up once over all TWAI armies, hopeless veto (GUA.GUA1_ON)
import twai_abillate as ABLL  # ABL1: the ability block after the last group writers, field only (ABLL.ABL1_ON)
import twai_propose as PRO  # ARB5: proposal registry and shadow job resolver, log only (PRO.ARB5_MODE)
import twai_exitpoint as EP  # ARB7c: one exit point (EP.ARB7C_MODE)
import twai_streetexit as SX  # SX1: rider and general exits along the streets in sieges (SX.SX1_ON)
import twai_meleeclaim as MCL  # ARB3: melee claims of held foot at the ARB5 slot, field only (MCL.ARB3_ON)
import twai_cmdelpre as ELP  # ELP1: the elephant leader holds hammer elephants before contact (ELP.ELP1_ON)
import twai_planside as HSD  # HSD1: default plan face at him, hammer sides by position, TR1 sideways cap (HSD.HSD1_ON)

# ---------------------------------------------------------------- Settings

LINE2_BACK = 50.0          # second line behind the first
RESERVE_BACK = 130.0       # reserve behind the centre
GENERAL_BACK = 70.0        # general behind the centre of the first line (Z15b: 95 -> 70, owner 14:20)
HAMMER_SIDE = 60.0         # hammer groups to the side, outside the ends of the line
HAMMER_BACK = 30.0         # ... and this far back
MISSILE_FRONT = 35.0       # missiles this far in front of the first line
ENGAGE_DIST = 90.0         # from this distance between enemy line and own line: pairings and attack
HOLD_ENGAGE = 55.0         # Defence: the line attacks when the enemy is this close
ADVANCE_STEP = 40.0        # Advance in steps
ADVANCE_STOP = 130.0       # advance until the line stands this far in front of the enemy, then attack
LINE_FORMED = 0.75         # share of the line on its slot so that the next step comes
STEP_MAX_WAIT = 20         # the next step after this many seconds at the latest
HOLD_S = 20                # hold a pairing this long
WEAK_F = 0.45              # weakened: an enemy under this share of its starting men (soft(), soft_for_general, CS2)
SWITCH_GAIN = 1.25         # switch only when the total value is this much better
FLANK_OUT = 120.0          # arc this far to the side past the end of the enemy line
FLANK_REAR = 70.0          # run-up point this far behind the target
FLANK_CLEAR = 70.0         # distance of the path from every enemy
REAR_CONE = 110.0          # angle between the target's facing and the direction to the attacker: rear
FLANK_CONE = 70.0          # ... flank (enough when the target is engaged at the front)
CONTACT = 25.0             # this close: melee
RELIEF_RATIO = 1.5         # relief when own losses are this much higher than the opponent's
RELIEF_MEN = 0.55          # ... and less than this share of the starting strength
RELIEF_MELEE_S = 90        # or this long in melee and the opponent not weaker
RETREAT_MAX_S = 45         # retreat for recovery ends after this many seconds at the latest (game test 4:
                           # Principes stayed 10 min in retreat and kept running back)
GENERAL_DANGER = 130.0     # general evades when an enemy is closer and none of his own is in between
GENERAL_GIVE_M = 45.0      # Z15b: an enemy this close to the general's spot behind the line ...
GENERAL_GIVE_BACK_M = 25.0  # ... moves the spot back by up to this many metres
GENERAL_COVER_M = 250.0    # Z15b: he evades behind own foot within this distance ...
GENERAL_COVER_BACK_M = 30.0  # ... this far behind it, seen from the threat
REVIEW_S = 75              # Claude reviews the situation at least this often, even if nothing changes
CLAUDE_OBJECTIVES = True   # Z13z7 (owner 09.11.: "the tactician alone played well at level 1; Claude should be called less
#                            to save credits and interfere less: only long-term objectives that are remembered and carried
#                            out, unless an emergency needs a reflex or something fundamental changes, then ask Claude
#                            again"): Claude is asked only for OBJ_REASONS (and a review every OBJ_REVIEW_S); each directive
#                            is an objective that lasts until done or replaced (OBJ_MIN_S .. OBJ_MAX_S; with STARTPLAN_ON
#                            the life is SP.directive_secs instead)
OBJ_REVIEW_S = 240
OBJ_MIN_S = 180
OBJ_MAX_S = 600
OBJ_REASONS = ("Battle start", "Enemy reinforcements", "two units of the first line", "own general", "Endgame mode",
               "City map", "Terrain map now", "Siege equipment", "Siege attack phase", "Battle hopeless", "General A", "Battle state",
               "Plan task broken",   # PT2: a planned unit retasked or its task failed (only asked with PT.PT1_ON)
               "Own reinforcements")   # LATE1: 2+ own or allied units arrived after the battle start (LT.LATE1_ON)
REVIEW_SIEGE_S = 90        # same when the AI defends a city (the tactician holds wall and gates by itself)
# Close to the enemy (band 3, under BAND_MID_M) Claude is asked nearly as often as in the reference project
# (every 5 to 10 s in the fight): opportunities such as a wavering enemy unit must arrive quickly.
SOFT_GAP_NEAR_S = 8        # small changes close to the enemy: at most this often (times 1 + min(calm, 1))
REVIEW_NEAR_S = 20         # review close to the enemy
CHANGE_LOSS_NEAR, CHANGE_LOSS_SHARE_NEAR, CHANGE_MOVE_NEAR_M = 6, 0.10, 40.0
OUTNUM_GAP_S = 30          # 'Outnumbered' asks Claude at most this often (all units together)
SOFT_GAP_S = 20            # small changes (enemy moved, losses, distance band) ask at most this often ...
CALM_MAX = 3               # ... times (1 + calm answers in a row without a directive, at most this many)
BAND_FAR_M, BAND_MID_M = 500.0, 250.0   # distance bands to the nearest enemy; crossing one is a new situation
ASK_GAP_S = 8              # Pace as in the reference project rome-battle-ai: every 8 s when something has changed ...
ASK_GAP_NEAR_S = 4         # ... and every 4 s when enemies are closer than NEAR_M to own units
NEAR_M = 200.0
CHANGE_MOVE_M = 70.0       # "changed": an enemy has moved this far since the last request, or
CHANGE_LOSS = 10           # a unit has lost this many men (and CHANGE_LOSS_SHARE of its men), or the phase
CHANGE_LOSS_SHARE = 0.2    # or the distance band to the enemy has changed
STUCK_PHASE_S = 240        # phase stuck
ABILITY_GAP = 6            # seconds between two switches of an ability
# Z15b (field baseline G15, sessions/20261106_131030)
# Formations (phalanx, defensive formation) make a unit slower and stiff to turn (owner 14:20): on only when
# really needed, off at once when the unit has to move.
ABILITY_HOLD_S = 20        # once on, a formation stays at least this long while the unit does not have to move
FORM_MOVE_M = 30.0         # the unit's job needs more movement than this (march, attack farther away): off at once
FORM_CAV_ON_M = 90.0       # defensive formation on: free enemy SHOCK cavalry riding at the unit within this ...
FORM_CAV_NEAR_M = 50.0     # ... or this close in any direction (javelin cavalry does not charge: never)
FORM_CAV_OFF_M = 150.0     # ... and off when no such cavalry is this close (after ABILITY_HOLD_S)
FORM_FOOT_ON_M = 50.0      # phalanx on: enemy foot in the front arc within this ...
FORM_FOOT_OFF_M = 80.0     # ... off when none is in the front arc within this and no melee with foot
FORM_FRONT_DEG = 60.0      # front arc: half angle around the unit's facing
CHASE_SPEED_RATIO = 1.2    # enemy cavalry that runs this many times faster than a foot unit cannot be caught ...
CHASE_NEAR_M = 60.0        # ... unless it is this close and standing or slow,
CHASE_SLOW_MS = 2.0        # (slow = measured speed below this, m/s over CHASE_SPAN_S)
CHASE_TRAP_M = 80.0        # ... or trapped: own units this close on two sides (at least CHASE_TRAP_DEG apart),
CHASE_TRAP_DEG = 120.0
CHASE_TRAP_SLOW_MS = 4.0   # ... and slower than this (a cavalry riding through a gap at full speed is not trapped),
CHASE_SPAN_S = 10          # ... or in melee with an own unit. Motion is measured over this many seconds
CHASE_GRACE_S = 4          # a foot attack directive ends after the target was not catchable this long
# State 2026-11-05 04:30 (game test 2): cavalry more determined, hammer prefers the rear, Claude more sparing
CHANGE_MOVE_CAV_M = 120.0  # enemy cavalry must move this far before it counts as a change (they always move)
DIRECTIVE_CALM_S = 12      # Order cooldown: a new, different directive for the same unit earliest after this many s
CAV_DIRECTIVE_MIN_S = 30   # directives to cavalry last at least this long
URGENT_LOSS = 8            # ... unless the unit loses this many men in 10 s
CHASER_IN = 70.0           # Chaser: from this distance the hammer reacts ...
CHASER_OUT = 110.0         # ... and only from this distance is the reaction over (hysteresis)
CHASER_COMMIT_S = 8        # a reaction to a chaser lasts at least this long
HAMMER_CHASER_FRONT = True # Z13z6 (owner 09.11.: cavalry turned away a few metres before its charge): foot is a chaser
CHASER_FRONT_DEG = 75.0    # only within this angle of its front (or running at the cavalry); cavalry always
REAR_FREE_M = 45.0         # rear counts as free when no other enemy stands this close to the run-up point behind the target
FLANK_FALLBACK_S = 45      # flank attack only when the rear is not free or the arc takes this long
ANY_SIDE_S = 100           # after that attack from anywhere (target engaged)

# State 2026-11-05 05:30 (game test 3): units stood idle, cavalry without ammunition kept their distance, hammer
# oscillated between target and guard, general never intervened, endgame without a plan.
IDLE_MOVE_M = 4.0          # idle: moved less than this in IDLE_WINDOW_S ...
IDLE_WINDOW_S = 8          # ... no losses, no enemy closer than IDLE_FOE_M
IDLE_FOE_M = 25.0         # (game test 3: A1.4 stood 32 m in front of E1.3 without a single loss)
IDLE_KICK_S = 8            # idle this long: resend the order
IDLE_BLOCK_S = 15          # idle this long: block the pairing, new target
IDLE_ASK_S = 12            # idle this long without a pairing to block: ask Claude (Z15b: with a pairing the block
                           # comes first, G15 asked 5 times for units the block then gave a new target)
PAIR_BLOCK_S = 40          # blocked pairing this long
UNREACH_S = 15             # target unreachable: no progress of UNREACH_GAIN_M for this long
UNREACH_GAIN_M = 10.0
HELP_BONUS = 14.0          # Pairing: enemy is already engaged by one of ours (flank)
HELP_OUTNUMBERED = 12.0    # ... and this one fights two or more
FREE_CAV_MALUS = 28.0      # foot troops against unengaged cavalry (they run away)
FREE_MISSILE_MALUS = 10.0  # foot troops against unengaged skirmishers farther than 50 m
SPEAR_VS_CAV_M = 45.0      # free spears attack enemy cavalry that comes this close
PHALANX_FRONT_M = 60.0     # phalanx only when enemy infantry is this close
DIRECTIVE_MAX_S = 120      # attack directives continue as long as the target lives, at most this long
GUARD_HITS = 2             # this many chasers at the same target: target is guarded ...
GUARD_WINDOW_S = 90
GUARD_BLOCK_S = 60         # ... and blocked for the hammer this long
STRIKE_S = 25              # General: quick strike this long
STRIKE_SAFE_CAV_M = 100.0  # ... only when no free enemy cavalry is this close to the target
GENERAL_STRIKE_COMMIT = True  # G 20261110_173138 (owner rule: "the charge on the missile troops was always broken off a few metres
                              # before the impact; he should arrive and stay 10 s"): once the general has chosen a strike on
                              # missile foot he carries it through: no STRIKE_S timer, no re-check of the target on the way, the
                              # melee escape ignores that target. Free enemy cavalry near him still sends him away (unchanged).
STRIKE_HOLD_S = 10         # ... after the impact (target closer than CONTACT) he stays this long, then the strike ends
STRIKE_COMMIT_MAX_S = 45   # ... no impact after this long (a skirmisher that keeps running): the strike ends
RESCUE_RATIO = 1.5         # rescue when an own unit loses this much faster ...
RESCUE_MEN = 0.6           # ... or falls below this share
GENERAL_ONLY_ROUTING = True  # Z13z6 (owner 09.11.: "never the general frontally into spears; the general sparingly and
                             # only into fleeing troops"; G13w5 field: "General: strike on E1.2" ran him into the front of
                             # the hoplites): his own strikes go only at routing units, never at a spear unit that is not routing
GENERAL_SHADOW = False       # owner 21.11.: off, GE4 places the general behind the centre (Nachtrag_GE4). Z13z7 (owner G13w6 field 2: "the general runs away, good, but alone, and was killed because
GENERAL_SHADOW_CAV_M = 400.0  # my cavalry was fast and the map is not endless; rather stay near the spears so that the spears
GENERAL_SHADOW_M = 220.0     # stand between him and the enemy"): with free enemy cavalry within GENERAL_SHADOW_CAV_M he
GENERAL_SHADOW_BACK_M = 30.0  # stands GENERAL_SHADOW_BACK_M behind the nearest own spear / pike / foot unit (within
#                                GENERAL_SHADOW_M), seen from that cavalry
GENERAL_BOX = True           # ... "when surrounded, a box of the still free defenders around him": an enemy within
GENERAL_BOX_M = 220.0        # GENERAL_BOX_THREAT_M of the general (or in melee with him) is attacked by up to GENERAL_BOX_N
GENERAL_BOX_N = 2            # free own units within GENERAL_BOX_M (spears and heavy foot first, then cavalry)
GENERAL_BOX_THREAT_M = 25.0  # (= CONTACT: only when he is in melee, "surrounded"; simulator: at 60 m the guards drew the
#                                fight onto him)
GENERAL_WITHDRAW = True      # ... "alone and the enemy is faster: withdraw from the battlefield" (uc:withdraw, bridge cap
GENERAL_ALONE_M = 250.0      # withdraw): no own unit within GENERAL_ALONE_M and an enemy that catches him within
GENERAL_WD_THREAT_M = 150.0  # GENERAL_WD_THREAT_M (or already in melee)
HOPELESS_STICKY = True       # Z13z8 (owner G13w7: "the general should have fled: the function is like an ability, then
#                                the unit flees, no march order but absolute flight"): a unit that got withdraw keeps it (no last
#                                stand, no other order: the commander drops every line for it after the withdraw went out); the
#                                general always withdraws, also out of melee; other units in melee make a last stand only when
#                                they are surrounded (HOPELESS_SURROUND_DEG / _REAR_DEG), else they withdraw too ("could a unit
#                                have fled?")
HOPELESS_SURROUND_DEG = 100.0  # ... two enemies in contact this far apart in direction = surrounded
HOPELESS_REAR_DEG = 120.0      # ... or one in contact this far from the unit's own facing (in its back)
GENERAL_NO_SPEAR_STRIKE = True  # Z13z8 (G13w7: "General: strike on E1.2" = Bronze Shield Pikes): never a strike on spears or pikes,
#                                 not even routing ones (they rally, and the way in leads past their points)
REFORM_MELEE_ON = False     # owner 09.12.: no Reform the Line every 30 s in melee (it broke formations)
HOPELESS_CAV_ON = True       # R2 (owner 11.11.): in a hopeless battle missile cavalry skirmishes and shoots on its way to
#                              the map edge, then routs (twai_hopeless_cav); surrounded units keep the last stand
HOPELESS_ON = True           # ... "when the battle is hopeless (all lines break), all other units withdraw while those that
HOPELESS_RATIO = 0.3         # are surrounded and cannot get away make a last stand": own fighting men below this share of
HOPELESS_LINE_LOST = 2       # the enemy's and at least this many first-line units routed or destroyed (or 3 units or fewer
#                                left): every own unit not in melee withdraws (cap withdraw), units in melee fight on
WD_WATCH = True              # Z13z10 (G13w8 field 1: withdraw was accepted, but the general and the elephants stood 2 min
#                                where they were; the game's own escape manager walks a unit to the map edge first and calls
#                                withdraw only there): a withdrawn unit that moved less than WD_STUCK_M in WD_STUCK_S runs one
WD_STUCK_S = 6               # escape leg (move, run) of WD_LEG_M away from the enemies towards the own side (WD_LEG_CONTACT_M
WD_STUCK_M = 10.0            # when an enemy is in contact: the owner "20-30 m away from the unit that attacks him, towards
WD_LEG_M = 70.0              # the own troops"), then withdraw again; at most WD_LEG_S per leg, WD_MAX legs
WD_LEG_CONTACT_M = 30.0
WD_LEG_S = 15
WD_MAX = 30
GENERAL_ESCAPE = True        # Z13z10 (owner G13w8 field 2: "if he gets caught in melee he should run 20-30 m away from the
GENERAL_ESC_CONTACT_M = 20.0  # unit that attacks him, towards his own troops"; the general stood 3 min in melee with E1.1): an
GENERAL_ESC_M = 30.0         # enemy within GENERAL_ESC_CONTACT_M: a run of GENERAL_ESC_M away from it, bent towards the
GENERAL_ESC_S = 10           # nearest own units; a new leg after GENERAL_ESC_S or on arrival while the enemy is still on him
WD_EDGE = True               # Z13z11 (G13w9 field 1, owner: "he runs away but the full withdraw never happened"; trace: withdraw(true)
#                                never moved a unit, the general only went on to the spot of the move before it and stood; every
#                                escape leg ran 70 m "towards the own troops", i.e. back into the field; lib_escape_manager walks
#                                to an exit point at the map edge and calls withdraw(true) only there): a withdrawn unit runs legs
#                                of WD_EDGE_LEG_M outwards along the own exit direction (from the enemies' start through the own
#                                start, bent away from enemies near it), withdraw again after each leg; a leg on which the unit
#                                no longer moves (the map edge) turns the next one by WD_EDGE_TURN_DEG (alternating sides)
WD_EDGE_LEG_M = 150.0
WD_EDGE_LEG_S = 40
WD_EDGE_STUCK_M = 6.0
WD_EDGE_TURN_DEG = 60.0
WD_ONCE = True               # WD1 (sessions 20261110_195739 / _204300): one withdraw line makes the unit run off the field by
#                                the game's own "withdrawing" (the general ran 500 m in 80 s after a single line); the watch above
#                                broke it for all others: under WD_STUCK_M in the first WD_STUCK_S (foot turns round first) gave a
#                                move order that ended the withdraw, 30 legs of 7 m along the edge of the map photo, then nothing.
#                                Now: withdraw once, no leg, no resend. Only a unit that moved under WD_ONCE_STUCK_M in
#                                WD_ONCE_RETRY_S gets the withdraw line again, WD_ONCE_RETRIES times; after that the old legs.
ELEPHANT_ON = True           # E1 (session 20261111_143422, the owner's elephant rules): twai_elephant.py leads elephants in the
#                                fight instead of the cavalry hammer cycle
RESERVE_ON = True            # RS1 (same session: 444 reserve men stood 250 m behind the fight): twai_reserve.py, reserve line
#                                RS_BACK_M behind the real front, free reserve foot reinforces a losing line
MCOVER_ON = True             # MS1 (same session: javelins 92 m in front of the line ridden down): twai_mcover.py, missile foot
#                                shoots from a place with own melee foot within MC_COVER_M, else escort or behind the line
WD_FORCE_ON = True           # WF1 (owner 11.11. 15:42: "withdraw is used, but forced when ordered"): twai_withdraw.py: one
#                                withdraw line, no legs, the commander lets only withdraw / rout lines through, no directive
#                                for a withdrawn unit; a unit that did not move in WDF_CHECK_S is forced off by the rout line.
#                                Off = the old WD_ONCE / WD_WATCH / WD_EDGE code below
NORETREAT_ON = True          # NR1 (owner 12.11.: the phalanx pulled back and was destroyed from behind): twai_noretreat.py
#                                gates every order: a unit in melee never leaves it unless relieved or much faster
RELIEF2_ON = True            # H4 (owner 13.11.: on for his game test) (Claude, after NR1: relief is the only way out of a lost melee): twai_relief2.py relieves
#                                clearly losing foot (score), hand-over by the NR1 rule; off = the old handle_relief
FRONT2_ON = True             # H2 (owner 13.11.: on for his game test) (Claude, logs: blobs behind one unit, unfaced enemies, lone attacks): twai_front2.py, one
#                                unit per enemy side, idle line foot fills gaps, veto of clearly bad attacks (field only)
H2B_ON = True                # H2b (owner 17.11.: new switches on): twai_front2b.py inside twai_front2.apply (needs FRONT2_ON),
#                                stacked units wait only with a job, else join the line; flank fill; missile foot out of melee
H1_ON = True                 # H1+B2a (owner 17.11.: new switches on): twai_combatstate.py, combat state and break score
#                                per unit (own and enemy) for the briefing, tac.h1.level/score; no orders
H5_ON = True                 # H5 (owner 17.11.: new switches on): twai_genstrike.py, mounted general's rear strike
F5_ON = True                 # F5+H3 (owner 17.11.: new switches on): twai_cavcycle.py, cavalry cycle, no back to cavalry
B2B_ON = True                # B2b (owner 17.11.: new switches on): twai_breakuse.py, break score in hammer, flank, rally
F3_ON = True                 # F3 (owner 17.11.: new switches on): twai_gangup.py, one pursuer, two angles, gang up
FE1_ON = True                # FE1 (owner 17.11.: new switches on): twai_farfoes.py, far enemies ignored, general hunt
SU1_ON = True                # SU1 (owner 17.11.: new switches on): twai_support.py, early support where the fight is
#                                most likely lost, one helper one job, the general covers; H4 pays SU.late_cost
WD_ONCE_RETRY_S = 20
WD_ONCE_STUCK_M = 8.0
WD_ONCE_RETRIES = 3
GENERAL_ESC_KEEP = True      # Z13z11 (G13w9 field 4: the general ran clear 9 times and each time walked straight back to his spot
GENERAL_ESC_KEEP_S = 30      # behind the line, next to the same enemy cavalry; Owner: "when other units fight him, out at once"):
GENERAL_ESC_KEEP_M = 80.0    # for GENERAL_ESC_KEEP_S after an escape every spot of the general keeps GENERAL_ESC_KEEP_M from that enemy
GENERAL_SKIRM_STRIKE = True  # Z13z11 (owner G13w9: "the general may attack skirmishers besides fleeing units"): strike targets are
#                                also enemy missile foot (not cavalry, never spears) that target_safe allows; the way round spears
#                                in the direct line is the executor's PATH_CHECK
GENERAL_SKIRM_CLEAR_M = 80.0  # ... a skirmisher only with no other enemy (not routing) this close to it (simulator: a strike at
#                                skirmishers 40 m from their melee line cost the general 50 % of his men)
HAMMER_LURE_MAX_S = 20       # Z13z11 (G13w9 field 4: the javelin cavalry "pulled chaser E1.1" for 3.5 min, stood at the lure spot in
HAMMER_LURE_COOL_S = 45      # melee and lost 48 of 75 men; Owner: "the cavalry no longer rides into the rear or the flank again and
#                                again"): a lure lasts at most HAMMER_LURE_MAX_S, then that chaser does not count as a chaser for
#                                HAMMER_LURE_COOL_S and the hammer goes back to its attack cycle
FRONT_FOLLOW = True          # Z13z10 (owner G13w8 field 2: "the general, a spear unit and the other cavalry were too far
LINE2_ENGAGE_BACK = 35.0     # back when the melee began; the orderly retreat was too far from the fight to help again"):
GENERAL_ENGAGE_BACK = 45.0   # in the engage phase the second line stands LINE2_ENGAGE_BACK behind the real fighting front (the
RETREAT_FRONT_BACK_M = 40.0  # own first-line units in contact), the general GENERAL_ENGAGE_BACK behind it (his shadow spot no
GENERAL_FRONT_SAFE_M = 50.0  # ... (the general's front spot only with no other enemy this close to it)
GENERAL_FRONT_MAX_M = 130.0  # farther than GENERAL_FRONT_MAX_M from it), a relieved unit RETREAT_FRONT_BACK_M behind it (not
#                                behind the anchor, which stayed where the line started)
GENERAL_STRIKE_CLEAR_M = 40.0  # Z13z7: the general strikes only a target with no fighting enemy this close to it
FATIGUE_ON = True           # B1b: fatigue estimate (twai_fatigue.py): "tired" in the briefing line, relief prefers fresh units,
#                                tired groups walk instead of run outside 200 m of the enemy; off until the game test
VERDICT_ON = True          # H6 (owner 09.11. 23:26): "battle hopeless" from the battle state in percent (twai_verdict.py:
#                                balance of power, losses per minute of both armies, line coherence) instead of the 0.3 men
#                                rule; state line in the briefing; off until the game test
VERDICT_SHADOW = True       # ... while VERDICT_ON is off: only measure and write the state line to the log every 30 s (no
#                                decision, no question to Claude), so that a game test gives the numbers to set the thresholds
STARTPLAN_ON = True         # Package S (owner 10.11. 09:39): at levels normal and hard Claude sets the battle order at the
#                                start (START PLAN DATA, answer fields opposite, escort, focus, general_hunt; twai_startplan.py),
#                                prompt by battle type, directives 30 to 90 s; off until the game test (level easy unchanged)
FACE1_ON = True             # FACE1 (owner 26.11.): twai_faceguard.py: start face from enemies seen earlier or the own
#                                deployment, never +z by default; before contact the facing stays within 12 to 40 deg of his
#                                visible centre; BO2 keeps a new plan face during its swap
LARGE_ON = True              # L4c (session 20261111_005834: the archer elephant only shot, even on Claude's attack directive,
#                                and the reserve never picked it): melee mode for large units, mass in matchup (twai_large.py)
GENERAL_RESCUE_ON = False    # ... and no rescue charges (they were attacks on units in melee); endgame mode unchanged
FREE_FLANK_ON = True         # Z13z6 (owner 09.11.: triarii stood idle in the background with nothing to do; light
                             # infantry should fall into the flanks once no enemy is in front of it): own foot with nothing
                             # to do in the engage phase attacks an enemy that is in melee with own units, from the side
FREE_FRONT_M = 100.0         # ... "nothing to do": no free (unengaged, not routing) enemy this close, not in melee ...
FREE_IDLE_S = {"line1": 6, "line2": 30, "reserve": 45, "missile": 8, "hammer": 0, "shooter": 0}   # ... for this long (by
#                                role; Z13z7: "hammer" = idle cavalry, "shooter" = idle missiles with ammunition, both counted
#                                from IDLE_FLANK_S of standing idle)
FREE_FLANK_CAV = True        # Z13z7 (owner G13w6 field 1: "light and free units do not encircle yet, they just stand
FREE_FLANK_SHOOT = True      # around"; A1.7 hammer_left idle 4 min): idle hammer cavalry charges an enemy in melee from the
IDLE_FLANK_S = 20            # rear, idle missiles with ammunition shoot one from its flank, after this long standing idle
FREE_CAV_GEN_M = 300.0       # ... the cavalry only while no free enemy cavalry is this close to the own general (simulator:
#                                else the enemy cavalry rode to the general)
MISSILE_FLANK_FREE = True    # Z13z7 (G13w6: "Missiles flank A1.8: slots lay on those of Hammer left waits, shifted back by
#                                55 m" 20 times, the skirmishers ran away from the fight): the missiles' flank place is a free
#                                point beside the end of the line (never shifted), shooting starts within range + 120 m
FREE_REACH_M = 260.0         # ... target in melee with own units within this distance
FREE_RESERVE_FREE_M = 320.0  # the reserve stays while a free enemy foot or cavalry unit is this close to the own army
FREE_PER_TARGET = 1          # at most this many free flankers per enemy
FREE_FLANK_MAX_S = 90        # a flank job ends after this long (or when the target routs, dies or is free again)
AGGR_LOW = 3               # Fighting spirit (zeal + brawler level) up to here: retreat in the endgame
AGGR_HIGH = 7              # from here: attack the rear and the weak in the endgame

# Siege, AI defends (plan B5, 2026-11-05 evening). SIEGE_WALL_THREAT_M 40 m confirmed by the owner (19:00,
# for now, he is testing). Tower range 160 m, upgraded 190 m (stated in rules.md).
SIEGE_OWN_ON_WALL_M = 6.0     # own unit this close to the wall line: stands on the wall (14:26: missiles 1 to 2 m)
SIEGE_DEPLOY_HOME_M = 90.0    # Z26a: a missile unit below takes its deployment wall place only when it stands this close to it
SIEGE_FOE_ON_WALL_M = 4.0     # enemy this close to the wall line: on the wall (in front of the wall they stand 7 m and more away)
SIEGE_WALL_THREAT_M = 25.0    # enemy on the wall or in the city this close: missiles come down (was 40 m)
# Wall by height (owner 2026-11-05 evening): a unit counts as on a wall or in a siege tower when it stands at least
# SIEGE_WALL_HEIGHT_M higher than the ground at its own position. The two distance limits above are only the fallback
# when no height is available (old bridge or no ground sample near the unit).
SIEGE_WALL_HEIGHT_M = 8.0
SIEGE_GROUND_R_M = 60.0       # ground level = lower quartile of heights of units standing within this radius
SIEGE_GROUND_MIN_WALL_M = 15.0  # only units this far from the wall line count as ground samples
SIEGE_WALL_MELEE_M = 20.0     # infantry on the wall only fights enemies on the wall this close
SIEGE_FOE_MIN_M = 25.0        # missiles that came down stand at least this far from every enemy, still within range
SIEGE_GATE_NO_M = 30.0        # missiles below never stand closer than this to a gate ...
SIEGE_ROUTE_OFF_M = 12.0      # ... nor closer than this to the path from a gate to the square
SIEGE_SHIP_LEASH_M = 30.0     # ships stay this close to their starting place in the harbour
SIEGE_IN_RANGE_K = 0.95       # missiles shoot only at targets up to this share of their range (they do not walk)
SIEGE_BLOCK_IN_M = 25.0       # block this far inside on the path from the gate to the square
SIEGE_BLOCK_ENGAGE_M = 40.0   # block attacks enemies in the city that are this close to its place
SIEGE_RESERVE_REACT_M = 150.0 # reserve and cavalry attack enemies in the city that are this close
SIEGE_SQUARE_REACT_M = 60.0   # unit at the square attacks enemies this close
SIEGE_GENERAL_REACT_M = 50.0  # general attacks only enemies that are this close and already engaged
# Blocks only at the gates that count (owner 19:00): at the gate the enemy is nearest to, and at every gate
# that is at most SIEGE_GATE_EXTRA_M farther from the enemy or has an enemy within SIEGE_GATE_CLOSE_M. A gate stays
# threatened until it is SIEGE_GATE_HYST_M beyond these limits (no back and forth of the block).
SIEGE_GATE_EXTRA_M = 120.0
SIEGE_GATE_CLOSE_M = 200.0
SIEGE_GATE_HYST_M = 60.0
SIEGE_SEEN_S = 120             # last seen enemies count for the gates this long
# Game test 22:42 (ladders): the archers stayed on the wall until the enemy stood on it and then hung in melee, nobody went up
# to meet the ladders, the block left its gate on a directive. Now: enemy foot at the foot of the wall counts early,
# heavy infantry goes up to the ladders on its own, blocks keep their gate, archers on the wall stand still.
# Z1b (siege 2, 06.11. 11:44): E1.3 went from 31 m outside to the top of the wall within about 2 s of reaching 12 m, so the
# archers 30 to 45 m away never came down for it and were caught in melee. Now enemy foot counts at 30 m, and ladder enemies
# already on top count for the 45 m rule too.
SIEGE_LADDER_BASE_M = 30.0     # enemy foot this close to the wall line (outside) and walking towards it: ladder (was 12 m)
SIEGE_LADDER_NEAR_M = 12.0     # enemy foot this close to the wall line (outside) or on it: ladder, moving or not
SIEGE_LADDER_APPROACH_MS = 1.0 # "walking towards the wall": wall distance shrinks by at least this many m/s over 2 s
SIEGE_LADDER_THREAT_M = 45.0   # missiles on the wall come down when a ladder enemy is this close to them (before melee)
SIEGE_WALLDEF_MAX = 4          # at most this many own infantry units go up to meet ladders and towers (Z13u: was 3)
SIEGE_WALLDEF_KEEP_M = 80.0    # a wall defender stays while a ladder enemy is this close to its place ...
SIEGE_WALLDEF_HOLD_S = 40      # ... and this many seconds longer
SIEGE_WALL_HOME_TOL = 20.0     # units on the wall that are this close to their place just stand (halt, fixed facing)
SIEGE_WALL_WIDTH_ON = False    # Z13a: wall units get an order width; Z13u: off (G13r: a fixed width kept TWAI's units from docking)
SIEGE_WALL_RANKS_MISSILE = 1   # Z13a: ranks of a missile unit on the wall (width = men / ranks * SIEGE_WALL_M_PER_MAN)
SIEGE_WALL_RANKS_INF = 2       # Z13a: ranks of an infantry unit on the wall (try in G13, set in Z13b)
SIEGE_WALL_M_PER_MAN = 1.0     # Z13a: metres of wall per man in one rank
SIEGE_WALL_WIDTH_MIN = 8.0     # Z13a: never narrower than this
SIEGE_WALL_STRAIGHT_TOL_M = 3.0   # Z13a: wall pieces within this of the straight line through the place count as one straight section
SIEGE_DOCK_PROBE_NORMAL_S = 20 # Z13a: with twai_dockprobe_an.txt wall units first keep the normal width this long, then get the long one
# Z13u (record battle G13r, claude/Befund_Aufzeichnung_G13r.md): wall places on the walkway (hint line 28), facing towards the
# dock line (hint line 35), orders without facing and width so that the game docks the unit, towers by their deck ETA.
SIEGE_WALL_FREE = True         # wall orders carry only the point on the walkway (no facing, no width)
SIEGE_WALL_SNAP_W = 13.0       # width on the walkway at most this: the game has docked the unit (G13r: 5-13 m)
SIEGE_WALL_SNAP_WAIT_S = 10    # ... "not docked" is logged when the unit stood this long on its place and is still wider
SIEGE_WALL_TURN = True         # after the dock one turn order (facing + the game's width) if the facing is off by more than
SIEGE_WALL_TURN_DEG = 45.0     # ... this many degrees; if the turn makes the unit wider again, no more turn orders this battle
SIEGE_WALL_WIDTH_MAX = 12.0    # width of the turn order at most this
SIEGE_WALL_UP_S = 60           # infantry sent onto the walkway that is not up after this long waits at the foot (the old way)
SIEGE_RUN_MS = 3.5             # own infantry running to the stair foot
SIEGE_STAIRS_S = 20            # G13r: 6 to 20 s from the stair foot to the walkway
SIEGE_UP_MARGIN_S = 25         # infantry goes up when the deck ETA <= walk + stairs + this (Z13y: was 15)
SIEGE_DOCK_UNITS = 2           # infantry units per tower dock: one on the dock facing out, one beside it facing the dock
SIEGE_DOCK_FLANK_M = 14.0      # ... the second one this far along the walkway
SIEGE_FALLBACK_ON = True       # Z13z9 (owner 09.11.: "street fight only once the walls are in the enemy's hands, e.g. most
#                                units on the walls flee; a tactical retreat: one unit holds the enemy while all others fall
#                                back"): sticky "walls lost" when SIEGE_FB_BROKE_K of the units that stood on the wall broke
#                                (at least SIEGE_FB_BROKE_MIN) with enemy foot inside or on the wall, or when a gate is broken
#                                and SIEGE_FB_GATE_FOES enemy foot units are inside. Then the defence falls back passage by
#                                passage of the game's street layout towards the square: the passage on the way from the
#                                enemy to the square that is farthest from the square and at least SIEGE_FB_AHEAD_M ahead of
#                                every enemy; one rearguard (melee in contact, else nearest) holds the enemy SIEGE_FB_REAR_S
#                                seconds; the others stand across the passage, missiles SIEGE_FB_MISSILE_BACK_M behind it,
#                                cavalry and the general further back. The next passage once the enemy is at the line and a
#                                line unit breaks, or the enemy is past it.
SIEGE_FB_BROKE_K = 0.5
SIEGE_FB_BROKE_MIN = 2
SIEGE_FB_GATE_FOES = 3
SIEGE_FB_AHEAD_M = 50.0
SIEGE_FB_REAR_S = 45
SIEGE_FB_HOLD_M = 30.0
SIEGE_FB_MISSILE_BACK_M = 35.0
SIEGE_FB_CAV_BACK_M = 70.0
SIEGE_KEEP_BELOW = 1           # Z13z8: at least this many reserve fighters never go up to the wall (they meet a breach below)
SIEGE_WALL_LOST_N = 2          # Z13z8: after this many own units broke on the wall within SIEGE_WALL_LOST_M ...
SIEGE_WALL_LOST_M = 70.0
SIEGE_WALL_LOST_S = 240        # ... in this many seconds, no more foot goes up there
SIEGE_CHOKE_UP = False         # Z13z8 (G13w7: the passage holder A1.2 went 120 m up to the wall and broke): passage holders
#                                stay in their streets (Z13z7 sent them up when nobody else was free)
SIEGE_DOCK_FAR_M = 60.0        # Z13z8: a held dock (carrier no longer recognised) counts only while its unit is this near
SIEGE_DOCK_HOLD_S = 90         # a dock stays a dock this long after its tower was last seen (the pusher widens after docking)
SIEGE_ARCHER_SHIFT_S = 45      # missiles near a dock move along the walkway when the deck ETA is at most this (Z13z3: was 30) ...
SIEGE_ARCHER_CLEAR_M = 80.0    # ... to a place at least this far from every dock (owner rule: up but away from the melee;
                               # Z13z3, G13w2: "a few wall pieces away, else too close to the melee": was 50) ...
SIEGE_ARCHER_CLEAR_SHORT_M = 60.0  # ... this far for missiles with a range under 120 m (javelins, they must still reach) ...
SIEGE_ARCHER_SHIFT_MAX_M = 220.0  # ... at most this far along the walkway, never past a dock (Z13z3); no such place: they
                               # come down as before
SIEGE_WALL_SHARE_M = 25.0      # Z13z3: two wall units whose places are this close share one wall section (G13w2: A1.26 and
                               # A1.30 both at (-42, -286), both hardly shot): the second one moves to a free place
SIEGE_UNSHARE_MAX = 1          # ... at most this many times per battle ...
SIEGE_UNSHARE_GAP_S = 60       # ... this far apart (the game may put it beside a mate again: then it keeps that place)
SIEGE_NO_REFORM_M = 40.0       # Z13z3: in sieges no "Reform the Line!" (steady_retreat) and no disengage repeats for units
                               # on the wall or this close to the wall line (G13w2: reform on the tower ladder and at the
                               # top made the men climb down halfway; the march repeats pulled fighting units off the wall)
SIEGE_ATT_NO_FORM_M = 25.0     # Z13z3: siege attack: no formation toggles at all for own units this close to the wall line
SIEGE_WALL_SETTLE_S = 20       # a wall unit that gets no closer than 5 m to its place for this long settles where it stands
# Z13y (game test G13u 07.11., the owner; claude/Nachtrag_Z13y.md): the game's own battle scripts put units onto the wall with
# unitcontroller:occupy_zone (bridge o=ID,zone); a goto_location point move never climbed (infantry waited at the foot of
# the wall, archers lost the slots they had been deployed in). Missiles on the wall shoot at will, blocks only where the
# attack really comes, reserve and general near the fight, phalanx off on the march.
SIEGE_ZONE_ON = True           # wall places by occupy_zone when the bridge reports cap zone (pack with the Z13y bridge)
SIEGE_ZONE_UP_S = 90           # a unit sent up by occupy_zone that is not on the wall after this long: the old fallback
SIEGE_ZONE_ARRIVE_M = 35.0     # a unit on the wall this close to its zone point has arrived (a docked unit spans the zone)
SIEGE_ZONE_LEFT_S = 3          # a held wall unit counts as off its place after this many ticks off the wall or away
# Z13z2 (G13w 08.11., owner: the archers walked to the right wall but did not snap into the slots and hardly shot): the
# one pure halt after occupy_zone stopped the slotting and the unit never shot again (ammunition constant for minutes with
# enemies at 75-130 m; G13u2: A1.11 shot from its deployed slots, after occupy_zone + halt at 23:42:11 never again). Units
# that took their place by occupy_zone get no halt, only no orders; the halt stays for units deployed on the wall.
SIEGE_ZONE_LEFT_ZONE_S = 10    # ... a unit that came by occupy_zone only after this many (on the stairs it reads off the wall)
SIEGE_ZONE_SETTLE_S = 8        # a unit on the wall this long after its occupy_zone that stands still is where the game put it
SIEGE_ZONE_STILL_S = 4         # ... still = speed over this many ticks ...
SIEGE_ZONE_STILL_MS = 0.4      # ... below this (m/s)
SIEGE_FIRE_CHECK_S = 20        # a held wall missile unit with an enemy outside in range that used no ammunition this long ...
SIEGE_FIRE_CHECK_K = 0.9       # ... (enemy within this times its range) ...
SIEGE_FIRE_CHECK_GAP_S = 60    # ... gets occupy_zone at its own place (wakes it), at most every this many ticks ...
SIEGE_FIRE_CHECK_MAX = 3       # ... and this many times per battle
SIEGE_WALL_ATTACK = False      # missiles on the wall get no attack orders: they shoot at will from their slots (G13u: attack
                               # orders on the towers and Claude's directive pulled A1.10, A1.11, A1.13 back into the dock fight)
SIEGE_PATH_K = 1.3             # the way through the streets to the stairs is about this times the straight distance
SIEGE_DOCK_PROBE_ON = False    # the Z13a dock probe is retired (G13u: twai_dockprobe_an.txt re-added routing units every second)
SIEGE_GATE_FOOT_M = 150.0      # enemy foot outside this close to a gate, and nearer to it than to every fight sector (a tower
                               # dock, ladders), keeps its block (G13u: the ram E1.4 was recognised only 14 s before the South
                               # gate, its block had to stand there already) ...
SIEGE_GATE_INSIDE_M = 80.0     # ... or enemies inside on the ground this close to the gate
SIEGE_GATE_WALL_M = 60.0       # ... or enemies on the wall this close (they can come down and take the gate, rules.md)
SIEGE_GATE_KEEP_S = 30         # a gate keeps its block this long after its last reason
SIEGE_BLOCK_W = 22.0           # block width: the front parallel to the wall across the gate opening (owner G13u)
SIEGE_FOCUS_ETA_S = 600        # tower and ladder docks with a deck ETA up to this are fight sectors (every approaching tower:
                               # with 150 s the ram became the only sector and the West wall archers walked off to it)
SIEGE_SECTOR_R = 120.0         # enemy foot this close to a sector point makes its threat
SIEGE_SECTOR_KEEP_S = 25       # a fight sector stays this long after it was last seen (the list must not flicker)
SIEGE_RESERVE_STEP_M = 15.0    # reserve units at the same sector stand this far apart along the wall
SIEGE_GENERAL_SAFE = True      # Z13z10: the general in the siege defence never attacks, runs clear in melee, stands behind
SIEGE_GEN_CLEAR_M = 40.0       # the real fight at least this far from every enemy inside (siege_general_spot)
SIEGE_GENERAL_BEHIND_M = 55.0  # the general stands this far behind the main fight sector, inside
SIEGE_BEHIND_BLOCK = True      # Z13z11f (owner 09.11. 20:38, G13w10: "the general must fall back faster, he was caught and destroyed;
SIEGE_BB_MISSILE_M = 20.0      # he must always stand behind the next street blockade, and so must all missiles, right behind it, as soon
SIEGE_BB_STEP_M = 15.0         # as they come down from the walls and touch the ground; one archer unit was ordered back and forth on the
SIEGE_BB_GEN_M = 45.0          # ground"): the next street blockade = the own block, passage holder or fall back line on the way from the
SIEGE_BB_GEN_CLEAR_M = 50.0    # foremost enemy (else the main fight) to the square, the square at last. Missiles on the ground stand
SIEGE_BB_OVERRUN_M = 20.0      # SIEGE_BB_MISSILE_M behind it along the street (one behind the other, SIEGE_BB_STEP_M apart), the general
#                                SIEGE_BB_GEN_M behind (and behind the last missiles), at least SIEGE_BB_GEN_CLEAR_M from every ground
#                                enemy inside (else farther back). One fixed spot per blockade: a new order only when the blockade
#                                changes (it falls, or the enemy gets past it by SIEGE_BB_OVERRUN_M) or an enemy comes too near.
#                                No attack orders for these missiles (they shoot at will from the spot); the general runs, never fights.
SIEGE_SQUARE_FOE_M = 300.0     # a unit holds the square only while enemies are inside on the ground this close to it
SIEGE_MISSILE_UP = True        # missiles below go up onto a free wall place near the fight (only with occupy_zone)
SIEGE_MISSILE_UP_WAIT_S = 60   # ... not sooner than this after they came down
SIEGE_IDLE_WALL_S = 45         # missiles on the wall without an enemy in range this long move along the wall to the fight
SIEGE_GUARD_DOCK = False       # guard mode for dock defenders (bridge cap guard; off until a game test shows that it helps)
SIEGE_PLANNER_R = 30.0         # wall mode planner: radius of the game AI's defend_position around the wall place
SIEGE_SKIRMISH_ON = True       # Z13z (owner G13u2): missiles near a way in skirmish (bridge cap skirmish), the game keeps
                               # them out of melee; they no longer come down and go up again by TWAI's orders
SIEGE_SKIRMISH_R = 70.0        # ... within this distance of a way in: a docked tower with enemy foot near it, a ladder enemy,
                               # an enemy on the wall or in the city, a broken gate with enemy foot near it
SIEGE_SKIRMISH_KEEP_M = 20.0   # ... and keep it while a way in is within SIEGE_SKIRMISH_R + this (no flicker at the edge)
SIEGE_BREACH_ETA_S = 10        # a tower dock is a way in from this deck ETA on (docked)
SIEGE_BREACH_FOOT_M = 120.0    # ... while enemy foot outside stands this close to the dock (more men can still come up)
SIEGE_BREACH_CLEAR_S = 15      # no way in near a skirmishing unit this long: skirmish off, back onto the wall grid
SIEGE_GRID_M = 25.0            # Z13z: wall grid, places on the walkway this far apart (owner rule: "grid of places")
SIEGE_WALL_DRAG = True         # Z13z4 (owner G13w3): units on their wall place get one order facing out, 3 ranks deep
SIEGE_WALL_DRAG_RANKS = 3      # ... (the walkway grid is three deep on each side; half the men faced inward)
SIEGE_WALL_DRAG_WAIT_S = 6     # ... after standing still this long on the place
SIEGE_WALL_DRAG_FOE_M = 40.0   # ... not while an enemy is this close
SIEGE_WALL_DRAG_MAX_M = 90.0   # ... width at most this
SIEGE_ARCHER_DOWN = True       # Z13z4 (owner G13w3): missiles come down inside instead of moving along the walkway
                               # (dock near, quiet section) and shoot from below with attack orders (focus: ladders, towers)
SIEGE_FORM_OFF_UP = True       # Z13z4: phalanx / defensive / shield formations off before a unit goes up onto the wall
OCCUPY_NOFORM_ON = True        # Z13v fix 21.12. (A1.5 got the phalanx on its way to take over a ram): no formation
#                                toggle for a unit with the occupy task (siege equipment crew)
SIEGE_FORM_UP_HOLD_S = 60      # Z13z5: ... and not on again for this long (G13w4: on/off every 6 s while it climbed)
SIEGE_OUT_GUARD = True         # Z13z5 (G13w4: A1.11 walked out of the West gate on its way up): defence foot outside the walls ...
SIEGE_OUT_S = 5                # ... for this long goes back in through the nearest gate
SIEGE_OUT_WALL_M = 12.0        # ... "outside" = on a walkable cell outside the ring and this far from the wall line
SIEGE_WALL_DOWN_ON = True      # Z13z6 (owner G13w5: on the wall archers do not evade, not even in skirmish mode): missiles
SIEGE_WALL_DOWN_M = 60.0       # on the wall come down when enemy foot on the wall, at a ladder or at a way in is this close ...
SIEGE_WALL_DOWN_CITY_M = 40.0  # ... or enemy foot in the city this close; below, skirmish keeps them out of melee
SIEGE_OWN_WALL_FAR_M = 20.0    # Z13z6: own unit this close to a wall line without a ground sample near: the map's low quarter
SIEGE_WALL_DRAG_GAME_OFF = True  # Z13z6: a unit the game deployed on the wall (on it at the first battle tick) is not drawn long
# Z13z7 (owner G13w6: the archers did not come down when the enemy came up, they got the attack order at once and
# fought on the wall): on the wall "in melee" means an enemy this close (CONTACT 25 m is the field value); between this and
# SIEGE_WALL_THREAT_M they still come down
SIEGE_WALL_CLOSE_DOWN = True
SIEGE_WALL_CONTACT_M = 10.0
SIEGE_DOWN_CONFIRM_S = 3       # Z13z7: a missile unit sent down counts as down only after this many ticks in a row below the
                               # wall and 6 m off the wall line (the reference point flickers on the stairs): until then only
                               # the move down, never an attack order (it would turn back up onto the walkway)
SIEGE_CHOKE_ON = True          # Z13z7 (owner G13w6: phalanx stood idle; on the wall or into the street chokepoints): idle
SIEGE_CHOKE_MAX = 2            # ... phalanx / pike / spear units of the reserve hold the narrowest passages of the game's
SIEGE_CHOKE_FROM_M = 40.0      # street layout (hint types 23 / 27) on the way from the attack to the square, this far from
SIEGE_CHOKE_GATE_M = 25.0      # the attack point at least, not this close to a gate (the gate block is there) ...
SIEGE_CHOKE_REACT_M = 25.0     # ... and fight enemies that come within this distance of the passage
SIEGE_CHOKE_KEEP_S = 30        # a passage is given up this long after it lay on no attack path any more
STREETCAV_ON = True            # SN3a (owner 12.11., Brundisium: "the cavalry could have used the streets in the north to hit
#                                the flank of my troops that fought the phalanx"): siege defence cavalry rides the street net
#                                into the rear of enemy foot our foot pins, 8 s melee, out to the last knot, again (twai_streetcav.py)
STREETNET_ON = True            # SN3b (owner 12.11.: "the tactician AND Claude should understand street networks and use
#                                them"): street net text with knot names, directives "via" knots / "route": "auto", Claude's
#                                groups survive the fall back (twai_streetnet.py); ON for the owner's game test
SIEGE_SHIPS_LAND = False       # Z13z11: OFF (three game tests G13w7, G13w8, G13w9 without one landing: point moves never moved a ship,
#                                with angle and width A1.16 sailed 435 m west along the coast and A1.15 drifted; lesson 19: hand it
#                                to the game AI instead of a fourth guess); the ships get no order at all now (the game AI keeps
#                                them). Was Z13z7 (owner G13w6: the defender ships did not land; a move onto the beach lands them, the
SIEGE_SHIP_HANDOVER = True     # Z13z11b (owner 09.11. 19:50: "TWAI sends the ships 50 m in front of the beach and hands them to the
#                                game AI; once the troops are unloaded, TWAI takes them over again; what matters is that the game
#                                really steers them in that time and can unload"): (1) sail: a move with angle and width to a
#                                water point SHIP_OFF_M off the town's beach (beach line 19, on the ship's side of it); (2) game:
#                                at the point (or stuck / after SHIP_SAIL_MAX_S) one o=ID,defend at the land end of the beach
#                                (the game AI planner steers and lands it), then hands_off: no TWAI line at all; if the planner
#                                does not move it SHIP_GAME_MOVE_M in SHIP_GAME_CHECK_S, o=ID,release (the plain game AI);
#                                (3) landed (owner 20:00: "the troops are unloaded when they are no longer available as a
#                                ship but as land units"): the bridge (Z13z11b) reads the kind of a ship every tick; once the
#                                unit is no ship any more (SHIP_LAND_TICKS ticks) or a new own land unit appears: SHIP_JOIN
SHIP_OFF_M = 80.0              # owner 09.12.: 80 m in front of the beach, cities and villages (50 m was too short in Taras)
SHIP_ARRIVE_M = 30.0
SHIP_SAIL_MAX_S = 150
SHIP_SAIL_STILL_S = 40
SHIP_GAME_CHECK_S = 60
SHIP_GAME_MOVE_M = 15.0
SHIP_LAND_TICKS = 1
SHIP_JOIN = True               # Z13z11d (owner 20:07: "as soon as there is one more unit among the land units, TWAI takes it over
SHIP_JOIN_M = 50.0             # at once and sends it at a run to the rest of the army"): every new own land unit after a ship
SHIP_JOIN_MAX_S = 120          # hand-over (and a ship unit that turned into a land unit) runs to the army (the centre of the own
#                                land units, inside the town in a siege), until within SHIP_JOIN_M or SHIP_JOIN_MAX_S; then a
#                                role like any land unit
SHIP_DEFEND_R = 40.0
SHIP_INLAND_M = 30.0
SHIP_SELF_LAND = True          # Z13z11e (owner 09.11. 20:27: "I would rather TWAI steers it"): the first SHIP_SELF_N ships (by id)
SHIP_SELF_N = 1                # are not handed over at the water point; TWAI itself sails them straight onto the beach point (the
SHIP_SELF_MAX_S = 60           # spot where the game AI beached A1.15 in G13w10), run, facing the land; landed troops as before;
SHIP_SELF_STILL_S = 15         # no landing in SHIP_SELF_MAX_S (or standing still twice) -> the game AI hand-over as before.
#                                One self ship and one game AI ship in the same battle: a direct comparison.
SIEGE_LAND_MAX_M = 500.0       # troops step off as a land unit): ships sail once to the harbour beach (hint type 19) nearest
SIEGE_LAND_LINK_M = 80.0       # Z13z9: a type-36 approach end this close to a beach line links it ...
SIEGE_LAND_TOWN_M = 150.0      # ... to the town when its other end is this close to the wall
SIEGE_LAND_BY_LINES = True     # Z13z9: landing points only on the game's beach lines, nearest to the ship first (landing_points)
SIEGE_DOWN_LOCK = True         # Z13z10: wall missiles going down get one fixed spot and no other order until they are below
SIEGE_DOWN_WALL_M = 35.0       # Z13z11 (owner G13w9: "they stay below, but must stand farther away, else they shoot from below into
#                                the wall (the arc of the missiles)"): the down spot keeps at least this from the wall (was 12 m)
SIEGE_DOWN_STAY = True         # Z13z11 (G13w9: A1.13 and A1.14 were down, then "back onto the wall grid" 190 m away): a unit that came
#                                down stays below (no regrid onto the wall)
SIEGE_FB_INSIDE = True         # Z13z11 (G13w9: "target of Fall back A1.10 / A1.1 in front of the city rejected" every second): a fall
#                                back spot outside the walls is moved inside towards the square
SIEGE_DOWN_LOCK_S = 45         # ... at most this long (then one new spot)
SIEGE_BELOW_NO_CLIMB = True    # Z13z10: once down, attack orders only on targets inside the city or on the wall
SIEGE_SHIP_ANGLE = True        # Z13z10: ship landing moves carry angle and width (goto_location_angle_width, as sc_siege_of_carthage)
SIEGE_SHIP_WIDTH_M = 10.0      # ... width at least this (the Carthage ships use 10.4 m)
SIEGE_LAND_RETRY_S = 40        # to the town's entry (type 30) or the square, again if they did not move, at most 3 times
SIEGE_UNSHARE_MAX_M = 60.0     # Z13z7 (record replay: the fire check moved a unit 168 m along the walkway): unshare at most
                               # this far, and only to a place within range of the enemy it should shoot
PHALANX2_ON = True             # PH1 (owner 12.11.: "the phalanx did not have its formation active"): twai_phalanx.py
#                                decides alone for phalanx keys (json names): belief on/off/unknown, passive speed evidence,
#                                no probe toggles, refusal on the wall only until back on the ground. Off = PHAL_* and Z15b
PHAL_SLOW_K = 0.65            # a unit with a phalanx ability that marches far at less than this share of its gait speed ...
PHAL_SLOW_TICKS = 6            # ... for this many ticks in a row (speed over 8 s) is in phalanx (the game AI's deployment):
PHAL_CHECK_S = 10              # TWAI switches it off once and checks after this long: faster by PHAL_FAST_K = it was phalanx,
PHAL_FAST_K = 1.3              # otherwise it switches back (slow for another reason)
PHAL_RETRY_S = 180             # no new try for this unit within this long
PHAL_NEED_M = 60.0             # only on marches longer than this
#                                (on the wall) or goes into the missiles below (archers that do not get back onto the wall)
SIEGE_STUCK_S = 4              # missiles below that have moved less than IDLE_MOVE_M this long while an enemy is in contact
#                                fight it instead of getting a new march order (Z1b: "Disengage ... repeated" 15 times)
SIEGE_SHIPS_COMMAND = False    # the executor never commands ships (twai_exec: "ships are never touched", bridge ctl 0):
#                                the tactician gives them no group, they stay with the game AI (Z1b: 32 E501 per battle)
SIEGE_BLOCK_LEASH_M = 25.0     # Claude may not move a block further from its place than this ...
SIEGE_BLOCK_ATTACK_M = 50.0    # ... nor let it attack an enemy further than this from its place
# Sally only on Claude's directive (owner 18:15): without any enemy cavalry 1 to 2 missile units (not from
# the wall) and 1 to 2 infantry units may go out, cavalry too. If the enemy has cavalry, the ratio counts (the owner
# 19:00): cavalry may go out when the own cavalry is at least SIEGE_SALLY_CAV_RATIO times as strong as the
# enemy's (strength ~ recruitment cost times remaining share of the men, own general does not count,
# enemy general does). Outside: cavalry first, distance to the infantry, hit and run (cycle of the executor).
SIEGE_SALLY_MISSILE = 2
SIEGE_SALLY_INF = 2
SIEGE_SALLY_CAV_RATIO = 1.5
SIEGE_SALLY_AVOID_M = 60.0    # cavalry outside evade free enemy infantry that comes this close ...
SIEGE_SALLY_BACK_M = 90.0     # ... and ride this far away from it
SIEGE_CITY_INSIDE_MIN = 0.7   # city map is right only when this many defenders stand inside or on the wall
SIEGE_ZONE_TOL = 5.0          # map units (10 m) of tolerance at the edge of the deployment zones

# Z15b: names from twai_abilities.json (DeI keys), used when the file is missing
ABILITY_NAMES = {"dylans_test_1": "Defensive Formation", "dylans_test_2": "Phalanx", "steady_retreat": "Reform the Line!",
                 "a_mp_test_12": "Concentrate Fire", "form_flying_wedge": "Flying Wedge",
                 "form_cavalry_testudo": "Cavalry Testudo", "form_testudo": "Testudo",
                 "cantabrian_circle": "Cantabrian Circle"}
PHALANX = ("dylans_test_2", "form_hoplite_phalanx", "form_pike_wall")
DEFENSIVE = ("dylans_test_1", "form_hollow_square", "form_pike_square")
SHIELD = ("form_testudo", "form_shield_wall", "form_testudo_defensive", "form_shield_screen", "form_cavalry_testudo")
WEDGE = ("form_flying_wedge", "form_diamond")
REFORM = ("steady_retreat",)
CIRCLE = ("cantabrian_circle",)

ROLES = ("line1", "line2", "reserve", "hammer_left", "hammer_right", "missile", "ambush", "guard", "general")

BATTLEPLAN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["intent", "keep_plan"],
    "properties": {
        "intent": {"type": "string"},
        "keep_plan": {"type": "boolean"},
        "directives": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["unit", "action"],
            "properties": {"unit": {"type": "string"},
                           "action": {"type": "string", "enum": ["attack", "move", "hold", "release_to_engine",
                                                                 "assault", "ability"] + ([RW.ACTION] if RW.RETREAT_WD_ON else [])},
                           "ability": {"type": "string", "enum": list(GA.ABILITY_ENUM)},
                           "target": {"type": "string"},
                           "x": {"type": "number"}, "z": {"type": "number"},
                           "attack_from": {"type": "string", "enum": ["flank", "rear"]},
                           "via": {"type": "array", "items": {      # RT: street knots to walk in this order (siege attack)
                               "type": "object", "additionalProperties": False, "required": ["x", "z"],
                               "properties": {"x": {"type": "number"}, "z": {"type": "number"}}}},
                           "seconds": {"type": "number"}}}},
        "posture": {"type": "string", "enum": ["attack", "defend"]},
        "anchor": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        "face": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        "roles": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["unit", "role"],
            "properties": {"unit": {"type": "string"}, "role": {"type": "string", "enum": list(ROLES)}}}},
        "ambush_point": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        "ambush_trigger_m": {"type": "number"},
        "hammer_side": {"type": "string", "enum": ["left", "right", "both"]},
        "min_reserve": {"type": "integer"},
        "key_terrain": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "x", "z", "use"],
            "properties": {"name": {"type": "string"}, "x": {"type": "number"}, "z": {"type": "number"},
                           "use": {"type": "string", "enum": ["hold", "take", "hide", "avoid", "anchor_flank"]}}}},
    },
}


# ---------------------------------------------------------------- Geometry

from twai_unitq import dist_pt as dist
from twai_unitq import alive_strict   # P2b T16 M3


def norm(dx, dz):
    d = math.hypot(dx, dz)
    return (dx / d, dz / d) if d > 1e-6 else (0.0, 0.0)


from twai_unitq import xz_pos as pos


def centroid(pts):
    pts = list(pts)
    if not pts:
        return (0.0, 0.0)
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


from twai_unitq import add_scaled1 as add   # P2b T07 s8
from twai_unitq import ang_diff as adiff   # P2b T08 M3


from twai_unitq import dot2 as dot


from twai_unitq import facing_vec
from twai_unitq import db_range   # owner 12.12.: the database range counts first


def bearing_to(a, b):
    """Z13u: bearing (degrees, like the bridge: atan2(dx, dz)) from point a to point b, None if they coincide."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 1e-6 and abs(dz) < 1e-6:
        return None
    return math.degrees(math.atan2(dx, dz)) % 360.0


def angle_between(a, b):
    """Angle between two directions in degrees."""
    na, nb = norm(*a), norm(*b)
    c = max(-1.0, min(1.0, dot(na, nb)))
    return math.degrees(math.acos(c))


def seg_point_dist(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1])
    l2 = dot(ab, ab)
    if l2 < 1e-6:
        return dist(p, a)
    t = max(0.0, min(1.0, dot((p[0] - a[0], p[1] - a[1]), ab) / l2))
    return dist(p, (a[0] + ab[0] * t, a[1] + ab[1] * t))


# ---------------------------------------------------------------- Unit data

def attfix1_roles(data):
    """ATTFIX1: map a raw class role (an old build, class not yet in twai_units_build.ROLE_BY_CLASS) to its role. Only a role
    that is a class key and no role value is touched, so a Rome II set (all roles already mapped) stays as it is. Returns
    the number of entries changed."""
    try:
        from twai_units_build import ROLE_BY_CLASS as rbc
    except Exception:
        return 0
    roles = set(rbc.values())
    n = 0
    for d in (data or {}).values():
        r = d.get("role") if isinstance(d, dict) else None
        if r in rbc and r not in roles:
            d["role"] = rbc[r]
            n += 1
    return n


class UnitDB:
    def __init__(self, path=None, data=None, maps=None, set_name=None, set_note=None, abil_path=None):
        """Z18d: maps = scale maps of the mod set (twai_unitsets.json): adds armour_ref and melee_ref (reference-set
        scale) to every unit; set_name/set_note name the mod set for the log and Claude's briefing; abil_path =
        the set's twai_abilities_<SET>.json."""
        self.data = data if data is not None else {}
        if path and not data:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except (OSError, ValueError):
                self.data = {}
        self.set_name, self.set_note = set_name, set_note
        attfix1_roles(self.data)   # ATTFIX1: a unit json built before the class map knew art_siege keeps the raw class as role
        if maps:
            import twai_unitset
            twai_unitset.add_ref_values(self.data, maps)

        self.abil = dict(ABILITY_NAMES)
        self.abil_path = None
        if path:
            self.abil_path = abil_path or os.path.join(os.path.dirname(os.path.abspath(path)), "twai_abilities.json")
            try:
                with open(self.abil_path, "r", encoding="utf-8") as f:
                    for k, v in json.load(f).items():
                        if isinstance(v, dict) and v.get("name") and "\n" not in v["name"]:
                            self.abil[k] = v["name"]
            except (OSError, ValueError):
                pass

    def ability_name(self, key):
        """Z15b: real game name of an ability (dylans_test_1 = Defensive Formation)."""
        n = self.abil.get(key)
        return "%s (%s)" % (n, key) if n and n.lower().replace(" ", "_") != key else key

    def get(self, typ):
        return self.data.get(typ) or {}

    @staticmethod
    def armour_ref(d, default=0):
        """Z18d: armour on the reference scale (dei = TWAI + DeI) for thresholds; raw armour without a scale map."""
        v = d.get("armour_ref")
        if v is None:
            v = d.get("armour")
        return default if v is None else v

    def role_of(self, u):
        d = self.get(u["type"])
        if d.get("role"):
            return d["role"]
        k = u.get("kind")
        if UNK1_ON and not d and k != "ship":   # UNK1 (13.12.): a type without unit data (mods): role from its key;
            # never a ship (ship keys have no unit data: "Afr_Archers_Five" stays a ship, LND1/SEA read role "ship")
            g = guess_role(u.get("type"), k)
            if g:
                return g
        return {"cav": "shock_cav", "ranged": "missile_inf", "ship": "ship"}.get(k, "melee_inf")


# UNK1 (owner 13.12.2026, player tests with Pantheon and other unit mods): a unit type without unit data got its role
# from the bridge kind alone (cav -> shock_cav, ranged -> missile_inf, else melee_inf): spears and pikes unseen, javelin
# riders as shock cavalry. Now the type key is read first (guess_role), and each battle logs the types without data
# once ("UNK1:", Tactician.observe -> unk1_check) and reports them to twai_errors.txt (E208) when a diag is attached.
UNK1_ON = True
UNK1_WARN_SHARE = 0.2      # owner 13.12.: this share of one side's units without data: a loud warning
UNK1_KEYS = (              # (role, substrings of the lower case type key), first match wins; kind decides foot / rider
    ("elephant", ("eleph",)), ("chariot", ("chariot",)),
    ("artillery", ("ballist", "onager", "catapult", "bolt_thrower", "scorpio")),   # "scorpion" (ships) is skipped below
    ("missile_cav", ("horse_arch", "h_arch", "hippotox", "horse_jav", "cav_jav", "jav_cav", "skirm_cav", "hippakont")),
    ("pike_inf", ("pike", "sarissa", "phalang", "phalanx", "pezhet", "pezet", "hypasp")),
    ("javelin_inf", ("jav", "peltast", "velit", "akont")),                 # a spear thrower skirmisher is no spear unit
    ("missile_inf", ("arch", "bow", "toxot", "sagitt", "sling", "fundit", "sphendon", "skirm", "missile")),
    ("melee_inf", ("sword", "legionar", "axemen")),                      # explicit, so "Thureos_Sword" is no spear
    ("spear_inf", ("spear", "hoplit", "hoplo", "thureo", "doru", "lonch", "_hop", "levies", "militia")),
)
UNK1_RIDER = ("cav", "horse", "equit", "hipp", "rider", "camel")
UNK1_SPEAR_ON = True       # W0.2: the spear / pike modules ask role_of for a type without unit data (default True)


def guess_role(typ, kind=None):
    """UNK1: a role from the type key, or None. Rider roles only for riders (kind cav or a rider word in the key),
    foot roles only for foot (a "spear" in a cavalry key stays a rider). Measured on the unit data
    (twai_dev/tools/twai_unk1_eval.py). Hoplites stay spear_inf here (is_spear holds for both; in DeI most are role
    pike_inf, which twai_pikes.unk_kind answers as "hoplite")."""
    k = str(typ or "").lower()
    if not k:
        return None
    rider_unit = kind == "cav" or any(w in k for w in UNK1_RIDER)
    for role, keys in UNK1_KEYS:
        if not any(x in k for x in keys):
            continue
        if role == "artillery" and not any(x in k for x in ("ballist", "onager", "catapult", "bolt_thrower")) and (
                "scorpion" in k or any(x in k for x in ("arch", "sling", "bow", "skirm", "jav"))):
            continue       # a Scorpion ship or ship marines ("Archers_Three_Scorpio"), not a Scorpio engine
        if role in ("elephant", "chariot", "artillery"):
            return role
        if role == "missile_cav":
            if rider_unit:
                return role
            continue
        if rider_unit:
            return "missile_cav" if role in ("javelin_inf", "missile_inf") else None
        return role
    return None


def is_cav(role):
    return role in ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")


def is_missile(role):
    return role in ("missile_inf", "missile_cav", "artillery", "javelin_inf")


def is_spear(d, role):
    """Spear or pike: the json flag or the role. W0.2: a type WITHOUT unit data (d empty, its role guessed by UNK1)
    counts only while UNK1_SPEAR_ON. Fix 14.12.: the gate holds only while UNK1_ON (no guessed role without it),
    so UNK1_ON and UNK1_SPEAR_ON off is the state before (test_twai_sp1 any_side)."""
    if d.get("spear"):
        return True
    return role in ("spear_inf", "pike_inf") and (bool(d) or UNK1_SPEAR_ON or not UNK1_ON)


def matchup(db, a, ra, e, re_):
    """How good is own unit a against enemy e in melee? Larger = better. Rough, but based on real values."""
    da, de = db.get(a["type"]), db.get(e["type"])
    ma, md = da.get("melee_attack", 8), da.get("melee_defence", 8)
    ea, ed = de.get("melee_attack", 8), de.get("melee_defence", 8)
    wa, we = da.get("weapon") or {}, de.get("weapon") or {}

    def bonus(w, target_role, td):
        if is_cav(target_role) and target_role != "general":
            return w.get("v_cav") or 0
        if target_role in ("elephant", "chariot"):
            return w.get("v_large") or 0
        return w.get("v_inf") or 0

    def hit(att, w, b, deff, arm, sh, ref=None):
        # Z18d: damage and armour on the reference scale (Venator's are about x5 / x14 of DeI's)
        dmg = ref if ref is not None else (w.get("damage") or 20) + (w.get("ap") or 0)
        return (att + b) - 0.6 * (deff + (sh or 0)) + 0.15 * dmg - 0.08 * (arm or 0)

    pa = hit(ma, wa, bonus(wa, re_, de), ed, UnitDB.armour_ref(de, None), de.get("shield_def"), da.get("melee_ref"))
    pe = hit(ea, we, bonus(we, ra, da), md, UnitDB.armour_ref(da, None), da.get("shield_def"), de.get("melee_ref"))
    men_a = max(1, a["men"]) * (da.get("hp") or 60)
    men_e = max(1, e["men"]) * (de.get("hp") or 60)
    score = (pa - pe) + 6.0 * math.log(men_a / men_e)
    # rock-paper-scissors
    if is_cav(ra) and is_spear(de, re_):
        score -= 15
    if is_spear(da, ra) and is_cav(re_):
        score += 10
    if is_cav(ra) and is_missile(re_):
        score += 12
    if is_missile(re_) and not is_cav(ra):
        score += 4
    if re_ == "general":
        score += 3
    if LARGE_ON:
        score += LG.mass_bonus(da, ra, de, re_)   # L4c: an elephant is more than its 13 men
    return score


def order_preserving_assign(own, foes, score, max_per_foe=2, second_penalty=8.0):
    """Assigns own units (sorted by position) to enemy units (sorted by position) in order.
    No crossings. Each enemy at most max_per_foe; the second attacker costs second_penalty.
    Returns {own_id: foe_id} (own units without a good opponent stay free)."""
    slots = []
    for f in foes:
        for k in range(max_per_foe):
            slots.append((f, k))
    n, m = len(own), len(slots)
    NEG = -1e9
    # dp[i][j]: best value with the first i own units and the first j slots
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    ch = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0]
        ch[i][0] = 1
        for j in range(1, m + 1):
            best, c = dp[i][j - 1], 2           # slot j stays empty
            if dp[i - 1][j] > best:
                best, c = dp[i - 1][j], 1        # own unit i stays free
            f, k = slots[j - 1]
            s = score(own[i - 1], f) - (second_penalty if k else 0.0)
            v = dp[i - 1][j - 1] + s
            if v > best:
                best, c = v, 3
            dp[i][j] = best
            ch[i][j] = c
    out = {}
    i, j = n, m
    while i > 0:
        c = ch[i][j] if j > 0 else 1
        if c == 3:
            out[own[i - 1]["id"]] = slots[j - 1][0]["id"]
            i, j = i - 1, j - 1
        elif c == 2:
            j -= 1
        else:
            i -= 1
    return out


# ---------------------------------------------------------------- Tactician

class Tactician:
    def __init__(self, db, log=None):
        self.db = db
        self.log = log or (lambda s: None)
        self.plan = None
        self.roles = {}
        self.phase = "form"
        self.phase_since = 0
        self.anchor = None
        self.face = None
        self.step_since = 0
        self.assign = {}          # own -> (foe, since)
        self.melee_since = {}     # own -> tick
        self.hist = {}            # id -> [(tick, men)]
        self.init_men = {}
        self.relief = {}          # old unit -> new unit
        self.retreating = {}      # old unit -> tick
        self.hammer_wp = {}       # id -> list of waypoints
        self.ability_on = {}      # id -> key
        self.gabil = GA.GenAbil(self.log, getattr(db, "abil_path", None))   # Z23: abilities of the general
        self.ability_t = {}
        self.abil_bad = set()     # Z13z5: (id, key) the game refused ("does not support this special ability")
        self.form_up_t = {}       # Z13z5: id -> tick its formation went off because it goes up onto the wall
        self.out_t = {}           # Z13z5: id -> tick since it stands outside the walls (siege defence)
        self.out_bad = []         # Z13z5: wall places whose way up led a unit out of the city
        self.out_told = set()
        self.reform_t = {}
        self.events = []
        self.last_ask = None
        self.ask_reasons = []
        self.seen_enemies = set()
        self.lost_line1 = set()
        self.general_dead = False
        self.general_rescue = None
        self.tick = 0
        self.last_groups_sig = None
        self.notes = {}           # id -> short status for display and log
        self.directives = {}      # id -> (directive from Claude, valid until tick, issued tick)
        self.directive_queue = {}  # id -> directive that hit the order cooldown, applied when it ends (Z15b)
        self.chase_bad = {}       # id -> tick since which the target of its attack directive is not catchable
        self.briefed = set()      # units whose values Claude has already seen in the running conversation
        self.chase = {}           # id -> (kind, enemy, until tick): reaction of the hammer to chasers
        self.free_job = {}        # Z13z6: id -> (enemy, since tick): free foot unit attacks this enemy from the side
        self.free_since = {}      # Z13z6: id -> tick since which the unit has had nothing to do
        self.game_wall = {}       # Z13z6: id -> wall place of a unit the game deployed on the wall (first siege tick)
        self.ask_snapshot = None  # situation at the last request (for "has something changed")
        self.routing_seen = set()
        self.outnum_last = -999   # last 'Outnumbered' request
        self.calm = 0             # answers in a row from Claude with keep_plan and no directive
        self.block = {}           # (own, enemy) -> blocked until tick
        self.poshist = {}         # id -> [(tick, x, z)]
        self.idle_since = {}      # id -> tick since which the unit has been idle
        self.kick = set()         # units whose order is to be sent again (commander clears)
        self.resend_at = None     # E503R drift fix 09.12.: tick from which the executor resends all land orders once
        self.kick_t = {}
        self.pair_track = {}      # id -> (enemy, tick, distance) for "unreachable"
        self.guard_hits = {}      # (hammer, target) -> [ticks]
        self.idle_asked = {}
        self.outnum_asked = {}
        self.personality = None   # {"zeal", "brawler", "aggression", "text"}
        self.map_bounds = None    # (x0, x1, z0, z1) from the terrain map
        self.place_fn = None      # (x, z) -> place in words, only with city maps (twai_stadt.CityModel.place_of)
        self.city = None          # twai_stadt.CityModel, only with city maps (siege mode)
        self.battle = None        # battle_kind(): battle type and role from twai_prebattle.txt
        self.siege_roles = {}     # Siege: id -> (role, gate)
        self.siege_home = {}      # Siege: id -> place on the wall
        self.deploy_homes = {}    # Z26a: id -> wall place planned in the deployment (twai_deploy), taken once after the start
        self.siege_down = {}      # Siege: id -> (reason, tick), missiles taken off the wall
        self.down_cnt = {}        # Z13z7: id -> ticks in a row below the wall since it was sent down
        self.choke = {}           # Z13z7: id -> passage job {id, kind, pt, width, face, t}
        self.bb = None            # Z13z11f: current street blockade (key, point, what)
        self.bb_spot = {}         # Z13z11f: id -> (blockade key, spot) for missiles on the ground and the general
        self.ship_land = {}       # Z13z7: ship id -> {pt, n, t, p0}
        self.ship_hand = {}       # Z13z11b: ship id -> handover job (stage sail / game / land / done)
        self.ship_join = {}       # Z13z11d: landed troops running to the army: id -> {t, to}
        self.ship_known = None    # Z13z11d: own unit ids at the first hand-over (a new one = landed troops)
        self.ship_self = set()    # Z13z11e: ships TWAI lands itself (SHIP_SELF_LAND)
        self.line_pass = set()    # Z13z11b: exact lines the commander lets through for a hands_off unit this tick
        self.wall_def = {}        # Siege: id -> (wall place, tick last needed), infantry that went up to meet ladders
        self.dock_probe_path = None   # Z13a: file twai_dockprobe_an.txt in the game folder (set by the commander); probe on while it exists
        self.dock_probe = False
        self.dock_probe_t0 = None     # tick when the probe started (normal width first, then the long one)
        self.dock_probe_inf = None    # id of the infantry unit on the wall that is part of the probe
        self.width_note = {}          # id -> last width logged
        self.ladder_foes = []     # Siege: enemy foot at the foot of the wall or climbing, this tick
        self.foe_rec = {}         # Siege: id -> last record of an enemy (type for the gate threat of out-of-sight enemies)
        self.ground_pts = []      # Siege: (x, z, height) of units standing on the ground (for wall by height)
        self.shooter_wait = {}    # Siege: id -> waiting place of missiles below (square, off the gate paths)
        self.ship_home = {}       # Siege: id -> starting place of the ship in the harbour
        self.wall_track = {}      # Siege: id -> (best distance to its wall place, tick of that best)
        self.stuck_t = {}         # Siege: id -> tick since which missiles below step back from an enemy in contact
        self.ships_told = False   # Siege: the ships line was logged (once per battle)
        self._shoot_cache = None
        self.siege_on = False
        self.sally = set()        # Siege: units with an approved sally (directive from Claude)
        self.city_ok = None       # city map checked against the positions: None open, True fits
        self.city_note = None     # new city text for Claude (after a change of map size)
        self.on_city_change = None  # callback (CityModel), e.g. remember the region again (twai_general2)
        self.gates_hot = set()    # Siege: gates that currently need a block
        self.last_seen = {}       # enemy id -> (x, z, tick) last seen
        self.endgame = None       # None, "flight", "cautious", "strike"
        self.start_center = None
        self.foe_start_center = None  # Z13z11: where the enemy stood at the start (exit direction for a withdraw)
        self.ex_status = {}
        self.gen_strike = None    # (target, since tick)
        self.gen_hold = None      # [strike since tick, tick of the impact or None] (GENERAL_STRIKE_COMMIT)
        self.gen_hold_end = None  # (target, tick) a committed strike ended: that target is no withdraw threat for 10 s
        self.gen_cool = 0
        self.flee_pt = None
        self.foes_cache = None
        self.own_cache = None
        # Z13s: siege in both directions
        self.game_dir = None          # game folder (set by the commander): marker files twai_wall_game.txt, twai_flaming_off.txt
        self.siege_motion = SG.Motion()   # position history of every unit (equipment recognition)
        self.flaming = SG.Flaming()   # flaming missiles against siege equipment
        self.ammo = ART.Ammo()        # Z24: ammunition by target (flaming, heavy, whistling, poison, explosive pots)
        self.fatigue = FA.Fatigue()   # B1b: fatigue estimate 0..5 per unit (own and visible enemy)
        self.verdict = VD.Verdict()   # H6: battle state in percent, decision "lost"
        self.arty = ART.Artillery()   # Z24: artillery in the field and after the gate in the siege attack
        self.siege_attack = None      # SG.SiegeAttack while the AI attacks a walled city
        self.siege_att_on = False
        self.carriers = {}            # Siege: enemy id -> guess of its siege equipment (this tick)
        self.carrier_told = {}        # enemy id -> kind already reported
        self.wall_mode_used = None    # Siege defence: "twai" or "game" for this battle
        # Z13u: walkway docking, tower docks
        self.carrier_mem = {}         # enemy id -> True while it counts as a carrier (width < 10 m until > 14 m)
        self.dock_mem = {}            # enemy id -> dock threat dict (last seen)
        self.dock_threats = []        # tower and ladder docks of this tick: dict(eid, kind, dock, eta, t)
        self.skirm = {}               # Z13z: missile id -> tick a way in was last near it (skirmish on)
        self.breach_pts = []          # Z13z: ways in this tick: (point, why)
        self.wall_snap = {}           # id -> ("docked"|"not", home) already logged
        self.wall_arrive = {}         # id -> (home, tick) since it stands on its place
        self.wall_turn = {}           # id -> (home, width) of its turn order
        self.wall_turn_bad = False    # a turn order undid the dock: no more turn orders this battle
        self.wall_face_pt = {}        # id -> point the unit faces on the wall (dock flank: the dock), else outward
        self.wall_up = {}             # id -> tick since infantry is on its way up onto the walkway
        self.wall_up_fail = set()     # infantry that did not get up in SIEGE_WALL_UP_S (waits at the foot, old way)
        self.wall_shift = {}          # id -> tick of its move along the walkway away from a dock
        self.wall_drag_t = {}         # Z13z4: id -> (place, tick it was first held there)
        self.wall_dragged = {}        # Z13z4: id -> place where it got its one "drawn long" order
        self._wall_drag_foes = []     # Z13z4: enemies this tick (for wall_drag)
        # Z13y
        self.caps = None              # calls of the bridge (state line cap=), None = bridge older than Z13y
        self.caps_told = False
        self.wall_held = {}           # id -> (place, ticks off) while it stands docked on its wall place (no orders)
        self.wall_halted = set()      # units that got the one pure halt on their place (take control, no march order)
        self.zone_sent = {}           # id -> wall place of its last occupy_zone order
        self.zone_up = {}             # id -> tick of the first occupy_zone order to that place
        self.zone_way = {}            # id -> metres to the place at that order
        self.fire_seen = {}           # Z13z2: id -> (ammo, tick since it is unchanged with an enemy in range)
        self.fire_woken = {}          # Z13z2: id -> (tries, tick of the last wake order)
        self.siege_foes = []          # Z13z2: enemies of this siege step
        self.ammo_last = {}           # Z13z2: id -> last ammunition of own units
        self.ammo_live = False        # Z13z2: an own unit's ammunition went down this battle (the state shows shooting)
        self.extras_sent = {}         # id -> set of extra bridge lines sent (fire, skirmish, guard)
        self.extra_lines = []         # extra bridge lines of this step
        self.withdrawn = set()        # Z13z7: units sent off the field by withdraw
        self.hcav = HCAV.HopelessCav()   # R2: missile cavalry in the hopeless mode
        self.wdf = WF.Forced()           # WF1: enforced withdraw
        self.eleph = EL.Elephants()      # E1: elephant rules
        self.wd = {}                  # Z13z10: withdraw watch per unit (escape legs)
        self.wd_pass = set()          # Z13z10: withdrawn units whose line of this step the commander lets through
        self.gen_esc = None           # Z13z10: running escape leg of the general (point, tick, enemy id)
        self.front_ref = None         # Z13z10: centre of the own first-line units in contact (engage phase)
        self.retreat_ref = {}         # Z13z10: front reference of a running retreat (kept from its start)
        self.down_lock = {}           # Z13z10: wall missiles going down: uid -> (spot, tick, face, renewals)
        self.came_down = set()        # Z13z10: wall missiles that are down (no attack orders that make them climb)
        self.wall_lost = []           # Z13z8: (wall point, tick) where own defenders broke on the wall
        self.wall_broke, self.wall_peak = 0, 0   # Z13z9: wall units that broke, most wall units at once
        self.fb = None                # Z13z9: fall-back state (walls lost): {"line", "since", "rear", "rear_t", "n"}
        self.wall_lost_told = set()
        self.hands_off = set()        # Z13z7: units that must never get an order (the game AI keeps them; commander filter)
        self.block_need = {}          # gate -> why it needs a block now
        self.block_need_t = {}        # gate -> last tick it had a reason
        self.wall_seen_t = {}         # id -> last tick a wall missile unit had an enemy in range
        self.wall_settle_t = {}       # id -> tick it settled where it stood
        self.wall_foes_now = []       # enemies on the wall this tick
        self.square_told = False
        self.phal_fix = {}            # id -> phalanx-on-the-march check
        self.sector_mem = {}          # key -> fight sector (pt, kind, eta, gate, n, since, t)
        self.sector_seq = 0
        self.res_sector = {}          # id -> sector key of a reserve unit (sticky)
        self.gen_sector = None        # sector key the general stands behind (sticky)
        self.phal_slow = {}           # id -> ticks in a row slow on a long march

    # ----------------------------------------------------------- Plan
    def default_plan(self, st):
        mine = [u for u in self.own(st)]
        foes = self.foes(st)
        mc = centroid(pos(u) for u in mine)
        fc = centroid(pos(e) for e in foes) if foes else add(mc, (0.0, 1.0), 300)
        if FACE1_ON and not foes:   # FACE1: no enemy visible: enemies seen earlier, else the own deployment bearing
            fc = FG.start_point(self, st, mine, mc, fc)
        fwd = norm(fc[0] - mc[0], fc[1] - mc[1])
        roles = []
        inf = [u for u in mine if self.db.role_of(u) in ("melee_inf", "spear_inf", "pike_inf", "special")]
        cav = [u for u in mine if self.db.role_of(u) in ("shock_cav", "melee_cav", "missile_cav", "chariot", "elephant")
               and not self.is_general(u)]
        mis = [u for u in mine if self.db.role_of(u) in ("missile_inf", "artillery", "javelin_inf")]
        # Infantry: the best to the front, about a third second line, a reserve from 7 units
        inf.sort(key=lambda u: -(self.db.get(u["type"]).get("melee_attack", 8) + self.db.get(u["type"]).get("melee_defence", 8)))
        n2 = len(inf) // 3
        nres = 1 if len(inf) >= 7 else 0
        for k, u in enumerate(inf):
            r = "line1" if k < len(inf) - n2 - nres else ("line2" if k < len(inf) - nres else "reserve")
            roles.append({"unit": u["id"], "role": r})
        for k, u in enumerate(cav):
            roles.append({"unit": u["id"], "role": "hammer_left" if k % 2 == 0 else "hammer_right"})
        for u in mis:
            roles.append({"unit": u["id"], "role": "missile"})
        for u in mine:
            if self.is_general(u):
                roles.append({"unit": u["id"], "role": "general"})
        own_str = sum(u["men"] for u in mine)
        foe_str = sum(e["men"] for e in foes) or 1
        posture = "attack" if own_str >= 0.9 * foe_str else "defend"
        if PS.PS1_ON:
            posture = PS.posture(self, st, posture)   # PS1: without Claude the power ratio decides (over 1.0 attack)
        anchor = add(mc, fwd, 30.0)
        if TM.TR1_ON:   # TR1: high ground, a flank on forest, cliff, water or houses, the line out of forest
            anchor = TT.default_anchor(self, st, anchor, fwd, posture, roles)
        if TP.TERR1_ON:   # TERR1: in a defence the line takes the best scored position from the heights, facing him
            anchor, fwd = TP.plan_anchor(self, st, anchor, fwd, posture, roles)
        if AQ.TERR2B_ON:   # TERR2b: attacker: the best hill when there first, else the flat way (owner 28.11.)
            anchor, fwd = AQ.plan_anchor(self, st, anchor, fwd, posture, roles)
        if HSD.HSD1_ON:   # HSD1: face at his centre, hammer sides by where the riders stand (no crossing)
            fwd = HSD.plan(self, st, anchor, fwd, fc, roles)
        return {"intent": "Default plan: form a line, %s, cavalry on both wings." % (
                "advance and attack" if posture == "attack" else "Stellung halten"),
                "posture": posture, "anchor": list(anchor), "face": list(add(anchor, fwd, 300.0)),
                "roles": roles, "hammer_side": "both", "min_reserve": nres}

    def set_plan(self, plan, st):
        """New battle plan (from Claude or default). Returns hints.
        keep_plan=true: the plan stays, only intent and individual directives are taken over."""
        warn = GO.expand(self, plan, st)   # ADV7c: a group answer becomes today's plan dict (off: [])
        if plan and (plan.get("keep_plan") and self.plan is not None):
            warn += self.set_directives(plan.get("directives") or [], st)
            self.plan["intent"] = plan.get("intent") or self.plan.get("intent")
            self.calm = 0 if plan.get("directives") else self.calm + 1
            self.log("Review: plan stays. %s | %d individual directives" % (plan.get("intent", ""), len(plan.get("directives") or [])))
            warn += PTC.take(self, plan, st, keep=True)   # PT1 (switch PT.PT1_ON): tasks of a review add or replace
            return warn
        if plan:
            self.calm = 0
            base = self.plan or self.default_plan(st)
            for k in ("posture", "anchor", "face", "roles"):
                if not plan.get(k):
                    plan[k] = base.get(k) if k != "roles" else [{"unit": u, "role": r} for u, r in (self.roles or {}).items()] or base.get("roles")
            warn += self.set_directives(plan.get("directives") or [], st)
        if not plan:
            plan = self.default_plan(st)
        own_ids = {u["id"] for u in self.own(st)}
        roles = {}
        if GF.no_general(self, st):   # NG1: army without a general: Claude's role general is dropped
            warn += GF.drop_general_roles(plan)
        for r in plan.get("roles") or []:
            if r.get("unit") in own_ids and r.get("role") in ROLES:
                roles[r["unit"]] = r["role"]
            else:
                warn.append("Role discarded: %s" % r)
        dflt = {r["unit"]: r["role"] for r in self.default_plan(st)["roles"]}
        for uid in own_ids:
            if uid not in roles:
                roles[uid] = dflt.get(uid, "line1")
                warn.append("%s without a role, gets %s" % (uid, roles[uid]))
        # Hard rule: the general is the general
        for u in self.own(st):
            if self.is_general(u) and roles.get(u["id"]) != "general":
                roles[u["id"]] = "general"
        if STARTPLAN_ON:
            warn += SP.apply(self, plan, st, roles)   # Package S: opposite, escort, focus, hunt; line2 + reserve minimum
        warn += PTC.take(self, plan, st)   # PT1 (switch PT.PT1_ON): plan tasks, opposite and escort locks, deployed order
        self.plan = plan
        self.roles = roles
        old_anchor = self.anchor
        self.anchor = tuple(plan.get("anchor") or self.default_plan(st)["anchor"])
        self.face = tuple(plan.get("face") or self.default_plan(st)["face"])
        if old_anchor is None or dist(old_anchor, self.anchor) > 60:
            self.set_phase("form", st)
        if PSY.PS2_ON:
            PSY.sync(self, st)   # PS2: defend never steps the anchor forward (advance -> hold), attack never holds
        self.log("Battle plan: %s | posture %s | anchor (%.0f, %.0f) | roles %s" % (
            plan.get("intent", ""), plan.get("posture"), self.anchor[0], self.anchor[1],
            ", ".join("%s=%s" % kv for kv in sorted(roles.items()))))
        return warn

    def set_directives(self, items, st):
        warn = []
        own = {u["id"] for u in self.own(st)}
        if RW.RETREAT_WD_ON:
            items = RW.directives(self, items, st, warn)   # RW1: withdraw / retreat moves (hold: refused, else withdraw)
        if STREETNET_ON and (self.siege_def() or self.siege_att()):
            items = SNN.check(self, items, st, warn)   # SN3b: via knots by id or name (unknown: rejected), route auto
        if VB.VIL2J_ON:
            items = VB.check(self, items, st, warn)   # VIL2j: village names in via -> points (unknown: rejected)
        # March orders to several line units = the line is to stand elsewhere: move the anchor instead of
        # individual orders (otherwise the units walk alone and the line falls apart, test 2026-11-05).
        if self.siege_att() and self.siege_attack is not None:
            keep = []
            for d in items:
                why = self.siege_attack.crew_busy(d.get("unit")) if d.get("action") != "ability" else None
                if why:
                    warn.append("Directive rejected (siege attack): %s %s: %s" % (d.get("unit"), d.get("action"), why))
                    self.log("Directive from Claude rejected (siege attack): %s %s: %s" % (d.get("unit"), d.get("action"), why))
                else:
                    keep.append(d)
            items = keep
        if self.siege_def():
            keep = []
            for d in items:
                why = self.siege_directive_check(d, st) if (d.get("unit") in own or d.get("unit") in self.ship_ids(st)) else None
                if why:
                    warn.append("Directive rejected (siege): %s %s: %s" % (d.get("unit"), d.get("action"), why))
                    self.log("Directive from Claude rejected (siege): %s %s %s: %s" % (
                        d.get("unit"), d.get("action"), d.get("target") or "", why))
                else:
                    keep.append(d)
            items = keep
        line_moves = [d for d in items if d.get("action") == "move" and d.get("unit") in own
                      and not (self.siege_def() or self.siege_att()) and not d.get("vil2j")   # VIL2j: a named post
                      and self.roles.get(d["unit"]) in ("line1", "line2") and d.get("x") is not None]
        if len(line_moves) >= 2 and self.phase not in ("engage", "pursuit"):
            c = centroid((d["x"], d["z"]) for d in line_moves)
            fwd, _ = self.axes()
            self.anchor = c
            self.face = add(c, fwd, 300.0)
            self.log("Directive from Claude: line moved to (%.0f, %.0f)" % c)
            items = [d for d in items if d not in line_moves]
        elif line_moves and self.phase not in ("engage", "pursuit") and not self.siege_def():
            for d in line_moves:
                warn.append("March order for line unit %s ignored (the tactician leads the line)" % d["unit"])
            items = [d for d in items if d not in line_moves]
        for d in items:
            uid = d.get("unit")
            if d.get("action") == "ability":
                gu = st["by_id"].get(uid)
                if uid not in own or gu is None or not self.is_general(gu):
                    warn.append("Ability directive discarded: %s is not the general or is not fighting" % uid)
                else:
                    w = self.gabil.request(d.get("ability") or "", st["tick"])
                    if w:
                        warn.append(w)
                        self.log("Directive from Claude refused: ability %s: %s" % (d.get("ability"), w))
                    else:
                        self.log("Directive from Claude: general ability %s" % d.get("ability"))
                continue
            if uid not in own:
                x = st["by_id"].get(uid)
                if x is not None and x["side"] == "A" and x["kind"] != "ship":
                    warn.append("Directive discarded (%s is %s): %s" % (uid, "routing" if x["routing"] else "destroyed", d))
                else:
                    warn.append("Directive discarded (not an own unit): %s" % d)
                continue
            if d.get("action") == "release_to_engine":
                self.directives.pop(uid, None)
                continue
            if d.get("action") == "attack" and d.get("target") not in st["by_id"]:
                warn.append("Directive discarded (target unknown): %s" % d)
                continue
            if d.get("action") == "move" and (d.get("x") is None or d.get("z") is None):
                warn.append("Directive discarded (move without x,z): %s" % d)
                continue
            if d.get("action") == "attack":
                ok, why = self.catchable(st["by_id"][uid], st["by_id"][d["target"]], st)
                if not ok:
                    warn.append("Directive refused: %s cannot catch %s (%s); it keeps its place in the line. Use own "
                                "cavalry or bait it into the line." % (uid, d["target"], why))
                    self.log("Directive from Claude refused: %s attack %s: cannot catch it (%s)" % (uid, d["target"], why))
                    continue
            secs = max(10.0, min(180.0, float(d.get("seconds") or 60)))
            if CLAUDE_OBJECTIVES:
                secs = max(OBJ_MIN_S, min(OBJ_MAX_S, float(d.get("seconds") or OBJ_MAX_S)))   # Z13z7: objectives last
            if STARTPLAN_ON:
                secs = SP.directive_secs(d)   # Package S: 30 to 90 s
            u = st["by_id"][uid]
            now = st["tick"]
            if is_cav(self.db.role_of(u)) or self.is_general(u):
                secs = max(secs, CAV_DIRECTIVE_MIN_S)
            prev = self.directives.get(uid)
            if prev and now - prev[2] < DIRECTIVE_CALM_S and not self.same_directive(prev[0], d):
                old_t = st["by_id"].get(prev[0].get("target") or "")
                urgent = (self.losses(uid, now) >= URGENT_LOSS
                          or (prev[0].get("action") == "attack" and (not old_t or not self.alive(old_t))))
                if not urgent:
                    wait = DIRECTIVE_CALM_S - (now - prev[2])
                    self.directive_queue[uid] = d
                    warn.append("Directive for %s queued: order cooldown, applies in %d s" % (uid, wait))
                    self.log("Directive from Claude queued (order cooldown %d s, applies in %d s): %s %s %s" % (
                        DIRECTIVE_CALM_S, wait, uid, d.get("action"), d.get("target") or ""))
                    continue
            self.directive_queue.pop(uid, None)
            if prev and self.same_directive(prev[0], d):
                # same directive: only extend, time of issue stays
                self.directives[uid] = (d, max(prev[1], now + secs), prev[2])
                continue
            self.directives[uid] = (d, now + secs, now)
            self.log("Directive from Claude: %s %s %s for %.0f s" % (uid, d.get("action"), d.get("target") or "", secs))
        return warn

    @staticmethod
    def same_directive(a, b):
        if a.get("action") != b.get("action"):
            return False
        if a.get("action") == "attack":
            return a.get("target") == b.get("target")
        if a.get("action") == "move":
            return math.hypot((a.get("x") or 0) - (b.get("x") or 0), (a.get("z") or 0) - (b.get("z") or 0)) < 40
        return True

    def run_directive_queue(self, st):
        """Z15b (G15 t=363): directives that hit the order cooldown were dropped silently; now they wait for its end."""
        now = st["tick"]
        for uid, d in list(self.directive_queue.items()):
            prev = self.directives.get(uid)
            if prev and now - prev[2] < DIRECTIVE_CALM_S:
                continue
            self.directive_queue.pop(uid, None)
            for w in self.set_directives([d], st):
                self.log("Queued directive: " + w)

    def directive_groups(self, st, foes, used):
        self.run_directive_queue(st)
        groups = []
        now = st["tick"]
        foe_ids = {e["id"] for e in foes}
        for uid, (d, until, _t0) in list(self.directives.items()):
            u = st["by_id"].get(uid)
            if not u or not self.alive(u):
                self.directives.pop(uid, None)
                continue
            if WD_FORCE_ON and (uid in self.withdrawn or (getattr(self, "hopeless", False) and not GU.hold_now(self))):
                self.directives.pop(uid, None)   # WF1: nothing cancels a withdraw; hopeless = no directive holds a unit
                continue
            if STARTPLAN_ON and SP.directive_lost(self, uid, u, _t0):
                self.directives.pop(uid, None)   # Package S: the unit loses badly, back to the engine
                self.log("Directive from Claude ended: %s lost %d %% of its men since it began" % (uid, 100 * SP.DIRECTIVE_LOSS))
                continue
            if now > until:
                # Game test 3: after expiry the role rule applied for seconds, then Claude renewed the order ->
                # back and forth. Attacks therefore continue as long as the target fights (at most DIRECTIVE_MAX_S).
                if (d.get("action") == "attack" and d.get("target") in foe_ids
                        and now - _t0 < (SP.DIRECTIVE_MAX_S if STARTPLAN_ON else OBJ_MAX_S if CLAUDE_OBJECTIVES
                                         else DIRECTIVE_MAX_S)):
                    until = now + 10
                    self.directives[uid] = (d, until, _t0)
                else:
                    self.directives.pop(uid, None)
                    continue
            if self.siege_att() and self.siege_attack is not None:
                why = self.siege_attack.crew_busy(uid)
                if why:
                    # Z13z (G13v): the unit became a crew after the directive came: the vehicle goes first
                    self.directives.pop(uid, None)
                    self.log("Directive from Claude ended (siege attack): %s %s: %s" % (uid, d.get("action"), why))
                    continue
            a = d.get("action")
            if a == "attack":
                if d.get("target") not in foe_ids:
                    self.directives.pop(uid, None)
                    continue
                t = st["by_id"][d["target"]]
                if GNP.pike_refused(self, st, u, t):   # GN1: the general not on pikes unless they are pinned
                    self.directives.pop(uid, None)
                    continue
                ok, why = self.catchable(u, t, st)
                if ok:
                    self.chase_bad.pop(uid, None)
                elif now - self.chase_bad.setdefault(uid, now) >= CHASE_GRACE_S:
                    self.directives.pop(uid, None)
                    self.chase_bad.pop(uid, None)
                    self.log("Directive from Claude ended (safety): %s attack %s: cannot catch it (%s)" % (uid, t["id"], why))
                    self.ask("Directive ended: %s cannot catch %s (%s), back to its role" % (uid, t["id"], why))
                    continue
                if self.siege_def():
                    why = self.siege_directive_check(d, st)
                    if why:
                        self.directives.pop(uid, None)
                        self.log("Directive from Claude ended (siege): %s %s: %s" % (uid, t["id"], why))
                        continue
                    if SB.SB1_ON and SB.holds(self, st, u, t, foes, "Claude's attack"):
                        continue   # SB1: the blockade holds (directive kept, siege_step gives the role order)
                elif SB.SB1_ON and SB.SB1_VIL_ON and SB.holds(self, st, u, t, foes, "Claude's attack"):
                    continue   # SB1 fix 09.12.: a village blockade holds (directive kept, VIL1 gives its hold order)
                role = self.eff_role(u)
                trole = self.db.role_of(t)
                rg = None
                if SG.ATT_SPREAD and self.siege_att() and self.siege_attack is not None and (d.get("via") or d.get("attack_from")):
                    rg = RT.directive(self, st, u, d, foes)   # RT: Claude's route through the streets, knot by knot
                elif STREETNET_ON and self.siege_def() and (d.get("via") or d.get("route")):
                    rg = SNN.directive(self, st, u, d, foes)  # SN3b: over Claude's knots (or SN3a's route), then attack
                elif VB.VIL2J_ON and d.get("vil2j"):
                    rg = VB.directive(self, st, u, d, foes)   # VIL2j: walks Claude's village places, then attacks
                if rg is not None:
                    g = rg
                elif role == "missile_cav" or (is_missile(role) and not is_cav(role)):
                    # Missiles and javelin cavalry: shoot from a distance, never frontally into melee
                    if ADH.ADV45_ON and ADH.directive(self, st, u, t):   # ADV45: a focus hint, the missile roles shoot
                        continue
                    g = {"name": "Claude: %s" % uid, "units": [uid], "task": "attack", "target": t["id"],
                         "keep_range_m": 70, "on_target_lost": "nearest"}
                    self.notes[uid] = "Directive: shoots %s from a distance" % t["id"]
                elif is_cav(role) and (is_spear(self.db.get(t["type"]), trole) or d.get("attack_from")):
                    # Cavalry against spears/pikes or with attack_from: via the flank arc of the tactician,
                    # attack only inside the rear or flank cone (hard rule: never frontally into spears)
                    self.assign[uid] = (t["id"], self.assign.get(uid, (None, now))[1] if self.assign.get(uid, (None,))[0] == t["id"] else now)
                    fwd, lat = self.axes()
                    side = 1 if self.lat_of(u, pos(t), lat) >= 0 else -1
                    g = HS.job(self, u, t) if HS.HS1_ON else \
                        self.flank_order(st, u, foes, side, fwd, lat, forced=t["id"])   # HS1: TWAI's rear job, no arc
                    g["name"] = "Claude: %s" % uid
                    if HS.HS1_ON:
                        ARB.tag(g, "HS1")   # FX3: the meter names HS1, not the old "Claude:" owner
                    self.notes[uid] = "Directive: " + self.notes.get(uid, "goes around %s" % t["id"])
                elif ADH.ADV45_ON and ADH.rider(self, st, u, t):   # ADV45: a rider on other targets: TWAI's rear job
                    g = ARB.tag(HS.job(self, u, t), "ADV45")   # FX3: the meter names ADV45, not "Flank"
                else:
                    g = {"name": "Claude: %s" % uid, "units": [uid], "task": "attack", "target": t["id"],
                         "run": True, "on_target_lost": "nearest"}
                    if d.get("attack_from"):
                        g["attack_from"] = d["attack_from"]
                    self.notes[uid] = "Directive: attacks %s%s" % (
                        t["id"], " (no ammunition, melee)" if role != self.db.role_of(u) else "")
                if self.siege_def() and uid in self.sally:
                    g = self.sally_avoid(st, u, t, foes, g)
            elif a == "assault" and self.siege_att() and d.get("x") is not None and d.get("z") is not None:
                nb = SG.nearest_building(self.city, d["x"], d["z"])
                if nb is None:
                    self.directives.pop(uid, None)
                    continue
                k, bp, what = nb
                g = {"name": "Claude: %s" % uid, "units": [uid], "task": "assault", "building": k,
                     "building_pos": [bp[0], bp[1]], "run": False}
                self.notes[uid] = "Directive: assault on %s %d at (%.0f, %.0f)" % (what, k, bp[0], bp[1])
            elif a == "move":
                far = dist(pos(u), (d["x"], d["z"]))
                danger = any(dist(pos(e), pos(u)) < 200 for e in foes)
                g = {"name": "Claude: %s" % uid, "units": [uid], "task": "move", "to": [d["x"], d["z"]],
                     "shape": "free", "positions": [{"unit": uid, "x": d["x"], "z": d["z"]}],
                     "run": bool(danger or far < 120 or self.is_general(u))}
                self.notes[uid] = "Directive: marches to (%.0f, %.0f)" % (d["x"], d["z"])
                if STREETNET_ON and self.siege_def() and d.get("via"):
                    g = SNN.directive(self, st, u, d, foes) or g   # SN3b: walks Claude's knots, halts at the end
                if VB.VIL2J_ON and d.get("vil2j"):
                    g = VB.directive(self, st, u, d, foes) or g   # VIL2j: walks Claude's village places first
            else:
                g = {"name": "Claude: %s" % uid, "units": [uid], "task": "halt", "engage_within_m": 40}
                self.notes[uid] = "Directive: holds"
            groups.append(g)
            used.add(uid)
        return groups

    def set_phase(self, p, st):
        if p != self.phase:
            self.log("Phase %s -> %s (tick %d)" % (self.phase, p, st["tick"]))
        self.phase = p
        self.phase_since = st["tick"]
        self.step_since = st["tick"]

    # ----------------------------------------------------------- Situation
    alive = staticmethod(alive_strict)   # P2b T16 M3: the same test, keys read directly

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A" and u["kind"] != "ship" and self.alive(u)]

    def foes(self, st):
        r = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship" and self.alive(u)
             and u.get("visible") is not False]
        return r + SF.extra(self, st) if SF.VIS1C_ON else r   # VIS1c: hidden shooters count as seen (field only)

    @staticmethod
    def is_general(u):
        if GF.NOGEN_ON and u.get("gen_set"):   # NG1: decided by twai_genfind (parse_state): trust the flag
            return bool(u.get("general"))
        return bool(u.get("general")) or u["id"].endswith(".1")

    def with_role(self, st, *roles):
        return [u for u in self.own(st) if self.roles.get(u["id"]) in roles]

    def axes(self):
        fwd = norm(self.face[0] - self.anchor[0], self.face[1] - self.anchor[1])
        if fwd == (0.0, 0.0):
            fwd = (0.0, 1.0)
        lat = (fwd[1], -fwd[0])     # right when looking in the facing direction (bearing clockwise)
        return fwd, lat

    def losses(self, uid, now, span=10):
        return CS._hloss(self.hist.get(uid) or [], now, span)   # P2b T16 M2: the same three statements

    def eff_role(self, u):
        """Role by situation: javelin cavalry without ammunition are melee cavalry (game test 3: they kept 70 m
        distance with an empty quiver instead of attacking)."""
        r = self.db.role_of(u)
        if r == "missile_cav" and u.get("ammo") is not None and u["ammo"] <= 0:
            return "melee_cav"
        return r

    def aggression(self):
        return (self.personality or {}).get("aggression", 5)

    def set_personality(self, p):
        self.personality = p
        if p:
            self.log("Commander: %s" % p.get("text", ""))

    def contacts(self, u, units):
        return [x for x in units if dist(pos(x), pos(u)) < CONTACT * 1.4]

    def is_free_cav(self, e, own, shock_only=False):
        """Enemy cavalry, fit to fight and not engaged in melee. shock_only: without javelin cavalry."""
        r = self.db.role_of(e)
        if not is_cav(r) or (shock_only and r == "missile_cav"):
            return False
        if e["men"] < 0.3 * self.init_men.get(e["id"], e["men"]):
            return False
        return not self.contacts(e, own)

    def motion(self, uid, span=CHASE_SPAN_S):
        """Z15b: measured (speed m/s, bearing deg, 0 = +z, 90 = +x) over the last span s; None without history."""
        ph = self.poshist.get(uid) or []
        if len(ph) < 2:
            return None
        now = ph[-1][0]
        old = [p for p in ph if now - p[0] <= span]
        o, c = old[0], ph[-1]
        dt = c[0] - o[0]
        if dt < 2:
            return None
        dx, dz = c[1] - o[1], c[2] - o[2]
        return (math.hypot(dx, dz) / dt, math.degrees(math.atan2(dx, dz)) % 360.0)

    def approaching(self, e, u, span=5, cone=45.0):
        """Z15b: e moves towards u (heading within cone degrees of the bearing to u, over span s). No history: True
        (as before); standing: False. A ride past at 140 m is not approaching."""
        mv = self.motion(e["id"], span)
        if mv is None:
            return True
        if mv[0] < 1.0:
            return False
        b = math.degrees(math.atan2(u["x"] - e["x"], u["z"] - e["z"])) % 360.0
        return abs((mv[1] - b + 180.0) % 360.0 - 180.0) <= cone

    def trapped(self, e, own):
        """Own units within CHASE_TRAP_M on two sides of e (at least CHASE_TRAP_DEG apart, seen from e)."""
        b = [math.degrees(math.atan2(a["x"] - e["x"], a["z"] - e["z"])) for a in own
             if dist(pos(a), pos(e)) < CHASE_TRAP_M]
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                if abs((b[i] - b[j] + 180.0) % 360.0 - 180.0) >= CHASE_TRAP_DEG:
                    return True
        return False

    def catchable(self, u, e, st, own=None):
        """Z15b (G15: pikes and spears chased free cavalry that rode away, the general was left alone).
        Can own unit u catch enemy e? Only foot against cavalry is ever refused. Returns (bool, reason)."""
        if is_cav(self.db.role_of(u)) or self.is_general(u) or not is_cav(self.db.role_of(e)):
            return True, ""
        su = self.db.get(u["type"]).get("speed_run") or 0
        se = self.db.get(e["type"]).get("speed_run") or 0
        if not su or not se or se < CHASE_SPEED_RATIO * su:
            return True, "not faster"
        own = own if own is not None else self.own(st)
        if any(dist(pos(a), pos(e)) < CONTACT for a in own):
            return True, "in melee"
        mv = self.motion(e["id"])
        if dist(pos(u), pos(e)) <= CHASE_NEAR_M and (mv is None or mv[0] < CHASE_SLOW_MS):
            return True, "close and slow"
        if self.trapped(e, own) and (mv is None or mv[0] < CHASE_TRAP_SLOW_MS):
            return True, "trapped"
        return False, "runs %.1fx faster, free" % (se / su)

    def blocked(self, uid, eid, now=None):
        return self.block.get((uid, eid), -1) > (self.tick if now is None else now)

    def nearest_foe(self, u, foes):
        if not foes:
            return None, None
        e = min(foes, key=lambda f: dist(pos(f), pos(u)))
        return e, dist(pos(e), pos(u))

    def observe(self, st):
        if UNK1_ON and not self.__dict__.get("_unk1_done"):   # UNK1 (13.12.): types without unit data
            self.unk1_check(st)
        now = st["tick"]
        if self.start_center is None:
            mine = [u for u in st["units"] if u["side"] == "A" and u["kind"] != "ship" and u["men"] > 0]
            if mine:
                self.start_center = centroid(pos(u) for u in mine)
        if self.foe_start_center is None:
            theirs = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship" and u["men"] > 0
                      and u.get("visible") is not False]
            if theirs:
                self.foe_start_center = centroid(pos(u) for u in theirs)
        for u in st["units"]:
            h = self.hist.setdefault(u["id"], [])
            if SPD.SPD1_ON and h and h[-1][0] == now:
                h.pop()   # SPD1: a second step on the same tick replaces its entry (no history pushed out)
            h.append((now, u["men"]))
            if len(h) > 40:
                del h[:len(h) - 40]
            self.init_men.setdefault(u["id"], max(u["men"], 1))
            ph = self.poshist.setdefault(u["id"], [])
            if SPD.SPD1_ON and ph and ph[-1][0] == now:
                ph.pop()   # SPD1
            ph.append((now, u["x"], u["z"]))
            if len(ph) > 30:
                del ph[:len(ph) - 30]
        self.observe_idle(st)
        # Reasons to ask Claude
        foes_all = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship"]
        new = {u["id"] for u in foes_all} - self.seen_enemies
        if self.seen_enemies and new:
            self.ask("Enemy reinforcements or new units: " + ", ".join(sorted(new)))
        self.seen_enemies |= {u["id"] for u in foes_all}
        if LT.LATE1_ON:   # LATE1: 2+ own or allied units arrived after the battle start: "Own reinforcements: ..."
            LT.observe(self, st)
        if AC.MULTI1A_ON:   # MULTI1a: log arrivals per army key (A2 appeared, A1 grew), wing or merge class
            AC.update(self, st)
        # a unit starts to rout: an opportunity (enemy) or a hole (own); Claude hears of it at once
        rout = {u["id"] for u in st["units"] if u.get("routing") and u["kind"] != "ship"}
        fresh = sorted(rout - self.routing_seen)
        self.routing_seen |= rout
        if fresh and self.last_ask is not None:
            self.ask("Routing: " + ", ".join(fresh[:6]))
        for u in st["units"]:
            if u["side"] == "A" and self.roles.get(u["id"]) == "line1" and not self.alive(u):
                if u["id"] not in self.lost_line1:
                    self.lost_line1.add(u["id"])
                    if len(self.lost_line1) == 2:
                        self.ask("two units of the first line routed or destroyed")
            if u["side"] == "A" and self.is_general(u) and not self.alive(u) and not self.general_dead:
                self.general_dead = True
                self.ask("own general routed or fallen")
        if now - self.phase_since > STUCK_PHASE_S and self.phase in ("form", "advance") and not self.siege_att():
            # Z13z3: not in the siege attack (its own phases; G13w2 asked "Phase form already lasts 241 s" twice)
            self.ask("Phase %s already lasts %d s" % (self.phase, now - self.phase_since))
            self.phase_since = now

    def moved(self, uid, now, span):
        ph = self.poshist.get(uid) or []
        old = [p for p in ph if now - p[0] >= span]
        if not old or not ph:
            return None
        o, c = old[-1], ph[-1]
        return math.hypot(c[1] - o[1], c[2] - o[2])

    def unk1_check(self, st):
        """UNK1: once per battle (the first tick with units of both sides): the unit types without unit data, per
        side, logged once ("UNK1: ...") and reported to twai_errors.txt (E208) when the commander attached a diag.
        Enemy types first seen later are logged once each. Never raises."""
        try:
            seen = self.__dict__.setdefault("_unk1_seen", set())
            sides = {"A": [], "E": []}
            for u in st.get("units") or ():
                if u.get("kind") == "ship" or u.get("side") not in sides:
                    continue
                sides[u["side"]].append(u)
            if not sides["A"] or not sides["E"]:
                return
            first = not self.__dict__.get("_unk1_first")
            self._unk1_first = True
            for side, us in sides.items():
                miss = [u for u in us if not self.db.get(u.get("type"))]
                new = sorted({u.get("type") for u in miss} - seen)
                if not new:
                    continue
                seen.update(new)
                share = len(miss) / float(len(us))
                text = "UNK1: %s side %s: %d of %d units without unit data (%s); roles from the type key: %s" % (
                    "own" if side == "A" else "enemy", side, len(miss), len(us), ", ".join(new[:12]) + (
                        " ..." if len(new) > 12 else ""),
                    ", ".join("%s=%s" % (t, guess_role(t, next((u.get("kind") for u in miss if u.get("type") == t),
                                                              None)) or "fallback") for t in new[:12]))
                if first and share >= UNK1_WARN_SHARE:
                    text += " -- WARNING: %.0f %% of this side unknown, TWAI's strength estimates are unreliable " \
                            "(unit data built for another mod set?)" % (100.0 * share)
                self.log(text)
                dg = getattr(self, "diag", None)
                if dg is not None:
                    try:
                        dg.warn("E208", text[6:300])
                    except Exception:  # noqa: BLE001
                        pass
            if first:
                self._unk1_done = False   # keep watching for new enemy types (reinforcements)
        except Exception as e:  # noqa: BLE001
            self._unk1_done = True
            __import__("twai_diag").swallow(self.log, "UNK1", e)   # W0: logged as before, TWAI_STRICT=1 re-raises

    def observe_idle(self, st):
        """Detect idle units (game test 3: Hastati stood 4 minutes with 150 men 32 m beside the fight,
        the attack order on enemy cavalry had expired in the game)."""
        now = st["tick"]
        foes = self.foes(st)
        own = self.own(st)
        siege_att = {g["units"][0] for g in (getattr(self, "last_groups", None) or []) if self.siege_on and g.get("task") == "attack"
                     and len(g.get("units") or []) == 1}
        for u in own:
            uid = u["id"]
            role = self.roles.get(uid)
            active_role = role in ("line1", "hammer_left", "hammer_right") or (
                role == "line2" and uid in self.relief.values())
            go = role == "line1" or getattr(self, "hammer_go", {}).get(role)
            if self.siege_on:
                # Z1b: the field roles of the default plan stay in self.roles; in the siege a block, the wall, the reserve
                # and the square stand on purpose. Idle is only a melee unit with an attack order that does not move.
                active_role = go = uid in siege_att and not is_missile(self.eff_role(u))
            if not (self.phase in ("engage", "pursuit") and active_role and go and foes) or uid in self.retreating:
                self.idle_since.pop(uid, None)
                continue
            mv = self.moved(uid, now, IDLE_WINDOW_S)
            _, dn = self.nearest_foe(u, foes)
            busy = (mv is None or mv >= IDLE_MOVE_M or self.losses(uid, now) > 0 or dn < IDLE_FOE_M
                    or self.ex_status.get(uid, "").startswith(("evades", "lures")))
            if busy:
                self.idle_since.pop(uid, None)
            else:
                self.idle_since.setdefault(uid, now - IDLE_WINDOW_S)
        # Outnumbered: own unit in melee with two or more enemies
        for u in own:
            c = self.contacts(u, foes)
            if len(c) >= 2 and now - self.outnum_asked.get(u["id"], -999) > 40:
                self.outnum_asked[u["id"]] = now
                free = [a["id"] for a in own if a["id"] != u["id"] and not self.contacts(a, foes)
                        and not self.is_general(a) and dist(pos(a), pos(u)) < 150
                        and not ADV.held(self, a["id"], now)]   # ADV3: LH1 holds it in the closed line
                # Claude can only help when free units are nearby, and not more often than OUTNUM_GAP_S in total
                if not free or now - self.outnum_last < OUTNUM_GAP_S * (1 + min(self.calm, CALM_MAX)):
                    continue
                self.outnum_last = now
                self.ask("Outnumbered: %s fights %s%s" % (u["id"], ", ".join(e["id"] for e in c),
                                                               ("; free nearby: " + ", ".join(free)) if free else ""))

    def idle_for(self, uid):
        t = self.idle_since.get(uid)
        return 0 if t is None else self.tick - t

    def handle_idle(self, st, foes):
        """Idle units: resend the order after IDLE_KICK_S, block the pairing after IDLE_BLOCK_S."""
        now = st["tick"]
        for uid in list(self.idle_since):
            u = st["by_id"].get(uid)
            if not u:
                continue
            idle = self.idle_for(uid)
            if idle >= IDLE_KICK_S and now - self.kick_t.get(uid, -99) >= IDLE_KICK_S:
                self.kick.add(uid)
                self.kick_t[uid] = now
            cur = self.assign.get(uid)
            if idle >= IDLE_BLOCK_S and cur:
                self.block[(uid, cur[0])] = now + PAIR_BLOCK_S
                self.assign.pop(uid, None)
                self.idle_since[uid] = now   # count again: the new target gets its time
                self.log("idle: %s has stood for %d s, pairing with %s blocked" % (uid, idle, cur[0]))
            if idle >= IDLE_ASK_S and not self.assign.get(uid) and now - self.idle_asked.get(uid, -999) > 40                     and not ADV.held(self, uid, now):   # ADV3: LH1 holds it in the closed line, not idle
                self.idle_asked[uid] = now
                e, dn = self.nearest_foe(u, foes)
                if e:
                    fight = [a["id"] for a in self.own(st) if a["id"] != uid and dist(pos(a), pos(e)) < CONTACT * 1.4]
                    self.ask("idle: %s has stood for %d s, nearest enemy %s %d m%s" % (
                        uid, idle, e["id"], dn, (" (fights %s)" % ", ".join(fight)) if fight else ""))

    def ask(self, why):
        if why not in self.ask_reasons:
            self.ask_reasons.append(why)

    def band(self, st):
        """0 = no enemy in sight, 1 = far, 2 = mid, 3 = close: distance of the nearest enemy to an own unit."""
        own, foes = self.own(st), self.foes(st)
        if not own or not foes:
            return 0
        d = min(dist(pos(a), pos(e)) for a in own for e in foes)
        return 1 if d >= BAND_FAR_M else 2 if d >= BAND_MID_M else 3

    def want_claude(self, now, st=None):
        """(yes/no, reasons). When Claude is asked (state 2026-11-05 23:40):
        1. Events at once (ask(): battle start, reinforcements, line routed, general fallen, outnumbered, idle,
           endgame, city map changed), after NEAR gap 4 s / 8 s.
        2. Small changes (an enemy moved far, a unit lost many men, phase changed, distance band to the enemy
           changed) at most every SOFT_GAP_S seconds, and the more rarely the more often Claude answered
           'plan stays' without a directive in a row (calm).
        3. Review at least every REVIEW_S seconds (REVIEW_SIEGE_S when the AI defends a city).
        Nothing changed and no event: no question."""
        if self.last_ask is None:
            return True, ["Battle start"]
        if CLAUDE_OBJECTIVES:
            # Z13z7: only fundamental changes (and a slow review); small changes and single events are the tactician's
            since = now - self.last_ask
            if since < ASK_GAP_S:
                return False, []
            fund = [r for r in self.ask_reasons if r.startswith(OBJ_REASONS)]
            if fund:
                return True, fund + [r for r in self.ask_reasons if r not in fund][:3]
            if since >= OBJ_REVIEW_S:
                return True, ["Review of the objectives after %d s" % since]
            return False, []
        band = self.band(st) if st is not None else 0
        gap = ASK_GAP_NEAR_S if band == 3 else ASK_GAP_S
        since = now - self.last_ask
        if since < gap:
            return False, []
        if self.ask_reasons:
            return True, list(self.ask_reasons)
        siege = self.siege_def()
        near = band == 3
        if since >= (REVIEW_NEAR_S if near else REVIEW_SIEGE_S if siege else REVIEW_S):
            return True, ["Review after %d s" % since]
        soft = SOFT_GAP_NEAR_S * (1 + min(self.calm, 1)) if near else SOFT_GAP_S * (1 + min(self.calm, CALM_MAX))
        if st is None or not self.ask_snapshot or since < soft:
            return False, []
        why = []
        own_now = self.own(st)
        snap = self.ask_snapshot

        def moved_far(e):
            if any(dist(pos(e), pos(a)) < CONTACT * 1.4 for a in own_now):
                return False          # in melee: the churn is not a new situation
            return dist(pos(e), snap["pos"][e["id"]]) > (CHANGE_MOVE_CAV_M if is_cav(self.db.role_of(e)) else CHANGE_MOVE_NEAR_M if near else CHANGE_MOVE_M)
        if not siege:                 # a besieging army always moves along the wall
            moved = [e["id"] for e in self.foes(st) if e["id"] in snap["pos"] and moved_far(e)]
            if moved:
                why.append("Enemy moved: " + ", ".join(moved[:6]))
        lost = [u["id"] for u in st["units"] if u["id"] in snap["men"]
                and snap["men"][u["id"]] - u["men"] >= (max(CHANGE_LOSS_NEAR, CHANGE_LOSS_SHARE_NEAR * snap["men"][u["id"]]) if near
                                                 else max(CHANGE_LOSS, CHANGE_LOSS_SHARE * snap["men"][u["id"]]))]
        if lost:
            why.append("Losses: " + ", ".join(lost[:6]))
        if self.phase != snap["phase"]:
            why.append("Phase now %s" % self.phase)
        if band != snap.get("band", band) and not siege:
            why.append("Distance to the nearest enemy changed (band %d to %d)" % (snap.get("band", band), band))
        return (True, why) if why else (False, [])

    def asked(self, now, st=None):
        self.last_ask = now
        self.ask_reasons = []
        if st is not None:
            self.ask_snapshot = {"pos": {e["id"]: pos(e) for e in self.foes(st)},
                                 "men": {u["id"]: u["men"] for u in st["units"]}, "phase": self.phase,
                                 "band": self.band(st)}

    # ----------------------------------------------------------- Main step
    def step(self, st, ex_status=None):
        """Returns (executor_plan or None if unchanged, ability_commands)."""
        self.tick = st["tick"]
        if TRIP.P2B_TRIP_ON:   # P2b: the tripwires log through this tactician
            TRIP.bind(self)
        if VI.VIS1_ON:   # VIS1: memory of the enemies seen (ghosts, hidden shooters) before any module reads them
            VI.update(self, st)
        if SPD.SPD1_ON:   # SPD1: remember the tick of this step (fast-forward: several ticks per step)
            SPD.update(self, st)
        if STR.STR1_ON and STR.STR1_REAL_REF_ON:   # STR1 fix 09.12.: rider share of both armies (reference of the stats rating)
            STR.update(self, st)
        ex_status = ex_status or {}
        self.ex_status = ex_status
        if TM.TR1_ON:   # TR1: terrain source and live heights before the first plan (twai_terrainmap)
            TM.update(self, st)
        if self.plan is None:
            self.set_plan(None, st)
        self.observe(st)
        if FATIGUE_ON:
            self.fatigue.update(self, st)   # B1b
        if H1_ON:
            CS.update(self, st)   # H1+B2a: after observe and fatigue
        if PF.PIKE1_ON:   # PIKE1: enemy pike walls, their ends and cover, front zones for the executor (st["pike1"])
            PF.update(self, st)
        if MCV.MCAV1_ON:   # MCAV1: own melee riders that stay in the melee (st["mcav1"]: no executor cycle)
            MCV.publish(self, st)
        self.b2b = BU.update(self, st) if B2B_ON else None   # B2b: break score in hammer, flank and rally
        self.fe1 = FE.update(self, st) if FE1_ON else None   # FE1: which enemies take part (tac.fe1.takes_part)
        if VERDICT_ON or VERDICT_SHADOW:
            self.verdict.update(self, st, shadow=not VERDICT_ON)   # H6
        if ELEPHANT_ON:
            self.eleph.update(self, st)     # E1: Claude's elephant directives go through the elephant rules
        self.check_city(st)
        self.update_caps(st)      # Z13z7: also in field battles (cap withdraw)
        self.notes = {}
        for uid in [k for k in self.assign if k in st["by_id"] and not self.alive(st["by_id"][k])]:
            self.assign.pop(uid)
        foes = self.foes(st)
        groups = []
        used = set()
        fwd, lat = self.axes()
        groups += self.directive_groups(st, foes, used)
        if RW.RETREAT_WD_ON:
            groups += RW.withdrawn_groups(self, st, foes, used)   # RW1: requested withdraws are sent, also not hopeless
        self.siege_motion.update(st)
        if self.siege_att():
            if not self.siege_att_on:
                self.siege_att_on = True
                self.log("Siege mode: AI attacks %s (siege equipment on wall and gate, the rest waits out of tower range, "
                         "then in through the open gate to the square)" % getattr(self.city, "tile", "?"))
            if LT.LATE1S_ON:   # LATE1s (A9): a late foot unit joins the nearest assault group (docked piece or gate queue)
                LT.siege_attack(self, st, used)
            return self.siege_attack_finish(st, foes, groups, used)
        if self.siege_def():
            self.log_owners(st)
            if not self.siege_on:
                self.siege_on = True
                self.log("Siege mode: AI defends %s (wall, gates, streets instead of a line)" % (
                    getattr(self.city, "tile", "?")))
            if FSH.FSO.walled_out(self):   # UF3FW (FSO.UF3FW_ON): the force outside plays the field step, the rest the siege
                return FSH.FSO.siege_out(self, st, foes, groups, used)
            return self.siege_finish(st, foes, groups, used)

        if LT.LATE1_ON:   # LATE1: a role-less own unit (late, allied A2.x) gets the set_plan role now, not at the next plan
            LT.roles(self, st)
        if LND.LND1_ON:   # LND1: own ships in a village defence land on a safe beach near the army (Z13z11b stages)
            groups += LND.groups(self, st, foes, used)
        if RA.REAR1_ON:   # REAR1: own arrivals behind his lines: no line role, they attack his rear at once
            groups += RA.groups(self, st, foes, used)
        line1 = self.with_role(st, "line1")
        line2 = self.with_role(st, "line2")
        front = self.front_dist(line1, foes, fwd)
        self.update_phase(st, line1, foes, front, ex_status)
        SI.update(self, st)   # SIT1: per tick: nearest enemy per unit, stand-off flag (the arbiter weighs by it)
        if TRC.MX4_ON:   # MX4: TERR1 rechecked once when the battle map attaches (form phase, anchor unreached)
            TRC.update(self, st)
        if TW.TWO1_ON:   # TWO1: two sides: split or concentrate; LA1, FACE1 and RF1 face its main side (main_foes)
            TW.update(self, st, line1, foes)
        if LA.LA1_ON:   # LA1: form/advance: the facing follows the enemy foot line (fit), pivot on the leading unit
            LA.align(self, st, line1, TW.main_foes(self, foes))
        pv1 = PV.save(self)   # PV1: anchor and face before FC1, FACE1 and RF1 turn the line
        if FC.FC1_ON:   # FC1: form/hold, not attack: the facing turns to his heavy foot; stores the threat point
            FC.update(self, st, line1, foes)
        if FACE1_ON:   # FACE1: before contact the facing stays within the time tolerance of his visible centre
            FG.update(self, st, line1, TW.main_foes(self, foes))
        if RF.RF1_ON:   # GT2 RF1: his main foot off the line 1 front sector (any field phase): a new front
            RF.update(self, st, line1, TW.main_foes(self, foes))
        PV.pivot(self, st, line1, foes, pv1)   # PV1: a turn about a far anchor pivots the line on itself
        if GTR.GATHER1_ON:   # GATHER1: own reinforcements far away: the anchor holds the meeting point until the join
            GTR.update(self, st, foes)
        if FRM.FRAME_MODE == "live":   # ARB6: the one frame write of this tick (Claude's frame, class, 20 s
            FRM.resolve(self, st)       # commitment); field only: the siege paths have returned above
        line1_center = self.anchor
        if SU1_ON:   # SU1: early support where the fight is most likely lost (twai_support.py), before H4
            groups += SU.groups(self, st, foes, used)
            line2 = [u for u in line2 if u["id"] not in used]

        # Relief and retreat first so that the line lists are right
        if RELIEF2_ON:   # H4: foot relief by twai_relief2 (replaces the old trigger for foot, not doubled)
            groups += R2.groups(self, st, foes, used)
            line1 = [u for u in line1 if not R2.is_foot(self, u)]
            line2 = [u for u in line2 if u["id"] not in used]
        self.handle_relief(st, line1, line2, foes)
        self.end_retreats(st, used)
        groups += self.hopeless_groups(st, foes, used)          # Z13z7: battle lost: withdraw, last stand
        groups += self.general_guard_groups(st, foes, used)     # Z13z7: free units guard a threatened general
        groups += GE.help_groups(self, st, foes, used)          # GE1: the foot unit he rides to attacks the chaser
        if ELEPHANT_ON:
            groups += self.eleph.groups(self, st, foes, used, CONTACT)   # E1: elephants, whatever their role
        if PT.PT1_ON:   # PT1: "Plan: <uid>" groups after the emergencies (guard, hopeless, SU1, H4), before the lines
            groups += PT.groups(self, st, foes, used, groups)
        if FT.FORT1_ON:   # FORT1: fort battle: pikes in the gaps, riders out to harass, gap attack (before DD1, DW1)
            groups += FT.groups(self, st, foes, used)
        if TW.TWO1_ON:   # TWO1: the second front (split) or one delay rider (concentrate); DD1 yields meanwhile
            groups += TW.groups(self, st, foes, used)
        if DD.DETAIL_ON and not TW.owns(self):   # DD1: enemy armies one after another (twai_detail.py), field only
            groups += DD.groups(self, st, foes, used)
        if DW.DW1_ON:   # DW1: battle defender, all own units faster: "DW1 keep away" until the timer ends, field only
            groups += DW.groups(self, st, foes, used)
        if AM.AM1_ON:   # AM1: ambush: strike at once (ambush.2/.3), two lines (ambush.5), compact and scout (ambush.6)
            groups += AM.groups(self, st, foes, used)
        if FD.FD1_ON:   # FD1: hidden forest detachment: walk unseen through forest, wait, strike his bound line
            groups += FD.groups(self, st, foes, used)
        if VIL.VIL1_ON:   # VIL1: village and fort: gap holders (settlement.10), mass or quality attack, field when stronger
            groups += VIL.groups(self, st, foes, used)
        if RV.RIV1_ON:   # RIV1: river battles: ford blocks, let him cross, broad crossing, bridgehead (twai_river)
            groups += RV.groups(self, st, foes, used)
        line1 = [u for u in self.with_role(st, "line1") if u["id"] not in self.retreating and u["id"] not in used]
        line2 = [u for u in self.with_role(st, "line2") if u["id"] not in self.relief.values() and u["id"] not in used]

        engaged = self.phase in ("engage", "pursuit")
        if engaged:
            self.update_front(self.with_role(st, "line1"), foes)   # Z13z10: the real fighting front
        else:
            self.front_ref = None
        if engaged:
            self.handle_idle(st, foes)
        # --- free spears against nearby enemy cavalry (game test 3: cavalry were lured to spears that did nothing)
        if engaged:
            own_all = self.own(st)
            for u in line1 + line2:
                if u["id"] in used or not is_spear(self.db.get(u["type"]), self.db.role_of(u)) or self.contacts(u, foes):
                    continue
                cav = [e for e in foes if self.is_free_cav(e, own_all) and dist(pos(e), pos(u)) < SPEAR_VS_CAV_M
                       and self.catchable(u, e, st, own_all)[0]]
                if cav:
                    e = min(cav, key=lambda f: dist(pos(f), pos(u)))
                    groups.append({"name": "Spear %s against cavalry" % u["id"], "units": [u["id"]], "task": "attack",
                                   "target": e["id"], "run": True, "on_target_lost": "nearest"})
                    self.notes[u["id"]] = "Spears against nearby cavalry %s" % e["id"]
                    used.add(u["id"])
        # --- first line
        if engaged:
            assign = self.update_assign(st, [u for u in line1 if u["id"] not in used]
                                        + [u for u in self.with_role(st, "line2") if u["id"] in self.relief.values()], foes)
            if LW.LA1C_ON:   # LA1c: no run far past the line while a line unit fights a bait short of it or lags
                assign = LW.gate(self, st, assign, foes)
            for u in line1 + [st["by_id"][n] for n in self.relief.values() if n in st["by_id"]]:
                if u["id"] in used or not self.alive(u):
                    continue
                t = assign.get(u["id"])
                if t:
                    groups.append(UFC.fix(self, st, u, {"name": "Pair %s" % u["id"], "units": [u["id"]], "task": "attack",
                                                        "target": t, "on_target_lost": "nearest", "run": True}))   # UF2c
                    self.notes[u["id"]] = "fights %s" % t
                    used.add(u["id"])
            rest = [u for u in line1 if u["id"] not in used]
            if rest and FREE_FLANK_ON:
                groups += self.free_flank_groups(st, foes, rest, used, "line1")   # Z13z6: no enemy in front any more
                rest = [u for u in rest if u["id"] not in used]
            if rest:
                groups.append(self.line_group("Line 1", rest, line1_center, 40.0))
                used |= {u["id"] for u in rest}
        elif line1:
            g = self.line_group("Line 1", line1, line1_center, HOLD_ENGAGE if self.posture() == "defend" else None)
            if STARTPLAN_ON:
                SP.line_order(self, g, st)   # Package S: line order from Claude's opposite pairs
            groups.append(g)
            used |= {u["id"] for u in line1}
        # --- second line
        if STARTPLAN_ON and GP.GE4_ON and GP.owns_escort(self, st):   # GE4: the escort only while a threat goes for him
            groups += GP.escort_groups(self, st, foes, used)
        elif STARTPLAN_ON:
            groups += SP.escort_groups(self, st, foes, line1, fwd, lat, used)   # Package S: escort on his cavalry's wing
        line2 = [u for u in line2 if u["id"] not in used]
        if line2 and engaged and FREE_FLANK_ON:
            groups += self.free_flank_groups(st, foes, line2, used, "line2")      # Z13z6: idle second line into a flank
            line2 = [u for u in line2 if u["id"] not in used]
        if line2:
            c2 = add(line1_center, fwd, -LINE2_BACK)
            if engaged and self.front_ref is not None:
                # Z13z10 (owner G13w8: too far back when the melee began): behind the real front, not the anchor
                c2 = add(self.front_ref, fwd, -LINE2_ENGAGE_BACK)
            if CL.CMD6A_ON:   # CMD6a: the slot moves sideways towards the sector that needs line 2
                c2 = CL.line2_point(self, st, c2, fwd, lat, line2)
            groups.append(self.line_group("Line 2", line2, c2, 30.0))
            used |= {u["id"] for u in line2}
        # --- withdrawn units
        for uid, t0 in list(self.retreating.items()):
            u = st["by_id"].get(uid)
            if not u or not self.alive(u) or uid in used:
                continue
            back = self.retreat_point(u)
            groups.append({"name": "Retreat %s" % uid, "units": [uid], "task": "move", "to": list(back),
                           "shape": "line", "face": list(add(back, fwd, 100)), "run": True})
            self.notes[uid] = "pulls back to recover"
            used.add(uid)
        # --- reserve and guard
        groups += self.reserve_groups(st, foes, line1_center, fwd, lat, used)
        # --- Hammer
        groups += self.hammer_groups(st, FE.keep(self, foes) if FE1_ON else foes, line1, fwd, lat, used)   # FE1
        # --- artillery (Z24: behind the first line, own targets; twai_arty_off.txt = as other missiles)
        groups += self.arty.field_groups(self, st, foes, line1_center, fwd, lat, used)
        # --- missiles
        groups += self.missile_groups(st, foes, line1, line1_center, fwd, lat, used)
        # --- ambush
        groups += self.ambush_groups(st, foes, used)
        # --- General
        groups += self.general_groups(st, foes, line1, line1_center, fwd, lat, used)
        groups += GR3.mate_groups(self, st, foes, used)   # GEN3: a free own rider strikes with the general
        if GP.GE4_ON:
            GP.apply(self, st, groups, foes, used)   # GE4: the general's slot behind the centre of line 1
        GR3.out_move(self, st, groups)   # CYC1: GEN3 out the way he came, pause there (switch CYC1_ON)
        if GG.GE3_ON:
            GG.apply(self, st, groups, foes, used)   # GE3: guards stay on the rider at the general, keep-away
        if L2H.MX1_ON:   # MX1: idle line 2 walks behind the hardest fighting line 1 unit (after SP3b inside GE4)
            L2H.apply(self, st, groups, foes)
        if TM.TR1_ON:   # TR1: missiles on cliff edges, single cavalry moves round forest and steep ground
            TT.apply(self, st, groups, foes)
        # --- all others hold
        rest = [u["id"] for u in self.own(st) if u["id"] not in used]
        if rest:
            groups.append({"name": "others", "units": rest, "task": "halt", "engage_within_m": 40})
        if FE1_ON:
            FE.hunt(self, st, groups, foes)   # FE1: free riders hunt an uncovered enemy general
        if F3_ON:
            GNG.apply(self, st, groups, foes)   # F3: one pursuer per router, two angles, cavalry gang up
        CSP.apply(self, st, groups, foes)   # SP2 (switch CSP.SP2_ON): 5 s cycle on spears, endgame against only spears
        if F5_ON:
            CC.apply(self, st, groups, foes)   # F5+H3: cavalry cycle, disengage, foot back after a rout
        if FRONT2_ON:
            F2.apply(self, st, groups, foes)   # H2: sides, unfaced enemies / gaps, suicide check on the final groups
        PK.apply(self, st, groups, foes)   # PK1 (switch PK.PK1_ON): pikes pinned only while a flanker comes
        PKB.apply(self, st, groups, foes)   # PK4 (switch PKB.PK4_ON): no foot grind into a pike front
        SPG.apply(self, st, groups, foes)   # SP1 (switch SPG.SP1_ON): melee on cavalry charges, spear ids for the executor
        FR.publish(self, st, foes)   # FR1 (switch FR.FR1_ON): pike/phalanx ids for the executor, FR1 log lines
        st["pa1_field"] = True   # PA1 (switch twai_patharound.PA1_ON): field battle, the executor paths round unit blocks
        DPT.publish(self, st)   # DPL6 (switch DPT.DPL6_ON): st["dpl6_rh"] for PA1, rider army rides through traps when no way round
        if DP.DP1_ON:   # DP1: per unit width of the pikes and hoplites for the executor (field only)
            st["dp1_width"] = DP.widths(self, st)
            WSW.mark(st)   # WS1: u["width_dp1"] for LK.width (PKW1 wall, BA2 and LH1 lanes, BO1 slot laterals)
        GNP.final(self, st, groups)   # GN1 (switch GNP.GN1_ON): general on pikes only pinned, st["gn1_through"] for PA1
        FFL.apply(self, st, groups, foes)   # FA1 (switch FFL.FA1_ON): st["fa1_face"], holders face flank threats
        if PT.PT1_ON:   # PT2: a planned unit taken off its task is logged and reported to Claude
            PTC.check(self, st, groups)
        plan = {"intent": "%s | Phase %s" % ((self.plan or {}).get("intent", ""), self.phase), "groups": groups,
                "speeds": self.speed_table(st)}
        abil = ABLL.early(self, st, groups, foes)   # ABL1 off: abilities, Z24 ammunition, R2 extra lines here (else late)
        if FATIGUE_ON:
            FA.calm_groups(self, st, groups, foes)   # B1b: tired groups walk while the enemy is far
        if LARGE_ON:
            LG.melee_groups(self, st, groups)   # L4c: elephants/chariots charge instead of shooting
        MSH.apply(self, st, groups, foes)   # MSH1 (switch MSH.MSH1_ON): half range for missile foot, before MS1
        if MCOVER_ON:
            MC.cover_groups(self, st, groups, foes, CONTACT)   # MS1: missile foot never ahead alone
        if SV.SV1_ON:   # SV1: missile riders with ammunition skirmish, evade move in time (later writers: SW1, MX2, CMD1, ARB5)
            SV.apply(self, st, groups, foes)
        if SKF.SK2_ON:   # SK2: missile foot skirmishes while no enemy rider hits it unanswered (st["sk2_skirm"])
            SKF.apply(self, st, groups, foes)
        if OF.LF2_ON:   # LF2: flank and rear threats to line 2 / reserve, one facing each; LF2 line with the battle state
            OF.apply(self, st, groups, foes)
        for _late in (LK.apply, PKW.apply, LH.apply, CO.apply):   # LC1, PKW1, LH1, CO1 late pass (switches in modules)
            try:
                _late(self, st, groups, foes)
            except Exception as e:  # noqa: BLE001
                self.log("LC1/PKW1/CO1 error: %s" % e)
        if BF.BF1_ON:   # BF1: one binder per spear or pike front, the next walks round (after the late pass)
            BF.apply(self, st, groups, foes)
        if RN.RN1_ON or RN.RN1B_ON:   # RN1: the forming phase is run; RN1b: far foot runs when he could be there first
            RN.apply(self, st, groups, foes)
        if AQ.TERR2B_ON:   # TERR2c: the army runs to the hill when only running keeps the 10 s lead
            AQ.run_groups(self, st, groups, foes)
        if SWT.SW1_ON:   # SW1: plain spears take the charge standing, strike back 5 s after the impact (later writers: MX2, CMD1, ARB5)
            SWT.apply(self, st, groups, foes)
        if BRC.BR1_ON and not ABLL.on(st):   # BR1: the Reform the Line lines of the bracing units go out this step
            abil += BRC.lines(self)
        if CSW.CS1_ON:   # CS1: on clear cavalry superiority the riders seek and attack the enemy riders
            CSW.apply(self, st, groups, foes)
        if HLS.GH6_ON:   # GH6: the general held back by GN2: his hunt group re-checks without him (before CMD4, JG1)
            HLS.apply(self, st, groups, foes)
        if CMDC.CMD4_ON:   # CMD4: cavalry group screens its skirmishers, charges together, falls back (before CH1)
            CMDC.apply(self, st, groups, foes)
        if CH.CH1_ON:   # CH1: riders wait behind own spears while outnumbered, strike only bound or routing riders
            CH.apply(self, st, groups, foes)
        if IR.IR1_ON:   # IR1: an idle shock or melee rider gets a job (hammer on a bound enemy, ride round the line)
            IR.apply(self, st, groups, foes)
        if JG.JG1_ON:   # JG1: javelin riders hunt his general when reachable and safe (after CH1, before WR1 and ESC1)
            JG.apply(self, st, groups, foes)
        if DS.DD2_ON or DS.DD2G_ON:   # DD2: riders strike an alone group or his general at a good local ratio
            DS.apply(self, st, groups, foes)
        if GM.GH2_ON:   # GH2: all free riders mass on his far general at a good ratio (after DD2, before WR1 and ESC1)
            GM.apply(self, st, groups, foes)
        if IR.SPV1_ON:   # SPV1: a free shock or melee rider evades closing spears (side step round the flank or behind foot)
            IR.spv1_apply(self, st, groups, foes)
        if WR.WR1_ON:   # WR1: a rider that moves away from a closing enemy rider runs, it does not walk
            WR.apply(self, st, groups, foes)
        if ESC.ESC1_ON:   # ESC1: a run the unit cannot win becomes a counter-charge (riders) or a halt facing it (foot)
            ESC.apply(self, st, groups, foes)
        if CV.FC3_ON:   # FC3: less mass: convex line, wings turned back, ring when encirclement is coming
            CV.apply(self, st, groups, foes)
        if BB.FC2_ON:   # FC2: an encircled remnant of 2 to 4 foot units stands back to back (bends the block rule)
            BB.apply(self, st, groups, foes)
        if OS.OS1_ON:   # OS1: no attack from the side an own unit already fights from (unless it is losing)
            OS.apply(self, st, groups, foes)
        if SOG.SPG1_ON:   # SPG1: spears on his mounted general near our foot, a losing rider falls back behind spears
            SOG.apply(self, st, groups, foes)
        if SK.SEEK1_ON:   # SEEK1: attacker, no enemy in sight: riders (then pairs, singles) comb the area, contact, gather
            SK.apply(self, st, groups, foes)
        if AH.MX2_ON:   # MX2: minimum hold of the owner (8 s) against equal or lower classes, before the meter
            AH.apply(self, st, groups, foes)
        if CMD.CMD1_ON:   # CMD1: sector and formation board (tac.board), "CMD1:" log lines, measure only
            CMD.update(self, st, groups)
            if LD.CMD6B_ON:   # CMD6b: one target owner per line 1 unit, line 1 stances (after every writer)
                LD.settle(self, st, groups, foes)
        if FS.VIS1E_ON:   # VIS1e: far archers (defender), the general on a hidden shooter, before VIS1c's rewrite
            FS.apply(self, st, groups, foes)
        if SF.VIS1C_ON:   # VIS1c: an attack on a hidden shooter walks to its spot, the walk goes on to its ghost spot
            SF.apply(self, st, groups)
        if HCC.HC1C_ON or HCC.HC1C_SHOCK_ON:   # HC1c: a rider in contact attacks, shock riders charge from 60 m
            HCC.late(self, st, groups, foes)
        GFR.apply(self, st, groups, foes)   # GE1 fix: the general under missile fire leaves their range (field, village, fort)
        groups = VCY.finish(self, st, foes, groups, used, STREETCAV_ON)   # CTY1 fix 09.12.: village defence, *_VIL_ON
        if FSH.UF3_ON:   # UF3: settlement defence under fire it cannot answer: shelter out of his range or sortie
            FSH.apply(self, st, groups, foes)
        if PAD.PA2_ON:   # PA2: a line member attacking the enemy in front of its slot: PA1 takes the direct path
            PAD.mark(self, st, groups, foes)
        if ARB.ARB0_ON:   # ARB0: owner of each unit after the last group writer (FX3: after PA2), churn and ping-pong log only
            ARB.meter(self).update(self, st, groups)
        if PRO.ARB5_MODE != "off":   # ARB5 resolver slot (after the ARB0 meter, before the ABL1 block): shadow, field
            PRO.resolve(self, st, groups, foes)   # twai_propose: logs where one resolver would decide differently
        if MCL.ARB3_ON:   # ARB3: held foot in melee (no may_leave exit) get a melee claim in tac._prop
            MCL.update(self, st, groups, foes)
        abil = ABLL.late(self, st, groups, foes, abil)   # ABL1: abilities, ammunition, extra and BR1 lines on the final groups
        RUN1.apply(self, groups)   # RUN1 (owner 08.12.): defenders in villages and cities always run
        for g in groups:
            for k in ("to", "face"):
                if g.get(k):
                    g[k] = [round(g[k][0] / 5.0) * 5.0, round(g[k][1] / 5.0) * 5.0]
            for p in g.get("positions") or []:
                p["x"], p["z"] = round(p["x"] / 5.0) * 5.0, round(p["z"] / 5.0) * 5.0
        self.last_groups = groups   # for checks
        sig = json.dumps(groups, sort_keys=True, default=str)
        sig += WSW.sig(self, st, groups)   # WS1: the DP1 widths in the signature (new slots), "WS1: slots" log
        if sig == self.last_groups_sig:
            return None, abil
        self.last_groups_sig = sig
        return plan, abil

    def speed_table(self, st):
        """Z15b: [speed_run, speed_charge] per unit for the executor (no evading from cavalry that charges faster)."""
        out = {}
        for u in st["units"]:
            d = self.db.get(u["type"])
            if d.get("speed_run"):
                out[u["id"]] = [d["speed_run"], d.get("speed_charge") or d["speed_run"]]
        return out

    def siege_finish(self, st, foes, groups, used):
        """step() in siege mode: Claude's directives, then wall, gates, reserve; everything through the final filter."""
        groups += self.siege_step(st, foes, used)
        if LT.LATE1S_ON and self.siege_def():   # LATE1s (A9): a late reserve waits at the main square (victory point)
            groups = LT.siege_defence(self, st, groups)
        kept = SNN.keep(groups) if STREETNET_ON and self.siege_def() else None   # SN3b: Claude's groups survive ...
        if SIEGE_FALLBACK_ON and self.siege_def():
            groups = self.fallback_override(st, foes, groups, used)
        if kept:
            groups = SNN.restore(self, st, foes, groups, kept, used)   # ... the fall back override (logged)
        if CW.SG1_ON and self.siege_def():   # SG1: wall door blocks, wall missile targets, last stand (city.3 to 7)
            groups = CW.groups(self, st, foes, groups, used)
        if SL.SL_ON and self.siege_def():   # SN5b: sortie riders re-enter self.sally, their old orders are dropped
            groups = SL.groups(self, st, foes, groups, used)
        if STREETCAV_ON and self.siege_def():   # SN3a: cavalry over the street net into the rear of pinned enemy foot
            groups = SC.groups(self, st, foes, groups, used)
        if SX.SX1_ON and self.siege_def():   # SX1 (A9): losing street riders and the general leave along street knots
            groups = SX.groups(self, st, foes, groups, used)
        if RG.RG_ON and self.siege_def():   # RG1: intruders behind a street blockade, open rear guards
            groups = RG.groups(self, st, foes, groups, used)
        if CD.CD_ON and self.siege_def():   # SN5a: a rider's attack into a front (any source) becomes a lurk
            groups = CD.gate(self, st, foes, groups, used)
        GFR.apply(self, st, groups, foes, used)   # GE1 fix: the general under missile fire leaves their range (siege defence)
        if ARB.ARB0_ON and ARB.ARB0_SIEGE_ON:   # ARB0 fix b: the owner, flip and move-flip meter in the siege path (log only)
            ARB.meter(self).update(self, st, groups)
        rest = [u["id"] for u in self.own(st) if u["id"] not in used]
        if rest:
            groups.append({"name": "others", "units": rest, "task": "halt"})
        groups = self.siege_filter(groups, st)
        if SL.SL_ON and self.siege_def():   # SN5b: the sortie orders pass the filter (it lets out only directed sallies)
            groups = SL.after(self, groups)
        if FSH.UF3_ON and self.siege_def():   # UF3: after the filter (a sortie leaves the walls), before SD1 (passes it)
            FSH.apply(self, st, groups, foes)
        if CTY.CTY1_ON and self.siege_def():   # CTY1: city board (sectors, blockades, goal), measure only; SD1 stays last
            CTY.update(self, st, foes, groups)
        if SD.SD1_ON and self.siege_def():   # SD1: W1/W2 on the final orders, defenders stay inside the walls
            groups = SD.fence(self, st, groups)
        if CSW.CS1_SIEGE_WIDE_ON:   # CS1 fix 15.12.: several riders on a pack outside the walls ride wide (twai_cavsweep.siege_wide)
            CSW.siege_wide(self, st, foes, groups)
        if not SIEGE_SHIPS_COMMAND:
            # Claude's groups with ships: the executor would refuse them with an E501 on every plan (Z1b)
            ships = {u["id"] for u in st["units"] if u["side"] == "A" and u["kind"] == "ship"}
            cut = sorted({x for g in groups for x in g["units"] if x in ships})
            if cut:
                groups = [dict(g, units=[x for x in g["units"] if x not in ships]) for g in groups]
                groups = [g for g in groups if g["units"]]
                if not self.ships_told:
                    self.ships_told = True
                    self.log("Siege: ships %s stay with the game AI (the executor never commands ships)" % ", ".join(cut))
        plan = {"intent": "%s | siege, phase %s" % ((self.plan or {}).get("intent", ""), self.phase), "groups": groups,
                "speeds": self.speed_table(st)}
        released = {x for g in groups if g.get("task") == "release" for x in g["units"]}
        abil = [l for l in self.abilities(st, groups, foes) if l[2:].split(",", 1)[0] not in released]
        abil += [l for l in self.extra_lines if l[2:].split(",", 1)[0] not in released]   # Z13y: fire, skirmish, guard
        if GDM.GRD1_ON and self.siege_def():   # GRD1: guard mode on/off for gate, street and square holders
            abil += GDM.lines(self, st, groups)
        self.update_carriers(st, foes)
        abil += self.ammo.lines(self, st, groups, self.carriers)   # Z24 (flaming as Z13y, plus heavy, pots ...)
        RUN1.apply(self, groups)   # RUN1 (owner 08.12.): defenders in villages and cities always run
        if LARGE_ON:
            LG.melee_groups(self, st, groups)   # L4c
        for g in groups:
            for k in ("to", "face"):
                if g.get(k):
                    g[k] = [round(g[k][0] / 5.0) * 5.0, round(g[k][1] / 5.0) * 5.0]
            for p in g.get("positions") or []:
                p["x"], p["z"] = round(p["x"] / 5.0) * 5.0, round(p["z"] / 5.0) * 5.0
        self.last_groups = groups
        sig = json.dumps(groups, sort_keys=True, default=str)
        if sig == self.last_groups_sig:
            return None, abil
        self.last_groups_sig = sig
        return plan, abil

    # ----------------------------------------------------------- Building blocks
    def posture(self):
        return (self.plan or {}).get("posture", "attack")

    def front_dist(self, line1, foes, fwd):
        if not line1 or not foes:
            return None
        return min(dist(pos(a), pos(e)) for a in line1 for e in foes)

    def lat_of(self, u, center, lat):
        return dot((u["x"] - center[0], u["z"] - center[1]), lat)

    def line_group(self, name, units, center, engage=None):
        fwd, _ = self.axes()
        g = {"name": name, "units": [u["id"] for u in units], "task": "move", "to": [center[0], center[1]],
             "shape": "line", "face": list(add(center, fwd, 300.0)), "run": False}
        if FC.FC1_ON:   # FC1: in engage an idle Line 1/Line 2/Reserve group faces the enemies near it
            g["face"] = FC.group_face(self, name, center, g["face"])
        if engage:
            g["engage_within_m"] = engage
        for u in units:
            self.notes[u["id"]] = name
        return g

    def update_phase(self, st, line1, foes, front, ex_status):
        now = st["tick"]
        if UF.UF1_ON and UF.attack(self, st):   # UF1: units without testudo under fire: the defence ends
            return
        fwd, _ = self.axes()
        routed = [u for u in VI.units(self, st) if u["side"] == "E" and u["kind"] != "ship" and u["routing"]]   # VIS1
        total_e = [u for u in VI.units(self, st) if u["side"] == "E" and u["kind"] != "ship"]   # VIS1: known only
        if total_e and len(routed) >= 0.6 * len(total_e) and self.phase == "engage":
            self.set_phase("pursuit", st)
            return
        if SA.DEF2_ON and SA.update(self, st, foes):   # DEF2: superior defender attacks (2.5 for 20 s, 1.6 when he waits 60 s)
            return
        if DA.DA1_ON and DA.update(self, st, foes):   # DA1: clear superiority ends the wait before the main contact
            return
        if SO.SO1_ON:   # SO1: the attacker's block does not stand still before a waiting enemy
            SO.update(self, st, foes)
        if self.phase in ("engage", "pursuit"):
            return
        if front is not None and (front < ENGAGE_DIST or (self.posture() == "defend" and front < HOLD_ENGAGE)):
            self.set_phase("engage", st)
            return
        on_slot = [u for u in line1 if ex_status.get(u["id"], "").startswith("on slot")]
        formed = not line1 or len(on_slot) >= LINE_FORMED * len(line1)
        if AQ.TERR2B_ON and self.phase == "form" and AQ.hold(self, st, formed, front):   # TERR2b: on the hill
            return
        if self.phase == "form" and (formed or now - self.phase_since > 60):
            self.set_phase("advance" if self.posture() == "attack" else "hold", st)
            return
        known = foes or [u for u in VI.units(self, st) if u["side"] == "E" and u["kind"] != "ship" and self.alive(u)]
        if self.phase == "advance":
            # next step when the line stands or after STEP_MAX_WAIT. Without visible enemies: last
            # seen positions, otherwise in facing direction (2026-11-05: the line otherwise stood still).
            if formed or now - self.step_since > STEP_MAX_WAIT:
                fc = centroid(pos(e) for e in known) if known else add(self.anchor, fwd, 400.0)
                if AQ.TERR2B_ON:   # TERR2b: the step aims at the next waypoint of the flat way
                    fc = AQ.step_to(self, st, fc)
                ahead = dot((fc[0] - self.anchor[0], fc[1] - self.anchor[1]), fwd)
                if ahead > ADVANCE_STOP:
                    step = min(ADVANCE_STEP, ahead - ADVANCE_STOP)
                    if AP.AP1_ON:   # AP1: no step while the anchor is more than AP1_LEAD_M ahead of the line
                        step = AP.limit(self, st, step)
                    if TM.TR1_ON:   # TR1: no step uphill into a stronger line without need (twai_terraintac)
                        step = TT.uphill(self, st, step, fc)
                    # track the facing to the enemy centre of mass, push the anchor onto the line towards it
                    newfwd = norm(fc[0] - self.anchor[0], fc[1] - self.anchor[1])
                    self.anchor = add(self.anchor, newfwd, step)
                    self.face = add(self.anchor, newfwd, 300.0)
                    self.step_since = now
                elif front is not None and front < ENGAGE_DIST + 60:
                    self.set_phase("engage", st)
        if self.phase == "hold" and known and not self.siege_known_def():
            if DW.DW1_ON and (DW.recheck(self, st) or DW.waits(self, st)):   # DW1: 10 s ratio re-check; defender waits
                return
            # Defence: if the enemy stands still for long, attack anyway after 120 s (the battle has to go on).
            # Not when the AI defends a city: there time works for it (strategy.md).
            if now - self.phase_since > 120 and front is not None and front > 250:
                self.log("Enemy waits, defence becomes attack")
                self.plan["posture"] = "attack"
                self.set_phase("advance", st)

    def update_assign(self, st, units, foes):
        """Pairings for the units of the first line (and reliefs). In order over ALL units,
        so that paths do not cross. Units in melee keep their target, held pairings
        (younger than HOLD_S) are strongly preferred; a switch needs SWITCH_GAIN more value."""
        pr1 = PRF.assign(self, st, units, foes) if PRF.PR1_ON else None   # PR1: from 100 m frontal, contact by distance
        if pr1 is not None:
            return pr1
        now = st["tick"]
        _, lat = self.axes()
        c = self.anchor
        alive_foes = {e["id"]: e for e in foes}
        own_all = self.own(st)
        fixed, held = {}, {}
        # Unreachable: distance to the target does not shrink for UNREACH_S (cavalry or skirmishers evade)
        for u in units:
            cur = self.assign.get(u["id"])
            if not cur or cur[0] not in alive_foes:
                self.pair_track.pop(u["id"], None)
                continue
            d = dist(pos(u), pos(alive_foes[cur[0]]))
            tr = self.pair_track.get(u["id"])
            if not tr or tr[0] != cur[0] or d < tr[2] - UNREACH_GAIN_M or d < CONTACT * 1.6:
                self.pair_track[u["id"]] = (cur[0], now, d)
            elif now - tr[1] >= UNREACH_S:
                self.block[(u["id"], cur[0])] = now + PAIR_BLOCK_S
                self.assign.pop(u["id"], None)
                self.pair_track.pop(u["id"], None)
                self.log("Pairing %s against %s given up: no progress in %d s (%.0f m)" % (u["id"], cur[0], UNREACH_S, d))
        for u in units:
            cur = self.assign.get(u["id"])
            touching = [e for e in foes if dist(pos(u), pos(e)) < CONTACT]
            if touching and (not cur or cur[0] not in {e["id"] for e in touching}):
                # really in melee with another enemy: that is now the pairing (the report is then right too)
                e = min(touching, key=lambda f: dist(pos(f), pos(u)))
                self.assign[u["id"]] = (e["id"], now)
                fixed[u["id"]] = e["id"]
                continue
            if cur and cur[0] in alive_foes:
                if dist(pos(u), pos(alive_foes[cur[0]])) < CONTACT:
                    fixed[u["id"]] = cur[0]
                elif now - cur[1] < HOLD_S:
                    held[u["id"]] = cur[0]
                else:
                    held[u["id"]] = cur[0]
        # held pairings that now cross (enemy ran across) are released
        hl = [(uid, t) for uid, t in held.items()]
        for i in range(len(hl)):
            for j in range(i + 1, len(hl)):
                (a1, t1), (a2, t2) = hl[i], hl[j]
                if t1 == t2:
                    continue
                la = self.lat_of(st["by_id"][a1], c, lat) - self.lat_of(st["by_id"][a2], c, lat)
                le = self.lat_of(alive_foes[t1], c, lat) - self.lat_of(alive_foes[t2], c, lat)
                if la * le < -400:
                    held.pop(a1, None)
                    held.pop(a2, None)
        near = [e for e in foes if min((dist(pos(e), pos(u)) for u in units), default=1e9) < ENGAGE_DIST * 2.2]
        for t in set(fixed.values()) | set(held.values()):
            if t in alive_foes and alive_foes[t] not in near:
                near.append(alive_foes[t])
        if not near or not units:
            return dict(fixed)
        fo = sorted(near, key=lambda e: self.lat_of(e, c, lat))
        ow = sorted(units, key=lambda u: self.lat_of(u, c, lat))

        def base(u, e):
            s = matchup(self.db, u, self.db.role_of(u), e, self.db.role_of(e))
            s = s - dist(pos(u), pos(e)) / 40.0 + 30.0
            if STARTPLAN_ON:
                s += SP.pair_bonus(self, u, e)   # Package S: Claude's opposite pair
            mates = [a for a in own_all if a["id"] != u["id"] and dist(pos(a), pos(e)) < CONTACT * 1.4]
            if mates:
                # Enemy is already engaged: whoever joins hits flank or rear
                s += HELP_BONUS
                if any(len(self.contacts(a, foes)) >= 2 for a in mates):
                    s += HELP_OUTNUMBERED
            elif not is_cav(self.db.role_of(u)):
                re_ = self.db.role_of(e)
                if is_cav(re_):
                    s -= FREE_CAV_MALUS
                elif is_missile(re_) and dist(pos(u), pos(e)) > 50:
                    s -= FREE_MISSILE_MALUS
            return s

        def score(u, e):
            uid = u["id"]
            if uid in fixed:
                return 1000.0 if fixed[uid] == e["id"] else -1000.0
            if self.blocked(uid, e["id"], now):
                return -1000.0
            if LK.LC3_ON and not LK.pair_ok(self, st, u, e):   # LC3: a line 1 pair on riders only as LC1 lets it
                return -1000.0
            if not self.catchable(u, e, st, own_all)[0]:
                return -1000.0      # Z15b: free fast cavalry is not chased by foot (pairing blocked idle in G15)
            s = base(u, e)
            if held.get(uid) == e["id"]:
                young = now - self.assign[uid][1] < HOLD_S
                s = s * SWITCH_GAIN + (60.0 if young else 8.0)
            return s
        new = order_preserving_assign(ow, fo, score)
        for uid, t in fixed.items():
            new[uid] = t
        for uid, t in new.items():
            cur = self.assign.get(uid)
            if not cur or cur[0] != t:
                self.assign[uid] = (t, now)
        return new

    def retreat_point(self, u):
        p = VDF.rest_point(self, u)   # VIL4h (b): in a VIL4e village defence it rests on the square ring
        if p is not None:
            return p
        fwd, lat = self.axes()
        if FRONT_FOLLOW and self.front_ref is not None:
            # Z13z10 (owner G13w8: "the orderly retreat worked, but too far from the fight to help again after it
            # reformed"): RETREAT_FRONT_BACK_M behind the real front; the reference is kept from the start of the retreat
            ref = self.retreat_ref.setdefault(u["id"], self.front_ref) if hasattr(self, "retreat_ref") else self.front_ref
            return add(add(ref, fwd, -RETREAT_FRONT_BACK_M), lat, self.lat_of(u, ref, lat))
        return add(add(self.anchor, fwd, -LINE2_BACK - 25), lat, self.lat_of(u, self.anchor, lat))

    def end_retreats(self, st, used):
        """End the retreat for recovery (game test 4, 2026-11-05 10:44: A1.3 Principes stayed in retreat until the end of
        the battle because Claude's directives kept sending them forward and they never reached the
        rally point. Every time a directive expired, it walked back again. In addition the retreat group
        appeared next to Claude's group: 190 warnings E501).
        End when: Claude gives the unit a directive, it has arrived, or RETREAT_MAX_S are over.
        After that it is second line."""
        for uid, t0 in list(self.retreating.items()):
            u = st["by_id"].get(uid)
            if not u or not self.alive(u):
                self.retreating.pop(uid, None)
                continue
            why = None
            if uid in used:
                why = "directive from Claude"
            elif self.tick - t0 > 25 and dist(pos(u), self.retreat_point(u)) < 20:
                why = "angekommen"
            elif self.tick - t0 > RETREAT_MAX_S:
                why = "%d s over" % RETREAT_MAX_S
            if why:
                self.retreating.pop(uid)
                self.retreat_ref.pop(uid, None)
                self.roles[uid] = "line2"
                self.log("Retreat %s ended (%s), now second line" % (uid, why))

    def handle_relief(self, st, line1, line2, foes):
        """Relief of a clearly inferior unit of the first line by the second line."""
        now = st["tick"]
        by = st["by_id"]
        # running reliefs: reliever in melee -> old unit pulls back
        for old, new in list(self.relief.items()):
            o, n = by.get(old), by.get(new)
            t = self.assign.get(old, (None,))[0]
            if not o or not n or not self.alive(n) or not self.alive(o) or not t or t not in by or not self.alive(by[t]):
                self.relief.pop(old, None)
                continue
            if dist(pos(n), pos(by[t])) < CONTACT:
                self.relief.pop(old)
                self.retreating[old] = now
                self.roles[new] = "line1"
                self.assign[new] = (t, now)
                self.assign.pop(old, None)
                self.log("Relief: %s takes over %s, %s pulls back" % (new, t, old))
        free2 = [u for u in line2 if u["id"] not in self.relief.values() and self.alive(u)]
        for u in line1:
            if u["id"] in self.relief or u["id"] in self.retreating or not free2:
                continue
            cur = self.assign.get(u["id"])
            if not cur or cur[0] not in by:
                continue
            e = by[cur[0]]
            if dist(pos(u), pos(e)) > CONTACT:
                self.melee_since.pop(u["id"], None)
                continue
            self.melee_since.setdefault(u["id"], now)
            lo, le = self.losses(u["id"], now), self.losses(e["id"], now)
            weak = u["men"] < RELIEF_MEN * self.init_men.get(u["id"], u["men"])
            losing = lo > RELIEF_RATIO * max(le, 3)
            long_melee = now - self.melee_since[u["id"]] > RELIEF_MELEE_S and e["men"] >= 0.8 * u["men"]
            if (weak and losing) or long_melee:
                best = min(free2, key=lambda n: dist(pos(n), pos(e)) - 3 * matchup(self.db, n, self.db.role_of(n), e, self.db.role_of(e))
                           + (FA.relief_cost(self, n["id"]) if FATIGUE_ON else 0.0))   # B1b: fresh units first
                self.relief[u["id"]] = best["id"]
                self.assign[best["id"]] = (e["id"], now)
                free2.remove(best)
                self.log("Relief requested: %s (%d men, -%d/10 s) against %s (-%d/10 s), reliever %s" % (
                    u["id"], u["men"], lo, e["id"], le, best["id"]))

    def free_flank_groups(self, st, foes, cands, used, kind):
        """Z13z6 (owner 09.11.: "triarii stood idle in the background for a long time; when there is nothing to do and
        no unit that could be caught: into the flank of other units"; "light infantry too: into the flanks when no enemy
        is in front of it any more and it can fall into the side"): own foot (not the general, no cavalry, no artillery,
        missiles only without ammunition) that is not in melee and has no free enemy within FREE_FRONT_M for
        FREE_IDLE_S[kind] s attacks an enemy that is in melee with own units, with attack_from flank (the executor runs
        it round to the side first). The reserve only goes while no free enemy is near the army. One flanker per enemy."""
        if not (FREE_FLANK_ON and self.phase in ("engage", "pursuit") and foes):
            return []
        now = st["tick"]
        own = self.own(st)
        groups = []

        def bound(e, but=None):
            return any(a["id"] != but and dist(pos(e), pos(a)) < CONTACT * 1.4 for a in own)

        free_foes = [e for e in foes if not bound(e)]
        for k in [k for k, (eid, _t) in self.free_job.items()
                  if k not in st["by_id"] or not self.alive(st["by_id"][k]) or eid not in st["by_id"]
                  or not self.alive(st["by_id"][eid])]:
            self.free_job.pop(k, None)
        taken = {}
        for uid, (eid, _t) in self.free_job.items():
            taken[eid] = taken.get(eid, 0) + 1
        if kind == "reserve":
            army = [a for a in own if not self.is_general(a)]
            ac = centroid(pos(a) for a in army) if army else self.anchor
            near_free = [e for e in free_foes if not is_missile(self.db.role_of(e)) or is_cav(self.db.role_of(e))]
            if any(dist(pos(e), ac) < FREE_RESERVE_FREE_M for e in near_free):
                for u in cands:
                    self.free_since.pop(u["id"], None)
                return []
        for u in cands:
            uid = u["id"]
            if uid in used or not self.alive(u):
                continue
            r = self.eff_role(u)
            ammo = u.get("ammo")
            if self.is_general(u) or r == "artillery" or (is_cav(r) and kind != "hammer"):
                continue
            missile_kind = is_missile(r) and kind != "hammer"
            if missile_kind and not (ammo is not None and ammo <= 0) and kind != "shooter":
                continue      # missiles with ammunition shoot (Z13z7: unless they stood idle, kind "shooter")
            job = self.free_job.get(uid)
            if job:
                t = st["by_id"].get(job[0])
                if (t is not None and self.alive(t) and bound(t, uid) and now - job[1] < FREE_FLANK_MAX_S):
                    groups.append(self.free_group(uid, t["id"], kind))
                    self.notes[uid] = "nothing in front of it: flank job on %s" % t["id"]
                    used.add(uid)
                    continue
                self.free_job.pop(uid, None)
                self.free_since[uid] = now
                taken[job[0]] = max(0, taken.get(job[0], 1) - 1)
            front_m = FREE_FRONT_M * (0.5 if kind in ("hammer", "shooter") else 1.0)
            if self.contacts(u, foes) or any(dist(pos(e), pos(u)) < front_m for e in free_foes):
                self.free_since.pop(uid, None)
                continue
            t0 = self.free_since.setdefault(uid, now)
            idle = FREE_IDLE_S.get(kind if kind in ("hammer", "shooter") else ("missile" if missile_kind else kind), 30)
            if now - t0 < (CL.idle_s(self, st, u, kind, idle) if CL.CMD6A_ON else idle):   # CMD6a: wrap a strong main
                continue
            pool = [e for e in foes if bound(e, uid) and dist(pos(e), pos(u)) <= FREE_REACH_M
                    and taken.get(e["id"], 0) < FREE_PER_TARGET]
            pool = BU.flank_pool(self, u, pool, now) if B2B_ON else pool   # B2b: cavalry skips 90+
            pool = [e for e in pool if LK.may_side(self, st, u, e)] if LK.LC2_ON else pool   # LC2: line 1 only near
            pool = CL.flank_pool(self, st, u, pool, kind) if CL.CMD6A_ON else pool   # CMD6a: weak sector, own sector
            pool = CM7B.empty_pool(self, st, u, pool, kind) if CM7B.CMD7B_ON else pool   # CMD7b: empty missiles
            pool = L2H.flank_pool(self, st, u, pool, kind) if L2H.MX1_ON else pool   # MX1: line 2 off far cav melees
            pool = OS.flank_pool(self, st, u, pool, foes, "rear" if kind == "hammer" else "flank") \
                if OS.OS1_ON else pool   # OS1: only an enemy with a side free of own units (not losing)
            pool = SOG.flank_pool(self, st, u, pool, cands, used) if SOG.SPG1_ON else pool   # SPG1: spears on riders
            if not pool:
                continue

            def val(e):
                v = -dist(pos(e), pos(u)) / 50.0
                mates = [a for a in own if a["id"] != uid and dist(pos(e), pos(a)) < CONTACT * 1.4]
                if any(self.losses(a["id"], now) > RESCUE_RATIO * max(self.losses(e["id"], now), 1) for a in mates):
                    v += 25.0      # an own unit there is losing
                v += CL.flank_bonus(self, st, u, e, kind) if CL.CMD6A_ON else 0.0   # CMD6a: the main effort first
                v += 15.0 * (1.0 - e["men"] / float(self.init_men.get(e["id"], e["men"]) or 1))
                tf = facing_vec(e.get("bearing"))
                if tf is not None:
                    rel = (u["x"] - e["x"], u["z"] - e["z"])
                    if math.hypot(*rel) > 1 and angle_between(tf, rel) >= FLANK_CONE:
                        v += 10.0  # already beside or behind it
                v += MSH.flank_val(self, u, e, kind)   # MSH1: a shielded target gains most from a flank shot
                return v
            t = max(pool, key=val)
            self.free_job[uid] = (t["id"], now)
            taken[t["id"]] = taken.get(t["id"], 0) + 1
            mates = [a["id"] for a in own if a["id"] != uid and dist(pos(t), pos(a)) < CONTACT * 1.4]
            how = {"hammer": "charges into the rear of", "shooter": "shoots from the flank at"}.get(kind, "falls into the side of")
            self.log("Free flank: %s (%s, nothing to do for %d s) %s %s (in melee with %s)" % (
                uid, "missiles without ammunition" if missile_kind and kind != "shooter" else (
                    "idle cavalry" if kind == "hammer" else "idle missiles" if kind == "shooter" else kind),
                now - t0 + (IDLE_FLANK_S if kind in ("hammer", "shooter") else 0), how, t["id"], ", ".join(mates) or "?"))
            groups.append(self.free_group(uid, t["id"], kind))
            self.notes[uid] = "nothing in front of it: %s %s" % (how, t["id"])
            used.add(uid)
        return groups

    @staticmethod
    def free_group(uid, tid, kind):
        """Z13z7: the flank job by kind: foot into the side, idle cavalry into the rear, idle missiles shoot from the side."""
        g = {"name": "Flank %s" % uid, "units": [uid], "task": "attack", "target": tid,
             "attack_from": "rear" if kind == "hammer" else "flank", "run": True, "on_target_lost": "nearest"}
        if kind == "shooter":
            g["keep_range_m"] = 70
        return g

    def reserve_groups(self, st, foes, center, fwd, lat, used):
        groups = []
        res = [u for u in self.with_role(st, "reserve", "guard") if u["id"] not in used]
        if not res:
            return groups
        line1 = self.with_role(st, "line1")
        # Threats: enemy on the own flank or in the rear, gap in the line
        threats = []
        for e in foes:
            ahead = dot((e["x"] - center[0], e["z"] - center[1]), fwd)
            side = abs(dot((e["x"] - center[0], e["z"] - center[1]), lat))
            half = self.line_halfwidth(line1, center, lat)
            if ahead < -10 and side < half + 150:
                threats.append((ahead, e))       # behind the own front
            elif ahead < 60 and side > half + 20 and side < half + 200 and is_cav(self.db.role_of(e)):
                threats.append((ahead, e))       # cavalry on the flank
        engaged_foes = {t for t, _ in self.assign.values()}
        for _, e in sorted(threats, key=lambda t: t[0]):
            if e["id"] in engaged_foes or not res:
                continue
            best = max(res, key=lambda u: matchup(self.db, u, self.db.role_of(u), e, self.db.role_of(e)) - dist(pos(u), pos(e)) / 50)
            groups.append({"name": "Reserve against %s" % e["id"], "units": [best["id"]], "task": "attack",
                           "target": e["id"], "run": True, "on_target_lost": "halt"})
            self.notes[best["id"]] = "Reserve: fends off %s" % e["id"]
            used.add(best["id"])
            res.remove(best)
            engaged_foes.add(e["id"])
            res_log = self.__dict__.setdefault("reserve_logged", {})
            if res_log.get(best["id"]) != e["id"]:   # log once per unit and threat, not every tick
                res_log[best["id"]] = e["id"]
                self.log("Reserve %s against threat %s" % (best["id"], e["id"]))
        # Gap: routed unit of the first line, its opponent free
        if self.phase == "engage" and res:
            min_res = int((self.plan or {}).get("min_reserve", 1) or 0)
            for uid in self.lost_line1:
                if len(res) <= 0:
                    break
                t = self.assign.get(uid, (None,))[0]
                e = st["by_id"].get(t) if t else None
                if e and self.alive(e) and e["id"] not in engaged_foes and len(res) > max(0, min_res - 1):
                    best = min(res, key=lambda u: dist(pos(u), pos(e)))
                    groups.append({"name": "Reserve fills gap", "units": [best["id"]], "task": "attack",
                                   "target": e["id"], "run": True, "on_target_lost": "halt"})
                    self.notes[best["id"]] = "Reserve: fills gap against %s" % e["id"]
                    used.add(best["id"])
                    res.remove(best)
                    engaged_foes.add(e["id"])
        if RESERVE_ON and res:
            groups += RS.reinforce(self, st, foes, res, used, CONTACT)   # RS1: into a fight the line is losing
            res = [u for u in res if u["id"] not in used]
        if res and FREE_FLANK_ON:
            groups += self.free_flank_groups(st, foes, res, used, "reserve")   # Z13z6: idle reserve into a flank
            res = [u for u in res if u["id"] not in used]
        if res:
            c = RS.slot_center(self, st, center, fwd, RESERVE_BACK) if RESERVE_ON else add(center, fwd, -RESERVE_BACK)
            if CL.CMD6A_ON:   # CMD6a: the slot moves sideways towards the reserve focus (far_from on the moved slot)
                c = CL.reserve_point(self, st, c, fwd, lat, res)
            g = self.line_group("Reserve", res, c, 45.0)
            if RESERVE_ON and self.phase == "engage" and RS.far_from(res, c):
                g["run"] = True     # RS1: the fight moved on, the reserve closes up at a run
            groups.append(g)
            used |= {u["id"] for u in res}
        return groups

    def line_halfwidth(self, line1, center, lat):
        if not line1:
            return 60.0
        return max(abs(self.lat_of(u, center, lat)) for u in line1) + 20.0

    def enemy_line(self, foes):
        """(centre of mass, lateral axis) of the main enemy body."""
        body = [e for e in foes if not is_cav(self.db.role_of(e)) or len(foes) < 4] or foes
        c = centroid(pos(e) for e in body)
        sxx = sum((e["x"] - c[0]) ** 2 for e in body)
        szz = sum((e["z"] - c[1]) ** 2 for e in body)
        sxz = sum((e["x"] - c[0]) * (e["z"] - c[1]) for e in body)
        ang = 0.5 * math.atan2(2 * sxz, sxx - szz)
        return c, (math.cos(ang), math.sin(ang)), body

    def hammer_groups(self, st, foes, line1, fwd, lat, used):
        groups = []
        side_pref = (self.plan or {}).get("hammer_side", "both")
        if HC.HC1_ON:
            HC.start(self, st, foes)   # HC1: every tick, any own foot contact or a pinned enemy starts both hammers
        for role, s in (("hammer_left", -1), ("hammer_right", 1)):
            units = [u for u in self.with_role(st, role) if u["id"] not in used]
            if ELP.ELP1_ON:   # ELP1: before contact the elephant leader holds its elephants (no wait point, no hunt)
                units = ELP.take(self, st, units, used, groups, foes)
            if GTR.GATHER1P_ON:   # GATHER1P: riders of a late part not yet joined wait beside their own part
                units, pg = GTR.part_hammers(self, st, role, s, units, used)
                groups += pg
            if not units:
                continue
            if side_pref == "left" and s == 1:
                s = -1
            if side_pref == "right" and s == -1:
                s = 1
            half = self.line_halfwidth(line1, self.anchor, lat)
            wait = add(add(self.anchor, lat, s * (half + HAMMER_SIDE)), fwd, -HAMMER_BACK)
            contact = any(dist(pos(a), pos(e)) < CONTACT * 1.6 for a in line1 for e in foes)
            if B2B_ON:
                contact = BU.hammer_start(self, st, role, contact, line1, foes)   # B2b: target 40+ or 20 s
            if contact and self.phase in ("engage", "pursuit"):
                if not getattr(self, "hammer_go", {}).get(role):
                    self.log("Hammer %s starts (first line has contact)" % role)
                self.hammer_go = dict(getattr(self, "hammer_go", {}), **{role: True})
            go = getattr(self, "hammer_go", {}).get(role) and foes
            if not go:
                # Before contact: wait on the wing. Only enemy missiles in range are hunted.
                prey = [e for e in foes if is_missile(self.db.role_of(e)) and dist(pos(e), wait) < 220
                        and not any(is_spear(self.db.get(x["type"]), self.db.role_of(x)) and dist(pos(x), pos(e)) < 60
                                    for x in foes)]
                prey = MCP.prey(self, st, units, prey, foes) if MCP.MCP1_ON else prey   # MCP1: leash on the rider
                prey = PF.prey(self, st, units, prey) if PF.PIKE1_ON else prey   # PIKE1: never through a pike front
                if prey and self.phase in ("advance", "engage"):
                    keep = {u["id"] for u in units if BT.hunt_yields(self, u["id"], st.get("tick"))}   # CMD4f fix: CMD8a
                    for u in units:
                        if u["id"] in keep:   # CMD4f fix: a sortie or ride back holds its rider: it keeps its wait
                            continue
                        t, kr = MCP.pick(self, st, u, prey, foes) if MCP.MCP1_ON else (
                            min(prey, key=lambda e: dist(pos(e), pos(u))), None)   # MCP1: the matrix per rider
                        if t is None:   # MCP1: no prey this rider may take: it keeps its wait
                            keep.add(u["id"])
                            continue
                        groups.append({"name": "Hunt %s" % u["id"], "units": [u["id"]], "task": "attack",
                                       "target": t["id"], "run": True, "on_target_lost": "halt"})
                        if kr:   # MCP1 rule 2: fire attack (skirmish on, MD1 judges the duel)
                            groups[-1]["keep_range_m"] = kr
                        self.notes[u["id"]] = "hunts missiles %s" % t["id"]
                        used.add(u["id"])
                    units = [u for u in units if u["id"] in keep]   # CMD4f fix: the held riders keep the wait group
                    if not units:
                        continue
                g = self.line_group("Hammer %s waits" % ("left" if s < 0 else "right"), units, wait)
                g["engage_within_m"] = 60
                groups.append(g)
                used |= {u["id"] for u in units}
                continue
            gen_safe = not self.loose_cav_near_general(st, foes, FREE_CAV_GEN_M)
            for u in units:
                if FREE_FLANK_CAV and FREE_FLANK_ON and gen_safe and (
                        self.idle_for(u["id"]) >= IDLE_FLANK_S or u["id"] in self.free_job):
                    groups += self.free_flank_groups(st, foes, [u], used, "hammer")   # Z13z7: idle cavalry into a rear
                    if u["id"] in used:
                        continue
                cur = self.assign.get(u["id"])
                cur_t = st["by_id"].get(cur[0]) if cur else None
                busy = cur_t is not None and self.alive(cur_t) and dist(pos(cur_t), pos(u)) < 60
                p = None if busy else self.routing_prey(st, u, foes, 250)
                standing_near = any(dist(pos(e), pos(u)) < 150 for e in foes)
                if p and (self.phase == "pursuit" or not standing_near):
                    groups.append({"name": "Pursuit %s" % u["id"], "units": [u["id"]], "task": "attack",
                                   "target": p["id"], "run": True, "pursue": True, "on_target_lost": "halt"})
                    self.notes[u["id"]] = "pursues fleeing units %s" % p["id"]
                    used.add(u["id"])
                    continue
                g = self.flank_order(st, u, foes, C9B.side(self, st, u, s) if C9B.CMD9B_ON else s, fwd, lat)   # CMD9b
                groups.append(g)
                used.add(u["id"])
        return groups

    def flank_order(self, st, u, foes, s, fwd, lat, forced=None):
        """Individual order for a hammer unit. Without stored waypoints, recomputed every second from the situation:
        1. not yet outside the end of the enemy line: sideways outwards (and a little forward),
        2. outside, but not yet behind the target: past the line on the outside, forward,
        3. behind the line: to the point behind the target (by its real facing),
        Attack only inside the rear cone or (when the target is engaged) the flank cone."""
        uid = u["id"]
        now = st["tick"]
        line1 = self.with_role(st, "line1")
        lc = centroid(pos(a) for a in line1) if line1 else self.anchor
        main = [e for e in foes if dist(pos(e), lc) < 260] or foes
        main = FE.keep(self, main) if FE1_ON else main   # FE1: far, idle or departing enemies are no target
        ec, eax, body = self.enemy_line(main)
        body = HS.line_body(self, st, body) if HS.HS1_ON else body   # HS1: far or rallied foot is no line end
        own = [a for a in self.own(st) if a["id"] != uid]
        _r_hammer_chaser = self._hammer_chaser(foes, uid, now, u, forced, own, st, line1, fwd)
        if _r_hammer_chaser is not None:
            return _r_hammer_chaser

        def bound(e):
            return any(dist(pos(e), pos(a)) < CONTACT * 1.4 for a in own) or (
                HC.HC1_ON and HC.pinned(self, st, e))   # HC1: a pinned enemy (st["pk1_pinned"]) is bound

        def soft(e):
            """Easy prey without protection: missiles (especially without ammunition) or heavily weakened units,
            no unengaged spears or enemy cavalry next to them."""
            r = self.db.role_of(e)
            weak = e["men"] < WEAK_F * self.init_men.get(e["id"], e["men"])
            if not (is_missile(r) and not is_cav(r) or weak):
                return False
            guards = [x for x in foes if x["id"] != e["id"] and not bound(x) and dist(pos(x), pos(e)) < 60
                      and (is_spear(self.db.get(x["type"]), self.db.role_of(x)) or self.is_free_cav(x, own, True))]
            if PF.PIKE1_ON and not PF.prey_ok(self, st, u, e):
                return False   # PIKE1: prey only the way through a pike front reaches is no easy prey
            return HC.unguarded(self, st, u, e, guards, own)   # HC1: far side guards weigh 0.3 (off: no guard at all)

        def pick():
            pool = [e for e in foes if (bound(e) or soft(e)) and not self.blocked(uid, e["id"], now)]
            pool = pool or ([] if FL.FL1B_ON else [e for e in body if not self.blocked(uid, e["id"], now)])   # FL1b
            pool = BU.flank_pool(self, u, pool, now) if B2B_ON else pool   # B2b: cavalry skips 90+
            pool = C9B.pool(self, st, u, pool) if C9B.CMD9B_ON else pool   # CMD9b: no pikes, elephants, free riders
            pool = PF.hammer_pool(self, st, u, pool) if PF.PIKE1_ON else pool   # PIKE1: reachable, other units first
            if not pool:
                return None

            def val(e):
                v = s * self.lat_of(e, self.anchor, lat) + 0.3 * matchup(self.db, u, self.eff_role(u), e, self.db.role_of(e))
                if STARTPLAN_ON:
                    v += SP.focus_bonus(self, u, e, foes)   # Package S: focus ids, hunt for his general
                v += BU.hammer_bonus(self, e) if B2B_ON else 0.0   # B2b: +30 for an enemy at break 70+
                v += PK.hammer_bonus(self, e)   # PK1: a pike that waits for a flanker
                v += C9B.bonus(self, st, u, e) if C9B.CMD9B_ON else 0.0   # CMD9b: commit sector, light, threats
                if soft(e):
                    v += 40.0 + (40.0 if (e.get("ammo") is not None and e["ammo"] <= 0) else 0.0)
                return v - 0.15 * dist(pos(u), pos(e))
            return max(pool, key=val)
        cur = self.assign.get(uid)
        target = st["by_id"].get(cur[0]) if cur else None
        if target is not None and self.blocked(uid, target["id"], now) and not forced:
            target = None
        if target is not None and not forced and PF.PIKE1_ON and PF.drop_kept(self, st, u, target, foes):
            target = None   # PIKE1: re-check every tick: no way to it, or pikes while other units are in reach
        if forced and forced in st["by_id"]:
            target = st["by_id"][forced]
            if not cur or cur[0] != forced:
                self.assign[uid] = (forced, now)
            chasers = []
        elif not target or not self.alive(target) or target["id"] not in {e["id"] for e in foes}:
            target = pick()
            if target is None:
                # all targets guarded: wait with the own spears instead of oscillating
                foot = __import__("twai_spearring").wait_mates(self, uid, own)   # SR1 fix 16.12.: no wait at another rider
                spears = [a for a in own if is_spear(self.db.get(a["type"]), self.db.role_of(a))] or line1 or foot or own
                h = min(spears, key=lambda a: dist(pos(a), pos(u))) if spears else None
                back = add(pos(h), self.axes()[0], -40) if h else pos(u)
                back = __import__("twai_spearring").off_ring(self, st, u, back)   # SR1 fix 16.12.: never a wait beside free spears
                self.notes[uid] = "Hammer: all targets guarded, waits at %s" % (h["id"] if h else "?")
                return {"name": "Hammer %s" % uid, "units": [uid], "task": "move", "to": list(back),
                        "shape": "free", "positions": [{"unit": uid, "x": back[0], "z": back[1]}], "run": True,
                        "engage_within_m": 40}
            self.assign[uid] = (target["id"], now)
        elif not bound(target) and now - cur[1] > 25 and dist(pos(u), pos(target)) > 60:
            alt = pick()
            if alt is not None and alt["id"] != target["id"] and (bound(alt) or soft(alt)):
                target = alt
                self.assign[uid] = (target["id"], now)
        tp = pos(target)
        tf = facing_vec(target.get("bearing")) or norm(self.anchor[0] - tp[0], self.anchor[1] - tp[1])
        rel = (u["x"] - tp[0], u["z"] - tp[1])
        ang = angle_between(tf, rel) if math.hypot(*rel) > 1 else 180.0
        d = dist(pos(u), tp)
        is_bound = bound(target)
        waited = now - self.assign[uid][1]
        # Game test 2: the hammer should go into the rear when it is free there, not already into the side.
        rear_pt = add(tp, tf, -FLANK_REAR)
        rear_free = not any(e["id"] != target["id"] and dist(pos(e), rear_pt) < REAR_FREE_M for e in foes)
        flank_ok = is_bound and ang >= FLANK_CONE and (not rear_free or waited > FLANK_FALLBACK_S)
        flank_ok = flank_ok and not (SPG.SP1_ON and SPG.no_charge(self, target, ang))   # D1 19.11.: pikes only > 90 deg
        easy = soft(target) and not is_spear(self.db.get(target["type"]), self.db.role_of(target))
        hc_keep = HC.HC1_ON and HC.keep(self, st, u, target, ang, d, now)   # HC1: committed, cone hysteresis
        if FL.FL1B_ON and not is_bound and not hc_keep:   # FL1b: no arc round a free target: easy prey straight, else wait
            return FL.hammer_free(self, st, u, target, easy, own, line1, forced)
        drop = HC.front_drop(self, st, u, target, now) if HC.HC1B_ON else None   # HC1b: raw angle, no spear front charge
        if drop is not None:
            return self._hammer_route(u, lat, fwd, s, body, tp, line1, uid, target, tf, foes, drop)
        if (ang >= REAR_CONE or flank_ok or (is_bound and waited > ANY_SIDE_S and SPG.any_side(self, target, ang)) or easy
                or hc_keep) and d < 160:
            if HC.HC1_ON:
                HC.attacked(self, uid, target["id"], ang, d, now)
            self.notes[uid] = "Hammer: attack %s %s (%.0f deg)" % (
                target["id"], "from behind" if ang >= REAR_CONE else ("on easy prey" if easy and not flank_ok
                                                                       else "from the side"), ang)
            return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target["id"],
                    "run": True, "on_target_lost": "nearest"}
        return self._hammer_route(u, lat, fwd, s, body, tp, line1, uid, target, tf, foes, ang)

    def _hammer_chaser(self, foes, uid, now, u, forced, own, st, line1, fwd):
        """SPLIT1: flank_order part 1, an unengaged enemy close to the hammer: fight it or pull it onto own spears; None = no chaser order."""
        # Chaser: unengaged enemy close to the cavalry. Good -> attack, otherwise back to the own line.
        # Hysteresis against back and forth (game test 2: orders given and taken back at once):
        # a reaction lasts CHASER_COMMIT_S, and it ends only when the chaser is farther than CHASER_OUT away.
        foe_by = {e["id"]: e for e in foes}
        prev = self.chase.get(uid)
        if prev and (prev[1] not in foe_by or (now > prev[2] and dist(pos(foe_by[prev[1]]), pos(u)) > CHASER_OUT)):
            self.chase.pop(uid, None)
            prev = None
        lt = self.__dict__.setdefault("lure_t", {})
        cool = self.__dict__.setdefault("lure_cool", {})
        if prev and prev[0] == "lure" and HAMMER_LURE_MAX_S:
            t0 = lt.setdefault(uid, (prev[1], now))
            if t0[0] != prev[1]:
                t0 = lt[uid] = (prev[1], now)
            if now - t0[1] >= HAMMER_LURE_MAX_S:
                # Z13z11: the lure did not shake the chaser off: back to the attack cycle, this chaser ignored for a while
                cool[(uid, prev[1])] = now + HAMMER_LURE_COOL_S
                self.chase.pop(uid, None)
                lt.pop(uid, None)
                self.log("Hammer %s: pulled chaser %s for %d s without shaking it off: back to the attack cycle, %s is no "
                         "chaser for %d s (owner rule: into the flank and the rear again and again)" % (
                             uid, prev[1], HAMMER_LURE_MAX_S, prev[1], HAMMER_LURE_COOL_S))
                prev = None
        elif not prev:
            lt.pop(uid, None)
        if forced:
            chasers = []
        elif prev:
            chasers = [foe_by[prev[1]]]
        else:
            cur_t0 = (self.assign.get(uid) or (None,))[0]
            chasers = [e for e in foes if dist(pos(e), pos(u)) < CHASER_IN
                       and not any(dist(pos(e), pos(a)) < CONTACT * 1.4 for a in own)
                       and self.chaser_threat(e, u, cur_t0) and now >= cool.get((uid, e["id"]), -1)]
            chasers = HC.chasers(self, st, u, chasers, now) if HC.HC1_ON else chasers   # HC1: committed charge
        if chasers:
            ch = min(chasers, key=lambda e: dist(pos(e), pos(u)))
            if prev:
                fight = prev[0] == "fight"
            else:
                fight = matchup(self.db, u, self.eff_role(u), ch, self.db.role_of(ch)) > 0 and not is_spear(
                    self.db.get(ch["type"]), self.db.role_of(ch))
                self.chase[uid] = ("fight" if fight else "lure", ch["id"], now + CHASER_COMMIT_S)
                # Guard: if a chaser keeps coming at the same target, the target is blocked for the hammer
                # (game test 3: six switches in 70 s between "Attack E1.2" and "pulls chaser E1.1")
                cur_t = (self.assign.get(uid) or (None,))[0]
                if cur_t and not fight and ch["id"] != cur_t:   # Z13z6: never "E1.3 is guarded by E1.3" (G13w5 field)
                    hits = [t for t in self.guard_hits.get((uid, cur_t), []) if now - t < GUARD_WINDOW_S] + [now]
                    self.guard_hits[(uid, cur_t)] = hits
                    if len(hits) >= GUARD_HITS:
                        self.block[(uid, cur_t)] = now + GUARD_BLOCK_S
                        self.assign.pop(uid, None)
                        self.guard_hits.pop((uid, cur_t), None)
                        self.log("Hammer %s: target %s is guarded by %s, blocked for %d s" % (uid, cur_t, ch["id"], GUARD_BLOCK_S))
            if fight:
                self.notes[uid] = "Hammer: confronts chaser %s" % ch["id"]
                return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": ch["id"],
                        "run": True, "on_target_lost": "nearest"}
            spears_all = [a for a in own if is_spear(self.db.get(a["type"]), self.db.role_of(a))]
            spears = ([a for a in spears_all if not self.contacts(a, foes)] or spears_all) or line1 or own
            if spears:
                h = min(spears, key=lambda a: dist(pos(a), pos(u)))
                back = add(pos(h), fwd, -40)
                self.notes[uid] = "Hammer: pulls chaser %s to %s" % (ch["id"], h["id"])
                return {"name": "Hammer %s" % uid, "units": [uid], "task": "move", "to": list(back),
                        "shape": "free", "positions": [{"unit": uid, "x": back[0], "z": back[1]}], "run": True}

    def _hammer_route(self, u, lat, fwd, s, body, tp, line1, uid, target, tf, foes, ang):
        """SPLIT1: flank_order part 2, the way round the end of his line to the target's flank or rear (stage with fall-back lock, clear path)."""
        lu = self.lat_of(u, self.anchor, lat)
        du = dot((u["x"] - self.anchor[0], u["z"] - self.anchor[1]), fwd)
        end_lat = max(s * self.lat_of(e, self.anchor, lat) for e in body) * s
        dt = dot((tp[0] - self.anchor[0], tp[1] - self.anchor[1]), fwd)
        out_lat = end_lat + s * FLANK_OUT
        cap = self.line_halfwidth(line1, self.anchor, lat) + FLANK_OUT + 200
        out_lat = max(-cap, min(cap, out_lat))
        # Stage with fall-back lock: back to an earlier stage only on a clear deviation (against flicker)
        prev = getattr(self, "flank_stage", {}).get(uid, (None, 0))
        same_t = prev[0] == target["id"]
        k = prev[1] if same_t else 0
        cand = 0 if s * lu < s * end_lat + 50 else (1 if du < dt + 25 else 2)
        if cand > k:
            k = cand
        elif cand < k:
            if k == 2 and du < dt - 30:
                k = 1
            if k >= 1 and s * lu < s * end_lat - 10:
                k = 0
        self.flank_stage = dict(getattr(self, "flank_stage", {}), **{uid: (target["id"], k)})
        if k == 0:
            stage = "outwards"
            wp = add(add(self.anchor, lat, out_lat), fwd, min(du + 60, dt))
        elif k == 1:
            stage = "past outside"
            wp = add(add(self.anchor, lat, out_lat), fwd, dt + FLANK_REAR)
        else:
            stage = "into the rear"
            wp = add(tp, tf, -FLANK_REAR)
        w0 = wp
        wp = self.clear_path(pos(u), wp, foes, lat, s, target["id"] if stage == "into the rear" else None)
        wp = PF.arc_keep(self, u, target, w0, wp) if PF.PIKE1_ON else wp   # PIKE1 fix 02.12.: the widest push kept
        wp = PF.hammer_wp(self, u, wp, target) if PF.PIKE1_ON else wp   # PIKE1: round the wall end, never through
        self.notes[uid] = "Hammer: %s around %s (%.0f deg)" % (stage, target["id"], ang)
        return {"name": "Hammer %s" % uid, "units": [uid], "task": "move", "to": [wp[0], wp[1]],
                "shape": "free", "positions": [{"unit": uid, "x": wp[0], "z": wp[1]}],
                "face": [tp[0], tp[1]], "run": True}

    def chaser_threat(self, e, u, cur_t=None):
        """Z13z6 (owner 09.11.: the cavalry rode round its target, charged and turned away a few metres before the
        impact; log "Hammer A1.5: target E1.3 is guarded by E1.3"): an unengaged enemy near the cavalry is a chaser only if
        it can hurt it there: enemy cavalry always, foot only when it faces the cavalry (within CHASER_FRONT_DEG of its
        front) or runs at it. A foot unit that shows its side or rear is prey, not a threat; the own target is never a
        chaser while the cavalry is in its flank cone."""
        if F5_ON:
            return CC.chaser_threat(self, e, u, cur_t)   # F5 (27 % finding): foot only when faster than the rider
        if not HAMMER_CHASER_FRONT:
            return True
        if is_cav(self.db.role_of(e)):
            return True
        tf = facing_vec(e.get("bearing"))
        if tf is None:
            return True
        rel = (u["x"] - e["x"], u["z"] - e["z"])
        if math.hypot(*rel) < 1:
            return True
        ang = angle_between(tf, rel)
        if cur_t and e["id"] == cur_t and ang >= FLANK_CONE:
            return False
        if ang < CHASER_FRONT_DEG:
            return True
        mv = self.motion(e["id"], 4)
        if mv is not None and mv[0] >= 1.5:
            b = math.degrees(math.atan2(u["x"] - e["x"], u["z"] - e["z"])) % 360.0
            return abs((mv[1] - b + 180.0) % 360.0 - 180.0) <= 35.0
        return False

    def clear_path(self, a, b, foes, lat, s, skip=None):
        """Pushes waypoint b outwards until the path a-b is FLANK_CLEAR from all enemies (except skip)."""
        for _ in range(4):
            near = [e for e in foes if e["id"] != skip and seg_point_dist(pos(e), a, b) < FLANK_CLEAR]
            if not near:
                break
            b = add(b, lat, s * 45.0)
        return b

    def missile_groups(self, st, foes, line1, center, fwd, lat, used):
        groups = []
        mis = [u for u in self.with_role(st, "missile") if u["id"] not in used]
        if not mis:
            return groups
        SLE.prime(self, st)   # SLE1: own positions for the free elephant test
        half = self.line_halfwidth(line1, center, lat)
        for k, u in enumerate(mis):
            d = self.db.get(u["type"])
            ammo = u.get("ammo")
            rng = (d.get("missile") or {}).get("range") or u.get("range") or 120
            if ammo is not None and ammo <= 0 and FREE_FLANK_ON and not is_cav(self.db.role_of(u)) \
                    and FXC.dry_free(self, u, st["tick"]):   # FX1: a hold after a flank job ended
                # Z13z6 (owner 09.11.): light foot without ammunition falls into the side of an enemy in melee
                groups += self.free_flank_groups(st, foes, [u], used, "missile")
                if u["id"] in used:
                    continue
            if ammo is not None and ammo <= 0 and u["id"] not in used and not is_cav(self.db.role_of(u)):
                groups += FXC.dry_hammer(self, st, foes, u, used)   # FX1 fix 14.12.: a back or side attack before the spot
                if u["id"] in used:
                    continue
            if ammo is not None and ammo <= 0:
                spot = add(center, fwd, -RESERVE_BACK + 20)
                spot = CM7B.empty_spot(self, st, u, spot) if CM7B.CMD7B_ON else spot   # CMD7b: reserve focus
                groups.append({"name": "no ammunition %s" % u["id"], "units": [u["id"]], "task": "move",
                               "to": list(spot), "shape": "line", "face": list(add(spot, fwd, 100))})
                self.notes[u["id"]] = "no ammunition, behind the line"
                used.add(u["id"])
                continue
            side = -1 if k % 2 == 0 else 1
            if (self.phase in ("engage", "pursuit") and FREE_FLANK_SHOOT and FREE_FLANK_ON
                    and not (ammo is not None and ammo <= 0)
                    and not MT.skip_flank(self, st, u, foes, rng)   # MTP1: a free missile rider in range first
                    and (self.idle_for(u["id"]) >= IDLE_FLANK_S or u["id"] in self.free_job
                         or MSH.no_wait(self, st, u, foes))):   # MSH1: no idle wait at a shield facing it
                groups += self.free_flank_groups(st, foes, [u], used, "shooter")   # Z13z7: idle missiles shoot a flank
                if u["id"] in used:
                    continue
            if self.phase in ("engage", "pursuit"):
                # to the flank of the own line, target: enemies in melee, from the side
                spot = add(add(center, lat, side * (half + 25)), fwd, 10 if MISSILE_FLANK_FREE else -10)
                engaged_foes = [e for e in foes if any(dist(pos(e), pos(a)) < CONTACT * 1.4 for a in line1)]
                pool = engaged_foes or (FE.keep(self, foes) if FE1_ON else foes)   # FE1
                pool = SLE.pool(self, st, u, pool, foes, rng)   # SLE1: free elephants in sling range join
                t = min(pool, key=lambda e: dist(pos(e), spot) - (SP.missile_focus_m(self, u, e, foes) if STARTPLAN_ON else 0.0)) if pool else None
                t = MT.rider_first(self, st, u, t, spot, foes, rng, center)   # MTP1: a missile rider in range, not over relieve
                if CM7.CMD7A_ON:   # CMD7a: goal tiers and the focus line end (engage only)
                    t, spot = CM7.pick(self, st, u, t, spot, foes, rng, center)
                if MS.MS3_ON:   # MS3: a chosen flank-shot target is kept 10 s (alive, not routing, in range)
                    t = MS.keep(self, st, u, t, foes, rng, spot, MISSILE_FLANK_FREE)
                t = SLE.prefer(self, st, u, t, foes, rng)   # SLE1: a free elephant over MS3's keep, not over relieve
                t = PF.missile_target(self, st, u, t, rng) if PF.PIKE1_ON else t   # PIKE1: other units in reach first
                if CM7.CMD7A_ON:   # CMD7a: no shot through own men (engage only)
                    t = CM7.guard(self, st, u, t, spot)
                if t and (dist(pos(t), spot) < rng + 60 or (MISSILE_FLANK_FREE and dist(pos(t), pos(u)) < rng + 120)):
                    groups.append({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "attack",
                                   "target": t["id"], "keep_range_m": 70, "on_target_lost": "nearest"})
                    self.notes[u["id"]] = "shoots from the flank at %s" % t["id"]
                elif MISSILE_FLANK_FREE:
                    groups.append({"name": "Missiles flank %s" % u["id"], "units": [u["id"]], "task": "move",
                                   "to": list(spot), "shape": "free", "positions": [{"unit": u["id"], "x": spot[0], "z": spot[1]}],
                                   "face": list(add(spot, fwd, 100))})
                    self.notes[u["id"]] = "goes to the flank"
                else:
                    groups.append({"name": "Missiles flank %s" % u["id"], "units": [u["id"]], "task": "move",
                                   "to": list(spot), "shape": "line", "face": list(add(spot, fwd, 100))})
                    self.notes[u["id"]] = "goes to the flank"
            else:
                spot = add(add(center, fwd, MISSILE_FRONT), lat, side * 0.5 * half * (k // 2 + 1) / max(1, len(mis)))
                t = None
                if foes:
                    def pref(e):
                        de = self.db.get(e["type"])
                        r = self.db.role_of(e)
                        light = UnitDB.armour_ref(de) < 30   # Z18d: reference scale
                        mtype = (d.get("missile") or {}).get("type")
                        bonus = 0
                        if r == "missile_cav":
                            bonus -= 80
                        old = not (MTY.MTY1_ON and STARTPLAN_ON)   # MTY1: type preference in missile_focus_m
                        if old and mtype == "sling" and light:
                            bonus -= 40
                        if old and mtype == "javelin" and not light:
                            bonus -= 40
                        bonus -= PK.missile_bonus(self, e)   # PK1: a held pike without a flanker
                        bonus += PF.missile_pen(self, st, u, e, rng) if PF.PIKE1_ON else 0.0   # PIKE1: others first
                        return dist(pos(e), pos(u)) + bonus - (SP.missile_focus_m(self, u, e, foes) if STARTPLAN_ON else 0.0)
                    t = min(FE.keep(self, foes) if FE1_ON else foes, key=pref)   # FE1
                if t and dist(pos(t), pos(u)) < rng + 80:
                    groups.append({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "attack",
                                   "target": t["id"], "keep_range_m": 70, "on_target_lost": "nearest"})
                    self.notes[u["id"]] = "shoots at %s" % t["id"]
                elif MISSILE_FLANK_FREE:
                    # Z13z7 (session 20261108_194703: "Missiles front A1.17: slots lay on those of Missiles front A1.16,
                    # shifted back by 120 m"): one free point per unit, 50 m apart, never shifted by the executor
                    spot = add(add(center, fwd, MISSILE_FRONT), lat, side * (25.0 + 50.0 * (k // 2)))
                    groups.append({"name": "Missiles front %s" % u["id"], "units": [u["id"]], "task": "move",
                                   "to": list(spot), "shape": "free", "positions": [{"unit": u["id"], "x": spot[0], "z": spot[1]}],
                                   "face": list(add(spot, fwd, 100)), "keep_range_m": 70})
                    self.notes[u["id"]] = "in front of the line"
                else:
                    groups.append({"name": "Missiles front %s" % u["id"], "units": [u["id"]], "task": "move",
                                   "to": list(spot), "shape": "line", "face": list(add(spot, fwd, 100)),
                                   "keep_range_m": 70})
                    self.notes[u["id"]] = "in front of the line"
            if CM7B.CMD7B_ON:   # CMD7b: skirmish line, pull back, duel (advance and hold only)
                CM7B.screen(self, st, u, groups, foes, rng, center, fwd, lat)
            if CM7C.CMD7C_ON:   # CMD7c: stand-off goal, shoot from a covered spot (advance and hold only)
                CM7C.shoot(self, st, u, groups, foes, rng, fwd, lat)
            used.add(u["id"])
        return groups

    def ambush_groups(self, st, foes, used):
        groups = []
        units = [u for u in self.with_role(st, "ambush") if u["id"] not in used]
        if not units:
            return groups
        pt = (self.plan or {}).get("ambush_point")
        trig = float((self.plan or {}).get("ambush_trigger_m") or 120)
        sprung = getattr(self, "_ambush_sprung", False)
        if not sprung and foes and pt and any(dist(pos(e), tuple(pt)) < trig for e in foes):
            sprung = True
        if not sprung and self.phase in ("engage", "pursuit") and any(
                dist(pos(a), pos(e)) < CONTACT for a in self.with_role(st, "line1") for e in foes):
            sprung = self.tick - self.phase_since > 15
        if sprung and not getattr(self, "_ambush_sprung", False):
            self.log("Ambush sprung")
        self._ambush_sprung = sprung
        for u in units:
            if sprung and foes:
                t = max(foes, key=lambda e: (any(dist(pos(e), pos(a)) < CONTACT for a in self.own(st)), -dist(pos(e), pos(u))))
                groups.append({"name": "Ambush %s" % u["id"], "units": [u["id"]], "task": "attack",
                               "target": t["id"], "run": True, "on_target_lost": "nearest"})
                self.notes[u["id"]] = "Ambush: attack on %s" % t["id"]
            elif pt:
                groups.append({"name": "Ambush %s" % u["id"], "units": [u["id"]], "task": "move",
                               "to": list(pt), "shape": "free", "positions": [{"unit": u["id"], "x": pt[0], "z": pt[1]}]})
                self.notes[u["id"]] = "hides"
            else:
                groups.append({"name": "Ambush %s" % u["id"], "units": [u["id"]], "task": "halt"})
            used.add(u["id"])
        return groups

    def routing_prey(self, st, u, foes, radius):
        """Fleeing enemy in range that u can pursue without danger (no combat-capable enemy cavalry within 250 m
        of the prey, prey not farther than 350 m in front of the own line)."""
        if not P2.chase_ok(self, st):   # PU2 fix 14.12. (owner): no rider chases routers before the player is hopeless
            return None
        fwd, _ = self.axes()
        prey = [e for e in st["units"] if e["side"] == "E" and e["kind"] != "ship" and e["routing"] and e["men"] > 0
                and e.get("visible") is not False and dist(pos(e), pos(u)) < radius
                and dot((e["x"] - self.anchor[0], e["z"] - self.anchor[1]), fwd) < 350]
        prey = [e for e in prey if not any(is_cav(self.db.role_of(c)) and self.db.role_of(c) != "missile_cav"
                                            and dist(pos(c), pos(e)) < 250 for c in foes)]
        prey = GNG.free_prey(self, u, prey) if F3_ON else prey   # F3: a router another unit pursues is no prey
        return min(prey, key=lambda e: dist(pos(e), pos(u))) if prey else None

    def general_groups(self, st, foes, line1, center, fwd, lat, used):
        """General: behind the line, evades, rescues, pursues fleeing units, strikes briefly at easy prey
        (new after game test 3) and has an endgame mode when only he is left (by fighting spirit)."""
        groups = []
        gens = [u for u in self.with_role(st, "general") if u["id"] not in used]
        own = self.own(st)
        now = st["tick"]
        for g in gens:
            self.update_endgame(st, g, foes)
            wd = self.general_withdraw(st, g, foes, own)
            if wd:
                groups.append(wd)
                used.add(g["id"])
                continue
            if self.endgame and not GX.decides(self, st, g, foes, "endgame %s" % self.endgame):   # GE2: fights
                grp = self.endgame_group(st, g, foes)
                if grp:
                    groups.append(grp)
                    used.add(g["id"])
                    continue
            hold = CMDC.hold_general(self, st, g, foes) if CMDC.CMD4B_ON else None   # CMD4b: a holding cav group keeps him
            if hold:
                groups.append(hold)
                used.add(g["id"])
                continue
            if SU1_ON or GNP.GN1_ON:   # SU1: the general covers or strikes a flanker; then GN1 (2 against 1, duel, hunt)
                grp = GE.general_group(self, st, g, foes, SU1_ON)   # GE1: GN1 first while it has a 2v1 or duel job
                if grp:
                    groups.append(grp)
                    used.add(g["id"])
                    continue
            # Pursuit: only when no enemy is dangerously close to the general and no rescue is running
            if (self.phase in ("engage", "pursuit") and not self.general_rescue and not GNP.GN1_ON   # GN1 (d) hunts
                    and not any(dist(pos(e), pos(g)) < 120 for e in foes)):
                p = self.routing_prey(st, g, foes, 300)
                if p:
                    groups.append({"name": "General pursues", "units": [g["id"]], "task": "attack", "target": p["id"],
                                   "run": True, "pursue": True, "on_target_lost": "halt", "cycle": False})
                    self.notes[g["id"]] = "General: pursues fleeing units %s" % p["id"]
                    used.add(g["id"])
                    continue
            # Z15b (G15: the general stood 120 m behind the line, alone, and was killed by a cavalry ride):
            # behind the middle of the real first line once it has left the anchor, not behind the anchor.
            esc = self.general_escape(st, g, foes)     # Z13z10: in melee: 30 m away towards his own troops
            if esc:
                groups.append(esc)
                used.add(g["id"])
                continue
            ln = [u for u in line1 if self.alive(u)]
            spot = add(centroid(pos(u) for u in ln) if ln else center, fwd, -GENERAL_BACK)
            ge4_slot = GP.owns_slot(self, st)   # GE4 (owner 21.11., B-T04-1 fix 12.12.): behind the centre, no front or escort slot
            if FRONT_FOLLOW and self.front_ref is not None and not ge4_slot:
                # Z13z10 (owner G13w8: "nearer, but without being drawn into melee"): behind the real front, if no
                # enemy (not routing, not in melee with the front) stands within GENERAL_FRONT_SAFE_M of that spot
                fs = add(self.front_ref, fwd, -GENERAL_ENGAGE_BACK)
                if all(dist(pos(e), fs) >= GENERAL_FRONT_SAFE_M for e in foes if not TRIP.rt(e, "T01-526", "twai_tactics.Tactician.general_groups")
                       and dist(pos(e), self.front_ref) > 2 * CONTACT):
                    spot = fs
            if STARTPLAN_ON and not ge4_slot:
                spot = SP.general_spot(self, st, g, foes, spot)   # Package S: behind the escort
            if GH.GE4_MULTI_ON:   # GE4 fix 14.12.: every general behind his own line or gap group, one point each
                spot = GH.point(self, st, g) or spot
            spot = self.esc_keep(spot, foes, now)    # Z13z11: not back next to the enemy he just ran from
            # Z15b (owner 14:20): closer to the line (70 m); if an enemy comes near that spot he gives way a few metres
            close = min((dist(pos(e), spot) for e in foes), default=1e9)
            if close < GENERAL_GIVE_M:
                spot = add(spot, fwd, -min(GENERAL_GIVE_BACK_M, GENERAL_GIVE_M - close))
            danger = [e for e in foes if dist(pos(e), pos(g)) < GENERAL_DANGER]
            shield = [a for a in own if a["id"] != g["id"]]
            uncovered = [e for e in danger if not any(dist(pos(a), pos(e)) < dist(pos(g), pos(e)) for a in shield)
                         and not self.contacts(e, shield)]
            free_cav_near = [e for e in foes if self.is_free_cav(e, own, True) and dist(pos(e), pos(g)) < STRIKE_SAFE_CAV_M]
            near200 = any(dist(pos(e), pos(g)) < 200 for e in foes)
            # Rescue: own unit in melee is clearly losing (loss rate) or is heavily weakened.
            # Earlier: under 35 % of men and no enemy cavalry within 250 m. That never happened (game test 3: A1.3 broke at 66 %).
            if self.general_rescue and now - self.general_rescue[1] > 20:
                self.general_rescue = None
                self.gen_cool = now + 25          # afterwards first back behind the line
            fit = g["men"] >= 0.7 * self.init_men.get(g["id"], g["men"])
            if self.gen_strike:
                # running strike: foot troops nearby are no danger to cavalry, only free enemy cavalry
                uncovered = [e for e in uncovered if self.is_free_cav(e, own, True)]
            uncovered = FXC.gen_evade(self, st, g, foes, shield, uncovered, now)   # FX1: evade hysteresis
            if (GENERAL_RESCUE_ON and not self.general_rescue and self.phase == "engage" and not uncovered
                    and not free_cav_near and fit and now >= self.gen_cool):
                for u in shield:
                    c = self.contacts(u, foes)
                    if not c:
                        continue
                    e = min(c, key=lambda f: dist(pos(f), pos(g)))
                    lo = self.losses(u["id"], now)
                    le = sum(self.losses(x["id"], now) for x in c)
                    losing = lo >= 4 and lo > RESCUE_RATIO * max(le, 2)
                    weak = u["men"] < RESCUE_MEN * self.init_men.get(u["id"], u["men"])
                    if ((losing and (weak or len(c) >= 2)) and dist(pos(g), pos(e)) < 150
                            and self.target_safe(e, own, foes)):
                        self.general_rescue = (e["id"], now)
                        self.log("General helps %s against %s for 20 s" % (u["id"], e["id"]))
                        break
            if self.general_rescue and self.general_rescue[0] in {e["id"] for e in foes}:
                groups.append({"name": "General action", "units": [g["id"]], "task": "attack",
                               "target": self.general_rescue[0], "run": True, "on_target_lost": "halt",
                               "attack_from": "rear"})
                self.notes[g["id"]] = "General: rescue, attack into the rear of %s" % self.general_rescue[0]
            elif uncovered:
                away = norm(*[sum(g[c] - e[c] for e in uncovered) for c in ("x", "z")])
                back = add(add(pos(g), away, 80), fwd, -40)
                cover = self.general_cover(g, uncovered, own, foes)
                if cover is not None:
                    # Z15b: never alone. Run behind own foot (spears first) so that it stands between him and the threat
                    tc = centroid(pos(e) for e in uncovered)
                    behind = norm(cover["x"] - tc[0], cover["z"] - tc[1])
                    back = add(pos(cover), behind, GENERAL_COVER_BACK_M)
                back = self.clamp_to_map(back)
                groups.append({"name": "General evades", "units": [g["id"]], "task": "move", "to": list(back),
                               "shape": "free", "positions": [{"unit": g["id"], "x": back[0], "z": back[1]}],
                               "run": True})
                self.notes[g["id"]] = "General evades %s" % ", ".join(e["id"] for e in uncovered)
                self.gen_strike = None
            else:
                strike = self.general_strike_target(st, g, foes, own) if self.phase in ("engage", "pursuit") else None
                if strike:
                    groups.append({"name": "General strike", "units": [g["id"]], "task": "attack",
                                   "target": strike["id"], "run": True, "on_target_lost": "halt",
                                   **({"pursue": True, "cycle": False} if GENERAL_ONLY_ROUTING and strike.get("routing")
                                      else {}),
                                   # committed strike: the executor's cavalry cycle must not pull him out after 8 s,
                                   # the tactician ends the strike STRIKE_HOLD_S after the impact
                                   **({"cycle": False} if GENERAL_STRIKE_COMMIT and self.skirm_prey(strike)
                                      and not strike.get("routing") else {})})
                    self.notes[g["id"]] = "General: strike on %s" % strike["id"]
                    if H5_ON:
                        GS.group(self, groups[-1])     # H5: a rear strike comes from the rear
                    GR3.group(self, groups[-1])        # GEN3: from a free flank or the rear, never a pike front
                else:
                    up = self.gabil.step_spot(g, spot, st, self, foes)     # Z23: steps up to a wavering unit (rally)
                    if up:
                        spot = up
                    elif GENERAL_SHADOW:
                        sh = self.general_shadow(g, own, foes)
                        if (sh is not None and FRONT_FOLLOW and self.front_ref is not None
                                and dist(sh[0], self.front_ref) > GENERAL_FRONT_MAX_M):
                            sh = None      # Z13z10: a shadow spot far behind the fight (behind the second line) is no help
                        if sh is not None:
                            spot, why = sh
                            spot = self.esc_keep(spot, foes, now)
                            groups.append({"name": "General", "units": [g["id"]], "task": "move", "to": list(spot),
                                           "shape": "free", "positions": [{"unit": g["id"], "x": spot[0], "z": spot[1]}],
                                           "run": near200})
                            self.notes[g["id"]] = why
                            used.add(g["id"])
                            continue
                    groups.append({"name": "General", "units": [g["id"]], "task": "move", "to": list(spot),
                                   "shape": "free", "positions": [{"unit": g["id"], "x": spot[0], "z": spot[1]}],
                                   "run": near200})
                    self.notes[g["id"]] = "General steps up to rally a unit" if up else "General behind the line"
            used.add(g["id"])
        return groups

    def loose_cav_near_general(self, st, foes, r):
        """Z13z7: a free (not engaged) enemy cavalry unit within r of the own general."""
        own = self.own(st)
        gens = [u for u in own if self.is_general(u)]
        return bool(gens) and any(self.is_free_cav(e, own, True) and dist(pos(e), pos(gens[0])) < r for e in foes)

    def general_guard_groups(self, st, foes, used):
        """Z13z7 (owner G13w6: "a box of the still free defenders around him when he is surrounded"): an enemy within
        GENERAL_BOX_THREAT_M of the general or in melee with him is attacked by up to GENERAL_BOX_N free own units (not
        in melee, not routing, within GENERAL_BOX_M; spears, pikes and heavy foot first, then cavalry), one job per threat,
        while the threat lasts."""
        if not GENERAL_BOX or self.phase not in ("engage", "pursuit"):
            return []
        gens = [u for u in self.own(st) if self.is_general(u) and u["id"] not in used]
        if not gens:
            return []
        g = gens[0]
        threats = [e for e in foes if dist(pos(e), pos(g)) < GENERAL_BOX_THREAT_M]
        threats = GS.drop(self, threats) if H5_ON else threats   # H5: no guard (escort) rides along on his rear strike
        threats = GR3.drop(self, threats)   # GEN3: his rear strike target is no job for the guards
        if not threats:
            self.gen_guard = {}
            return []
        own = self.own(st)
        free = [a for a in own if a["id"] != g["id"] and a["id"] not in used and not self.contacts(a, foes)
                and self.eff_role(a) != "artillery" and dist(pos(a), pos(g)) < GENERAL_BOX_M]
        free = LK.box_free(self, st, free, threats) if LK.LC2_ON else free   # LC2: no far line 1 unit in the box
        free = VDF.box_drop(self, free)   # VIL4h fix 09.12.: no village entry holder leaves its slot for the box
        if not free:
            return []
        guard = getattr(self, "gen_guard", None) or {}
        guard = {k: v for k, v in guard.items() if v in {e["id"] for e in threats} and k in {a["id"] for a in free}}
        guard = {k: v for k, v in guard.items()   # FX1: no rider without javelins on a spear or pike threat (ge3_spear)
                 if ADH.box_free(self, st["by_id"][k], [st["by_id"][v]])}

        def rank(a):
            r = self.db.role_of(a)
            spear = is_spear(self.db.get(a["type"]), r)
            heavy = not is_cav(r) and not is_missile(r) and UnitDB.armour_ref(self.db.get(a["type"])) >= 40
            return (0 if spear else 1 if heavy else 2 if is_cav(r) else 3, dist(pos(a), pos(g)))
        for a in sorted(free, key=rank):
            if len(guard) >= GENERAL_BOX_N:
                break
            if a["id"] in guard or not ADH.box_free(self, a, threats):   # FX1: only spear threats for this rider
                continue
            e = min(ADH.box_free(self, a, threats), key=lambda f: (sum(1 for v in guard.values() if v == f["id"]), dist(pos(f), pos(g))))
            guard[a["id"]] = e["id"]
            self.log("General guard: %s attacks %s, %.0f m from the general %s (owner rule: a box of free units around him)" % (
                a["id"], e["id"], dist(pos(e), pos(g)), g["id"]))
        self.gen_guard = guard
        out = []
        for uid, eid in sorted(guard.items()):
            out.append({"name": "Guard general %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
                        "on_target_lost": "nearest"})
            self.notes[uid] = "guards the general: attacks %s" % eid
            used.add(uid)
        G4.guard_fire(self, st, out)   # GEN4 F4: a missile rider with ammunition guards by fire (keep range, no melee)
        return out

    def hopeless_groups(self, st, foes, used):
        """Z13z7 (owner G13w6: "when the battle is hopeless, e.g. when all lines break: all other units withdraw from
        the battlefield, those that are surrounded and cannot get away make a last stand"): sticky once own fighting men
        are below HOPELESS_RATIO of the enemy's and HOPELESS_LINE_LOST first-line units are gone (or 3 units or fewer are
        left). Then every own unit that is not in melee withdraws (bridge cap withdraw: uc:withdraw(true), the game takes it
        off the field), units in melee fight on against their nearest enemy (no march order: it only gets them hit in the
        back). Without the cap: nothing changes (the endgame mode of the general stays)."""
        if not HOPELESS_ON or self.phase not in ("engage", "pursuit") or not foes:
            return []
        if not getattr(self, "hopeless", False) and not GU.contact_ok(self, st):
            return []   # GU2 (owner 13.12.): no hopeless before the first contact + 120 s (GUA1, verdict and ratio rule)
        own = [u for u in self.own(st)]
        if GUA.GUA1_ON and not getattr(self, "hopeless", False):   # GUA1: give up over all armies (field only)
            gua = GUA.gate(self, st, foes, HOPELESS_RATIO)   # None = today's rule, one army passes through
            if gua == "hold":
                return []   # N7: side not lost: the line holds before hopeless is set, melee rules stay on
            if gua == "give_up":
                self.hopeless = True   # side lost (or rule J): this army gives up with the others (log in GUA)
        if VERDICT_ON and not getattr(self, "hopeless", False):   # H6: the battle state decides, not the 0.3 men rule
            if not self.verdict.lost:
                return []
            self.hopeless = True
            self.log("Battle hopeless (battle state): %s; units out of melee withdraw, surrounded units make a last stand"
                     % self.verdict.short())
        if not getattr(self, "hopeless", False):
            own_men = sum(STR.ratio_power(self, u) for u in own)   # STR1 fix 09.12.
            foe_men = sum(STR.ratio_power(self, e) for e in foes)
            ids = {u["id"] for u in own}
            lost = sorted(uid for uid, r in (self.roles or {}).items() if r == "line1" and uid not in ids)
            if not (foe_men and own_men < HOPELESS_RATIO * foe_men):   # owner 08.12.: no first-line condition (reserves step in)
                return []
            if not GU.tac_allows(self, st):   # GU1: also balance and own losses of the give-up profile
                return []
            self.hopeless = True
            self.log("Battle hopeless: %d own men against %d, first line lost: %s; %s" % (
                own_men, foe_men, ", ".join(lost) or "-", "units out of melee withdraw, units in melee make a last stand"
                if self.cap("withdraw") else "the bridge has no withdraw (cap): they fight on"))
            self.ask("Battle hopeless: own %d men against %d; units out of melee withdraw from the field" % (own_men, foe_men))
        if GU.hold_now(self):
            return GU.hold_groups(self, st, foes, used)   # GU1: hold profile: no withdraw, no rout, units fight on
        if not self.cap("withdraw"):
            return []
        out = []
        for u in own:
            uid = u["id"]
            if uid in used:
                continue
            c = self.contacts(u, foes)
            if HOPELESS_CAV_ON and uid not in self.withdrawn and self.db.role_of(u) == "missile_cav":
                g = self.hcav.group(self, st, u, foes, c)    # R2: shoots and skirmishes to the map edge, None = rout now
                if g is not None:
                    out.append(g)
                    used.add(uid)
                    continue
            g = (GU.unit_group(   # P2b M1: GU1 general like the others, GU1 naval; last stand when it cannot get away
                self, st, u, foes, used, c, "battle hopeless",
                lambda uid, u, c: "Withdraw: %s leaves the battlefield (battle hopeless%s)" % (
                    uid, (", the general flees also out of melee" if self.is_general(u) else ", in melee but not surrounded")
                    if c else ""),
                lambda f: dist(pos(f), pos(u)), "last stand against %s (cannot get away)", HOPELESS_STICKY))
            if g is not None:   # None: a phalanx without contact stays with the normal tactics (owner 12.12.)
                out.append(g)
        return out

    def wd_group(self, st, u, foes, why):
        """Z13z10 (WD_WATCH): the group for a withdrawn unit: withdraw, or an escape leg when the withdraw did not move it
        (G13w8: general and elephants stood after the accepted withdraw). The unit goes into wd_pass so that the commander
        lets exactly this line through (all other lines for it stay dropped)."""
        uid, now = u["id"], st["tick"]
        wd = {"name": "Withdraw %s" % uid, "units": [uid], "task": "withdraw"}
        self.notes[uid] = "withdraws from the battlefield (%s)" % why
        if WAF.WAF1_ON:   # WAF1 (owner 21.12.): first 100 m away from his units, then the withdraw line (twai_withdrawaway)
            g = WAF.pre(self, st, u, foes, why, wd)
            if g is not None:
                return g
        if WD_FORCE_ON:
            return self.wdf.group(self, st, u, foes, why)   # WF1
        if WD_ONCE:
            r = self.wd.get(uid)
            if r is None:
                self.wd[uid] = {"chk": now, "p": pos(u), "leg": None, "leg_t": None, "n": 0, "once": 0}
                return wd                      # the first line goes out as "fresh" in the commander
            if r.get("once", 0) <= WD_ONCE_RETRIES:
                if now - r["chk"] >= WD_ONCE_RETRY_S:
                    moved = dist(pos(u), r["p"])
                    r.update(chk=now, p=pos(u))
                    if moved < WD_ONCE_STUCK_M and not u.get("routing"):
                        r["once"] = r.get("once", 0) + 1
                        if r["once"] <= WD_ONCE_RETRIES:
                            self.wd_pass.add(uid)      # the commander lets exactly this line through
                            self.kick.add(uid)         # the executor sends the same order again
                            self.log("Withdraw: %s moved %.0f m in %d s after withdraw (%s): withdraw again (try %d of %d, "
                                     "no march order)" % (uid, moved, WD_ONCE_RETRY_S, why, r["once"], WD_ONCE_RETRIES))
                        else:
                            self.log("Withdraw: %s still stands after %d withdraw lines (%s): legs towards the map edge "
                                     "from now on" % (uid, WD_ONCE_RETRIES + 1, why))
                if r.get("once", 0) <= WD_ONCE_RETRIES:
                    return wd
        self.wd_pass.add(uid)
        if not WD_WATCH:
            return wd
        r = self.wd.get(uid)
        if r is None:
            r = self.wd[uid] = {"chk": now, "p": pos(u), "leg": None, "leg_t": None, "n": 0}
        if WD_EDGE:
            return self.wd_edge_group(st, u, foes, why, wd, r)
        if r["leg"] is not None:
            if dist(pos(u), r["leg"]) < 12.0 or now - r["leg_t"] >= WD_LEG_S:
                r.update(leg=None, chk=now, p=pos(u))
                return wd
            self.notes[uid] = "withdraw: runs clear first (escape leg %d), then withdraw again" % r["n"]
            return {"name": "Escape %s" % uid, "units": [uid], "task": "move", "to": list(r["leg"]), "shape": "free",
                    "positions": [{"unit": uid, "x": r["leg"][0], "z": r["leg"][1]}], "run": True}
        if now - r["chk"] >= WD_STUCK_S:
            moved = dist(pos(u), r["p"])
            r.update(chk=now, p=pos(u))
            if moved < WD_STUCK_M and r["n"] < WD_MAX:
                c = [e for e in foes if dist(pos(e), pos(u)) < CONTACT]
                leg = self.escape_point(u, foes, WD_LEG_CONTACT_M if c else WD_LEG_M, st)
                r.update(leg=leg, leg_t=now, n=r["n"] + 1)
                if r["n"] <= 3 or r["n"] % 5 == 0:
                    self.log("Withdraw: %s moved %.0f m in %d s after withdraw (%s): runs %.0f m to (%.0f, %.0f) %s, then "
                             "withdraw again (escape leg %d; the game's escape manager also walks to the edge first)" % (
                                 uid, moved, WD_STUCK_S, why, dist(pos(u), leg), leg[0], leg[1],
                                 "away from %s" % c[0]["id"] if c else "away from the enemies", r["n"]))
                self.notes[uid] = "withdraw: runs clear first (escape leg %d), then withdraw again" % r["n"]
                return {"name": "Escape %s" % uid, "units": [uid], "task": "move", "to": list(leg), "shape": "free",
                        "positions": [{"unit": uid, "x": leg[0], "z": leg[1]}], "run": True}
        return wd

    def exit_dir(self, u, foes):
        """Z13z11: unit vector of the own way off the field: from the enemies' start through the own start; without them away
        from the centre of the enemies."""
        a, b = self.start_center, self.foe_start_center
        if a is not None and b is not None and dist(a, b) > 50.0:
            return norm(a[0] - b[0], a[1] - b[1])
        live = [e for e in foes if not e.get("routing")]
        if live:
            c = centroid(pos(e) for e in live)
            if dist(c, pos(u)) > 1.0:
                return norm(u["x"] - c[0], u["z"] - c[1])
        return (0.0, 1.0)

    def edge_leg(self, u, foes, turn=0):
        """Z13z11 (WD_EDGE): the next leg point WD_EDGE_LEG_M out along the exit direction (turned by turn steps of
        WD_EDGE_TURN_DEG, alternating sides), the best of five headings within +-45 degrees by distance to the enemies."""
        d = self.exit_dir(u, foes)
        base = math.degrees(math.atan2(d[0], d[1]))
        if turn:
            k = (turn + 1) // 2
            base += (WD_EDGE_TURN_DEG * k) * (1 if turn % 2 else -1)
        best, bv = None, -1e18
        for off in (0.0, -22.5, 22.5, -45.0, 45.0):
            ang = math.radians(base + off)
            p = (u["x"] + WD_EDGE_LEG_M * math.sin(ang), u["z"] + WD_EDGE_LEG_M * math.cos(ang))
            v = -abs(off) * 1.5
            for e in foes:
                if e.get("routing"):
                    continue
                w = (3.0 if dist(pos(e), pos(u)) < CONTACT else 1.0) * (2.0 if is_cav(self.db.role_of(e)) else 1.0)
                v -= w * max(0.0, 200.0 - dist(p, pos(e)))
            if v > bv:
                best, bv = p, v
        return self.clamp_to_map(best, margin=5.0)     # to the edge itself (withdraw takes effect there)

    def wd_edge_group(self, st, u, foes, why, wd, r):
        """Z13z11 (WD_EDGE): withdraw, then legs towards the map edge while the unit stands; withdraw again after each leg."""
        uid, now = u["id"], st["tick"]
        if r["leg"] is not None:
            if now - r.get("lchk", now) >= WD_STUCK_S:
                moved = dist(pos(u), r.get("lp", pos(u)))
                r.update(lchk=now, lp=pos(u))
                if moved < WD_EDGE_STUCK_M and now - r["leg_t"] >= WD_STUCK_S:
                    r["turn"] = r.get("turn", 0) + 1
                    self.log("Withdraw: %s no longer moves on its leg (%.0f m in %d s, the map edge?): withdraw again, the next "
                             "leg turns %d deg" % (uid, moved, WD_STUCK_S, WD_EDGE_TURN_DEG))
                    r.update(leg=None, chk=now, p=pos(u))
                    return wd
            if dist(pos(u), r["leg"]) < 15.0 or now - r["leg_t"] >= WD_EDGE_LEG_S:
                r.update(leg=None, chk=now, p=pos(u))
                return wd
            self.notes[uid] = "withdraw: runs towards the map edge (leg %d), then withdraw again" % r["n"]
            return {"name": "Escape %s" % uid, "units": [uid], "task": "move", "to": list(r["leg"]), "shape": "free",
                    "positions": [{"unit": uid, "x": r["leg"][0], "z": r["leg"][1]}], "run": True}
        if now - r["chk"] >= WD_STUCK_S:
            moved = dist(pos(u), r["p"])
            r.update(chk=now, p=pos(u))
            if moved < WD_STUCK_M and r["n"] < WD_MAX:
                leg = self.edge_leg(u, foes, r.get("turn", 0))
                r.update(leg=leg, leg_t=now, lchk=now, lp=pos(u), n=r["n"] + 1)
                if r["n"] <= 3 or r["n"] % 5 == 0:
                    self.log("Withdraw: %s moved %.0f m in %d s after withdraw (%s): runs %.0f m towards the map edge to "
                             "(%.0f, %.0f), then withdraw again (leg %d; the game's escape manager calls withdraw only at "
                             "the exit point)" % (uid, moved, WD_STUCK_S, why, dist(pos(u), leg), leg[0], leg[1], r["n"]))
                self.notes[uid] = "withdraw: runs towards the map edge (leg %d), then withdraw again" % r["n"]
                return {"name": "Escape %s" % uid, "units": [uid], "task": "move", "to": list(leg), "shape": "free",
                        "positions": [{"unit": uid, "x": leg[0], "z": leg[1]}], "run": True}
        return wd

    def escape_point(self, u, foes, length, st=None):
        """Z13z10: a point `length` m from u in one of 16 directions: away from the enemies near it (in contact and
        cavalry count more), towards the own troops and the own deployment, not off the map."""
        q = EP.escape(self, st, u, length) if EP.ARB7C_MODE != "off" else None   # ARB7c live: the shared exit point
        if q is not None:
            return q
        own = [a for a in (self.own(st) if st else []) if a["id"] != u["id"] and not TRIP.rt(a, "T01-532", "twai_tactics.Tactician.escape_point")]
        near_own = sorted(own, key=lambda a: dist(pos(a), pos(u)))[:3]
        tgt_own = centroid(pos(a) for a in near_own) if near_own else (self.start_center or None)
        home = self.start_center or tgt_own
        best, bv = None, -1e18
        for k in range(16):
            ang = math.radians(22.5 * k)
            p = (u["x"] + length * math.sin(ang), u["z"] + length * math.cos(ang))
            v = 0.0
            for e in foes:
                if e.get("routing"):
                    continue
                d = dist(p, pos(e))
                w = (3.0 if dist(pos(e), pos(u)) < CONTACT else 1.0) * (2.0 if is_cav(self.db.role_of(e)) else 1.0)
                v -= w * max(0.0, 200.0 - d)
            if tgt_own is not None:
                v -= 0.6 * dist(p, tgt_own)
            if home is not None:
                v -= 0.2 * dist(p, home)
            if self.map_bounds:
                x0, x1, z0, z1 = self.map_bounds
                edge = min(p[0] - x0, x1 - p[0], p[1] - z0, z1 - p[1])
                if edge < 40:
                    v -= (40 - edge) * 8
            if v > bv:
                best, bv = p, v
        return best

    def esc_keep(self, spot, foes, now):
        """Z13z11 (GENERAL_ESC_KEEP): within GENERAL_ESC_KEEP_S of an escape the spot keeps GENERAL_ESC_KEEP_M from that enemy
        (pushed straight away from it)."""
        k = getattr(self, "gen_esc_last", None)
        if not GENERAL_ESC_KEEP or not k or now - k[1] > GENERAL_ESC_KEEP_S:
            return spot
        e = next((f for f in foes if f["id"] == k[0] and not f.get("routing")), None)
        if e is None:
            return spot
        d = dist(spot, pos(e))
        if d >= GENERAL_ESC_KEEP_M:
            return spot
        a = norm(spot[0] - e["x"], spot[1] - e["z"]) if d > 1.0 else norm(*self.axes()[0])
        a = (-a[0], -a[1]) if d <= 1.0 else a
        p = self.clamp_to_map((e["x"] + a[0] * GENERAL_ESC_KEEP_M, e["z"] + a[1] * GENERAL_ESC_KEEP_M))
        if not getattr(self, "gen_keep_logged", None) == (k[0], k[1]):
            self.gen_keep_logged = (k[0], k[1])
            self.log("General: keeps %d m from %s for %d s after running clear, does not walk back to it (owner rule)" % (
                GENERAL_ESC_KEEP_M, k[0], GENERAL_ESC_KEEP_S))
        return p

    def general_escape(self, st, g, foes):
        """Z13z10 (GENERAL_ESCAPE): the general in melee (an enemy within GENERAL_ESC_CONTACT_M) runs GENERAL_ESC_M away
        from it towards his own troops. Returns the move group or None."""
        if not GENERAL_ESCAPE:
            return None
        now = st["tick"]
        on = [e for e in foes if not TRIP.rt(e, "T01-535", "twai_tactics.Tactician.general_escape") and dist(pos(e), pos(g)) < GENERAL_ESC_CONTACT_M]
        on = GS.drop(self, on) if H5_ON else on    # H5: he stays in the melee with his rear strike target
        on = GR3.drop(self, on)   # GEN3: he stays in the melee with his rear strike target
        cs = self.strike_commit(st, g)
        if cs == "end":
            self.gen_strike, self.gen_hold, self.gen_cool = None, None, now + 8
        committed = cs == "keep"
        if committed:
            on = [e for e in on if e["id"] != self.gen_strike[0]]     # he stays in the melee with his strike target
        grp, leg_s, leg_m = GE.escape(self, st, g, foes, on, committed)   # GE1: field legs 3 s / 12 m, siege 10 s / 6 m
        if grp:   # GE1: from a rider as fast as he straight behind own foot, or he fights back
            return grp
        esc = self.gen_esc
        if esc is not None and (now - esc[1] >= leg_s or dist(pos(g), esc[0]) < leg_m) \
                and not G4.pull_on(self, st, g, esc):   # GEN4 F6: a pull out of pike reach is held until he is out
            esc = self.gen_esc = None
        if esc is None and not on:
            return None
        if esc is None:
            e = min(on, key=lambda f: dist(pos(f), pos(g)))
            p = self.clamp_to_map(self.escape_point(g, on, GENERAL_ESC_M, st))
            p = G4.pull_point(self, st, g, on, p, foes)   # GEN4 F6: from pikes or spears straight out of their reach
            p = RX.gen_escape(self, st, g, on, p, foes)   # RX1: free and really toward his own troops (not deeper behind)
            esc = self.gen_esc = (p, now, e["id"])
            self.gen_esc_last = (e["id"], now)
            if committed:
                self.gen_strike, self.gen_hold, self.gen_cool = None, None, now + 8   # another enemy is on him: strike over
            self.log("General %s in melee with %s: runs %.0f m away to (%.0f, %.0f), towards his own troops (owner rule)" % (
                g["id"], e["id"], GENERAL_ESC_M, p[0], p[1]))
        p = esc[0]
        self.notes[g["id"]] = "General in melee with %s: runs %.0f m away towards his own troops" % (esc[2], GENERAL_ESC_M)
        return {"name": "General escapes", "units": [g["id"]], "task": "move", "to": list(p), "shape": "free",
                "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True, "ge1": GE.on(self)}   # GE1 resend

    def update_front(self, line1, foes):
        """Z13z10 (FRONT_FOLLOW): centre of the own first-line units in contact, else None."""
        f = [u for u in line1 if self.alive(u) and not TRIP.rt(u, "T01-536", "twai_tactics.Tactician.update_front") and self.contacts(u, foes)]
        self.front_ref = centroid(pos(u) for u in f) if (FRONT_FOLLOW and f) else None
        return self.front_ref

    def surrounded(self, u, contacts):
        """Z13z8: True when the enemies in contact come from two directions at least HOPELESS_SURROUND_DEG apart, or one of
        them stands in the unit's back (HOPELESS_REAR_DEG from its bearing): it cannot get away."""
        dirs = [bearing_to(pos(u), pos(e)) for e in contacts]
        dirs = [d for d in dirs if d is not None]
        for i in range(len(dirs)):
            for j in range(i + 1, len(dirs)):
                if adiff(dirs[i], dirs[j]) >= HOPELESS_SURROUND_DEG:
                    return True
        b = u.get("bearing")
        if b is not None and any(adiff(b, d) >= HOPELESS_REAR_DEG for d in dirs):
            return True
        return False

    def general_cover(self, g, threats, own, foes):
        """Z15b: own foot unit (not routing, not in melee, spears and pikes first) within GENERAL_COVER_M of the
        general that is not farther from the threat than he is. None if there is none."""
        tc = centroid(pos(e) for e in threats)
        c = [a for a in own if a["id"] != g["id"] and not is_cav(self.db.role_of(a)) and not self.is_general(a)
             and dist(pos(a), pos(g)) < GENERAL_COVER_M and not self.contacts(a, foes)
             and dist(pos(a), tc) > 40]
        if not c:
            return None
        return min(c, key=lambda a: dist(pos(a), pos(g))
                   - (40 if is_spear(self.db.get(a["type"]), self.db.role_of(a)) else 0))

    def general_shadow(self, g, own, foes):
        """Z13z7: with free enemy cavalry within GENERAL_SHADOW_CAV_M: (spot, note) GENERAL_SHADOW_BACK_M behind the nearest
        own spear / pike unit (else foot unit) within GENERAL_SHADOW_M, seen from that cavalry; None if there is none."""
        cav = [e for e in foes if self.is_free_cav(e, own, True) and dist(pos(e), pos(g)) < GENERAL_SHADOW_CAV_M]
        if not cav:
            return None
        tc = centroid(pos(e) for e in cav)
        cands = [a for a in own if a["id"] != g["id"] and not is_cav(self.db.role_of(a)) and not self.is_general(a)
                 and not TRIP.rt(a, "T01-537", "twai_tactics.Tactician.general_shadow") and dist(pos(a), pos(g)) < GENERAL_SHADOW_M and dist(pos(a), tc) > 40
                 and not self.contacts(a, foes)]
        best = None
        for h in sorted(cands, key=lambda a: dist(pos(a), pos(g)) - (
                60 if is_spear(self.db.get(a["type"]), self.db.role_of(a)) else 0)
                - (SP.escort_pref(self, a) if STARTPLAN_ON else 0.0)):
            away = norm(h["x"] - tc[0], h["z"] - tc[1])
            spot = self.clamp_to_map(add(pos(h), away, GENERAL_SHADOW_BACK_M))
            if all(dist(pos(e), spot) >= 50.0 for e in foes):    # never next to the melee
                best = (h, spot)
                break
        if best is None:
            return None
        h, spot = best
        return spot, "General behind %s (it stands between him and the cavalry %s)" % (h["id"], ", ".join(e["id"] for e in cav[:3]))

    def general_withdraw(self, st, g, foes, own):
        """Z13z7 (owner G13w6: "if he is alone and the enemy is faster: withdraw from the battlefield"): no own unit
        within GENERAL_ALONE_M and an enemy that catches him within GENERAL_WD_THREAT_M (or in melee with him): the
        general withdraws (bridge cap withdraw). Returns the group or None."""
        if not (GENERAL_WITHDRAW and self.cap("withdraw")) or self.phase not in ("engage", "pursuit"):
            return None
        if g["id"] in self.withdrawn:
            return self.wd_group(st, g, foes, "general alone")
        TRIP.check("T02-R4", "hold_now true while no_leave false", lambda: GU.hold_now(self) and not RW.no_leave(self), self)
        if GU.hold_now(self) or RW.no_leave(self):
            return None   # GU1 / RW1: hold profile: no withdraw for anyone, the general included, hopeless or not
        if RWS.gen_stays(self, st, g, False):
            return None   # RW1g: siege or settlement attack: the general never withdraws alone
        mates =[a for a in own if a["id"] != g["id"] and not TRIP.rt(a, "T01-538", "twai_tactics.Tactician.general_withdraw") and dist(pos(a), pos(g)) < GENERAL_ALONE_M]
        if mates:
            return None
        sg = self.db.get(g["type"]).get("speed_run") or 0

        def catches(e):
            se = self.db.get(e["type"]).get("speed_run") or 0
            return dist(pos(e), pos(g)) < CONTACT or (se and sg and se >= 0.95 * sg) or (se and not sg)
        threat = [e for e in foes if dist(pos(e), pos(g)) < GENERAL_WD_THREAT_M and catches(e)]
        if self.strike_commit(st, g) == "keep":
            threat = [e for e in threat if e["id"] != self.gen_strike[0]]   # his own strike target is no threat
        he = self.gen_hold_end
        if he and st["tick"] - he[1] <= GENERAL_ESC_S:
            threat = [e for e in threat if e["id"] != he[0]]   # just struck it: the escape takes him out, no flight
        if not threat or GX.decides(self, st, g, foes, "alone"):   # GE2: fights a faster rider unless lost
            return None
        self.withdrawn.add(g["id"])
        self.log("General %s is alone (no own unit within %d m) and %s catches him: he withdraws from the battlefield "
                 "(owner rule)" % (g["id"], GENERAL_ALONE_M, threat[0]["id"]))
        self.ask("General %s withdraws from the battlefield (alone, %s catches him)" % (g["id"], threat[0]["id"]))
        return self.wd_group(st, g, foes, "general alone")

    def target_safe(self, e, own, foes):
        """Target for the general: no free enemy shock cavalry near the target, no free spears next to it.
        Z13z7 (simulator: every loss of the general came from a strike on a routing unit with a fighting enemy 3 m beside
        it; Owner: rather near the spears): no enemy that is not routing within GENERAL_STRIKE_CLEAR_M of the target."""
        for x in foes:
            if x["id"] == e["id"]:
                continue
            dx = dist(pos(x), pos(e))
            if GENERAL_STRIKE_CLEAR_M and not x.get("routing") and dx < GENERAL_STRIKE_CLEAR_M:
                return False
            if self.is_free_cav(x, own, True) and dx < STRIKE_SAFE_CAV_M:
                return False
            if (is_spear(self.db.get(x["type"]), self.db.role_of(x)) and not self.contacts(x, own) and dx < 40):
                return False
        return True

    def soft_for_general(self, e, own):
        r = self.db.role_of(e)
        weak = e["men"] < WEAK_F * self.init_men.get(e["id"], e["men"])
        no_ammo = is_missile(r) and not is_cav(r) and e.get("ammo") is not None and e["ammo"] <= 0
        missile = is_missile(r) and not is_cav(r)
        bound = bool(self.contacts(e, own))
        if is_spear(self.db.get(e["type"]), r) and not bound:
            return False
        return no_ammo or missile or weak or bound

    def general_strike_target(self, st, g, foes, own):
        """Short strike of the general on easy prey (game test 3: the general stood 4 minutes 100 m beside
        skirmishers without ammunition). Range grows with fighting spirit."""
        now = st["tick"]
        rok = P2.chase_ok(self, st)   # PU2 fix 14.12. (owner): a router is no prey before the player is hopeless
        h5 = GS.target(self, st, g, foes, own) if H5_ON else GS.PASS     # H5: rear strike first, PASS = old rules
        if h5 is not GS.PASS:
            return h5
        g3 = GR3.target(self, st, g, foes, own)   # GEN3: flank or rear strike on bound foot, PASS = old rules
        if g3 is not GR3.PASS:
            return g3
        if self.gen_strike:
            cs = self.strike_commit(st, g)
            if cs == "keep":
                return st["by_id"].get(self.gen_strike[0])
            if cs == "end":
                self.gen_strike, self.gen_hold, self.gen_cool = None, None, now + 8
                return None
            t = st["by_id"].get(self.gen_strike[0])
            ok_t = ((t is not None and t["men"] > 0 and ((t["routing"] and rok) or (GENERAL_SKIRM_STRIKE and self.skirm_prey(t)
                                                                            and self.skirm_alone(t, foes))))
                    if (GENERAL_ONLY_ROUTING and not self.endgame) else (t and self.alive(t)))
            if (ok_t and now - self.gen_strike[1] < STRIKE_S and self.target_safe(t, own, foes)):
                return t
            self.gen_strike = None
            self.gen_cool = now + 8
        if now < self.gen_cool:
            return None
        if g["men"] < 0.7 * self.init_men.get(g["id"], g["men"]) and not self.endgame:
            return None
        radius = 110.0 + 15.0 * self.aggression()
        if GENERAL_ONLY_ROUTING and not self.endgame:
            # Z13z6: only fleeing units; a spear or pike unit only when it routes (never into the front of spears)
            cands = [e for e in st["units"] if e["side"] == "E" and e["kind"] != "ship" and e["men"] > 0
                     and ((e["routing"] and rok) or (GENERAL_SKIRM_STRIKE and self.skirm_prey(e) and self.skirm_alone(e, foes)))
                     and e.get("visible") is not False and dist(pos(e), pos(g)) < radius
                     and self.target_safe(e, own, foes) and not is_cav(self.db.role_of(e))
                     and not (GENERAL_NO_SPEAR_STRIKE and is_spear(self.db.get(e["type"]), self.db.role_of(e)))]
        else:
            cands = [e for e in foes if dist(pos(e), pos(g)) < radius and self.soft_for_general(e, own)
                     and self.target_safe(e, own, foes) and not is_cav(self.db.role_of(e))
                     and not (GENERAL_NO_SPEAR_STRIKE and is_spear(self.db.get(e["type"]), self.db.role_of(e)))]
        if not cands:
            return None

        def val(e):
            r = self.db.role_of(e)
            v = -dist(pos(e), pos(g)) / 10.0
            if e.get("ammo") is not None and e["ammo"] <= 0 and is_missile(r):
                v += 30
            if self.contacts(e, own):
                v += 20
            v += 20 * (1 - e["men"] / float(self.init_men.get(e["id"], e["men"]) or 1))
            return v
        t = max(cands, key=val)
        self.gen_strike = (t["id"], now)
        self.gen_hold = None
        self.log("General: strike on %s (fighting spirit %s)" % (t["id"], self.aggression()))
        return t

    def strike_commit(self, st, g):
        """GENERAL_STRIKE_COMMIT: state of a running strike on missile foot (skirm_prey, not routing): "keep" = carry on
        (no STRIKE_S timer, no re-check of the target), "end" = STRIKE_HOLD_S after the impact, STRIKE_COMMIT_MAX_S without
        impact or the target is gone / hidden / routing-and-lost, None = no committed strike (the old rules apply).
        Idempotent within a tick (general_escape and general_strike_target both call it)."""
        if not GENERAL_STRIKE_COMMIT or not self.gen_strike:
            return None
        now = st["tick"]
        tid, since = self.gen_strike
        t = st["by_id"].get(tid)
        if t is None or t["men"] <= 0:
            return "end"
        if not self.skirm_prey(t):
            return None        # routing target or not missile foot: the old rules (pursuit, STRIKE_S)
        if t.get("visible") is False:
            return "end"
        if self.gen_hold is None or self.gen_hold[0] != since:
            self.gen_hold = [since, None]
        if self.gen_hold[1] is None and dist(pos(g), pos(t)) < CONTACT:
            self.gen_hold[1] = now
            self.log("General: impact on %s, stays %d s" % (tid, STRIKE_HOLD_S))
        if self.gen_hold[1] is not None:
            if now - self.gen_hold[1] >= STRIKE_HOLD_S:
                self.gen_hold_end = (tid, now)
                return "end"
            return "keep"
        return "end" if now - since >= STRIKE_COMMIT_MAX_S else "keep"

    def skirm_prey(self, e):
        """Z13z11 (GENERAL_SKIRM_STRIKE): enemy missile foot (skirmishers, archers, slingers), alive, not cavalry, no spears."""
        r = self.db.role_of(e)
        return (self.alive(e) and is_missile(r) and not is_cav(r) and r != "artillery"
                and not is_spear(self.db.get(e["type"]), r))

    def skirm_alone(self, e, foes):
        """Z13z11: no other enemy (not routing) within GENERAL_SKIRM_CLEAR_M of the skirmisher e."""
        return not any(x["id"] != e["id"] and not TRIP.rt(x, "T01-542", "twai_tactics.Tactician.skirm_alone") and dist(pos(x), pos(e)) < GENERAL_SKIRM_CLEAR_M
                       for x in foes)

    def clamp_to_map(self, p, margin=40.0):
        if not self.map_bounds:
            return p
        x0, x1, z0, z1 = self.map_bounds
        return (min(max(p[0], x0 + margin), x1 - margin), min(max(p[1], z0 + margin), z1 - margin))

    def update_endgame(self, st, g, foes):
        """Endgame mode when nothing but the general is left fit to fight and the enemy is clearly stronger."""
        own = [u for u in self.own(st) if u["id"] != g["id"]]
        foe_men = sum(STR.ratio_power(self, e) for e in foes)   # STR1 fix 09.12.
        own_men = sum(STR.ratio_power(self, u) for u in own)
        if foes and (not own or own_men < 0.2 * foe_men) and foe_men > 1.5 * STR.ratio_power(self, g):
            a = self.aggression()
            mode = "flight" if a <= AGGR_LOW else ("strike" if a >= AGGR_HIGH else "cautious")
            if mode != self.endgame:
                self.endgame = mode
                txt = {"flight": "retreat (fighting spirit low)", "strike": "attack on the weak and into the rear (fighting spirit high)",
                       "cautious": "keep distance, easy prey only (fighting spirit medium)"}[mode]
                self.log("Endgame mode general: %s, fighting spirit %s" % (txt, a))
                self.ask("Endgame mode of the general: %s" % txt)
        elif self.endgame:
            self.endgame = None
            self.log("Endgame mode general ended")

    def flee_point(self, g, foes):
        """Escape point: 12 directions, 150 m. Scored by distance to enemies (fresh cavalry count double),
        avoid the map edge (no corner), direction towards the own deployment preferred."""
        home = self.start_center or pos(g)
        best, bv = None, -1e9
        for k in range(12):
            ang = math.radians(30 * k)
            p = (g["x"] + 150 * math.sin(ang), g["z"] + 150 * math.cos(ang))
            v = 0.0
            for e in foes:
                d = dist(p, pos(e))
                w = 2.0 if is_cav(self.db.role_of(e)) else 1.0
                v -= w * max(0.0, 250.0 - d)
            if self.map_bounds:
                x0, x1, z0, z1 = self.map_bounds
                edge = min(p[0] - x0, x1 - p[0], p[1] - z0, z1 - p[1])
                if edge < 60:
                    v -= (60 - edge) * 6
            v -= dist(p, home) * 0.2
            if self.flee_pt and dist(p, self.flee_pt) < 80:
                v += 30      # do not change direction every second
            if v > bv:
                best, bv = p, v
        self.flee_pt = best
        return best

    def endgame_group(self, st, g, foes):
        own = self.own(st)
        mode = self.endgame
        if RW.RETREAT_WD_ON and mode == "flight":
            return RW.endgame_flight(self, st, g, foes)   # RW1: withdraw (hold: None, he fights on), no flee point
        threat = [e for e in foes if self.is_free_cav(e, own, True) and dist(pos(e), pos(g)) < 160]
        if mode in ("strike", "cautious") and not (threat and mode == "cautious"):
            t = self.general_strike_target(st, g, foes, own)
            if t is None and mode == "strike":
                # enemy cavalry weakened and alone: confront
                for e in threat:
                    if e["men"] < 0.6 * self.init_men.get(e["id"], e["men"]) and matchup(
                            self.db, g, "general", e, self.db.role_of(e)) > -5:
                        t = e
                        break
            if t is not None:
                self.notes[g["id"]] = "Endgame mode: general attacks %s" % t["id"]
                return {"name": "General endgame mode", "units": [g["id"]], "task": "attack", "target": t["id"],
                        "run": True, "on_target_lost": "halt", "cycle": False,
                        "attack_from": "rear" if self.contacts(t, own) else None}
        if RW.RETREAT_WD_ON:
            return RW.endgame_cover(self, st, g, foes)   # RW1: no target: behind the own line, never the flee point
        p = self.clamp_to_map(self.flee_point(g, foes), 50.0)
        self.notes[g["id"]] = "Endgame mode: general pulls back to (%.0f, %.0f)" % p
        return {"name": "General retreat", "units": [g["id"]], "task": "move", "to": list(p), "shape": "free",
                "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True}

    # ----------------------------------------------------------- Abilities
    def abilities(self, st, groups, foes):
        """Returns command lines o=<id>,ability,<key>. Every trigger toggles (on/off)."""
        now = st["tick"]
        out = []
        task_of = {}
        for g in groups:
            for uid in g["units"]:
                task_of[uid] = g
        for u in self.own(st):
            uid = u["id"]
            keys = set(self.db.get(u["type"]).get("active_abilities") or [])
            if not keys:
                continue
            g = task_of.get(uid, {})
            if PHALANX2_ON and PH.unit(self, u, g, keys, foes, st, out):
                continue   # PH1: phalanx keys only by twai_phalanx (removed from keys for the code below)
            on = self.ability_on.get(uid)
            phk = [k for k in PHALANX if k in keys]
            if phk and self.phal_march(u, g, phk[0], foes, st, out):
                continue   # Z13y: phalanx from the deployment switched off on a long march (or its check runs)
            if (SIEGE_FORM_OFF_UP and on and self.siege_def() and (on in PHALANX or on in DEFENSIVE or on in SHIELD)
                    and self.going_up(u, g, st)):
                # Z13z4 (owner G13w3: the phalanx A1.2/A1.3 sent up by occupy_zone walked below against the wall, the
                # citizens climbed): a formation is switched off before a unit goes up onto the wall
                out.append("o=%s,ability,%s" % (uid, on))
                self.ability_on.pop(uid, None)
                self.ability_t[uid] = now
                self.form_up_t[uid] = now
                self.log("Ability off: %s %s (goes up onto the wall: no formation on the stairs)" % (uid, on))
                continue
            if now - self.ability_t.get(uid, -99) < ABILITY_GAP:
                continue
            if g.get("task") in ("assault", "zone", "keep", "defend", "release") or g.get("free_form") or g.get("pure") \
                    or (OCCUPY_NOFORM_ON and g.get("task") == "occupy"):
                continue   # Z13v: no formation for units with siege equipment, on wall places or going up a tower
            near_wall = self.siege_wall_close(u)
            if near_wall and self.siege_att() and self.siege_wall_close(u, SIEGE_ATT_NO_FORM_M):
                continue   # Z13z3: attacking units at or on the wall (ladders, tower decks, the walkway): no formation toggles
            inf_close = any(dist(pos(e), pos(u)) < 45 and not is_cav(self.db.role_of(e)) for e in foes)
            in_melee = any(dist(pos(e), pos(u)) < CONTACT for e in foes)
            attacking = g.get("task") == "attack"
            want = None
            phal = [k for k in PHALANX if k in keys]
            defs = [k for k in DEFENSIVE if k in keys]
            shld = [k for k in SHIELD if k in keys]
            wedg = [k for k in WEDGE if k in keys]
            circ = [k for k in CIRCLE if k in keys]
            role = self.db.role_of(u)
            form = self.formation_want(u, g, on, phal, defs, foes, st) if (phal or defs) else None
            if form and not on and self.siege_def() and now - self.form_up_t.get(uid, -999) < SIEGE_FORM_UP_HOLD_S:
                form = None   # Z13z5 (G13w4: A1.2/A1.3 phalanx on and off 20 times while going up): no formation again soon
            if form and (uid, form) in self.abil_bad:
                form = None   # Z13z5: the game refused it for this unit
            if form:
                want = form
            elif on and (on in phal or on in defs):
                want = None
            elif WG.WG1_ON and wedg and role in WG.ROLES and WG.owns(self, st, u, g, on, wedg[0], foes):
                want = WG.want_of(self, uid)   # WG1: on before the charge, kept through the cycle, off when idle
            elif shld and UFC.UF2C_ON and (k2c := UFC.want(self, u, g, on, shld, st, attacking, in_melee)):
                want = k2c   # UF2c: off beyond 120 m, on in the last 120 m of an attack walk, a waiting unit keeps it on
            elif shld and not UFC.UF2C_ON and u.get("under_fire") and not inf_close and not in_melee \
                    and (not attacking or UF.mobile_ok(self, u, g, shld[0], st)) \
                    and UF.shield_ok(self, u, g, shld[0], st):   # UF2: no static shield formation on a march (UF2b: mobile on)
                want = shld[0]
            elif wedg and attacking and role in ("shock_cav", "melee_cav", "general") and not WG.WG1_ON:
                t = st["by_id"].get(g.get("target") or "")
                if t and 40 < dist(pos(u), pos(t)) < 220:
                    want = wedg[0]
                elif on in wedg and t:
                    want = on      # do not toggle during the charge or on a target change (game test 2: wedge flickered)
            elif circ and attacking and g.get("keep_range_m"):
                want = circ[0]
            if on and on != want:
                out.append("o=%s,ability,%s" % (uid, on))      # off
                self.ability_on.pop(uid, None)
                self.ability_t[uid] = now
                self.log("Ability off: %s %s" % (uid, on))
                continue
            if want and (uid, want) in self.abil_bad:
                want = None
            if want and on != want:
                out.append("o=%s,ability,%s" % (uid, want))    # on
                self.ability_on[uid] = want
                self.ability_t[uid] = now
                self.log("Ability on: %s %s" % (uid, want))
                continue
            # close ranks in melee every 30 s (stateless)
            if REFORM_MELEE_ON and "steady_retreat" in keys and in_melee and now - self.reform_t.get(uid, -99) > 30 and not on and not near_wall:
                out.append("o=%s,ability,steady_retreat" % uid)
                self.reform_t[uid] = now
        if UFC.UF2C_ON:   # UF2c: the waiting shield units held from a counter-charge (tac._uf2c, st["uf2c_wait"])
            UFC.mark(self, st, foes)
        out += self.gabil.lines(st, self, foes)    # Z23: rally, inspire, war cry, ... of the general
        return out

    def ability_refused(self, uid, key, text=""):
        """Z13z5 (G13w4: dylans_test_2 sent 20 times to A1.2/A1.3, every time "unit does not support this special ability"):
        a key the game refused for a unit is not sent to it again in this battle."""
        if PHALANX2_ON and PH.refused(self, uid, key, text):
            return   # PH1: refused on the wall: blocked only until the unit stands on the ground
        k = (uid, key)
        if k in self.abil_bad:
            return
        self.abil_bad.add(k)
        if self.ability_on.get(uid) == key:
            self.ability_on.pop(uid, None)
        self.log("Ability: %s %s refused by the game (%s): not sent to this unit again in this battle" % (
            uid, key, (text or "")[:90]))

    def going_up(self, u, g, st):
        """Z13z4: the unit's job takes it up onto the wall (occupy_zone, a walkway place, an attack on an enemy on the
        wall) while it is not up yet."""
        if self.own_on_wall(u):
            return False
        t = g.get("task")
        if t == "zone":
            return True
        if t == "attack":
            e = st["by_id"].get(g.get("target") or "")
            return e is not None and self.elevated(e) is True
        if t == "move" and (g.get("free_form") or g.get("pure")) and g.get("to") and self.city is not None:
            to = tuple(g["to"])
            return dist(to, pos(u)) > 8.0 and (self.city.wall_dist(*to) or 99.0) <= SIEGE_OWN_ON_WALL_M
        return False

    def job_need(self, u, g, st):
        """Z13y: metres the unit still has to go for its job (as in formation_want)."""
        here = pos(u)
        if g.get("task") == "move" and g.get("positions"):
            p = next((p for p in g["positions"] if p.get("unit") == u["id"]), None)
            if p:
                return dist(here, (p["x"], p["z"]))
        if g.get("task") in ("move", "zone") and g.get("to"):
            return dist(here, tuple(g["to"]))
        tgt = st["by_id"].get(g.get("target") or "")
        if g.get("task") == "attack" and tgt is not None:
            return max(0.0, dist(here, pos(tgt)) - CONTACT)
        return 0.0

    def phal_march(self, u, g, key, foes, st, out):
        """Z13y: the game AI puts garrison pikes into phalanx at the deployment, and TWAI does not know it (the bridge
        cannot read the formation). G13u: A1.2 marched at 1.4 m/s on a run order (run 2.5), A1.4 at 0.7 m/s walking (walk
        1.25), both 56 %, and TWAI's toggle at the gate then switched the phalanx OFF. So: a unit with a phalanx ability that
        has had the same job for 10 s, still has more than PHAL_NEED_M to go and marches slower than PHAL_SLOW_K of its gait
        speed for PHAL_SLOW_TICKS ticks (no enemy within 40 m) gets one toggle; if it is not PHAL_FAST_K faster
        PHAL_CHECK_S later, it gets the toggle back. Returns True while this check sends or waits."""
        now = st["tick"]
        uid = u["id"]
        if self.siege_att() and self.siege_attack is not None and (
                uid in self.siege_attack.jobs or uid in self.siege_attack.reocc or (
                    self.siege_attack.kinds.get(uid) in ("tower", "ram", "engine") and uid not in self.siege_attack.no_equip)):
            return False   # Z13z (G13v: A1.3 pushed its tower at 1.5 m/s and got the phalanx toggle): crews push slowly
        f = self.phal_fix.get(uid)
        sp = self.siege_motion.speed(uid, 8)
        if f is not None and f["stage"] == "check":
            if now - f["t"] < PHAL_CHECK_S:
                return True
            if sp is not None and sp >= PHAL_FAST_K * f["v0"]:
                self.phal_fix[uid] = {"stage": "done", "t": now}
                self.log("Phalanx: %s now marches at %.1f m/s (was %.1f): it was in phalanx, now off" % (uid, sp, f["v0"]))
                return False
            out.append("o=%s,ability,%s" % (uid, key))
            self.ability_t[uid] = now
            self.phal_fix[uid] = {"stage": "skip", "t": now}
            self.log("Phalanx: %s did not get faster (%.1f m/s, was %.1f): not phalanx, switched back" % (
                uid, sp or 0.0, f["v0"]))
            return True
        if f is not None and now - f["t"] < PHAL_RETRY_S:
            return False
        if self.ability_on.get(uid) or g.get("task") not in ("move", "attack"):
            self.phal_slow.pop(uid, None)
            return False
        tgt = g.get("target") or tuple(round(v / 10.0) for v in (g.get("to") or (0, 0)))
        if g.get("positions"):
            p = next((p for p in g["positions"] if p.get("unit") == uid), None)
            if p:
                tgt = (round(p["x"] / 10.0), round(p["z"] / 10.0))
        job = (g.get("task"), str(tgt), bool(g.get("run")))
        j = self.phal_slow.get(uid)
        if j is None or j[0] != job:
            self.phal_slow[uid] = (job, now, 0)
            return False
        d = self.db.get(u["type"])
        gait_v = d.get("speed_run") if g.get("run") else d.get("speed_walk")
        need = self.job_need(u, g, st)
        slow = bool(gait_v) and sp is not None and 0.2 <= sp < PHAL_SLOW_K * gait_v and need > PHAL_NEED_M \
            and now - j[1] >= 10 and not any(dist(pos(e), pos(u)) < 40.0 for e in foes)
        n = j[2] + 1 if slow else 0
        self.phal_slow[uid] = (job, j[1], n)
        if n < PHAL_SLOW_TICKS:
            return False
        self.phal_slow.pop(uid, None)
        out.append("o=%s,ability,%s" % (uid, key))
        self.ability_t[uid] = now
        self.ability_on.pop(uid, None)
        self.phal_fix[uid] = {"stage": "check", "t": now, "v0": sp}
        self.log("Phalanx: %s marches %.0f m at %.1f m/s (%s %.1f m/s): probably in phalanx since the deployment, "
                 "switched off" % (uid, need, sp, "run" if g.get("run") else "walk", gait_v))
        return True

    def formation_want(self, u, g, on, phal, defs, foes, st):
        """Z15b: phalanx and defensive formation only when really needed (they slow the unit and make it stiff to
        turn; G15: 6 switches in 5 min, on during the advance steps). Returns the key that should be on, or None.
        - Off at once when the job needs more than FORM_MOVE_M of movement (except phalanx in melee with foot).
        - Defensive formation: free enemy shock cavalry riding at the unit within FORM_CAV_ON_M (or within
          FORM_CAV_NEAR_M), the unit not in melee with foot; stays while such cavalry is within FORM_CAV_OFF_M.
        - Phalanx: enemy foot in the front arc within FORM_FOOT_ON_M (pikes also brace against such a cavalry
          charge when they have no defensive formation); stays while foot is in front within FORM_FOOT_OFF_M or in melee.
        - Once on, at least ABILITY_HOLD_S while the unit does not have to move. Phalanx against foot never while idle."""
        own = self.own(st)
        here = pos(u)
        tgt = st["by_id"].get(g.get("target") or "")
        need = 0.0
        if g.get("task") == "move" and g.get("to"):
            need = dist(here, tuple(g["to"]))
        elif g.get("task") == "move" and g.get("positions"):
            p = next((p for p in g["positions"] if p.get("unit") == u["id"]), None)
            need = dist(here, (p["x"], p["z"])) if p else 0.0
        elif g.get("task") == "attack" and tgt is not None:
            need = max(0.0, dist(here, pos(tgt)) - CONTACT)
        foot = [e for e in foes if not is_cav(self.db.role_of(e))]
        melee_foot = any(dist(pos(e), here) < CONTACT for e in foot)
        fv = facing_vec(u.get("bearing"))

        def in_front(e, r):
            d = dist(pos(e), here)
            if d >= r:
                return False
            if fv is None or d < 1.0:
                return True
            return angle_between(fv, (e["x"] - u["x"], e["z"] - u["z"])) <= FORM_FRONT_DEG
        cav = [e for e in foes if self.is_free_cav(e, own, True)]
        cav_on = any(dist(pos(e), here) < FORM_CAV_NEAR_M or (dist(pos(e), here) < FORM_CAV_ON_M and self.approaching(e, u))
                     for e in cav)
        cav_keep = any(dist(pos(e), here) < FORM_CAV_OFF_M for e in cav)
        foot_on = any(in_front(e, FORM_FOOT_ON_M) for e in foot)
        foot_keep = melee_foot or any(in_front(e, FORM_FOOT_OFF_M) for e in foot)
        held = on and st["tick"] - self.ability_t.get(u["id"], -99) < ABILITY_HOLD_S
        if on in phal:
            if need > FORM_MOVE_M and not melee_foot:
                return None
            return on if (foot_keep or (cav_keep and not defs) or held) else None
        if on in defs:
            if need > FORM_MOVE_M or melee_foot:
                return None
            return on if (cav_keep or held) else None
        if need > FORM_MOVE_M:
            return None
        if phal and foot_on and self.idle_for(u["id"]) < IDLE_KICK_S:
            return phal[0]     # game test 3: an idle pike unit in phalanx stood 3 minutes beside the fight
        if cav_on and not melee_foot:
            if defs:
                return defs[0]
            if phal:
                return phal[0]
        return None

    # ----------------------------------------------------------- Siege: AI defends the city (plan B5)
    def wall_mode(self):
        """Z13s: "twai" (the tactician leads the wall missiles) or "game" (the game AI keeps every missile unit),
        fixed for the battle at the first call (marker file twai_wall_game.txt in the game folder).
        Z13y: "game" also hands every infantry unit on or onto the wall to the game AI; "planner" (twai_wall_planner.txt,
        needs the bridge call planner): TWAI picks the wall places, the game AI planner defends them."""
        if self.wall_mode_used is None:
            m = SG.wall_mode(self.game_dir)
            if m == "planner" and not self.cap("planner"):
                self.log("Siege: wall mode planner needs the Z13y bridge (call planner): TWAI leads the wall")
                m = "twai"
            self.wall_mode_used = m
            self.log("Siege: wall mode %s (%s)" % (m, {
                "game": "missiles and the wall infantry with the game AI, TWAI leads the rest",
                "planner": "TWAI picks the wall places, the game AI planner defends them"}.get(m, "TWAI leads every unit")))
        return self.wall_mode_used

    def update_caps(self, st):
        """Z13y: calls of the bridge from the state line cap= (None: bridge older than Z13y)."""
        caps = st.get("caps")
        if caps != self.caps or not self.caps_told:
            self.caps = caps
            self.caps_told = True
            if caps is None:
                self.log("Bridge without cap line (pack older than Z13y): wall places as point moves, which do not climb "
                         "(G13u); rebuild the pack for occupy_zone")
            else:
                self.log("Bridge calls: %s%s" % (", ".join(sorted(caps)) or "-", "" if "zone" in caps else
                                                  " (no zone: wall places as point moves)"))

    def cap(self, k):
        return bool(self.caps) and k in self.caps

    def zone_ok(self):
        """Z13y: wall places by occupy_zone (bridge call zone)."""
        return SIEGE_ZONE_ON and self.cap("zone")

    def siege_def(self):
        """True: siege, AI defends, city map with a dense wall ring present. Then the tactician plays no
        field battle but holds wall, gates and streets (strategy.md, siege, version 17:10)."""
        b, c = self.battle, self.city
        return bool(b and b.get("kind") == "siege" and b.get("ai") == "defender" and c is not None
                    and getattr(c, "walled", False) and getattr(c, "inside", None) is not None)

    def siege_known_def(self):
        """Siege and AI defends, also without a city map (then only: no switch to attack)."""
        b = self.battle
        return bool(b and b.get("kind") == "siege" and b.get("ai") == "defender")

    def siege_known_att(self):
        """Z13s: siege and AI attacks, also without a city map."""
        b = self.battle
        return bool(b and b.get("kind") == "siege" and b.get("ai") == "attacker")

    def siege_att(self):
        """Z13s: True: siege, AI attacks, city map with a wall ring and gates, map not rejected by the deployment check."""
        b, c = self.battle, self.city
        return bool(b and b.get("kind") == "siege" and b.get("ai") == "attacker" and c is not None
                    and getattr(c, "walled", False) and getattr(c, "inside", None) is not None
                    and getattr(c, "pieces", None) and self.city_ok is not False)

    def siege_attack_finish(self, st, foes, groups, used):
        """Z13s: step() while the AI attacks a walled city: Claude's directives, then twai_siege.SiegeAttack."""
        if self.siege_attack is None:
            self.siege_attack = SG.SiegeAttack(self)
        self.log_owners(st)
        if LND.LND1_ATT_ON:   # LND1 fix 08.12. (6): own transport ships land (twai_landatt), before the siege attack's units
            groups += LND.attack(self, st, foes, used)
        groups += self.siege_attack.step(st, foes, used)
        if SX.SX1_ON:   # SX1 (A9): losing riders and the general in the streets leave along street knots
            groups = SX.groups(self, st, foes, groups, used)
        if CTY.CTY1_ON:   # CTY1: city board of the siege attack (gates, fronts, square, goal), measure only
            CTY.update(self, st, foes, groups)
        GFR.apply(self, st, groups, foes, used)   # GE1 fix: the general under missile fire leaves their range (siege attack)
        if ARB.ARB0_ON and ARB.ARB0_SIEGE_ON:   # ARB0 fix b: the owner, flip and move-flip meter in the siege path (log only)
            ARB.meter(self).update(self, st, groups)
        if CSW.CS1_SIEGE_WIDE_ON:   # CS1 fix 15.12.: several riders on a pack outside the walls ride wide (twai_cavsweep.siege_wide)
            CSW.siege_wide(self, st, foes, groups)
        rest = [u["id"] for u in self.own(st) if u["id"] not in used]
        if rest:
            groups.append({"name": "others", "units": rest, "task": "halt", "engage_within_m": 40})
        plan = {"intent": "%s | siege attack, phase %s" % ((self.plan or {}).get("intent", ""), self.siege_attack.phase),
                "groups": groups, "speeds": self.speed_table(st)}
        abil = self.abilities(st, groups, foes)
        if GD.GAL1_ON:
            abil = GD.lines(self) + abil   # GAL1: drop lines of the gallery crews (the siege attack has no extra_lines)
        if LND.LND1_ATT_ON:   # LND1 fix 08.12. (6): the ship lines of LND.attack (the siege attack sends no extra_lines)
            abil += LND.attack_lines(self)
        self.update_carriers(st, foes)
        abil += self.ammo.lines(self, st, groups, self.carriers)   # Z24: flaming at gate and towers, pots ...
        if PW.PILAWALL_ON:
            abil += PW.lines(self, st, foes)   # PW1: fire at will off while only wall enemies are in pila range
        if LARGE_ON:
            LG.melee_groups(self, st, groups)   # L4c
        for g in groups:
            for k in ("to", "face"):
                if g.get(k):
                    g[k] = [round(g[k][0] / 5.0) * 5.0, round(g[k][1] / 5.0) * 5.0]
            for p in g.get("positions") or []:
                p["x"], p["z"] = round(p["x"] / 5.0) * 5.0, round(p["z"] / 5.0) * 5.0
            for w in g.get("waypoints") or []:
                w[0], w[1] = round(w[0] / 5.0) * 5.0, round(w[1] / 5.0) * 5.0
        self.last_groups = groups
        sig = json.dumps(groups, sort_keys=True, default=str)
        if sig == self.last_groups_sig:
            return None, abil
        self.last_groups_sig = sig
        return plan, abil

    def update_carriers(self, st, foes):
        """Z13s: guess which enemy units carry siege equipment (flaming missiles, briefing). New guesses go into the log
        and trigger an ask once per unit and kind."""
        c = self.city
        self.carriers = {}
        if c is None or not getattr(c, "walled", False) or not self.battle or self.battle.get("kind") != "siege":
            return
        if self.siege_att():
            return   # Z13u: defenders carry no equipment (and stand 5-7 m wide on the walkway)
        side = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship" and u["men"] > 0]
        ratios, med = SG.width_ratios(side)
        for e in foes:
            if self.foe_in(e) or self.elevated(e):
                continue   # Z13u: on the wall or inside (narrow on the walkway, no equipment any more)
            g = SG.foe_equipment(c, e, self.siege_motion, ratios, med, self.foe_is_foot(e), self.carrier_mem)
            if g is None:
                continue
            self.carriers[e["id"]] = g
            if self.carrier_told.get(e["id"]) != g["kind"]:
                self.carrier_told[e["id"]] = g["kind"]
                where = self.place_fn(*g["point"]) if (self.place_fn and g.get("point")) else (
                    "(%.0f, %.0f)" % g["point"] if g.get("point") else "?")
                self.log("Siege equipment: %s %s probably %s, heading for %s%s (%s)" % (
                    e["id"], e["type"], g["kind"], g.get("gate") or where,
                    ", arrives in about %d s" % g["eta"] if g["eta"] else ", at the wall", g["why"]))
                if self.siege_def():
                    self.ask("Siege equipment: %s (%s) heads for %s" % (e["id"], g["kind"], g.get("gate") or where))

    def carriers_text(self):
        if not self.carriers:
            return None
        parts = []
        for eid, g in sorted(self.carriers.items()):
            where = g.get("gate") or ("(%.0f, %.0f)" % g["point"] if g.get("point") else "?")
            parts.append("%s %s to %s%s" % (eid, g["kind"], where, " in about %d s" % g["eta"] if g["eta"] else " (at the wall)"))
        return ("SIEGE EQUIPMENT (guess from the formation width: units under 10 m push a tower or a ram; tower arrival "
                "= its men on the deck): " + "; ".join(parts[:10]) +
                ". Own bow and javelin units switch to flaming missiles while they shoot at these units.")

    @staticmethod
    def _to_map(x, z):
        return (x + 1024.0) / 2.0, (1024.0 - z) / 2.0

    def city_cell_ok(self, x, z):
        """Point walkable and inside the wall ring (grid of the city map)."""
        c = self.city
        try:
            cc, rr = c._cell(*self._to_map(x, z))
            return bool(c.free[rr, cc]) and bool(c.inside[rr, cc])
        except Exception:  # noqa
            return False

    # --- wall by height (owner 2026-11-05): on the wall = at least 8 m higher than the ground at the own position
    def update_ground(self, st):
        """Ground samples for this tick: every visible unit far from the wall line stands on the ground."""
        c = self.city
        pts = []
        for u in st["units"]:
            if u["kind"] == "ship" or u["men"] <= 0 or u.get("alt") is None or u.get("visible") is False:
                continue
            if c.wall_dist(u["x"], u["z"]) > SIEGE_GROUND_MIN_WALL_M:
                pts.append((u["x"], u["z"], u["alt"]))
        self.ground_pts = pts

    def ground_at(self, x, z):
        """Ground level at a place: lower quartile of the sampled heights within SIEGE_GROUND_R_M, once widened to twice that (a siege tower far
        from the wall may be among them, the quartile keeps it from counting). None without a sample nearby."""
        for r in (SIEGE_GROUND_R_M, 2 * SIEGE_GROUND_R_M):   # widen once: near a manned wall few units stand on the ground
            ys = sorted(p[2] for p in self.ground_pts if math.hypot(p[0] - x, p[1] - z) <= r)
            if ys:
                return ys[len(ys) // 4]
        return None

    def elevated(self, u):
        """True/False by height, None when no height is known (then the distance rule decides)."""
        a = u.get("alt")
        g = self.ground_at(u["x"], u["z"]) if a is not None else None
        return None if g is None else (a - g) >= SIEGE_WALL_HEIGHT_M

    def foe_on_wall(self, e):
        h = self.elevated(e)
        if h is not None:
            return h
        c = self.city
        return c.wall_dist(e["x"], e["z"]) <= SIEGE_FOE_ON_WALL_M and not self.near_gate_outside(e)

    def near_gate_outside(self, e):
        """Fallback only: enemy right in front of a gate (ram, assault on the gate) does not count as on the wall."""
        c = self.city
        for g in c.gates:
            if math.hypot(e["x"] - g["pos"][0], e["z"] - g["pos"][1]) <= 45 and c.is_inside(e["x"], e["z"]) is not True:
                return True
        return False

    def foe_role(self, e):
        return self.db.role_of(e) if e.get("type") is not None else "melee_inf"

    def foe_is_foot(self, e):
        """Enemy that can use a ladder: no cavalry, general, missiles, elephants, chariots, artillery, ships."""
        r = self.foe_role(e)
        return not (e.get("general") or r == "general" or is_cav(r) or is_missile(r)
                    or r in ("elephant", "chariot", "artillery", "ship"))

    def foe_at_ladder(self, e):
        """Enemy foot at the foot of the wall (outside, at most SIEGE_LADDER_BASE_M = 30 m from the wall line, not at a
        gate) or already on the wall. Between SIEGE_LADDER_NEAR_M and SIEGE_LADDER_BASE_M only while it walks towards the
        wall (a unit standing 30 m in front of the wall is no ladder). Climbers reach 8 m height only at the top, so the
        height rule alone comes too late."""
        if not self.foe_is_foot(e):
            return False
        c = self.city
        wd = c.wall_dist(e["x"], e["z"])
        if wd > SIEGE_LADDER_BASE_M:
            return False
        if self.foe_on_wall(e):
            return True
        if c.is_inside(e["x"], e["z"]) is True:
            return False
        if self.near_gate_outside(e):
            return False
        return wd <= SIEGE_LADDER_NEAR_M or self.approaching_wall(e, wd)

    def approaching_wall(self, e, wd):
        """Enemy walks towards the wall: its wall distance shrank by SIEGE_LADDER_APPROACH_MS per second over the last 2 s."""
        ph = self.poshist.get(e["id"]) or []
        old = [p for p in ph if self.tick - p[0] >= 2]
        if not old:
            return False
        t0, x0, z0 = old[-1][:3]
        dt = max(1, self.tick - t0)
        return self.city.wall_dist(x0, z0) - wd >= SIEGE_LADDER_APPROACH_MS * dt

    def wall_point(self, x, z):
        """Nearest point of the wall line (walkable crown) to a place, or None without wall segments.
        Z13u: the walkway (hint line 28) when the map has it."""
        wp = SG.walk_point(self.city, x, z) if self.city is not None else None
        if wp is not None:
            return wp
        return SG.nearest_wall_point(self.city, (x, z))   # P2b T12 M2: the same loop, seg_point and dist

    def wall_face(self, p):
        """Point in front of the wall at p (outside), so that units on the wall stand with a fixed facing.
        Z13u: towards the dock line (hint line 35) when the map has it."""
        c = self.city
        ov = SG.outward(c, p)
        if ov is not None:
            return (p[0] + ov[0] * 60.0, p[1] + ov[1] * 60.0)
        best = None
        for a, b in getattr(c, "wall_segs", None) or []:
            dx, dz = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dz * dz
            if L2 <= 0:
                continue
            k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
            q = (a[0] + k * dx, a[1] + k * dz)
            d = math.hypot(p[0] - q[0], p[1] - q[1])
            if best is None or d < best[0]:
                L = math.sqrt(L2)
                best = (d, (-dz / L, dx / L))
        if best is None:
            v = (p[0] - c.plaza[0], p[1] - c.plaza[1])
            L = math.hypot(*v) or 1.0
            return (p[0] + v[0] / L * 60.0, p[1] + v[1] / L * 60.0)
        n = best[1]
        for s in (1.0, -1.0):
            q = (p[0] + s * n[0] * 25.0, p[1] + s * n[1] * 25.0)
            if c.is_inside(q[0], q[1]) is False:
                return (p[0] + s * n[0] * 60.0, p[1] + s * n[1] * 60.0)
        v = (p[0] - c.plaza[0], p[1] - c.plaza[1])
        L = math.hypot(*v) or 1.0
        return (p[0] + v[0] / L * 60.0, p[1] + v[1] / L * 60.0)

    def wall_straight_len(self, p):
        """Z13a: length in metres of the straight wall section that contains the wall point p (pieces in line within
        SIEGE_WALL_STRAIGHT_TOL_M and within 15 degrees, chained without a gap > 2 m). None without wall segments."""
        segs = getattr(self.city, "wall_segs", None) or []
        best = None
        for a, b in segs:
            dx, dz = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dz * dz
            if L2 <= 0:
                continue
            k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
            d = math.hypot(p[0] - (a[0] + k * dx), p[1] - (a[1] + k * dz))
            if best is None or d < best[0]:
                best = (d, a, b)
        if best is None:
            return None
        _d, a0, b0 = best
        L0 = math.hypot(b0[0] - a0[0], b0[1] - a0[1])
        ux, uz = (b0[0] - a0[0]) / L0, (b0[1] - a0[1]) / L0
        iv = []
        for a, b in segs:
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            if L <= 0 or abs((dx * ux + dz * uz) / L) < 0.966:
                continue
            if any(abs((q[0] - a0[0]) * -uz + (q[1] - a0[1]) * ux) > SIEGE_WALL_STRAIGHT_TOL_M for q in (a, b)):
                continue
            ta = (a[0] - a0[0]) * ux + (a[1] - a0[1]) * uz
            tb = (b[0] - a0[0]) * ux + (b[1] - a0[1]) * uz
            iv.append((min(ta, tb), max(ta, tb)))
        t_p = (p[0] - a0[0]) * ux + (p[1] - a0[1]) * uz
        lo = hi = t_p
        changed = True
        while changed:
            changed = False
            for ta, tb in iv:
                if ta <= hi + 2.0 and tb >= lo - 2.0 and (ta < lo or tb > hi):
                    lo, hi = min(lo, ta), max(hi, tb)
                    changed = True
        return max(hi - lo, 0.0)

    def wall_width(self, u, home, ranks):
        """Z13a: order width for a unit on the wall: men / ranks metres (1 m per man), at least SIEGE_WALL_WIDTH_MIN, at most
        the straight wall section at home."""
        w = max(SIEGE_WALL_WIDTH_MIN, u["men"] / float(max(1, ranks)) * SIEGE_WALL_M_PER_MAN)
        cap = self.wall_straight_len(home)
        if cap is not None and cap > 0:
            w = min(w, max(cap, SIEGE_WALL_WIDTH_MIN))
        return round(w, 1)

    def wall_unit_width(self, uid, u, home, now):
        """Z13a: width for the march or hold order of a unit on its wall place, or None (bridge keeps the unit's width)."""
        if not SIEGE_WALL_WIDTH_ON:
            return None
        ms = is_missile(self.eff_role(u))
        w = self.wall_width(u, home, SIEGE_WALL_RANKS_MISSILE if ms else SIEGE_WALL_RANKS_INF)
        if self.dock_probe and self.dock_probe_t0 is not None and now - self.dock_probe_t0 < SIEGE_DOCK_PROBE_NORMAL_S:
            w = None
        if self.width_note.get(uid) != w:
            self.width_note[uid] = w
            self.log("Wall width: %s %s at (%.0f, %.0f): %s" % (
                uid, "missiles" if ms else "infantry", home[0], home[1],
                "normal (probe, bridge width)" if w is None else "%.0f m (%d men)" % (w, u["men"])))
        return w

    def dock_probe_step(self, st):
        """Z13a: probe of game test G13 while twai_dockprobe_an.txt exists: all wall units keep their normal width for
        SIEGE_DOCK_PROBE_NORMAL_S, then get the long width; an infantry unit that stands on the wall joins the wall units."""
        if not SIEGE_DOCK_PROBE_ON:
            return   # Z13y: retired (G13u: the marker of 06.11. was still in the game folder and re-added routing units)
        now = st["tick"]
        on = bool(self.dock_probe_path) and now % 5 == 0 and os.path.exists(self.dock_probe_path)
        if self.dock_probe_path and now % 5 == 0:
            if on and not self.dock_probe:
                self.dock_probe_t0 = now
                self.log("Dock probe ON: wall units keep the normal width for %d s, then the long width" % SIEGE_DOCK_PROBE_NORMAL_S)
            elif not on and self.dock_probe:
                self.log("Dock probe OFF")
                self.dock_probe_t0 = None
            self.dock_probe = on
        if not self.dock_probe:
            return
        if self.dock_probe_inf is None or self.siege_roles.get(self.dock_probe_inf, ("",))[0] != "wall":
            for uid, u in st["by_id"].items():
                if u["side"] != "A" or u["kind"] == "ship" or u["men"] <= 0 or self.is_general(u):
                    continue
                r = self.eff_role(u)
                if is_missile(r) or is_cav(r) or r in ("elephant", "chariot", "artillery", "ship"):
                    continue
                if self.siege_roles.get(uid, ("",))[0] == "wall" or not self.own_on_wall(u):
                    continue   # (a unit on the wall that was made a block or reserve is taken over: the probe is explicit)
                self.siege_roles[uid] = ("wall", None)
                self.siege_home[uid] = pos(u)
                self.dock_probe_inf = uid
                self.log("Dock probe: infantry %s stands on the wall at (%.0f, %.0f), joins the wall units" % (uid, u["x"], u["z"]))
                break

    def foe_in(self, e):
        """Enemy on the wall or inside the wall: the defence fights only these."""
        c = self.city
        if self.foe_on_wall(e):
            return True
        if self.elevated(e) is not None:
            return c.is_inside(e["x"], e["z"]) is True
        return c.is_inside(e["x"], e["z"]) is True and c.wall_dist(e["x"], e["z"]) > SIEGE_FOE_ON_WALL_M

    def outside_sure(self, x, z):
        """Z13z5: outside the ring on a walkable cell (is_inside also says False on big house blocks inside the city, e.g.
        (-60, 40) in greek_port_a); without the grid as is_inside."""
        c = self.city
        if c.is_inside(x, z) is not False:
            return False
        try:
            import twai_stadt as _S
            cc, r = c._cell(*_S.to_map(x, z))
            return bool(c.free[r, cc]) and not bool(c.inside[r, cc])
        except Exception:  # noqa
            return True

    def outside_point(self, x, z):
        """Point in front of the city (not inside and not on the wall)."""
        c = self.city
        return c.is_inside(x, z) is False and c.wall_dist(x, z) > SIEGE_OWN_ON_WALL_M

    def own_on_wall(self, u):
        h = self.elevated(u)
        if h is not None:
            return h
        # Z13z6 (record 09.11. 08:47: at the game's first battle tick every own unit stood near a wall, so no ground sample
        # was near; A1.12 stood on the wall at a corner 9 m from line 28 and counted as below): near a wall line the low
        # quarter of all ground samples on the map gives the ground
        a = u.get("alt")
        if a is not None and self.ground_pts and self.city.wall_dist(u["x"], u["z"]) <= SIEGE_OWN_WALL_FAR_M:
            ys = sorted(p[2] for p in self.ground_pts)
            return (a - ys[len(ys) // 4]) >= SIEGE_WALL_HEIGHT_M
        return self.city.wall_dist(u["x"], u["z"]) <= SIEGE_OWN_ON_WALL_M

    def unit_range(self, u):
        """Reach of a unit on the wall: missile range for missiles, short for infantry."""
        if is_missile(self.eff_role(u)):
            return (self.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or 120
        return SIEGE_WALL_MELEE_M

    # --- places for missiles below: at the square, away from gates and from the paths gate -> square
    def shooter_cells(self):
        """Walkable inside points near the square, at least SIEGE_GATE_NO_M from every gate and SIEGE_ROUTE_OFF_M from
        every path gate -> square (the last 20 m before the square do not count: all paths end there)."""
        c = self.city
        if self._shoot_cache and self._shoot_cache[0] == id(c):
            return self._shoot_cache[1]
        px, pz = c.plaza
        paths = []
        for g in c.gates:
            pts = self.gate_route(g)
            L = self.route_len(pts)
            paths.append([self.along(pts, i * 4.0) for i in range(int(max(0.0, L - 20.0) / 4.0) + 1)])
        cells = []
        for relax in (1.0, 0.5):
            for ix in range(-14, 15):
                for iz in range(-14, 15):
                    p = (px + ix * 10.0, pz + iz * 10.0)
                    if not self.city_cell_ok(*p) or c.wall_dist(*p) < 12.0:
                        continue
                    if any(dist(p, g["pos"]) < SIEGE_GATE_NO_M for g in c.gates):
                        continue
                    if any(min(dist(p, q) for q in pts) < SIEGE_ROUTE_OFF_M * relax for pts in paths if pts):
                        continue
                    cells.append(p)
            if cells:
                break
        cells.sort(key=lambda p: dist(p, (px, pz)))
        self._shoot_cache = (id(c), cells)
        return cells

    def wait_spot(self, uid):
        """Fixed waiting place for a missile unit below: next free cell near the square (14 m between units)."""
        sp = self.shooter_wait.get(uid)
        if sp:
            return sp
        taken = list(self.shooter_wait.values())
        for p in self.shooter_cells():
            if all(dist(p, q) >= 14.0 for q in taken):
                self.shooter_wait[uid] = p
                return p
        sp = tuple(self.city.plaza)
        self.shooter_wait[uid] = sp
        return sp

    def down_spot(self, u, foes, rng):
        """Place for missiles that must leave the wall: inside, at least SIEGE_FOE_MIN_M from every enemy, still within
        range of the nearest enemy, never at a gate. The one nearest to the unit wins."""
        cells = self.shooter_cells()

        def dmin(p):
            return min(dist(p, pos(e)) for e in foes)
        good = [p for p in cells if foes and SIEGE_FOE_MIN_M <= dmin(p) <= SIEGE_IN_RANGE_K * rng]
        if good:
            return min(good, key=lambda p: dist(p, pos(u)))
        far = [p for p in cells if foes and dmin(p) >= SIEGE_FOE_MIN_M]
        if far:
            return min(far, key=dmin)
        return self.wait_spot(u["id"])

    def gate_route(self, g):
        """Path inside from the gate to the square as a point list (game coordinates)."""
        r = g.get("route") or {}
        return [tuple(g["pos"])] + [tuple(p) for p in (r.get("via") or [])] + [tuple(self.city.plaza)]

    @staticmethod
    def along(pts, d):
        """Point d metres along the polyline."""
        for a, b in zip(pts, pts[1:]):
            L = dist(a, b)
            if d <= L and L > 0:
                k = d / L
                return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            d -= L
        return pts[-1]

    def route_len(self, pts):
        return sum(dist(a, b) for a, b in zip(pts, pts[1:]))

    def inner_spot(self, g, d):
        """Walkable point inside on the path from the gate to the square, at least d metres from the gate, facing the gate."""
        pts = self.gate_route(g)
        L = self.route_len(pts)
        k = d
        while k < L:
            p = self.along(pts, k)
            if self.city_cell_ok(*p):
                return p
            k += 4.0
        return tuple(self.city.plaza)

    def inside_spot_near(self, u, min_wall=20.0):
        """Point inside, on the path from the position to the square, at least min_wall metres from the wall."""
        c = self.city
        a, b = pos(u), tuple(c.plaza)
        L = dist(a, b)
        k = 8.0
        while k < L:
            p = (a[0] + (b[0] - a[0]) * k / L, a[1] + (b[1] - a[1]) * k / L)
            if self.city_cell_ok(*p) and c.wall_dist(*p) >= min_wall:
                return p
            k += 4.0
        return b

    def foot_spot(self, wp):
        """Walkable point inside at the foot of the wall below the wall point wp (towards the square, 10 to 30 m from the
        wall line). Infantry waits here: a move order to a point on the wall line did not move a unit from the ground (Z1b)."""
        c = self.city
        a, b = tuple(wp), tuple(c.plaza)
        L = dist(a, b)
        k = 6.0
        while k < min(L, 60.0):
            p = (a[0] + (b[0] - a[0]) * k / L, a[1] + (b[1] - a[1]) * k / L)
            if self.city_cell_ok(*p) and c.wall_dist(*p) >= 10.0:
                return p
            k += 3.0
        return self.inside_spot_near({"x": wp[0], "z": wp[1]}, 10.0)

    def wall_stuck(self, uid, d, now):
        """True when a wall unit has got no closer than 5 m to its place for SIEGE_WALL_SETTLE_S (safe end by time)."""
        b = self.wall_track.get(uid)
        if b is None or d < b[0] - 5.0:
            self.wall_track[uid] = (d, now)
            return False
        return now - b[1] >= SIEGE_WALL_SETTLE_S

    def known_foes(self, foes, now):
        """Visible enemies plus last seen ones (position from back then) so that a block does not drop just because
        the enemy is out of sight behind the wall."""
        for e in foes:
            self.last_seen[e["id"]] = (e["x"], e["z"], now)
            self.foe_rec[e["id"]] = e
        vis = {e["id"] for e in foes}
        return [{"id": k, "x": v[0], "z": v[1], **{f: self.foe_rec[k].get(f) for f in ("type", "kind", "general")
                                                   if k in self.foe_rec}}
                for k, v in self.last_seen.items() if k not in vis and now - v[2] <= SIEGE_SEEN_S] + list(foes)

    def gate_threat(self, foes):
        """Gates by threat: nearest enemy (also last seen out of sight) first."""
        c = self.city
        known = foes or []
        if not known:
            return list(c.gates)
        return sorted(c.gates, key=lambda g: min(dist(g["pos"], pos(e)) for e in known))

    def hot_gates(self, known):
        """Gates that need a block (owner 19:00: not at every gate, only where the opponent is nearest).
        Without a known enemy all gates. With tolerance so that the block does not oscillate."""
        c = self.city
        if not known:
            return {g["name"] for g in c.gates}
        dmin = {g["name"]: min(dist(g["pos"], pos(e)) for e in known) for g in c.gates}
        best = min(dmin.values())
        hot = set()
        for name, d in dmin.items():
            hyst = SIEGE_GATE_HYST_M if name in self.gates_hot else 0.0
            if d <= best + SIEGE_GATE_EXTRA_M + hyst or d <= SIEGE_GATE_CLOSE_M + hyst:
                hot.add(name)
        if hot != self.gates_hot:
            self.log("Siege: threatened gates %s (nearest enemy %s)" % (
                ", ".join(sorted(hot)), ", ".join("%s %d m" % (n, dmin[n]) for n in sorted(dmin))))
        self.gates_hot = hot
        return hot

    # --- check the city map and choose the map size (owner 18:15 and 19:00: settlements grow and look different
    # afterwards, mostly larger; the same template has the sizes small, medium, large)
    @staticmethod
    def _in_poly(x, y, poly):
        n, ins = len(poly), False
        j = n - 1
        for i in range(n):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi:
                ins = not ins
            j = i
        return ins

    @staticmethod
    def _poly_dist(x, y, poly):
        best = 1e9
        for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
            dx, dy = bx - ax, by - ay
            L = dx * dx + dy * dy
            k = 0.0 if L == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L))
            best = min(best, math.hypot(x - ax - k * dx, y - ay - k * dy))
        return best

    def city_fit(self, m, mine, theirs):
        """How well does city model m fit the deployment? (points, share_defenders_inside, share_in_zone or None).
        Defenders inside or on the wall, all units in the deployment zone of their side (the game allows
        deployment only there), missiles on the wall line as a bonus."""
        ins = sum(1 for u in mine if m.is_inside(u["x"], u["z"]) is True or m.wall_dist(u["x"], u["z"]) <= SIEGE_OWN_ON_WALL_M)
        d_in = ins / float(len(mine))
        zones = getattr(m.city, "deploy", None) or {}
        zone = None
        if len(zones) >= 2:
            pmx, pmy = self._to_map(*m.plaza)
            dz = [al for al, ps in zones.items() if any(self._in_poly(pmx, pmy, q) for q in ps)]
            if len(dz) == 1:
                dal = dz[0]
                oal = [al for al in zones if al != dal]

                def ok(u, als):
                    mx, my = self._to_map(u["x"], u["z"])
                    return any(self._in_poly(mx, my, q) or self._poly_dist(mx, my, q) <= SIEGE_ZONE_TOL
                               for al in als for q in zones[al])
                allu = [(u, [dal]) for u in mine] + [(u, oal) for u in theirs]
                zone = sum(1 for u, als in allu if ok(u, als)) / float(len(allu))
        miss = [u for u in mine if is_missile(self.db.role_of(u)) and not is_cav(self.db.role_of(u))]
        wall = (sum(1 for u in miss if m.wall_dist(u["x"], u["z"]) <= SIEGE_OWN_ON_WALL_M) / float(len(miss))) if miss else 0.0
        # Square: the game AI almost always places someone at the main square. Important when the larger city contains the
        # smaller one (Brundisium: medium = small plus east district with its own square, same three gates).
        pr = max(40.0, getattr(m, "plaza_r", 0) + 20.0)
        plaza = 1.0 if any(dist(pos(u), m.plaza) <= pr for u in mine) else 0.0
        return d_in + (zone if zone is not None else d_in) + 0.5 * wall + 0.5 * plaza, d_in, zone

    def city_sizes(self, c):
        """Other sizes of the same template as CityModel (only those that exist)."""
        out = []
        try:
            import twai_stadt
            for tile, size in twai_stadt.all_cities(c.karten):
                if tile == c.tile and size != c.size:
                    try:
                        out.append(twai_stadt.CityModel.get(c.karten, tile, size))
                    except Exception as e:  # noqa
                        self.log("City map %s %s not readable: %s" % (tile, size, e))
        except Exception as e:  # noqa
            self.log("other sizes cannot be checked: %s" % e)
        return out

    def check_city(self, st):
        """Check the city map against the deployment. If it came from the remembered region or does not fit, the
        other sizes of the same settlement are checked too and the best one is taken. If none fits, the map is
        discarded (no siege mode, note to Claude)."""
        c = self.city
        if c is None or self.city_ok is not None or getattr(c, "inside", None) is None or not self.battle:
            return
        side = "A" if self.battle.get("ai") == "defender" else ("E" if self.battle.get("ai") == "attacker" else None)
        if side is None:
            return
        us = [u for u in st["units"] if u["side"] == side and u["kind"] != "ship" and u["men"] > 0]
        them = [u for u in st["units"] if u["side"] != side and u["kind"] != "ship" and u["men"] > 0]
        if len(us) < 2:
            return
        xs, zs = [u["x"] for u in us], [u["z"] for u in us]
        if max(xs) - min(xs) < 20 and max(zs) - min(zs) < 20:
            return            # placeholder before the deployment
        good = lambda f: f[1] >= SIEGE_CITY_INSIDE_MIN and (f[2] is None or f[2] >= SIEGE_CITY_INSIDE_MIN)
        fit = self.city_fit(c, us, them)
        cands = [(fit, c)]
        if getattr(c, "source", None) == "region" or not good(fit):
            cands += [(self.city_fit(m, us, them), m) for m in self.city_sizes(c)]
        for f, m in cands:
            self.log("City map %s %s: points %.2f, defenders inside %.0f %%, in zone %s" % (
                getattr(m, "tile", "?"), getattr(m, "size", "?"), f[0], 100 * f[1],
                "?" if f[2] is None else "%.0f %%" % (100 * f[2])))
        ok = [(f, m) for f, m in cands if good(f)]
        if ok:
            f, m = max(ok, key=lambda fm: fm[0][0] + (0.05 if fm[1] is c else 0.0))
            self.city_ok = True
            if m is not c:
                self.log("City map changed: %s %s instead of %s %s (settlement grown?)" % (
                    m.tile, m.size, c.tile, c.size))
                self.city, self.place_fn = m, m.place_of
                try:
                    self.map_bounds = m.bounds
                except Exception:  # noqa
                    pass
                try:
                    self.city_note = m.text()
                except Exception:  # noqa
                    self.city_note = None
                self.ask("City map changed (%s instead of %s, the settlement has grown): gates, square and places "
                         "now follow the new map" % (m.size, c.size))
                if self.on_city_change:
                    try:
                        self.on_city_change(m)
                    except Exception as e:  # noqa
                        self.log("Region not remembered again: %s" % e)
            return
        self.city_ok = False
        self.log("City map %s discarded: only %.0f %% of the defenders stand in it (outdated map?)" % (
            getattr(c, "tile", "?"), 100 * fit[1]))
        self.city, self.place_fn = None, None
        self.ask("City map discarded, it does not fit the deployment (perhaps after the settlement was expanded): "
                 "gates, square and places of the last city map do not apply")

    def is_cav_unit(self, u):
        r = self.db.role_of(u)
        return is_cav(r) or r in ("elephant", "chariot") or u.get("kind") == "cav"

    def power(self, u):
        """Rough combat strength: recruitment cost times remaining share of the men (in Rome 2 the cost combines
        values, mass and elephants). Without cost from attack, defence and charge."""
        if STR.STR1_ON and STR.STR1_GLOBAL_ON:   # STR1 (owner 07.12.): stats x men x fatigue x morale, cost only as fallback
            return STR.unit_value(self, u)
        d = self.db.get(u["type"])
        full = max(1, self.init_men.get(u["id"], 0), d.get("men") or 0)
        share = min(1.0, u["men"] / float(full))
        if d.get("cost"):
            return d["cost"] * share
        return 10.0 * (d.get("melee_attack", 10) + d.get("melee_defence", 10) + 0.5 * d.get("charge", 10)) * share

    def cav_balance(self, st):
        """(own cavalry strength without general, enemy with general, number of enemy cavalry). Enemies also out of sight."""
        es = [e for e in VI.units(self, st) if e["side"] == "E" and e["kind"] != "ship" and self.alive(e) and self.is_cav_unit(e)]
        mine = [u for u in self.own(st) if self.is_cav_unit(u) and not self.is_general(u)]
        return sum(self.power(u) for u in mine), sum(self.power(e) for e in es), len(es)

    def enemy_cav(self, st):
        """(number of enemy cavalry units, sally of the cavalry forbidden yes/no)."""
        own_p, foe_p, n = self.cav_balance(st)
        return n, (n > 0 and own_p < SIEGE_SALLY_CAV_RATIO * foe_p)

    def sally_check(self, u, st):
        """None if u may go out on directive, otherwise the reason (owner 18:15 and 19:00)."""
        own_p, foe_p, n = self.cav_balance(st)
        uid = u["id"]
        role = self.eff_role(u)
        if self.is_general(u):
            return "the general stays in the city"
        cav = is_cav(role) or role in ("elephant", "chariot")
        if n > 0:
            if not cav:
                return "the enemy has cavalry (%d units), only cavalry may go out" % n
            if own_p < SIEGE_SALLY_CAV_RATIO * foe_p:
                return ("own cavalry too weak (strength %.0f against %.0f, %.1f times needed), all stay in the "
                        "city" % (own_p, foe_p, SIEGE_SALLY_CAV_RATIO))
            return None
        if cav:
            return None
        if self.siege_roles.get(uid, ("",))[0] == "wall":
            return "missiles on the wall stay there"
        out = [x for x in self.own(st) if x["id"] != uid and (x["id"] in self.sally
                                                              or self.outside_point(x["x"], x["z"]))]
        if is_missile(role):
            k = sum(1 for x in out if is_missile(self.eff_role(x)) and not is_cav(self.eff_role(x)))
            return None if k < SIEGE_SALLY_MISSILE else "already %d missile units outside" % k
        k = sum(1 for x in out if not is_missile(self.eff_role(x)) and not is_cav(self.eff_role(x)))
        return None if k < SIEGE_SALLY_INF else "already %d infantry units outside" % k

    def sally_avoid(self, st, u, t, foes, g):
        """Cavalry in a sally: distance to free enemy infantry (owner 19:00). If one other than the target comes closer
        than SIEGE_SALLY_AVOID_M, the unit rides away from it and attacks again afterwards (hit and run)."""
        if not (is_cav(self.eff_role(u)) and self.outside_point(u["x"], u["z"])):
            return g
        own = [a for a in self.own(st) if a["id"] != u["id"]]
        near = [e for e in foes if e["id"] != t["id"] and not self.is_cav_unit(e)
                and dist(pos(e), pos(u)) < SIEGE_SALLY_AVOID_M and not self.contacts(e, own)]
        if not near:
            return g
        e = min(near, key=lambda f: dist(pos(f), pos(u)))
        away = norm(u["x"] - e["x"], u["z"] - e["z"])
        gate = min(self.city.gates, key=lambda q: dist(q["pos"], pos(u)))
        home = gate.get("outside") or gate["pos"]
        to_home = norm(home[0] - u["x"], home[1] - u["z"])
        v = norm(away[0] * 0.7 + to_home[0] * 0.3, away[1] * 0.7 + to_home[1] * 0.3)
        p = (u["x"] + v[0] * SIEGE_SALLY_BACK_M, u["z"] + v[1] * SIEGE_SALLY_BACK_M)
        if self.map_bounds:
            x0, x1, z0, z1 = self.map_bounds
            p = (max(x0 + 20, min(x1 - 20, p[0])), max(z0 + 20, min(z1 - 20, p[1])))
        self.notes[u["id"]] = "Sally: evades %s, then attacks %s again" % (e["id"], t["id"])
        return {"name": g["name"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": True}

    def sally_text(self, st):
        """One line for Claude: what is currently allowed in a sally."""
        if SD.SD1_ON:   # CR1: with SD1 the briefing offers only what W1/W1a/W2 let out (owner 19.11.)
            return ("SALLY: nobody leaves the town (W1, W2): foot never steps outside and every unit outside is brought "
                    "back in, also on your directive. Only cavalry may ride out to hunt the enemy general, when no free "
                    "enemy is within %.0f m of him or the riders are stronger than %.1f times him and those helpers; "
                    "the engine starts such a hunt itself." % (SD.SD1_HELP_M, SD.SD1_HUNT_RATIO))
        own_p, foe_p, n = self.cav_balance(st)
        if n == 0:
            return ("SALLY: the enemy has no cavalry, on your directive up to %d missile units (not from the "
                    "wall), %d infantry units and the cavalry may go out." % (SIEGE_SALLY_MISSILE, SIEGE_SALLY_INF))
        ok = own_p >= SIEGE_SALLY_CAV_RATIO * foe_p
        return ("SALLY: cavalry strength own %.0f against enemy %.0f (%d units, ratio %.1f, %.1f needed): %s"
                % (own_p, foe_p, n, own_p / foe_p if foe_p else 0.0, SIEGE_SALLY_CAV_RATIO,
                   "your cavalry may go out on directive, first the enemy cavalry, distance to the infantry, hit and "
                   "run; foot troops stay inside." if ok else "all stay in the city, the cavalry too."))

    def siege_assign(self, st, foes):
        """Roles in the siege (fixed until units fall): wall, inner_missile, block, square, reserve, cav,
        artillery, general. If a gate lacks its block, a unit of the reserve moves up."""
        own = self.own(st)
        ids = {u["id"] for u in own}
        sr = self.siege_roles
        if getattr(self, "siege_t0", None) is None:
            self.siege_t0 = st["tick"]   # Z13z6: first siege tick (the game's deployment is in place)
        for uid in list(sr):
            if uid not in ids:
                self.log("Siege: %s drops out (%s)" % (uid, sr[uid][0]))
                if sr[uid][0] == "wall":
                    self.wall_broke += 1      # Z13z9: for the "walls lost" test
                if self.fb is not None:
                    self.fb["line_broke"] = self.fb.get("line_broke", 0) + 1   # Z13z9: a line unit broke
                if sr[uid][0] == "wall" and uid in self.wall_def:
                    # Z13z8: where defenders broke on the wall (G13w7: six foot units fed in one by one at the West wall)
                    self.wall_lost.append((self.wall_def[uid][0], st["tick"]))
                sr.pop(uid)
        for u in own:
            if u["id"] in sr:
                continue
            role = self.eff_role(u)
            if self.is_general(u):
                sr[u["id"]] = ("general", None)
            elif is_cav(role) or role in ("elephant", "chariot"):
                sr[u["id"]] = ("cav", None)
            elif role == "artillery":
                sr[u["id"]] = ("artillery", None)
            elif is_missile(role) and self.wall_mode() == "game":
                sr[u["id"]] = ("game_ai", None)      # Z13s: wall mode "game", the game AI leads every missile unit
            elif is_missile(role):
                dh = self.deploy_homes.pop(u["id"], None)
                if self.own_on_wall(u):
                    sr[u["id"]] = ("wall", None)
                    self.siege_home[u["id"]] = self.wall_point(*pos(u)) or pos(u)   # Z13u: on the walkway line
                    if dh is None and st["tick"] - self.siege_t0 <= 10:
                        self.game_wall[u["id"]] = tuple(self.siege_home[u["id"]])   # Z13z6: put there by the game
                elif dh is not None and self.zone_ok() and dist(pos(u), dh) < SIEGE_DEPLOY_HOME_M:
                    # Z26a: teleported to the stair foot below its wall place in the deployment: up onto exactly that place
                    sr[u["id"]] = ("wall", None)
                    self.siege_home[u["id"]] = tuple(dh)
                    self.log("Siege: missiles %s go up onto their deployment wall place at (%.0f, %.0f) (occupy_zone)" % (
                        u["id"], dh[0], dh[1]))
                else:
                    sr[u["id"]] = ("inner_missile", None)
            else:
                sr[u["id"]] = ("reserve", None)
        known = self.known_foes(foes, st["tick"])
        self.ladder_foes = [e for e in foes if self.foe_at_ladder(e)]
        # Gates are threatened where enemy foot (and siege engines) is, not where one cavalry unit or the general rides
        # (game test 22:42: the South block stood because of E1.1 and E1.6, the army came to the West gate).
        threat = [e for e in known if self.foe_is_foot(e) or self.foe_role(e) == "artillery"] or known
        gates = self.gate_threat(threat)
        hot = self.hot_gates(threat)
        need = self.block_gates(st, known, hot)
        for uid, (r, gname) in list(sr.items()):
            if r == "block" and gname not in need:
                sr[uid] = ("reserve", None)
                self.log("Siege: %s gives up the block at %s (%s), goes into the reserve" % (
                    uid, gname, "gate not threatened" if gname not in hot else
                    "no ram and no enemy at this gate, the attack comes elsewhere"))
        blocked = {g for r, g in sr.values() if r == "block"}

        def strength(u):
            d = self.db.get(u["type"])
            return d.get("melee_defence", 8) + UnitDB.armour_ref(d, 20) / 5.0   # armour and defence only (Z18d: ref scale)

        def fighter(u):
            """Blocks are held by melee infantry only: never missiles, cavalry, artillery, the general."""
            r = self.eff_role(u)
            return not (self.is_general(u) or is_cav(r) or is_missile(r) or r in ("elephant", "chariot", "artillery", "ship"))

        def phalanx(u):
            return is_spear(self.db.get(u["type"]), self.db.role_of(u)) or any(
                k in PHALANX for k in (self.db.get(u["type"]).get("active_abilities") or []))

        for g in gates:
            if g["name"] in blocked or g["name"] not in need:
                continue
            pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "reserve" and uid in st["by_id"]]
            pool = [u for u in pool if fighter(u)]
            pool = CW.free(self, st, pool, g["pos"])   # SG1 fix: no gate pull of a unit with a ground enemy at hand
            if not pool:
                break
            # first phalanx, pike and spear, then the other melee infantry by armour and defence; without any heavy
            # fighter the strongest melee unit takes the block
            spot = self.block_spot(g)[0]
            best = CW.gate_holder(self, pool, spot, strength) or \
                max(pool, key=lambda u: (1 if phalanx(u) else 0, strength(u) * 10 - dist(pos(u), spot) / 20.0))   # SG1 city.4
            sr[best["id"]] = ("block", g["name"])
            self.log("Siege: %s blocks %s inside (%s)" % (best["id"], g["name"], self.block_need.get(g["name"], "threatened")))
        # Wall defenders: heavy infantry goes up to meet the ladders (owner, game test 22:42: nobody went up on its own).
        lad = self.ladder_foes
        for uid, (wp, t0) in list(self.wall_def.items()):
            if sr.get(uid, ("",))[0] != "wall" or uid not in st["by_id"]:
                self.wall_def.pop(uid, None)
            elif any(dist(wp, pos(e)) < SIEGE_WALLDEF_KEEP_M for e in lad) or any(
                    dist(wp, th["dock"]) < SIEGE_WALLDEF_KEEP_M for th in self.dock_threats):
                self.wall_def[uid] = (wp, st["tick"])
            elif st["tick"] - t0 > SIEGE_WALLDEF_HOLD_S:
                sr[uid] = ("reserve", None)
                self.wall_def.pop(uid, None)
                self.siege_home.pop(uid, None)
                self.log("Siege: %s comes down from the wall (no ladder enemy near for %d s), goes into the reserve" % (
                    uid, SIEGE_WALLDEF_HOLD_S))
        clusters = []
        for e in lad:
            for cl in clusters:
                if dist(pos(e), cl["c"]) < 60.0:
                    cl["m"].append(e)
                    cl["c"] = centroid([pos(x) for x in cl["m"]])
                    break
            else:
                clusters.append({"c": pos(e), "m": [e]})
        for cl in sorted(clusters, key=lambda k: -len(k["m"])):
            wp = self.wall_point(*cl["c"])
            if wp is None or len(self.wall_def) >= SIEGE_WALLDEF_MAX:
                continue
            have = [w for w, _t in self.wall_def.values() if dist(w, wp) < 70.0]
            if len(have) >= (2 if len(cl["m"]) >= 3 else 1):
                continue
            pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "reserve" and uid in st["by_id"]]
            pool = [u for u in pool if fighter(u)]
            pool = CW.free(self, st, pool, wp)   # SG1 fix: nor up onto the wall
            if not pool and SIEGE_CHOKE_UP:
                # Z13z7: a passage holder goes up when nobody else is free (owner rule: phalanx on the wall or in the streets)
                pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "choke" and uid in st["by_id"]]
            if not self.wall_feed_ok(pool, wp, st):
                continue
            # no pikes on a narrow wall walk if there is anything else; then strong and near
            best = min(pool, key=lambda u: (100.0 if phalanx(u) else 0.0) + dist(pos(u), wp) / 10.0 - strength(u) * 2.0)
            sr[best["id"]] = ("wall", None)
            self.choke.pop(best["id"], None)
            self.siege_home[best["id"]] = wp
            self.siege_down.pop(best["id"], None)
            self.wall_def[best["id"]] = (wp, st["tick"])
            self.wall_up.pop(best["id"], None)
            self.log("Siege: %s goes up on the wall at (%.0f, %.0f) to meet the ladders (%d enemy foot units at the wall: %s)" % (
                best["id"], wp[0], wp[1], len(cl["m"]), ", ".join(x["id"] for x in cl["m"])))
        self.dock_assign(st, sr, fighter, phalanx, strength)
        self.choke_assign(st, sr, fighter, phalanx, hot)
        # Z13y (owner G13u: general, archers and a phalanx stood idle at the square far from the fight): the square
        # gets its own unit only while enemies are inside on the ground near it; otherwise everybody stays near the fight
        ground_in = [e for e in known if self.foe_in(e) and not self.foe_on_wall(e)]
        want_sq = any(dist(pos(e), self.city.plaza) < SIEGE_SQUARE_FOE_M for e in ground_in)
        have_sq = [uid for uid, (r, _g) in sr.items() if r == "square"]
        if want_sq and not have_sq:
            pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "reserve" and uid in st["by_id"]]
            if len(pool) >= 2:
                best = min(pool, key=lambda u: dist(pos(u), self.city.plaza))
                sr[best["id"]] = ("square", None)
                self.log("Siege: %s holds the square (enemies in the city)" % best["id"])
        elif have_sq and not want_sq:
            for uid in have_sq:
                sr[uid] = ("reserve", None)
                self.log("Siege: %s leaves the square (no enemy in the city near it), goes into the reserve near the fight" % uid)
        return gates

    def choke_assign(self, st, sr, fighter, phalanx, hot):
        """Z13z7 (owner G13w6: "the phalanx partly stands around uselessly: either onto the wall or into the street
        chokepoints"): phalanx, pike and spear units of the reserve hold the narrowest passages of the game's street layout
        (CityModel.chokes: street edges 23 by kerb width, connection edges 27) on the way from each attack point (fight
        sector, else threatened gate) to the square: one unit per passage, at most SIEGE_CHOKE_MAX, the narrowest first,
        at least SIEGE_CHOKE_FROM_M from the attack point and never within SIEGE_CHOKE_GATE_M of a gate. A passage that
        lies on no attack path any more is given up after SIEGE_CHOKE_KEEP_S (the unit goes back into the reserve)."""
        c = self.city
        if not (SIEGE_CHOKE_ON and getattr(c, "streets", None)):
            return
        now = st["tick"]
        srcs = [tuple(m["pt"]) for m in self.fight_sectors(st)]
        if not srcs:
            srcs = [tuple(g["pos"]) for g in c.gates if g["name"] in (hot or ())]
        want = []
        for p in srcs:
            for ch in (CP.chokes(self, p, SIEGE_CHOKE_FROM_M, SIEGE_CHOKE_GATE_M) if CP.SB2_ON     # SB2: merge of the
                       else c.chokes(p, min_from_m=SIEGE_CHOKE_FROM_M)):                         # enemy's ways first
                if c.is_inside(*ch["pt"]) is not True:
                    continue
                if any(dist(ch["pt"], g["pos"]) < SIEGE_CHOKE_GATE_M for g in c.gates):
                    continue
                if any(w["id"] == ch["id"] for w in want):
                    continue
                want.append(ch)
                break      # the narrowest passage of this path
        want_ids = {w["id"] for w in want}
        for uid, job in list(self.choke.items()):
            if sr.get(uid, ("",))[0] != "choke" or uid not in st["by_id"]:
                self.choke.pop(uid, None)
                continue
            if job["id"] in want_ids or CW.choke_keep(self, st, uid, job):   # SG1 fix: enemies near, kept
                job["t"] = now
            elif now - job["t"] > SIEGE_CHOKE_KEEP_S:
                self.choke.pop(uid, None)
                sr[uid] = ("reserve", None)
                self.log("Siege: %s leaves the passage at (%.0f, %.0f) (no attack path through it for %d s), goes into the "
                         "reserve" % (uid, job["pt"][0], job["pt"][1], SIEGE_CHOKE_KEEP_S))
        held = {job["id"] for job in self.choke.values()}
        for ch in want:
            if ch["id"] in held or len(self.choke) >= SIEGE_CHOKE_MAX:
                continue
            pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "reserve" and uid in st["by_id"]]
            sg1 = CW.street_pool(self, st, sr, pool, fighter, ch["pt"])   # SG1 city.4: hoplites, spears, swords, pikes last
            pool = sg1 if sg1 is not None else [u for u in pool if fighter(u) and phalanx(u)]
            if not pool:
                break
            best = min(pool, key=lambda u: dist(pos(u), ch["pt"]))
            sr[best["id"]] = ("choke", "passage %d" % ch["id"])
            self.choke[best["id"]] = dict(ch, t=now)
            held.add(ch["id"])
            self.log("Siege: %s holds the narrow %s at (%.0f, %.0f) (%s wide) on the way to the square (game street layout, "
                     "owner: phalanx into the chokepoints)" % (
                         best["id"], "street" if ch["kind"] == "street" else "passage", ch["pt"][0], ch["pt"][1],
                         "%.0f m" % ch["width"] if ch["width"] is not None else "?"))

    def choke_group(self, u, inside_foes, take):
        """Z13z7: the group of a passage holder: fights ground enemies inside within SIEGE_CHOKE_REACT_M of the passage,
        else stands across it (width of the street, facing the attack side)."""
        uid = u["id"]
        job = self.choke[uid]
        pt = tuple(job["pt"])
        near = [e for e in inside_foes if not self.foe_on_wall(e) and dist(pos(e), pt) < SIEGE_CHOKE_REACT_M]
        near = CW.choke_targets(self, u, job, inside_foes, near)   # SG1 fix (3): rear only with a free front, else RG1
        if near:
            e = min(near, key=lambda f: dist(pos(f), pt))
            take(uid, e)
            self.notes[uid] = "holds the narrow street at (%.0f, %.0f), fights %s" % (pt[0], pt[1], e["id"])
            return {"name": "Choke %s" % uid, "units": [uid], "task": "attack", "target": e["id"], "run": False,
                    "on_target_lost": "halt"}
        w = job.get("width") or 20.0
        self.notes[uid] = "holds the narrow street at (%.0f, %.0f), %.0f m wide" % (pt[0], pt[1], w)
        return {"name": "Choke %s" % uid, "units": [uid], "task": "move", "to": list(pt), "shape": "free",
                "positions": [{"unit": uid, "x": pt[0], "z": pt[1]}], "face": list(CW.choke_face(self, job)),
                "width": max(12.0, min(40.0, w + 4.0)), "run": dist(pos(u), pt) > 60}

    def block_gates(self, st, known, hot):
        """Z13y: gates that need a block. Before the attack shows itself (no tower or ladder dock, ram or enemy on the
        wall yet): the hot gates (nearest enemy) as before. Then only gates with a ram coming, enemy foot at the gate, a
        broken gate with enemies near, or enemies inside near the gate; a reason holds SIEGE_GATE_KEEP_S (owner G13u:
        the phalanx at the quiet West gate stood there all battle while the rest of the army fought alone)."""
        now = st["tick"]
        sectors = self.fight_sectors(st)
        strict = CW.gate_strict(self, st, sectors)   # SG1 fix 08.12. (2): no precaution block once the attack showed
        if not sectors and not strict:
            self.block_need = {n: "nearest enemy" for n in hot}
            return set(hot)
        c = self.city
        need = {}
        for g in c.gates:
            nm = g["name"]
            gp = tuple(g["pos"])
            why = None
            # SG1 fix 08.12. (4): strict = only a ram; a tower whose projected point touched the gate kept the name
            ram = sorted(eid for eid, cg in self.carriers.items()
                         if cg.get("gate") == nm and (not strict or cg.get("kind") == "ram"))
            if ram:
                why = "%s %s heads for it" % (self.carriers[ram[0]].get("kind") or "engine", ram[0])
            if why is None:
                pts = [s["pt"] for s in sectors if not (s["kind"] == "ram" and s.get("gate") == nm)]
                foot = [e for e in known if self.foe_is_foot(e) and c.is_inside(e["x"], e["z"]) is not True
                        and not self.foe_on_wall(e) and dist(pos(e), gp) < (CW.SG1_GATE_FOOT_M if strict else SIEGE_GATE_FOOT_M)
                        and all(dist(pos(e), gp) < dist(pos(e), q) for q in pts)]
                if foot:
                    why = "enemy foot %s comes to the gate (%.0f m)" % (foot[0]["id"], dist(pos(foot[0]), gp))
            if why is None:
                b = (st.get("buildings") or {}).get(g.get("k"))
                if b and b.get("health") is not None and b["health"] <= SG.ATT_GATE_OPEN_HEALTH \
                        and any(dist(pos(e), gp) < 150.0 for e in known):
                    why = "gate broken"
            if why is None and strict:
                why = CW.gate_burning(self, st, g, now)   # SG1 fix 08.12. (5): health falling (fire, ram) = busy
            if why is None:
                ins = [e for e in known if self.foe_in(e) and not self.foe_on_wall(e) and dist(pos(e), gp) < SIEGE_GATE_INSIDE_M]
                if ins:
                    why = "enemy %s inside at the gate" % ins[0]["id"]
            if why is None:
                onw = [e for e in self.wall_foes_now if dist(pos(e), gp) < SIEGE_GATE_WALL_M]
                if onw:
                    why = "enemy %s on the wall %.0f m from the gate (could take it)" % (onw[0]["id"], dist(pos(onw[0]), gp))
            if why is not None:
                self.block_need_t[nm] = now
                need[nm] = why
            elif nm in self.block_need and now - self.block_need_t.get(nm, -999) <= SIEGE_GATE_KEEP_S:
                need[nm] = self.block_need[nm]
        if set(need) != set(self.block_need):
            self.log("Siege: blocks needed at %s (the attack comes at %s)" % (
                ", ".join("%s (%s)" % kv for kv in sorted(need.items())) or "no gate",
                ", ".join("%s (%.0f, %.0f)" % (s["kind"], s["pt"][0], s["pt"][1]) for s in sectors[:3])))
        self.block_need = need
        return set(need)

    def update_docks(self, st):
        """Z13u: tower and ladder docks from the carriers: dock point on the walkway, seconds until the first men stand on
        the deck (towers: SG.tower_eta). A dock stays SIEGE_DOCK_HOLD_S after its carrier was last seen (eta 0 then)."""
        now = st["tick"]
        for eid, g in self.carriers.items():
            if g["kind"] not in ("tower", "ladder"):
                self.dock_mem.pop(eid, None)   # now a ram (G13r: E1.6 looked like a tower while it was far out)
                continue
            e = st["by_id"].get(eid)
            if e is None:
                continue
            dock = self.wall_point(e["x"], e["z"])
            if dock is None:
                continue
            eta = g.get("eta")
            self.dock_mem[eid] = {"eid": eid, "kind": g["kind"], "dock": dock, "eta": eta, "t": now}
        out = []
        for eid, th in list(self.dock_mem.items()):
            if eid in self.carriers:
                out.append(th)
            elif now - th["t"] <= SIEGE_DOCK_HOLD_S:
                # Z13z8 (G13w7 13:06:35: the ladder carrier E1.13 dropped out of the carriers 200 m before the wall, its dock
                # stayed with "deck in about 0 s" and all wall missiles came down): a held dock counts only while its unit
                # is unseen or near the dock, and its ETA runs down from the last guess instead of jumping to 0
                e = st["by_id"].get(eid)
                if e is not None and e["men"] > 0 and e.get("visible") is not False \
                        and dist(pos(e), th["dock"]) > SIEGE_DOCK_FAR_M:
                    continue
                left = max(0.0, float(th["eta"] or 0.0) - (now - th["t"]))
                out.append(dict(th, eta=left))
            else:
                self.dock_mem.pop(eid)
        self.dock_threats = out

    def walls_lost(self, st, foes):
        """Z13z9 (SIEGE_FALLBACK_ON): sticky test "the walls are in the enemy's hands"."""
        if self.fb is not None:
            return True
        c = self.city
        sr = self.siege_roles
        n_wall = sum(1 for uid, (r, _g) in sr.items() if r == "wall")
        self.wall_peak = max(self.wall_peak, n_wall)
        foot_in = [e for e in foes if self.foe_is_foot(e) and (self.foe_in(e) or self.foe_on_wall(e))]
        ground_in = [e for e in foot_in if not self.foe_on_wall(e)]
        why = None
        need = max(SIEGE_FB_BROKE_MIN, int(math.ceil(SIEGE_FB_BROKE_K * max(1, self.wall_peak))))
        if self.wall_broke >= need and foot_in:
            why = "%d of the %d units on the wall broke, %d enemy foot units inside or on the wall" % (
                self.wall_broke, self.wall_peak, len(foot_in))
        else:
            broken = [g["name"] for g in c.gates
                      if ((st.get("buildings") or {}).get(g.get("k")) or {}).get("health") is not None
                      and st["buildings"][g["k"]]["health"] <= SG.ATT_GATE_OPEN_HEALTH]
            if broken and len(ground_in) >= SIEGE_FB_GATE_FOES:
                why = "%s broken and %d enemy foot units inside" % (", ".join(broken), len(ground_in))
        if why is not None and CW.on(CW.SG1_CHOKE_ON):   # SG1 city.7: no fall back while the first choke point holds
            why = CW.choke_falls(self, st, foes, why)
        if why is None:
            return False
        self.fb = {"line": None, "since": st["tick"], "rear": None, "rear_t": None, "n": 0, "why": why}
        self.log("Siege: the walls are lost (%s): the defence falls back street by street to the square, a rearguard "
                 "holds the enemy (owner rule)" % why)
        self.ask("Siege: walls lost, fall back street by street")
        return True

    def fallback_line(self, foes_in):
        """Z13z9: passage of the street layout to hold next: on the way from the enemy inside to the square, at least
        SIEGE_FB_AHEAD_M from every enemy inside, the one farthest from the square; None = the square."""
        c = self.city
        if not foes_in or not getattr(c, "nodes", None) or CW.to_square(self):   # SG1 city.7: walked round, the square
            return None
        fc = centroid(pos(e) for e in foes_in)
        near_sq = min(dist(pos(e), c.plaza) for e in foes_in)
        cands = [k for k in c.chokes(fc, min_from_m=SIEGE_FB_AHEAD_M)
                 if all(dist(k["pt"], pos(e)) >= SIEGE_FB_AHEAD_M for e in foes_in)
                 and 25.0 <= dist(k["pt"], c.plaza) < near_sq]
        if CP.SB2_ON:   # SB2: the line on the trunk where the enemy's ways merge (old choice without one)
            return CP.fallback_line(self, foes_in, cands, SIEGE_FB_AHEAD_M)
        if not cands:
            return None
        return max(cands, key=lambda k: dist(k["pt"], c.plaza))

    def fb_inside(self, p):
        """Z13z11 (SIEGE_FB_INSIDE): a fall back spot outside the walls (siege_filter would reject it every tick) is moved
        along the line to the square until it is a walkable cell inside."""
        c = self.city
        if not SIEGE_FB_INSIDE or c is None or not self.outside_point(*p):
            return p
        b = tuple(c.plaza)
        L = dist(p, b)
        k = 4.0
        while k < L:
            q = (p[0] + (b[0] - p[0]) * k / L, p[1] + (b[1] - p[1]) * k / L)
            if not self.outside_point(*q) and self.city_cell_ok(*q) and c.is_inside(*q) is True:
                return q
            k += 4.0
        return b

    def fallback_override(self, st, foes, groups, used):
        """Z13z9: once the walls are lost (walls_lost), every own land unit except the rearguard and units still in melee on
        the wall falls back to the current passage (fallback_line) or the square."""
        if not self.walls_lost(st, foes):
            return groups
        c, fb, now = self.city, self.fb, st["tick"]
        own = [u for u in self.own(st) if u.get("kind") != "ship"]
        if not own:
            return groups
        foes_in = [e for e in foes if self.foe_in(e) and not self.foe_on_wall(e)] or \
                  [e for e in foes if self.foe_in(e) or self.foe_on_wall(e)]
        line = fb["line"]
        lp = tuple(line["pt"]) if line else tuple(c.plaza)
        # next line: the enemy is at the line and a line unit broke, or the enemy is past it (closer to the square)
        nxt = line is None and fb["n"] == 0
        if line is not None and foes_in:
            at = [e for e in foes_in if dist(pos(e), lp) <= SIEGE_FB_HOLD_M]
            past = [e for e in foes_in if dist(pos(e), c.plaza) + 30.0 < dist(lp, c.plaza)]
            if ((at and fb.get("line_broke", 0) > fb.get("broke0", 0)) or past) and now - fb["since"] >= 10:
                nxt = True
        if nxt:
            new = self.fallback_line(foes_in)
            fb["n"] += 1
            fb["line"], fb["since"], fb["broke0"] = new, now, fb.get("line_broke", 0)
            lp = tuple(new["pt"]) if new else tuple(c.plaza)
            # the rearguard: a melee unit in contact (strongest), else the one nearest to the enemy
            mel = [u for u in own if not self.is_general(u) and not is_cav(self.eff_role(u))
                   and not is_missile(self.eff_role(u))]
            cont = [u for u in mel if foes_in and self.contacts(u, foes_in)]
            pick = None
            if cont:
                pick = max(cont, key=lambda u: u["men"])
            elif mel and foes_in:
                pick = min(mel, key=lambda u: min(dist(pos(u), pos(e)) for e in foes_in))
            fb["rear"], fb["rear_t"] = (pick["id"] if pick else None), now
            self.log("Siege: fall back to %s%s; rearguard %s holds the enemy %d s" % (
                ("the passage at (%.0f, %.0f), %.0f m wide" % (lp[0], lp[1], new["width"] or 0)) if new else "the square",
                " (line %d)" % fb["n"], fb["rear"] or "none", SIEGE_FB_REAR_S))
        rear = fb.get("rear")
        if rear and (rear not in st["by_id"] or not self.alive(st["by_id"][rear]) or now - fb["rear_t"] > SIEGE_FB_REAR_S):
            if rear in st["by_id"] and self.alive(st["by_id"][rear]):
                self.log("Siege: rearguard %s falls back too (%d s held)" % (rear, now - fb["rear_t"]))
            fb["rear"] = rear = None
        # facing: towards the enemy side of the passage
        face = tuple(line["face"]) if line else (centroid(pos(e) for e in foes_in) if foes_in else tuple(c.plaza))
        d = norm(face[0] - lp[0], face[1] - lp[1])
        if d == (0.0, 0.0):
            d = (0.0, 1.0)
        lat = (-d[1], d[0])
        half = max(8.0, 0.5 * float((line or {}).get("width") or 30.0))
        mine = {}
        melee, miss, back = [], [], []
        for u in own:
            uid = u["id"]
            if uid == rear:
                continue
            if CB.CTY1B_ON and CB.keeps(self, st, uid, groups):   # CTY1b: a lent reserve keeps its counter-attack
                continue
            if self.elevated(u) is True and foes and self.contacts(u, foes):
                continue                 # in melee on the wall: let it fight (a march order gets it hit in the back)
            r = self.eff_role(u)
            if self.is_general(u) or is_cav(r):
                back.append(u)
            elif is_missile(r):
                miss.append(u)
            else:
                melee.append(u)
        out = [g for g in groups]
        if SIEGE_BEHIND_BLOCK:
            # Z13z11f: missiles on the ground and the general right behind the fall back line (the plan of this tick)
            inside_now = [e for e in foes if self.foe_in(e)]
            bbp = self.bb_plan(st, inside_now, self.fight_sectors(st), [g for g in c.gates][:2])
            for u in list(miss) + list(back):
                uid = u["id"]
                if uid not in bbp:
                    continue
                spot, why = bbp[uid]
                mine[uid] = {"name": "Fall back %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                             "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}], "run": True,
                             "face": [lp[0] + d[0] * 100, lp[1] + d[1] * 100]}
                self.notes[uid] = why
            miss = [u for u in miss if u["id"] not in mine]
            back = [u for u in back if u["id"] not in mine]
        for k, u in enumerate(sorted(melee, key=lambda u: u["id"])):
            off = (k - (len(melee) - 1) / 2.0) * min(2 * half / max(1, len(melee)), 25.0)
            p = (lp[0] + lat[0] * off, lp[1] + lat[1] * off)
            mine[u["id"]] = {"name": "Fall back %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p),
                             "shape": "free", "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": True,
                             "face": [p[0] + d[0] * 100, p[1] + d[1] * 100],
                             "engage_within_m": SPR.engage(self, st, u, 25)}   # SPR1: a spear holds the line
            self.notes[u["id"]] = "falls back to %s, holds it" % ("the passage at (%.0f, %.0f)" % lp if line else "the square")
        for k, u in enumerate(sorted(miss, key=lambda u: u["id"])):
            rng = self.unit_range(u) or 120.0
            tg = [e for e in foes_in if dist(pos(e), pos(u)) <= SIEGE_IN_RANGE_K * rng
                  and dist(pos(u), lp) <= SIEGE_FB_MISSILE_BACK_M + 25.0]
            if tg:
                e = min(tg, key=lambda f: dist(pos(f), pos(u)))
                mine[u["id"]] = {"name": "Fall back %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                                 "on_target_lost": "halt"}
                self.notes[u["id"]] = "behind the line, shoots %s" % e["id"]
                continue
            off = (k - (len(miss) - 1) / 2.0) * 30.0
            p = (lp[0] - d[0] * SIEGE_FB_MISSILE_BACK_M + lat[0] * off, lp[1] - d[1] * SIEGE_FB_MISSILE_BACK_M + lat[1] * off)
            p = self.fb_inside(p)
            mine[u["id"]] = {"name": "Fall back %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p),
                             "shape": "free", "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": True,
                             "face": [lp[0] + d[0] * 100, lp[1] + d[1] * 100]}
            self.notes[u["id"]] = "falls back behind the line"
        for k, u in enumerate(sorted(back, key=lambda u: u["id"])):
            p = (lp[0] - d[0] * SIEGE_FB_CAV_BACK_M + lat[0] * (k - (len(back) - 1) / 2.0) * 30.0,
                 lp[1] - d[1] * SIEGE_FB_CAV_BACK_M + lat[1] * (k - (len(back) - 1) / 2.0) * 30.0)
            p = self.fb_inside(p)
            mine[u["id"]] = {"name": "Fall back %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p),
                             "shape": "free", "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": True,
                             "face": [lp[0] + d[0] * 100, lp[1] + d[1] * 100], "engage_within_m": 30}
            self.notes[u["id"]] = "behind the line"
        if rear and foes_in:
            ru = st["by_id"][rear]
            e = min(foes_in, key=lambda f: dist(pos(f), pos(ru)))
            mine[rear] = {"name": "Rearguard %s" % rear, "units": [rear], "task": "attack", "target": e["id"],
                          "on_target_lost": "nearest"}
            self.notes[rear] = "rearguard: holds %s while the others fall back" % e["id"]
        out = [dict(g, units=[x for x in g["units"] if x not in mine]) for g in out]
        out = [g for g in out if g["units"]] + list(mine.values())
        used |= set(mine)
        return out

    def wall_feed_ok(self, pool, wp, st):
        """Z13z8 (G13w7 defence: A1.8, A1.5, A1.6, A1.7, A1.2 and A1.4 went up to the West wall one after another and
        broke one after another; when the ram broke the West gate, nobody was left below to meet the flank): a unit of
        the reserve goes up to the wall only (1) while at least SIEGE_KEEP_BELOW other fighters stay in the reserve below,
        and (2) not where SIEGE_WALL_LOST_N own units already broke on the wall within SIEGE_WALL_LOST_M in the last
        SIEGE_WALL_LOST_S seconds (that wall is lost: the reserve holds the streets and the gate below)."""
        if not pool:
            return False
        if len(pool) <= SIEGE_KEEP_BELOW:
            return False
        lost = [p for p, t in self.wall_lost if st["tick"] - t <= SIEGE_WALL_LOST_S and dist(p, wp) < SIEGE_WALL_LOST_M]
        if len(lost) >= SIEGE_WALL_LOST_N:
            key = (round(wp[0] / 40.0), round(wp[1] / 40.0))
            if key not in self.wall_lost_told:
                self.wall_lost_told.add(key)
                self.log("Siege: no more foot up to the wall at (%.0f, %.0f): %d own units broke there already; the reserve "
                         "holds below (streets, gate)" % (wp[0], wp[1], len(lost)))
            return False
        return True

    def dock_assign(self, st, sr, fighter, phalanx, strength):
        """Z13u: infantry onto the walkway at a tower dock in time: when the deck ETA is at most its run to the dock plus
        SIEGE_STAIRS_S plus SIEGE_UP_MARGIN_S. First unit on the dock facing out, second beside it facing the dock."""
        self.update_docks(st)
        for th in sorted(self.dock_threats, key=lambda k: k["eta"] if k["eta"] is not None else 999):
            if th["eta"] is None or len(self.wall_def) >= SIEGE_WALLDEF_MAX:
                continue
            need = SIEGE_DOCK_UNITS if th["kind"] == "tower" else 1
            have = [uid for uid, (w, _t) in self.wall_def.items() if dist(w, th["dock"]) < 40.0]
            if len(have) >= need:
                continue
            pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "reserve" and uid in st["by_id"]]
            pool = [u for u in pool if fighter(u)]
            pool = CW.free(self, st, pool, th["dock"])   # SG1 fix: nor up onto the wall
            if not pool and SIEGE_CHOKE_UP:
                # Z13z7: a passage holder goes up when nobody else is free (owner rule: phalanx on the wall or in the streets)
                pool = [st["by_id"][uid] for uid, (r, _g) in sr.items() if r == "choke" and uid in st["by_id"]]
            if not self.wall_feed_ok(pool, th["dock"], st):
                continue
            best = min(pool, key=lambda u: (100.0 if phalanx(u) else 0.0) + dist(pos(u), th["dock"]) / 10.0 - strength(u) * 2.0)
            walk = SIEGE_PATH_K * dist(pos(best), th["dock"]) / SIEGE_RUN_MS   # Z13y: through the streets to the stairs
            if th["eta"] > walk + SIEGE_STAIRS_S + SIEGE_UP_MARGIN_S:
                continue
            if not have:
                wp, fp, what = th["dock"], None, "on the dock, facing out"
            else:
                taken = [self.siege_home[k] for k in have if k in self.siege_home]
                wp = SG.walk_offset(self.city, th["dock"], SIEGE_DOCK_FLANK_M, taken) or th["dock"]
                fp, what = th["dock"], "beside the dock, facing it"
            sr[best["id"]] = ("wall", None)
            self.choke.pop(best["id"], None)
            self.siege_home[best["id"]] = wp
            self.siege_down.pop(best["id"], None)
            self.wall_def[best["id"]] = (wp, st["tick"])
            self.wall_up.pop(best["id"], None)
            if fp is None:
                self.wall_face_pt.pop(best["id"], None)
            else:
                self.wall_face_pt[best["id"]] = fp
            self.log("Siege: %s goes up to the %s dock of %s at (%.0f, %.0f), %s (deck in about %.0f s, run %.0f s + stairs %d s + %d s)" % (
                best["id"], th["kind"], th["eid"], wp[0], wp[1], what, th["eta"], walk, SIEGE_STAIRS_S, SIEGE_UP_MARGIN_S))

    def archer_clear(self, u):
        """Z13z3: metres a missile unit on the wall keeps from a tower dock (shorter for javelins, they must still reach)."""
        try:
            rng = self.unit_range(u) or 0.0
        except Exception:  # noqa
            rng = 0.0
        return SIEGE_ARCHER_CLEAR_SHORT_M if 0 < rng < 120.0 else SIEGE_ARCHER_CLEAR_M

    def log_owners(self, st):
        """Z13z3: owner changes of the gates and towers (bridge b= lines, alliance_owner_id) into the log, for a gate rule
        by the owner later (which number means which side is not known yet; G13w2: the West gate towers 67/69 read -1 at the
        end while TWAI's men stood at the gate, the other towers 1, the gate itself -1 all the time)."""
        cur = {k: b.get("owner") for k, b in (st.get("buildings") or {}).items()}
        if not cur:
            return
        old = getattr(self, "_owners", None)
        self._owners = cur
        if old is None:
            self.log("Buildings: owners at the start %s (alliance_owner_id; the state says ai=%s)" % (
                ", ".join("%d=%s" % (k, "?" if v is None else "%g" % v) for k, v in sorted(cur.items())), st.get("ai", "?")))
            return
        ch = [(k, old[k], v) for k, v in sorted(cur.items()) if k in old and old[k] != v]
        if ch:
            self.log("Buildings: owner changed %s" % ", ".join(
                "%d %s -> %s" % (k, "?" if a is None else "%g" % a, "?" if b is None else "%g" % b) for k, a, b in ch))

    def siege_wall_close(self, u, m=None):
        """Z13z3: siege (either side), own unit on the wall by height or within m (default SIEGE_NO_REFORM_M) of the wall
        line: no "Reform the Line!" and no disengage repeats there."""
        if self.city is None or not (self.siege_att() or self.siege_def()):
            return False
        if self.elevated(u) is True:
            return True
        try:
            wd = self.city.wall_dist(u["x"], u["z"])
        except Exception:  # noqa
            wd = None
        return wd is not None and wd <= (SIEGE_NO_REFORM_M if m is None else m)

    def dock_near(self, p, radius, eta_max):
        """Z13u: a dock within radius of p whose deck ETA is at most eta_max, or None."""
        for th in self.dock_threats:
            if th["eta"] is not None and th["eta"] <= eta_max and dist(p, th["dock"]) < radius:
                return th
        return None

    def wall_group(self, uid, u, home, face, now, run=False, task="move"):
        """Z13u: order for a unit on (or onto) its wall place. Free form (point only, no facing, no width), so that the game
        docks it on the walkway (G13r: the owner's units 5-13 m wide on line 28, TWAI's with a fixed width kept 21-45 m).
        Once docked and still: one turn order with the game's width if the facing is off by more than SIEGE_WALL_TURN_DEG."""
        hold = self.wall_hold(uid, u, home, now) if SIEGE_WALL_FREE else None   # (the old width mode keeps its orders)
        if hold is not None:
            return hold
        if self.zone_ok():
            # Z13y: occupy_zone, the game puts the unit onto the wall section and every man into a slot
            if self.zone_sent.get(uid) is None or dist(self.zone_sent[uid], home) >= 3.0:
                self.zone_sent[uid] = home
                self.zone_up[uid] = now
                self.zone_way[uid] = dist(pos(u), home)
                self.log("Zone: %s occupy_zone at (%.0f, %.0f) (%.0f m away)" % (uid, home[0], home[1], self.zone_way[uid]))
            return {"name": "Wall %s" % uid, "units": [uid], "task": "zone", "to": [home[0], home[1]],
                    "run": bool(run) or not self.own_on_wall(u)}
        g = {"name": "Wall %s" % uid, "units": [uid], "task": "move", "to": list(home), "shape": "free",
             "positions": [{"unit": uid, "x": home[0], "z": home[1]}], "run": bool(run)}
        if not SIEGE_WALL_FREE:
            if task == "halt":
                return {"name": "Wall %s" % uid, "units": [uid], "task": "halt", "face": list(face),
                        "width": self.wall_unit_width(uid, u, home, now)}
            g.update(face=list(face), width=self.wall_unit_width(uid, u, home, now))
            return g
        w = u.get("width")
        on = self.own_on_wall(u) and dist(pos(u), home) <= SIEGE_WALL_HOME_TOL
        v = self.siege_motion.velocity(uid)
        still = (math.hypot(v[0], v[1]) < 0.5) if v else not u["moving"]   # G13r: the moving flag is often true at a standstill
        t = self.wall_turn.get(uid)
        if t is not None and dist(t[0], home) < 3.0:
            if on and still and w is not None and w > SIEGE_WALL_SNAP_W + 2.0 and not self.wall_turn_bad:
                self.wall_turn_bad = True
                self.log("Wall snap: the turn order made %s %.0f m wide again (undid the dock): no more turn orders this battle" % (uid, w))
            if not self.wall_turn_bad:
                g.update(face=list(face), width=t[1])
                return g
        if t is not None:
            self.wall_turn.pop(uid, None)
        g["free_form"] = True
        if not on or not still:
            if self.wall_arrive.get(uid, (None,))[0] != home:
                self.wall_arrive.pop(uid, None)
            return g
        a = self.wall_arrive.get(uid)
        if a is None or a[0] != home:
            self.wall_arrive[uid] = (home, now)
            a = (home, now)
        k = self.wall_snap.get(uid)
        if w is not None and w <= SIEGE_WALL_SNAP_W:
            if k != ("docked", home):
                self.wall_snap[uid] = ("docked", home)
                self.log("Wall snap: %s docked on the walkway at (%.0f, %.0f) (width %.0f m, bearing %s)" % (
                    uid, u["x"], u["z"], w, "%.0f" % u["bearing"] if u.get("bearing") is not None else "?"))
            want = bearing_to(pos(u), face)
            br = u.get("bearing")
            if SIEGE_WALL_TURN and not self.wall_turn_bad and br is not None and want is not None \
                    and abs((br - want + 180.0) % 360.0 - 180.0) > SIEGE_WALL_TURN_DEG:
                tw = round(min(w, SIEGE_WALL_WIDTH_MAX), 1)
                self.wall_turn[uid] = (home, tw)
                self.log("Wall snap: %s turns from %.0f to %.0f deg (one order with the game's width %.0f m)" % (uid, br, want, tw))
                g.pop("free_form", None)
                g.update(face=list(face), width=tw)
        elif w is not None and now - a[1] >= SIEGE_WALL_SNAP_WAIT_S and k != ("not", home):
            self.wall_snap[uid] = ("not", home)
            self.log("Wall snap: %s probably NOT docked at (%.0f, %.0f) after %d s on its place (width %.0f m > %.0f m; G13r: on the north wall two docked units of the owner's stood 19 m wide)" % (
                uid, u["x"], u["z"], SIEGE_WALL_SNAP_WAIT_S, w, SIEGE_WALL_SNAP_W))
        return g

    def wall_hold(self, uid, u, home, now):
        """Z13y: a unit that stands on the wall at its place gets no march order any more: once a pure halt (the bridge
        takes control without moving it; G13u: TWAI's point move pulled the archers out of the slots the game had deployed
        them in), then nothing (task keep). It counts as off its place only after SIEGE_ZONE_LEFT_S ticks off the wall or
        away. Returns the group, or None when the unit must move.
        Z13z2: a unit that took its place by occupy_zone gets no halt (it stopped the slotting and the shooting), counts as
        off only after SIEGE_ZONE_LEFT_ZONE_S, and a missile unit that stands still on the wall away from its zone point
        keeps the place the game gave it (no new order). Held missiles get the fire check."""
        on_wall = self.own_on_wall(u)
        d = dist(pos(u), home)
        tol = SIEGE_ZONE_ARRIVE_M if self.zone_ok() else SIEGE_WALL_HOME_TOL
        name = "Wall %s" % uid
        zoned = self.zone_ok() and uid in self.zone_sent
        ms = is_missile(self.eff_role(u))
        sp = self.siege_motion.speed(uid, SIEGE_ZONE_STILL_S)
        still = sp is not None and sp < SIEGE_ZONE_STILL_MS
        h = self.wall_held.get(uid)
        if h is not None and dist(h[0], home) < 3.0:
            if on_wall and d <= tol + 15.0:
                self.wall_held[uid] = (home, 0)
                return (self.wall_drag(uid, u, home, now, still) or self.fire_check(uid, u, now)
                        or {"name": name, "units": [uid], "task": "keep"})
            if zoned and ms and on_wall and still:
                return self.zone_reanchor(uid, u, home, d, now)
            if h[1] + 1 < (SIEGE_ZONE_LEFT_ZONE_S if zoned else SIEGE_ZONE_LEFT_S):
                self.wall_held[uid] = (home, h[1] + 1)
                return {"name": name, "units": [uid], "task": "keep"}
            self.wall_held.pop(uid, None)
            self.wall_halted.discard(uid)
            self.zone_sent.pop(uid, None)
            self.log("Wall: %s left its wall place at (%.0f, %.0f) (%s), goes back" % (
                uid, home[0], home[1], "off the wall" if not on_wall else "%.0f m away" % d))
            return None
        if h is not None:
            self.wall_held.pop(uid, None)   # a new place
        if self.shift_pending(uid, home):
            return None   # Z13z3: a new place along the walkway (also within the arrive radius): the zone order goes out first
        if not (on_wall and d <= tol):
            # Z13z3 (G13w2): only once the zone order for THIS place went out SIEGE_ZONE_SETTLE_S ago (A1.16 and A1.28 were
            # moved along the walkway away from the tower docks and pulled back at once to where they stood, the old zone
            # order's time counted; A1.28 stayed 6 m from the dock and routed)
            sent = self.zone_sent.get(uid)
            if (zoned and ms and on_wall and still and sent is not None and dist(sent, home) < 3.0
                    and now - self.zone_up.get(uid, now) >= SIEGE_ZONE_SETTLE_S):
                return self.zone_reanchor(uid, u, home, d, now)
            return None
        self.wall_held[uid] = (home, 0)
        self.wall_extras(uid, u)
        if zoned:
            self.log("Wall: %s stands on its wall place at (%.0f, %.0f) (width %s m) by occupy_zone: no halt, no orders "
                     "(the game finishes the slots, it shoots at will)" % (
                         uid, home[0], home[1], "%.0f" % u["width"] if u.get("width") is not None else "?"))
            return {"name": name, "units": [uid], "task": "keep"}
        if uid not in self.wall_halted:
            self.wall_halted.add(uid)
            self.log("Wall: %s stands on its wall place at (%.0f, %.0f) (width %s m): halt once, then no orders (it keeps "
                     "its slots)" % (uid, home[0], home[1], "%.0f" % u["width"] if u.get("width") is not None else "?"))
            return {"name": name, "units": [uid], "task": "halt", "pure": True}
        return self.fire_check(uid, u, now) or {"name": name, "units": [uid], "task": "keep"}

    def wall_drag(self, uid, u, home, now, still):
        """Z13z4 (owner G13w3): on the walkway every soldier has a grid three deep on both sides, one side facing out,
        one facing in; after occupy_zone half the men snapped facing inward. Once a unit stands still on its wall place
        SIEGE_WALL_DRAG_WAIT_S, it gets one move order to that place, facing out, width men / 3 ranks (\"drag it long\"),
        so that all men take the outer grid. Not while an enemy is within SIEGE_WALL_DRAG_FOE_M. Once per place."""
        if not SIEGE_WALL_DRAG or self.city is None:
            return None
        if SIEGE_WALL_DRAG_GAME_OFF and uid in self.game_wall and dist(self.game_wall[uid], home) < 3.0:
            return None   # Z13z6: the game deployed it on this place, all men facing out (owner rule); no extra order
        dn = self.wall_dragged.get(uid)
        if dn is not None and dist(dn, home) < 3.0:
            return None
        t0 = self.wall_drag_t.get(uid)
        if t0 is None or dist(t0[0], home) >= 3.0:
            self.wall_drag_t[uid] = (home, now)
            return None
        if not still or now - t0[1] < SIEGE_WALL_DRAG_WAIT_S:
            return None
        if any(dist(pos(e), pos(u)) < SIEGE_WALL_DRAG_FOE_M for e in (self._wall_drag_foes or [])):
            return None
        men = u.get("men") or 0
        if men <= 0:
            return None
        w = max(SIEGE_WALL_WIDTH_MIN, min(SIEGE_WALL_DRAG_MAX_M, men / float(SIEGE_WALL_DRAG_RANKS) * SIEGE_WALL_M_PER_MAN))
        p = self.wall_point(*pos(u)) or pos(u)
        p = (float(p[0]), float(p[1]))
        face = self.wall_face(p)
        self.wall_dragged[uid] = home
        self.log("Wall: %s drawn long on the walkway at (%.0f, %.0f): facing out, width %.0f m (%d men in %d ranks, "
                 "owner: the outer grid)" % (uid, p[0], p[1], w, men, SIEGE_WALL_DRAG_RANKS))
        return {"name": "Wall %s" % uid, "units": [uid], "task": "move", "to": list(p), "shape": "free",
                "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "face": list(face), "width": w, "run": False}

    def zone_reanchor(self, uid, u, home, d, now):
        """Z13z2: a missile unit that stands still on the wall after occupy_zone, away from its zone point, is where the game
        put it (G13w: A1.27 sent to (-40, -287) stood at (-6, -322); TWAI's settle and new occupy_zone sent it back and forth
        every few seconds). Its place moves there, no new order."""
        np_ = self.wall_point(*pos(u)) or pos(u)
        np_ = (float(np_[0]), float(np_[1]))
        other = self.wall_mate(uid, np_) if self.unshare_ok(uid, now) else None
        if other is not None:
            g = self.wall_unshare(uid, u, np_, other, now, "the game put it")
            if g is not None:
                return g
        self.siege_home[uid] = np_
        self.zone_sent[uid] = np_
        self.wall_held[uid] = (np_, 0)
        self.wall_settle_t[uid] = now
        self.wall_shift.pop(uid, None)
        self.wall_track.pop(uid, None)
        self.wall_extras(uid, u)
        self.log("Wall: %s stands still on the wall %.0f m from its zone point (%.0f, %.0f) where the game put it: its place "
                 "moves to (%.0f, %.0f), no new order" % (uid, d, home[0], home[1], np_[0], np_[1]))
        return {"name": "Wall %s" % uid, "units": [uid], "task": "keep"}

    def shift_pending(self, uid, home):
        """Z13z3 (G13w2): the unit was moved along the walkway and the zone order for its new place has not gone out yet
        (A1.26 in the test: 32 m along the walkway lay within the arrive radius, so it counted as on its place, no order)."""
        if not self.zone_ok() or uid not in self.wall_shift:
            return False
        sent = self.zone_sent.get(uid)
        return sent is None or dist(sent, home) >= 3.0

    def wall_mate(self, uid, p):
        """Z13z3: id of another wall unit whose place lies within SIEGE_WALL_SHARE_M of p, or None."""
        for k, h in self.siege_home.items():
            if k != uid and h is not None and self.siege_roles.get(k, ("",))[0] == "wall" and dist(h, p) < SIEGE_WALL_SHARE_M:
                return k
        return None

    def unshare_ok(self, uid, now):
        """Z13z3: a unit moves away from a shared wall place at most SIEGE_UNSHARE_MAX times, SIEGE_UNSHARE_GAP_S apart (the
        game may put it next to a mate again: then it keeps that place)."""
        n, t = getattr(self, "wall_unshared", {}).get(uid, (0, -9999))
        return n < SIEGE_UNSHARE_MAX and now - t >= SIEGE_UNSHARE_GAP_S

    def wall_unshare(self, uid, u, p, other, now, why, keep_near=None):
        """Z13z3 (G13w2: A1.26 and A1.30 both stood at (-42, -286) and hardly shot; the fire check sent A1.26 to that same
        place again): the unit moves along the walkway to a free place (away from the docks, not past them); without one
        it keeps p. Returns the zone group, or None (the caller goes on as before)."""
        c = self.city
        clear_m = self.archer_clear(u)
        taken = [h for k, h in self.siege_home.items() if k != uid and h is not None
                 and self.siege_roles.get(k, ("",))[0] == "wall"]
        docks = [d["dock"] for d in self.dock_threats]
        if not hasattr(self, "wall_unshared"):
            self.wall_unshared = {}
        n, _t = self.wall_unshared.get(uid, (0, -9999))
        self.wall_unshared[uid] = (n + 1, now)
        np_ = SG.walk_along(c, p, docks, clear_m, min(SIEGE_ARCHER_SHIFT_MAX_M, SIEGE_UNSHARE_MAX_M), taken,
                            SIEGE_WALL_SHARE_M + 10.0, pass_m=clear_m)
        if np_ is not None and keep_near is not None and dist(np_, keep_near) > SIEGE_IN_RANGE_K * self.unit_range(u):
            np_ = None    # Z13z7: never out of range of the enemy it should shoot
        if np_ is None:
            self.log("Wall: %s shares its wall place (%.0f, %.0f) with %s (%s): no free place along the walkway, it stays" % (
                uid, p[0], p[1], other, why))
            return None
        np_ = (float(np_[0]), float(np_[1]))
        self.siege_home[uid] = np_
        self.zone_sent[uid] = np_
        self.zone_up[uid] = now
        self.zone_way[uid] = dist(pos(u), np_)
        self.wall_shift[uid] = now
        self.wall_held.pop(uid, None)
        self.wall_track.pop(uid, None)
        self.log("Wall: %s would share its wall place (%.0f, %.0f) with %s (%s): occupy_zone at the free place (%.0f, %.0f) "
                 "%.0f m along the walkway" % (uid, p[0], p[1], other, why, np_[0], np_[1], dist(p, np_)))
        return {"name": "Wall %s" % uid, "units": [uid], "task": "zone", "to": [np_[0], np_[1]], "run": False}

    def fire_check(self, uid, u, now):
        """Z13z2: a held missile unit on the wall that used no ammunition for SIEGE_FIRE_CHECK_S while an enemy outside the
        city stood within SIEGE_FIRE_CHECK_K x its range gets occupy_zone at its own place (G13w: after a halt the archers
        never shot again; a zone order made them shoot). At most SIEGE_FIRE_CHECK_MAX times, SIEGE_FIRE_CHECK_GAP_S apart.
        Only once an own unit's ammunition went down this battle (else the state shows no shooting). Returns the zone group
        or None."""
        if not (self.ammo_live and self.zone_ok() and is_missile(self.eff_role(u)) and self.own_on_wall(u)):
            self.fire_seen.pop(uid, None)
            return None
        ammo = u.get("ammo")
        rng = self.unit_range(u)
        if ammo is None or ammo <= 0 or not rng:
            self.fire_seen.pop(uid, None)
            return None
        tg = [e for e in self.siege_foes if not e.get("routing") and not self.foe_in(e)
              and dist(pos(e), pos(u)) <= SIEGE_FIRE_CHECK_K * rng]
        f = self.fire_seen.get(uid)
        if not tg or f is None or ammo < f[0]:
            self.fire_seen[uid] = (ammo, now)
            return None
        if now - f[1] < SIEGE_FIRE_CHECK_S:
            return None
        n, t = self.fire_woken.get(uid, (0, -9999))
        if n >= SIEGE_FIRE_CHECK_MAX or now - t < SIEGE_FIRE_CHECK_GAP_S:
            return None
        self.fire_woken[uid] = (n + 1, now)
        self.fire_seen[uid] = (ammo, now)
        e = min(tg, key=lambda x: dist(pos(x), pos(u)))
        spot = self.wall_point(*pos(u)) or pos(u)
        other = self.wall_mate(uid, spot) if self.unshare_ok(uid, now) else None
        if other is not None:
            self.log("Fire check: %s on the wall shot nothing for %d s with %s at %.0f m (range %.0f m): it shares its place "
                     "with %s, to a free place (%d of %d)" % (uid, now - f[1], e["id"], dist(pos(e), pos(u)), rng, other,
                                                              n + 1, SIEGE_FIRE_CHECK_MAX))
            g = self.wall_unshare(uid, u, spot, other, now, "fire check", keep_near=pos(e))
            if g is not None:
                return g
        self.log("Fire check: %s on the wall shot nothing for %d s with %s at %.0f m (range %.0f m): occupy_zone at its own "
                 "place (%.0f, %.0f) to wake it (%d of %d)" % (uid, now - f[1], e["id"], dist(pos(e), pos(u)), rng,
                                                               spot[0], spot[1], n + 1, SIEGE_FIRE_CHECK_MAX))
        self.zone_sent[uid] = self.siege_home.get(uid) or spot
        self.zone_up[uid] = now
        return {"name": "Wall %s" % uid, "units": [uid], "task": "zone", "to": [spot[0], spot[1]], "run": False}

    def zone_limit(self, uid):
        """Z13y: seconds a unit has to get up with occupy_zone: SIEGE_ZONE_UP_S plus its way (streets, stairs)."""
        return SIEGE_ZONE_UP_S + SIEGE_PATH_K * self.zone_way.get(uid, 0.0) / SIEGE_RUN_MS

    def wall_extras(self, uid, u):
        """Z13y: once per unit on its wall place, as the game's own siege scripts do: missiles fire at will and do not
        skirmish away; dock defenders guard mode (SIEGE_GUARD_DOCK). Only calls the bridge reports."""
        sent = self.extras_sent.setdefault(uid, set())
        if is_missile(self.eff_role(u)):
            if self.cap("fire") and "fire" not in sent:
                sent.add("fire")
                self.extra_lines.append("o=%s,fire,1" % uid)
            if self.cap("skirmish") and "skirmish" not in sent and uid not in self.skirm:
                sent.add("skirmish")
                self.extra_lines.append("o=%s,skirmish,0" % uid)
        elif SIEGE_GUARD_DOCK and self.cap("guard") and "guard" not in sent and uid in self.wall_def:
            sent.add("guard")
            self.extra_lines.append("o=%s,guard,1" % uid)

    def siege_step(self, st, foes, used):
        """Groups for the defence of the city. No target in front of the city, except for cavalry on directive."""
        now = st["tick"]
        c = self.city
        groups = []
        self.extra_lines = []
        self.siege_foes = foes
        for x in st["units"]:
            if x["side"] == "A" and x.get("ammo") is not None:
                if x["ammo"] < self.ammo_last.get(x["id"], x["ammo"]):
                    self.ammo_live = True
                self.ammo_last[x["id"]] = x["ammo"]
        self.update_caps(st)
        self.update_ground(st)
        groups += self.siege_ships(st, used)
        self.sally = {x for x in self.sally if x in self.directives}
        self.wall_foes_now = [e for e in foes if self.foe_in(e) and self.foe_on_wall(e)]
        gates = self.siege_assign(st, foes)
        by_name = {g["name"]: g for g in c.gates}
        inside_foes = [e for e in foes if self.foe_in(e)]
        wall_foes = [e for e in inside_foes if self.foe_on_wall(e)]
        sectors = self.fight_sectors(st)
        self._wall_drag_foes = foes
        self.breach_pts = self.breach_points(st, foes, inside_foes, wall_foes)
        if self.wall_mode() == "twai":
            self.skirmish_step(st, foes, sectors)
        if self.zone_ok() and SIEGE_MISSILE_UP and self.wall_mode() == "twai":
            self.missiles_to_wall(st, foes, inside_foes, sectors)
        # Phase: hold until an enemy is in the city or on the wall
        total_e = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship"]
        routed = [u for u in total_e if u["routing"]]
        if total_e and len(routed) >= 0.6 * len(total_e) and self.phase == "engage":
            self.set_phase("pursuit", st)
        elif self.phase not in ("engage", "pursuit"):
            want = "engage" if inside_foes else "hold"
            if self.phase != want:
                self.set_phase(want, st)
        top = gates[:2] or c.gates
        self.dock_probe_step(st)
        if SIEGE_OUT_GUARD:
            groups += self.outside_step(st, foes, used)
        targeted = {}

        def take(uid, e):
            targeted[e["id"]] = targeted.get(e["id"], 0) + 1

        # Blocks at the gates
        for uid, (r, gname) in sorted(self.siege_roles.items()):
            if r != "block" or uid in used or uid not in st["by_id"]:
                continue
            u = st["by_id"][uid]
            g = by_name.get(gname)
            spot, fpt = self.block_spot(g)
            near = [e for e in inside_foes if dist(pos(e), spot) < SIEGE_BLOCK_ENGAGE_M]
            if near:
                e = min(near, key=lambda f: dist(pos(f), pos(u)))
                groups.append(SPR.fix(self, st, u, {"name": "Block %s" % uid, "units": [uid], "task": "attack",   # SPR1
                                                    "target": e["id"], "run": True, "on_target_lost": "halt"}, spot))
                self.notes[uid] = "blocks %s inside, fights %s" % (gname, e["id"])
                take(uid, e)
            else:
                # Z13y (owner G13u): straight behind the gate, the front parallel to the wall, facing the gate
                groups.append({"name": "Block %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                               "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                               "face": list(fpt), "width": SIEGE_BLOCK_W, "run": dist(pos(u), spot) > 40})
                self.notes[uid] = "blocks %s inside, parallel to the wall" % gname
            used.add(uid)
        # Units on the wall: missiles shoot, infantry (sent there by a directive) holds its wall piece
        for uid, (r, _g) in sorted(self.siege_roles.items()):
            self._siege_wall_unit(r, uid, used, st, wall_foes, inside_foes, now, groups, take, c, foes)
        # Reserve, square, missiles inside, cavalry, general
        res_k = 0
        bbp = self.bb_plan(st, inside_foes, sectors, top)     # Z13z11f: spots behind the next street blockade
        self.res_sector = {k: v for k, v in self.res_sector.items() if self.siege_roles.get(k, ("",))[0] == "reserve"
                           and k in st["by_id"]}
        for uid, (r, _g) in sorted(self.siege_roles.items()):
            if uid in used or uid not in st["by_id"]:
                continue
            u = st["by_id"][uid]
            role = self.eff_role(u)
            if r == "game_ai":
                groups.append({"name": "Game AI %s" % uid, "units": [uid], "task": "release"})
                self.notes[uid] = "with the game AI (wall mode game)"
                used.add(uid)
                continue
            if r == "artillery":
                groups.append({"name": "Artillery %s" % uid, "units": [uid], "task": "halt"})
                self.notes[uid] = "Artillery holds"
                used.add(uid)
                continue
            if r == "inner_missile":
                self._siege_inner_missile(u, inside_foes, foes, sectors, uid, c, now, top, groups, used, bbp, take)
                continue
            if r == "choke" and uid in self.choke:
                groups.append(SPR.fix(self, st, u, self.choke_group(u, inside_foes, take), self.choke[uid]["pt"]))   # SPR1
                used.add(uid)
                continue
            if r == "general" and SIEGE_GENERAL_SAFE:
                self._siege_general_safe(uid, bbp, groups, used, st, u, inside_foes, foes, sectors, top)
                continue
            # Melee against enemies in the city (reserve, square, cavalry, general)
            react = {"reserve": SIEGE_RESERVE_REACT_M, "square": SIEGE_SQUARE_REACT_M, "cav": SIEGE_RESERVE_REACT_M,
                     "general": SIEGE_GENERAL_REACT_M}.get(r, 0)
            cand = [e for e in inside_foes if dist(pos(e), pos(u)) < react and targeted.get(e["id"], 0) < 2]
            if r == "square" and SB.SB1_ON:   # SB1: the square holds against a clear superiority instead of helping
                cand = [e for e in cand if not SB.holds(self, st, u, e, foes, "its square reaction")]
            if r == "cav":
                cand = [e for e in cand if not is_spear(self.db.get(e["type"]), self.db.role_of(e))]
            if r == "general":
                own = self.own(st)
                cand = [e for e in cand if self.contacts(e, [a for a in own if a["id"] != uid])]
            if CB.CTY1B_ON and r == "reserve":   # CTY1b: a reserve the city board lends takes the counter-attack target
                cand = CB.react(self, st, u, r, cand, inside_foes)
                rg = CB.reform(self, st, u, cand)   # CTY1c: after the target routed, halt and re-form first
                if rg:
                    groups.append(rg)
                    used.add(uid)
                    continue
            if cand:
                e = min(cand, key=lambda f: (-targeted.get(f["id"], 0) if r == "reserve" else 0, dist(pos(f), pos(u))))
                groups.append(SPR.fix(self, st, u, {"name": "%s %s" % ({"reserve": "Reserve", "square": "Square",   # SPR1
                                                                       "cav": "Cavalry", "general": "General"}.get(r, r), uid),
                               "units": [uid], "task": "attack", "target": e["id"], "run": True,
                               "on_target_lost": "halt", **({"attack_from": "rear"} if r == "general" else {})}, c.plaza))
                self.notes[uid] = "%s: attacks %s in the city" % (r, e["id"])
                take(uid, e)
                used.add(uid)
                continue
            if r == "square":
                spot = tuple(c.plaza)
                self.notes[uid] = "holds the square"
                face = list(top[0]["pos"])
            elif r == "general" and sectors:
                # Z13y (owner G13u: the general stood idle at the square): behind the main fight, inside
                s0 = self.main_sector(sectors)
                spot = self.behind_spot(s0["pt"], SIEGE_GENERAL_BEHIND_M, inside_foes)
                self.notes[uid] = "General %d m behind the fight at (%.0f, %.0f)" % (
                    SIEGE_GENERAL_BEHIND_M, s0["pt"][0], s0["pt"][1])
                face = list(s0["pt"])
            elif r == "general":
                g = top[0]
                spot = self.inner_spot(g, SIEGE_BLOCK_IN_M + 60.0)
                self.notes[uid] = "General behind the reserve at %s" % g["name"]
                face = list(g["pos"])
            elif r == "cav":
                spot = self.inner_spot(top[0], 0.85 * self.route_len(self.gate_route(top[0])))
                self.notes[uid] = "Cavalry wait at the square"
                face = list(top[0]["pos"])
            elif sectors:
                # Z13y (owner G13u: keep the army together where the attack comes, in big blocks): at the foot of the
                # wall behind a fight sector (sticky, the sector with the fewest reserve units), or behind a ram gate's block
                s, j = self.reserve_sector(uid, sectors)
                spot = self.reserve_spot(s, j)
                self.notes[uid] = "Reserve behind the fight at (%.0f, %.0f) (%s)" % (s["pt"][0], s["pt"][1], s["kind"])
                face = list(s["pt"])
            else:
                g = top[res_k % len(top)]
                spot = self.inner_spot(g, SIEGE_BLOCK_IN_M + 40.0 + 15.0 * (res_k // len(top)))
                self.notes[uid] = "Reserve behind %s" % g["name"]
                face = list(g["pos"])
                res_k += 1
            groups.append({"name": "%s %s" % (r, uid), "units": [uid], "task": "move", "to": list(spot),
                           "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                           "face": face, "run": dist(pos(u), spot) > 120})
            used.add(uid)
        return groups

    def _siege_wall_unit(self, r, uid, used, st, wall_foes, inside_foes, now, groups, take, c, foes):
        """SPLIT2: siege_step part, one unit with the role wall: missiles shoot, come down in time or skirmish; foot goes up to its walkway place, meets ladders, waits at the foot."""
        if r != "wall" or uid in used or uid not in st["by_id"]:
            return
        u = st["by_id"][uid]
        ms = is_missile(self.eff_role(u))
        rng = self.unit_range(u)
        ammo = u.get("ammo")
        off_wall = not self.own_on_wall(u)
        # in melee on the wall walk: a march order only gets the archers hit in the back (Z1b: A1.10 and A1.13 came
        # down at 25 m, "Disengage ... march order repeated" up to 15 times, routed). They fight where they stand.
        # Z13z6 (owner G13w5: on the wall the archers do not evade, not even in skirmish mode; they must be sent
        # down once enemy foot is within a certain radius, below they evade by skirmish): enemy foot on the wall, at a
        # ladder or at a way in within SIEGE_WALL_DOWN_M (in the city SIEGE_WALL_DOWN_CITY_M) brings them down before
        # the melee, also while they skirmish; in melee already (SIEGE_WALL_THREAT_M) they fight where they stand
        if ms and not off_wall and SIEGE_WALL_DOWN_ON and not (ammo is not None and ammo <= 0):
            thr = self.wall_down_threat(u, wall_foes, inside_foes)
            if thr is not None:
                self.siege_roles[uid] = ("inner_missile", None)
                self.siege_down[uid] = (thr, now)
                self.wall_track.pop(uid, None)
                self.wall_held.pop(uid, None)
                self.zone_sent.pop(uid, None)
                self.log("Siege: missiles %s come down from the wall (%s; on the wall skirmish does not keep them out "
                         "of melee, owner)" % (uid, thr))
                return
        if ms and uid in self.skirm and not (ammo is not None and ammo <= 0):
            # Z13z (owner G13u2): near a way in the missiles skirmish; the game keeps them out of melee, TWAI sends
            # no orders (no come down, no go up, no back to the place) until no way in is near any more
            if off_wall:
                self.siege_roles[uid] = ("inner_missile", None)
                self.siege_down[uid] = ("skirmished off the wall", now)
                self.wall_track.pop(uid, None)
                self.wall_held.pop(uid, None)
                self.zone_sent.pop(uid, None)
                self.log("Siege: missiles %s skirmished off the wall, shoot from below until no way in is near" % uid)
                return
            groups.append({"name": "Wall %s" % uid, "units": [uid], "task": "keep"})
            self.notes[uid] = "on the wall, skirmishes (way in near: the game keeps it out of melee)"
            used.add(uid)
            return
        on_top = [] if off_wall else [e for e in wall_foes if dist(pos(e), pos(u)) < (
            SIEGE_WALL_CONTACT_M if (SIEGE_WALL_CLOSE_DOWN and ms) else SIEGE_WALL_THREAT_M)]
        if ms and on_top:
            e = min(on_top, key=lambda f: dist(pos(f), pos(u)))
            groups.append({"name": "Wall %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                           "on_target_lost": "halt"})
            self.notes[uid] = "in melee on the wall with %s, fights (no march order while engaged)" % e["id"]
            self.wall_track.pop(uid, None)
            take(uid, e)
            used.add(uid)
            return
        home = self.siege_home.get(uid) or pos(u)
        # Z13u: missiles near a tower dock move along the walkway before the deck fills (owner rule: up but away from the
        # melee hits better); without a free place 50 m away they come down as before
        if ms and not off_wall:
            clear_m = self.archer_clear(u)
            th = self.dock_near(home, clear_m, SIEGE_ARCHER_SHIFT_S)
            if th is not None and now - self.wall_settle_t.get(uid, -999) < 30:
                th = None   # Z13y: it just settled there (G13u: A1.11 settled and was sent along again in the next second)
            if th is not None and SIEGE_ARCHER_DOWN:
                # Z13z4 (owner G13w3: moving away along the walls is not good; better send them down within range
                # and shoot from there with attack orders; an attack order on the wall can end in melee)
                self.siege_roles[uid] = ("inner_missile", None)
                self.siege_down[uid] = ("the %s dock of %s comes (deck in about %.0f s)" % (th["kind"], th["eid"], th["eta"]),
                                        now)
                self.wall_track.pop(uid, None)
                self.log("Siege: missiles %s come down from the wall before the %s dock of %s fills (deck in about %.0f s): "
                         "they shoot from below inside" % (uid, th["kind"], th["eid"], th["eta"]))
                return
            if th is not None:
                taken = [h for k, h in self.siege_home.items() if k != uid and self.siege_roles.get(k, ("",))[0] == "wall"]
                docks = [d["dock"] for d in self.dock_threats]
                np_ = SG.walk_along(c, home, docks, clear_m, SIEGE_ARCHER_SHIFT_MAX_M, taken, pass_m=clear_m)
                if np_ is not None:
                    self.log("Siege: missiles %s move along the walkway from (%.0f, %.0f) to (%.0f, %.0f), away from the %s dock of %s (deck in about %.0f s)" % (
                        uid, home[0], home[1], np_[0], np_[1], th["kind"], th["eid"], th["eta"]))
                    home = np_
                    self.siege_home[uid] = home
                    self.wall_shift[uid] = now
                    self.wall_track.pop(uid, None)
                    self.wall_turn.pop(uid, None)
                else:
                    self.siege_roles[uid] = ("inner_missile", None)
                    self.siege_down[uid] = ("no free walkway place %d m away from the dock of %s" % (clear_m, th["eid"]), now)
                    self.wall_track.pop(uid, None)
                    self.log("Siege: missiles %s come down from the wall (no free walkway place %d m away from the %s dock of %s)" % (
                        uid, clear_m, th["kind"], th["eid"]))
                    return
        wm = self.wall_mode()
        if wm == "game" and not ms:
            # Z13y: wall mode game, the game AI leads the infantry on or onto the wall too
            groups.append({"name": "Game AI %s" % uid, "units": [uid], "task": "release"})
            self.notes[uid] = "on or onto the wall with the game AI (wall mode game)"
            used.add(uid)
            return
        if wm == "planner":
            # Z13y: TWAI picks the place (docks, aside places), the game AI planner defends it
            groups.append({"name": "Wall %s" % uid, "units": [uid], "task": "defend", "to": [home[0], home[1]],
                           "radius": SIEGE_PLANNER_R})
            self.notes[uid] = "the game AI defends its wall place (%.0f, %.0f) (wall mode planner)" % (home[0], home[1])
            used.add(uid)
            return
        if ms and any(dist(pos(e), pos(u)) <= rng for e in foes):
            self.wall_seen_t[uid] = now
        tol = SIEGE_ZONE_ARRIVE_M if (self.zone_ok() and SIEGE_WALL_FREE) else SIEGE_WALL_HOME_TOL
        shifting = uid in self.wall_shift and dist(pos(u), home) > tol
        # down for an enemy in the city within 25 m, for a ladder enemy within 45 m (at the foot of the wall or
        # already on top), or without ammunition
        close = [e for e in inside_foes if dist(pos(e), pos(u)) < SIEGE_WALL_THREAT_M]
        ladder = [e for e in self.ladder_foes if dist(pos(e), pos(u)) < (SIEGE_WALL_THREAT_M if shifting else SIEGE_LADDER_THREAT_M)
                  and (self.carriers.get(e["id"]) or {}).get("kind") not in ("tower", "ram", "engine")]
        # Z13z: a tower crew at the foot of the wall climbs no ladder (G13u2: "enemy E1.20 at the ladder" was the crew of
        # the tower E1.20 and pulled A1.10 and A1.13 down and up again five times)
        if ms and ((ammo is not None and ammo <= 0) or close or ladder):
            if ammo is not None and ammo <= 0:
                why = "no ammunition"
            elif close:
                why = "enemy %s within %d m" % (close[0]["id"], SIEGE_WALL_THREAT_M)
            else:
                why = "enemy %s at the ladder within %d m" % (ladder[0]["id"], SIEGE_LADDER_THREAT_M)
            self.siege_roles[uid] = ("inner_missile", None)
            self.siege_down[uid] = (why, now)
            self.wall_track.pop(uid, None)
            self.log("Siege: missiles %s come down from the wall (%s)" % (uid, why))
            return
        pool = foes if ms else wall_foes
        inrange = [] if (off_wall or shifting) else [e for e in pool if dist(pos(e), pos(u)) <= SIEGE_IN_RANGE_K * rng]
        if ms and not SIEGE_WALL_ATTACK:
            inrange = []   # Z13y: missiles on the wall shoot at will from their slots (an attack order makes them walk)
        fpt = self.wall_face_pt.get(uid)
        face = list(fpt) if fpt is not None else list(self.wall_face(home))
        if off_wall and not ms and SIEGE_WALL_FREE and uid not in self.wall_up_fail:
            # Z13u: infantry goes up onto its walkway point itself (free form point order; G13s: TWAI's A1.2 reached
            # line 28 within 0.1 m). Not up after SIEGE_WALL_UP_S: waits at the foot as before.
            # Z13y: with occupy_zone (G13u: the point order never climbed) SIEGE_ZONE_UP_S
            up_s = self.zone_limit(uid) if self.zone_ok() else SIEGE_WALL_UP_S
            t0 = self.wall_up.setdefault(uid, now)
            if now - t0 <= up_s:
                groups.append(self.wall_group(uid, u, home, face, now, run=True))
                self.notes[uid] = "goes up onto the walkway at (%.0f, %.0f)%s" % (
                    home[0], home[1], " (occupy_zone)" if self.zone_ok() else "")
                used.add(uid)
                return
            self.wall_up_fail.add(uid)
            self.log("Siege: %s did not get up onto the walkway at (%.0f, %.0f) in %d s%s, waits at the foot of the wall" % (
                uid, home[0], home[1], up_s, " with occupy_zone" if self.zone_ok() else ""))
        if not off_wall:
            self.wall_up.pop(uid, None)
        if off_wall and not ms:
            # infantry below (wall defenders, Claude's move onto the wall): the game did not move A1.6 to a point on
            # the wall line in 100 s; an attack order on an enemy on the wall took A1.8 up within 45 s (Z1b)
            tg = [e for e in wall_foes if dist(pos(e), home) < SIEGE_WALLDEF_KEEP_M]
            if tg:
                e = min(tg, key=lambda f: dist(pos(f), home))
                groups.append({"name": "Wall %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                               "run": True, "on_target_lost": "halt"})
                self.notes[uid] = "goes up onto the wall against %s (attack order, the game finds the way up)" % e["id"]
                take(uid, e)
            else:
                spot = self.foot_spot(home)
                groups.append({"name": "Wall %s" % uid, "units": [uid], "task": "move", "to": list(spot), "face": face,
                               "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                               "run": dist(pos(u), spot) > 60})
                self.notes[uid] = "waits at the foot of the wall below (%.0f, %.0f), goes up against the first enemy on the wall" % (
                    home[0], home[1])
            self.wall_track.pop(uid, None)
            used.add(uid)
            return
        # Z13y: with occupy_zone the way to the stairs can lead away from the place first: the time since the zone order
        # decides (SIEGE_ZONE_UP_S), not the 20 s without progress
        zt = self.zone_up.get(uid) if self.zone_ok() else None
        late = (zt is not None and now - zt > self.zone_limit(uid)) if zt is not None else \
            (not self.zone_ok() and self.wall_stuck(uid, dist(pos(u), home), now))
        if off_wall and late:
            self.siege_roles[uid] = ("inner_missile", None)
            self.siege_down[uid] = ("does not get back onto the wall", now)
            self.wall_track.pop(uid, None)
            self.zone_up.pop(uid, None)
            self.zone_sent.pop(uid, None)
            self.log("Siege: missiles %s do not get back onto the wall at (%.0f, %.0f) in %d s%s, wait below" % (
                uid, home[0], home[1], SIEGE_ZONE_UP_S if zt is not None else SIEGE_WALL_SETTLE_S,
                " after occupy_zone" if zt is not None else ""))
            return
        if not off_wall and not inrange and dist(pos(u), home) > tol \
                and self.wall_stuck(uid, dist(pos(u), home), now):
            # Z1b: A1.12 walked 4 min along the wall walk without reaching its place ("marching to the slot")
            self.log("Siege: %s does not reach its place on the wall (%.0f, %.0f) in %d s, settles at (%.0f, %.0f)" % (
                uid, home[0], home[1], SIEGE_WALL_SETTLE_S, u["x"], u["z"]))
            self.wall_settle_t[uid] = now
            home = self.wall_point(*pos(u)) or pos(u)
            self.siege_home[uid] = home
            self.wall_shift.pop(uid, None)
            face = list(fpt) if fpt is not None else list(self.wall_face(home))
            self.wall_track.pop(uid, None)
        if off_wall:
            # pushed off the wall walk (or on the way up): to the own place, shoot again only from there
            groups.append(self.wall_group(uid, u, home, face, now, run=dist(pos(u), home) > 60))
            self.notes[uid] = "back onto the wall"
        elif inrange:
            e = min(inrange, key=lambda f: (0 if self.foe_in(f) else 1, dist(pos(f), pos(u))))
            groups.append({"name": "Wall %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                           "on_target_lost": "halt"})
            self.notes[uid] = "on the wall, attacks %s" % e["id"]
            self.wall_track.pop(uid, None)
        elif dist(pos(u), home) <= tol and not self.shift_pending(uid, home):
            self.wall_track.pop(uid, None)
            self.wall_shift.pop(uid, None)
            # on its place: stands still, shoots by itself (game test 22:42: orders with a facing that followed the
            # nearest enemy sent the archers back and forth along the wall); Z13u: point order, the game docks it
            groups.append(self.wall_group(uid, u, home, face, now, task="halt"))
            self.notes[uid] = "on the wall, waits"
        else:
            groups.append(self.wall_group(uid, u, home, face, now, run=shifting))
            self.notes[uid] = "on the wall, moves along the walkway" if shifting else "on the wall, waits"
        used.add(uid)

    def _siege_inner_missile(self, u, inside_foes, foes, sectors, uid, c, now, top, groups, used, bbp, take):
        """SPLIT2: siege_step part, a missile unit inside the walls (role inner_missile): down from the wall, down lock, behind the blockade, step back, shoot over the wall or wait near the fight."""
        # Missiles below wait at the square, off the gate paths, and shoot only at enemies in the city.
        rng = self.unit_range(u)
        ammo = u.get("ammo")
        nofire = ammo is not None and ammo <= 0
        near = min((dist(pos(e), pos(u)) for e in inside_foes), default=1e9)
        tgt = [e for e in inside_foes if dist(pos(e), pos(u)) <= SIEGE_IN_RANGE_K * rng]
        if SIEGE_ARCHER_DOWN:
            tgt = self.below_targets(u, rng, foes, sectors)   # Z13z4: also over the wall, focus on the equipment
            tgt = CF.below(self, u, tgt)   # SG1 city.3/6: only archers over the wall, no towers or ladders without fire
        # Z13z7: down only after SIEGE_DOWN_CONFIRM_S ticks in a row below the wall (stairs flicker); until then
        # only the move down
        up_now = self.own_on_wall(u)
        still_up = False
        if SIEGE_DOWN_CONFIRM_S and uid in self.siege_down:
            if up_now or c.wall_dist(*pos(u)) < 6.0:
                self.down_cnt[uid] = 0
            else:
                self.down_cnt[uid] = self.down_cnt.get(uid, 0) + 1
            still_up = self.down_cnt.get(uid, 0) < SIEGE_DOWN_CONFIRM_S
        contact_r = SIEGE_WALL_CONTACT_M if (SIEGE_WALL_CLOSE_DOWN and (up_now or still_up)) else CONTACT
        # Z13z10 (owner G13w8: "they do not really go down; one order to go down would be enough, and then no
        # new orders until they are there"; trace: A1.12 and A1.13 were down, got an attack on the tower outside and
        # climbed up again, and the down spot changed three times): one fixed down spot, no other order until the
        # unit is below (or SIEGE_DOWN_LOCK_S), afterwards attack orders only on targets inside the city or on the
        # wall (a target outside made them climb back to see it)
        if SIEGE_DOWN_LOCK and uid in self.siege_down:
            lk = self.down_lock.get(uid)
            pinned = any(dist(pos(e), pos(u)) < contact_r for e in foes if not TRIP.rt(e, "T01-545", "twai_tactics.Tactician._siege_inner_missile"))
            if (up_now or still_up) and pinned:
                pass          # in melee on the wall: it fights where it stands (Z1b), the lock waits
            elif up_now or still_up:
                if lk is None or (now - lk[1] >= SIEGE_DOWN_LOCK_S and dist(pos(u), lk[0]) > 15.0
                                  and lk[3] < 1):
                    s0 = self.main_sector(sectors)
                    spot = ((self.behind_block(self.bb[1], SIEGE_BB_MISSILE_M, [
                        e for e in inside_foes if not TRIP.rt(e, "T01-546", "twai_tactics.Tactician._siege_inner_missile") and not self.foe_on_wall(e)], SIEGE_FOE_MIN_M)
                             if SIEGE_BEHIND_BLOCK and self.bb else None)      # Z13z11f: down behind the blockade
                            or (self.near_fight_spot(u, s0["pt"], rng, SIEGE_DOWN_WALL_M) if s0 else None)
                            or (self.near_fight_spot(u, s0["pt"], rng) if s0 else None)
                            or self.down_spot(u, inside_foes or foes, rng))
                    face0 = list(s0["pt"] if s0 else top[0]["pos"])
                    lk = self.down_lock[uid] = (spot, now, face0, 0 if lk is None else lk[3] + 1)
                    self.log("Siege: missiles %s go down to (%.0f, %.0f) and get no other order until they are "
                             "there (owner rule)" % (uid, spot[0], spot[1]))
                if now - lk[1] < SIEGE_DOWN_LOCK_S:
                    groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "move", "to": list(lk[0]),
                                   "shape": "free", "positions": [{"unit": uid, "x": lk[0][0], "z": lk[0][1]}],
                                   "face": lk[2], "run": True})
                    self.notes[uid] = "missiles go down to (%.0f, %.0f), no other order until there" % lk[0]
                    used.add(uid)
                    return
            elif lk is not None and uid not in self.came_down:
                self.came_down.add(uid)
                self.log("Siege: missiles %s are down at (%.0f, %.0f): from now on they shoot only at targets in "
                         "the city or on the wall (no climbing back up)" % (uid, u["x"], u["z"]))
        if SIEGE_BELOW_NO_CLIMB and uid in self.came_down and tgt:
            tgt = [e for e in tgt if (c.is_inside(e["x"], e["z"]) is True or self.foe_on_wall(e))
                   and (self.carriers.get(e["id"]) or {}).get("kind") not in ("tower", "ram", "engine")]
        if uid in bbp and not (up_now or still_up):
            # Z13z11f: on the ground: one spot right behind the next street blockade, no attack orders; stuck in
            # melee (march orders do not get it free) it fights
            mv = self.moved(uid, now, SIEGE_STUCK_S)
            if near < contact_r:
                self.stuck_t.setdefault(uid, now)
            else:
                self.stuck_t.pop(uid, None)
            if near < contact_r and now - self.stuck_t[uid] >= SIEGE_STUCK_S and mv is not None and mv < IDLE_MOVE_M:
                e = min(inside_foes, key=lambda f: dist(pos(f), pos(u)))
                groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                               "on_target_lost": "halt"})
                self.notes[uid] = "stuck in melee with %s, fights (march orders do not get it free)" % e["id"]
                take(uid, e)
            else:
                spot, why = bbp[uid]
                bpt = self.bb[1]
                groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                               "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                               "face": list(bpt), "run": True})
                self.notes[uid] = why
            used.add(uid)
            return
        step_back = inside_foes and not nofire and (near < SIEGE_FOE_MIN_M or (
            uid in self.siege_down and up_now))   # came down early (45 m rule): first get off the wall
        mv = self.moved(uid, now, SIEGE_STUCK_S)
        if step_back and near < contact_r:
            self.stuck_t.setdefault(uid, now)
        else:
            self.stuck_t.pop(uid, None)
        if step_back and near < contact_r and now - self.stuck_t[uid] >= SIEGE_STUCK_S \
                and mv is not None and mv < IDLE_MOVE_M:
            e = min(inside_foes, key=lambda f: dist(pos(f), pos(u)))
            groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                           "on_target_lost": "halt"})
            self.notes[uid] = "stuck in melee with %s, fights (march orders do not get it free)" % e["id"]
            take(uid, e)
        elif step_back:
            spot = self.down_spot(u, inside_foes, rng)
            groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                           "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                           "face": list(pos(min(inside_foes, key=lambda f: dist(pos(f), pos(u))))), "run": True})
            self.notes[uid] = "missiles step back from the enemy (at least %d m)" % SIEGE_FOE_MIN_M
        elif SIEGE_ARCHER_DOWN and (up_now or still_up):
            # Z13z4 (owner G13w3: an attack order on the wall can end in melee): first down, then attack orders
            s0 = self.main_sector(sectors)
            spot = (self.near_fight_spot(u, s0["pt"], rng) if s0 else None) or self.down_spot(u, inside_foes or foes, rng)
            groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                           "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                           "face": list(s0["pt"] if s0 else top[0]["pos"]), "run": True})
            self.notes[uid] = "missiles come down from the wall to (%.0f, %.0f), shoot from there" % spot
        elif tgt and not nofire:
            e = tgt[0] if SIEGE_ARCHER_DOWN else min(tgt, key=lambda f: dist(pos(f), pos(u)))
            groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                           "on_target_lost": "halt", **({"shoot_out": True} if SIEGE_ARCHER_DOWN else {})})
            self.notes[uid] = ("below the wall, shoots %s (%s)" % (e["id"], self.below_why(e)) if SIEGE_ARCHER_DOWN
                               else "in the city, shoots %s" % e["id"])
        else:
            s0 = self.main_sector(sectors)
            spot = self.near_fight_spot(u, s0["pt"], rng) if s0 else None
            if spot is None:
                spot = self.wait_spot(uid)
                self.notes[uid] = "missiles wait at the square"
            else:
                self.notes[uid] = "missiles wait inside within range of the fight at (%.0f, %.0f)" % s0["pt"]
            groups.append({"name": "Missiles %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                           "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                           "face": list(s0["pt"] if s0 else top[0]["pos"]), "run": dist(pos(u), spot) > 80})
        used.add(uid)
        return

    def _siege_general_safe(self, uid, bbp, groups, used, st, u, inside_foes, foes, sectors, top):
        """SPLIT2: siege_step part, the general in the city defence (Z13z10, Z13z11f): behind the next street blockade, escape from melee, else behind the real fight."""
        # Z13z10 (owner G13w8: "the general (here on foot, that can happen often) was in the middle of it; unit 1.1
        # must always be protected, not necessarily far away (for rally) but never in the first line"; trace: from
        # 16:27 "general: attacks ... in the city", routed at 16:30): no attack in the city, in melee he runs clear,
        # otherwise he stands behind the real fight (own ground units in contact), away from the enemies
        if uid in bbp:
            # Z13z11f: always behind the next street blockade, at a run, never into the fight
            spot, why = bbp[uid]
            groups.append({"name": "General %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                           "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                           "face": list(self.bb[1]), "run": True})
            self.notes[uid] = why
            used.add(uid)
            return
        esc = self.general_escape(st, u, [e for e in (inside_foes or foes) if not self.foe_on_wall(e)])
        if esc:
            groups.append(esc)
            used.add(uid)
            return
        spot, why = self.siege_general_spot(st, u, inside_foes, sectors, top)
        up = GA.step_at(self, st, u, foes, GA.ring_keep(self.city.plaza, inside=self.city.is_inside))   # GA3s
        spot, why = (up, "GA3s: steps up for rally or inspire") if up else (spot, why)
        groups.append({"name": "General %s" % uid, "units": [uid], "task": "move", "to": list(spot),
                       "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
                       "run": dist(pos(u), spot) > 40})
        self.notes[uid] = why
        used.add(uid)
        return

    def fight_sectors(self, st):
        """Z13y: where the enemy assaults now: tower and ladder docks (deck ETA up to SIEGE_FOCUS_ETA_S), ladder enemies,
        rams at a gate, enemies on the wall. Points closer than 40 m are merged. Most urgent first."""
        raw = []
        for th in self.dock_threats:
            if th.get("eta") is not None and th["eta"] <= SIEGE_FOCUS_ETA_S:
                raw.append({"pt": tuple(th["dock"]), "kind": th["kind"], "eta": float(th["eta"]), "gate": None})
        for e in self.ladder_foes:
            wp = self.wall_point(*pos(e))
            if wp is not None:
                raw.append({"pt": tuple(wp), "kind": "ladder", "eta": 0.0, "gate": None})
        gates = {g["name"]: g for g in self.city.gates}
        for _eid, cg in self.carriers.items():
            if cg.get("kind") == "ram" and cg.get("gate") in gates:
                raw.append({"pt": tuple(gates[cg["gate"]]["pos"]), "kind": "ram", "eta": float(cg.get("eta") or 0.0),
                            "gate": cg["gate"]})
        for e in self.wall_foes_now:
            raw.append({"pt": tuple(self.wall_point(*pos(e)) or pos(e)), "kind": "wall", "eta": 0.0, "gate": None})
        now = st["tick"]
        cur = []
        for s in sorted(raw, key=lambda k: k["eta"]):
            for m in cur:
                if dist(m["pt"], s["pt"]) < 40.0:
                    m["n"] += 1
                    if s["kind"] == "ram":
                        m["kind"], m["gate"] = "ram", s["gate"]
                    break
            else:
                cur.append(dict(s, n=1))
        # memory: a sector keeps its first point and its key while it is seen again within 40 m, and stays
        # SIEGE_SECTOR_KEEP_S after its last sighting (G13r replay: reserve and general jumped between two spots every tick)
        for s in cur:
            m = next((m for m in self.sector_mem.values() if dist(m["pt"], s["pt"]) < 40.0), None)
            if m is None:
                self.sector_seq += 1
                self.sector_mem[self.sector_seq] = dict(s, key=self.sector_seq, since=now, t=now)
            else:
                m.update(kind=s["kind"], eta=s["eta"], gate=s.get("gate"), n=s["n"], t=now)
        for k in [k for k, m in self.sector_mem.items() if now - m["t"] > SIEGE_SECTOR_KEEP_S]:
            self.sector_mem.pop(k)
        known = [e for e in self.known_foes(self.foes(st), now) if self.foe_is_foot(e)]
        for m in self.sector_mem.values():
            # threat: the carrier itself plus enemy foot outside or on the wall within SIEGE_SECTOR_R of the point
            m["threat"] = 1 + sum(1 for e in known if dist(pos(e), m["pt"]) < SIEGE_SECTOR_R
                                  and (self.city.is_inside(e["x"], e["z"]) is not True or self.foe_on_wall(e)))
        return sorted(self.sector_mem.values(), key=lambda m: (m["since"], m["key"]))

    def main_sector(self, sectors):
        """Z13y: the sector the general stands behind (and the missiles aim at): sticky while it exists, else the most
        urgent one (lowest deck ETA, then the oldest)."""
        if not sectors:
            self.gen_sector = None
            return None
        by_key = {s["key"]: s for s in sectors}
        if self.gen_sector not in by_key:
            self.gen_sector = min(sectors, key=lambda s: (-s.get("threat", 1), s["eta"], s["since"]))["key"]
        return by_key[self.gen_sector]

    def reserve_sector(self, uid, sectors):
        """Z13y: the sector of a reserve unit, sticky; a new one goes to the sector with the fewest reserve units."""
        by_key = {s["key"]: s for s in sectors}
        k = self.res_sector.get(uid)
        if k in by_key:
            return by_key[k], sum(1 for x, kk in self.res_sector.items() if kk == k and x < uid)
        # need: defenders per threat; the block of a ram gate and the infantry on a tower dock count as defenders there
        blocks = {g for r, g in self.siege_roles.values() if r == "block"}
        load = {}
        for s in sectors:
            n = sum(1 for kk in self.res_sector.values() if kk == s["key"])
            if s["kind"] == "ram" and s.get("gate") in blocks:
                n += 1
            n += sum(1 for w, _t in self.wall_def.values() if dist(w, s["pt"]) < 50.0)
            load[s["key"]] = n
        s = min(sectors, key=lambda s: ((load[s["key"]] + 1.0) / max(1, s.get("threat", 1)), s["eta"], s["since"]))
        self.res_sector[uid] = s["key"]
        return s, sum(1 for kk in self.res_sector.values() if kk == s["key"]) - 1

    def block_spot(self, g):
        """Z13y (owner G13u: A1.2 stood slanted in front of the South gate): block place straight behind the gate on
        the wall's inward normal, and a point beyond the gate to face, so the front stands parallel to the wall."""
        c = self.city
        gp = tuple(g["pos"])
        ov = SG.outward(c, self.wall_point(*gp) or gp)
        if ov is None and g.get("outside"):
            ov = norm(g["outside"][0] - gp[0], g["outside"][1] - gp[1])
        if ov is None or ov == (0.0, 0.0):
            return self.inner_spot(g, SIEGE_BLOCK_IN_M), gp
        for d in (SIEGE_BLOCK_IN_M, SIEGE_BLOCK_IN_M - 5.0, SIEGE_BLOCK_IN_M + 5.0, SIEGE_BLOCK_IN_M + 10.0,
                  SIEGE_BLOCK_IN_M + 15.0, SIEGE_BLOCK_IN_M - 10.0):
            q = (gp[0] - ov[0] * d, gp[1] - ov[1] * d)
            if self.city_cell_ok(*q) and c.is_inside(*q) is not False:
                return q, (gp[0] + ov[0] * 30.0, gp[1] + ov[1] * 30.0)
        return self.inner_spot(g, SIEGE_BLOCK_IN_M), gp

    def street_line(self, a):
        """Z13z11f: polyline from point a to the square along the game's streets (node centres), else straight."""
        c = self.city
        b = tuple(c.plaza)
        pts = [tuple(a)]
        try:
            na = c.node_at(*a, near_m=120.0)
            nb = c.node_at(*b, near_m=120.0)
            path = c.street_path(na, nb) if getattr(c, "nodes", None) else None
        except Exception:  # noqa
            path = None
        for e in path or []:
            q = tuple(c.nodes[e["to"]]["c"])
            if dist(q, b) < dist(pts[-1], b) + 5.0:      # never a step back towards the enemy
                pts.append(q)
        if dist(pts[-1], b) > 1.0:
            pts.append(b)
        return pts

    def street_blockade(self, st, inside_foes, sectors, top):
        """Z13z11f (SIEGE_BEHIND_BLOCK): the next own street blockade on the enemy's way to the square: (key, point,
        words). Blockades: the fall back line once the walls are lost; else gate blocks and passage holders that are
        closer to the square than the foremost enemy (else the main fight) and not overrun. The current one is kept while
        it is still valid; the square at last."""
        c = self.city
        sq = tuple(c.plaza)
        ground = [e for e in inside_foes if not TRIP.rt(e, "T01-547", "twai_tactics.Tactician.street_blockade") and not self.foe_on_wall(e)]
        if self.fb is not None:
            line = self.fb.get("line")
            if line:
                return ("fb %d" % self.fb.get("n", 0), tuple(line["pt"]), "the fall back line at (%.0f, %.0f)" % tuple(line["pt"]))
            return ("square", sq, "the square")
        if ground:
            ref = min((pos(e) for e in ground), key=lambda p: dist(p, sq))
        elif sectors:
            ref = tuple(self.main_sector(sectors)["pt"])
        else:
            ref = tuple(top[0]["pos"]) if top else sq
        cands = []
        for uid, (r, g) in self.siege_roles.items():
            u = st["by_id"].get(uid)
            if u is None or not self.alive(u) or u.get("routing"):
                continue
            if r == "block" and g:
                gt = {x["name"]: x for x in c.gates}.get(g)
                if gt is not None:
                    cands.append(("block %s" % g, tuple(self.block_spot(gt)[0]), "the block %s at %s" % (uid, g)))
            elif r == "choke" and uid in self.choke:
                job = self.choke[uid]
                cands.append(("choke %s" % job["id"], tuple(job["pt"]), "the passage %s holds" % uid))

        def overrun(p):
            return any(dist(pos(e), sq) + SIEGE_BB_OVERRUN_M < dist(p, sq) and dist(pos(e), p) < 80.0 for e in ground)

        def between(p):
            return dist(p, sq) < dist(ref, sq) - 10.0
        ok = [k for k in cands if between(k[1]) and not overrun(k[1])]
        cur = self.bb
        if cur is not None and cur[0] != "square" and any(k[0] == cur[0] for k in ok):
            return next(k for k in ok if k[0] == cur[0])
        if ok:
            return min(ok, key=lambda k: dist(k[1], ref))
        return ("square", sq, "the square")

    def behind_block(self, bpt, d, ground, clear_m):
        """Z13z11f: walkable point d metres (or more) behind the blockade along the street to the square, clear_m from
        every ground enemy inside; the square if none."""
        pts = self.street_line(bpt)
        L = self.route_len(pts)
        k = d
        while k < L:
            p = self.along(pts, k)
            if self.city_cell_ok(*p) and all(dist(p, pos(e)) >= clear_m for e in ground):
                return p
            k += 5.0
        return tuple(self.city.plaza)

    def bb_plan(self, st, inside_foes, sectors, top):
        """Z13z11f: spots behind the next street blockade: {id: (spot, words)} for every own missile unit on the ground
        inside (role inner_missile, not on the wall) and the general. Sticky per unit while the blockade stays and the
        spot stays clear."""
        if not SIEGE_BEHIND_BLOCK or self.city is None:
            return {}
        key, bpt, what = self.street_blockade(st, inside_foes, sectors, top)
        if self.bb is None or self.bb[0] != key:
            self.log("Siege: the next street blockade is %s at (%.0f, %.0f): missiles on the ground right behind it, the "
                     "general behind them (owner rule)" % (what, bpt[0], bpt[1]))
        self.bb = (key, bpt, what)
        ground = [e for e in inside_foes if not TRIP.rt(e, "T01-549", "twai_tactics.Tactician.bb_plan") and not self.foe_on_wall(e)]
        miss = []
        gen = None
        for uid, (r, _g) in sorted(self.siege_roles.items()):
            u = st["by_id"].get(uid)
            if u is None or not self.alive(u) or u.get("routing") or u.get("kind") == "ship":
                continue
            if self.is_general(u):
                gen = u
            elif r == "inner_missile" and not self.own_on_wall(u) and self.city.wall_dist(*pos(u)) >= 6.0:
                miss.append(u)
        out = {}
        old = {uid: v for uid, v in self.bb_spot.items() if v[0] == key}
        taken = sorted(v[2] for uid, v in old.items() if uid in {m["id"] for m in miss})
        for u in miss:
            uid = u["id"]
            v = old.get(uid)
            if v is not None and all(dist(v[1], pos(e)) >= SIEGE_FOE_MIN_M for e in ground):
                out[uid] = (v[1], "missiles right behind %s, shoot from (%.0f, %.0f)" % (what, v[1][0], v[1][1]))
                continue
            slot = v[2] if v is not None else next(k for k in range(len(miss) + len(taken) + 1) if k not in taken)
            if v is None:
                taken.append(slot)
            p = self.behind_block(bpt, SIEGE_BB_MISSILE_M + SIEGE_BB_STEP_M * slot, ground, SIEGE_FOE_MIN_M)
            self.bb_spot[uid] = (key, p, slot)
            out[uid] = (p, "missiles right behind %s, shoot from (%.0f, %.0f)" % (what, p[0], p[1]))
        if gen is not None:
            uid = gen["id"]
            v = old.get(uid)
            if v is not None and all(dist(v[1], pos(e)) >= SIEGE_BB_GEN_CLEAR_M for e in ground):
                p = v[1]
            else:
                n = (max(taken) + 1) if taken else 0
                d = max(SIEGE_BB_GEN_M, SIEGE_BB_MISSILE_M + SIEGE_BB_STEP_M * n + 10.0)
                p = self.behind_block(bpt, d, ground, SIEGE_BB_GEN_CLEAR_M)
                self.bb_spot[uid] = (key, p, -1)
            out[uid] = (p, "General behind %s at (%.0f, %.0f), never in the fight (owner rule)" % (what, p[0], p[1]))
        return out

    def siege_general_spot(self, st, g, inside_foes, sectors, top):
        """Z13z10 (SIEGE_GENERAL_SAFE): the general's place in the siege defence: SIEGE_GENERAL_BEHIND_M towards the square
        from the real fight (own ground units in contact with ground enemies inside, else the enemy inside nearest to the
        square, else the main sector), at least SIEGE_GEN_CLEAR_M from every enemy inside on the ground; else the square."""
        c = self.city
        ground = [e for e in inside_foes if not TRIP.rt(e, "T01-551", "twai_tactics.Tactician.siege_general_spot") and not self.foe_on_wall(e)]
        own = [a for a in self.own(st) if a["id"] != g["id"] and not TRIP.rt(a, "T01-552", "twai_tactics.Tactician.siege_general_spot") and a.get("kind") != "ship"
               and not self.own_on_wall(a)]
        fight = [a for a in own if any(dist(pos(a), pos(e)) < CONTACT for e in ground)]
        if fight:
            ref, what = centroid(pos(a) for a in fight), "the fight of %s" % ", ".join(a["id"] for a in fight[:3])
        elif ground:
            e = min(ground, key=lambda f: dist(pos(f), c.plaza))
            ref, what = pos(e), "the enemy %s inside" % e["id"]
        elif sectors:
            ref, what = self.main_sector(sectors)["pt"], "the main fight sector"
        else:
            gt = top[0]
            return self.inner_spot(gt, SIEGE_BLOCK_IN_M + 60.0), "General behind the reserve at %s" % gt["name"]
        for d in (SIEGE_GENERAL_BEHIND_M, SIEGE_GENERAL_BEHIND_M + 30.0, SIEGE_GENERAL_BEHIND_M + 60.0):
            p = self.behind_spot(ref, d, ground)
            if p is not None and all(dist(p, pos(e)) >= SIEGE_GEN_CLEAR_M for e in ground):
                return p, "General %d m behind the fight at (%.0f, %.0f) (%s), never in the first line (owner rule)" % (
                    d, ref[0], ref[1], what)
        return tuple(c.plaza), "General at the square (no safe place behind %s)" % what

    def behind_spot(self, pt, d, inside_foes):
        """Z13y: walkable point about d metres from pt towards the square, at least 30 m from enemies inside on the ground."""
        c = self.city
        a, b = tuple(pt), tuple(c.plaza)
        L = dist(a, b)
        ground = [e for e in inside_foes if not self.foe_on_wall(e)]
        if L > 1.0:
            for k in (d, d - 10.0, d + 10.0, d - 20.0, d + 20.0, d + 35.0):
                if k <= 5.0 or k >= L:
                    continue
                p = (a[0] + (b[0] - a[0]) * k / L, a[1] + (b[1] - a[1]) * k / L)
                if self.city_cell_ok(*p) and all(dist(p, pos(e)) >= 30.0 for e in ground):
                    return p
        return self.foot_spot(pt)

    def reserve_spot(self, s, j):
        """Z13y: place of the j-th reserve unit at fight sector s: behind the block of a ram gate, else at the foot of the
        wall below the sector, SIEGE_RESERVE_STEP_M apart along the wall."""
        if s["kind"] == "ram" and s.get("gate"):
            g = {x["name"]: x for x in self.city.gates}.get(s["gate"])
            if g is not None:
                return self.inner_spot(g, SIEGE_BLOCK_IN_M + 25.0 + SIEGE_RESERVE_STEP_M * j)
        q = s["pt"]
        if j:
            q = SG.walk_offset(self.city, s["pt"], SIEGE_RESERVE_STEP_M * j) or s["pt"]
        return self.foot_spot(q)

    def is_testudo(self, e):
        """Z13z4 (owner G13w3: no arrows wasted on a testudo, the Romans use it often): the bridge reports the enemy's
        current special ability (20th state field)."""
        return "testudo" in str(e.get("ability") or "").lower()

    def below_targets(self, u, rng, foes, sectors):
        """Z13z4 (owner G13w3): targets of missiles below the wall, best first: siege equipment that burns (towers,
        ladders, tortoises), ladder enemies, enemies on the wall, in the city, a ram's crew, the rest outside; a testudo
        only when nothing else is in range. Within one class the one nearest to the main fight (focus fire)."""
        r = SIEGE_IN_RANGE_K * rng
        cand = [e for e in foes if dist(pos(e), pos(u)) <= r and not TRIP.rt(e, "T01-553", "twai_tactics.Tactician.below_targets")]
        if not cand:
            return []
        s0 = self.main_sector(sectors) if sectors else None
        fp = s0["pt"] if s0 else pos(u)
        lad = {e["id"] for e in self.ladder_foes}
        return sorted(cand, key=lambda e: (self.below_class(e, lad) + (10 if self.is_testudo(e) else 0),
                                           dist(pos(e), fp)))

    def below_class(self, e, lad=None):
        k = (self.carriers.get(e["id"]) or {}).get("kind")
        if k and k != "ram":
            return 0
        if e["id"] in (lad if lad is not None else {f["id"] for f in self.ladder_foes}):
            return 1
        if self.foe_on_wall(e):
            return 2
        if self.city is not None and self.city.is_inside(e["x"], e["z"]) is True:
            return 3
        return 4 if k == "ram" else 5

    def below_why(self, e):
        c = self.below_class(e)
        w = ["siege equipment", "at a ladder", "on the wall", "in the city", "ram crew", "outside"][c]
        return w + (", testudo" if self.is_testudo(e) else "")

    def near_fight_spot(self, u, pt, rng, wall_m=None):
        """Z13y: place for missiles below near the fight: inside, walkable, 12 m or more from the wall, not at a gate,
        within 0.8 * range of pt and at least SIEGE_FOE_MIN_M from it. The one nearest to the unit, or None.
        Z13z11: wall_m = the least distance from the wall (default 12 m; the down spot uses SIEGE_DOWN_WALL_M)."""
        c = self.city
        best = None
        wm = 12.0 if wall_m is None else wall_m
        for ix in range(-12, 13):
            for iz in range(-12, 13):
                p = (pt[0] + ix * 10.0, pt[1] + iz * 10.0)
                d = dist(p, pt)
                if d > 0.8 * rng or d < SIEGE_FOE_MIN_M:
                    continue
                if not self.city_cell_ok(*p) or c.is_inside(*p) is not True or c.wall_dist(*p) < wm:
                    continue
                if any(dist(p, g["pos"]) < SIEGE_GATE_NO_M for g in c.gates):
                    continue
                k = dist(p, pos(u))
                if best is None or k < best[0]:
                    best = (k, p)
        return best[1] if best else None

    def breach_points(self, st, foes, inside_foes, wall_foes):
        """Z13z: the ways into the city this tick, as (point, why): enemies on the wall or in the city, ladder enemies, a
        docked tower (deck ETA <= SIEGE_BREACH_ETA_S) with enemy foot outside within SIEGE_BREACH_FOOT_M of its dock, a
        broken gate with enemy foot outside within SIEGE_GATE_FOOT_M. Empty: the attacker cannot get in now."""
        c = self.city
        pts = []
        for e in wall_foes:
            pts.append((pos(e), "enemy %s on the wall" % e["id"]))
        for e in inside_foes:
            if not self.foe_on_wall(e):
                pts.append((pos(e), "enemy %s in the city" % e["id"]))
        for e in self.ladder_foes:
            if (self.carriers.get(e["id"]) or {}).get("kind") in ("tower", "ram", "engine"):
                continue   # a tower or ram crew at the foot of the wall: the docked tower counts below, the ram is no way in
            pts.append((pos(e), "enemy %s at a ladder" % e["id"]))
        out_foot = [e for e in foes if self.foe_is_foot(e) and c.is_inside(e["x"], e["z"]) is not True
                    and not self.foe_on_wall(e)]
        for th in self.dock_threats:
            if th["kind"] != "tower" or th["eta"] is None or th["eta"] > SIEGE_BREACH_ETA_S:
                continue
            near = [e for e in out_foot if dist(pos(e), th["dock"]) < SIEGE_BREACH_FOOT_M]
            if near:
                pts.append((tuple(th["dock"]), "tower of %s docked, %s near it" % (th["eid"], near[0]["id"])))
        for g in c.gates:
            b = (st.get("buildings") or {}).get(g.get("k"))
            if b and b.get("health") is not None and b["health"] <= SG.ATT_GATE_OPEN_HEALTH:
                near = [e for e in out_foot if dist(pos(e), g["pos"]) < SIEGE_GATE_FOOT_M]
                if near:
                    pts.append((tuple(g["pos"]), "%s broken, %s near it" % (g["name"], near[0]["id"])))
        return pts

    @staticmethod
    def ladder_keep_m():
        """Z13z6: a new wall place keeps this far from every ladder enemy and way in (beyond the come-down radius, else
        the missiles would go up and come down again at once)."""
        return max(SIEGE_LADDER_THREAT_M, SIEGE_WALL_DOWN_M + 15.0) if SIEGE_WALL_DOWN_ON else SIEGE_LADDER_THREAT_M

    def wall_down_threat(self, u, wall_foes, inside_foes):
        """Z13z6: why missiles on the wall must come down now, or None. Enemy foot on the wall, at a ladder (not a tower or
        ram crew) or a way in (breach point) within SIEGE_WALL_DOWN_M of the unit, enemy foot in the city within
        SIEGE_WALL_DOWN_CITY_M. None while an enemy on the wall is already within SIEGE_WALL_THREAT_M (melee: a march
        order gets them hit in the back, Z1b) and for enemies that are no foot (cavalry, missiles, artillery)."""
        p = pos(u)
        if any(dist(pos(e), p) < (SIEGE_WALL_CONTACT_M if SIEGE_WALL_CLOSE_DOWN else SIEGE_WALL_THREAT_M) for e in wall_foes):
            return None
        best = None
        for e in wall_foes:
            d = dist(pos(e), p)
            if self.foe_is_foot(e) and d <= SIEGE_WALL_DOWN_M and (best is None or d < best[0]):
                best = (d, "enemy foot %s on the wall %.0f m away" % (e["id"], d))
        for e in self.ladder_foes:
            if (self.carriers.get(e["id"]) or {}).get("kind") in ("tower", "ram", "engine"):
                continue
            d = dist(pos(e), p)
            if d <= SIEGE_WALL_DOWN_M and (best is None or d < best[0]):
                best = (d, "enemy foot %s at a ladder %.0f m away" % (e["id"], d))
        for bp, why in self.breach_pts:
            d = dist(bp, p)
            if d <= SIEGE_WALL_DOWN_M and (best is None or d < best[0]):
                best = (d, "way in %.0f m away: %s" % (d, why))
        for e in inside_foes:
            if e in wall_foes or not self.foe_is_foot(e):
                continue
            d = dist(pos(e), p)
            if d <= SIEGE_WALL_DOWN_CITY_M and (best is None or d < best[0]):
                best = (d, "enemy foot %s in the city %.0f m away" % (e["id"], d))
        return None if best is None else best[1]

    def skirmish_step(self, st, foes, sectors):
        """Z13z (owner G13u2): missiles (on the wall or below) within SIEGE_SKIRMISH_R of a way in switch to skirmish
        (bridge cap skirmish) so that they are not caught in melee; once no way in has been near for SIEGE_BREACH_CLEAR_S,
        skirmish off and back onto the wall grid (SG.grid_spot) if they are not on the wall."""
        if not (SIEGE_SKIRMISH_ON and self.cap("skirmish")):
            self.skirm = {}
            return
        now = st["tick"]
        for u in self.own(st):
            uid = u["id"]
            if TRIP.rt_item(u, "T01-554", "twai_tactics.Tactician.skirmish_step") or not is_missile(self.eff_role(u)):
                continue
            if self.siege_roles.get(uid, ("",))[0] not in ("wall", "inner_missile"):
                continue
            if SIEGE_DOWN_LOCK and uid in self.down_lock and uid not in self.came_down:
                continue      # Z13z10: going down: no other order until below
            r = SIEGE_SKIRMISH_R + (SIEGE_SKIRMISH_KEEP_M if uid in self.skirm else 0.0)   # hysteresis at the edge
            near = [(dist(p, pos(u)), w) for p, w in self.breach_pts if dist(p, pos(u)) < r]
            if near:
                if uid not in self.skirm:
                    d, w = min(near)
                    self.extra_lines.append("o=%s,skirmish,1" % uid)
                    self.log("Siege: missiles %s skirmish (%s, %.0f m away): the game keeps them out of melee" % (uid, w, d))
                self.skirm[uid] = now
            elif uid in self.skirm and now - self.skirm[uid] >= SIEGE_BREACH_CLEAR_S:
                self.skirm.pop(uid)
                self.extra_lines.append("o=%s,skirmish,0" % uid)
                self.regrid(st, u, foes, sectors)
        for uid in [k for k in self.skirm if k not in st["by_id"] or not self.alive(st["by_id"][k])]:
            self.skirm.pop(uid)

    def regrid(self, st, u, foes, sectors):
        """Z13z: a missile unit whose way in is gone goes back onto a free place of the wall grid (occupy_zone), near the
        nearest attack point or the enemy outside, away from every way in that is still open."""
        uid, now = u["id"], st["tick"]
        r = self.siege_roles.get(uid, ("",))[0]
        if r == "wall" and self.own_on_wall(u):
            self.log("Siege: missiles %s skirmish off (no way in within %d m for %d s), stay on the wall" % (
                uid, SIEGE_SKIRMISH_R, SIEGE_BREACH_CLEAR_S))
            return
        if SIEGE_DOWN_STAY and uid in self.came_down:
            self.log("Siege: missiles %s skirmish off, stay below (they came down once, owner: down once and stay below)" % uid)
            return
        if not self.zone_ok():
            self.log("Siege: missiles %s skirmish off, stay below (no occupy_zone in the bridge)" % uid)
            return
        rng = self.unit_range(u)
        if sectors:
            focus = min(sectors, key=lambda s: dist(s["pt"], pos(u)))["pt"]
        else:
            out = [e for e in foes if self.foe_is_foot(e) and self.city.is_inside(e["x"], e["z"]) is not True]
            focus = self.wall_point(*centroid(pos(e) for e in sorted(
                out, key=lambda e: self.city.wall_dist(e["x"], e["z"]) or 1e9)[:3])) if out else None
        taken = [h for k, h in self.siege_home.items() if k != uid and self.siege_roles.get(k, ("",))[0] == "wall"]
        avoid = [p for p, _w in self.breach_pts]
        am = SIEGE_SKIRMISH_R + SIEGE_SKIRMISH_KEEP_M + 10.0
        spot = SG.grid_spot(self.city, focus, rng, avoid, am, taken, SIEGE_GRID_M, pos(u), SIEGE_GRID_M)
        if spot is None and focus is not None:
            spot = SG.grid_spot(self.city, None, rng, avoid, am, taken, SIEGE_GRID_M, pos(u), SIEGE_GRID_M)
        if spot is None:
            self.log("Siege: missiles %s skirmish off, no free place on the wall grid: stay below" % uid)
            return
        self.siege_roles[uid] = ("wall", None)
        self.siege_home[uid] = spot
        for m in (self.siege_down, self.wall_track, self.wall_shift, self.zone_up, self.zone_sent, self.wall_held):
            m.pop(uid, None)
        self.wall_halted.discard(uid)
        self.wall_seen_t[uid] = now
        self.log("Siege: missiles %s back onto the wall grid at (%.0f, %.0f) (no way in within %d m for %d s, skirmish off)" % (
            uid, spot[0], spot[1], SIEGE_SKIRMISH_R, SIEGE_BREACH_CLEAR_S))

    def missiles_to_wall(self, st, foes, inside_foes, sectors):
        """Z13y (owner G13u: an archer unit stood idle at the square, "better send it onto the wall"): missiles below
        go up onto a free walkway place near the fight, missiles on a quiet wall section move along the wall to the fight.
        Only with occupy_zone (a point move does not climb). The place is at least SIEGE_ARCHER_CLEAR_M from every tower
        dock and SIEGE_LADDER_THREAT_M from every ladder enemy."""
        now = st["tick"]
        ms0 = self.main_sector(sectors)
        focus = ms0["pt"] if ms0 else None
        if focus is None:
            outside = [e for e in foes if self.foe_is_foot(e) and self.city.is_inside(e["x"], e["z"]) is not True]
            if not outside:
                return
            near = sorted(outside, key=lambda e: self.city.wall_dist(e["x"], e["z"]) or 1e9)[:3]
            c0 = centroid(pos(e) for e in near)
            focus = self.wall_point(*c0)
            if focus is None:
                return
        docks = [tuple(d["dock"]) for d in self.dock_threats]
        lad = [pos(e) for e in self.ladder_foes] + [p for p, _w in self.breach_pts]   # Z13z: and every way in
        lad += list(self.out_bad)   # Z13z5: places whose way up led a unit out of the city
        taken = [h for k, h in self.siege_home.items() if self.siege_roles.get(k, ("",))[0] == "wall"]
        wall_foes_now = [e for e in foes if self.foe_on_wall(e)]
        for uid, (r, _g) in sorted(self.siege_roles.items()):
            u = st["by_id"].get(uid)
            if u is None or not is_missile(self.eff_role(u)) or u["routing"]:
                continue
            if uid in self.skirm:
                continue   # Z13z: skirmishes near a way in; back onto the wall grid by skirmish_step
            ammo = u.get("ammo")
            if ammo is not None and ammo <= 0:
                continue
            rng = self.unit_range(u)
            here = self.siege_home.get(uid) if r == "wall" else pos(u)
            here = here or pos(u)
            if sectors:
                # the nearest attack point, not the main one (G13u scene: the West wall archers must not walk to the ram)
                focus = min(sectors, key=lambda s: dist(s["pt"], here))["pt"]
            if r == "inner_missile":
                if any(dist(pos(e), pos(u)) < 60.0 for e in inside_foes if not self.foe_on_wall(e)):
                    continue   # enemies in the city near it: it shoots from below
                dn = self.siege_down.get(uid)
                if dn is not None and now - dn[1] < SIEGE_MISSILE_UP_WAIT_S:
                    continue
                if SIEGE_ARCHER_DOWN and (self.ladder_foes or wall_foes_now or any(
                        th.get("eta") is not None and th["eta"] <= SIEGE_ARCHER_SHIFT_S for th in self.dock_threats)):
                    continue   # Z13z4: while ladders, docks or enemies on the wall are there, missiles stay below
                spot = SG.free_wall_spot(self.city, focus, rng, docks, self.archer_clear(u), taken, 20.0, pos(u), lad,
                                         self.ladder_keep_m())
                if spot is None:
                    continue
                self.siege_roles[uid] = ("wall", None)
                self.siege_home[uid] = spot
                self.siege_down.pop(uid, None)
                self.wall_track.pop(uid, None)
                self.wall_seen_t[uid] = now
                taken.append(spot)
                self.log("Siege: missiles %s go up onto the wall at (%.0f, %.0f), %.0f m from the fight at (%.0f, %.0f)" % (
                    uid, spot[0], spot[1], dist(spot, focus), focus[0], focus[1]))
            elif r == "wall" and uid not in self.wall_shift:
                home = self.siege_home.get(uid) or pos(u)
                seen = self.wall_seen_t.setdefault(uid, now)
                if now - seen < SIEGE_IDLE_WALL_S or dist(home, focus) <= 0.85 * rng + 30.0:
                    continue   # an attack point is within its reach: it waits there
                if SIEGE_ARCHER_DOWN:
                    # Z13z4 (owner G13w3: the two southern units hardly shot): down and inside to the fight
                    self.siege_roles[uid] = ("inner_missile", None)
                    self.siege_down[uid] = ("quiet wall section, the fight is out of reach", now)
                    self.wall_track.pop(uid, None)
                    self.log("Siege: missiles %s on a quiet wall section (no enemy in range for %d s) come down and go inside "
                             "to the fight at (%.0f, %.0f)" % (uid, SIEGE_IDLE_WALL_S, focus[0], focus[1]))
                    continue
                spot = SG.free_wall_spot(self.city, focus, rng, docks, self.archer_clear(u),
                                         [t for t in taken if dist(t, home) > 1.0], 20.0, home, lad, self.ladder_keep_m())
                if spot is None:
                    continue
                self.siege_home[uid] = spot
                self.wall_shift[uid] = now
                self.wall_seen_t[uid] = now
                self.wall_track.pop(uid, None)
                taken.append(spot)
                self.log("Siege: missiles %s on a quiet wall section (no enemy in range for %d s) move along the wall to "
                         "(%.0f, %.0f), %.0f m from the fight" % (uid, SIEGE_IDLE_WALL_S, spot[0], spot[1], dist(spot, focus)))

    def ship_ids(self, st):
        return {u["id"] for u in st["units"] if u["side"] == "A" and u["kind"] == "ship"}

    def ship_range(self, u):
        return db_range(self.db, u) or u.get("range") or 100

    def outside_step(self, st, foes, used):
        """Z13z5 (G13w4: occupy_zone sent A1.11 to a wall place 100 m from the next door; the game walked it through the West
        gate, outside along the wall, where it stood 70 s, shot nothing, and was caught in melee by the enemy general):
        a foot unit of the defence that stands outside the walls for SIEGE_OUT_S goes back in through the nearest gate (run,
        missiles with skirmish on). A wall place whose way up led out is not used again (out_bad), the missile unit gets a
        new place later (inner_missile)."""
        c, now = self.city, st["tick"]
        groups = []
        for u in self.own(st):
            uid = u["id"]
            if uid in used or TRIP.rt_item(u, "T01-556", "twai_tactics.Tactician.outside_step") or u.get("kind") == "ship":
                self.out_t.pop(uid, None)
                continue
            r = self.siege_roles.get(uid, ("",))[0]
            role = self.eff_role(u)
            if r in ("cav", "general", "game_ai", "artillery") or is_cav(role) or role in ("artillery", "elephant", "chariot") \
                    or (uid in self.sally and uid in self.directives):
                self.out_t.pop(uid, None)
                continue
            out = (self.outside_sure(u["x"], u["z"]) and self.elevated(u) is not True
                   and (c.wall_dist(u["x"], u["z"]) or 0.0) > SIEGE_OUT_WALL_M)
            if not out:
                if uid in self.out_told:
                    self.log("Siege: %s is back inside the city at (%.0f, %.0f)" % (uid, u["x"], u["z"]))
                    self.out_told.discard(uid)
                self.out_t.pop(uid, None)
                continue
            t0 = self.out_t.setdefault(uid, now)
            if now - t0 < SIEGE_OUT_S:
                continue
            g = min(c.gates, key=lambda q: dist(q.get("outside") or q["pos"], pos(u)))
            tg = self.inner_spot(g, SIEGE_BLOCK_IN_M)
            if uid in self.skirm:
                self.skirm[uid] = now   # skirmish stays on while it is outside
            if uid not in self.out_told:
                self.out_told.add(uid)
                home = self.siege_home.get(uid)
                if r == "wall" and home is not None:
                    self.out_bad.append(tuple(home))
                    self.siege_home.pop(uid, None)
                    self.zone_up.pop(uid, None)
                    self.zone_sent.pop(uid, None)
                    self.wall_track.pop(uid, None)
                    if is_missile(role):
                        self.siege_roles[uid] = ("inner_missile", None)
                        self.siege_down[uid] = ("its way up led out of the city", now)
                    else:
                        self.siege_roles[uid] = ("reserve", None)
                self.log("Siege: %s stands outside the walls at (%.0f, %.0f) for %d s%s: back in through %s (run)%s" % (
                    uid, u["x"], u["z"], now - t0, " (its wall place (%.0f, %.0f) is not used again)" % tuple(home)
                    if (r == "wall" and home is not None) else "", g["name"],
                    ", skirmish on" if is_missile(role) and self.cap("skirmish") else ""))
                if is_missile(role) and self.cap("skirmish") and uid not in self.skirm:
                    self.extra_lines.append("o=%s,skirmish,1" % uid)
                    self.skirm[uid] = now
            way = [list(g["outside"])] if g.get("outside") and dist(pos(u), g["outside"]) > 15.0 else []
            way.append(list(g["pos"]))
            groups.append({"name": "Back in %s" % uid, "units": [uid], "task": "move", "to": list(tg), "shape": "free",
                           "positions": [{"unit": uid, "x": tg[0], "z": tg[1]}], "waypoints": way, "run": True})
            self.notes[uid] = "outside the walls: back in through %s" % g["name"]
            used.add(uid)
        return groups

    def siege_ships(self, st, used):
        """In a siege the tactician commands the ships: they stay at their starting place in the harbour and shoot from
        there (targets within range only, never an approach)."""
        groups = []
        if SIEGE_SHIP_HANDOVER:
            groups += self.ship_handover(st, used)
        elif SIEGE_SHIPS_LAND:
            self.ship_landing(st)
        if not SIEGE_SHIPS_COMMAND:
            ships = sorted(x["id"] for x in st["units"] if x["side"] == "A" and x["kind"] == "ship" and x["men"] > 0)
            for uid in ships:
                if uid not in self.ship_land and uid not in self.ship_hand:
                    self.notes[uid] = "ship, with the game AI"
            if ships and not self.ships_told:
                self.ships_told = True
                self.log("Siege: ships %s stay with the game AI (the executor never commands ships)%s" % (
                    ", ".join(ships), "; TWAI only sails them in front of the town's beach, then the game AI lands them"
                    if SIEGE_SHIP_HANDOVER else "; only the landing move goes to them directly" if SIEGE_SHIPS_LAND else ""))
            return groups
        foes = [e for e in st["units"] if e["side"] == "E" and e["men"] > 0 and not e["routing"]
                and e.get("visible") is not False]
        for u in sorted((x for x in st["units"] if x["side"] == "A" and x["kind"] == "ship" and x["men"] > 0),
                        key=lambda x: x["id"]):
            uid = u["id"]
            if uid in used:
                continue
            home = self.ship_home.setdefault(uid, pos(u))
            tgt = [e for e in foes if dist(pos(e), pos(u)) <= SIEGE_IN_RANGE_K * self.ship_range(u)]
            if tgt:
                e = min(tgt, key=lambda f: dist(pos(f), pos(u)))
                groups.append({"name": "Ship %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                               "on_target_lost": "halt"})
                self.notes[uid] = "ship in the harbour, shoots %s" % e["id"]
            elif dist(pos(u), home) > 8.0:
                groups.append({"name": "Ship %s" % uid, "units": [uid], "task": "move", "to": list(home),
                               "shape": "free", "positions": [{"unit": uid, "x": home[0], "z": home[1]}]})
                self.notes[uid] = "ship back to its place in the harbour"
            else:
                groups.append({"name": "Ship %s" % uid, "units": [uid], "task": "halt"})
                self.notes[uid] = "ship holds its place in the harbour"
            used.add(uid)
        return groups

    def landing_points(self, u):
        """Z13z9 (owner 09.11.: "ships beach only at predefined points, always a sand beach"; 15:45: "not simply the
        nearest one, that can land in the middle of nowhere, but the town's beach, so that they can defend there: line
        type 36 beach_landing_fort_approach"): only points on the game's beach landing lines (type 19, the beaching marker
        of every coast landing tile). A beach belongs to the town when a beach-to-town approach line (type 36) has one end
        within SIEGE_LAND_LINK_M of it and its other end within SIEGE_LAND_TOWN_M of the wall; the point is where the
        approach starts. Ranked: town beaches by the approach's town end (nearest to the wall first), then the other
        beaches by their distance to the wall; the ship's way counts only a little (a fifth). At most 3 within
        SIEGE_LAND_MAX_M."""
        c = self.city
        hl = getattr(c, "hint_lines", None) or {}
        lines = hl.get(19) or []
        apps = [pl for pl in hl.get(36) or [] if len(pl) >= 2]

        def wd(p):
            try:
                return c.wall_dist(*p) if getattr(c, "walled", True) else dist(p, c.plaza)
            except Exception:  # noqa
                return dist(p, c.plaza)

        def near(pl, p):
            best = None
            for k in range(len(pl) - 1):
                q = SG.seg_point(p, pl[k], pl[k + 1])
                if best is None or dist(q, p) < dist(best, p):
                    best = q
            return best
        out = []
        for pl in lines:
            if len(pl) < 2:
                continue
            link = None
            for ap in apps:
                for beach_end, town_end in ((ap[0], ap[-1]), (ap[-1], ap[0])):
                    q = near(pl, beach_end)
                    if dist(q, beach_end) <= SIEGE_LAND_LINK_M and wd(town_end) <= SIEGE_LAND_TOWN_M:
                        if link is None or wd(town_end) < link[0]:
                            link = (wd(town_end), q)
            if link is not None:
                town, q = link
            else:
                q = min((near(pl, p) for p in pl), key=wd)
                town = 1000.0 + wd(q)
            if dist(q, pos(u)) > SIEGE_LAND_MAX_M:
                continue
            out.append((town + dist(q, pos(u)) / 5.0, q, link is not None))
        out.sort(key=lambda t: t[0])
        self.land_town = [x[2] for x in out[:3]]
        return [q for _sc, q, _t in out[:3]]

    def landing_point(self, u, goal=None):
        """Z13z7: where a defender ship lands its troops: the point of a beach landing line (hint type 19) nearest to the
        town's entry without wall (type 30), else to the square; at most SIEGE_LAND_MAX_M from the ship. None if none."""
        c = self.city
        lines = (getattr(c, "hint_lines", None) or {}).get(19) or []
        if not lines:
            return None
        ent = [c.nodes[i]["c"] for i in (getattr(c, "entries", None) or []) if i in getattr(c, "nodes", {})]
        if goal is None:
            goal = ent[0] if ent else tuple(c.plaza)
        best = None
        for pl in lines:
            for k in range(len(pl) - 1):
                a, b = pl[k], pl[k + 1]
                L = dist(a, b)
                for i in range(int(L / 8.0) + 1):
                    t = 0.0 if L <= 0 else min(1.0, i * 8.0 / L)
                    q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    if dist(q, pos(u)) > SIEGE_LAND_MAX_M:
                        continue
                    d = dist(q, goal)
                    if best is None or d < best[0]:
                        best = (d, q)
        return best[1] if best else None

    def beach_target(self, u):
        """Z13z11b: (beach point, water point SHIP_OFF_M off it on the ship's side, land point SHIP_INLAND_M inland along the
        beach-to-town approach) for the town's beach of landing_points, or None."""
        c = self.city
        pts = self.landing_points(u) if c is not None else []
        if not pts:
            q = self.landing_point(u) if c is not None else None
            if q is None:
                return None
        else:
            q = pts[0]
        hl = getattr(c, "hint_lines", None) or {}
        seg = None
        for pl in hl.get(19) or []:
            for k in range(len(pl) - 1):
                p = SG.seg_point(q, pl[k], pl[k + 1])
                if seg is None or dist(p, q) < seg[0]:
                    seg = (dist(p, q), pl[k], pl[k + 1])
        if seg is not None and dist(seg[1], seg[2]) > 0.5:
            t = norm(seg[2][0] - seg[1][0], seg[2][1] - seg[1][1])
            n = (-t[1], t[0])
            if (u["x"] - q[0]) * n[0] + (u["z"] - q[1]) * n[1] < 0:
                n = (-n[0], -n[1])        # the ship's side of the beach line is the water
        else:
            n = norm(u["x"] - q[0], u["z"] - q[1])
        off = (q[0] + n[0] * SHIP_OFF_M, q[1] + n[1] * SHIP_OFF_M)
        land = None
        for ap in hl.get(36) or []:
            if len(ap) < 2:
                continue
            for a_end, b_end in ((ap[0], ap[1]), (ap[-1], ap[-2])):
                if dist(a_end, q) <= SIEGE_LAND_LINK_M:
                    d = norm(b_end[0] - a_end[0], b_end[1] - a_end[1])
                    cand = (a_end[0] + d[0] * SHIP_INLAND_M, a_end[1] + d[1] * SHIP_INLAND_M)
                    if land is None or dist(a_end, q) < land[0]:
                        land = (dist(a_end, q), cand)
        if land is not None:
            land = land[1]
        else:
            land = (q[0] - n[0] * SHIP_INLAND_M, q[1] - n[1] * SHIP_INLAND_M)
        return q, off, land

    def army_point(self, st, skip=()):
        """Z13z11d: where the rest of the army stands: the centre of the own land units (not the ones in skip), moved inside
        the walls in a siege (fb_inside); without land units the square."""
        own = [x for x in self.own(st) if x["id"] not in skip and not TRIP.rt(x, "T01-558", "twai_tactics.Tactician.army_point")]
        c = self.city
        if not own:
            return tuple(c.plaza) if c is not None else (self.start_center or (0.0, 0.0))
        p = centroid(pos(x) for x in own)
        if c is not None:
            p = self.fb_inside(p) if self.outside_point(*p) else p
        return p

    def join_groups(self, st, used):
        """Z13z11d (SHIP_JOIN): landed troops run to the rest of the army."""
        out, now = [], st["tick"]
        jn = self.ship_join
        for uid in list(jn):
            u = st["by_id"].get(uid)
            r = jn[uid]
            if u is None or not self.alive(u) or u.get("kind") == "ship":
                jn.pop(uid)
                continue
            if r.get("gather") and LND.gather_step(self, st, uid, r):   # LND1 fix 11.12. (LND1_GATHER_ON): the gather is open
                jn.pop(uid)
                continue
            if not r.get("gather") and (dist(pos(u), r["to"]) <= SHIP_JOIN_M or now - r["t"] >= SHIP_JOIN_MAX_S):
                jn.pop(uid)
                self.log("Siege: the landed troops %s are with the army (%.0f m from it): a role like any land unit" % (
                    uid, dist(pos(u), r["to"])))
                continue
            out.append({"name": "Join %s" % uid, "units": [uid], "task": "move", "to": list(r["to"]), "shape": "free",
                        "positions": [{"unit": uid, "x": r["to"][0], "z": r["to"][1]}], "run": True})
            self.notes[uid] = "landed troops run to the army at (%.0f, %.0f)" % r["to"]
            used.add(uid)
        return out

    def start_join(self, st, uid, why):
        if not SHIP_JOIN or uid in self.ship_join:
            return
        gp = LND.gather_point(self, st, uid)   # LND1 fix 11.12. (LND1_GATHER_ON): the landed troops of an attack gather first
        to = gp or self.army_point(st, skip=set(self.ship_join) | {uid})
        self.ship_join[uid] = {"t": st["tick"], "to": to, "gather": True} if gp else {"t": st["tick"], "to": to}
        self.hands_off.discard(uid)
        self.log("Siege: %s: TWAI takes the landed troops over at once and sends them at a run to the army at (%.0f, %.0f) "
                 "(owner rule)" % (why, to[0], to[1]))

    def hand_to_game(self, st, u, j, why):
        """Z13z11b/e: hand a ship to the game AI (plain release; LND1_OWN_ON: TWAI lands it itself)."""
        uid, now, land = u["id"], st["tick"], j["land"]
        if LND.LND1_OWN_ON:   # LND1 fix 08.12. (3): no release (it pulls the army), TWAI lands the ship itself (dismount)
            return LND.own_start(self, st, u, j, why)
        line = "o=%s,release" % uid   # LND1-OLD 09.12. (owner): the planner defend line here was removed (it took the army)
        how = "the game AI (release, no planner call in the bridge)"
        self.extra_lines.append(line)
        self.line_pass.add(line)
        self.hands_off.add(uid)
        j.update(stage="game", t=now, pg=pos(u), how="release")
        self.resend_at = now + 1   # E503R drift fix 09.12.: the executor sends every land unit's order again next tick
        if getattr(self, "ship_known", None) is None:
            self.ship_known = {x["id"] for x in st["units"] if x["side"] == "A"}
        self.log("Siege: ship %s %s: handed to %s, which steers it and lands the troops; TWAI gives it no order "
                 "until they stand on land (owner rule)" % (uid, why, how))

    def ship_handover(self, st, used=None):
        """Z13z11b (SIEGE_SHIP_HANDOVER): TWAI sails each own ship to a water point in front of the town's beach, then the
        game AI (planner, else plain release) steers it and lands the troops; once they stand on land TWAI leads them."""
        now = st["tick"]
        used = set() if used is None else used
        self.line_pass = set()
        if not hasattr(self, "ship_join"):
            self.ship_join = {}
        if not hasattr(self, "ship_self"):
            self.ship_self = set()
        known = getattr(self, "ship_known", None)
        if known is not None:
            # Z13z11d: after a hand-over every new own land unit (like a reinforcement) is landed troops: to the army
            for x in st["units"]:
                if x["side"] == "A" and x["kind"] != "ship" and x["men"] > 0 and x["id"] not in known:
                    known.add(x["id"])
                    self.start_join(st, x["id"], "new land unit %s at (%.0f, %.0f) after the ships were handed over" % (
                        x["id"], x["x"], x["z"]))
        for u in sorted((x for x in st["units"] if x["side"] == "A" and x["men"] > 0 and not x["routing"]
                         and (x["kind"] == "ship" or x["id"] in self.ship_hand)), key=lambda x: x["id"]):
            uid = u["id"]
            j = self.ship_hand.get(uid)
            if j is None:
                if u["kind"] != "ship" or SPT.fight_on(self, st):   # SEA port: while the ships fight no landing job starts
                    continue
                bt = (LND.city_target(self, st, u) if LND.LND1_CITY_ON else None) or self.beach_target(u)   # owner 09.12.
                if bt is None:
                    self.ship_hand[uid] = {"stage": "done", "t": now}
                    self.log("Siege: ship %s finds no beach landing line, stays with the game AI" % uid)
                    continue
                q, off, land = bt
                j = self.ship_hand[uid] = {"stage": "sail", "t": now, "q": q, "off": off, "land": land, "p0": pos(u),
                                           "chk": now, "pc": pos(u), "n": 0, "far": 0.0, "up": 0}
                self.log("Siege: ship %s sails to (%.0f, %.0f), %d m in front of the town's beach at (%.0f, %.0f), then the "
                         "game AI lands it (owner rule)" % (uid, off[0], off[1], SHIP_OFF_M, q[0], q[1]))
            st_ = j["stage"]
            landed = u["kind"] != "ship"          # Z13z11b: the bridge writes the live kind (no ship = troops unloaded)
            if st_ in ("sail", "game", "self"):
                j["up"] = j["up"] + 1 if landed else 0
                if j["up"] >= SHIP_LAND_TICKS:
                    j.update(stage="land", t=now)
                    self.log("Siege: the troops of %s are unloaded at (%.0f, %.0f) (no ship any more, a %s unit)" % (
                        uid, u["x"], u["z"], u["kind"]))
                    LND.LM.landed(self, st, uid)   # LND1 fix 13.12. (last metre): seconds from the planner hand-over to the landing
                    st_ = "land"
            if st_ == "sail":
                self.notes[uid] = "ship sails in front of the town's beach at (%.0f, %.0f)" % j["off"]
                d = dist(pos(u), j["off"])
                j["far"] = max(j["far"], dist(pos(u), j["p0"]))
                still = None
                if now - j["chk"] >= SHIP_SAIL_STILL_S:
                    still = dist(pos(u), j["pc"]) < 10.0
                    j["chk"], j["pc"] = now, pos(u)
                why = LND.sail_watch(self, st, u, j, d) if LND.LND1_SAIL_ON else None   # LND1 fix 08.12. (10)
                if why == "":
                    continue   # LND1 fix 08.12. (10): it sailed again (stood still, sails away) or sails its back leg
                if why:
                    pass       # LND1 fix 08.12. (10): it stands still near its water point: hand it over now
                elif d <= SHIP_ARRIVE_M:
                    why = "is in front of the beach (%.0f m from the point)" % d
                elif now - j["t"] >= SHIP_SAIL_MAX_S:
                    why = "did not get there in %d s (%.0f m left)" % (SHIP_SAIL_MAX_S, d)
                elif still and j["n"] >= 2:
                    why = "does not move any more (%.0f m left)" % d
                if why is None:
                    if j["n"] == 0 or still:
                        j["n"] += 1
                        import twai_exec as _X
                        ang = _X.bearing_towards(j["off"], j["q"]) or 0.0
                        wid = max(float(u.get("width") or 0.0), SIEGE_SHIP_WIDTH_M)
                        self.extra_lines.append("o=%s,move,%.1f,%.1f,run,%.0f,%.0f" % (uid, j["off"][0], j["off"][1], ang, wid))
                        if j["n"] > 1:
                            self.log("Siege: ship %s stood still, sails again to (%.0f, %.0f) (try %d)" % (
                                uid, j["off"][0], j["off"][1], j["n"]))
                    continue
                if SHIP_SELF_LAND and not LND.LND1_OWN_ON and len(self.ship_self) < SHIP_SELF_N:
                    self.ship_self.add(uid)
                    j.update(stage="self", t=now, chk=now, pc=pos(u), n=0)
                    self.log("Siege: ship %s %s: TWAI sails it itself straight onto the beach at (%.0f, %.0f), run, facing the "
                             "land (owner rule: TWAI steers the landing; the game AI only if it does not land in %d s)" % (
                                 uid, why, j["q"][0], j["q"][1], SHIP_SELF_MAX_S))
                    st_ = "self"
                else:
                    self.hand_to_game(st, u, j, why)
                    continue
            if st_ == "self" and LND.LND1_OWN_ON:   # LND1 fix 08.12. (3): the own landing (dismount), no beach run
                LND.own_step(self, st, u, j)
                continue
            if st_ == "self":
                self.notes[uid] = "TWAI sails the ship onto the beach at (%.0f, %.0f) to land the troops" % j["q"]
                still = None
                if now - j["chk"] >= SHIP_SELF_STILL_S:
                    still = dist(pos(u), j["pc"]) < 5.0
                    j["chk"], j["pc"] = now, pos(u)
                if now - j["t"] >= SHIP_SELF_MAX_S or (still and j["n"] >= 2):
                    self.hand_to_game(st, u, j, "did not land by itself in %d s (%.0f m from the beach point)" % (
                        now - j["t"], dist(pos(u), j["q"])))
                    continue
                if j["n"] == 0 or still:
                    j["n"] += 1
                    import twai_exec as _X
                    ang = _X.bearing_towards(pos(u), j["land"]) or 0.0
                    wid = max(float(u.get("width") or 0.0), SIEGE_SHIP_WIDTH_M)
                    self.extra_lines.append("o=%s,move,%.1f,%.1f,run,%.0f,%.0f" % (uid, j["q"][0], j["q"][1], ang, wid))
                    if j["n"] > 1:
                        self.log("Siege: ship %s stood still before the beach, sails onto it again (try %d)" % (uid, j["n"]))
                continue
            if st_ == "game":
                self.notes[uid] = "ship with the game AI (%s), lands its troops" % j.get("how")
                if (j.get("how") == "planner" and now - j["t"] >= SHIP_GAME_CHECK_S
                        and dist(pos(u), j["pg"]) < SHIP_GAME_MOVE_M):
                    line = "o=%s,release" % uid
                    self.extra_lines.append(line)
                    self.line_pass.add(line)
                    j.update(how="release", t=now, pg=pos(u))
                    self.log("Siege: ship %s did not move %d m in %d s with the game AI planner: released to the plain game "
                             "AI" % (uid, SHIP_GAME_MOVE_M, SHIP_GAME_CHECK_S))
                continue
            if st_ == "land":
                j.update(stage="done", t=now)
                self.hands_off.discard(uid)
                if getattr(self, "ship_known", None) is not None:
                    self.ship_known.add(uid)
                if SHIP_JOIN:
                    self.start_join(st, uid, "ship %s is a land unit now" % uid)
                else:
                    self.log("Siege: TWAI leads the landed troops of %s again (a siege role like any land unit)" % uid)
        return self.join_groups(st, used)

    def ship_landing(self, st):
        """Z13z7 (owner G13w6: the defender ships did not land in the town's harbour beach; "a move onto the beach is
        enough, the troops step off by themselves and are a normal land unit"): every own ship sails once to the landing
        point (bridge move, run); if it did not move 10 m in SIEGE_LAND_RETRY_S, again, at most 3 times. Once its troops
        stand on land the tactician leads them like any land unit (a new role in siege_assign)."""
        now = st["tick"]
        for u in sorted((x for x in st["units"] if x["side"] == "A" and x["kind"] == "ship" and x["men"] > 0
                         and not x["routing"]), key=lambda x: x["id"]):
            uid = u["id"]
            job = self.ship_land.get(uid)
            if job is None:
                pt = self.landing_point(u)
                if pt is None:
                    self.ship_land[uid] = {"pt": None, "n": 0, "t": now, "p0": pos(u)}
                    self.log("Siege: ship %s finds no beach landing line within %d m, stays with the game AI" % (
                        uid, SIEGE_LAND_MAX_M))
                    continue
                # Z13z8 (G13w7: both ships never moved with three moves to (268, 206) in the inner harbour: an unreachable
                # point fails silently): the later tries go to the beach point nearest to the ship, then half way
                if SIEGE_LAND_BY_LINES:
                    alts = self.landing_points(u) or [pt]
                    pt = alts[0]
                    town = getattr(self, "land_town", None) or []
                    self.log("Siege: ship %s lands at the %s (%.0f, %.0f) (game beach line 19%s)" % (
                        uid, "town's beach" if town[:1] == [True] else "beach nearest to the wall", pt[0], pt[1],
                        ", approach line 36 to the town" if town[:1] == [True] else ""))
                else:
                    near = self.landing_point(u, goal=pos(u))
                    alts = [pt] + [q for q in (near, ((pos(u)[0] + pt[0]) / 2.0, (pos(u)[1] + pt[1]) / 2.0))
                                   if q is not None and dist(q, pt) > 30.0]
                job = self.ship_land[uid] = {"pt": pt, "n": 0, "t": -9999, "p0": pos(u), "alts": alts}
            if job["pt"] is None:
                continue
            self.notes[uid] = "ship sails to the harbour beach at (%.0f, %.0f) to land its troops" % job["pt"]
            if dist(pos(u), job["pt"]) < 25.0:
                continue
            if job["n"] == 0 or (now - job["t"] >= SIEGE_LAND_RETRY_S and dist(pos(u), job["p0"]) < 10.0 and job["n"] < 3):
                alts = job.get("alts") or [job["pt"]]
                if job["n"] > 0 and job["n"] < len(alts):
                    prev = job.get("cur") or job["pt"]
                    self.log("Siege: ship %s did not move towards (%.0f, %.0f) (unreachable?), tries (%.0f, %.0f)" % (
                        uid, prev[0], prev[1], alts[job["n"]][0], alts[job["n"]][1]))
                    job["cur"] = alts[job["n"]]
                job["n"] += 1
                job["t"], job["p0"] = now, pos(u)
                tp = job.get("cur") or job["pt"]
                if SIEGE_SHIP_ANGLE:
                    # Z13z10 (G13w8: no ship moved in 3 tries, every goto_location was accepted and did nothing; the game's
                    # sc_siege_of_carthage lands its ships with goto_location_angle_width onto the beach): angle (facing
                    # inland, towards the square) and width, so that the bridge takes goto_location_angle_width
                    import twai_exec as _X
                    ang = _X.bearing_towards(tp, tuple(self.city.plaza)) if self.city is not None else None
                    if ang is None:
                        ang = _X.bearing_towards(pos(u), tp) or 0.0
                    wid = max(float(u.get("width") or 0.0), SIEGE_SHIP_WIDTH_M)
                    self.extra_lines.append("o=%s,move,%.1f,%.1f,run,%.0f,%.0f" % (uid, tp[0], tp[1], ang, wid))
                    if job["n"] == 1:
                        self.log("Siege: ship %s lands with angle %.0f and width %.0f m (goto_location_angle_width as in the "
                                 "game's Carthage siege)" % (uid, ang, wid))
                else:
                    self.extra_lines.append("o=%s,move,%.1f,%.1f,run" % (uid, tp[0], tp[1]))
                self.log("Siege: ship %s sails to the harbour beach at (%.0f, %.0f), %.0f m, to land its troops (owner rule: a "
                         "move onto the beach lands them)%s" % (uid, job["pt"][0], job["pt"][1], dist(pos(u), job["pt"]),
                                                               "" if job["n"] == 1 else " (try %d)" % job["n"]))
            elif now - job["t"] >= SIEGE_LAND_RETRY_S:
                job["t"], job["p0"] = now, pos(u)

    def siege_filter(self, groups, st):
        """Final filter: no target point in front of the city and no attack on enemies in front of the city, except for cavalry
        (sally only on directive) and missiles on the wall (shoot without walking). No keep_range,
        no engage_within, and target lost means hold (otherwise the unit walks out to the nearest enemy)."""
        out = []
        c = self.city
        for g in groups:
            uid = g["units"][0] if len(g["units"]) == 1 else None
            u = st["by_id"].get(uid) if uid else None
            cav = bool(uid) and uid in self.sally and uid in self.directives   # approved sally
            ship = u is not None and u.get("kind") == "ship"   # ships stay in the harbour, no city rules for them
            g.pop("keep_range_m", None)
            if not cav:
                g.pop("engage_within_m", None)
            if g.get("task") == "attack":
                g["on_target_lost"] = "halt"
                g.pop("pursue", None) if not cav else None
                t = st["by_id"].get(g.get("target") or "")
                wall = uid and self.siege_roles.get(uid, ("",))[0] == "wall" and self.own_on_wall(u)
                # Z13z4 (owner G13w3): missiles below inside shoot over the wall at targets within range (no walking)
                below = (bool(g.get("shoot_out")) and u is not None and t is not None and is_missile(self.eff_role(u))
                         and c.is_inside(u["x"], u["z"]) is True
                         and dist(pos(u), pos(t)) <= SIEGE_IN_RANGE_K * self.unit_range(u))
                if t is not None and not cav and not ship and not wall and not below and not self.foe_in(t):
                    self.log("Siege: attack %s on %s rejected (target in front of the city)" % (g["name"], t["id"]))
                    g = {"name": g["name"], "units": g["units"], "task": "halt"}
            pts = [tuple(g["to"])] if g.get("to") else []
            pts += [(p["x"], p["z"]) for p in g.get("positions") or []]
            if not cav and not ship and any(self.outside_point(*p) for p in pts):
                self.log("Siege: target of %s in front of the city rejected" % g["name"])
                back = [st["by_id"][x] for x in g["units"] if x in st["by_id"]]
                g = {"name": g["name"], "units": g["units"], "task": "halt"}
                for b in back:
                    if self.outside_point(b["x"], b["z"]):
                        p = self.inner_spot(min(c.gates, key=lambda q: dist(q["pos"], pos(b))), SIEGE_BLOCK_IN_M)
                        g = {"name": g["name"], "units": g["units"], "task": "move", "to": list(p), "shape": "column",
                             "run": True}
                        break
            out.append(g)
        return out

    def siege_directive_check(self, d, st):
        """None if the directive is valid in the siege, otherwise the reason for the rejection."""
        uid = d.get("unit")
        u = st["by_id"].get(uid)
        if not u:
            return None
        c = self.city
        role = self.siege_roles.get(uid, ("",))[0]
        if role == "game_ai":
            return "missile units are led by the game AI in this battle (wall mode game)"
        if u.get("kind") == "ship":
            if d.get("action") == "move" and d.get("x") is not None and \
                    dist((d["x"], d["z"]), self.ship_home.get(uid) or pos(u)) > SIEGE_SHIP_LEASH_M:
                return "ships stay at their starting place in the harbour and shoot from there"
            if d.get("action") == "attack":
                t = st["by_id"].get(d.get("target") or "")
                if t is None or dist(pos(t), pos(u)) > SIEGE_IN_RANGE_K * self.ship_range(u):
                    return "target out of range, ships shoot only from their place in the harbour"
            return None
        if d.get("action") == "attack" and role == "wall" and is_missile(self.eff_role(u)) and not SIEGE_WALL_ATTACK:
            return ("missiles on the wall shoot at will from their slots; an attack order would make them walk to the target "
                    "and out of the slots (G13u: A1.13 walked into the dock fight)")
        if d.get("action") == "halt" and role == "wall" and self.zone_ok():
            # Z13z2 (G13w): a halt after occupy_zone stopped the slotting, the archers never shot again
            return "units on the wall get no halt: it takes the men out of their slots and stops the shooting (G13w)"
        if role == "block":
            g = {x["name"]: x for x in c.gates}.get(self.siege_roles[uid][1])
            if g is not None:
                spot = self.block_spot(g)[0]
                if d.get("action") == "move" and d.get("x") is not None and dist((d["x"], d["z"]), spot) > SIEGE_BLOCK_LEASH_M:
                    return "%s blocks %s and stays at its place (reserve units go to other places)" % (uid, g["name"])
                if d.get("action") == "attack":
                    t = st["by_id"].get(d.get("target") or "")
                    if t is not None and dist(pos(t), spot) > SIEGE_BLOCK_ATTACK_M:
                        return "%s blocks %s: %s is more than %d m from its place, the reserve fights there" % (
                            uid, g["name"], t["id"], SIEGE_BLOCK_ATTACK_M)
        if d.get("action") == "move" and d.get("x") is not None:
            if self.outside_point(d["x"], d["z"]):
                why = self.sally_check(u, st)
                if why:
                    return "Target (%.0f, %.0f) lies in front of the city: %s" % (d["x"], d["z"], why)
                self.sally.add(uid)
                return None
            if c.wall_dist(d["x"], d["z"]) <= SIEGE_OWN_ON_WALL_M:
                # a move onto a wall point: missiles and infantry (heavy infantry makes most sense) go onto the wall
                r = self.eff_role(u)
                if self.is_general(u) or is_cav(r) or r in ("elephant", "chariot", "artillery"):
                    return "only missiles and infantry go onto the wall"
                self.siege_roles[uid] = ("wall", None)
                self.siege_home[uid] = self.wall_point(d["x"], d["z"]) or (d["x"], d["z"])   # Z13u: on the walkway line
                self.siege_down.pop(uid, None)
                self.log("Siege: %s goes onto the wall (directive from Claude, %.0f, %.0f)" % (uid, d["x"], d["z"]))
                return None
            if role == "wall":
                return "units on the wall stay there (missiles come down only for an enemy on the wall or in the city within %d m, or without ammunition)" % SIEGE_WALL_THREAT_M
            if is_missile(self.eff_role(u)) and any(dist((d["x"], d["z"]), g["pos"]) < SIEGE_GATE_NO_M for g in c.gates) \
                    and not (c.is_inside(u["x"], u["z"]) is False and self.elevated(u) is not True):
                # Z13z5 (G13w4: Claude's "pull A1.11 back through the West gate" was refused while it stood outside)
                return "missiles never stand at a gate (they wait at the square and shoot only at enemies in the city)"
        if d.get("action") == "attack":
            t = st["by_id"].get(d.get("target") or "")
            if t is not None and not self.foe_in(t):
                if role == "wall" and self.own_on_wall(u):
                    rng = self.unit_range(u)
                    if dist(pos(t), pos(u)) <= SIEGE_IN_RANGE_K * rng:
                        return None
                    return "%s is out of range, missiles stay on the wall" % t["id"]
                why = self.sally_check(u, st)
                if why:
                    return "%s stands in front of the city: %s" % (t["id"], why)
                self.sally.add(uid)
        return None

    # ----------------------------------------------------------- Report for Claude
    def place_word(self, u):
        """Place in words; in a siege 'on the wall' follows the height (Z1b: A1.11 and A1.14 stood 17 m high on the West
        gate and were 'outside' because place_of goes by the distance to the wall line only)."""
        w = self.place_fn(u["x"], u["z"])
        h = self.elevated(u) if (self.siege_on and self.city is not None) else None
        if h is None or self.city.wall_dist(u["x"], u["z"]) > SIEGE_LADDER_BASE_M:
            return w
        for side in (", outside", ", inside", ", on the wall"):
            if w.endswith(side):
                if h:
                    return w[:-len(side)] + ", on the wall"
                if side == ", on the wall":
                    ins = self.city.is_inside(u["x"], u["z"])
                    return w[:-len(side)] + {True: ", inside", False: ", outside"}.get(ins, "")
                return w
        if h and w.startswith("at the wall"):
            return "on the wall" + w[len("at the wall"):]
        if h is False and w.startswith("at the wall"):
            return "at the foot of the wall" + w[len("at the wall"):]
        return w

    def unit_line(self, u, full=True):
        """Z15b: every line in every briefing carries the values (G15: a short line without name and stats made
        Claude guess; Owner: a few more characters, much better decisions). full is kept for callers (always the long line)."""
        d = self.db.get(u["type"])
        w = d.get("weapon") or {}
        m = d.get("missile") or {}
        parts = ["%s %s" % (u["id"], d.get("name") or u["type"]),
                 PK.label(self.db, d) or d.get("role") or u.get("kind"),   # PK1: pike phalanx or spear phalanx
                 "%d men" % u["men"], "(%.0f,%.0f)" % (u["x"], u["z"])]
        if STARTPLAN_ON and u["side"] == "E" and self.is_general(u):
            parts[1] = "%s, PLAYER'S GENERAL" % parts[1]   # Package S: the player's general is always E1.1
        if self.place_fn and u.get("kind") != "ship":
            try:
                parts.append(self.place_word(u))
            except Exception:  # noqa
                pass
        parts.append("Att%s Def%s Chg%s Arm%s Mor%s" % (d.get("melee_attack", "?"), d.get("melee_defence", "?"),
                                                       d.get("charge", "?"), d.get("armour", "?"), d.get("morale", "?")))
        if w.get("v_cav"):
            parts.append("+%s vs cav" % w["v_cav"])
        parts.append(self.stat_text(d))
        if m:
            ammo = u.get("ammo") if u.get("ammo") is not None else m.get("ammo")
            parts.append("%s %sm ammo %s%s" % (m.get("type"), m.get("range"), ammo,
                                               (" acc %s" % d["accuracy"]) if d.get("accuracy") is not None else ""))
        attrs = [a for a in d.get("attributes", []) if a in ("hide_forest", "hide_scrub_and_forest", "hide_grass", "disciplined", "encourages", "guerrilla_deploy", "impetuous", "stalk")]
        if attrs:
            parts.append("Attr " + "/".join(attrs))
        if d.get("active_abilities"):
            on = self.ability_on.get(u["id"]) if u["side"] == "A" else None
            parts.append("Abil " + "/".join(self.db.ability_name(k) + (" ON" if k == on else "")
                                            for k in d["active_abilities"]))
        if u["side"] == "E":
            mv = self.motion(u["id"])
            if mv is not None:
                parts.append("standing" if mv[0] < 0.7 else "moving %.1f m/s brg %.0f" % mv)
            if is_cav(self.db.role_of(u)):
                foot = [a for a in (self.own_cache or []) if not is_cav(self.db.role_of(a)) and not self.is_general(a)]
                if foot:
                    res = [(a["id"],) + self.catchable(a, u, None, self.own_cache) for a in foot]
                    yes = [r[0] for r in res if r[1]]
                    no = [r[2] for r in res if not r[1]]
                    parts.append("foot can catch: %s" % (", ".join(yes) if yes else "none (%s)" % no[0]))
        lo = self.losses(u["id"], self.tick)
        if lo:
            parts.append("-%d men/10 s" % lo)
        if FATIGUE_ON and self.fatigue.level(u["id"]) is not None:
            parts.append("tired %.1f/5" % self.fatigue.level(u["id"]))   # B1b: estimate 0 fresh .. 5 exhausted
        if H1_ON and getattr(self, "h1", None) is not None and self.h1.note(u["id"]):
            parts.append(self.h1.note(u["id"]))   # H1+B2a: combat state and break score
        if u.get("hidden"):
            parts.append("hidden")
        if self.siege_on and self.siege_roles.get(u["id"]):
            r, g = self.siege_roles[u["id"]]
            parts.append("role " + r + ((" " + g) if g else ""))
        elif self.roles.get(u["id"]):
            parts.append("role " + self.roles[u["id"]])
        if self.notes.get(u["id"]):
            parts.append("task: " + self.notes[u["id"]])
        if u["side"] == "A":
            # Game test 3: "now: fights E1.1" was only the pairing, the unit stood still. Now
            # next to it stands what it really does (executor) and whether it is idle.
            ex = self.ex_status.get(u["id"])
            if ex:
                parts.append("doing: " + ex)
            d = self.directives.get(u["id"])
            if d:
                parts.append("directive for %d more s" % max(0, d[1] - self.tick))
            idle = self.idle_for(u["id"])
            if idle >= IDLE_WINDOW_S:
                foes = self.foes_cache or []
                e, dn = self.nearest_foe(u, foes)
                parts.append("IDLE for %d s%s" % (idle, (", nearest enemy %s %d m" % (e["id"], dn)) if e else ""))
                if ADV.held_text(self, u["id"]):   # ADV3: an idle member LH1 holds in the closed line
                    parts.append(ADV.held_text(self, u["id"]))
        c = [x for x in (self.own_cache if u["side"] == "E" else self.foes_cache) or [] if dist(pos(x), pos(u)) < CONTACT]
        if c:
            parts.append("melee with " + ", ".join(x["id"] for x in c))
        return " | ".join(parts)

    @staticmethod
    def stat_text(d):
        """Z15b: compact fixed values: speed run/charge (m/s), mass, hit points, shield block %, weapon damage/ap, training."""
        w = d.get("weapon") or {}
        s = "Spd %s/%s Mass%s HP%s" % (d.get("speed_run", "?"), d.get("speed_charge", "?"),
                                       ("%.0f" % d["mass"]) if isinstance(d.get("mass"), (int, float)) else "?", d.get("hp", "?"))
        if d.get("shield_block"):
            s += " Shld%s" % d["shield_block"]
        if w.get("damage") is not None:
            s += " Wpn%s/ap%s" % (w.get("damage"), w.get("ap", 0))
        if d.get("training"):
            s += " " + d["training"]
        return s

    def briefing(self, st, why, general_info=None, terrain=None, full=True):
        self.foes_cache, self.own_cache = self.foes(st), self.own(st)
        lines = ["Reason: " + "; ".join(why), "Battle time %d s. Phase %s." % (st["tick"], self.phase)]
        if full and self.battle:
            lines.append(self.battle["text"])
        if full and getattr(self.db, "set_name", None):
            lines.append("UNIT DATA: mod set %s%s. Compare units with each other; the engine converts armour and damage "
                         "to the DeI scale for its own thresholds." % (
                             self.db.set_name, (": " + self.db.set_note) if self.db.set_note else ""))
        if full and self.gabil.avail:
            lines.append(self.gabil.status_text(st["tick"]))
        if GF.no_general(self, st):   # NG1: settlement garrison without a general
            lines.append(GF.BRIEF_LINE)
        if full and self.siege_def():
            tp = getattr(self.city, "tower_pts", None) or []
            lines.append("SIEGE MODE of the tactician (you defend). Wall means height: a unit counts as on a wall or in a siege "
                         "tower when it stands at least %d m higher than the ground at its own position, for both sides. "
                         "Missiles on the wall stay in their slots and shoot at will (no attack or halt orders for them: an attack "
                         "order makes them walk out of the slots, a halt stops their shooting; such directives are refused). Their ammunition turns to "
                         "flaming as soon as a siege tower or ram comes within about 1.35 times their range. Once the enemy "
                         "can get in near them (a docked tower with enemy foot at it, a ladder, enemies on the wall or in the "
                         "city, a broken gate) missiles within %d m of that place switch to skirmish mode: below the wall the "
                         "game keeps them out of melee; on the wall skirmish does not help, so missiles on the wall come down "
                         "inside once enemy foot on the wall, at a ladder or at a way in is within %d m (in the city %d m), "
                         "unless they are already in melee; when no way in has been near for %d s they "
                         "go back onto free places of the wall grid. Without the skirmish call they come down for an enemy "
                         "in the city within %d m, for enemy foot at a ladder within %d m, or without ammunition, and then "
                         "stand inside at least %d m from the enemy, still in "
                         "range, never at a gate. Missiles below go up onto a free wall place near the fight when they can, "
                         "otherwise they wait inside within range of the fight, off the gate paths, and shoot only at "
                         "enemies in the city; orders to send them to a gate are refused. Gates are blocked inside only by "
                         "heavy melee infantry (phalanx, pike, spear first, then by armour and defence; missiles, cavalry and "
                         "the general never block). You may send missiles and infantry (heavy infantry makes most sense) onto "
                         "the wall with a move order to a point on the wall line%s; the tactician puts every wall place on the walkway "
                         "and sends it as the game's occupy_zone order, so the game puts every man into a slot, facing out. "
                         "When an enemy siege tower comes, %d infantry units go up in time to its dock (one on the dock, one beside "
                         "it) before its men reach the deck; missiles near that dock move along the walkway at least %d m away "
                         "and keep shooting, they come down only if there is no free place. A unit that is not up after %d s "
                         "waits inside at the foot of the wall and goes up by attacking the first enemy on the wall. A block stands "
                         "straight behind its gate, parallel to the wall; once the attack shows (towers, ladders, ram, enemies on "
                         "the wall) only gates with a ram coming, enemy foot coming to the gate, a broken gate, enemies inside at it "
                         "or enemies on the wall within %d m of it (they could take it) keep a block, the others join the reserve. "
                         "A block keeps its gate (orders that "
                         "move a block away or let it attack far from its gate are refused). Other infantry is reserve at the "
                         "foot of the wall behind the fight (or behind the hot gate before the attack shows), the general "
                         "stands behind the main fight; a unit holds the square only while enemies are inside the city. "
                         "Fighting is only against enemies in the city or on the "
                         "wall. Out of the city only on your order (sally): %d missile units (not from the wall) and %d "
                         "infantry units if the enemy has no cavalry, cavalry too; if the enemy has cavalry, only cavalry "
                         "and only if your cavalry is at least %.1f times as strong. Ships stay with the game AI (never put them "
                         "in your groups). Other orders out of the "
                         "city or off the wall are refused. Roles: wall, block, reserve, square, inner_missile, cav, "
                         "general." % (SIEGE_WALL_HEIGHT_M, SIEGE_SKIRMISH_R, SIEGE_WALL_DOWN_M, SIEGE_WALL_DOWN_CITY_M,
                                       SIEGE_BREACH_CLEAR_S, SIEGE_WALL_THREAT_M,
                                       SIEGE_LADDER_THREAT_M, SIEGE_FOE_MIN_M,
                                       (" (towers: " + "; ".join("%.0f, %.0f" % (x, z) for x, z in tp[:8]) + ")") if tp else "",
                                       SIEGE_DOCK_UNITS, SIEGE_ARCHER_CLEAR_M,
                                       SIEGE_ZONE_UP_S if self.zone_ok() else SIEGE_WALL_UP_S, SIEGE_GATE_WALL_M,
                                       SIEGE_SALLY_MISSILE, SIEGE_SALLY_INF, SIEGE_SALLY_CAV_RATIO))
        if self.siege_att() and self.siege_attack is not None:
            lines.append(self.siege_attack.text(st))
        if STREETNET_ON:   # SN3b: knot names, streets, fights and cavalry routes (siege, settlement with a city model)
            lines += [x for x in (SNN.text(self, st),) if x]
        if VB.VIL2J_ON and full:   # VIL2j: VILLAGE MAP block (village map known; start, new conversation, VIL2h)
            lines += VB.lines(self, st)
        ct = self.carriers_text() if (self.siege_def() or self.siege_att()) else None
        if ct:
            lines.append(ct)
        if self.siege_def() and self.wall_mode_used == "game":
            lines.append("WALL MODE game: all missile units are led by the game AI for the whole battle (never put them in "
                         "your directives); you lead infantry, cavalry and the general.")
        if self.siege_def():
            lines.append(self.sally_text(st))
            lines += RG.brief(self)   # RG1: open rears of the street blockades
            if self.block_need:
                lines.append("Blocks only at the gates that need one: %s." % ", ".join(
                    "%s (%s)" % kv for kv in sorted(self.block_need.items())))
            elif self.gates_hot:
                lines.append("Blocks only at the threatened gates: %s." % ", ".join(sorted(self.gates_hot)))
            if self.wall_mode_used == "planner":
                lines.append("WALL MODE planner: the tactician picks the wall places, the game AI defends them with the units "
                             "on the wall.")
        if self.city_note:
            lines += ["", "NEW CITY MAP (replaces the city in the first briefing):", self.city_note]
            self.city_note = None
        if self.endgame:
            lines.append("ENDGAME MODE general: %s (fighting spirit %s)." % (self.endgame, self.aggression()))
        if self.plan:
            lines.append("Current plan: %s (posture %s, anchor %s)" % (self.plan.get("intent"), self.plan.get("posture"),
                                                                     [round(v) for v in self.anchor]) + DA.brief(self))
            lines += PTC.brief_lines(self, st)   # PT2 (switch PT.PT1_ON): PLAN TASKS, status and holder per unit
        lines += ADV.brief_lines(self, st)   # ADV3: ENGINE REFUSED lines, each told once
        lines += ADH.brief_lines(self, st)   # ADV45: HINTS rows of Claude's directive targets
        lines += LT.brief_lines(self, st)   # LATE1: the GATHER1 meeting point while a gather runs (one line, else none)
        if VERDICT_ON and self.verdict.ind:
            lines.append(self.verdict.line())   # H6
        if general_info:
            lines += ["", "COMMANDER AND OPPONENT (campaign):", general_info]
            if self.personality:
                lines.append("Your commander: " + self.personality.get("text", ""))
        if terrain:
            lines += ["", terrain]
        if STARTPLAN_ON and full and SP.is_field(self) and any(str(w).startswith("Battle start") for w in why):
            lines += GB.start_text(self, st) or (SP.start_text(self, st) + PTC.start_lines(self, st))   # S; PT3; ADV7b groups
            if TM.TR1_ON:   # TR1: the terrain facts the engine uses
                lines += TT.brief_lines(self, st)
            if TP.TERR1_ON:   # TERR1: TERRAIN ADVICE, the best scored positions from the heights
                lines += TP.brief_lines(self, st)
            if AQ.TERR2B_ON:   # TERR2b: one line about the chosen hill or flat way
                lines += AQ.brief_lines(self, st)
        if GB.tail(self, st, lines, full):   # ADV7b: group lines instead of the unit lines (twai_grouporder.ADV7_ON)
            return "\n".join(lines)
        lines += ["", "OWN UNITS:"]
        known0 = self.briefed if not full else set()
        lines += [self.unit_line(u, full or u["id"] not in known0) for u in sorted(self.own(st), key=lambda u: u["id"])]
        lines += ["", "VISIBLE ENEMIES: (motion over the last %d s, brg 0 = +z, 90 = +x; Spd = run/charge m/s)" % CHASE_SPAN_S]
        known = self.briefed if not full else set()
        lines += [self.unit_line(e, full or e["id"] not in known) for e in sorted(self.foes(st), key=lambda u: u["id"])
                  if e.get("visible") is not False]   # VIS1c: hidden shooters only in the VIS1b block
        if BS.VIS1B_ON:
            lines += BS.lines(self, st)   # VIS1b: hidden shooters, last seen enemies (ghosts)
        if full:
            self.briefed = {u["id"] for u in st["units"] if u.get("visible") is not False}
        else:
            self.briefed |= {e["id"] for e in self.foes(st) if e.get("visible") is not False}   # VIS1c
        unseen = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship" and u.get("visible") is False and self.alive(u)]
        lines.append("Enemies out of sight: %d. Routed or destroyed: %d own, %d enemy." % (
            len(unseen), sum(1 for u in st["units"] if u["side"] == "A" and not self.alive(u)),
            sum(1 for u in st["units"] if u["side"] == "E" and not self.alive(u))))
        if FAR.ARMY1_ON and FAR.brief_line(self, st):   # ARMY1: his full army for Claude (no hidden positions)
            lines.append(FAR.brief_line(self, st))
        return "\n".join(lines)


BATTLE_LABEL = {"field": "FIELD BATTLE", "ambush": "AMBUSH", "siege": "SIEGE", "naval": "NAVAL BATTLE",
             "settlement": "SETTLEMENT WITHOUT WALL", "fort": "FORT BATTLE"}   # FORT1: "fort" only in twai_fort texts


def battle_kind(game_dir=None, kv=None, max_age=1800):
    """Battle type and role from twai_prebattle.txt (campaign script 3): {"kind": field|ambush|siege|naval|settlement,
    "ai": attacker|defender|unknown, "battle_type", "text"}. None without a fresh file (at most max_age s old).
    Whether the settlement has walls is not in the file: "siege" means seige_battle=true or battle_type
    settlement_*; without a wall in the city model the tactician plays a field battle anyway."""
    if kv is None:
        p = os.path.join(game_dir, "twai_prebattle.txt")
        try:
            if max_age is not None and time.time() - os.path.getmtime(p) > max_age:
                return None
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                kv = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
        except OSError:
            return None
    bt = kv.get("pb.battle_type", "") or ""
    sea_flag = kv.get("pb.naval_battle") == "true"
    port = kv.get("pb.seige_battle") == "true" or kv.get("pb.siege_battle") == "true" or bt.startswith("settlement")
    if bt.startswith("naval") or (sea_flag and not (port and SPT.SEA_PORT_ON)):   # SEA fix 12.12. (owner): a port battle is a
        kind = "naval"          # city or settlement battle; its ship fight is twai_seaport / twai_naval2 port mode (switch off: as before)
    elif kv.get("pb.seige_battle") == "true" or kv.get("pb.siege_battle") == "true" or bt == "settlement_standard":
        kind = "siege"
    elif bt.startswith("settlement"):
        kind = "settlement"
    elif kv.get("pb.ambush_battle") == "true" or "ambush" in bt:
        kind = "ambush"
    else:
        kind = "field"
    pl = kv.get("player_faction")
    af, df = kv.get("attacker.faction"), kv.get("defender.faction")
    if pl and pl not in ("nil", "-") and af == pl:
        ai = "defender"
    elif pl and pl not in ("nil", "-") and df == pl:
        ai = "attacker"
    else:
        ai = "unknown"
    who = {"defender": "you defend", "attacker": "you attack", "unknown": "role unknown"}[ai]
    if kind in ("siege", "settlement"):
        txt = "%s: %s the city" % (BATTLE_LABEL[kind], {"defender": "you defend", "attacker": "you attack",
                                                       "unknown": "role unknown for"}[ai])
        txt += {"defender": ", the player attacks.", "attacker": ", the player defends.",
                "unknown": "."}[ai]
    elif kind == "ambush":
        txt = "%s: %s" % (BATTLE_LABEL[kind], {"defender": "the player is ambushing you (probably).",
                                            "attacker": "you are ambushing the player (probably).",
                                            "unknown": "role unknown."}[ai])
    else:
        txt = "%s: %s, the player %s." % (BATTLE_LABEL[kind], who, "attacks" if ai == "defender" else
                                           ("defends" if ai == "attacker" else "?"))
    if kv.get("pb.night_battle") == "true":
        txt += " Night battle."
    return {"kind": kind, "ai": ai, "battle_type": bt, "text": "BATTLE TYPE " + txt}


def _read_prebattle(game_dir, effects_path):
    """The lines of twai_prebattle.txt and the commander effects json ({} when missing); (None, None) without the file."""
    try:
        with open(os.path.join(game_dir, "twai_prebattle.txt"), "r", encoding="utf-8", errors="replace") as f:
            pb = f.read().splitlines()
    except OSError:
        return None, None
    eff = {}
    if effects_path:
        try:
            with open(effects_path, "r", encoding="utf-8") as f:
                eff = json.load(f)
        except (OSError, ValueError):
            eff = {}
    return pb, eff


def load_general_info(game_dir, effects_path=None):
    """Short text about skills and traits of both commanders from twai_prebattle.txt."""
    pb, eff = _read_prebattle(game_dir, effects_path)   # P2b T17 M5
    if pb is None:
        return None
    skills_db, traits_db = eff.get("skills", {}), eff.get("traits", {})
    out = []
    player = next((l.split("=", 1)[1] for l in pb if l.startswith("player_faction=")), "")
    for side in ("attacker", "defender"):
        fac = next((l.split("=", 1)[1] for l in pb if l.startswith(side + ".faction=")), "?")
        rank = next((l.split("=", 1)[1] for l in pb if l.startswith(side + ".rank=")), "?")
        who = "Player (opponent)" if fac == player else "AI (you)"
        sk, tr = [], []
        for l in pb:
            if l.startswith(side + ".skill="):
                k = l.split("=", 1)[1].strip()
                s = skills_db.get(k, {})
                eff_txt = [e.get("text") for lv in list(s.get("levels", {}).values())[-1:] for e in lv
                           if e.get("text") and e.get("scope", "").startswith("this_general")] if s else []
                sk.append(s.get("name", k) + (" (" + "; ".join(eff_txt[:2]) + ")" if eff_txt else ""))
            elif l.startswith(side + ".trait="):
                k = l.split("=", 1)[1].split(" ")[0]
                lv = l.split("level=")[-1].split(" ")[0] if "level=" in l else "?"
                tr.append("%s level %s" % (k.replace("dei_changing_trait_", "").replace("r2_sp_trait_", ""), lv))
        out.append("%s %s (%s), rank %s. Skills: %s. Traits: %s." % (
            side, fac, who, rank, ", ".join(sk) or "-", ", ".join(tr) or "-"))
    return "\n".join(out)


def general_personality(game_dir, effects_path=None):
    """Fighting spirit of the AI commander for the endgame mode. Zeal cannot be read in the game (twai_prebattle.txt: zeal=-),
    so it is estimated: base value 2 plus zeal from skills (level 1, the game does not report the level) and
    traits, plus the DeI level of brawler. Result {"zeal", "brawler", "scholar", "aggression", "text"}."""
    pb, eff = _read_prebattle(game_dir, effects_path)   # P2b T17 M5
    if pb is None:
        return None
    skills_db, traits_db = eff.get("skills", {}), eff.get("traits", {})
    player = next((l.split("=", 1)[1] for l in pb if l.startswith("player_faction=")), "")
    side = None
    for sd in ("attacker", "defender"):
        fac = next((l.split("=", 1)[1] for l in pb if l.startswith(sd + ".faction=")), None)
        if fac and fac != player:
            side = sd
    if side is None:
        return None
    zeal, levels, src = 2.0, {}, []
    for l in pb:
        if l.startswith(side + ".skill="):
            k = l.split("=", 1)[1].strip()
            lv = (skills_db.get(k) or {}).get("levels", {}).get("1") or []
            z = sum(e.get("value", 0) for e in lv if "zeal" in e.get("effect", ""))
            if z:
                zeal += z
                src.append("%s +%g" % ((skills_db.get(k) or {}).get("name", k), z))
        elif l.startswith(side + ".trait="):
            k = l.split("=", 1)[1].split(" ")[0]
            lv = l.split("level=")[-1].split(" ")[0] if "level=" in l else "1"
            try:
                lvn = int(lv)
            except ValueError:
                lvn = 1
            if k.startswith("dei_changing_trait_"):
                levels[k.replace("dei_changing_trait_", "")] = lvn
            t = traits_db.get("%s_%d" % (k, lvn)) or {}
            z = sum(e.get("value", 0) for e in t.get("effects", []) if "zeal" in e.get("effect", ""))
            if z:
                zeal += z
                src.append("%s +%g" % (t.get("name", k), z))
    brawler = levels.get("brawler", 0)
    aggr = int(round(zeal + brawler))
    mode = "retreat" if aggr <= AGGR_LOW else ("attack" if aggr >= AGGR_HIGH else "cautious")
    text = "Fighting spirit %d (zeal estimated %g%s, brawler level %d); if he is left alone: %s" % (
        aggr, zeal, (" from " + ", ".join(src)) if src else "", brawler, mode)
    return {"zeal": zeal, "brawler": brawler, "scholar": levels.get("scholar", 0),
            "commander": levels.get("commander", 0), "aggression": aggr, "text": text}
