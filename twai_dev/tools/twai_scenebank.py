"""twai_scenebank.py - W0.3 (plan V6, step M, section 9): the scene bank. A MEASURING tool, no runtime change.

Runs the REAL Commander (G2.Commander(G2.NoBackend(), ...), level easy, all default switches) over the scene simulator
(twai_scene.SceneSim) in seven scenes and measures the section 9 numbers for several trees of the code: release 0.1.6,
release 0.1.7 and the work in progress. Pattern: twai_vilsim_bene.py. Each (tree, scene) run is its own process with
PYTHONHASHSEED=0 (deterministic: the sim has no wall clock, the game folder is a fresh temp folder per process).

One command (from any folder):
  python twai_dev\\tools\\twai_scenebank.py [--root <tree>[,<tree>...]] [--scenes a,b] [--ticks 600] [--jobs 6] [--out <dir>]
  --root       repeatable or comma list; a tree is the repo root of one code state (the folder with twai_mod and
               twai_dev). "label=path" names it. Default: twai_v016 and twai_v017 (found as sibling folders of this repo
               or of one of its parent folders) and this repo itself, labelled v016 / v017 / wip. The child process of a
               tree puts THAT tree's twai_dev\\tests first on sys.path, so the code of that tree is measured. The scene
               definitions live here (WIP tree) and use only what all trees have: SceneSim, unit(), hold(), state_text,
               apply, DB, role_of, GAME_DIR (no tree is edited).
  --scenes     subset of: field_attack, field_defence, ai_weaker_shoot, village_attack, village_defence, ambush, unknown_types
               (the default, the old 7) and the 14.12. mix scenes (MIX_SCENES). Shorthands: old, mix, all.
  --ticks      cap per scene (the scenes run 600 s at most)
  --out        folder for scenebank_<label>.json and scenebank.md (default twai_dev\\docs\\scenebank)
  --raw        folder to keep the raw per-tick records (default: a temp folder, deleted at the end)
Runtime: about 1 minute per tree on one core (7 scenes of 5 to 15 s), scenes run in parallel processes (--jobs).

SCENES (all sides' units are real types of the unit data except the unknown scene; ids A* = the AI, E* = the player)
  field_attack     the AI attacks a holding player army, ranged and cavalry on both sides (about equal strength)
  field_defence    the AI defends, the player army advances and attacks (default sim enemy), ranged and cavalry both sides
  ai_weaker_shoot  plan T6: the AI defends with ratio about 0.8, the player has clearly more missile units that stand
                   and shoot from their range (a holding player line behind them): does the AI attack or evade, how many
                   men does it lose first, does the melee of the main lines happen
  village_attack   Beneventum (data of twai_vilsim_bene: AI list, garrison list, session prebattle, VIL1 map pick)
  village_defence  the same village, roles swapped: the AI is the garrison, the player's (former AI) army attacks
  ambush           prebattle ambush_battle=true: the AI ambushes a standing player column from the flank (side start)
  unknown_types    like field_attack, but the AI types are keys not in the unit data (pan_hoplitai_x, pan_toxotai_x,
                   pan_hippeis_x), stats borrowed from known types for the sim

MIX SCENES (14.12., owner: play battles with different unit mixes). Both sides are about equal in stats power (the engine's
own twai_strength measure, MIX_MEN sized by spec_power, the PS1 line shows 1.05 to 1.07 for the AI attacks, 0.97 to 0.98 for
the AI defends). The mix side is a real DeI army of a real faction group, the other side is a Roman army (ROMAN). The AI
attacks unless the name ends in _def. Player behaviour: shoot and hold like the old scenes, or (the _def scenes and
player_cav) the sim's default enemy that walks at the nearest AI unit and attacks.
  mix_cav            AI Hellenic, half riders (2 shock, 2 javelin riders), 3 foot, 1 archer, general on horse
  mix_cav_def        the same, the AI defends (power 0.98)
  mix_horse_archers  AI steppe, 5 missile riders + 1 lancer + 1 foot
  mix_swords         AI barbarian, 5 swordsmen + 2 riders
  mix_swords_def     the same, the AI defends
  mix_spears         AI Hellenic, 5 spear and pike units + archers + 1 rider
  mix_missile        AI Hellenic, 8 foot missile units + 2 light hoplites + 1 rider
  player_cav         mirror: the PLAYER has the cavalry mix and charges, the AI is Roman and attacks
  player_spears      mirror: the PLAYER has the spear mix and holds, the AI is Roman and attacks
The 14.12. metrics for the mixes: dead_s (standoff), churn_rider, ridethrough_n, head_on_first_s, head_on_s, melee_us_ai,
melee_us_en, wd_first_s, wd_units, hopeless_s, quit_loss_own_pct, quit_loss_en_pct, loss_own_pct, loss_en_pct, gen_idle_s.
  dead_s           records after the first contact where no AI unit is within 12 m of an enemy, none fired, and the closest
                   AI and enemy units are within 200 m (nobody fights although the armies are close). Includes the aftermath
                   of a lost battle, read it together with loss_own_pct.
  churn_rider      order changes (new kind, move end shifted 15 m, new attack target) per rider per 10 s, engage phase.
  ridethrough_n    episodes: a moving rider (more than 2 m a second, not firing) within 12 m of a live enemy that is not the
                   target of its attack order. The sim has no collision and no pathing around units, so this counts
                   "the straight path crosses an enemy", the bug the owner reported.
  head_on_*        main-line foot of both armies within 12 m of each other (first second, seconds), melee_us_* unit-seconds
                   of the main-line foot of each army in melee with any enemy.
  wd_first_s, wd_units, hopeless_s, quit_loss_*: first AI withdraw or rout order (from the applied orders), number of AI units
                   that got one, first hopeless flag, and the own and enemy loss in percent of the start men at the earlier.
  gen_idle_s       general seconds in the engage phase without a task (like rider_idle_s).

METRICS (exact definitions; t = seconds = ticks; "AI" = the Commander's army; every number is measured from the per-tick
records and the Commander log lines [log lines carry the tick like twai_vilsim_bene], a metric the sim cannot measure is
n/a with a reason, never invented)
  contact_s        seconds from the start of the run to the FIRST CONTACT: the first tick on which a live AI unit is
                   within 20 m of a live enemy unit. none = no contact in the run. For attack scenes this is the
                   attacker's time to contact (field: "Zeit bis Kontakt", village: "Zeit bis Kontakt").
  wd_early         AI units that got a withdraw or rout order (sim.applied) at or before first contact + 120 s (no contact:
                   the whole run). Target 0.
  hopeless_early   1 if tac.hopeless was set at or before first contact + 120 s (no contact: any time in the run), else 0.
  t6_loss_men      AI men lost until the AI "attacks or evades": the first tick on which a live AI main-line foot unit has a
                   live enemy within 12 m (the melee arrived), or an AI non-general unit was under fire in 3 of the last 6
                   seconds, got a NEW order within the last 5 s (a different kind, or a move end point 15 m off the one
                   of the second before; the start orders of the formation plan never count) and holds an order that
                   withdraws or moves at least 40 m farther from the nearest live enemy shooter than it stands (evade).
                   No such tick: the loss to the end of the run.
  t6_react_s       seconds from the start to that tick (none = the AI neither attacked nor evaded).
  mainline_melee   share of the AI main-line foot units (not ranged, not riders, not the general) that stood at least 5 s
                   within 12 m of a live enemy that is not a missile unit; "yes" is a share of 0.5 or more.
  gen_melee_s      AI general seconds in phase engage with a live enemy within 12 m, or with an attack order on an
                   enemy within 40 m (strike).
  gen_evade_s      AI general seconds in phase engage under missile fire (hit this second or within the last 5 s) with a
                   withdraw order or a move order that ends at least 10 m farther from the nearest live enemy shooter than the
                   general stands.
  gen_lost         AI generals dead (0 men) or fled (routing or a withdraw order or gone) at the end of the run.
  rider_idle_s     AI rider (cavalry, not the general) seconds in phase engage without a task: no order, or halt, or a move
                   order within 3 m of its end point, and no live enemy within 12 m and not firing.
  rider_combat_s   AI rider seconds in phase engage with a live enemy within 12 m or firing (field scenes).
  halt_s           village attack: mean over the AI units of the seconds before first contact in which the unit stood (moved less
                   than 0.25 m since the second before). Standing in a deliberate wait counts: the sim cannot tell why.
  loss_own_men     AI men lost to the end of the run (start men minus men left; routed men still count as left).
  loss_en_men      enemy men lost likewise.
  loss_ratio       loss_own_men / loss_en_men (n/a without enemy losses).
  owner3_s         ARB0: AI unit-seconds in which the unit had 3 or more different owners within the last 10 s (the
                   ARB0 meter rule: owners active in the window plus the one at its start; units whose owner class is
                   "exit" are skipped). n/a in a tree without tac.arb0.owner data.
  owner3_pct       owner3_s as a share (percent) of all AI unit-seconds with an owner.
  others_s         AI unit-seconds in the planner group "others" while the phase is engage.
  err_lines        Commander log lines of the form "<ID> error..." (the first word ends in a space and "error", e.g.
                   "ARB0 error: ..."), plus tick exceptions caught around Commander.tick (own row tick_exc).
  unk1_line        yes/no: a log line starting with "UNK1:" exists (the unit type warning of 13.12.). Only the unknown scene.
  arb0c_p95_ms     p95 of the total tick time of the ARB0c summary line ("ms p95/max total X/Y", X). Wall clock of THIS
                   PC and the sim, not the game. n/a when the tree logs no summary (it needs field ticks).
  ps1_ratio        the AI power ratio of the "PS1: power ratio" log line (context for the scene, n/a without the line).
Directions (section 9): wd_early 0, hopeless_early 0, t6_loss_men lower, mainline_melee yes, gen_melee_s higher,
gen_evade_s lower, gen_lost not more, rider_idle_s lower, rider_combat_s higher, contact_s lower, halt_s lower,
loss_ratio lower, owner3_pct lower (< 2), others_s lower, err_lines 0, unk1_line yes, arb0c_p95_ms < 150.

The sim is rough (see LIMITS): it proves rules and shows differences between code states, it does not predict a win."""
import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
VILSIM = os.path.join(HERE, "twai_vilsim_bene.py")
SESSION = os.path.join(ROOT, "twai_dev", "sessions", "20261209_103058")
OUT_DEFAULT = os.path.join(ROOT, "twai_dev", "docs", "scenebank")

