"""twai_groupprompt.py - ADV7p: the system prompt in group form (ADV7_design.md section 4), behind
twai_grouporder.ADV7_ON (plain field battles and ambushes; settlement, fort and siege prompts stay as they are).

Hook twai_startplan.build_system_prompt (one line, after the RW1 and SN3b adapters): sections are dropped by their
title and the new files go in their place, so rules_common.md and strategy_field.md stay untouched (the owner's edits
stay) and the switch off gives the old prompt byte for byte.
  rules_common.md: "Your answer" -> rules_groups.md; the VISIBLE ENEMIES sentence and the ships sentence of "How you
  command" get group words.
  strategy_field.md: "Your job at the start", the five questions, "The rule for his general E1.1", "Pairings:
  opposite", "Battle order: roles, escort, hammer, focus", "At a review" and Examples 1 to 3 -> strategy_field_groups.md;
  the escort hard rule gets group words.
  INSTRUCTIONS ("every unit with its real stats") and LEVEL_TEXT hard get group words; the RW1 note (a withdraw
  directive) becomes a group note: the group answer has no withdraw (owner question).
No tactician here, so no log line; the Commander's "Package S:" line names the files. Never raises."""
import os
import sys

RULES_FILE = "rules_groups.md"
STRATEGY_FILE = "strategy_field_groups.md"
RULES_AT = "YOUR ANSWER:"              # rules_groups.md goes where this section was
STRATEGY_AT = "YOUR JOB AT THE START:"  # strategy_field_groups.md goes where this section was
DROP = ("YOUR ANSWER:", "YOUR JOB AT THE START:", "ESTIMATE OF THE SITUATION: ANSWER FIVE QUESTIONS BEFORE YOU PLAN:",
        "THE RULE FOR HIS GENERAL E1.1:", "PAIRINGS: OPPOSITE:", "BATTLE ORDER: ROLES, ESCORT, HAMMER, FOCUS:",
        "AT A REVIEW:")
DROP_PREFIX = ("EXAMPLE 1:", "EXAMPLE 2:", "EXAMPLE 3:")
SWAP = (
    ("every unit with\nits real stats", "your army and his in\ngroups with their real strength, the key units, the "
                                        "matchups"),
    ("You give a battle plan; a tactical engine\ncarries it out.",
     "You give a battle plan with group orders; a tactical\nengine carries it out."),
    ("give a complete start plan;", "give a complete start plan with group orders;"),
    ("(VISIBLE ENEMIES)", "(HIS GROUPS)"),
    ("shows under VISIBLE ENEMIES", "shows in HIS GROUPS"),
    ("never put them in roles or directives", "never name them in orders"),
    ("- escort: one plain spear unit with your general", "- The escort (you ask for it with a threat of his riders on "
                                                         "your general): one plain spear unit with your general"),
)
WD_NOTE = ("LEAVING THE FIELD: the engine takes units off the field alive with the white flag by itself when the "
           "battle is lost or hopeless; a group answer cannot order it. In settlement or city defence (hold) units "
           "fight on and do not withdraw.")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def on(battle):
    return _mod("twai_grouporder").on_battle(battle)


def _cut(lines, here):
    """The old lines without the dropped sections; the new sections go where RULES_AT and STRATEGY_AT were."""
    SP = _mod("twai_startplan")
    new = {RULES_AT: SP.prompt_lines(os.path.join(here, RULES_FILE)),
           STRATEGY_AT: SP.prompt_lines(os.path.join(here, STRATEGY_FILE))}
    out, skip, put = [], False, set()
    for l in lines:
        if l and not l.startswith("- "):
            title = l.strip()
            skip = title in DROP or title.startswith(DROP_PREFIX)
            if skip:
                if out and out[-1] == "":
                    out.pop()
                if title in new and title not in put:
                    out += new[title]
                    put.add(title)
                continue
        elif skip and (l.startswith("- ") or l == ""):
            if l == "":
                skip = False
                out.append(l)
            continue
        out.append(l)
    for k in (RULES_AT, STRATEGY_AT):   # a renamed section: the new file goes at the end
        if k not in put:
            out += new[k]
    return out


def adapt_prompt(text, battle, here=None):
    """Hook twai_startplan.build_system_prompt: the group prompt (switch on, plain field battle), else text."""
    if not on(battle) or not text:
        return text
    try:
        here = here or os.path.dirname(os.path.abspath(__file__))
        RW = _mod("twai_retreat")
        if RW.PROMPT_NOTE in text:
            text = text.replace(RW.PROMPT_NOTE, WD_NOTE)
        for old, new in SWAP:
            text = text.replace(old, new)
        end = text.endswith("\n")
        out = "\n".join(_cut(text.rstrip("\n").split("\n"), here))
        return out + ("\n" if end else "")
    except Exception:  # noqa: BLE001
        return text
