"""twai_general2.py - General with a tactics core (M2). Claude makes the battle plan, Python executes it.

Difference from twai_general.py:
  - Claude no longer delivers a group plan every few seconds, but one battle plan (posture, anchor of the line,
    facing, role of every unit, ambush, key terrain). He is asked at the start and only on
    important occasions (reinforcement, line breaks, general falls, enemy in the rear, phase stalls), otherwise
    at most every 3 minutes.
  - The tactician (twai_tactics.py) builds from it every second the tasks for the executor (twai_exec.py) and
    switches abilities (bridge 4e: o=A1.3,ability,<key>).
  - Until the first plan from Claude has arrived, and when Claude fails, the tactician leads with his default plan.
    The units no longer go back to the game AI.
  - Briefing with unit values from twai_units.json and skills and traits of the commanders from
    twai_prebattle.txt (campaign script 3).

Start:
    python twai_general2.py --dir "<game folder>"
Options: --level easy|normal|hard (easy: without Claude, default plan only), --model sonnet, --dry,
          --backend rules (without Claude).
"""

import twai_slotprobe as SLP   # LND1 fix 13.12.: beach slot probe (test only)
import argparse
import json
import os
import subprocess
import tempfile
import threading
import time

import twai_exec as X
import twai_watchdog as WDG   # WDG1: heartbeat line hb= for the bridge watchdog
import twai_genabil as GA
import twai_artillery as ART   # Z24: refused shot types from twai_log.txt
import twai_paths as P
import twai_tactics as T
import twai_siege as SG        # Z18d: ammunition table of the mod set
import twai_landing as LND     # LND1 fix 08.12. (5): the planner pull guard reads the E503R drift resends
import twai_unitset as US      # Z18d: unit data by mod set (used_mods.txt)
import twai_autobuild as AB    # AB1: unit data for a new or updated battle mod (switch AB.AUTOBUILD_ON)
import twai_unitload as UL     # Z30: unit values from the active load order at every start (switch UL.Z30_ON)
import twai_deploy as DP       # Z26a: deployment of the siege defence by teleport
import twai_startplan as SP    # Package S: start plan, system prompt by battle type
import twai_giveup as GU       # GU1b: battle kind/side/give-up rule for the overlay feed
import twai_genfind as GF      # NG1: armies without a general (settlement garrison)
import twai_retreat as RW      # RW1: leave the field only by withdraw (prompt text)
import twai_battlefield as BF  # SO1: sally out on a field map is a field battle
import twai_fort as FT        # FORT1: fort battle (fortify stance) from the deployment on the encampment map
import twai_deployables as DPL  # DPL2: deployables of both sides from the campaign situation
import twai_forestdeploy as FD2  # FD2: the forest detachment deploys hidden in forest (teleport)
import twai_mapzones as MZ     # MZ1: map calibration with the deployment positions
import twai_noretreat as NR    # NR1: a unit in melee never leaves it unless relieved or much faster
import twai_alone as AL        # ALN1: no foot unit advances alone (late pass before NR1)
import twai_brace as BRC       # WS1b: a braced pike or hoplite keeps its spot and front foe
import twai_meleekeep as MK    # GT2 MK1: no leave from a melee that is not lost (MK.MK1_ON)
import twai_streetnet as SNN   # SN3b: street net note for Claude (knots, via, route auto)
import twai_route as RTW   # RT fix 09.12.: defenders walk the street net knot by knot (switch RTW.RT_DEF_ON)
import twai_cityfp as CFP   # CFP1: the walled city map from the game's buildings
import twai_mapwait as MPW   # MPW1: no orders in a started siege before the city map is decided
import twai_prebattle_check as PC   # PB1: stale twai_prebattle.txt, city map from the deployment
import twai_sallyfix as SF     # SO2: a city map PB1 only guessed is no settlement evidence for SO1
import twai_reviewtrig as RT   # C0r: extra review triggers (switch RT.C0R_ON)
import twai_disengage as DG   # DG1: withdraw from melee, repeats until really free (switch DG.DG1_ON)
import twai_pilanow as PN   # PJ2: throw at any enemy in range (switch PN.PJ2_ON)
import twai_gamespeed as SPD   # SPD1: battle speed (per-step distances, a long pause keeps the commander)
import twai_plancheck as PTC   # PT2: ask gap from the answer tick (switch twai_plantask.PT1_ON)
import twai_campaign as CMP    # PACK2 fix 08.12.: campaign name from twai_campaign.txt (twai_boot.lua)
import twai_phalsync as PHS    # PHS1: phalanx ability lines are kept in the start hold
import twai_quickask as QA     # RQ1: quick answer first, full plan right after (switch QA.QUICKASK_ON)
import twai_turnchaser as TC   # TP1: a unit caught from behind turns on the pursuer (switch TC.TP1_ON)
import twai_meleerepeat as MR  # RP1: attack orders in melee repeated, target that left the contact (switch MR.RP1_ON)
import twai_arbiter as ARB     # ARB0b: sent-order churn meter after the order gates (switch ARB.ARB0B_ON)
import twai_pursuit2 as PU2E   # PU2 fix 15.12.: chase_ok every tick, riders that run after routers on their own get an order again
import twai_ladder as LAD      # LAD1: the gate chain ALN1 to RP1 as one gate-major ladder (switch LAD.LAD1_ON)
import twai_recharge as RCH   # RCH1: the executor's held-charge lines (Attila: a rider waits for the charge recharge)
import twai_z15row as ZR       # ZR1: the executor's Z15b row to the ladder, B5/B7/B8 logged (switch ZR.ZR1_ON); ZR2
import twai_propose as PRO     # ARB5: proposal registry and shadow job resolver, log only (PRO.ARB5_MODE)
import twai_localplan as LP    # LV1: local start plan at level easy (switch LP.LP1_ON)
import twai_basecall as BC     # LV6: Python base plan at levels normal/hard, Claude improves it (switch BC.LV6_ON)
import twai_naval2 as NV       # SEA: TWAI leads the own ships in a sea battle (switch NV.SEA_ON)
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_advtell as AV      # ADV3: engine refusals told to Claude once (switch AV.ADV3_ON)
import twai_framer as FRM      # CLT1: engine frame changes told to Claude (switch FRM.FRAME_MODE)
import twai_planwarn as PW      # MX3: E501 only for notes on Claude's groups (switch PW.MX3_ON)
import twai_diag as DGN      # W0: strict mode helpers, error line counter and end-of-battle error summary
import twai_vilreplan as VRP     # VIL2h: a village map found late: the start plan again (VRP.VIL2H_ON)
import twai_localevent as LE   # LR1 fix 15.12.: level easy answers the Claude events in every battle kind (LE.LR1_EVENT_ON)

try:
    from twai_diag import Diag, NullDiag, find_claude, plain_os_error
except ImportError:  # workshop fallback
    Diag = None

    def plain_os_error(path, e):
        return "%s: %s" % (path, e)

    class NullDiag:
        def error(self, *a, **k):
            pass

        def warn(self, *a, **k):
            pass

    def find_claude():
        return None

HERE = os.path.dirname(os.path.abspath(__file__))
ANSWER_TIMEOUT = 60.0
# Game test 2 (2026-11-05 03:51): one conversation over the whole battle grew to 166 000 tokens per question,
# 91 questions cost about 10 % of the 5-hour window. So after SESSION_TURNS answers a fresh conversation
# (system prompt stays in the cache) with a short recap, and the fixed parts of the briefing only at the start of a conversation.
SESSION_TURNS = 25
HISTORY_KEEP = 6
MAX_FAILS = 2
TRACE_EVERY = 5            # Z13z7: one line per own unit every this many ticks to twai_trace_log.txt
MAP_WAIT_S = 45.0          # battle plan waits at most this long (seconds) for map evaluation and calibration
MAP_RECHECK_S = 5.0        # afterwards: check every this many seconds whether the map arrived after all
ACK_TICKS = 6
END_STALE = 300.0