FIRST_CONTACT_M = 20.0     # first contact: a live enemy this close
MELEE_M = 12.0             # in melee: a live enemy this close
MAIN_MELEE_S = 5           # mainline_melee: seconds in melee for a unit to count
MAIN_MELEE_SHARE = 0.5     # "yes" from this share
WINDOW_AFTER_S = 120       # withdrawals and hopeless: first contact plus this
STRIKE_M = 40.0            # general strike: attack order on an enemy this close
EVADE_FAR_M = 40.0         # T6 evade: a move that ends this much farther from the nearest shooter
GEN_EVADE_FAR_M = 10.0     # general evade: likewise
FIRE_MEMORY_S = 5          # general under fire: this window
NEW_ORDER_M = 15.0         # a move whose end point shifts this much is a new order
FIRE_SUSTAINED_N = 3       # T6 evade: under fire in this many of the last FIRE_MEMORY_S + 1 seconds
ARRIVED_M = 3.0            # a move order this close to its end point is done
STAND_V = 0.25             # halt_s: moved less than this per second = standing
OWNER_WINDOW_S, OWNER_MAX = 10, 3   # ARB0 rule
SCENE_TICKS = 600
RIDE_MOVE_M = 2.0          # ride-through: the rider moved more than this in the tick (a standing rider is not riding)
RIDE_GAP_S = 3             # ride-through: the same rider and enemy pair is one episode when seen again within this
DEAD_NEAR_M = 200.0        # dead time: the closest AI unit and enemy unit are at most this far apart
QUIT_ORDERS = ("withdraw", "rout")   # applied order signatures that count as the AI leaving

SCENE_NAMES = ["field_attack", "field_defence", "ai_weaker_shoot", "village_attack", "village_defence", "ambush",
               "unknown_types"]
# the army mix scenes (14.12.): both sides about equal in stats power, AI attacks unless the name says _def
MIX_SCENES = ["mix_cav", "mix_cav_def", "mix_horse_archers", "mix_swords", "mix_swords_def", "mix_spears",
              "mix_missile", "player_cav", "player_spears"]
ALL_SCENES = SCENE_NAMES + MIX_SCENES   # SCENE_NAMES stays the default run (the old 7)
SCENE_TEXT = {
    "field_attack": "Field, the AI attacks",
    "field_defence": "Field, the AI defends",
    "ai_weaker_shoot": "Field, AI weaker (ratio about 0.8), the player shoots (T6)",
    "village_attack": "Village attack (Beneventum)",
    "village_defence": "Village defence (Beneventum, roles swapped)",
    "ambush": "Ambush (the AI ambushes a column)",
    "unknown_types": "Unknown unit types (UNK1)",
    "mix_cav": "Mix: the AI has half riders incl. missile riders (Hellenic vs Roman), the AI attacks",
    "mix_cav_def": "Mix: the AI has half riders incl. missile riders, the AI defends",
    "mix_horse_archers": "Mix: the AI has mostly horse archers (steppe vs Roman), the AI attacks",
    "mix_swords": "Mix: the AI has mostly swordsmen (barbarian vs Roman), the AI attacks",
    "mix_swords_def": "Mix: the AI has mostly swordsmen, the AI defends",
    "mix_spears": "Mix: the AI has mostly spears and pikes (Hellenic vs Roman), the AI attacks",
    "mix_missile": "Mix: the AI has many foot missiles (Hellenic vs Roman), the AI attacks",
    "player_cav": "Mirror: the PLAYER has half riders and charges (Roman AI attacks)",
    "player_spears": "Mirror: the PLAYER has mostly spears and pikes and holds (Roman AI attacks)",
}
LIMITS = ("LIMITS of the scenes: no houses, terrain, cliffs or collision between own units (units walk straight lines), "
          "no formation, no morale from flanking, melee and fire are the sim's flat formulas, the player side is a "
          "script (hold: stands and hits what comes within 40 m; shoot: missile units fire at what is in range; or the "
          "sim's default enemy that walks at the nearest unit and attacks), no player reaction, no fog for the field "
          "scenes (the village garrison is seen only within 150 m like in the log), the unit types of the village are "
          "fitted to the log, level easy (no Claude), the sim runs 1 tick = 1 s. Rider and general numbers depend on "
          "the sim's order execution (a rider with a halt order stands, units without orders stand).")

# ---------------------------------------------------------------- the metric catalogue
# key: (label, scenes or None for all, direction text, format)
METRICS = [
    ("contact_s", "Time to first contact (s)", None, "lower", "t"),
    ("wd_early", "Withdrawals before contact + 120 s (units)", None, "0", "i"),
    ("hopeless_early", "Hopeless set before contact + 120 s", None, "0", "i"),
    ("t6_loss_men", "AI men lost before it attacks or evades",
     ("ai_weaker_shoot", "field_attack", "field_defence") + tuple(MIX_SCENES), "lower", "i"),
    ("t6_react_s", "Seconds until the AI attacks or evades",
     ("ai_weaker_shoot", "field_attack", "field_defence") + tuple(MIX_SCENES), "lower", "t"),
    ("mainline_melee", "Main lines in melee (share of AI main-line units, 5 s)",
     ("ai_weaker_shoot", "field_attack", "field_defence", "ambush", "unknown_types") + tuple(MIX_SCENES), "yes", "share"),
    ("gen_melee_s", "General seconds in melee or strike (engage)", None, "higher", "i"),
    ("gen_evade_s", "General seconds evading missile fire (engage)", None, "lower", "i"),
    ("gen_lost", "General dead or fled", None, "not more", "i"),
    ("rider_idle_s", "Rider seconds without a task (engage)", None, "lower", "i"),
    ("rider_combat_s", "Rider seconds in combat (engage)", ("field_attack", "field_defence", "ai_weaker_shoot",
                                                           "ambush", "unknown_types") + tuple(MIX_SCENES), "higher", "i"),
    ("halt_s", "Halt seconds per unit before contact", ("village_attack",), "lower", "f1"),
    ("loss_own_men", "AI men lost", None, "", "i"),
    ("loss_en_men", "Enemy men lost", None, "", "i"),
    ("loss_ratio", "Loss ratio own / enemy", None, "lower", "f2"),
    ("gen_idle_s", "General seconds without a task (engage)", None, "lower", "i"),
    ("dead_s", "Dead seconds after first contact (no AI unit in melee or firing, armies within 200 m)", None, "0", "i"),
    ("churn_rider", "Rider order changes per rider per 10 s (engage)", None, "lower", "f2"),
    ("ridethrough_n", "Rider ride-through episodes (enemy within 12 m, no attack order on it)", None, "0", "i"),
    ("head_on_first_s", "First seconds of a main line foot against main line foot melee", None, "lower", "t"),
    ("head_on_s", "Seconds with main line foot in melee against main line foot", None, "higher", "i"),
    ("melee_us_ai", "AI main line unit-seconds in melee", None, "higher", "i"),
    ("melee_us_en", "Enemy main line unit-seconds in melee", None, "", "i"),
    ("wd_first_s", "Seconds until the first AI withdraw or rout order", None, "later", "t"),
    ("wd_units", "AI units that got a withdraw or rout order (whole run)", None, "0", "i"),
    ("hopeless_s", "Seconds until the AI hopeless flag", None, "later", "t"),
    ("quit_loss_own_pct", "AI men lost at the first withdraw or hopeless (percent of start)", None, "", "f1"),
    ("quit_loss_en_pct", "Enemy men lost at that moment (percent of start)", None, "", "f1"),
    ("loss_own_pct", "AI men lost (percent of start)", None, "", "f1"),
    ("loss_en_pct", "Enemy men lost (percent of start)", None, "", "f1"),
    ("owner3_s", "Unit-seconds with 3+ owners in 10 s (ARB0)", None, "lower", "i"),
    ("owner3_pct", "Same, percent of AI unit-seconds", None, "< 2", "f2"),
    ("others_s", "Unit-seconds in group others (engage)", None, "lower", "i"),
    ("err_lines", "Error lines in the log", None, "0", "i"),
    ("tick_exc", "Python exceptions out of Commander.tick", None, "0", "i"),
    ("unk1_line", "UNK1 warning line present", ("unknown_types",), "yes", "yn"),
    ("arb0c_p95_ms", "ARB0c p95 ms per tick", None, "< 150", "f1"),
    ("ps1_ratio", "PS1 power ratio in the log (context)", None, "", "f2"),
]
METRIC_KEYS = [m[0] for m in METRICS]


# ---------------------------------------------------------------- pure metric functions (testable on hand-made records)
# rec: {"t": [tick], "pos": [{id: [x, z]}] live units only, "men": [{id: men}], "rout": [[id]] routing or withdraw,
#       "ord": [{id: [verb, a, b]}] AI orders (move: x, z; attack: target, mode), "grp": [{id: group name}],
#       "own": [{id: owner}], "phase": [str], "fired": [[id]], "ufire": [[id]], "hopeless": [bool]}
# meta: {"ai": [id], "en": [id], "cls": {id: general|rider|ranged|main}, "start": {id: men}, "rng": {id: m},
#        "owner_cls": {owner: class}}
# a metric returns (value, na_reason); value None = n/a

