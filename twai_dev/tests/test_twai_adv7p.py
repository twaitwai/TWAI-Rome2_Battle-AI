"""test_twai_adv7p.py - ADV7p: the system prompt in group form (twai_groupprompt.py, rules_groups.md,
strategy_field_groups.md). Switch off = the six golden prompts byte for byte (adv7_golden.json); switch on: sections
swapped by title, no old answer fields left, hard rules kept, siege / settlement prompts unchanged, the examples fit
the schema, the Commander's setup uses the group prompt and schema, the token size.
Start: python twai_dev\\tests\\test_twai_adv7p.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import json
import os
import re
import tempfile

import jsonschema

import adv7_golden as GD   # twai_scene first: the temp game folder
import twai_general2 as G2
import twai_promptrules as PRR   # PROMPT3 (twai_dev/tools)
import twai_groupprompt as GPR
import twai_grouporder as GO
import twai_retreat as RW
import twai_startplan as SP

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def titles(text):
    return [l for l in text.split("\n") if l and not l.startswith("- ") and l.endswith(":") and l.upper() == l]


GOLD = GD.load()["prompts"]

print("--- 1. switch off: the old prompts byte for byte")
GO.ADV7_ON = False
off = GD.prompt_texts()
check("1 field normal and field hard prompts equal the golden texts",
      off["field_normal"] == GOLD["field_normal"] and off["field_hard"] == GOLD["field_hard"], GD.REGEN)
check("2 ambush and settlement prompts equal the golden texts",
      off["ambush"] == GOLD["ambush"] and off["settlement"] == GOLD["settlement"], GD.REGEN)
check("3 siege defence and siege attack prompts equal the golden texts",
      off["siege_def"] == GOLD["siege_def"] and off["siege_att"] == GOLD["siege_att"], GD.REGEN)
check("4 off: adapt_prompt returns the text itself", GPR.adapt_prompt("abc\n", {"kind": "field"}) == "abc\n")

print("--- 2. switch on: the group prompt")
GO.ADV7_ON = True
on = GD.prompt_texts()
f_on, f_old = on["field_normal"], GOLD["field_normal"]
t_on = titles(f_on)
gone = ["YOUR ANSWER:", "PAIRINGS: OPPOSITE:", "BATTLE ORDER: ROLES, ESCORT, HAMMER, FOCUS:", "YOUR JOB AT THE START:",
        "AT A REVIEW:", "THE RULE FOR HIS GENERAL E1.1:"]
check("5 the old answer, pairing, battle order, start, review, E1.1 sections and Examples 1 to 3 are gone",
      not [t for t in gone if t in t_on] and not [t for t in t_on if re.match(r"EXAMPLE \d:", t)],
      [t for t in t_on if t in gone])
new = ["YOUR ANSWER (GROUP ORDERS):", "HOW YOU SEE THE BATTLE (GROUPS):", "YOUR JOB AT THE START (GROUPS):",
       "ESTIMATE OF THE SITUATION: FIVE QUESTIONS (GROUPS):", "THE RULE FOR HIS GENERAL E1.1 (GROUPS):",
       "ORDERS THAT WORK:", "AT A REVIEW (GROUPS):", "EXAMPLE 1 (GROUPS): ATTACK WITH A WEAK CAVALRY WING:"]
check("6 the group sections are in", not [t for t in new if t not in t_on], [t for t in new if t not in t_on])
check("7 they stand where the old ones stood (group answer right after HOW YOU COMMAND, group start right after the "
      "field hard rules)",
      t_on[t_on.index("HOW YOU COMMAND:") + 1] == "YOUR ANSWER (GROUP ORDERS):"
      and t_on[t_on.index("HARD RULES (NEVER BREAK): FIELD BATTLES:") + 1] == "YOUR JOB AT THE START (GROUPS):", t_on)
old_fields = re.findall(r'"(?:roles|opposite|escort|focus|tasks|directives|anchor|face|key_terrain|via)"\s*:|'
                        r'^- (?:roles|opposite|escort|focus|tasks|directives|anchor|key_terrain):|directive action|'
                        r'VISIBLE ENEMIES|MATCHUP table|LINES left', f_on, re.M)
check("8 no old answer field is taught any more (quoted keys, '- key:' lines, withdraw directive, unit list names)",
      not old_fields, old_fields)
sec, keep = None, []
for l in f_old.split("\n"):
    if l and not l.startswith("- "):
        sec = l
    elif l.startswith("- ") and sec in ("HARD RULES (NEVER BREAK): EVERY BATTLE:", "UNIT TYPES AND MATCHUPS:",
                                        "WHAT THE ENGINE DOES BY ITSELF (FIELD BATTLES):", "MORALE AND THE GENERAL:"):
        keep.append(l)
miss = [l[:50] for l in keep if l not in f_on and not l.startswith("- escort:")]
check("9 hard rules, unit types, morale and the engine's own rules stay word for word (the escort rule reworded)",
      keep and not miss and "- The escort (you ask for it with a threat of his riders on your general)" in f_on, miss)
check("10 INSTRUCTIONS in group words; the withdraw directive note becomes the group note",
      "groups with their real strength" in f_on and "every unit with\nits real stats" not in f_on
      and GPR.WD_NOTE in f_on and RW.PROMPT_NOTE not in f_on)
check("11 level hard asks for a complete start plan with group orders",
      "give a complete start plan with group orders;" in on["field_hard"])
check("12 siege defence, siege attack and settlement prompts stay unchanged with ADV7_ON on (ADV7s later)",
      on["siege_def"] == GOLD["siege_def"] and on["siege_att"] == GOLD["siege_att"]
      and on["settlement"] == GOLD["settlement"])
check("13 an ambush battle gets the group prompt and keeps its ambush strategy lines",
      "YOUR ANSWER (GROUP ORDERS):" in on["ambush"] and all(l in on["ambush"] for l in GOLD["ambush"].split("\n")
                                                              if l.startswith("- ") and l not in GOLD["field_normal"]))
print("    prompt size field normal: %d -> %d characters (about %d -> %d tokens)" % (
    len(f_old), len(f_on), len(f_old) // 4, len(f_on) // 4))
check("14 the group prompt is smaller than the per-unit prompt", len(f_on) < len(f_old), (len(f_old), len(f_on)))
tac = GD.schema_tac()
sch = SP.schema(tac)
ex = [json.loads(m) for m in re.findall(r"^- Answer: (\{.*\})$", f_on, re.M)]
check("15 every example answer the group prompt shows validates against the group schema (%d)" % len(ex),
      len(ex) == 4 and all(jsonschema.Draft7Validator(sch).is_valid(a) for a in ex))
here = os.path.dirname(os.path.abspath(SP.__file__))
cut = GPR.adapt_prompt("INTRO\n\nSOMETHING:\n- a line\n", {"kind": "field"}, here)
check("16 robust: a text without the old sections gets the group files at the end",
      cut.startswith("INTRO\n\nSOMETHING:\n- a line") and "YOUR ANSWER (GROUP ORDERS):" in cut
      and "ORDERS THAT WORK:" in cut)
check("17 the old prompt files stay as they are (their sections still there for the switch off)",
      "## Your answer" in open(os.path.join(here, "rules_common.md"), encoding="utf-8").read()
      and "## Pairings: opposite" in open(os.path.join(here, "strategy_field.md"), encoding="utf-8").read())
check("18 the new files send only '- ' lines and '## ' titles (prompt_lines)",
      titles("\n".join(SP.prompt_lines(os.path.join(here, "rules_groups.md")))) ==
      ["YOUR ANSWER (GROUP ORDERS):", "HOW YOU SEE THE BATTLE (GROUPS):"])


buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    probs = PRR.main([])
check("19 every decided rule that concerns Claude is in every group prompt variant (twai_promptrules, PROMPT3)",
      probs == 0, [l for l in buf.getvalue().split("\n") if l.startswith("PROBLEM")][:6])


class FakeBackend:
    model, exe, usage, tokens = "sonnet", "/nonexistent/claude", None, None

    def __init__(self):
        self.system_prompt = "old"

    def start(self):
        pass

    def stop(self):
        pass


be = FakeBackend()
logs = []
cmd = G2.Commander(be, GD.schema_tac().db, tempfile.mkdtemp(), logs.append, G2.NullDiag())
cmd.level = "normal"
cmd.tac.battle = {"kind": "field", "ai": "attacker", "text": "x"}
cmd.setup_done = True
cmd.setup_s()
check("20 Commander.setup_s with ADV7_ON on: group prompt and group schema reach the backend",
      "YOUR ANSWER (GROUP ORDERS):" in be.system_prompt and "orders" in be.schema["properties"]
      and "roles" not in be.schema["properties"])
GO.ADV7_ON = False
cmd.setup_s()
check("21 ... and with the switch off the old prompt and schema (byte identical to the golden ones)",
      "YOUR ANSWER:" in be.system_prompt and "roles" in be.schema["properties"]
      and be.system_prompt == GOLD["field_normal"])

print("\nRESULT: %s" % ("OK (0)" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