INSTRUCTIONS = """You are the commander of one army in a real-time battle of Total War: Rome II with the mod Divide et Impera.
Your units have ids starting with A, the enemy's with E. Each message gives you the situation (in English): every unit
with its real stats (attack Att, defence Def, charge Chg, armour Arm, morale Mor, bonus against cavalry, missile range and
ammunition, attributes like hiding in woods, special abilities), the commanders' skills and traits, and sometimes a
terrain map. You do NOT steer units second by second. You give a BATTLE PLAN; a tactical engine executes it for the
whole battle and only asks you again when something important happens (reinforcements, the line breaking, the general
falling, enemies in the rear, a unit in trouble) and, when the situation changed noticeably (a big enemy movement, heavy
losses, a new phase, a unit starting to rout), at the earliest every 20 seconds, at the latest every 75 seconds;
once the armies are within 250 m at the earliest every 8 seconds and at the latest every 20 seconds.
If you keep answering 'plan stays' without a directive, you are asked less often. Keep the plan stable: change it only when
the situation really changed. Never switch back and forth.

You are asked at the start, after important events and now and then for an assessment of the situation.
Answer fast and short; most answers are keep_plan true with zero to three directives.
Each briefing shows for every own unit its task from the engine ("task: ..."), what it really does in the game
("doing: ..."), whom it fights in melee ("melee with ..."), its recent losses, and the phase. "IDLE for N s" means
the unit stands still without contact although the battle is on: give it a clear job (usually attack the nearest
enemy that already fights one of your units, into its flank). "Outnumbered" means one of your units fights two or more
enemies: send a free unit into the flank of one of them. The engine already re-sends orders to idle units and lets
free units help where an enemy is already bound; your directives decide when that is not enough.
The general: he stays behind the line, but the engine lets him strike briefly at easy prey nearby (skirmishers without
ammunition, weakened or bound enemies) when no enemy shock cavalry is close, and lets him rescue a unit that is losing.
You may order him to attack such targets too. Do not declare a "last stand" while you still have fighting units.
If only the general is left, the engine runs an end mode by his fighting spirit (fighting spirit from zeal and brawler):
low = withdraw towards the own side away from enemies and the map edges, high = strike weak and bound enemies from
behind, middle = keep distance and only take easy prey. Never send him into a map corner; give move directives only
when you see a better escape route.
- keep_plan: true when the current plan still fits. Then only intent and directives count. This is the normal answer.
  false only when the plan must really change (then send posture, anchor, face and roles again).
- directives: optional orders for single units that the engine would not do by itself, valid for "seconds"
  (10 to 180, default 60): attack a target (optionally attack_from flank or rear), move to x,z, hold,
  release_to_engine (give the unit back to the engine early), or in a siege attack assault with x,z (attack order
  on the wall piece or gate nearest to x,z; the unit uses its siege equipment), or ability (unit = the general,
  "ability" = rally, inspire, rally_and_inspire, war_cry, raise_banner, battle_rhythm or second_wind: the general uses
  that ability now; only the ones listed under "General abilities" in the briefing work, each has uses and a recharge
  time, and its reach is about 70 m from the general; the code already uses them as reflexes, so order one only for
  a judgement call such as inspire just before the hammer strikes or second wind after a long fight). Use them for judgement calls: commit the reserve
  now, send the hammer at the enemy general or at a wavering unit, pull a unit out of a lost fight, pin an enemy
  that is outflanking you. Do not micro-manage units that are doing the right thing.
  Give each unit ONE clear job and stick to it: do not reverse or replace a directive for the same unit within
  15 seconds unless it is losing badly (the engine queues such a change until 12 s after the first one).
  Cavalry directives last at least 30 s. Foot is not sent after free enemy cavalry that runs faster (see "foot can catch").
  The hammer strikes the rear by itself when the rear is free; do not order it into the side.
  If nothing important changed, answer keep_plan true with NO directives.
  Do NOT use directives to march the line: the engine advances and turns the line itself. To put the line
  somewhere else, send keep_plan false with a new anchor and face. Cavalry ordered to attack spears or pikes, or
  with attack_from, is routed by the engine around the enemy line and only strikes flank or rear; skirmishers
  and javelin cavalry keep their distance and shoot while they have ammunition. Javelin cavalry without ammunition
  (ammo 0) is treated as melee cavalry: an attack directive then means a real charge.
  Attack directives keep running while the target fights (up to 120 s); you do not need to repeat them.

The battle plan (JSON):
- intent: one or two sentences, the one thing this plan must achieve.
- posture: attack (form the line, advance in steps, then engage) or defend (hold the anchor and let him come; the
  engine turns to attack by itself if the enemy waits for minutes).
- anchor: [x, z] where the CENTRE of your first line stands (defend) or starts (attack). Use good ground: a hill
  facing the enemy, a flank resting on woods or a river.
- face: [x, z] a point the line looks towards (usually the enemy centre).
- roles: every own unit gets one role:
  line1 = first line of melee infantry (best units against his best; the engine pairs each with a fitting enemy
          without crossing paths and keeps pairs stable).
  line2 = second line 50 m behind; it relieves losing units of the first line.
  reserve = stays 130 m behind the centre; used only to fill gaps, stop breakthroughs or enemies in the flank/rear.
  hammer_left / hammer_right = cavalry or fast infantry; waits on that wing, and when the first line has contact it
          rides in a wide arc around the end of the enemy line and strikes his rear (the anvil holds, the hammer strikes).
  missile = skirmishers, archers, slingers: shoot from in front of the line, then from the flanks; fall back behind
          the line before contact.
  ambush = hidden units at ambush_point (woods, long grass); they strike when an enemy comes within ambush_trigger_m
          or after the lines have met.
  guard = protects the general and the rear (like reserve).
  general = the general's unit (unit 1). He stays behind the line; short rescues and strikes on easy prey only.
- hammer_side: left, right or both (concentrate the cavalry on the wing where it can win).
- min_reserve: how many reserve units must stay back until the decisive moment.
- key_terrain: optional list of named places with use hold, take, hide, avoid, anchor_flank.
Spear and pike units against cavalry, cavalry against missile units and into flanks and rear, your best infantry
against his best infantry. Concentrate force, keep a reserve, protect the general. Match the plan to the commander's
personality (traits like brawler, commander, scholar and skills): an aggressive brawler attacks, a careful scholar
uses terrain and ambushes, a commander keeps a tight line and reserves.
Answer every message in the required JSON format. Keep the intent short."""


from twai_unitq import rule_lines


OBJECTIVES_NOTE = """
OBJECTIVE MODE (this replaces the asking pace given above; it saves calls): the tactical engine plays well alone. You are
asked only at the start, when something fundamental changes (reinforcements, two units of the first line lost, a
general falling or withdrawing, the endgame, a new phase of the siege attack, a hopeless battle, the map) and for a review
about every 4 minutes. So think long-term: give few, clear objectives. Every directive is an objective that the engine
keeps and carries out until it is done (the target routs or dies, the place is reached and held) or until you replace it,
for up to 10 minutes ("seconds" can shorten it, at least 3 minutes). The engine's reflexes (safety, keep range, the
general's cover, siege rules) still act in between; do not repeat or micro-correct objectives that are running.
"""


def build_system_prompt(level, rules_path, strategy_path):
    parts = [INSTRUCTIONS + (OBJECTIVES_NOTE if getattr(T, "CLAUDE_OBJECTIVES", False) else ""), "", "Difficulty: %s." % level,
             "", "GAME RULES (always true):"]
    parts += rule_lines(rules_path)
    parts += ["", "TACTICAL ADVICE (the engine already does the unit-level parts; use it for the plan):"]
    parts += rule_lines(strategy_path)
    return SNN.adapt_prompt(NR.adapt_prompt(RW.adapt_prompt("\n".join(parts) + "\n")))   # RW1, NR1; SN3b: street net