def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _live_enemy_near(rec, meta, i, uid, radius, only=None):
    """Live enemy units (of side en) within `radius` of uid at record i. only: set of enemy ids to look at."""
    pos = rec["pos"][i]
    p = pos.get(uid)
    if p is None:
        return []
    return [e for e in meta["en"] if e in pos and (only is None or e in only) and _d(p, pos[e]) <= radius]


def first_contact_idx(rec, meta):
    """Index of the first record with a live AI unit within FIRST_CONTACT_M of a live enemy, else None."""
    en = meta["en"]
    for i, pos in enumerate(rec["pos"]):
        ep = [pos[e] for e in en if e in pos]
        if not ep:
            continue
        for a in meta["ai"]:
            p = pos.get(a)
            if p is not None and any(_d(p, q) <= FIRST_CONTACT_M for q in ep):
                return i
    return None


def start_tick(rec):
    return rec["t"][0] - 1 if rec["t"] else 0


def contact_s(rec, meta):
    i = first_contact_idx(rec, meta)
    return (None, "no contact in the run") if i is None else (rec["t"][i] - start_tick(rec), None)


def _horizon_idx(rec, meta):
    """Last record index inside first contact + 120 s (the whole run without contact)."""
    i = first_contact_idx(rec, meta)
    if i is None:
        return len(rec["t"]) - 1
    lim = rec["t"][i] + WINDOW_AFTER_S
    return max(j for j, t in enumerate(rec["t"]) if t <= lim)


def wd_early(rec, meta, applied):
    """applied: [[tick, uid, sig]] of the Commander's orders that reached the sim."""
    h = _horizon_idx(rec, meta)
    tmax = rec["t"][h] if rec["t"] else 0
    ids = {u for t, u, sig in applied if sig in ("withdraw", "rout") and t <= tmax and u in set(meta["ai"])}
    return len(ids), None


def hopeless_early(rec, meta):
    h = _horizon_idx(rec, meta)
    return (1 if any(rec["hopeless"][:h + 1]) else 0), None


def _shooters(rec, meta, i):
    pos = rec["pos"][i]
    return [pos[e] for e in meta["en"] if e in pos and (meta["rng"].get(e) or 0) > 0 and meta["ammo"].get(e, 1) != 0
            and meta["cls"].get(e) in ("ranged", "rider")]


def _evade(rec, meta, i, uid, far):
    """The AI unit holds an order that withdraws or ends `far` m farther from the nearest live enemy shooter."""
    o = (rec["ord"][i] or {}).get(uid)
    if not o:
        return False
    if o[0] == "withdraw":
        return True
    p = rec["pos"][i].get(uid)
    sh = _shooters(rec, meta, i)
    if o[0] != "move" or p is None or not sh:
        return False
    here = min(_d(p, q) for q in sh)
    there = min(_d((o[1], o[2]), q) for q in sh)
    return there - here >= far


def _hit_recently(rec, i, uid):
    """The AI unit was under fire in at least FIRE_SUSTAINED_N of the last FIRE_MEMORY_S + 1 records (not one stray hit)."""
    return sum(1 for j in range(max(0, i - FIRE_MEMORY_S), i + 1) if uid in rec["ufire"][j]) >= FIRE_SUSTAINED_N


def _new_order(rec, i, uid):
    """The order of uid at record i is new: it differs in kind, or in its end point by NEW_ORDER_M, from record i - 1.
    Record 0 never counts (the start orders are the formation plan, not a reaction)."""
    if i < 1:
        return False
    cur, prev = (rec["ord"][i] or {}).get(uid), (rec["ord"][i - 1] or {}).get(uid)
    if not cur:
        return False
    if not prev or prev[0] != cur[0]:
        return True
    return cur[0] == "move" and _d((prev[1], prev[2]), (cur[1], cur[2])) >= NEW_ORDER_M


def react_idx(rec, meta):
    """First record where the AI main line is in melee, or an AI non-general unit that was under fire evades."""
    main = [u for u in meta["ai"] if meta["cls"].get(u) == "main"]
    for i in range(len(rec["t"])):
        pos = rec["pos"][i]
        for u in main:
            if u in pos and _live_enemy_near(rec, meta, i, u, MELEE_M):
                return i
        for u in meta["ai"]:
            if u in pos and meta["cls"].get(u) != "general" and _hit_recently(rec, i, u) \
                    and any(_new_order(rec, j, u) for j in range(max(1, i - FIRE_MEMORY_S), i + 1)) \
                    and _evade(rec, meta, i, u, EVADE_FAR_M):
                return i
    return None


def _ai_men(rec, meta, i):
    return sum(rec["men"][i].get(u, 0) for u in meta["ai"])


def t6_loss_men(rec, meta):
    if not rec["t"]:
        return None, "no ticks"
    i = react_idx(rec, meta)
    j = len(rec["t"]) - 1 if i is None else i
    return sum(meta["start"][u] for u in meta["ai"]) - _ai_men(rec, meta, j), None


def t6_react_s(rec, meta):
    i = react_idx(rec, meta)
    return (None, "the AI neither attacked nor evaded") if i is None else (rec["t"][i] - start_tick(rec), None)


def mainline_melee(rec, meta):
    main = [u for u in meta["ai"] if meta["cls"].get(u) == "main"]
    if not main:
        return None, "no main-line foot in the scene"
    foes = {e for e in meta["en"] if meta["cls"].get(e) != "ranged"}
    secs = {u: 0 for u in main}
    for i in range(len(rec["t"])):
        for u in main:
            if u in rec["pos"][i] and _live_enemy_near(rec, meta, i, u, MELEE_M, foes):
                secs[u] += 1
    return round(sum(1 for u in main if secs[u] >= MAIN_MELEE_S) / float(len(main)), 3), None


def _generals(meta):
    return [u for u in meta["ai"] if meta["cls"].get(u) == "general"]


def gen_melee_s(rec, meta):
    gens = _generals(meta)
    if not gens:
        return None, "no general in the scene"
    n = 0
    for i, ph in enumerate(rec["phase"]):
        if ph != "engage":
            continue
        for g in gens:
            pos = rec["pos"][i]
            if g not in pos:
                continue
            o = (rec["ord"][i] or {}).get(g)
            strike = bool(o and o[0] == "attack" and o[1] in pos and _d(pos[g], pos[o[1]]) <= STRIKE_M)
            if strike or _live_enemy_near(rec, meta, i, g, MELEE_M):
                n += 1
    return n, None


def gen_evade_s(rec, meta):
    gens = _generals(meta)
    if not gens:
        return None, "no general in the scene"
    n = 0
    for g in gens:
        last_fire = None
        for i, ph in enumerate(rec["phase"]):
            if g in rec["ufire"][i]:
                last_fire = i
            if ph != "engage" or g not in rec["pos"][i] or last_fire is None or i - last_fire > FIRE_MEMORY_S:
                continue
            if _evade(rec, meta, i, g, GEN_EVADE_FAR_M):
                n += 1
    return n, None


def gen_lost(rec, meta):
    gens = _generals(meta)
    if not gens:
        return None, "no general in the scene"
    if not rec["t"]:
        return None, "no ticks"
    last = len(rec["t"]) - 1
    n = 0
    for g in gens:
        dead = rec["men"][last].get(g, 0) <= 0
        fled = g in rec["rout"][last] or g not in rec["pos"][last]
        if dead or fled:
            n += 1
    return n, None


def _has_task(rec, meta, i, uid):
    pos = rec["pos"][i]
    if _live_enemy_near(rec, meta, i, uid, MELEE_M) or uid in rec["fired"][i]:
        return True
    o = (rec["ord"][i] or {}).get(uid)
    if not o or o[0] == "halt":
        return False
    if o[0] == "move":
        return _d(pos[uid], (o[1], o[2])) > ARRIVED_M
    return True   # attack, withdraw


def rider_idle_s(rec, meta):
    riders = [u for u in meta["ai"] if meta["cls"].get(u) == "rider"]
    if not riders:
        return None, "no rider in the scene"
    n = 0
    for i, ph in enumerate(rec["phase"]):
        if ph != "engage":
            continue
        for u in riders:
            if u in rec["pos"][i] and u not in rec["rout"][i] and not _has_task(rec, meta, i, u):
                n += 1
    return n, None


def rider_combat_s(rec, meta):
    riders = [u for u in meta["ai"] if meta["cls"].get(u) == "rider"]
    if not riders:
        return None, "no rider in the scene"
    n = 0
    for i, ph in enumerate(rec["phase"]):
        if ph != "engage":
            continue
        for u in riders:
            if u in rec["pos"][i] and (_live_enemy_near(rec, meta, i, u, MELEE_M) or u in rec["fired"][i]):
                n += 1
    return n, None


def halt_s(rec, meta):
    c = first_contact_idx(rec, meta)
    end = len(rec["t"]) if c is None else c + 1
    units = [u for u in meta["ai"] if u in (rec["pos"][0] if rec["pos"] else {})]
    if not units or end < 2:
        return None, "no ticks before contact"
    tot = 0
    for u in units:
        for i in range(1, end):
            a, b = rec["pos"][i - 1].get(u), rec["pos"][i].get(u)
            if a is not None and b is not None and _d(a, b) < STAND_V:
                tot += 1
    return tot / float(len(units)), None


