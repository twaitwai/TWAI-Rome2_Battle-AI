"""test_twai_spieltest4.py - checks after game test 4 (2026-11-05 10:39, Rome against Epirus).
A1.3 Principes was relieved at 10:44 and stayed in the retreat to recover until the battle ended. Whenever a
directive from Claude ran out, the unit walked back again (owner: "it walks in the wrong direction right in the
middle of it"). Start: python test_twai_spieltest4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_tactics as T
T.CLAUDE_OBJECTIVES = False   # Z13z7: this test checks the old ask pace and directive lengths
T.FRONT_FOLLOW = False        # Z13z10: the old retreat point behind the anchor is checked here (test_twai_z13z10.py: the new)
T.GENERAL_ONLY_ROUTING = False   # Z13z6 (owner rule: only into fleeing units) off here: the old strike on skirmishers is checked
import twai_phaltruth as PHT
PHT.PH3_ON = False   # PH3 pin (owner 23.11.: phalanx stays on when running or charging): the old speed reading is checked here
PHT.PH4_ON = False   # PH4 pin (owner 23.11.: latch near his foot): the old march-off and rally guess are checked here
import twai_lineintact as LHI
import twai_pairgreedy as PGR
PGR.PG1_ON = False   # PG1 pin (owner 23.11.: line 1 paired nearest first from the 100 m fixing): the old help pairing is checked here
LHI.LH1_ON = False   # LH1 pin (owner 23.11.: the line stays intact until every enemy land unit is engaged): the old retarget and pairing are checked here

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_twai_spieltest3 as S3   # helpers unit, state, tactician (runs its checks once too)

fails = []


def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def groups_of(t, st, uid):
    t.step(st, {})
    return [g for g in (t.last_groups or []) if uid in g.get("units", [])]


def lage(tick, a13=(213, 331)):
    return [S3.unit("A1.1", 241, 200, 75), S3.unit("A1.2", 166, 339, 150), S3.unit("A1.3", a13[0], a13[1], 138),
            S3.unit("A1.4", 237, 336, 147), S3.unit("E1.2", 205, 345, 120, bearing=180.0),
            S3.unit("E1.3", 300, 420, 200, bearing=180.0)]


print("\n--- game test 4 ---")
# 1. Retreat running: the unit gets a retreat group to the rear
t = S3.tactician()
t.retreating = {"A1.3": 1000}
st = S3.state(lage(1005), 1005)
t.step(st, {})
g = [x for x in t.last_groups if "A1.3" in x["units"]]
check("retreat: one group to the rear", len(g) == 1 and g[0]["name"].startswith("Retreat") and g[0]["to"][1] < 250, g)

# 2. Claude gives a directive: the retreat ends, only Claude's group is left
st = S3.state(lage(1010), 1010)
t.set_directives([{"unit": "A1.3", "action": "attack", "target": "E1.3", "seconds": 30}], st)
t.step(st, {})
g = [x for x in t.last_groups if "A1.3" in x["units"]]
check("directive ends the retreat", "A1.3" not in t.retreating and t.roles["A1.3"] == "line2", t.retreating)
check("no double group (before: warning E501)", len(g) == 1 and g[0]["name"].startswith("Claude"), g)

# 3. The directive runs out: the unit does NOT walk back to the rally point again
st = S3.state(lage(1010 + T.DIRECTIVE_MAX_S + 15), 1010 + T.DIRECTIVE_MAX_S + 15)
t.step(st, {})
g = [x for x in t.last_groups if "A1.3" in x["units"]]
check("no retreat after it ran out", not any(x["name"].startswith("Retreat") for x in g), g)

# 4. Without a directive the unit never arrives (stuck): the retreat ends after RETREAT_MAX_S
t = S3.tactician()
t.retreating = {"A1.3": 2000}
for k in range(0, T.RETREAT_MAX_S + 3):
    st = S3.state(lage(2000 + k), 2000 + k)
    t.step(st, {})
check("retreat ends after %d s at the latest" % T.RETREAT_MAX_S, "A1.3" not in t.retreating, t.retreating)

# 5. arrived: ends as before
t = S3.tactician()
t.retreating = {"A1.3": 3000}
back = t.retreat_point({"id": "A1.3", "x": 213.0, "z": 331.0})
st = S3.state(lage(3030, a13=back), 3030)
t.step(st, {})
check("retreat ends at the rally point", "A1.3" not in t.retreating, (back, t.retreating))

print("RESULT 4: " + ("OK" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails or S3.fails else 0)
