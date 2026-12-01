"""test_twai_adv7c.py - ADV7c: the group answer (twai_grouporder.py): schema, expansion into today's plan dict, CMD2
input as hints, the must flag on the old executing path, ADV2 / ADV45 skip for must units, hide through FD1, anchor
refused, switch off = the old schema byte for byte (adv7_golden.json). Scene 1 of the IV3 runner (twai_scene) at level
easy, full steps. Start: python twai_dev\\tests\\test_twai_adv7c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import re

import jsonschema

import adv7_golden as GD   # twai_scene first: the temp game folder
import twai_exec as X
import twai_advhint as ADH
import twai_advlock as AL
import twai_forestdet as FD
import twai_groupbrief as GB
import twai_grouporder as GO
import twai_plantask as PT
import twai_startplan as SP
import twai_terraintac as TT

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def steps(cmd, n):
    st, seq = None, 7000
    for _ in range(n):
        cmd.sim.step()
        st = X.parse_state(cmd.sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            cmd.sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return st


def scene(ticks=20):
    """Scene 1 at level easy after `ticks`, with one review briefing (the ask Claude answers)."""
    cmd, st = GD.scene_commander(ticks=ticks)
    cmd.tac.briefing(st, ["Review (about every 4 minutes)"], None, None, full=False)
    return cmd, cmd.tac, st


def own_groups(tac):
    return tac._adv7a["groups"][tac._adv7b["ask"]]["result"]["own"]


def foe_groups(tac):
    return tac._adv7a["groups"][tac._adv7b["ask"]]["result"]["foe"]


EXAMPLES = [json.loads(m) for m in re.findall(r"- Answer: (\{.*\})", open(os.path.join(
    _twaipath.MOD_CODE, "strategy_field_groups.md"), encoding="utf-8").read())]

print("--- 1. switch off: the old schema byte for byte, no expansion")
GO.ADV7_ON = False
check("1 schema with ADV7_ON off equals the golden schema of the per-unit interface (01.12.)",
      GD.schema_text() == GD.load()["schema"], GD.REGEN)
plan = {"intent": "x", "keep_plan": True, "orders": [{"group": "left_wing", "do": "attack", "target": "foe_left"}]}
tac0 = GD.schema_tac()
check("2 off: expand leaves a group answer untouched, schema(tac, s) returns s itself, no _adv7c state",
      GO.expand(tac0, plan, {"tick": 1, "units": [], "by_id": {}}) == [] and "directives" not in plan
      and GO.schema(tac0, {"a": 1}) == {"a": 1} and "_adv7c" not in tac0.__dict__)

print("--- 2. switch on: the group schema")
GO.ADV7_ON = True
s = SP.schema(GD.schema_tac())
p = s["properties"]
check("3 on: group schema fields, additionalProperties false, no old per-unit fields, no anyOf",
      set(p) == {"intent", "keep_plan", "posture", "general_hunt", "hammer_side", "min_reserve", "orders", "priorities",
                 "threats", "terrain", "abilities"} and s["additionalProperties"] is False
      and p["orders"]["items"]["additionalProperties"] is False and "anyOf" not in json.dumps(s)
      and p["abilities"]["items"]["enum"] == ["inspire", "rally"], sorted(p))
bad = [i for i, a in enumerate(EXAMPLES) if not jsonschema.Draft7Validator(s).is_valid(a)]
check("4 the %d example answers of strategy_field_groups.md validate against the schema" % len(EXAMPLES),
      len(EXAMPLES) == 4 and not bad, bad)
check("5 an old per-unit answer (strategy_field.md example 1 with roles, opposite, tasks) fails the group schema",
      not jsonschema.Draft7Validator(s).is_valid(json.loads(re.search(r"- Answer: (\{.*\})", open(os.path.join(
          _twaipath.MOD_CODE, "strategy_field.md"), encoding="utf-8").read()).group(1))))
ts = GD.schema_tac()
ts.battle = {"kind": "siege", "ai": "defender", "text": "x"}
GO.ADV7_ON = False
s_off = json.dumps(SP.schema(ts), sort_keys=True)
GO.ADV7_ON = True
check("6 a siege keeps the per-unit schema with ADV7_ON on (ADV7s later)", json.dumps(SP.schema(ts), sort_keys=True) == s_off)

print("--- 3. expansion: a new group plan (keep_plan false)")
cmd, tac, st = scene()
own, foe = own_groups(tac), foe_groups(tac)
esc0 = tac.sp.get("escort")
ans = {"intent": "left wing breaks his left", "keep_plan": False, "posture": "attack",
       "orders": [{"group": "left_wing", "do": "attack", "target": "foe_left"}], "priorities": ["foe_missiles"]}
warn = tac.set_plan(ans, st)
pairs = dict((d["unit"], d["enemy"]) for d in ans["opposite"])
check("7 the plan dict gets opposite from the group pair (deployed order), focus = priorities then the target group",
      own.get("left_wing") == ["A1.2"] and pairs.get("A1.2") in foe["foe_left"]
      and ans["focus"][:len(foe["foe_missiles"])] == foe["foe_missiles"] and set(foe["foe_left"]) <= set(ans["focus"])
      and tac.sp["opposite"].get("A1.2") == pairs.get("A1.2"), (own, ans.get("opposite"), ans.get("focus"), warn))
check("8 the escort and the hunt of the running plan survive a group start answer (SP.apply sets all four)",
      esc0 == "A1.4" and tac.sp.get("escort") == esc0 and ans["general_hunt"] == tac.sp["hunt"]
      and tac.roles.get("A1.4") in ("line2", "reserve"), (esc0, tac.sp.get("escort"), tac.sp.get("hunt")))
check("9 log 'ADV7c: answer new plan' names the order and the focus",
      any(l.startswith("ADV7c: answer new plan") and "left_wing attack foe_left" in l for l in cmd.logs))

print("--- 4. full step: a hint moves CMD2's main sector (5 s hysteresis)")
cmd, tac, st = scene()
steps(cmd, 15)
ctrl = [((tac.board or {}).get("goal") or {}).get("main")]
for _ in range(5):
    steps(cmd, 1)
    ctrl.append(((tac.board or {}).get("goal") or {}).get("main"))
check("10 control: without an order the engine's main sector is not left", "left" not in ctrl, ctrl)
cmd, tac, st = scene()
tac.set_plan({"intent": "left wing attacks", "keep_plan": True,
              "orders": [{"group": "left_wing", "do": "attack", "target": "foe_left"}]}, st)
steps(cmd, 3)
early = ((tac.board or {}).get("goal") or {}).get("main")
steps(cmd, 15)
g = (tac.board or {}).get("goal") or {}
check("11 'left_wing attack foe_left': CMD2 main left, task break there, after the hysteresis (not at once)",
      g.get("main") == "left" and g["sectors"]["left"] == "break" and early != "left"
      and any(l.startswith("CMD2: goal") and "main left" in l and "ADV7c: Claude main left" in l for l in cmd.logs),
      (early, g.get("main"), g.get("sectors")))
check("12 the order's status for the review: hint applied", GO.status(tac, "left_wing") == "attack foe_left: hint applied",
      GO.status(tac, "left_wing"))
g2 = GO.cmd2(tac, st, tac.board, "save the army", "battle lost", None, "no main effort")
check("13 hints never act under 'save the army' (no main, the order waits)",
      g2["main"] is None and "waits" in GO.status(tac, "left_wing"), (g2["main"], GO.status(tac, "left_wing")))
tac.set_plan({"intent": "x", "keep_plan": True, "orders": [{"group": "right_wing", "do": "refuse"},
                                                            {"group": "cavalry_right", "do": "attack",
                                                             "target": "foe_missiles"}]}, st)
g3 = GO.cmd2(tac, st, tac.board, "attack", "posture attack", None, "no main effort")
sec_r = GO.sector(tac, st, own_groups(tac)["right_wing"])
check("14 refuse = sector task hold, shown as not yet executed before contact (ADV7w); cavalry attack = hammer <sector>",
      g3["sectors"][sec_r] == "hold" and "not yet executed" in GO.status(tac, "right_wing")
      and g3["formations"]["cavalry"].startswith("hammer ") and GO.status(tac, "cavalry_right").endswith("hint applied"),
      (g3["sectors"], g3["formations"], GO.status(tac, "right_wing"), GO.status(tac, "cavalry_right")))

print("--- 5. must: the old executing path, at most 2, ADV2 / ADV45 skip")
cmd, tac, st = scene()
w = tac.set_plan({"intent": "now", "keep_plan": True, "orders": [
    {"group": "left_wing", "do": "attack", "target": "foe_left", "must": True, "seconds": 45},
    {"group": "cavalry_left", "do": "attack", "target": "foe_missiles", "must": True},
    {"group": "centre", "do": "hold", "must": True}]}, st)
t = PT.state(tac)["tasks"].get("A1.2") or {}
check("15 must line attack = a PT1 attack task (group True, 'Plan:' path) on the pair, 45 s",
      t.get("kind") == "attack" and t.get("group") is True and t.get("target") in foe_groups(tac)["foe_left"]
      and t.get("until") == st["tick"] + 45, t)
check("16 must cavalry attack = a directive attack per member (the 'Claude:' path)",
      "A1.7" in tac.directives and tac.directives["A1.7"][0].get("action") == "attack", list(tac.directives))
s17 = (GO.status(tac, "left_wing"), GO.status(tac, "centre"))
PT.state(tac)["tasks"]["A1.2"] = {"kind": "refused", "target": "E1.2", "group": False}   # as PT1's intake refusal
s17r = GO.status(tac, "left_wing")
check("17 at most 2 must orders per answer: the third stays a hint, with a warning; a must without a living task or "
      "directive (PT1 refused it) shows 'must not running'",
      sorted(tac._adv7c["must"]) == ["A1.2", "A1.7"] and "A1.3" not in tac.directives
      and any("at most 2 must orders" in x for x in w) and s17[0].endswith("must running")
      and s17[1] == "hold: hint waits for the engine goal (CMD2)" and "must not running" in s17r,
      (tac._adv7c["must"], w, s17, s17r))
ADH.ADV45_ON = True
by = st["by_id"]
r_must = ADH.rider(tac, st, by["A1.7"], by["E1.6"])
r_free = ADH.rider(tac, st, by["A1.8"], by["E1.6"])
ADH.ADV45_ON = False
tac.__dict__.pop("_adv45", None)
check("18 ADV45 (switched on for the check): a must rider stays on the old path, a free rider becomes a hint",
      r_must is False and r_free is True, (r_must, r_free))
lock = {"kind": "opposite", "target": "E1.3", "group": False}
check("19 ADV2: an opposite lock of a must unit stays a lock, of another unit it is a hint",
      AL.unlocked(tac, "A1.2", lock) is False and AL.unlocked(tac, "A1.5", lock) is True)

print("--- 6. hide (FD1 adapter), anchor, unknown group")
cmd, tac, st = scene()
real_ctx, real_survey = TT._ctx, TT._survey


class FakeBT:
    name, why = "fake", "test"

    def features(self):
        return True

    def crossings(self):
        return []


TT._ctx = lambda tac_: FakeBT()
TT._survey = lambda tac_, st_, bt: {"forest": [((-260.0, -120.0), 40.0, 20)], "deep water": [((260.0, 0.0), 50.0, 30)]}
try:
    tl = GB.terrain_lines(tac, st)
finally:
    TT._ctx, TT._survey = real_ctx, real_survey
FD.FD1_ON = False
tac.set_plan({"intent": "x", "keep_plan": True, "orders": [{"group": "forest", "do": "hide", "units": ["A1.7"],
                                                            "target": "F1"}]}, st)
pend = " | ".join(str(v) for v in tac._adv3["pending"].values())
check("20 hide with FD1 off: ENGINE REFUSED next briefing ('forest detachment not available')",
      "forest detachment not available" in pend and tac.roles.get("A1.7") != "ambush", pend)
FD.FD1_ON = True
role0 = tac.roles.get("A1.7")
tac.set_plan({"intent": "x", "keep_plan": True, "orders": [{"group": "forest", "do": "hide", "units": ["A1.7"],
                                                            "target": "W1"}]}, st)
check("21 hide at a place that is no forest is refused (W1 deep water)",
      any("is no forest" in str(v) for v in tac._adv3["pending"].values()) and tac.roles.get("A1.7") == role0)
tac.set_plan({"intent": "x", "keep_plan": True, "orders": [{"group": "forest", "do": "hide", "units": ["A1.7"],
                                                            "target": "F1"}]}, st)
kt = [k for k in (tac.plan.get("key_terrain") or ()) if k.get("use") == "hide"]
check("22 hide at forest F1: FD1's hint input (role ambush, key_terrain hide at the place)",
      tac.roles.get("A1.7") == "ambush" and kt and kt[0]["name"] == "F1" and (kt[0]["x"], kt[0]["z"]) == (-260.0, -120.0),
      (tac.roles.get("A1.7"), kt, tl))
steps(cmd, GO.ADV7C_HIDE_WAIT_S + 3)
check("23 FD1 does not start (no forest grid here): after the wait the role goes back and Claude hears it",
      tac.roles.get("A1.7") == role0 and not [k for k in (tac.plan.get("key_terrain") or ()) if k.get("use") == "hide"]
      and any("found no hidden way" in str(v) for v in tac._adv3["pending"].values()), (tac.roles.get("A1.7"), role0))
w = tac.set_plan({"intent": "x", "keep_plan": True, "orders": [{"group": "left_wing", "do": "anchor", "target": "F1"},
                                                                {"group": "phalanx", "do": "attack", "target": "foe_left"},
                                                                {"group": "cavalry_right", "do": "hunt", "target": "E1.1"},
                                                                {"group": "general", "do": "hold"}]}, st)
pend = " | ".join(str(v) for v in tac._adv3["pending"].values())
s24 = (GO.status(tac, "cavalry_right"), GO.status(tac, "general"))
check("24 anchor is refused (ADV7t not built); an unknown group is refused; both told via ADV3; a hunt hint is in the "
      "focus, an order without an engine input says so",
      "not built yet (ADV7t)" in pend and "no own group or unit of that name" in pend
      and s24[0].startswith("hunt E1.1: hint applied: target first in the focus") and tac.sp["focus"][:1] == ["E1.1"]
      and s24[1] == "hold: recorded, no engine input for general hold yet", (pend, s24, tac.sp.get("focus")))
cmd, tac, st = scene()
dp = tac.default_plan(st)
before = json.dumps(dp, sort_keys=True)
check("25 an old per-unit plan (the default plan) passes unchanged with ADV7_ON on",
      GO.expand(tac, dp, st) == [] and json.dumps(dp, sort_keys=True) == before and not tac.__dict__.get("_adv7c"))

GO.ADV7_ON = False
print("\nRESULT: %s" % ("OK (0)" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