def loss_own_men(rec, meta):
    if not rec["t"]:
        return None, "no ticks"
    return sum(meta["start"][u] for u in meta["ai"]) - _ai_men(rec, meta, len(rec["t"]) - 1), None


def loss_en_men(rec, meta):
    if not rec["t"]:
        return None, "no ticks"
    return sum(meta["start"][u] for u in meta["en"]) - sum(rec["men"][-1].get(u, 0) for u in meta["en"]), None


def loss_ratio(rec, meta):
    own, en = loss_own_men(rec, meta)[0], loss_en_men(rec, meta)[0]
    if own is None or not en:
        return None, "no enemy losses"
    return own / float(en), None


def owner_unit_seconds(rec, meta):
    """-> (unit-seconds with 3+ owners in 10 s, unit-seconds with an owner) or None without ARB0 data. The ARB0 meter's
    window rule (twai_arbiter.Meter): owners that changed inside (now-10, now] plus the owner at the window start."""
    if not any(rec["own"]):
        return None
    hist, bad, total = {}, 0, 0
    ocls = meta.get("owner_cls") or {}
    for i, t in enumerate(rec["t"]):
        for uid, own in (rec["own"][i] or {}).items():
            if ocls.get(own) == "exit":
                hist.pop(uid, None)
                continue
            h = hist.setdefault(uid, [])
            if not h or h[-1][1] != own:
                h.append((t, own))
            start = t - OWNER_WINDOW_S
            owners = ([o for tt, o in h if tt <= start][-1:]) + [o for tt, o in h if tt > start]
            total += 1
            if len(set(owners)) >= OWNER_MAX:
                bad += 1
    return bad, total


def owner3_s(rec, meta):
    r = owner_unit_seconds(rec, meta)
    return (None, "no ARB0 owner data in this tree") if r is None else (r[0], None)


def owner3_pct(rec, meta):
    r = owner_unit_seconds(rec, meta)
    if r is None:
        return None, "no ARB0 owner data in this tree"
    return (100.0 * r[0] / r[1]) if r[1] else 0.0, None


def others_s(rec, meta):
    if not any(rec["grp"]):
        return None, "no group data"
    n = 0
    for i, ph in enumerate(rec["phase"]):
        if ph == "engage":
            n += sum(1 for u, g in (rec["grp"][i] or {}).items() if g == "others" and u in meta["ai"]
                     and u in rec["pos"][i])
    return n, None


def _order_changed(rec, i, uid):
    """Churn: the order of uid at record i differs from record i - 1 in kind, in the end point of a move (NEW_ORDER_M) or in
    the target of an attack. Unlike _new_order (T6 reaction) a changed attack target counts. Record 0 never counts."""
    if i < 1:
        return False
    cur, prev = (rec["ord"][i] or {}).get(uid), (rec["ord"][i - 1] or {}).get(uid)
    if not cur:
        return False
    if not prev or prev[0] != cur[0]:
        return True
    if cur[0] == "move":
        return _d((prev[1], prev[2]), (cur[1], cur[2])) >= NEW_ORDER_M
    if cur[0] == "attack":
        return prev[1] != cur[1]
    return False


def dead_s(rec, meta):
    """Records after the first contact where no live AI unit is within MELEE_M of an enemy and none fired, while a live AI
    unit and a live enemy unit are within DEAD_NEAR_M (the armies stand off, nobody fights). The standoff / cowardice meter."""
    c = first_contact_idx(rec, meta)
    if c is None:
        return None, "no contact in the run"
    n = 0
    for i in range(c, len(rec["t"])):
        pos = rec["pos"][i]
        ai = [pos[a] for a in meta["ai"] if a in pos and a not in rec["rout"][i]]
        en = [pos[e] for e in meta["en"] if e in pos and e not in rec["rout"][i]]
        if not ai or not en:
            continue
        gap = min(_d(p, q) for p in ai for q in en)
        if gap <= MELEE_M or rec["fired"][i] or gap > DEAD_NEAR_M:
            continue
        n += 1
    return n, None


def churn_rider(rec, meta):
    riders = [u for u in meta["ai"] if meta["cls"].get(u) == "rider"]
    if not riders:
        return None, "no rider in the scene"
    changes, secs = 0, 0
    for i, ph in enumerate(rec["phase"]):
        if ph != "engage":
            continue
        for u in riders:
            if u in rec["pos"][i] and u not in rec["rout"][i]:
                secs += 1
                if _order_changed(rec, i, u):
                    changes += 1
    if not secs:
        return None, "no rider seconds in the engage phase"
    return changes * 10.0 / secs, None


def ridethrough_n(rec, meta):
    """Episodes of a rider (not general, missile riders too) that moves while a live enemy unit is within MELEE_M and the
    rider has no attack order on that enemy and did not fire in that second: its path crosses the enemy. An episode is a
    (rider, enemy) pair, seen again after RIDE_GAP_S counts anew. The sim has no collision and no damage while passing."""
    riders = [u for u in meta["ai"] if meta["cls"].get(u) == "rider"]
    if not riders:
        return None, "no rider in the scene"
    last, n = {}, 0
    for i in range(1, len(rec["t"])):
        pos, prev = rec["pos"][i], rec["pos"][i - 1]
        for u in riders:
            p, q = pos.get(u), prev.get(u)
            if p is None or q is None or u in rec["rout"][i] or u in rec["fired"][i] or _d(p, q) <= RIDE_MOVE_M:
                continue
            o = (rec["ord"][i] or {}).get(u)
            for e in _live_enemy_near(rec, meta, i, u, MELEE_M):
                if e in rec["rout"][i] or (o and o[0] == "attack" and o[1] == e):
                    continue
                if (u, e) not in last or i - last[(u, e)] > RIDE_GAP_S:
                    n += 1
                last[(u, e)] = i
    return n, None


def _main_melee(rec, meta, i, uid, foes):
    pos = rec["pos"][i]
    return uid in pos and bool(_live_enemy_near(rec, meta, i, uid, MELEE_M, foes))


def _mains(meta):
    return ([u for u in meta["ai"] if meta["cls"].get(u) == "main"],
            [u for u in meta["en"] if meta["cls"].get(u) == "main"])


def _head_on_idx(rec, meta):
    """Records where a live AI main line unit is within MELEE_M of a live enemy main line unit."""
    am, em = _mains(meta)
    fe = set(em)
    return [i for i in range(len(rec["t"])) if any(_main_melee(rec, meta, i, u, fe) for u in am)]


def head_on_first_s(rec, meta):
    am, em = _mains(meta)
    if not am or not em:
        return None, "a side has no main-line foot"
    idx = _head_on_idx(rec, meta)
    return (None, "the main lines never met") if not idx else (rec["t"][idx[0]] - start_tick(rec), None)


def head_on_s(rec, meta):
    am, em = _mains(meta)
    if not am or not em:
        return None, "a side has no main-line foot"
    return len(_head_on_idx(rec, meta)), None


def melee_us_ai(rec, meta):
    am, _em = _mains(meta)
    if not am:
        return None, "no main-line foot in the AI army"
    fo = set(meta["en"])
    return sum(1 for i in range(len(rec["t"])) for u in am if _main_melee(rec, meta, i, u, fo)), None


def melee_us_en(rec, meta):
    _am, em = _mains(meta)
    if not em:
        return None, "no main-line foot in the enemy army"
    fo = set(meta["ai"])
    n = 0
    for i in range(len(rec["t"])):
        pos = rec["pos"][i]
        for e in em:
            p = pos.get(e)
            if p is not None and any(a in pos and _d(p, pos[a]) <= MELEE_M for a in fo):
                n += 1
    return n, None


def _idx_at_tick(rec, tick):
    for i, t in enumerate(rec["t"]):
        if t >= tick:
            return i
    return len(rec["t"]) - 1 if rec["t"] else None


def _first_wd_tick(rec, meta, applied):
    ai = set(meta["ai"])
    ts = [t for t, u, sig in applied if sig in QUIT_ORDERS and u in ai]
    return min(ts) if ts else None


def wd_first_s(rec, meta, applied):
    t = _first_wd_tick(rec, meta, applied)
    return (None, "no AI unit got a withdraw or rout order") if t is None else (t - start_tick(rec), None)


def wd_units(rec, meta, applied):
    ai = set(meta["ai"])
    return len({u for _t, u, sig in applied if sig in QUIT_ORDERS and u in ai}), None


def hopeless_s(rec, meta):
    for i, h in enumerate(rec["hopeless"]):
        if h:
            return rec["t"][i] - start_tick(rec), None
    return None, "the hopeless flag never set"


def _quit_idx(rec, meta, applied):
    """Record of the first AI withdraw or rout order or the first hopeless flag, whichever is earlier, else None."""
    cands = []
    t = _first_wd_tick(rec, meta, applied)
    if t is not None:
        cands.append(_idx_at_tick(rec, t))
    for i, h in enumerate(rec["hopeless"]):
        if h:
            cands.append(i)
            break
    return min(cands) if cands else None


def _loss_pct(rec, meta, i, side):
    ids = meta[side]
    start = sum(meta["start"][u] for u in ids)
    if not start:
        return None
    return 100.0 * (start - sum(rec["men"][i].get(u, 0) for u in ids)) / start


def quit_loss_own_pct(rec, meta, applied):
    i = _quit_idx(rec, meta, applied)
    return (None, "the AI neither withdrew nor set hopeless") if i is None else (_loss_pct(rec, meta, i, "ai"), None)


def quit_loss_en_pct(rec, meta, applied):
    i = _quit_idx(rec, meta, applied)
    return (None, "the AI neither withdrew nor set hopeless") if i is None else (_loss_pct(rec, meta, i, "en"), None)


