"""twai_promptrules.py - PROMPT3 (owner 25.11.): "Claude should at best overlook no rule".

Reads every owner rule row of twai_dev/docs/karte/*.md (| id | decision | date, source | status |), keeps the rules
whose status is decided or built (in code, done, confirmed count as built) and checks for each rule that concerns
Claude's answer whether every built prompt variant of its battle kinds mentions it: by its id (for example "city.3")
or by a key phrase defined here. Rules that do not concern Claude's answer are listed in NOT_CLAUDE with the reason.
A decided or built rule in neither table, an id cited in a prompt that the karte does not know and a variant over
LIMIT characters are errors too.

River battles have no prompt of their own: the player sees a field battle (river.4), so the river rules live in the
field prompt. Use: python twai_dev\\tools\\twai_promptrules.py [-v]   (exit code = number of problems)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOD_CODE = os.path.join(ROOT, "twai_mod", "code")
KARTE = os.path.join(ROOT, "twai_dev", "docs", "karte")
if MOD_CODE not in sys.path:
    sys.path.insert(0, MOD_CODE)

LIMIT = 40000            # owner 25.11.: the system prompt stays under this many characters
HARD_TITLE = "HARD RULES (NEVER BREAK)"   # every prompt file starts with "## Hard rules (never break): <kind>"
STATUS_OK = re.compile(r"decided|built|in code|done|confirmed")
ROW = re.compile(r"^\|\s*([a-z_]+\.\d+)\s*\|(.*)\|\s*([^|]*?)\s*\|\s*$")
CITED = re.compile(r"(?<![\w.])((?:bridge|cavalry|claude|endgame|estimates|foot|general|large|missile|orders|spears|"
                   r"ambush|city|common|field|naval|river|settlement)\.\d+)(?!\d)")

# variant name: (level, battle dict for twai_startplan.build_system_prompt)
VARIANTS = {}
for _lv in ("normal", "hard"):
    VARIANTS.update({
        "field attack %s" % _lv: (_lv, {"kind": "field", "ai": "attacker"}),
        "field defend %s" % _lv: (_lv, {"kind": "field", "ai": "defender"}),
        "siege attack %s" % _lv: (_lv, {"kind": "siege", "ai": "attacker"}),
        "siege defend %s" % _lv: (_lv, {"kind": "siege", "ai": "defender"}),
        "siege side unknown %s" % _lv: (_lv, {"kind": "siege", "ai": None}),
        "settlement attack %s" % _lv: (_lv, {"kind": "settlement", "ai": "attacker"}),
        "settlement defend %s" % _lv: (_lv, {"kind": "settlement", "ai": "defender"}),
        "village %s" % _lv: (_lv, {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}),
        "ambush %s" % _lv: (_lv, {"kind": "ambush", "ai": "unknown"}),
        "naval %s" % _lv: (_lv, {"kind": "naval", "ai": "attacker"}),
    })

# group of variants: test on the variant name
GROUPS = {
    "all": lambda v: True,
    "land": lambda v: not v.startswith("naval"),
    "field": lambda v: v.startswith(("field", "settlement", "village", "ambush")),   # strategy_field.md is sent
    "ambush": lambda v: v.startswith("ambush"),
    "settlement": lambda v: v.startswith(("settlement", "village")),
    "siege_def": lambda v: v.startswith(("siege defend", "siege side unknown")),
    "siege_att": lambda v: v.startswith(("siege attack", "siege side unknown")),
    "town": lambda v: v.startswith(("siege", "settlement", "village")),
    "town_def": lambda v: v.startswith(("siege defend", "siege side unknown", "settlement", "village")),
}

# rules that concern Claude's answer: id -> (group, key phrases; the id itself always counts)
CLAUDE = {
    "cavalry.1": ("all", ["camels are cavalry"]),
    "cavalry.4": ("land", []),
    "cavalry.8": ("field", ["after his routing units"]),
    "cavalry.9": ("field", ["Never make a cavalry unit a passive escort"]),
    "cavalry.11": ("town", []),
    "cavalry.14": ("land", []),
    "cavalry.17": ("land", []),
    "cavalry.18": ("land", []),
    "cavalry.19": ("field", []),
    "cavalry.20": ("land", []),
    "claude.3": ("field", ["only emergencies take the unit"]),
    "claude.7": ("all", ["You need not order them to evade"]),
    "endgame.1": ("all", ["withdraw action"]),
    "endgame.2": ("all", ["do not withdraw"]),
    "endgame.3": ("all", []),
    "endgame.5": ("town", []),
    "foot.3": ("land", []),
    "foot.5": ("land", []),
    "foot.6": ("field", ["may have a job"]),
    "foot.7": ("land", []),
    "foot.9": ("field", ["Routes go round enemies, never through them"]),
    "foot.14": ("land", []),
    "general.3": ("field", ["never charges free pikes"]),
    "general.5": ("field", ["your general covers it (only when he can get away)"]),
    "general.7": ("town_def", []),
    "general.9": ("all", []),
    "large.3": ("land", []),
    "large.4": ("land", []),
    "ambush.2": ("ambush", []),
    "ambush.3": ("ambush", []),
    "ambush.4": ("ambush", []),
    "ambush.5": ("ambush", []),
    "ambush.6": ("field", []),
    "ambush.7": ("ambush", ["Hidden units must not move or shoot"]),
    "city.3": ("siege_def", []),
    "city.4": ("siege_def", []),
    "city.5": ("siege_def", []),
    "city.6": ("siege_def", []),
    "city.7": ("siege_def", []),
    "city.8": ("siege_def", []),
    "city.9": ("siege_def", []),
    "city.10": ("siege_def", []),
    "city.11": ("siege_att", []),
    "city.12": ("siege_att", []),
    "common.4": ("all", ["60 minutes"]),
    "common.5": ("field", []),
    "common.6": ("all", ["Always check the single unit"]),
    "common.9": ("land", []),
    "common.10": ("settlement", []),
    "common.11": ("land", []),
    "common.12": ("field", ["cannot be reached"]),
    "common.13": ("field", []),
    "field.2": ("field", []),
    "field.4": ("field", []),
    "field.5": ("field", []),
    "field.6": ("field", []),
    "field.7": ("field", []),
    "field.9": ("all", ["Higher ground gives an advantage"]),
    "field.11": ("field", ["his general first"]),
    "missile.3": ("all", ["skirmish by themselves"]),
    "missile.5": ("field", ["never a stronger missile unit in a duel"]),
    "missile.6": ("field", []),
    "missile.9": ("town", []),
    "missile.14": ("field", []),
    "orders.1": ("field", ["only emergencies take the unit"]),
    "orders.3": ("land", []),
    "river.1": ("field", []),
    "river.2": ("field", []),
    "river.3": ("field", []),
    "river.4": ("all", ["A river battle is not told apart from a field battle"]),
    "river.5": ("field", []),
    "river.6": ("field", []),
    "river.7": ("field", []),
    "river.8": ("field", []),
    "river.9": ("field", []),
    "river.10": ("field", []),
    "settlement.1": ("settlement", []),
    "settlement.3": ("settlement", []),
    "settlement.4": ("settlement", []),
    "settlement.5": ("settlement", []),
    "settlement.6": ("settlement", []),
    "settlement.7": ("town_def", []),
    "settlement.8": ("town", []),
    "settlement.10": ("settlement", []),
    "settlement.11": ("settlement", []),
    "spears.1": ("all", ["long pike or Pike Phalanx ability"]),
    "spears.2": ("all", ["are not pikes"]),
    "spears.4": ("field", []),
    "spears.5": ("land", []),
    "spears.7": ("land", []),
    "spears.8": ("land", []),
    "spears.13": ("field", ["Plain spears (not hoplites, not pikes) go against cavalry"]),
    "spears.15": ("land", []),
    "spears.16": ("all", ["foot unit on enemy cavalry unless it can be caught"]),
    "spears.17": ("land", []),
}

ENGINE = "engine reflex or value; Claude's answer cannot break it"
DATA = "unit data definition (the briefing gives the unit's real stats)"
PROCESS = "work process, bridge or design principle, not battle behaviour"
SHIPS = "ships are never Claude's: the naval module leads every ship (rules_common: never put ships in roles)"
NOT_CLAUDE = {
    "bridge.1": PROCESS, "bridge.2": PROCESS, "bridge.3": PROCESS,
    "cavalry.2": ENGINE, "cavalry.3": ENGINE + " (cavalry.18 is the rule for Claude)",
    "cavalry.5": ENGINE + " (endgame of the last rider; the frontal part is cavalry.4)",
    "cavalry.6": ENGINE, "cavalry.7": ENGINE, "cavalry.10": ENGINE, "cavalry.15": ENGINE, "cavalry.16": ENGINE,
    "cavalry.21": ENGINE + " (missile riders evade by themselves, claude.7)",
    "claude.1": PROCESS, "claude.2": PROCESS, "claude.4": ENGINE + " (the veto reaches Claude as a warning)",
    "claude.5": PROCESS,
    "endgame.4": ENGINE, "endgame.6": ENGINE + " (as cavalry.5)",
    "estimates.1": ENGINE, "estimates.2": ENGINE, "estimates.3": ENGINE, "estimates.4": ENGINE,
    "estimates.5": ENGINE, "estimates.6": ENGINE, "estimates.7": ENGINE,
    "foot.1": DATA, "foot.2": ENGINE, "foot.4": ENGINE, "foot.8": ENGINE, "foot.10": ENGINE, "foot.11": ENGINE,
    "general.1": DATA, "general.2": ENGINE, "general.4": ENGINE, "general.6": ENGINE,
    "large.1": DATA, "large.2": ENGINE,
    "missile.1": DATA, "missile.2": DATA, "missile.4": ENGINE, "missile.7": ENGINE,
    "missile.8": ENGINE + " (SD1 part; the walled city part is city.9)", "missile.13": ENGINE,
    "orders.2": ENGINE, "orders.4": PROCESS,
    "spears.3": DATA, "spears.6": ENGINE, "spears.9": ENGINE, "spears.10": ENGINE, "spears.14": ENGINE,
    "spears.18": DATA,   # HOP1: Triarii are hoplites (briefing label spear phalanx; elephant rule in the engine)
    "large.8": ENGINE, "missile.15": ENGINE,   # EL6: elephant pick by gang strength, fire arrows on elephants
    "ambush.1": PROCESS + " (battle kind list)",
    "city.1": SHIPS, "city.2": SHIPS + "; not built", "city.13": ENGINE,
    "common.1": PROCESS + " (battle kind list)", "common.2": PROCESS, "common.3": PROCESS + " (SO1 picks the field prompt)",
    "common.7": PROCESS,
    "field.3": PROCESS + " (level easy, no Claude)", "field.8": ENGINE, "field.10": ENGINE,
    "naval.1": SHIPS, "naval.2": SHIPS, "naval.3": SHIPS, "naval.4": SHIPS, "naval.5": SHIPS, "naval.6": SHIPS,
    "naval.7": SHIPS,
    "settlement.2": SHIPS, "settlement.9": PROCESS + " (FORT1 detects fort battles from the encampment map)",
    "settlement.12": ENGINE + " (FORT1 fort defence; the fort prompt strategy_fort.md names it)",
    "general.10": ENGINE + " (GEN3 rear or flank strike of the general on bound foot)",
    "cavalry.22": ENGINE + " (CYC1 strike cycle: out the way it came, pause, in again)",
    "field.12": ENGINE + " (LF2 one front for line 1, side threats to line 2 and the reserve)",
    "field.13": ENGINE + " (SEEK1 the attacker searches hidden enemies after the visible fight)",
}


def karte_rules(folder=KARTE):
    """{id: (status, decision, page)} of every owner rule row in the karte pages."""
    out = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(folder, fn), encoding="utf-8") as f:
            for line in f:
                m = ROW.match(line.rstrip("\r\n"))
                if m:
                    cells = [c.strip() for c in m.group(2).split("|")]
                    out[m.group(1)] = (m.group(3), cells[0] if cells else "", fn)
    return out


def relevant(rules):
    """Ids with status decided or built (in code, done, confirmed included)."""
    return sorted(i for i, r in rules.items() if STATUS_OK.search(r[0]))


def prompts():
    """{variant name: prompt text} of every built prompt variant."""
    import twai_startplan as SP
    return {name: SP.build_system_prompt(lv, b, MOD_CODE)[0] for name, (lv, b) in VARIANTS.items()}


def _first_title(lines, after):
    """The first title line ('## ' title as built by prompt_lines) after the line `after`."""
    i = lines.index(after) if after in lines else len(lines)
    return next((l for l in lines[i + 1:] if l and not l.startswith("- ")), "")


def starts_hard(text):
    """True when the built prompt opens the game rules and the tactical advice with a HARD RULES block."""
    lines = text.split("\n")
    ta = next((l for l in lines if l.startswith("TACTICAL ADVICE (")), None)
    return (_first_title(lines, "GAME RULES (always true):").startswith(HARD_TITLE) and ta is not None
            and _first_title(lines, ta).startswith(HARD_TITLE))


def file_starts_hard(fn):
    """True when the prompt file (rules_common.md, strategy_*.md) sends a HARD RULES block as its first section."""
    import twai_startplan as SP
    lines = SP.prompt_lines(os.path.join(MOD_CODE, fn))
    return bool(lines) and _first_title([""] + lines, "").startswith(HARD_TITLE)


def mentions(text, rid):
    """True when the prompt text names the rule by id or by one of its key phrases."""
    if re.search(r"(?<![\w.])%s(?!\d)" % re.escape(rid), text):
        return True
    return any(k in text for k in CLAUDE.get(rid, ("", []))[1])


def report(verbose=False, rules=None, texts=None):
    """Problems as text lines (empty: all fine) and the coverage table rows."""
    rules = karte_rules() if rules is None else rules
    texts = prompts() if texts is None else texts
    problems, rows = [], []
    for rid in relevant(rules):
        if rid not in CLAUDE and rid not in NOT_CLAUDE:
            problems.append("unclassified: %s [%s] %s" % (rid, rules[rid][0], rules[rid][1][:80]))
            continue
        if rid not in CLAUDE:
            continue
        grp = CLAUDE[rid][0]
        need = [v for v in texts if GROUPS[grp](v)]
        miss = [v for v in need if not mentions(texts[v], rid)]
        rows.append((rid, grp, len(need) - len(miss), len(need)))
        for v in miss:
            problems.append("missing: %s (%s) in %s" % (rid, grp, v))
    for rid in sorted(set(CLAUDE) | set(NOT_CLAUDE)):
        if rid not in rules:
            problems.append("table names an id the karte does not know: %s" % rid)
    for v, t in sorted(texts.items()):
        for rid in sorted(set(CITED.findall(t))):
            if rid not in rules:
                problems.append("prompt cites an unknown id: %s in %s" % (rid, v))
        if len(t) >= LIMIT:
            problems.append("over the limit: %s has %d characters (limit %d)" % (v, len(t), LIMIT))
        if not starts_hard(t):
            problems.append("does not start with the HARD RULES blocks: %s" % v)
    return problems, rows


def main(argv):
    verbose = "-v" in argv
    texts = prompts()
    problems, rows = report(verbose, texts=texts)
    print("Prompt sizes (limit %d):" % LIMIT)
    for v in sorted(texts):
        print("  %-26s %6d" % (v, len(texts[v])))
    if verbose:
        print("Rules that concern Claude (id, variants of the group that mention it):")
        for rid, grp, ok, n in rows:
            print("  %-14s %-11s %d/%d" % (rid, grp, ok, n))
    for p in problems:
        print("PROBLEM  " + p)
    print("PROMPTRULES: %d rules concern Claude, %d problems" % (len(rows), len(problems)))
    return min(len(problems), 255)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
