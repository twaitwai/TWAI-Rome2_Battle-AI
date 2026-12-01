"""twai_general.py - Claude as general: briefing to Claude, plan back, executor carries it out.

Flow per second: read twai_state.txt, let the executor compute one step, write changed commands to
twai_orders.txt, update the display twai_feed.json. When a new plan is due (twai_report.ChangeWatch),
the briefing goes to Claude. Claude thinks in the background, the executor keeps running with the old plan meanwhile.

Claude runs as one process per battle:
    claude -p --input-format stream-json --output-format stream-json --verbose
           --json-schema <PLAN_SCHEMA> --model sonnet --system-prompt-file <file>
           --tools "" --strict-mcp-config --no-session-persistence
No --bare: bare mode does not use the Claude subscription, it requires an API key.
The conversation continues over the whole battle, the system prompt (rules, tactics) stays the same.

If Claude fails twice in a row (error, no valid plan, no answer after 45 s),
all units go back to the game AI for the rest of the battle.

Start:
    python twai_general.py --dir "<game folder>"
Options: --level easy|normal|hard, --model sonnet, --dry (write no commands),
          --backend rules (without Claude, simple rule general for testing the chain).
"""

import argparse
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time

from twai_exec import (Executor, BattleWatch, PLAN_SCHEMA, read_state, write_feed, write_orders,
                       visible_foes, own_units, alive, centroid, pos, dist, STALE_SECONDS)
from twai_report import Reporter, ChangeWatch
from twai_diag import Diag, NullDiag, find_claude, plain_os_error

HERE = os.path.dirname(os.path.abspath(__file__))
ANSWER_TIMEOUT = 45.0
MAX_FAILS = 2
ACK_TICKS = 6          # this many seconds the bridge may take to acknowledge a new seq
START_WARN_TICKS = 120  # this long deployment without battle start -> warning
END_STALE = 300.0       # this long no new state in the middle of the battle -> battle counts as ended
AUTH_WORDS = ("login", "log in", "authenticat", "unauthorized", "401", "subscription", "credit", "oauth", "api key")

LEVELS = {
    "easy": {"min_gap": 16, "text": "Difficulty: easy. Make simple plans with few groups. Do not use ambushes, "
                                    "feints or complicated manoeuvres. Flanking only with cavalry."},
    "normal": {"min_gap": 0, "text": "Difficulty: normal. Fight well, but keep plans reasonably simple."},
    "hard": {"min_gap": 0, "text": "Difficulty: hard. Fight as well as you can, with every tactic that fits."},
}

INSTRUCTIONS = """You are the general of one army in a real-time battle of Total War: Rome II with the mod Divide et Impera.
Your units have ids starting with A, the enemy's with E. Each message gives you the current briefing (in English).
Answer every message with one plan in the required JSON format: an intent of one or two sentences and a list of groups.
Every own unit that is alive belongs to exactly one group. Groups can change from plan to plan; a group of one unit is fine.
Think like an experienced commander: read the enemy army, choose matchups unit by unit, keep reserves, flank, and react to
what you see. You are asked for a new plan only when something changes, mostly on the enemy side, otherwise at
least once a minute; until then your last plan keeps running. Coordinate in steps across several plans.
Cavalry attacks repeat by themselves: charge, fight a few seconds, pull back about 100 m the way it came, charge again,
until the target breaks. Set cycle false for cavalry that should stay in the melee (heavy cavalry against cavalry).
When the terrain map arrives later in the battle, use it from then on.
Keep the intent short. Do not explain beyond the intent."""