def loss_own_pct(rec, meta):
    return (None, "no ticks") if not rec["t"] else (_loss_pct(rec, meta, len(rec["t"]) - 1, "ai"), None)


def loss_en_pct(rec, meta):
    return (None, "no ticks") if not rec["t"] else (_loss_pct(rec, meta, len(rec["t"]) - 1, "en"), None)


def gen_idle_s(rec, meta):
    gens = _generals(meta)
    if not gens:
        return None, "no general in the scene"
    n = 0
    for i, ph in enumerate(rec["phase"]):
        if ph != "engage":
            continue
        for g in gens:
            if g in rec["pos"][i] and g not in rec["rout"][i] and not _has_task(rec, meta, i, g):
                n += 1
    return n, None


ERR_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_+]*\s+error\b")


def err_lines(logs):
    """logs: [[tick, text]]. Lines like 'ARB0 error: ...' (first word, a space, 'error')."""
    return sum(1 for _t, x in logs if ERR_RE.match(x.strip())), None


def unk1_line(logs):
    return ("yes" if any(x.startswith("UNK1:") for _t, x in logs) else "no"), None


P95_RE = re.compile(r"ms p95/max total (\d+)/(\d+)")


def arb0c_p95_ms(logs):
    for _t, x in logs:
        if x.startswith("ARB0c summary"):
            m = P95_RE.search(x)
            if m:
                return float(m.group(1)), None
    return None, "no ARB0c summary line (needs field ticks and Commander.close)"


def ps1_ratio(logs):
    for _t, x in logs:
        if x.startswith("PS1: power ratio"):
            try:
                return float(x.split()[3]), None
            except (ValueError, IndexError):
                break
    return None, "no PS1 line in the log"


def measure(raw):
    """raw = one child result {"rec","meta","logs","applied","tick_exc"} -> {metric key: [value, na_reason]}."""
    rec, meta, logs = raw["rec"], raw["meta"], [tuple(x) for x in raw["logs"]]
    out = {
        "contact_s": contact_s(rec, meta),
        "wd_early": wd_early(rec, meta, raw["applied"]),
        "hopeless_early": hopeless_early(rec, meta),
        "t6_loss_men": t6_loss_men(rec, meta),
        "t6_react_s": t6_react_s(rec, meta),
        "mainline_melee": mainline_melee(rec, meta),
        "gen_melee_s": gen_melee_s(rec, meta),
        "gen_evade_s": gen_evade_s(rec, meta),
        "gen_lost": gen_lost(rec, meta),
        "rider_idle_s": rider_idle_s(rec, meta),
        "rider_combat_s": rider_combat_s(rec, meta),
        "halt_s": halt_s(rec, meta),
        "loss_own_men": loss_own_men(rec, meta),
        "loss_en_men": loss_en_men(rec, meta),
        "loss_ratio": loss_ratio(rec, meta),
        "gen_idle_s": gen_idle_s(rec, meta),
        "dead_s": dead_s(rec, meta),
        "churn_rider": churn_rider(rec, meta),
        "ridethrough_n": ridethrough_n(rec, meta),
        "head_on_first_s": head_on_first_s(rec, meta),
        "head_on_s": head_on_s(rec, meta),
        "melee_us_ai": melee_us_ai(rec, meta),
        "melee_us_en": melee_us_en(rec, meta),
        "wd_first_s": wd_first_s(rec, meta, raw["applied"]),
        "wd_units": wd_units(rec, meta, raw["applied"]),
        "hopeless_s": hopeless_s(rec, meta),
        "quit_loss_own_pct": quit_loss_own_pct(rec, meta, raw["applied"]),
        "quit_loss_en_pct": quit_loss_en_pct(rec, meta, raw["applied"]),
        "loss_own_pct": loss_own_pct(rec, meta),
        "loss_en_pct": loss_en_pct(rec, meta),
        "owner3_s": owner3_s(rec, meta),
        "owner3_pct": owner3_pct(rec, meta),
        "others_s": others_s(rec, meta),
        "err_lines": err_lines(logs),
        "tick_exc": (len(raw.get("tick_exc") or []), None),
        "unk1_line": unk1_line(logs),
        "arb0c_p95_ms": arb0c_p95_ms(logs),
        "ps1_ratio": ps1_ratio(logs),
    }
    return {k: [v, na] for k, (v, na) in out.items()}


# ---------------------------------------------------------------- scenes (built in the child, after the tree is on the path)

def _vilsim():
    """The village scene data of twai_vilsim_bene (loaded by path under a private name: its tool folder is not put on
    sys.path, the old trees' own tools folders must win)."""
    spec = importlib.util.spec_from_file_location("scenebank_vilsim_data", VILSIM)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _prebattle(kind, ai_role):
    """Minimal twai_prebattle.txt of a field battle ('field' or 'ambush'); the player is px_player."""
    pl = "px_player"
    att, dfn = ("ax_ai", pl) if ai_role == "attacker" else (pl, "ax_ai")
    bt = "land_ambush" if kind == "ambush" else "land_normal"
    return ("pb.battle_type=%s\npb.ambush_battle=%s\nplayer_faction=%s\nattacker.faction=%s\ndefender.faction=%s\n" % (
        bt, "true" if kind == "ambush" else "false", pl, att, dfn))


def _shoot(S, reach=40.0):
    """Player script: a missile unit fires at the nearest AI unit in its range (15 m minimum), else it holds."""
    import math as _m

    def s(sim, e):
        mine = [a for a in sim.live("A") if not a.routing]
        if (e.rng or 0) > 0 and e.ammo > 0:
            inr = [(_m.dist(a.pos(), e.pos()), a) for a in mine if 15.0 < _m.dist(a.pos(), e.pos()) <= e.rng]
            if inr:
                e.order = ("attack", min(inr, key=lambda x: x[0])[1].id, None)
                return True
        return S.hold(reach)(sim, e)
    return s


def _scripts(S, E, shooting=True):
    sc = {}
    for e in E:
        sc[e.id] = _shoot(S) if (shooting and (e.rng or 0) > 0) else S.hold(40.0)
    return sc


def _field_ai(S, t):
    """The AI side of the field scenes: general, 4 foot, 2 skirmishers behind, 2 riders. t: type keys (or the defaults)."""
    A = [S.unit("A1.1", "Rom_General", 0, -260), S.unit("A1.2", "Rom_Hastati", -75, -200),
         S.unit("A1.3", "Rom_Principes", -25, -200), S.unit("A1.4", "Rom_Principes", 25, -200),
         S.unit("A1.5", "Rom_Hastati", 75, -200), S.unit("A1.6", "Rom_Velites", -40, -235),
         S.unit("A1.7", "Gre_Slingers", 40, -235), S.unit("A1.8", "Rom_Equites", -170, -210),
         S.unit("A1.9", "Rom_Equites", 170, -210)]
    return A


def _field_en(S):
    """The player side of the field scenes: general, 4 foot (the spear units at 200 men like the AI's, so the sides are
    equal in men: 1450 each), 2 shooters, 2 riders."""
    return [S.unit("E1.1", "Car_General", 0, 260), S.unit("E1.2", "Car_Infantry", -75, 200),
            S.unit("E1.3", "Car_Libyan_Spears", -25, 200, men=200), S.unit("E1.4", "Car_Libyan_Spears", 25, 200, men=200),
            S.unit("E1.5", "Car_Infantry", 75, 200), S.unit("E1.6", "Gre_Slingers", -40, 235),
            S.unit("E1.7", "Gre_Cretan_Archers", 40, 235), S.unit("E1.8", "Car_Cav", 170, 210),
            S.unit("E1.9", "Car_Cav", -170, 210)]


# ---------------------------------------------------------------- army mix scenes (14.12.)
# One army = a list of (slot, unit key, men). Slots: gen (back centre), line (main foot, one row), skirm (foot missiles
# and light foot behind the row), wing (riders, incl. missile riders, on both flanks). men None = the unit's own size.
# The keys are DeI keys of real factions (picked by role from the unit data, no number is typed here); the men are set so
# that the stats power (twai_strength k_role x q x men, the engine's own measure) of both sides is about equal. The sizing
# is recomputed by spec_power() and checked in test_twai_scenebank_mix.py.
ROMAN = [("gen", "Rom_General", None),
         ("line", "Rom_Legionaries", None), ("line", "Rom_Principes", None), ("line", "Rom_Principes", None),
         ("line", "Rom_Legionaries", None),
         ("skirm", "Rom_Velites", None), ("skirm", "Rom_Leves", None),
         ("wing", "Rom_Equites", None), ("wing", "Rom_Equites", None)]
