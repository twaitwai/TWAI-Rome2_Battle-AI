"""test_twai_ga2.py - GA2: a first "does not support this special ability" answer of the game switches that general
ability key off for the rest of the battle and drops it from Claude's ability list (twai_genabil.py, GenAbil.report).
Game test G-FX23 (session 20261122_231325, battle 2): com_war_cry_group and com_war_cry refused with that text
(twai_log.txt), the briefing still offered war_cry and Claude ordered it. Start: python test_twai_ga2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_genabil as GA
GA.GA3_ON = False   # GA3 (07.12.) gives a first 'not supported' refusal one retry after 60 s; this test pins the GA2 immediate drop
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


KEYS = ("com_inspire_unit", "com_rally", "com_war_cry", "com_war_cry_group")   # battle 2: GL514
# the two bridge lines of battle 2 (twai_log.txt 728 and 759)
LINE_GROUP = ("23:42:52 [battle4f] order A1.1,ability,com_war_cry_group: ability failed: [string "
              "\"twai/twai_battle4f.lua\"]:888: calling 'perform_special_ability' on bad self (error: unit '1' does not "
              "support this special ability)")
LINE_CRY = LINE_GROUP.replace("com_war_cry_group", "com_war_cry").replace("23:42:52", "23:43:40")


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.gabil.avail = {k: "test" for k in KEYS}
    t.gabil.known = True
    t.gabil.probe = set()
    return t


def sent(ga, key, tick):
    ga.used[key] = ga.used.get(key, 0) + 1
    ga.last[key] = tick


print("--- 1. battle 2: the improved war cry refused")
logs = []
t = tactician(logs)
ga = t.gabil
check("1a: before: war_cry in Claude's ability names, Improved War Cry in the briefing line",
      "war_cry" in SP.ability_names(t) and "Improved War Cry ready" in ga.status_text(100), ga.status_text(100))
sent(ga, "com_war_cry_group", 400)
unit, key, ok, text = GA.parse_log_line(LINE_GROUP)
ga.report(unit, key, ok, text)
check("1b: the session line parses as a refusal of com_war_cry_group", (unit, key, ok) == ("A1.1", "com_war_cry_group",
                                                                                         False), (unit, key, ok))
check("1c: first refusal: key out of avail, not ready ever again (also after the 90 s retry)",
      "com_war_cry_group" not in ga.avail and not ga.ready("com_war_cry_group", 400 + 10 * GA.BAD_RETRY_S), ga.avail)
check("1d: the key is gone from the briefing line", "com_war_cry_group" not in ga.status_text(500)
      and "Improved" not in ga.status_text(500), ga.status_text(500))
check("1e: log 'GA2: com_war_cry_group refused by the game (the general does not support it): off for the rest of "
      "the battle'", any(s.startswith("GA2: com_war_cry_group refused by the game (the general does not support it): "
                                      "off for the rest of the battle") for s in logs), logs)
check("1f: the refused order is not a use", ga.used.get("com_war_cry_group") == 0, ga.used)
check("1g: war_cry is still offered (com_war_cry left), pick gives com_war_cry",
      "war_cry" in SP.ability_names(t) and ga.pick("war_cry", 500) == "com_war_cry", (SP.ability_names(t), ga.avail))

print("--- 2. the plain war cry refused too")
check("2a: Claude orders war_cry: accepted while com_war_cry is left", ga.request("war_cry", 510) is None)
ga.report(*GA.parse_log_line(LINE_CRY))
check("2b: second key refused: war_cry no longer in Claude's ability names",
      "war_cry" not in SP.ability_names(t) and SP.ability_names(t) == ["inspire", "rally"], SP.ability_names(t))
check("2c: Claude's waiting war_cry order is dropped with the last key", not ga.requests
      and any("(order war_cry dropped)" in s for s in logs), (ga.requests, logs[-1:]))
w = ga.request("war_cry", 520)
check("2d: a new war_cry order: 'the general does not have it'", w and "does not have it" in w, w)
check("2e: rally and inspire untouched", ga.ready("com_rally", 520) and ga.ready("com_inspire_unit", 520), ga.bad)
check("2f: the full briefing line lists only Inspire and Rally",
      "General abilities" in ga.status_text(520) and "War Cry" not in ga.status_text(520)
      and "com_war_cry" not in ga.status_text(520), ga.status_text(520))

print("--- 3. other refusals, stand & fight, probes, switch off")
logs = []
t = tactician(logs)
ga = t.gabil
sent(ga, "com_rally", 100)
ga.report("A1.1", "com_rally", False, "ability failed: invalid special ability name")
check("3a: another refusal text: the old rule (key stays, retry in 90 s)",
      "com_rally" in ga.avail and ga.ready("com_rally", 100 + GA.BAD_RETRY_S + 300)
      and any("retry in 90 s" in s for s in logs) and not any(s.startswith("GA2") for s in logs), logs)
ga.report("A1.13", GA.STAND_KEY, False, "ability failed: unit '13' does not support this special ability")
check("3b: stand & fight keeps its own rule (stand_bad counts, no GA2 line)",
      ga.stand_bad == 1 and not any(s.startswith("GA2") for s in logs), logs)
ga.avail["com_rally_and_inspire"] = "probe"
ga.probe.add("com_rally_and_inspire")
ga.report("A1.1", "com_rally_and_inspire", False, "bad self (error: unit '1' does not support this special ability)")
check("3c: a probe key refused this way: out of avail and probe", "com_rally_and_inspire" not in ga.avail
      and "com_rally_and_inspire" not in ga.probe)
ga.report("A1.1", "com_inspire_unit", True)
check("3d: an accepted order changes nothing", "com_inspire_unit" in ga.avail and "com_inspire_unit" in ga.confirmed)
GA.GA2_ON = False
logs = []
t = tactician(logs)
ga = t.gabil
sent(ga, "com_war_cry_group", 400)
ga.report(*GA.parse_log_line(LINE_GROUP))
GA.GA2_ON = True
check("3e: switch off: the old rule (key stays offered, retry in 90 s, no GA2 line)",
      "com_war_cry_group" in ga.avail and "Improved War Cry" in ga.status_text(400)
      and ga.ready("com_war_cry_group", 400 + GA.BAD_RETRY_S + 300) and not any(s.startswith("GA2") for s in logs)
      and any("retry in 90 s" in s for s in logs), logs)
check("3f: switch on by default", GA.GA2_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