def rule_lines(path):
    """Only lines starting with '- ' go to Claude."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [l.rstrip() for l in f if l.startswith("- ")]
    except OSError:
        return []


def build_system_prompt(level, rules_path, strategy_path):
    parts = [INSTRUCTIONS, "", LEVELS[level]["text"], "", "GAME RULES (always true):"]
    parts += rule_lines(rules_path)
    parts += ["", "TACTICAL ADVICE (follow unless the situation clearly calls for something else):"]
    parts += rule_lines(strategy_path)
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------- Backends

class ClaudeBackend:
    """One claude process per battle, conversation over stream-json."""

    def __init__(self, model, system_prompt, log, exe=None, diag=None):
        self.diag = diag or NullDiag()
        self.stderr_tail = []      # last stderr lines for error messages
        self.model = model
        self.system_prompt = system_prompt
        self.log = log
        self.exe = exe or find_claude() or "claude"
        self.proc = None
        self.events = queue.Queue()
        self.limits = {}           # kind of limit -> (share 0..100, reset time)
        self.tokens = None         # usage of the last result
        self.seen_types = set()
        self.outstanding = 0       # answers still to come (also late old ones)

    def start(self):
        fd, self.prompt_file = tempfile.mkstemp(prefix="twai_prompt_", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(self.system_prompt)
        self.workdir = tempfile.mkdtemp(prefix="twai_claude_")  # empty folder: no foreign project files
        cmd = [self.exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--json-schema", json.dumps(PLAN_SCHEMA), "--model", self.model,
               "--system-prompt-file", self.prompt_file, "--tools", "", "--strict-mcp-config",
               "--no-session-persistence"]
        self.log("starting claude: %s, model %s" % (self.exe, self.model))
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         cwd=self.workdir, text=True, encoding="utf-8", errors="replace", bufsize=1)
        except Exception as e:  # noqa
            self.proc = None
            self.diag.error("E102", "%s: %s" % (self.exe, e))
            return
        threading.Thread(target=self._read, args=(self.proc.stdout, False), daemon=True).start()
        threading.Thread(target=self._read, args=(self.proc.stderr, True), daemon=True).start()

    def _read(self, stream, is_err):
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
            self.events.put(ev)
        self.events.put({"type": "_eof"})

    def ask(self, text, timeout=ANSWER_TIMEOUT):
        """Sends a message, waits for the result. Returns (plan or None, error text)."""
        if self.proc is None or self.proc.poll() is not None:
            self.diag.error("E103", "Process is not running (code %s). stderr: %s" % (
                None if self.proc is None else self.proc.poll(), " | ".join(self.stderr_tail) or "-"))
            return None, "claude process is not running"
        msg = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}
        try:
            self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except OSError as e:
            self.diag.error("E103", "Writing to claude failed: %s" % e)
            return None, "Writing to claude failed: %s" % e
        self.outstanding += 1
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                self.diag.error("E104", "no answer after %.0f s" % timeout)
                return None, "no answer after %.0f s" % timeout
            try:
                ev = self.events.get(timeout=left)
            except queue.Empty:
                continue
            t = ev.get("type")
            if t not in self.seen_types:
                self.seen_types.add(t)
                self.log("first event of type %s: %s" % (t, json.dumps(ev, ensure_ascii=False)[:800]))
            if t == "rate_limit_event":
                info = ev.get("rate_limit_info") or {}
                self.note_limit(info)
                if info.get("status") not in (None, "allowed", "allowed_warning"):
                    self.diag.error("E106", "Subscription limit: %s" % json.dumps(info)[:300])
            elif t == "system" and ev.get("subtype") == "api_retry":
                self.diag.warn("E106", "%s (HTTP %s), attempt %s of %s" % (ev.get("error"), ev.get("error_status"),
                                                                           ev.get("attempt"), ev.get("max_retries")))
            elif t == "_eof":
                code = self.proc.poll() if self.proc else None
                self.diag.error("E103", "Process ended (code %s). stderr: %s" % (code, " | ".join(self.stderr_tail) or "-"))
                return None, "claude process ended"
            elif t == "result":
                self.outstanding -= 1
                if self.outstanding > 0:
                    self.log("stale answer discarded")
                    continue  # answer to an earlier, expired question
                self.tokens = ev.get("usage")
                plan = ev.get("structured_output")
                if plan is None:
                    plan = parse_json_text(ev.get("result"))
                if ev.get("is_error") or not isinstance(plan, dict):
                    detail = str(ev.get("result") or ev.get("subtype"))[:300]
                    if any(w in detail.lower() for w in AUTH_WORDS):
                        self.diag.error("E108", detail)
                    else:
                        self.diag.error("E105", "%s (subtype %s)" % (detail, ev.get("subtype")))
                    return None, "no valid plan: %s" % detail[:200]
                return plan, None

    def note_limit(self, info):
        """Remember rate_limit_info. Real format (claude 2.1.318, seen on 2026-11-04):
        {"status": ..., "rateLimitType": "five_hour", "unifiedWindows": {"five_hour": {"utilization": 0.18,
        "resetsAt": 1793803800, "status": "allowed"}, "seven_day": {...}}}"""
        windows = info.get("unifiedWindows")
        if not isinstance(windows, dict):  # older or different format: one window per event
            windows = {str(info.get("rateLimitType") or ""): info}
        for kind, w in windows.items():
            if not isinstance(w, dict) or not isinstance(w.get("utilization"), (int, float)):
                continue
            util = w["utilization"]
            pct = util * 100 if util <= 1.0 else util
            reset = w.get("resetsAt")
            if isinstance(reset, (int, float)):
                reset = time.strftime("%a %H:%M", time.localtime(reset if reset < 1e11 else reset / 1000))
            if "five" in kind or "session" in kind:
                self.limits["session"] = (pct, reset)
            elif "seven_day" == kind or "week" in kind:
                self.limits["week"] = (pct, reset)

    @property
    def usage(self):
        """Format for twai_overlay.py: session_pct, session_reset, week_pct, week_reset."""
        out = {}
        for k in ("session", "week"):
            if k in self.limits:
                out[k + "_pct"], out[k + "_reset"] = round(self.limits[k][0]), self.limits[k][1]
        return out or None

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=5)
            except Exception:  # noqa
                self.proc.kill()
        self.proc = None


def parse_json_text(s):
    """Fallback if structured_output is missing: first JSON object from the text."""
    if not isinstance(s, str) or "{" not in s:
        return None
    try:
        return json.loads(s[s.index("{"):s.rindex("}") + 1])
    except ValueError:
        return None


class RuleBackend:
    """Without Claude: simple rule general. Tests the chain briefing, plan, executor, bridge."""
    model = "Rule general"
    usage = None
    tokens = None

    def __init__(self, *a, **k):
        self.st = None

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        st = self.st
        mine = [u for u in own_units(st) if alive(u) and u["kind"] != "ship"]
        foes = visible_foes(st)
        if not foes:
            return {"intent": "No enemy visible, hold.", "groups": [
                {"name": "All", "units": [u["id"] for u in mine], "task": "halt"}]}, None
        fc = centroid(pos(e) for e in foes)
        inf = [u["id"] for u in mine if u["kind"] in ("inf", "other")]
        rng = [u["id"] for u in mine if u["kind"] == "ranged"]
        cav = [u["id"] for u in mine if u["kind"] == "cav"]
        groups = []
        if inf:
            groups.append({"name": "Line", "units": inf, "task": "move", "to": [fc[0], fc[1]], "shape": "line",
                           "engage_within_m": 60})
        if rng:
            groups.append({"name": "Missiles", "units": rng, "task": "attack",
                           "target": min(foes, key=lambda e: dist(fc, pos(e)))["id"], "keep_range_m": 70})
        if cav:
            target = min(foes, key=lambda e: (e["kind"] != "ranged", dist(fc, pos(e))))
            groups.append({"name": "Cavalry", "units": cav, "task": "attack", "target": target["id"],
                           "attack_from": "flank", "run": True})
        return {"intent": "Rule general: line advances, missiles shoot, cavalry to the flank.", "groups": groups}, None


# ---------------------------------------------------------------- Commander

class General:
    """Connects report, planner (in the background) and executor for one battle."""

    def __init__(self, backend, level="normal", log=print, sync=False, terrain=None, diag=None, plan_log=None):
        self.diag = diag or NullDiag()
        self.backend = backend
        self.level = level
        self.log = log
        self.sync = sync               # tests: answer at once in the same step
        self.ex = Executor()
        self.rep = Reporter()
        self.watch = ChangeWatch()
        self.pending = None            # (thread, result dict)
        self.fails = 0
        self.given_up = False
        self.latency = None
        self.started_backend = False
        self.plans = 0
        self.asked_tick = None
        self.terrain = terrain         # function(st, quiet) -> text of the terrain map or None
        self.terrain_sent = False      # map already sent to Claude (if it comes later, then in the next plan)
        self.terrain_tries = 0
        self.plan_log = plan_log       # file for briefing and plan verbatim (twai_plans_log.txt)

    def tick(self, st):
        """One step. Returns the command lines."""
        if not self.started_backend:
            self.backend.start()
            self.started_backend = True
        self.collect(st)
        if not self.given_up and self.pending is None:
            due, why = self.watch.due(st, self.ex)
            gap = LEVELS[self.level]["min_gap"]  # easy: replan less often
            if due and (self.watch.ref_tick is None or st["tick"] - self.watch.ref_tick >= gap):
                self.request(st, why)
                self.collect(st)
        else:
            self.rep.observe(st)
        orders = self.ex.step(st)
        if self.ex.stuck:
            self.diag.warn("E502", ", ".join(sorted(self.ex.stuck)))
        return self.ex.order_lines(st, orders)

    def request(self, st, why):
        head = ""
        first = self.plans == 0 and self.asked_tick is None
        if first:
            head = "New battle. "
        # 2026-11-04: The photo is only taken on the click on Attack, the evaluation takes about a minute.
        # If the map is not ready at the first plan, it goes to Claude with the first plan after that.
        if self.terrain and not self.terrain_sent:
            try:
                tmap = self.terrain(st, self.terrain_tries > 0)
            except TypeError:
                tmap = self.terrain(st)
            except Exception as e:  # noqa
                tmap = None
                self.log("Terrain map failed: %s" % e)
                self.diag.error("E902", "Terrain map in the commander", e)
            self.terrain_tries += 1
            if tmap:
                self.terrain_sent = True
                head += ("The terrain map below applies to the whole battle.\n\n" if first else
                         "The terrain map is ready now. It applies to the whole battle.\n\n") + tmap + "\n\n"
                if not first:
                    self.log("Terrain map delivered later (plan %d)" % (self.plans + 1))
            elif first:
                head += "No terrain map yet; it may come with a later message.\n\n"
        text = head + "Reason: " + ", ".join(why) + "\n\n" + self.rep.text(st, self.ex)
        if hasattr(self.backend, "st"):
            self.backend.st = st
        self.watch.mark_planned(st)
        self.asked_tick = st["tick"]
        box = {"t0": time.time(), "text": text, "tick": st["tick"]}

        def work():
            box["plan"], box["err"] = self.backend.ask(text)
            box["t1"] = time.time()

        if self.sync:
            work()
            self.pending = (None, box)
        else:
            th = threading.Thread(target=work, daemon=True)
            th.start()
            self.pending = (th, box)
        self.log("Plan requested (tick %d): %s" % (st["tick"], ", ".join(why)))

    def collect(self, st):
        if self.pending is None:
            return
        th, box = self.pending
        if th is not None and th.is_alive():
            return
        self.pending = None
        self.latency = box.get("t1", time.time()) - box["t0"]
        if box.get("plan") is None:
            self.fails += 1
            self.log("Claude failure %d: %s" % (self.fails, box.get("err")))
            if self.fails >= MAX_FAILS:
                self.give_up(st)
            return
        self.fails = 0
        self.plans += 1
        warn = self.ex.set_plan(box["plan"], st)
        self.write_plan_log(box, st, warn)
        self.log("Battle plan %d (tick %d, %.1f s): %s" % (self.plans, st["tick"], self.latency, self.ex.intent))
        for w in warn:
            self.log("   Note: " + w)
        if warn:
            self.diag.warn("E501", "Plan %d: %s" % (self.plans, " | ".join(warn)[:400]))

    def write_plan_log(self, box, st, warn):
        """Briefing and plan verbatim, one JSON line per plan. This shows afterwards why
        units did something (run 2026-11-04 22:30: the log contained only the intents)."""
        if not self.plan_log:
            return
        rec = {"plan": self.plans, "time": time.strftime("%H:%M:%S"), "asked_tick": box.get("tick"),
               "tick": st["tick"], "latency": round(self.latency or 0, 1), "briefing": box.get("text"),
               "answer": box.get("plan"), "warnings": warn,
               "slots": {g["name"]: {u: [round(p[0]), round(p[1])] for u, p in g["slots"].items()}
                         for g in self.ex.groups if g.get("slots")}}
        try:
            with open(self.plan_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def give_up(self, st):
        self.given_up = True
        mine = [u["id"] for u in own_units(st) if u["kind"] != "ship"]
        self.ex.set_plan({"intent": "Claude has failed, the game AI leads.", "groups": [
            {"name": "Game AI", "units": mine, "task": "release"}]}, st)
        self.ex.warnings = []
        self.log("failed twice: all units to the game AI")
        self.diag.error("E107", "tick %d, last error see above" % st["tick"])

    def feed(self, st):
        return {"phase": "battle", "source": "Claude (%s)" % getattr(self.backend, "model", "?"),
                "battle_time": st["tick"], "latency": None if self.latency is None else round(self.latency, 1),
                "thinking": self.pending is not None, "intent": self.ex.intent or "Creating the first plan ...",
                "groups": self.ex.feed_groups(), "usage": self.backend.usage, "tokens": self.backend.tokens,
                "status": "Game AI leads (Claude failed)" if self.given_up else None}

    def close(self):
        self.backend.stop()


# ---------------------------------------------------------------- Main loop

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".", help="game folder with twai_state.txt")
    ap.add_argument("--level", default="normal", choices=sorted(LEVELS))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--backend", default="claude", choices=["claude", "rules"])
    ap.add_argument("--rules", default=os.path.join(HERE, "rules.md"))
    ap.add_argument("--strategy", default=os.path.join(HERE, "strategy.md"))
    ap.add_argument("--dry", action="store_true", help="only display, write no commands")
    args = ap.parse_args()

    state_path = os.path.join(args.dir, "twai_state.txt")
    orders_path = os.path.join(args.dir, "twai_orders.txt")
    feed_path = os.path.join(args.dir, "twai_feed.json")
    log_path = os.path.join(args.dir, "twai_general_log.txt")

    def log(s):
        line = time.strftime("%H:%M:%S ") + s
        print(line)
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    diag = Diag(args.dir, "general", echo=log)
    if args.backend == "claude" and not find_claude():
        diag.error("E101", "neither in PATH nor in the usual folders (~\\.local\\bin)")
        log("ERROR: 'claude' not found. Install Claude Code and start 'claude' once to log in.")
        return

    def new_general():
        if args.backend == "rules":
            be = RuleBackend()
        else:
            sp = build_system_prompt(args.level, args.rules, args.strategy)
            log("System prompt: %d characters, %d rules, %d tactics" % (
                len(sp), len(rule_lines(args.rules)), len(rule_lines(args.strategy))))
            be = ClaudeBackend(args.model, sp, log, diag=diag)
        import twai_terrain
        return General(be, args.level, log, diag=diag,
                       terrain=lambda st, quiet=False: twai_terrain.terrain_text(args.dir, st, log, diag, quiet),
                       plan_log=os.path.join(args.dir, "twai_plans_log.txt"))

    watch, gen = BattleWatch(), None
    seq = int(time.time())
    sent_seq, sent_tick = None, None   # last written seq and tick, for the acknowledgement by the bridge
    wait_start = 0
    stale_since = None                 # time since which the state in the middle of the battle is stale
    if not os.path.exists(state_path):
        diag.warn("E201", "%s (normal as long as no battle was running)" % state_path)
    write_feed(feed_path, {"phase": "waiting", "status": "Claude ready, waiting for a battle"})
    log("twai_general: level %s, model %s, waiting for %s" % (args.level, args.model, state_path))
    try:
        while True:
            time.sleep(1.0)
            try:
                try:
                    age = time.time() - os.path.getmtime(state_path)
                except OSError:
                    continue
                if age > STALE_SECONDS:
                    # 2026-11-04: earlier a warning every second (51 after the end of the game). Now one per
                    # interruption; after END_STALE the battle counts as ended and Claude is stopped.
                    if gen is not None and watch.started:
                        if stale_since is None:
                            stale_since = time.time()
                            diag.warn("E202", "State %.0f s old in the middle of the battle (pause, alt-tab or end?)" % age)
                            write_feed(feed_path, {"phase": "waiting", "status": "Game paused or battle ended"})
                        elif age > END_STALE:
                            log("no new state for %.0f s: battle ended or game closed, Claude stopped"
                                % age)
                            gen.close()
                            gen, sent_seq, stale_since = None, None, None
                            watch = BattleWatch()
                            write_feed(feed_path, {"phase": "waiting", "status": "Claude ready, waiting for a battle"})
                    continue
                if stale_since is not None:
                    log("State current again after %.0f s pause" % (time.time() - stale_since))
                    stale_since = None
                st = read_state(state_path)
                if not st:
                    diag.warn("E206", "twai_state.txt not readable")
                    continue
                r = watch.update(st)
                if r == "old_tick":
                    continue
                if r == "new":
                    if gen:
                        gen.close()
                    gen, sent_seq, wait_start = None, None, st["tick"]
                    log("new battle detected")
                if not watch.check_start(st):
                    write_feed(feed_path, {"phase": "waiting", "status": "Deployment, Claude waits"})
                    if st["tick"] - wait_start == START_WARN_TICKS:
                        diag.warn("E207", "no movement for %d s" % START_WARN_TICKS)
                    continue
                if gen is None:
                    gen = new_general()
                # acknowledgement of the bridge: last_seq in the state must reach the last written seq
                if sent_seq is not None:
                    ack = st.get("last_seq") or ""
                    if ack.isdigit() and int(ack) >= sent_seq:  # the bridge reads only the newest seq
                        sent_seq = None
                    elif st["tick"] - sent_tick >= ACK_TICKS:
                        diag.error("E203", "seq %d not acknowledged after %d s (bridge reports last_seq=%s)" % (
                            sent_seq, st["tick"] - sent_tick, st.get("last_seq")))
                        sent_seq = None
                lines = gen.tick(st)
                write_feed(feed_path, gen.feed(st))
                if lines:
                    seq += 1
                    if not args.dry:
                        try:
                            write_orders(orders_path, seq, lines)
                            if sent_seq is None:
                                sent_seq, sent_tick = seq, st["tick"]
                        except OSError as e:
                            diag.error("E503", plain_os_error(orders_path, e))
            except Exception as e:  # noqa  commander keeps running, error is in twai_errors.txt
                diag.error("E901", "Main loop", e)
    finally:
        if gen:
            gen.close()


if __name__ == "__main__":
    main()