MIXES = {
    # Hellenic: half riders (2 shock, 2 javelin riders), 3 foot, 1 archer
    "cav": [("gen", "Gre_Agema_Cav_com", None),
            ("wing", "Gre_Companion_Cav", None), ("wing", "Gre_Companion_Cav", None),
            ("wing", "Gre_Prodromoi", None), ("wing", "Gre_Prodromoi", None),
            ("line", "Gre_Hoplites", None), ("line", "Gre_Hoplites", None), ("line", "Gre_Light_Hoplites", None),
            ("skirm", "Gre_Cretan_Archers", None)],
    # steppe: 5 missile riders (3 horse archers, 1 skirmisher, 1 javelin rider), 1 lancer, 1 foot
    "horse_archers": [("gen", "Ste_East_Sarmatian_Guard", None),
                      ("wing", "Ste_Horse_Archers", None), ("wing", "Ste_Horse_Archers", None),
                      ("wing", "Ste_Horse_Archers", None), ("wing", "Ste_Horse_Skirm", None),
                      ("wing", "Ste_East_Sarmatian_Riders", None), ("wing", "Ste_Lancers", None),
                      ("line", "Par_Swordmen", None)],
    # barbarian: 5 swordsmen, 1 shock rider, 1 javelin rider
    "swords": [("gen", "Cel_averni_royal_cav_early", None),
               ("line", "Ger_Sword_Masters", None), ("line", "Ger_Lugii_Elite_Swordsmen", None),
               ("line", "Ger_Lugii_Elite_Swordsmen", None), ("line", "Ger_Herunautoz", None),
               ("line", "Ger_late_noble_swordsmen", None),
               ("wing", "Ger_Marhathegnoz", None), ("wing", "Ger_Lugii_Horse_Skirmishers", None)],
    # Hellenic: 3 pike units, 1 hoplites, 1 spear (5 spear units), 1 archer, 1 shock rider
    "spears": [("gen", "Gre_Early_Agema_Cav_com", None),
               ("line", "Gre_Foot_Companions", None), ("line", "Gre_Foot_Companions", None),
               ("line", "Gre_Ephesian_Pikemen", None), ("line", "Gre_Hoplites", None),
               ("line", "Gre_Spar_Thorax_Spears", None),
               ("skirm", "Gre_Archers", None), ("wing", "Gre_Companion_Cav", None)],
    # Hellenic: 8 foot missile units, 2 light hoplites as screen, 1 javelin rider
    "missile": [("gen", "Gre_Agema_Cav_com", None),
                ("line", "Gre_Light_Hoplites", None), ("line", "Gre_Light_Hoplites", None),
                ("skirm", "Gre_Cretan_Archers", None), ("skirm", "Gre_Cretan_Archers", None),
                ("skirm", "Gre_Slingers", None), ("skirm", "Gre_Rhodian_Slingers", None),
                ("skirm", "Gre_Archers", None), ("skirm", "Gre_Light_Peltasts", None),
                ("skirm", "Gre_Rhodian_Slingers", None), ("skirm", "Gre_Slingers", None),
                ("wing", "Gre_Skirm_Cav", None)],
}
# men per unit of the mix side (same order as the spec; the general keeps its size, the others are scaled by one factor
# per scene and rounded to 5) so that the stats power of both sides is about equal. AI attacks: the AI side is 1.06 of
# the player (the PS1 posture rule attacks over 1.0); AI defends: 0.97; mirror scenes: the player side is the mix, the AI
# the Roman army at 1.06. Checked by test_twai_scenebank_mix.py with spec_power().
MIX_MEN = {
    "mix_cav": [100, 85, 85, 100, 100, 165, 165, 165, 145],
    "mix_cav_def": [100, 75, 75, 90, 90, 150, 150, 150, 130],
    "mix_horse_archers": [120, 120, 120, 120, 120, 120, 120, 200],
    "mix_swords": [100, 185, 185, 185, 185, 185, 90, 110],
    "mix_swords_def": [100, 165, 165, 165, 165, 165, 80, 100],
    "mix_spears": [100, 250, 250, 250, 195, 195, 170, 95],
    "mix_missile": [100, 205, 205, 180, 180, 180, 180, 180, 180, 180, 180, 125],
    "player_cav": [100, 70, 70, 85, 85, 145, 145, 145, 125],
    "player_spears": [100, 215, 215, 215, 170, 170, 145, 85],
}


