"""test_twai_prompt3.py - PROMPT3 (owner 25.11.): prompt limit 40,000 characters, a HARD RULES block at the top of every
prompt file and every decided or built owner rule of the karte that concerns Claude's answer in its prompt variants
(twai_dev/tools/twai_promptrules.py). Also the two small engine parts: a prompt line is sent once (both siege files)
and the escort check of twai_startplan.apply (never cavalry, pikes or hoplites). Switch twai_startplan.PROMPT3_ON."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os

import twai_promptrules as PR
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
FILES = ["rules_common.md", "strategy_field.md", "strategy_ambush.md", "strategy_settlement.md",
         "strategy_siege_def.md", "strategy_siege_att.md", "strategy_naval.md"]
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


print("--- 1. karte rules and the tool tables")
rules = PR.karte_rules()
rel = PR.relevant(rules)
texts = PR.prompts()
problems, rows = PR.report(rules=rules, texts=texts)
check("karte read: at least 150 owner rules, at least 120 decided or built", len(rules) >= 150 and len(rel) >= 120,
      (len(rules), len(rel)))
check("every decided or built rule is classified (concerns Claude or not, with a reason)",
      not [p for p in problems if p.startswith("unclassified")], [p for p in problems if p.startswith("unclassified")])
check("the tables name only ids the karte knows, and no id in both tables",
      not [p for p in problems if p.startswith("table names")] and not set(PR.CLAUDE) & set(PR.NOT_CLAUDE),
      ([p for p in problems if p.startswith("table names")], set(PR.CLAUDE) & set(PR.NOT_CLAUDE)))
miss = [p for p in problems if p.startswith("missing")]
check("every decided or built rule that concerns Claude is in every variant of its battle kinds (%d rules)" % len(rows),
      not miss and len(rows) >= 80, miss[:8])
check("the prompts cite no rule id the karte does not know", not [p for p in problems if "unknown id" in p],
      [p for p in problems if "unknown id" in p])

print("--- 2. sizes and the HARD RULES blocks")
sizes = {v: len(t) for v, t in texts.items()}
check("20 variants built (field attack and defend, sieges, settlement, village, ambush, naval; normal and hard)",
      len(texts) == 20 and min(sizes.values()) > 10000, sizes)
check("no variant at or over 40,000 characters (owner 25.11.)", max(sizes.values()) < 40000 and PR.LIMIT == 40000,
      {v: n for v, n in sizes.items() if n >= 39000})
check("every variant opens the game rules and the tactical advice with a HARD RULES block",
      all(PR.starts_hard(t) for t in texts.values()), [v for v, t in texts.items() if not PR.starts_hard(t)])
check("every prompt file sends its HARD RULES block first", all(PR.file_starts_hard(f) for f in FILES),
      [f for f in FILES if not PR.file_starts_hard(f)])
blocks = {}
for f in FILES:
    ls = SP.prompt_lines(os.path.join(MOD_CODE, f))
    i = next(k for k, l in enumerate(ls) if l.startswith(PR.HARD_TITLE))
    j = next((k for k in range(i + 1, len(ls)) if ls[k] and not ls[k].startswith("- ")), len(ls))
    blocks[f] = [l for l in ls[i + 1:j] if l.startswith("- ")]
check("HARD RULES blocks are short: 1 to 9 lines per file, each line under 750 characters",
      all(1 <= len(b) <= 9 and max(len(l) for l in b) < 750 for b in blocks.values()),
      {f: (len(b), max(len(l) for l in b) if b else 0) for f, b in blocks.items()})

print("--- 3. owner rules named in the brief")
field, sdef, satt = texts["field attack hard"], texts["siege defend hard"], texts["siege attack hard"]
check("pike front (spears.5), block (spears.15), one per side (common.9, common.11) in every land variant",
      all(all(PR.mentions(t, r) for r in ("spears.5", "spears.15", "common.9", "common.11"))
          for v, t in texts.items() if not v.startswith("naval")))
check("javelin riders hunt his general (cavalry.19) and the escort rule in field prompts, not in siege prompts",
      PR.mentions(field, "cavalry.19") and PR.mentions(field, "cavalry.9") and not PR.mentions(sdef, "cavalry.19"))
check("siege defence has city.3 to city.7, siege attack city.11, village settlement.5 and common.10, field river.1 to 10",
      all(PR.mentions(sdef, "city.%d" % k) for k in range(3, 8)) and PR.mentions(satt, "city.11")
      and PR.mentions(texts["village hard"], "settlement.5") and PR.mentions(texts["village hard"], "common.10")
      and all(PR.mentions(field, "river.%d" % k) for k in range(1, 11)))
check("mentions(): an id matches only as a whole id (city.1 is not city.11), a key phrase counts",
      not PR.mentions("see city.11", "city.1") and PR.mentions("see city.1, then", "city.1")
      and PR.mentions("X camels are cavalry too", "cavalry.1"))

print("--- 4. a line is sent once (both siege files, switch PROMPT3_ON)")
both = texts["siege side unknown hard"]
dup = [l for l in set(both.split("\n")) if l.startswith("- ") and both.split("\n").count(l) > 1]
SP.PROMPT3_ON = False
try:
    both_off = SP.build_system_prompt("hard", {"kind": "siege", "ai": None}, MOD_CODE)[0]
finally:
    SP.PROMPT3_ON = True
check("siege with an unknown side: no '- ' line twice; switch off: the shared lines come twice again",
      not dup and len(both_off) > len(both) + 2000, (dup[:3], len(both), len(both_off)))

print("--- 5. escort check in twai_startplan.apply")
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.STARTPLAN_ON = True
TYPES = {"A1.1": ("inv_roman_Senator_Guard", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("inv_syracusan_levy_spearmen", "inf")}
START = {"A1.1": (7, -260), "A1.2": (-7, -195), "A1.3": (14, -218), "A1.4": (29, -197), "A1.5": (-31, -196),
         "E1.1": (99, 240), "E1.2": (71, 237), "E1.3": (36, 240)}


def scene():
    us = []
    for uid, (x, z) in START.items():
        typ, kind = TYPES[uid]
        us.append({"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
                   "bearing": 180.0 if uid[0] == "E" else 0.0, "men": DB.get(typ).get("men") or 150,
                   "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
                   "width": 30.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
                   "spear": False, "alt": None, "ability": None})
    return {"tick": 11, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def plan_with(escort):
    t = T.Tactician(DB, log=None)
    t.battle = {"kind": "field", "ai": "attacker", "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
    st = scene()
    with contextlib.redirect_stdout(io.StringIO()):
        t.set_plan(None, st)
        w = t.set_plan({"intent": "x", "keep_plan": False, "posture": "attack", "anchor": [0, -100], "face": [50, 240],
                        "roles": [{"unit": "A1.1", "role": "general"}, {"unit": "A1.2", "role": "line2"},
                                  {"unit": "A1.3", "role": "line1"}, {"unit": "A1.4", "role": "line2"},
                                  {"unit": "A1.5", "role": "reserve"}],
                        "opposite": [], "escort": escort, "focus": ["E1.1"], "general_hunt": "none"}, st)
    return SP.state(t)["escort"], [x for x in w if "escort" in x]


esc, w = plan_with("A1.5")
check("a cavalry escort (A1.5) is discarded with a warning", esc is None and any("never cavalry" in x for x in w),
      (esc, w))
esc, w = plan_with("A1.2")
check("a hoplite escort (A1.2 Pedites Extraordinarii, spear phalanx) is discarded", esc is None and w, (esc, w))
esc, w = plan_with("A1.4")
SP.PROMPT3_ON = False
try:
    esc_off, w_off = plan_with("A1.5")
finally:
    SP.PROMPT3_ON = True
check("a plain foot escort (A1.4) stays; switch off: the cavalry escort stays as before",
      esc == "A1.4" and not w and esc_off == "A1.5" and not w_off, (esc, w, esc_off, w_off))

print("--- 6. the tool as a script")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = PR.main([])
check("twai_promptrules.py: exit code 0 and the summary line", rc == 0 and "0 problems" in out.getvalue(),
      out.getvalue()[-400:])

print("PROMPT3: %d failures" % len(fails))
raise SystemExit(len(fails))