def make_backend(model, system_prompt, log, diag):
    """ClaudeBackend from twai_general.py, but with the battle plan schema."""
    import twai_general as G

    import queue

    class PlanBackend(G.ClaudeBackend):
        def _read_into(self, stream, is_err, q):
            """Like _read, but into a fixed queue: after a restart the tail of the old
            process does not end up in the queue of the new one."""
            for line in stream:
                line = line.strip()
                if not line:
                    continue
                if is_err:
                    self.log("stderr: " + line[:300])
                    self.stderr_tail = (self.stderr_tail + [line[:300]])[-8:]
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    self.log("no JSON: " + line[:300])
                    continue
                q.put(ev)
            q.put({"type": "_eof"})

        def restart(self):
            self.stop()
            self.start()

        def start(self):
            q = queue.Queue()
            self.events = q
            self.outstanding = 0
            fd, self.prompt_file = tempfile.mkstemp(prefix="twai_prompt_", suffix=".txt")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(self.system_prompt)
            self.workdir = tempfile.mkdtemp(prefix="twai_claude_")
            cmd = [self.exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                   "--json-schema", json.dumps(getattr(self, "schema", None) or T.BATTLEPLAN_SCHEMA), "--model", self.model,
                   "--system-prompt-file", self.prompt_file, "--tools", "", "--strict-mcp-config",
                   "--no-session-persistence"]
            if getattr(self, "effort", None):
                cmd += ["--effort", self.effort]     # Package S: thinking depth by level
            self.log("starting claude (battle plan): %s, model %s%s" % (
                self.exe, self.model, (", effort %s" % self.effort) if getattr(self, "effort", None) else ""))
            try:
                self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                             cwd=self.workdir, text=True, encoding="utf-8", errors="replace", bufsize=1)
            except Exception as e:  # noqa
                self.proc = None
                self.diag.error("E102", "%s: %s" % (self.exe, e))
                return
            threading.Thread(target=self._read_into, args=(self.proc.stdout, False, q), daemon=True).start()
            threading.Thread(target=self._read_into, args=(self.proc.stderr, True, q), daemon=True).start()

    return PlanBackend(model, system_prompt, log, diag=diag)


class NoBackend:
    """Without Claude: the tactician leads with his default plan."""
    model = "tactician alone"
    usage = None
    tokens = None

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        return None, "without Claude"


def add_heights(st, txt):
    """19th field of bridge 4e: height in metres."""
    for line in txt.splitlines():
        if line.startswith("u="):
            p = line[2:].split(",")
            if len(p) >= 19 and p[0] in st["by_id"]:
                try:
                    st["by_id"][p[0]]["y"] = float(p[18])
                except ValueError:
                    pass


