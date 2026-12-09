"""test_twai_lv3a.py - LV3a: parser of Claude's field plan briefings into a test corpus (twai_dev/tools/lv3_situations.py).
Checks the owner's model battle 20261124_190959 (start plan and a review), the field battle filter and the corpus file
twai_dev/tests/testdata/lv3_situations.json. Start: python twai_dev\\tests\\test_twai_lv3a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import lv3_situations as LV

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "testdata", "lv3_situations.json")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


records, stats = LV.build()
gold = [r for r in records if r["session"] == LV.GOLD_SESSION]
p1 = next((r for r in gold if r["plan"] == 1), None)
p3 = next((r for r in gold if r["plan"] == 3), None)
sd = (p1 or {}).get("start_data") or {}
mt = (sd.get("matchup") or {}).get("table") or {}

check("gold session parsed with 6 records, all marked gold", len(gold) == 6 and all(r["gold"] for r in gold),
      [(r["plan"], r["gold"]) for r in gold])
check("plan 1 is a start plan, side attack, phase form",
      p1 is not None and p1["kind"] == "start" and p1["side"] == "attack" and p1["phase"] == "form",
      p1 and (p1["kind"], p1["side"], p1["phase"]))
check("5 own and 4 enemy units", p1 and len(p1["own_units"]) == 5 and len(p1["enemy_units"]) == 4)
a5 = next((u for u in (p1 or {}).get("own_units", []) if u["id"] == "A1.5"), {})
check("A1.5 missile_cav 75 men at (-31,-193) javelin 85 m ammo 375",
      a5.get("class") == "missile_cav" and a5.get("men") == 75 and a5.get("pos") == [-31, -193]
      and a5.get("missile") == {"weapon": "javelin", "range": 85, "ammo": 375, "acc": 25}, a5)
check("A1.5 role hammer_left, state ready break 5, stats Att 11",
      a5.get("role") == "hammer_left" and (a5.get("state") or {}).get("break") == 5
      and (a5.get("stats") or {}).get("Att") == 11, a5)
e1 = next((u for u in (p1 or {}).get("enemy_units", []) if u["id"] == "E1.1"), {})
check("E1.1 is the player's general, moving brg 184", e1.get("player_general") is True
      and (e1.get("motion") or {}).get("brg") == 184, e1)
eg = sd.get("enemy_general") or {}
check("enemy general E1.1 shock_cav 75 men", eg.get("unit") == "E1.1" and eg.get("class") == "shock_cav"
      and eg.get("men") == 75, eg)
check("enemy facing: all four face you", sd.get("enemy_facing") == {k: "faces you" for k in
                                                                  ("E1.1", "E1.2", "E1.3", "E1.4")}, sd.get("enemy_facing"))
check("matchup columns E1.3 E1.4 E1.2 E1.1", (sd.get("matchup") or {}).get("columns") == ["E1.3", "E1.4", "E1.2", "E1.1"])
check("matchup A1.2 vs E1.2 loses, catch y", mt.get("A1.2", {}).get("E1.2") == {"result": "loses", "catch": "y"})
check("matchup A1.2 vs E1.3 even, catch n", mt.get("A1.2", {}).get("E1.3") == {"result": "even", "catch": "n"})
check("matchup A1.1 vs E1.3 never, catch y", mt.get("A1.1", {}).get("E1.3") == {"result": "never", "catch": "y"})
check("matchup has 5 rows of 4 cells", len(mt) == 5 and all(len(v) == 4 for v in mt.values()), mt)
ln = sd.get("lines") or {}
check("lines yours A1.5 -34 first, A1.1 +7 49 m back, A1.4 +26 last",
      ln.get("yours", [{}])[0] == {"unit": "A1.5", "offset": -34}
      and {"unit": "A1.1", "offset": 7, "back": 49} in ln.get("yours", [])
      and ln.get("yours", [{}])[-1] == {"unit": "A1.4", "offset": 26}, ln.get("yours"))
check("lines his E1.3 -41 first, E1.1 +39 last", ln.get("his", [{}])[0] == {"unit": "E1.3", "offset": -41}
      and ln.get("his", [{}])[-1] == {"unit": "E1.1", "offset": 39}, ln.get("his"))
dp = sd.get("default_plan") or {}
check("default plan A1.5=hammer_left, hammer_side both, posture attack",
      dp.get("roles", {}).get("A1.5") == "hammer_left" and dp.get("hammer_side") == "both"
      and dp.get("posture") == "attack", dp)
fo = sd.get("forces") or {}
check("forces spears yours 450 men power 2632", fo.get("spears_and_pikes", {}).get("yours") ==
      {"men": 450, "power": 2632}, fo)
ans = (p1 or {}).get("answer") or {}
check("answer kept unchanged: escort A1.4, hammer_side left", ans.get("escort") == "A1.4"
      and ans.get("hammer_side") == "left", ans.get("escort"))
check("review plan 3: why has 2 entries, state CRITICAL 63:37",
      p3 is not None and p3["kind"] == "review" and len(p3["why"]) == 2
      and (p3["battle_state"] or {}).get("label") == "CRITICAL" and p3["battle_state"].get("balance") == [63, 37],
      p3 and p3["battle_state"])
check("review plan 3: inherits side attack, has plan tasks and current plan, no start data",
      p3 and p3["side"] == "attack" and "A1.3" in (p3["plan_tasks"] or {}) and p3["current_plan"]
      and p3["start_data"] is None)
check("filter: siege and sally out lines are not field battles",
      not LV.is_field("BATTLE TYPE SIEGE: you defend the city, the player attacks.")
      and not LV.is_field("BATTLE TYPE FIELD (sally out: campaign said settlement, battlefield is open ground); you attack")
      and LV.is_field("BATTLE TYPE FIELD BATTLE: you defend, the player attacks."))
check("no kept record has a non field battle type", all(LV.is_field(r["battle_type"]) for r in records)
      and stats["skipped"] > 0, stats["skipped"])
hard = [n for n in stats["problem_notes"] if "start data block missing" not in n]   # 07.12.: old records lack newer blocks
check("parse problems 0 (missing blocks of old records aside)", not hard, hard)
corpus = None
try:
    with open(CORPUS, encoding="utf-8") as fh:
        corpus = json.load(fh)
except (OSError, ValueError) as e:
    check("corpus file loads", False, e)
if corpus is not None:
    # RT1 30.11.: the corpus is a snapshot of the session folders at its build time; every later game test adds a
    # session to twai_dev/sessions. So it is compared with the live records of its own sessions (record by record,
    # stricter than the old count), and newer sessions are only reported (rebuild: python twai_dev\tools\lv3_situations.py).
    sess = {r.get("session") for r in corpus}
    same = [r for r in records if r["session"] in sess]
    newer = sorted({r["session"] for r in records} - sess)
    check("corpus file loads with the same records of its sessions, no briefing or terrain",
          json.dumps(corpus, sort_keys=True) == json.dumps(same, sort_keys=True)
          and all("briefing" not in r for r in corpus) and "TERRAIN" not in json.dumps(corpus),
          (len(corpus), len(same), len(records)))
    if newer:
        print("NOTE  sessions newer than the corpus (not in it): %s (%d records)" % (
            ", ".join(newer), sum(1 for r in records if r["session"] in newer)))
    check("robust: a broken briefing gives None blocks, no crash",
          LV.parse_briefing("garbage\nOWN UNITS:\nA1.1 x", LV.Problems(), "t")["start_data"] is None)

print("%d checks failed" % len(fails) if fails else "ALL PASS")
raise SystemExit(len(fails))
