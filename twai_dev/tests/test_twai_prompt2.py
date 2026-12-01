"""test_twai_prompt2.py - PROMPT2: owner rules of 23.11. in the field prompt (closed line, elephants with backup,
turn and fight, riders vs riders). Checks the built prompt per level, the size limit and the Answer examples.
PROMPT3 (owner 25.11.): limit 40,000 characters for every built prompt variant, each opens with the HARD RULES blocks."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import re

import twai_promptrules as PR   # PROMPT3: every built prompt variant (twai_dev/tools)
import twai_startplan as SP

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
LIMIT = 40000   # owner 25.11. (was about 34,000, owner 22.11.)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


FIELD = {"kind": "field", "ai": "attacker"}
KEYS = ["line 1 stays closed until every enemy land unit is engaged",
        "a baiting enemy that backs off is not followed",
        "Elephants never attack alone: a melee unit goes with them",
        "never to a free enemy nobody will engage soon",
        "caught by a faster pursuer turns and fights",
        "Riders never break off from enemy riders as fast or faster",
        "Routes go round enemies, never through them"]

prompts = {lv: SP.build_system_prompt(lv, FIELD, MOD_CODE)[0] for lv in ("easy", "normal", "hard")}
for lv, p in prompts.items():
    missing = [k for k in KEYS if k not in p]
    check("%s: all new rules present" % lv, not missing, missing)
    check("%s: under limit %d" % (lv, LIMIT), len(p) < LIMIT, len(p))
for k in KEYS:
    check("hard contains: " + k[:40], k in prompts["hard"])
check("rules_common: elephants never alone", "never alone (a melee unit goes with them)" in prompts["hard"])

src = open(os.path.join(MOD_CODE, "strategy_field.md"), encoding="ascii").read()
answers = re.findall(r"- Answer: (\{.*\})", src)
check("three Answer examples", len(answers) == 3, len(answers))
ok = True
for a in answers:
    try:
        json.loads(a)
    except ValueError as e:
        ok = False
        print("  bad json:", e)
check("Answer examples parse", ok)
raw = open(os.path.join(MOD_CODE, "strategy_field.md"), "rb").read()
check("strategy_field.md keeps LF endings", b"\r\n" not in raw)
raw = open(os.path.join(MOD_CODE, "rules_common.md"), "rb").read()
check("rules_common.md keeps one line ending (all CRLF or all LF; git stores LF)",
      raw.count(b"\r\n") in (0, raw.count(b"\n")))

siege = SP.build_system_prompt("hard", {"kind": "siege", "ai": "attacker"}, MOD_CODE)
check("siege prompt has no field line rule", KEYS[0] not in siege[0] and "strategy_field.md" not in siege[1], siege[1])

variants = PR.prompts()
over = {v: len(t) for v, t in variants.items() if len(t) >= LIMIT}
check("PROMPT3: all %d prompt variants under %d" % (len(variants), LIMIT), not over, over)
nohard = [v for v, t in variants.items() if not PR.starts_hard(t)]
check("PROMPT3: every variant opens rules and advice with the HARD RULES blocks", not nohard, nohard)

print("PROMPT2: %d failures" % len(fails))
raise SystemExit(len(fails))