class Commander:
    def __init__(self, backend, db, game_dir, log, diag, terrain=None, plan_log=None, effects_path=None):
        self.backend = backend
        self.tac = T.Tactician(db, log=log)
        self.tac.dock_probe_path = os.path.join(game_dir, "twai_dockprobe_an.txt")   # Z13a: G13 probe marker
        self.tac.game_dir = game_dir   # Z13s: marker files twai_wall_game.txt (wall mode game), twai_flaming_off.txt
        self.ex = X.Executor()
        self.dir = game_dir
        self.log = log
        if FRM.FRAME_MODE != "off":   # CLT1: frame writer wrappers, once per process (pass through without a plan)
            FRM.attach(log)
        self.diag = diag
        self.tac.diag = diag   # UNK1 (13.12.): the tactician reports unit types without data (E208)
        self.terrain = terrain
        self.terrain_sent = False
        self.plan_log = plan_log
        self.effects_path = effects_path
        self.pending = None
        self.fails = 0
        self.no_claude = isinstance(backend, NoBackend)
        self.started = False
        self.plans = 0
        self.latency = None
        self.general_info = None
        self.gtail = GA.LogTail(os.path.join(game_dir, "twai_log.txt"))   # Z23: refused ability orders
        self.atail = ART.LogTail(os.path.join(game_dir, "twai_log.txt"))  # Z24: refused shot types
        self._dis_t, self._dis_n = {}, {}
        self.turns = 0            # answers in the running Claude conversation
        self.sessions = 0
        self.terrain_text = None
        self.map_gate = None      # None = not checked yet, "wait", "ready", "without"
        self.map_t0 = None
        self.map_recheck = 0.0
        self.map_logged = False
        self.history = []         # (tick, intent, directives) for the recap after a restart
        self.sum_tok = {"read": 0, "write": 0, "in": 0, "out": 0}
        self.setup_done = False   # Z26a: battle type and commanders read (also during the deployment)
        self.level = "normal"     # Package S: set by new_commander (--level)
        self.sp_t0 = None         # Package S: battle start (wall time) for the wait for the start plan
        self.sp_told = self.sp_done = False
        self.deployer = None      # Z26a: twai_deploy.Deployer while the bridge says phase=deploy

    def general_text(self):
        if self.general_info is None:
            p = os.path.join(self.dir, "twai_prebattle.txt")
            try:
                fresh = time.time() - os.path.getmtime(p) < 1800
            except OSError:
                fresh = False
            self.general_info = (T.load_general_info(self.dir, self.effects_path) if fresh else "") or ""
        return self.general_info or None

    def setup(self, st=None):
        """Battle type, commanders, fighting spirit, general abilities: once per battle (Z26a: already in the deployment)."""
        if self.setup_done:
            return
        self.setup_done = True
        if PC.PB1_ON:   # PB1: a file about another battle is moved aside before anything reads it
            PC.screen(self, st)
            PC.screen_targets(self)   # PB1 fix 28.11.: city targets of an earlier siege
        self.log("Commanders: " + (self.general_text() or "no campaign data").replace("\n", " | "))
        try:
            fresh = time.time() - os.path.getmtime(os.path.join(self.dir, "twai_prebattle.txt")) < 1800
            self.tac.battle = T.battle_kind(self.dir) if fresh else None
        except (OSError, Exception) as e:  # noqa
            self.tac.battle = None
            self.log("Battle type not determinable: %s" % e)
        self.log(self.tac.battle["text"] if self.tac.battle else "Battle type unknown (no fresh twai_prebattle.txt)")
        T.GU.setup(self.tac)   # GU1: give-up profile (kind, side, thresholds) into the log and onto the tactician
        try:
            if self.general_text():
                self.tac.set_personality(T.general_personality(self.dir, self.effects_path))
        except Exception as e:  # noqa
            self.log("Fighting spirit not determinable: %s" % e)
        try:
            self.tac.gabil.dir = self.dir
            self.tac.gabil.guard_check()
            pb, eff = GA.read_prebattle(self.dir, self.effects_path)
            self.tac.gabil.set_commander(pb, eff)    # Z23: abilities of the general from skills and traits
        except Exception as e:  # noqa
            self.log("General abilities not determinable: %s" % e)
        GF.setup(self.tac, st, self.log, self.dir)   # NG1: no general: no abilities, no fighting spirit (before setup_s)
        DPL.setup(self.tac, self.dir, self.log, st=st)   # DPL2: deployables of both sides (garrison only: none)
        if T.STARTPLAN_ON and hasattr(self.backend, "system_prompt"):
            self.setup_s()
        GF.adapt_backend(self.tac, self.backend)     # NG1: prompt text "unit 1 is the general" only with a general

    def setup_s(self):
        """Package S: prompt by battle type and side, answer schema with the general's real abilities, model and effort
        by level. Here because the battle type is known only now (new_commander runs before setup)."""
        be = self.backend
        be.system_prompt, files = SP.build_system_prompt(self.level, self.tac.battle, HERE)
        be.schema = SP.schema(self.tac)
        if not getattr(be, "model_forced", False):
            be.model = SP.MODEL.get(self.level, be.model)
        eff = SP.EFFORT.get(self.level)
        be.effort = eff if eff and SP.effort_supported(be.exe) else None
        self.log("Package S: system prompt rules_common.md + %s (%d characters), model %s, effort %s%s, abilities %s" % (
            " + ".join(files), len(be.system_prompt), be.model, be.effort or "-",
            "" if be.effort or not eff else " (this claude version has no --effort)",
            ", ".join(SP.ability_names(self.tac)) or "none"))

    def deploy(self, st):
        """Z26a: deployment phase (bridge phase=deploy): only teleport orders for the siege defence, no Claude
        (Package S: the start plan is asked here once the situation and the map are there)."""
        self.setup(st)
        MZ.see(self.terrain, st)   # MZ1: remember the deployment positions for the map calibration
        self.fort1(st)   # FORT1: before the start plan question
        if T.STARTPLAN_ON:
            self.deploy_ask(st)
        if self.deployer is None:
            self.deployer = DP.Deployer(self.tac, self.dir, self.log)
        if (self.tac.city is None and self.tac.siege_known_def() and self.terrain is not None
                and time.time() >= self.map_recheck):
            self.map_recheck = time.time() + 2.0
            self.try_terrain(st)
        CFP.step(self, st)   # CFP1: before PB1, the buildings decide
        if PC.PB1_ON:   # PB1: no city map: remembered city models against the deployment (city_fit)
            PC.city_fallback(self, st)
        self.so1(st)   # SO1: after the city lookup of the deployment
        lines = self.deployer.step(st)
        if FD2.FD2_ON:   # FD2: field battle: the forest detachment teleported hidden into forest
            lines = list(lines or []) + FD2.deploy(self.tac, st)
        return MPW.note(self.tac, lines)   # MPW1: units with an order

    def so1(self, st):
        """SO1: sally out on a field map = field battle, the campaign role stays, SO1R_ON (twai_battlefield): field prompt, review if asked."""
        if not BF.check(self.tac, st=st, game_dir=self.dir, log=self.log, t0=self.sp_t0):
            return
        if SF.SALLYFIX_ON:
            SF.reset_terrain(self, st)   # SO2: PB1's guessed city text out, the field terrain map in
        if T.STARTPLAN_ON and hasattr(self.backend, "system_prompt"):
            self.setup_s()
            if self.started:
                self.turns = max(self.turns, SESSION_TURNS)   # next question opens a new conversation with it
        if self.plans or self.pending is not None:
            self.tac.ask(BF.REASON)

    def fort1(self, st):
        """FORT1: a fort battle seen on the encampment map: fort prompt, review of a plan already asked."""
        FT.check(self.tac, st, self.log)
        if not FT.news(self.tac):
            return
        if T.STARTPLAN_ON and hasattr(self.backend, "system_prompt"):
            self.setup_s()
            if self.started:
                self.turns = max(self.turns, SESSION_TURNS)
        if self.plans or self.pending is not None:
            self.tac.ask(FT.REASON)

    def deploy_ask(self, st):
        """Package S: in a field battle the start plan is asked in the deployment once every enemy unit is visible and the
        map is read (or not coming); the answer is taken over in the deployment too."""
        if self.no_claude or not SP.is_field(self.tac) or FT.waiting(self.tac):   # FORT1: fort check first
            return
        self.collect(st)
        if self.pending is not None or self.tac.last_ask is not None or not SP.all_seen(st):
            return
        if not self.started:
            self.backend.start()
            self.started = True
        self.check_map(st)
        if self.map_gate == "wait":
            return
        self.request(st, ["Battle start (asked in the deployment)"])

    def hold_s(self, st):
        """Package S: True while the army holds its place for the start plan: no plan from Claude yet, the question
        is running or waits for the map, at most SP.WAIT_S seconds after the battle start."""
        if self.no_claude or self.plans or not SP.is_field(self.tac):
            return False
        if BC.LV6B_ON and BC.leads(self):   # LV6b: the base (or the default plan) leads at once, no hold for Claude
            return False
        if self.sp_t0 is None:
            self.sp_t0 = time.time()
        waiting = self.pending is not None or self.map_gate == "wait" or self.tac.last_ask is None
        if waiting and SPD.hold_in_time(self, st, SP.WAIT_S):   # SPD3: game seconds
            if not self.sp_told:
                self.sp_told = True
                self.log("Package S: the army holds its place for the start plan (at most %.0f s)" % SP.WAIT_S)
            return True
        if self.sp_told and not self.sp_done:
            self.sp_done = True
            SPD.hold_log(self, st)   # SPD3
            self.log("Package S: %s after %.0f s" % ("start plan in" if self.plans else "no start plan yet, default plan",
                                                    time.time() - self.sp_t0))
        return False

    def tick(self, st):
        if not self.started:
            self.setup(st)
            self.backend.start()
            self.started = True
        sea = NV.SEA_ON and NV.active(self, st)
        if sea and not NV.port(self, st):   # SEA: sea battle, the own ships get TWAI's naval orders only
            return NV.tick(self, st)        # (owner rules naval.2 to naval.7; land modules have no unit there)
        if sea:                             # SEA fix 12.12.: port battle (city or settlement with ships of both sides):
            NV.port_prepare(self, st)       # the ships fight (NV, below), the land units and landings go on (twai_seaport)
        MZ.see(self.terrain, st, True)   # MZ1: positions at the battle start, frozen once
        try:
            for unit, key, ok, text in self.gtail.poll():
                LND.row_seen(self.tac, unit, key, ok)   # LND1 fix 13.12.: the game's answer to a landing ship's Row Hard
                if key.startswith("com_") or GA.canon_key(key) != key:   # ATTFIX1: Attila wire keys att_gen_*
                    self.tac.gabil.report(unit, key, ok, text)
                elif not ok:
                    self.tac.ability_refused(unit, key, text)   # Z13z5: formations the game refuses for a unit
        except Exception as e:  # noqa
            self.log("General ability log check failed: %s" % e)
        try:
            for unit, shot, text in self.atail.poll():
                if unit not in self.tac.ammo.bad and not (unit == "*" and self.tac.ammo.off):
                    self.log("Ammo: %s refused %s, no more ammunition switches for %s (%s)" % (
                        unit, shot or "-", "any unit" if unit == "*" else "it", text))
                self.tac.ammo.report(unit, shot, text)
        except Exception as e:  # noqa
            self.log("Ammo log check failed: %s" % e)
        self.collect(st)
        self.check_map(st)
        CFP.step(self, st)   # CFP1: the result of the search thread
        if PC.PB1_ON:   # PB1: same fallback in the battle (result of the loader thread)
            PC.city_fallback(self, st)
        self.so1(st)
        self.fort1(st)   # FORT1: fort battle check until decided
        if MPW.hold(self, st):   # MPW1: siege or village, map still open: no plan, no order, no question yet
            return NV.port_lines(self, st, []) if sea else []   # a port battle: the ships fight on
        if RT.C0R_ON:   # C0r: flank, enemy break swing, heavy losses ask early (levels normal/hard)
            RT.observe(self, st)
        if VRP.VIL2H_ON:   # VIL2h: a village map found after the start plan: Claude or LP1 makes it again
            VRP.step(self, st)
        if not self.no_claude and self.pending is None and self.map_gate != "wait":
            want, why = self.tac.want_claude(st["tick"], st)
            if want and RT.C0R_ON:   # C0r: a trigger review already replaced this timed review
                want = RT.keep(self, st, why)
            if want:
                self.request(st, why)
        if LP.LP1_ON:   # LV1: level easy, plain field battle: a local start plan in Claude's answer format, once
            LP.step(self, st)
        if BC.LV6B_ON:   # LV6b: levels normal/hard: the base start plan once, without waiting for the ask
            BC.early(self, st)
        tw = [time.perf_counter()]   # ARB0c: step timer stamps per stage (measure only, ARB.clock below)
        plan, abil = self.tac.step(st, self.ex.status)
        tw.append(time.perf_counter())   # ARB0c: tac.step
        if FRM.FRAME_MODE != "off":   # CLT1: frame changes since Claude's plan (log, line for the next ask)
            FRM.detect(self, st)
        if T.STARTPLAN_ON and self.hold_s(st):
            plan, abil = SP.hold_plan(self.tac, st), PHS.hold_abil(self.tac, abil)   # PHS1: phalanx lines go out
            self.tac.last_groups_sig = None   # the tactician's plan goes out as soon as the wait ends
        if plan:
            warn = self.ex.set_plan(plan, st)
            if warn and PW.MX3_ON:   # MX3: notes on engine groups go to the general log, not to E501
                warn = PW.e501(self, warn, plan, st["tick"])
            if warn:
                self.diag.warn("E501", " | ".join(warn)[:300])
        if PN.PJ2_ON:   # PJ2: DG1 withdraws, PK1 runs back, withdrawn units never throw; range fallback; log
            PN.mark(self, st)
        tw.append(time.perf_counter())   # ARB0c: plan (hold, set_plan, PJ2)
        orders = self.ex.step(st)
        tw.append(time.perf_counter())   # ARB0c: ex.step
        for _rl in RCH.drain(self.ex):   # RCH1: a rider held at its out point by the executor's cycle
            self.log(_rl)
        PRO.exec_mark(self.tac, self.ex, st, orders)   # ARB5: executor rows B5/B7/B8/Z15b and orders (before ZR1)
        if ZR.ZR1_ON or ZR.ZR2_ON:   # ZR1: Z15b to the ladder (tac._rx), B5/B7/B8 logged; ZR2: its "ZR2:" lines (field)
            ZR.flush(self.tac, self.ex, st)
        ARB.mark(self.tac, "exec", orders)   # ARB0b: snapshot of the executor's orders (measure only)
        if LAD.on(st):   # LAD1: the chain below as one gate-major ladder, same orders (twai_ladder, field only)
            orders = LAD.run(self.tac, self.ex, st, orders)   # rows ALN1, WS1b, NR1, MK1, TP1, RP1, ARB0b marks
        else:   # LAD1 off or no field battle (sieges): today's gate chain
            if AL.ALN1_ON:   # ALN1: no lone advance at a bad local value, DD1 block leash, a lone block member back
                orders = AL.apply(self.tac, self.ex, st, orders)
                ARB.mark(self.tac, "ALN1", orders)   # ARB0b
            if BRC.WS1B_ON:   # WS1b: a block member braced against a closing front foe keeps its order
                orders = BRC.freeze(self.tac, self.ex, st, orders)
                ARB.mark(self.tac, "WS1b", orders)   # ARB0b
            if T.NORETREAT_ON:   # NR1: no order takes a unit out of a melee unless relieved or much faster
                orders = NR.gate(self.tac, self.ex, st, orders)
                ARB.mark(self.tac, "NR1", orders)   # ARB0b
            if MK.MK1_ON:   # GT2 MK1: a foot unit in a won or even melee stays in it (no leave without a reason)
                orders = MK.gate(self.tac, self.ex, st, orders)
                ARB.mark(self.tac, "MK1", orders)   # ARB0b
            if TC.TP1_ON:   # TP1: a slower unit caught from behind within 20 m attacks the pursuer
                orders = TC.apply(self.tac, self.ex, st, orders)
                ARB.mark(self.tac, "TP1", orders)   # ARB0b
            if MR.RP1_ON:   # RP1: an attack in melee goes out again every 5 s; a target that left: the enemy in contact
                orders = MR.apply(self.tac, self.ex, st, orders)
                ARB.mark(self.tac, "RP1", orders)   # ARB0b
        PRO.post(self.tac, self.ex, st, orders)   # ARB5: shadow diff after the gates (net fired), samples, log only
        ARB.sent(self.tac, st, orders)   # ARB0b: final order per unit, "ARB0b:" churn lines (changes nothing)
        tw.append(time.perf_counter())   # ARB0c: gate chain
        # PU2 fix 15.12.: chase_ok once per tick; a rider the game engine sends after routers gets its order again
        orders = PU2E.engine_step(self.tac, self.ex, st, orders)   # its switches are inside, never raises
        # idle units: resend the order (game test 3: attack orders that expired in the game)
        for uid in list(self.tac.kick):
            if uid in orders:
                self.ex.last.pop(uid, None)
        self.tac.kick.clear()
        if RTW.RT_DEF_ON:   # RT fix 09.12.: in village and city defence a long move across houses walks the street net
            orders = RTW.lead(self.tac, self.ex, st, orders)
        n = self.ex.resend_all(self.tac, st, orders)   # E503R drift fix 09.12.: after a ship hand-over every land order again
        if n:
            self.log("E503R: resend %d land orders after a ship hand-over (the game AI planner may have taken units)" % n)
        self.ex.drift_msgs = []
        orders = LND.hold_all(self.tac, self.ex, st, orders)   # LND1 fix 09.12.: order-less land units get a hold before way C
        lines = self.ex.order_lines(st, orders)
        if self.ex.drift_msgs:
            self.log("E503R: resend %d drifting units (%s)" % (len(self.ex.drift_msgs), "; ".join(self.ex.drift_msgs[:4])))
            LND.drift_seen(self.tac, st, self.ex.drift_msgs)   # LND1 fix 08.12. (5): pull guard for a ship with the planner
        abil = self.tac.gabil.to_wire(abil)   # ATTFIX1: Attila: general abilities go out with the game's key (att_gen_*)
        out = lines + self.disengage(st, lines) + abil
        wire = (len(lines), len(out) - len(lines) - len(abil), len(abil))   # ARB0c: wire meter L2 to L4
        ho = getattr(self.tac, "hands_off", None)
        fresh = []
        if ho is not None:
            # Z13z8 (owner G13w7: withdraw is absolute flight): once the withdraw line of a unit went out, it gets no
            # line any more (an attack, a disengage march or an ability would take it back from the flight)
            for l in out:
                f = l[2:].split(",")
                if len(f) >= 2 and f[1].strip() in ("withdraw", "rout") and f[0] not in ho:
                    ho.add(f[0])
                    fresh.append(l)
                    self.log("Withdraw: %s is sent off, no further order for it (absolute flight)" % f[0])
        if ho:
            # Z13z7: units the game AI keeps (the ram crew): no line at all, else take_control would take them from it
            # Z13z10 (WD_WATCH): a withdrawn unit that did not move gets its escape leg and the next withdraw from the
            # executor (the tactician's wd_pass); every other line for it (disengage, ability) stays dropped
            wp = getattr(self.tac, "wd_pass", None) or set()
            passed = set(l for l in out if l[2:].split(",", 1)[0] in wp and len(l[2:].split(",")) > 1
                         and l[2:].split(",")[1].strip() in (("withdraw", "rout") if getattr(T, "WD_FORCE_ON", False)
                                                             else ("move", "withdraw", "rout")))   # WF1: no move cancels it
            lp = getattr(self.tac, "line_pass", None) or set()     # Z13z11b: the ship's hand-over line (defend / release)
            out = [l for l in out if l[2:].split(",", 1)[0] not in ho or l in fresh or l in passed or l in lp]
        if getattr(self.tac, "wd_pass", None) is not None:
            self.tac.wd_pass = set()
        if sea:   # SEA fix 12.12.: no tactician line for a ship NV leads, plus NV's lines for it (twai_seaport)
            out = NV.port_lines(self, st, out)
        out = LND.rb_wd_lines(self.tac, st, out)   # LND1 fix 13.12. rule B case 5: the army gave up, own ships withdraw
        out = SLP.apply(self, st, out)   # LND1 fix 13.12. (owner test only, twai_slotprobe_on.txt): beach slot probe
        MPW.note(self.tac, out)   # MPW1: units with an order
        self.trace(st)
        ARB.clock(self.tac, st, tw + [time.perf_counter()], wire, out)   # ARB0c: stage ms, wire, slow tick line
        return out

    def trace(self, st):
        """Z13z7 (G13w6 at level easy: no plans log, so nobody could follow a unit): every TRACE_EVERY ticks one line per own
        unit to twai_trace_log.txt: tick, id, role, position, height, width, men, ammunition, task (tactician) and doing
        (executor). Off with twai_trace_off.txt in the game folder."""
        if st["tick"] - getattr(self, "_trace_t", -999) < TRACE_EVERY:
            return
        self._trace_t = st["tick"]
        if getattr(self, "_trace_off", None) is None:
            self._trace_off = os.path.exists(os.path.join(self.dir, "twai_trace_off.txt"))
        if self._trace_off:
            return
        try:
            rows = []
            for u in st["units"]:
                if u["side"] != "A":
                    continue
                r = (self.tac.siege_roles.get(u["id"]) or (None,))[0] if getattr(self.tac, "siege_roles", None) else None
                rows.append("%s t=%s %s %s (%.0f,%.0f) h=%s w=%s men=%s ammo=%s%s | task: %s | doing: %s" % (
                    time.strftime("%H:%M:%S"), st["tick"], u["id"], r or self.tac.roles.get(u["id"], "-"), u["x"], u["z"],
                    "%.1f" % u["alt"] if u.get("alt") is not None else "-", "%.0f" % u["width"] if u.get("width") else "-",
                    u["men"], u.get("ammo") if u.get("ammo") is not None else "-", " ROUTING" if u.get("routing") else "",
                    (self.tac.notes.get(u["id"]) or "-")[:90], (self.ex.status.get(u["id"]) or "-")[:60]))
            if rows:
                with open(os.path.join(self.dir, "twai_trace_log.txt"), "a", encoding="utf-8") as f:
                    f.write("\n".join(rows) + "\n")
        except Exception as e:  # noqa
            if not getattr(self, "_trace_err", False):
                self._trace_err = True
                self.log("Trace log failed: %s" % e)

    def check_map(self, st):
        """Battle plan only after map evaluation and calibration (owner 2026-11-05). While the map is still
        being made (twai_terrain_status.json), the first plan waits, at most MAP_WAIT_S. In the meantime the
        tactician sets up with the default plan. If the map comes later, Claude is asked about it again."""
        if self.terrain is None or self.no_claude or self.terrain_sent:
            if self.map_gate in (None, "wait"):
                self.map_gate = "ready"
            # siege without Claude: load the city map anyway so that the tactician defends the city
            if (self.terrain is not None and self.no_claude and self.tac.city is None
                    and (self.tac.siege_known_def() or self.tac.siege_known_att())
                    and time.time() >= self.map_recheck):
                self.map_recheck = time.time() + 5.0
                self.try_terrain(st)
            return
        now = time.time()
        if self.map_gate in (None, "wait"):
            if self.map_t0 is None:
                self.map_t0 = now
            txt = self.try_terrain(st)
            if txt:
                self.map_gate = "ready"
                self.log("Terrain map read and calibrated after %.0f s of waiting, now battle plan" % (now - self.map_t0))
                return
            pending = False
            try:
                import twai_terrain
                pending = twai_terrain.map_pending(self.dir, now)
            except Exception:  # noqa
                pending = False
            if pending and now - self.map_t0 < MAP_WAIT_S:
                if not self.map_logged:
                    self.log("Battle plan waits for the terrain map (evaluation running, at most %.0f s)" % MAP_WAIT_S)
                    self.map_logged = True
                self.map_gate = "wait"
                return
            self.map_gate = "without"
            self.log("Battle plan without terrain map (%s)" % ("waiting time over" if pending else "no evaluation running"))
            return
        if self.map_gate == "without" and now >= self.map_recheck:
            self.map_recheck = now + MAP_RECHECK_S
            txt = self.try_terrain(st)
            if txt:
                self.map_gate = "ready"
                self.tac.ask("Terrain map now available: check the plan against the terrain (keep_plan false if a better anchor is possible)")

    def try_terrain(self, st):
        """Load and calibrate the map quietly. Remembers the text for the next request."""
        if self.terrain_text:
            return self.terrain_text
        try:
            txt = self.terrain(st, True)
        except Exception as e:  # noqa
            self.log("Terrain map failed: %s" % e)
            return None
        if txt:
            self.pending_terrain = "The terrain map below applies to the whole battle.\n" + txt
            self.terrain_text = self.pending_terrain
            try:
                import twai_terrain
                self.tac.map_bounds = twai_terrain.LAST_BOUNDS.get(self.dir)
                self.tac.place_fn = getattr(twai_terrain, "LAST_PLACE", {}).get(self.dir)
                self.tac.city = getattr(twai_terrain, "LAST_CITY", {}).get(self.dir)
                self.tac.on_city_change = self.city_changed
            except Exception:  # noqa
                pass
        return txt

    def city_changed(self, m):
        """The tactician chose another size of the same city (settlement grew): remember the region anew and
        switch the place names for the briefing."""
        import twai_terrain
        twai_terrain.LAST_CITY[self.dir] = m
        twai_terrain.LAST_PLACE[self.dir] = m.place_of
        twai_terrain.LAST_BOUNDS[self.dir] = m.bounds
        twai_terrain.remember_region(self.dir, {"tile": m.tile, "size": m.size, "score": None},
                                     os.path.join(self.dir, "twai_terrain_log.txt"))
        self.log("City map changed: %s %s" % (m.tile, m.size))

    def disengage(self, st, lines):
        """Rome 2 stops a unit as soon as a part of it is attacked in melee (test 2026-11-05).
        March orders of units in melee that do not get away are therefore repeated every 2 s,
        until the unit really breaks free."""
        if DG.DG1_ON:   # DG1: per withdraw record, repeat until free (None = error, old rule below)
            res = DG.repeat(self, st, lines, X.fmt)
            if res is not None:
                return res
        out = []
        sent = {l.split(",")[0][2:] for l in lines}
        foes = [u for u in VI.units(self.tac, st) if u["side"] == "E" and u["men"] > 0 and not u["routing"]]
        now = st["tick"]
        prev = getattr(self, "_dis_prev", {})
        cur = {}
        for u in st["units"]:
            if u["side"] != "A" or u["routing"] or u["men"] <= 0 or u["id"] in sent:
                continue
            o = self.ex.last.get(u["id"])
            if not o or o[0] != "move":
                continue
            try:
                if self.tac.siege_wall_close(u):
                    continue   # Z13z3 (G13w2): on or at the wall the unit fights where it is (the repeats pulled it off)
            except Exception:  # noqa
                pass
            p = (u["x"], u["z"])
            cur[u["id"]] = p
            far = ((o[1] - p[0]) ** 2 + (o[2] - p[1]) ** 2) ** 0.5
            pinned = any(((e["x"] - p[0]) ** 2 + (e["z"] - p[1]) ** 2) ** 0.5 < 25 for e in foes)
            q = prev.get(u["id"])
            stuck = q is not None and ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5 < 2.5 * SPD.dt(self.tac, now)
            if far > 20 and pinned and stuck and now - self._dis_t.get(u["id"], -99) >= 2:
                out.append(X.fmt(u["id"], o))
                self._dis_t[u["id"]] = now
                n = self._dis_n.get(u["id"], 0) + 1
                self._dis_n[u["id"]] = n
                if n in (1, 5, 15):
                    self.log("Disengage: %s is stuck in melee, march order repeated (time %d)" % (u["id"], n))
            elif not pinned:
                self._dis_n.pop(u["id"], None)
        self._dis_prev = cur
        return out

    def request(self, st, why):
        terrain = None
        if self.terrain and not self.terrain_sent:
            if self.terrain_text:
                terrain = self.terrain_text
            else:
                try:
                    # with a warning (E306) only the first time, quiet afterwards
                    terrain = self.terrain(st, getattr(self, "_terrain_warned", False))
                except Exception as e:  # noqa
                    self.log("Terrain map failed: %s" % e)
                self._terrain_warned = True
                if terrain:
                    terrain = "The terrain map below applies to the whole battle.\n" + terrain
                    self.terrain_text = terrain
                    try:
                        import twai_terrain
                        self.tac.map_bounds = twai_terrain.LAST_BOUNDS.get(self.dir)
                        self.tac.place_fn = getattr(twai_terrain, "LAST_PLACE", {}).get(self.dir)
                        self.tac.city = getattr(twai_terrain, "LAST_CITY", {}).get(self.dir)
                        self.tac.on_city_change = self.city_changed
                    except Exception:  # noqa
                        pass
            if terrain:
                self.terrain_sent = True
        # LV6: the base start plan or review is applied at once and goes into the briefing (plain field battles)
        base = BC.before(self, st, why) if BC.LV6_ON else ""
        restart = self.turns >= SESSION_TURNS and hasattr(self.backend, "restart")
        fresh = self.turns == 0 or restart
        if fresh:
            text = self.tac.briefing(st, why, self.general_text(), terrain or self.terrain_text, full=True)
            if restart and self.history:
                text = ("New conversation, the battle goes on. Your last assessments:\n"
                        + "\n".join("- %d s: %s%s" % (t, i, (" | " + d) if d else "") for t, i, d in self.history)
                        + "\n\n" + text)
        else:
            text = self.tac.briefing(st, why, None, terrain, full=False)
        if base:   # LV6
            text += base
        self.turns = 1 if fresh else self.turns + 1
        self.tac.asked(st["tick"], st)
        box = {"t0": time.time(), "text": text, "tick": st["tick"], "why": why}

        def work():
            if restart:
                self.sessions += 1
                self.log("new Claude conversation (no. %d) after %d answers so that the history does not grow" % (
                    self.sessions + 1, SESSION_TURNS))
                self.backend.restart()
            box["plan"], box["err"] = self.backend.ask(text, timeout=ANSWER_TIMEOUT)
            box["tok"] = getattr(self.backend, "tokens", None)
            box["t1"] = time.time()
        th = threading.Thread(target=work, daemon=True)
        th.start()
        self.pending = (th, box)
        self.log("Battle plan requested (tick %d): %s" % (st["tick"], "; ".join(why)))
        if QA.QUICKASK_ON:   # RQ1: quick answer in parallel (important occasions, levels normal/hard)
            QA.on_request(self, st, why)

    def collect(self, st):
        if QA.QUICKASK_ON:   # RQ1: apply a quick answer while the full ask runs
            QA.poll(self, st)
        if not self.pending:
            return
        th, box = self.pending
        if th.is_alive():
            return
        self.pending = None
        if QA.QUICKASK_ON:   # RQ1: the full ask ended: the quick directive ends before set_plan
            QA.supersede(self, box)
        self.latency = box.get("t1", time.time()) - box["t0"]
        plan = box.get("plan")
        if not isinstance(plan, dict):
            self.fails += 1
            self.log("Claude failure %d: %s (tactician carries on)" % (self.fails, box.get("err")))
            if BC.LV6_ON:   # LV6: a base plan or review stays applied
                BC.failed(self)
            if T.STARTPLAN_ON and not self.plans and str((box.get("why") or [""])[0]).startswith("Battle start"):
                self.tac.last_ask = None   # Package S: the start plan is asked again
            if self.fails >= MAX_FAILS:
                self.no_claude = True
                self.log("Claude failed twice: tactician leads alone with the default plan")
                self.diag.error("E107", "tick %d, tactician leads alone" % st["tick"])
            return
        self.fails = 0
        self.plans += 1
        tok = box.get("tok") or {}
        for k, src in (("read", "cache_read_input_tokens"), ("write", "cache_creation_input_tokens"),
                       ("in", "input_tokens"), ("out", "output_tokens")):
            self.sum_tok[k] += int(tok.get(src) or 0)
        dirs = "; ".join("%s %s %s" % (d.get("unit"), d.get("action"), d.get("target") or "")
                         for d in plan.get("directives") or [])
        self.history = (self.history + [(box["tick"], plan.get("intent", ""), dirs)])[-HISTORY_KEEP:]
        warn = self.tac.set_plan(plan, st)
        AV.after_plan(self.tac, plan, warn)   # ADV3 (switch AV.ADV3_ON): directive refusals for the next briefing
        if FRM.FRAME_MODE != "off":   # CLT1: Claude's frame is the baseline (levels normal and hard)
            FRM.baseline(self, st)
        PTC.answered(self.tac, st)   # PT2 (switch twai_plantask.PT1_ON): the next ask counts from this answer
        LE.claude_plan(self, st, plan)   # LR1 fix 15.12.: Claude's plan overrides: a village mass plan is made again
        self.log("Battle plan %d (%.1f s): %s" % (self.plans, self.latency, plan.get("intent", "")))
        for w in warn:
            self.log("   Note: " + w)
        if self.plan_log:
            rec = {"plan": self.plans, "time": time.strftime("%H:%M:%S"), "asked_tick": box["tick"], "tick": st["tick"],
                   "latency": round(self.latency, 1), "why": box["why"], "briefing": box["text"], "answer": plan,
                   "warnings": warn, "tokens": {k: tok.get(k) for k in ("cache_read_input_tokens",
                                                                       "cache_creation_input_tokens", "output_tokens")}}
            if BC.LV6_ON:   # LV6: Claude's records against the base records (source base)
                rec["source"] = "claude"
            try:
                with open(self.plan_log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            except OSError:
                pass

    def feed(self, st):
        return {"phase": "battle", "source": "Tactician + %s" % getattr(self.backend, "model", "?"),
                "battle_time": st["tick"], "latency": None if self.latency is None else round(self.latency, 1),
                "thinking": self.pending is not None,
                "intent": "%s | Phase %s" % ((self.tac.plan or {}).get("intent", "default plan"), self.tac.phase),
                "groups": self.ex.feed_groups(), "usage": getattr(self.backend, "usage", None),
                "tokens": getattr(self.backend, "tokens", None),
                "giveup": dict(GU.profile(self.tac), on=GU.GIVEUP_ON)}   # GU1b: battle kind/side for the overlay

    def close(self):
        if self.plans:
            t = self.sum_tok
            # API equivalent roughly at Sonnet prices ($3 input, $0.30 cache read, $6 cache write 1 h,
            # $15 output per million). With the subscription it counts against the 5-hour window, not against money.
            usd = (t["in"] * 3 + t["read"] * 0.3 + t["write"] * 6 + t["out"] * 15) / 1e6
            u = getattr(self.backend, "usage", None) or {}
            self.log("Battle usage: %d answers, %d conversations, cache read %d, written %d, "
                     "output %d tokens, API equivalent about $%.2f, 5-h window now %s %%" % (
                         self.plans, self.sessions + 1, t["read"], t["write"], t["out"], usd, u.get("session_pct", "?")))
        ARB.sent_summary(self.tac)   # ARB0b: end-of-battle line, units with the most sent-order changes
        ARB.clock_summary(self.tac)   # ARB0c: p95/max ms per stage and wire counts of the field ticks
        PRO.summary(self.tac)   # ARB5: shadow summary and go-live line (field battles, log only)
        __import__("twai_judge").end_summary(self.tac)   # W2.1: KU1 shadow totals per caller (log only)
        T.AC.summary(self.tac)   # MULTI1a: end-of-battle army census line (arrival events per army key)
        DGN.error_summary(self.log, self.diag)   # W0: one line with the module error lines of this battle (E209)
        self.backend.stop()


RECORD_MARKER = "twai_record.txt"        # Z13t: record mode marker (game folder)
RECORD_LOG = "twai_record_log.txt"       # Z13t: every state tick of a recorded battle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".")
    ap.add_argument("--level", default="normal", choices=["easy", "normal", "hard"])
    ap.add_argument("--model", default=None, help="default sonnet; with STARTPLAN_ON the model by level (twai_startplan.MODEL)")
    ap.add_argument("--backend", default="claude", choices=["claude", "rules"])
    ap.add_argument("--rules", default=os.path.join(HERE, "rules.md"))
    ap.add_argument("--strategy", default=os.path.join(HERE, "strategy.md"))
    ap.add_argument("--units", default=None, help="twai_units.json (default: data folder, then game folder, then script folder)")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    state_path = os.path.join(args.dir, "twai_state.txt")
    __import__("twai_dplroute").DIR = args.dir   # DPL3c: the deployables file lies next to twai_state.txt
    orders_path = os.path.join(args.dir, "twai_orders.txt")
    feed_path = os.path.join(args.dir, "twai_feed.json")
    log_path = os.path.join(args.dir, "twai_general_log.txt")

    def log(s):
        DGN.count_line(s)   # W0: counts '<ID> error' lines for the end-of-battle summary
        line = time.strftime("%H:%M:%S ") + s
        print(line)
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    diag = Diag(args.dir, "general", echo=log) if Diag else NullDiag()
    us = {"key": None, "db": None, "effects": None}

    def load_units():
        """Z18d: unit data of the mod set the game runs with (used_mods.txt, manifest twai_unitsets.json in the data
        folder). Called at the start and before every battle; reloads only when the set or its files changed.
        --units forces one file (old behaviour, no mod set)."""
        if args.units:
            ch, key = None, ("arg", args.units)
        else:
            if UL.Z30_ON:   # Z30: Z18d choice + AB1 build, short wait, file check, last good fallback, start line
                ch = UL.prepare(args.dir, HERE, log, diag)
            else:
                ch = US.choose(args.dir, HERE)
                if AB.AUTOBUILD_ON:   # AB1: dump and build in the background when a battle mod is new or updated
                    AB.check(args.dir, HERE, ch, log, diag)
            key = (ch["set"], tuple(sorted(ch["files"].items())),
                   tuple(os.path.getmtime(p) for _k, p in sorted(ch["files"].items()) if os.path.exists(p)))
        if key == us["key"]:
            return us["db"]
        if ch is None:
            db = T.UnitDB(args.units)
            eff = next((p for p in (P.data_path(args.dir, "twai_general_effects.json"),
                                    os.path.join(args.dir, "twai_general_effects.json"),
                                    os.path.join(HERE, "twai_general_effects.json")) if os.path.exists(p)), None)
            SG.set_ammo_file(None)
            log("Unit data: file %s given with --units (%d types, no mod set)" % (args.units, len(db.data)))
        else:
            f = ch["files"]
            db = T.UnitDB(f.get("units"), maps=ch["maps"], set_name=ch["set"], set_note=ch["note"],
                          abil_path=f.get("abilities"))
            eff = f.get("general_effects")
            ammo = SG.set_ammo_file(f.get("ammo"))
            log("%s - %d types from %s, ammunition %s, ships %s" % (
                US.summary(ch), len(db.data), f.get("units"), ammo or "twai_ammo.json", f.get("ships") or "-"))
            for w in ch["warn"]:
                diag.warn("E602", w)
        us.update(key=key, db=db, effects=eff)
        return db

    db = load_units()
    effects_path = us["effects"]
    log("twai_general2: level %s, unit data %s (%d types), commander data %s" % (
        args.level, getattr(db, "set_name", None) or args.units or "old file", len(db.data), effects_path))
    use_claude = args.backend == "claude" and args.level != "easy"
    if use_claude and not find_claude():
        diag.error("E101", "claude not found, tactician leads alone")
        use_claude = False

    def new_commander():
        if use_claude:
            be = make_backend(args.model or "sonnet", build_system_prompt(args.level, args.rules, args.strategy), log, diag)
            be.model_forced = args.model is not None
        else:
            be = NoBackend()
        terrain = None
        try:
            import twai_terrain
            terrain = lambda st, quiet=False: twai_terrain.terrain_text(args.dir, st, log, diag, quiet)  # noqa
            terrain = MZ.wrap(terrain)   # MZ1: calibrate with the deployment state
        except Exception:  # noqa
            pass
        db_now = load_units()   # Z18d: the mod set may have changed since the last battle (game restarted)
        c = Commander(be, db_now, args.dir, log, diag, terrain, os.path.join(args.dir, "twai_plans_log.txt"),
                      us["effects"])
        c.level = args.level
        return c

    watch, cmd = X.BattleWatch(), None
    recording = False
    seq = int(time.time())
    hbm = WDG.Memo()   # WDG1: last real orders file, so a step without orders can still write the heartbeat
    sent_seq, sent_tick = None, None
    stale_since = None
    start_told = False
    X.write_feed(feed_path, {"phase": "waiting", "status": "Tactician ready, waiting for battle"})
    try:
        while True:
            time.sleep(1.0)
            CFP.preload(args.dir, log)   # MPW1: a siege ahead (twai_prebattle.txt): load the city maps before the battle
            if UL.Z30_ON and not args.units:   # Z30b: used_mods.txt changed: unit data check at once (never waits)
                UL.watch_mods(args.dir, HERE, log, diag)
            try:
                try:
                    age = time.time() - os.path.getmtime(state_path)
                except OSError:
                    continue
                if age > X.STALE_SECONDS:
                    if cmd is not None and watch.started:
                        if stale_since is None:
                            stale_since = time.time()
                            if SPD.paused():   # SPD2: the bridge writes end=1 at the end, so a stale state is a pause
                                log("SPD2: paused (no end line), the commander waits")
                            else:
                                diag.warn("E202", "State %.0f s old in the middle of the battle" % age)
                        elif age > END_STALE and (SPD.SPD1_ON or SPD.paused()):   # SPD1/SPD2: a pause keeps the commander
                            if stale_since > 0:
                                stale_since = -1.0            # told once (stays not None until a new state comes)
                                log("SPD1: no new state for %.0f s: paused or over, the commander waits" % age)
                                X.write_feed(feed_path, {"phase": "waiting", "status": "Tactician ready"})
                        elif age > END_STALE:
                            log("no new state for %.0f s: battle over" % age)
                            cmd.close()
                            cmd, sent_seq, stale_since = None, None, None
                            watch = X.BattleWatch()
                            X.write_feed(feed_path, {"phase": "waiting", "status": "Tactician ready"})
                    continue
                if stale_since == -1.0:   # SPD1: the same battle goes on with its commander, a new one closes it below
                    log("SPD1: new state after the long pause")
                elif stale_since is not None and SPD.paused():   # SPD2: the pause is over
                    log("SPD2: new state, the pause is over")
                stale_since = None
                try:
                    with open(state_path, "r", encoding="utf-8", errors="replace") as f:
                        txt = f.read()
                except OSError:
                    continue
                st = X.parse_state(txt)
                if not st:
                    continue
                over = SPD.battle_end(st)   # SPD2: the bridge wrote end=1 (same tick as before: checked before old_tick)
                if over:
                    if cmd is not None:
                        log("SPD2: battle over (end=%s at tick %s), the commander closes" % (over, st["tick"]))
                        cmd.close()
                        cmd, sent_seq, stale_since = None, None, None
                        watch = X.BattleWatch()
                        X.write_feed(feed_path, {"phase": "waiting", "status": "Tactician ready"})
                    continue
                add_heights(st, txt)
                r = watch.update(st)
                if r == "old_tick":
                    continue
                # Z13t: record mode. twai_record.txt in the game folder: TWAI gives no orders and asks no Claude,
                # every new state tick is appended to twai_record_log.txt (the player defends, Claude reads it later).
                if os.path.exists(os.path.join(args.dir, RECORD_MARKER)):
                    if not recording:
                        recording = True
                        log("Record mode ON (%s): no orders, no Claude, state ticks go to %s" % (RECORD_MARKER, RECORD_LOG))
                    try:
                        with open(os.path.join(args.dir, RECORD_LOG), "a", encoding="utf-8") as f:
                            f.write("# %s\n%s" % (time.strftime("%H:%M:%S"), txt if txt.endswith("\n") else txt + "\n"))
                    except OSError as e:
                        diag.error("E503", plain_os_error(RECORD_LOG, e))
                    X.write_feed(feed_path, {"phase": "record", "status": "Record mode: TWAI only watches"})
                    continue
                if recording:
                    recording = False
                    log("Record mode off")
                if r == "new":
                    if cmd:
                        cmd.close()
                    cmd, sent_seq = None, None
                    start_told = False
                    hbm.reset()   # WDG1
                    log("new battle detected")
                    if GF.NOGEN_ON:   # NG1: decide the generals again with the unit data (json role general)
                        GF.new_battle(load_units(), log, st)
                        GF.mark(st)
                if not watch.check_start(st):
                    X.write_feed(feed_path, {"phase": "waiting", "status": "Deployment, tactician waits"})
                    if X.BattleWatch.in_deployment(st):
                        # Z26a: the bridge says phase=deploy: siege defence teleports (only those, Claude waits)
                        if cmd is None:
                            cmd = new_commander()
                        try:
                            dl = cmd.deploy(st)
                        except Exception as e:  # noqa
                            diag.error("E901", "deployment", e)
                            log("Error in the deployment step: %r" % e)
                            dl = []
                        if dl and not args.dry:
                            seq += 1
                            try:
                                X.write_orders(orders_path, seq, dl)
                            except OSError as e:
                                diag.error("E503", plain_os_error(orders_path, e))
                    continue
                if watch.how and not start_told:
                    start_told = True
                    log("Battle start seen at tick %s (%s)" % (st["tick"], watch.how))
                    log(CMP.log_line(args.dir))   # PACK2 fix: "Campaign: <name> (<source>)"
                if cmd is None:
                    cmd = new_commander()
                if sent_seq is not None:
                    ack = st.get("last_seq") or ""
                    if ack.isdigit() and int(ack) >= sent_seq:
                        sent_seq = None
                    elif st["tick"] - sent_tick >= ACK_TICKS:
                        diag.error("E203", "seq %d not acknowledged" % sent_seq)
                        sent_seq = None
                hbm.resync(getattr(cmd, "ex", None), st, log)   # WDG1: the bridge watchdog gave the units back: every order goes out again
                lines = cmd.tick(st)
                X.write_feed(feed_path, cmd.feed(st))
                if lines and not args.dry:
                    seq += 1
                    try:
                        X.write_orders(orders_path, seq, lines, hb=WDG.hb(st))   # WDG1: heartbeat in the same file
                        hbm.sent(seq, lines)
                        if sent_seq is None:
                            sent_seq, sent_tick = seq, st["tick"]
                    except OSError as e:
                        diag.error("E503", plain_os_error(orders_path, e))
                        if X.E503R_ON:   # E503R: the lost orders go out again next tick
                            log("E503R: orders file not written, %d unit orders go out again next tick"
                                % cmd.ex.forget(lines))
                elif not args.dry:
                    hbm.idle(X, orders_path, seq, st)   # WDG1: no orders this step: same file, new heartbeat
            except Exception as e:  # noqa
                diag.error("E901", "main loop", e)
                log("Error in the main loop: %r" % e)
    finally:
        if cmd:
            cmd.close()


if __name__ == "__main__":
    main()