def _army(S, prefix, sgn, spec, men=None):
    """Units of one side. sgn -1: the AI side (z < 0, faces +z), +1: the player side. Ids prefix + '.1' ... Order of the
    ids: general, line, skirmishers, wings. men: list of men per spec entry (same order as the spec), None = spec men."""
    mens = list(men) if men else [s[2] for s in spec]
    idx = {slot: [k for k, s in enumerate(spec) if s[0] == slot] for slot in ("gen", "line", "skirm", "wing")}
    pos = {}
    for k in idx["gen"]:
        pos[k] = (0.0, sgn * 260.0)
    for j, k in enumerate(idx["line"]):
        pos[k] = ((j - (len(idx["line"]) - 1) / 2.0) * 55.0, sgn * 200.0)
    for j, k in enumerate(idx["skirm"]):
        pos[k] = ((j - (len(idx["skirm"]) - 1) / 2.0) * 50.0, sgn * 235.0)
    reach = max([abs(pos[k][0]) for k in idx["line"]] + [110.0]) + 60.0
    for j, k in enumerate(idx["wing"]):
        pos[k] = ((1 if j % 2 else -1) * (reach + 45.0 * (j // 2)), sgn * 210.0)
    out = []
    for n, k in enumerate(idx["gen"] + idx["line"] + idx["skirm"] + idx["wing"], 1):
        u = S.unit("%s.%d" % (prefix, n), spec[k][1], pos[k][0], pos[k][1], men=mens[k])
        if sgn > 0:
            u.bearing = 180.0
        out.append(u)
    return out


def spec_power(spec, men=None, db=None):
    """Stats power of an army spec: sum of k_role x q x men (twai_strength, the engine's own measure, no fatigue, no morale).
    Lazy imports: only the calibration and the test call it."""
    import twai_strength as STR
    import twai_tactics as T
    if db is None:
        import _twaipath
        db = T.UnitDB(os.path.join(_twaipath.MOD_CODE, "twai_units.json"))
    tot = 0.0
    for k, s in enumerate(spec):
        d = db.get(s[1])
        m = (men[k] if men else s[2])
        m = m if m is not None else d["men"]
        tot += STR.k_role(db, d.get("role") or db.role_of({"type": s[1]})) * STR.q(db, s[1], 0, None) * m
    return tot


def _mix_units(S, name):
    """-> (A, E): the mix is the AI side or the player side (MIX_SCENE_DEF), the other side is the Roman army."""
    mix, ai_is_mix = MIX_SCENE_DEF[name][:2]
    mx = MIX_MEN.get(name)
    if ai_is_mix:
        return _army(S, "A1", -1, MIXES[mix], mx), _army(S, "E1", 1, ROMAN)
    return _army(S, "A1", -1, ROMAN), _army(S, "E1", 1, MIXES[mix], mx)


# name: (mix, the AI has the mix, AI role, player behaviour: script = shoot and hold like the old scenes, default = the
# sim's enemy walks at the nearest AI unit and attacks, so the player riders charge)
MIX_SCENE_DEF = {
    "mix_cav": ("cav", True, "attacker", "script"),
    "mix_cav_def": ("cav", True, "defender", "default"),
    "mix_horse_archers": ("horse_archers", True, "attacker", "script"),
    "mix_swords": ("swords", True, "attacker", "script"),
    "mix_swords_def": ("swords", True, "defender", "default"),
    "mix_spears": ("spears", True, "attacker", "script"),
    "mix_missile": ("missile", True, "attacker", "script"),
    "player_cav": ("cav", False, "attacker", "default"),
    "player_spears": ("spears", False, "attacker", "script"),
}


def build_scene(S, name):
    """-> dict(sim, prebattle (text), village (bool), tick0). S = the tree's twai_scene module."""
    if name == "field_attack":
        A, E = _field_ai(S, None), _field_en(S)
        return dict(sim=S.SceneSim(A + E, _scripts(S, E)), prebattle=_prebattle("field", "attacker"), village=False,
                    tick0=0)
    if name == "field_defence":
        A, E = _field_ai(S, None), _field_en(S)
        return dict(sim=S.SceneSim(A + E), prebattle=_prebattle("field", "defender"), village=False, tick0=0)
    if name == "ai_weaker_shoot":
        # the AI: 3 foot, 1 skirmisher, 1 rider, general; the player: 3 foot, 4 missile units 145 to 175 m from the AI line
        # (inside their range from the start), 1 rider, general, the foot line far behind (ratio about 0.8)
        A = [S.unit("A1.1", "Rom_General", 0, -250), S.unit("A1.2", "Rom_Hastati", -60, -190),
             S.unit("A1.3", "Rom_Principes", 0, -190), S.unit("A1.4", "Rom_Hastati", 60, -190),
             S.unit("A1.5", "Rom_Velites", 0, -225), S.unit("A1.6", "Rom_Equites", 150, -200)]
        E = [S.unit("E1.1", "Car_General", 0, 250), S.unit("E1.2", "Car_Libyan_Spears", -60, 190),
             S.unit("E1.3", "Car_Libyan_Spears", 60, 190), S.unit("E1.4", "Car_Infantry", 0, 190),
             S.unit("E1.5", "Gre_Slingers", -70, -30), S.unit("E1.6", "Gre_Rhodian_Slingers", 70, -30),
             S.unit("E1.7", "Gre_Cretan_Archers", -20, -45), S.unit("E1.8", "Gre_Cretan_Archers", 20, -45),
             S.unit("E1.9", "Car_Cav", 160, 200)]
        return dict(sim=S.SceneSim(A + E, _scripts(S, E)), prebattle=_prebattle("field", "defender"), village=False,
                    tick0=0)
    if name == "ambush":
        # the AI ambushes from the west flank, 110 to 130 m from a standing column of the player (z 60 to 330)
        A = [S.unit("A1.1", "Rom_General", -230, 190), S.unit("A1.2", "Rom_Hastati", -120, 90),
             S.unit("A1.3", "Rom_Principes", -125, 150), S.unit("A1.4", "Rom_Principes", -130, 210),
             S.unit("A1.5", "Rom_Hastati", -125, 270), S.unit("A1.6", "Rom_Velites", -170, 120),
             S.unit("A1.7", "Gre_Slingers", -170, 240), S.unit("A1.8", "Rom_Equites", -190, 60),
             S.unit("A1.9", "Rom_Equites", -190, 300)]
        E = [S.unit("E1.1", "Car_General", 0, 190), S.unit("E1.2", "Car_Infantry", 0, 60),
             S.unit("E1.3", "Car_Libyan_Spears", 0, 110), S.unit("E1.4", "Car_Libyan_Spears", 0, 160),
             S.unit("E1.5", "Car_Infantry", 0, 220), S.unit("E1.6", "Gre_Slingers", 0, 270),
             S.unit("E1.7", "Gre_Cretan_Archers", 0, 320), S.unit("E1.8", "Car_Cav", 30, 100),
             S.unit("E1.9", "Car_Cav", 30, 290)]
        for u in A:
            u.bearing = 90.0
        for u in E:
            u.bearing = 270.0
        return dict(sim=S.SceneSim(A + E, {}), prebattle=_prebattle("ambush", "attacker"), village=False, tick0=0)
    if name in MIX_SCENE_DEF:
        role, beh = MIX_SCENE_DEF[name][2:]
        A, E = _mix_units(S, name)
        return dict(sim=S.SceneSim(A + E, _scripts(S, E) if beh == "script" else None),
                    prebattle=_prebattle("field", role), village=False, tick0=0)
    if name == "unknown_types":
        A = _field_ai(S, None)
        fake = {"A1.2": ("pan_hoplitai_x", "Gre_Hoplites"), "A1.3": ("pan_hoplitai_x", "Gre_Hoplites"),
                "A1.4": ("pan_hoplitai_x", "Gre_Hoplites"), "A1.5": ("pan_hoplitai_x", "Gre_Hoplites"),
                "A1.6": ("pan_toxotai_x", "Gre_Cretan_Archers"), "A1.7": ("pan_toxotai_x", "Gre_Cretan_Archers"),
                "A1.8": ("pan_hippeis_x", "Gre_Royal_Cav"), "A1.9": ("pan_hippeis_x", "Gre_Royal_Cav")}
        for i, u in enumerate(A):
            if u.id in fake:   # keep position and id, take the sim stats of a known type, then rename it
                typ, base = fake[u.id]
                n = S.unit(u.id, base, u.x, u.z)
                n.type = typ
                A[i] = n
        E = _field_en(S)
        return dict(sim=S.SceneSim(A + E, _scripts(S, E)), prebattle=_prebattle("field", "attacker"), village=False,
                    tick0=0)
    if name in ("village_attack", "village_defence"):
        V = _vilsim()
        defence = name == "village_defence"
        units = []
        if not defence:
            for uid, typ, x, z, men in V.AI + V.DEF:
                u = S.unit(uid, typ, x, z, men=men)
                u.bearing = 270.0 if uid.startswith("A") else 90.0
                u.hidden = uid.startswith("E") and V.HIDE_GARRISON
                units.append(u)
            sim = S.SceneSim(units, {u.id: S.hold(40.0) for u in units if u.id.startswith("E")})
        else:
            for uid, typ, x, z, men in V.DEF:   # the garrison is the AI: E1.n -> A1.n
                u = S.unit("A1." + uid.split(".")[1], typ, x, z, men=men)
                u.bearing = 90.0
                units.append(u)
            for uid, typ, x, z, men in V.AI:    # the former AI army attacks as the player: A1.n -> E1.n
                u = S.unit("E1." + uid.split(".")[1], typ, x, z, men=men)
                u.bearing = 270.0
                units.append(u)
            sim = S.SceneSim(units, {})      # the sim's default enemy: walks at the nearest AI unit and attacks
        sim.tick = 48
        pb = open(os.path.join(SESSION, "twai_prebattle.txt"), encoding="utf-8").read()
        if defence:
            pb = pb.replace("player_faction=rom_rome", "player_faction=rom_epirus")
        return dict(sim=sim, prebattle=pb, village=True, tick0=48)
    raise KeyError(name)


def _classify(S, T, u):
    """general | rider | ranged | main from the sim unit and the tree's role."""
    try:
        role = S.role_of(u.type, u.kind)
    except Exception:  # noqa: BLE001
        role = ""
    if u.general or role == "general":
        return "general"
    if u.kind == "cav":
        return "rider"
    if u.kind == "ranged":
        return "ranged"
    return "main"


# ---------------------------------------------------------------- one run (own process)

def _fix_unit_data_path(T, tree_root):
    """The release trees (0.1.6, 0.1.7) keep twai_units.json in twai_mod\\data, the WIP tree also in twai_mod\\code, and
    twai_scene opens it from twai_mod\\code. When the code folder lacks the file, the tree's data folder copy is used
    (same file, no tree is edited): T.UnitDB gets a path redirect before twai_scene is imported."""
    code = os.path.join(tree_root, "twai_mod", "code", "twai_units.json")
    alt = os.path.join(tree_root, "twai_mod", "data", "twai_units.json")
    if os.path.exists(code) or not os.path.exists(alt):
        return
    base = T.UnitDB

    class _UnitDB(base):
        def __init__(self, path, *a, **k):
            base.__init__(self, alt if os.path.abspath(path) == os.path.abspath(code) else path, *a, **k)
    T.UnitDB = _UnitDB


def run_child(tree_root, name, ticks, out):
    """Runs one scene in THIS process with the code of `tree_root` and writes the raw record to `out`."""
    os.environ["TWAI_GAME"] = tempfile.mkdtemp(prefix="twai_scenebank_game_")   # no import may reach the real game folder
    if sys.path and os.path.abspath(sys.path[0]) == HERE:
        sys.path.pop(0)   # the script folder (this tool folder of the WIP tree) must not shadow the tree's modules
    tests = os.path.join(tree_root, "twai_dev", "tests")
    sys.path.insert(0, tests)
    import _twaipath  # noqa: F401,E402
    import twai_tactics as T  # noqa: E402
    _fix_unit_data_path(T, tree_root)
    import twai_scene as S  # noqa: E402
    import twai_exec as X  # noqa: E402
    import twai_general2 as G2  # noqa: E402
    import twai_genfind as GF  # noqa: E402
    if os.path.abspath(os.path.dirname(S.__file__)) != os.path.abspath(tests):
        raise RuntimeError("twai_scene was loaded from %s, not from the tree %s" % (S.__file__, tests))
    sc = build_scene(S, name)
    sim = sc["sim"]
    sim.tick = sc["tick0"]
    for f in os.listdir(S.GAME_DIR):   # a fresh game folder (the temp folder of this process)
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    with open(os.path.join(S.GAME_DIR, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
        f.write(sc["prebattle"])
    logs = []
    log = lambda m: logs.append([sim.tick, m])   # noqa: E731  (every Commander log line with its tick)
    GF.new_battle(S.DB, log, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, log, G2.NullDiag())
    cmd.level = "easy"
    tac = cmd.tac
    notes = []
    if sc["village"]:   # the sure VIL1 pick of the game test (roman_minor_city_c), by hand like twai_vilsim_bene
        try:
            import twai_village as V
            import twai_paths as P
            karten = P.data_path(P.game_dir(), "twai_karten")
            cand = [(t, z) for t, z in V.minor_maps(karten) if t.split("/")[-1] == "roman_minor_city_c"]
            ais = "A" if name == "village_attack" else "E"
            dpos = [(u.x, u.z) for u in sim.units.values() if u.side != ais]
            apos = [(u.x, u.z) for u in sim.units.values() if u.side == ais]
            ld = V.choose([V.load(karten, *cand[0])], dpos, apos, None, None, V.defender_block(tac, dpos))
            V.state(tac)["load"] = ld
        except Exception as e:  # noqa: BLE001
            notes.append("VIL1 map pick not possible in this tree: %s: %s" % (type(e).__name__, str(e)[:100]))
    units = list(sim.units.values())
    meta = {"scene": name, "t0": sim.tick, "ai": [u.id for u in units if u.side == "A"],
            "en": [u.id for u in units if u.side == "E"], "cls": {u.id: _classify(S, T, u) for u in units},
            "start": {u.id: u.men for u in units}, "rng": {u.id: u.rng or 0 for u in units},
            "ammo": {u.id: u.ammo for u in units}, "types": {u.id: u.type for u in units}, "notes": notes}
    rec = {k: [] for k in ("t", "pos", "men", "rout", "ord", "grp", "own", "phase", "fired", "ufire", "hopeless")}
    tick_exc, seq = [], 1000
    for _ in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        try:
            lines = cmd.tick(st) or []
        except Exception as e:  # noqa: BLE001
            lines = []
            tick_exc.append("t=%d %s: %s | %s" % (sim.tick, type(e).__name__, str(e)[:120],
                                                  traceback.format_exc().strip().splitlines()[-3][:160]))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        live = [u for u in units if u.men > 0 and not u.gone]
        rec["t"].append(sim.tick)
        rec["pos"].append({u.id: [round(u.x, 1), round(u.z, 1)] for u in live})
        rec["men"].append({u.id: u.men for u in units})
        rec["rout"].append([u.id for u in units if u.routing or (u.order and u.order[0] == "withdraw")])
        o = {}
        for u in units:
            if u.side != "A" or not u.order:
                continue
            od = u.order
            o[u.id] = [od[0], od[1], od[2]] if od[0] == "move" else [od[0], od[1] if len(od) > 1 else None, None]
        rec["ord"].append(o)
        names = {}
        for g in (getattr(tac, "last_groups", None) or []):
            for x in g.get("units") or []:
                names.setdefault(x, g.get("name", ""))
        rec["grp"].append({k: v for k, v in names.items() if k.startswith("A")})
        own = dict(getattr(getattr(tac, "arb0", None), "owner", None) or {})
        rec["own"].append({k: v for k, v in own.items() if k.startswith("A")})
        rec["phase"].append(str(getattr(tac, "phase", "")))
        rec["fired"].append([u.id for u in units if u.fired and u.side == "A"])
        rec["ufire"].append([u.id for u in units if u.under_fire and u.side == "A"])
        rec["hopeless"].append(bool(getattr(tac, "hopeless", False)))
    try:
        cmd.close()   # ARB0c summary and the other end-of-battle lines
    except Exception as e:  # noqa: BLE001
        tick_exc.append("close %s: %s" % (type(e).__name__, str(e)[:120]))
    try:
        import twai_arbiter as ARB
        meta["owner_cls"] = {o: ARB.owner_of(o)[1] for d in rec["own"] for o in d.values()}
    except Exception:  # noqa: BLE001
        meta["owner_cls"] = {}
    json.dump({"rec": rec, "meta": meta, "logs": logs, "tick_exc": tick_exc,
               "applied": [[a, b, c] for a, b, c, _line in sim.applied]}, open(out, "w"))


# ---------------------------------------------------------------- the driver (main process)

def find_tree(name):
    """A sibling folder `name` of this repo or of one of its parent folders, else None."""
    d = os.path.dirname(ROOT)
    while True:
        p = os.path.join(d, name)
        if os.path.isdir(os.path.join(p, "twai_mod")):
            return p
        nd = os.path.dirname(d)
        if nd == d:
            return None
        d = nd


def parse_roots(items):
    """['v016=path', 'path', ...] -> [(label, path)]; no items: the default trees."""
    out = []
    for it in items:
        for part in [x for x in it.split(",") if x.strip()]:
            if "=" in part:
                label, path = part.split("=", 1)
            else:
                path = part
                base = os.path.basename(os.path.normpath(path))
                label = base[len("twai_"):] if base.startswith("twai_v") else base
            out.append((label, os.path.abspath(path)))
    if out:
        return out
    for lab, nm in (("v016", "twai_v016"), ("v017", "twai_v017")):
        p = find_tree(nm)
        if p:
            out.append((lab, p))
    out.append(("wip", ROOT))
    return out


def run_job(label, tree, name, ticks, rawdir):
    """One child process; -> (label, name, raw dict or None, seconds, error text)."""
    out = os.path.join(rawdir, "%s_%s.json" % (label, name))
    env = dict(os.environ, PYTHONHASHSEED="0")
    env.pop("TWAI_GAME", None)
    t0 = time.time()
    p = subprocess.run([sys.executable, os.path.abspath(__file__), "--one", name, "--tree", tree, "--ticks", str(ticks),
                        "--raw-out", out], env=env, capture_output=True, text=True)
    secs = time.time() - t0
    if p.returncode != 0 or not os.path.exists(out):
        return label, name, None, secs, (p.stderr or p.stdout or "no output")[-1500:]
    with open(out) as f:
        return label, name, json.load(f), secs, ""


def fmt(val, na, kind):
    if val is None:
        return "n/a (%s)" % (na or "?")
    if kind == "t":
        return "%d" % val
    if kind == "i":
        return "%d" % val
    if kind == "share":
        return "%s %.2f" % ("yes" if val >= MAIN_MELEE_SHARE else "no", val)
    if kind == "f1":
        return "%.1f" % val
    if kind == "f2":
        return "%.2f" % val
    return str(val)


def render_md(results, labels, runtimes, crashes):
    """results[label][scene] = {metric: [value, na]} -> markdown text."""
    L = ["# Scene bank table", "", "Trees: %s. Values are seconds, men or counts as defined in the tool docstring of "
         "`twai_dev/tools/twai_scenebank.py`. n/a (reason) = the sim or the tree cannot give the number." % ", ".join(labels), ""]
    for sc in ALL_SCENES:
        if not any(sc in results.get(lb, {}) for lb in labels):
            continue
        L += ["## %s" % SCENE_TEXT[sc], "", "| Metric | Target | " + " | ".join(labels) + " |",
              "|---|---|" + "|".join("---" for _ in labels) + "|"]
        for key, label, scenes, direction, kind in METRICS:
            if scenes is not None and sc not in scenes:
                continue
            cells = []
            for lb in labels:
                r = results.get(lb, {}).get(sc)
                if r is None:
                    cells.append("crash" if (lb, sc) in crashes else "-")
                else:
                    v, na = r[key]
                    cells.append(fmt(v, na, kind))
            L.append("| %s | %s | %s |" % (label, direction, " | ".join(cells)))
        L.append("")
    na = {}
    for sc in ALL_SCENES:
        for key, label, scenes, _d2, _k in METRICS:
            if scenes is not None and sc not in scenes:
                continue
            for lb in labels:
                r = results.get(lb, {}).get(sc)
                if r is not None and r[key][0] is None:
                    na.setdefault((SCENE_TEXT[sc], label, r[key][1]), []).append(lb)
    if na:
        L += ["## n/a cells", ""]
        L += ["- %s, %s: %s (%s)" % (sc, label, why, ", ".join(lbs)) for (sc, label, why), lbs in na.items()]
        L.append("")
    L += ["## Runtime (seconds, sum of the scene processes per tree; the processes ran in parallel)", ""]
    cols = [x for x in ALL_SCENES if any(x in runtimes.get(lb, {}) for lb in labels)]
    L += ["| Tree | " + " | ".join(["total"] + cols) + " |", "|---|" + "|".join("---" for _ in range(len(cols) + 1)) + "|"]
    for lb in labels:
        rt = runtimes.get(lb, {})
        L.append("| %s | %d | %s |" % (lb, sum(rt.values()), " | ".join("%d" % rt[x] if x in rt else "-" for x in cols)))
    L += ["", LIMITS, ""]
    return "\n".join(L)


def render_by_metric(results, labels, scenes):
    """One table per metric: a row per scene, a column per tree (the report of the mix runs)."""
    L = ["# Scene bank by metric", "", "Trees: %s." % ", ".join(labels), ""]
    for key, label, only, direction, kind in METRICS:
        rows = [sc for sc in scenes if (only is None or sc in only) and any(sc in results.get(lb, {}) for lb in labels)]
        if not rows:
            continue
        L += ["## %s" % label, "", "Target: %s" % (direction or "none"), "", "| Scene | " + " | ".join(labels) + " |",
              "|---|" + "|".join("---" for _ in labels) + "|"]
        for sc in rows:
            cells = []
            for lb in labels:
                r = results.get(lb, {}).get(sc)
                cells.append("-" if r is None else fmt(r[key][0], r[key][1], kind))
            L.append("| %s | %s |" % (sc, " | ".join(cells)))
        L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", action="append", default=[])
    ap.add_argument("--scenes", default="")
    ap.add_argument("--ticks", type=int, default=SCENE_TICKS)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--raw", default="")
    ap.add_argument("--one", default="")
    ap.add_argument("--tree", default="")
    ap.add_argument("--raw-out", default="")
    a = ap.parse_args(argv)
    if a.one:   # child
        run_child(a.tree, a.one, a.ticks, a.raw_out)
        return 0
    roots = parse_roots(a.root)
    short = {"old": SCENE_NAMES, "mix": MIX_SCENES, "all": ALL_SCENES}
    scenes = []
    for s_ in [x for x in a.scenes.split(",") if x]:
        scenes += short.get(s_, [s_])
    scenes = scenes or SCENE_NAMES
    bad = [s for s in scenes if s not in ALL_SCENES]
    if bad:
        print("unknown scene(s): %s" % ", ".join(bad))
        return 2
    rawdir = a.raw or tempfile.mkdtemp(prefix="twai_scenebank_")
    os.makedirs(rawdir, exist_ok=True)
    os.makedirs(a.out, exist_ok=True)
    jobs = [(lb, tr, sc) for lb, tr in roots for sc in scenes]
    print("scene bank: %d trees x %d scenes, %d ticks, %d parallel jobs" % (len(roots), len(scenes), a.ticks, a.jobs))
    sys.stdout.flush()
    results, runtimes, crashes, errors, raws = {}, {}, set(), {}, {}
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = [ex.submit(run_job, lb, tr, sc, a.ticks, rawdir) for lb, tr, sc in jobs]
        for f in futs:
            lb, sc, raw, secs, err = f.result()
            runtimes.setdefault(lb, {})[sc] = secs
            if raw is None:
                crashes.add((lb, sc))
                errors[(lb, sc)] = err
                print("CRASH %s %s:\n%s" % (lb, sc, err))
            else:
                results.setdefault(lb, {})[sc] = measure(raw)
                raws[(lb, sc)] = raw
                print("done %s %s in %d s" % (lb, sc, secs))
            sys.stdout.flush()
    labels = [lb for lb, _ in roots]
    for lb in labels:
        data = {"label": lb, "ticks": a.ticks, "runtime_s": {s: round(t, 1) for s, t in runtimes.get(lb, {}).items()},
                "scenes": {}}
        for sc in scenes:
            if (lb, sc) in crashes:
                data["scenes"][sc] = {"crashed": errors[(lb, sc)]}
                continue
            raw = raws[(lb, sc)]
            data["scenes"][sc] = {"metrics": {k: {"value": v[0], "na": v[1]} for k, v in results[lb][sc].items()},
                                  "tick_exceptions": raw.get("tick_exc") or [], "notes": raw["meta"].get("notes") or []}
        with open(os.path.join(a.out, "scenebank_%s.json" % lb), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
    md = render_md(results, labels, runtimes, crashes)
    with open(os.path.join(a.out, "scenebank.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(a.out, "scenebank_by_metric.md"), "w", encoding="utf-8") as f:
        f.write(render_by_metric(results, labels, scenes))
    print(md)
    if not a.raw:
        shutil.rmtree(rawdir, True)
    return 1 if crashes else 0


if __name__ == "__main__":
    sys.exit(main())
