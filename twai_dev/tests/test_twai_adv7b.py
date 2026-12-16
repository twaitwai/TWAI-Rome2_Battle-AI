"""test_twai_adv7b.py - ADV7b: Claude's briefing in group form (twai_groupbrief.py). Switch off = the old start and
review briefings byte for byte (adv7_golden.json, scene 1); switch on: kept START PLAN DATA lines, dropped unit lines,
groups, matchups, key units, terrain options, review data, the deployment ask without an anchor, the token saving,
known enemies only (VIS1b ghosts at their last seen spot, never seen units nowhere).
Start: python twai_dev\\tests\\test_twai_adv7b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix, pinned 15.12.): the golden review briefing (tick 60) lists the groups with their wing; the book's ride of A1.7 to the right wing (v 180, eta 48 s) is counted at the wing it rides to (twai_wingpic.bound_for), so the cavalry_left line reads 'right'; the golden text was written before the chess offers
import copy
import os
import time

import adv7_golden as GD   # twai_scene first: the temp game folder
import twai_scene as SC
import twai_exec as X
import twai_general2 as G2
import twai_briefseen as BS
import twai_groupbrief as GB
import twai_grouporder as GO
import twai_groups as GR
import twai_terraintac as TT

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


GOLD = GD.load()

print("--- 1. switch off: the old briefings byte for byte")
GO.ADV7_ON = False
b = GD.briefings()
check("1 start briefing (scene 1, START PLAN DATA) equals the golden text", b["start"] == GOLD["start"], GD.REGEN)
check("2 review briefing (tick 60) equals the golden text", b["review"] == GOLD["review"], GD.REGEN)
cmd, st = GD.scene_commander(ticks=6)
check("3 off: the hooks are no-ops (start_text [], tail False, lines untouched, no _adv7b state)",
      GB.start_text(cmd.tac, st) == [] and GB.tail(cmd.tac, st, ["x"], True) is False
      and "_adv7b" not in cmd.tac.__dict__)

print("--- 2. switch on: the start briefing in group form")
GO.ADV7_ON = True
bn = GD.briefings()
s_old, s_new = GOLD["start"], bn["start"]
keep = [l for l in s_old.split("\n") if l.startswith(("ENEMY GENERAL", "FORCES by arm", "START PLAN DATA", "UNIT DATA",
                                                       "BATTLE TYPE", "TERRAIN FACTS", "TERRAIN ADVICE"))]
check("4 kept lines identical to the old ones (ENEMY GENERAL, FORCES, header, TERRAIN FACTS / ADVICE, BATTLE TYPE)",
      keep and all(l in s_new.split("\n") for l in keep), [l[:40] for l in keep if l not in s_new.split("\n")])
gone = ("ENEMY FACING", "LINES left to right", "MATCHUP (your unit", "OWN UNITS:", "VISIBLE ENEMIES:", "DEFAULT PLAN (runs "
        "until your answer; line2")
check("5 dropped: ENEMY FACING, LINES, the N x M MATCHUP, OWN UNITS, VISIBLE ENEMIES, the per-unit DEFAULT PLAN",
      not [g for g in gone if g in s_new], [g for g in gone if g in s_new])
nl = s_new.split("\n")
yi, hi = nl.index(next(l for l in nl if l.startswith("YOUR GROUPS"))), nl.index("HIS GROUPS (left and right as seen "
                                                                                 "from your army):")
ids = [x for l in nl[yi + 1:hi] for x in l.split(": ", 1)[1].split(" (")[0].split()]
check("6 YOUR GROUPS: every own unit exactly once (wings: 3 line units); HIS GROUPS with facing",
      sorted(ids) == ["A1.%d" % i for i in range(1, 9)] and "left_wing: A1.2 " in s_new and "faces you" in s_new,
      ids)
check("7 GROUP MATCHUP rows with ratio and the DD2 time as estimate; cavalry rows",
      "GROUP MATCHUP" in s_new and "left_wing vs foe_left:" in s_new and "(estimate)" in s_new
      and "cavalry_left vs foe_riders" in s_new)


def block(lines, title):
    """The "- " lines right after a title line."""
    if title not in lines:
        return []
    out = []
    for l in lines[lines.index(title) + 1:]:
        if not l.startswith("- "):
            break
        out.append(l)
    return out


km, ku = block(nl, "KEY MATCHUPS:"), block(nl, "KEY UNITS:")
check("8 KEY MATCHUPS 1 to 6 (his riders that catch our general), KEY UNITS 2 to 8 (both generals)",
      1 <= len(km) <= 6 and any("can catch your general A1.1" in l for l in km) and 2 <= len(ku) <= 8
      and any(l.startswith("- E1.1 general (his)") for l in ku), (km, ku))
check("9 DEFAULT PLAN in group form (posture, hammer side, engine pairs group to group)",
      any(l.startswith("DEFAULT PLAN (runs until your answer): posture") and "engine pairs left_wing vs foe_left" in l
          for l in nl))
r_old, r_new = GOLD["review"], bn["review"]
print("    token size: start %d -> %d characters (%.0f %%), review %d -> %d (%.0f %%), about %d -> %d tokens" % (
    len(s_old), len(s_new), 100.0 * len(s_new) / len(s_old), len(r_old), len(r_new), 100.0 * len(r_new) / len(r_old),
    (len(s_old) + len(r_old)) // 4, (len(s_new) + len(r_new)) // 4))
check("10 token size: the group start briefing at most 65 %, the review at most 60 % of the per-unit ones (scene 1)",
      len(s_new) <= 0.65 * len(s_old) and len(r_new) <= 0.60 * len(r_old), (len(s_new), len(r_new)))

print("--- 3. switch on: the review")
rl = r_new.split("\n")
gl = [l for l in rl if l.startswith(("left_wing:", "centre:", "right_wing:", "cavalry_left:", "missiles:"))]
check("11 review group lines: living share, men %, sector, melee, worst break score, losses per 10 s",
      gl and all(" | alive " in l and " men " in l and "losses per 10 s ours" in l for l in gl), gl[:2])
check("12 review: ENGINE GOAL line of CMD2 (army, main, sector and formation tasks), KEY UNITS, out-of-sight and ARMY1",
      any(l.startswith("ENGINE GOAL (CMD2") and "sectors left" in l for l in rl) and "KEY UNITS:" in rl
      and any(l.startswith("Enemies out of sight") for l in rl) and rl[-1].startswith("His full army"))
check("13 review: no OWN UNITS and no VISIBLE ENEMIES unit lines", "OWN UNITS:" not in r_new and
      "VISIBLE ENEMIES:" not in r_new)
cmd, st = GD.scene_commander(ticks=20)
tac = cmd.tac
tac.briefing(st, ["Review"], None, None, full=False)
tac.set_plan({"intent": "x", "keep_plan": True, "orders": [{"group": "left_wing", "do": "attack",
                                                            "target": "foe_left"}]}, st)
seq = 8000
for _ in range(8):
    cmd.sim.step()
    st = X.parse_state(cmd.sim.state_text())
    lines = cmd.tick(st) or []
    if lines:
        seq += 1
        cmd.sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
txt = tac.briefing(st, ["Review"], None, None, full=False)
check("14 the next review shows Claude's order and its status on the group line",
      any(l.startswith("left_wing:") and "order attack foe_left: hint applied" in l for l in txt.split("\n")),
      [l for l in txt.split("\n") if l.startswith("left_wing")])
m = tac._adv7b
check("15 the ask Claude answers is the last ADV7a ask with a result; after a keep_plan answer the groups are kept",
      m["ask"] == tac._adv7a["last"] and tac._adv7a["groups"][m["ask"]].get("result") is not None
      and tac._adv7a["groups"][m["ask"]]["result"]["formed"] is False, (m["ask"], tac._adv7a["last"]))
check("16 briefed set as the old tail sets it (review: the known enemies are added)",
      {e["id"] for e in tac.foes(st) if e.get("visible") is not False} <= tac.briefed)
check("17 log 'ADV7b: ask N review briefing' with the size", any(l.startswith("ADV7b: ask") and "review briefing" in l
                                                               for l in cmd.logs))

print("--- 4. terrain options, no group model, siege, the deployment ask")
real_ctx, real_survey = TT._ctx, TT._survey


class FakeBT:
    name, why = "fake", "test"

    def features(self):
        return True

    def crossings(self):
        return [{"kind": "bridge", "pos": (40.0, 0.0)}]


TT._ctx = lambda tac_: FakeBT()
TT._survey = lambda tac_, st_, bt: {"forest": [((-260.0, -120.0), 40.0, 20)], "deep water": [((260.0, 0.0), 50.0, 30)]}
try:
    tl = GB.terrain_lines(tac, st)
finally:
    TT._ctx, TT._survey = real_ctx, real_survey
pl = tac._adv7b["places"]
check("18 TERRAIN OPTIONS: named places (F1 forest left of the line with hide, W1, X1 bridge), kept for the orders",
      tl and tl[0].startswith("TERRAIN OPTIONS") and any(l.startswith("- F1 forest") and "left of your line" in l
                                                          and "hide" in l for l in tl)
      and set(pl) == {"F1", "W1", "X1"} and pl["F1"][0] == "forest", tl)
GR.ADV7A_ON = False
cmd, st = GD.scene_commander(ticks=6)
t2 = cmd.tac.briefing(st, ["Review"], None, None, full=False)
GR.ADV7A_ON = True
check("19 without a group model the old unit lines are sent and logged ('ADV7b: no group model')",
      "OWN UNITS:" in t2 and any(l.startswith("ADV7b: no group model") for l in cmd.logs))
cmd, st = GD.scene_commander(ticks=6)
cmd.tac.battle = dict(cmd.tac.battle or {}, kind="siege")
check("20 a siege battle keeps the per-unit briefing with ADV7_ON on", GB.tail(cmd.tac, st, [], False) is False)


class FakeBackend:
    model, exe, usage, tokens = "sonnet", "/nonexistent/claude", None, None

    def __init__(self):
        self.system_prompt, self.asked = "old", []

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        time.sleep(0.3)
        return {"intent": "x", "keep_plan": False}, None


A = [SC.unit("A1.1", "Rom_General", 0, -260), SC.unit("A1.2", "Car_Infantry", -75, -200),
     SC.unit("A1.3", "Car_Libyan_Spears", -25, -200), SC.unit("A1.4", "Car_Libyan_Spears", 25, -200),
     SC.unit("A1.5", "Car_Infantry", 75, -200), SC.unit("A1.7", "Car_Cav", -170, -210)]
E = [SC.unit("E1.1", "Rom_General", 0, 260), SC.unit("E1.2", "Rom_Hastati", -75, 200),
     SC.unit("E1.3", "Rom_Principes", -25, 200), SC.unit("E1.4", "Rom_Principes", 25, 200),
     SC.unit("E1.5", "Rom_Hastati", 75, 200), SC.unit("E1.7", "Rom_Equites", 170, 210)]
sim, ai_role = SC.SceneSim(A + E, {}), "AI attacker"   # scene 1 without the hidden slingers: all seen, so asked
for f in os.listdir(SC.GAME_DIR):
    p = os.path.join(SC.GAME_DIR, f)
    if f != "twai_trace_off.txt" and os.path.isfile(p):
        os.remove(p)
SC._write_prebattle(ai_role)
logs = []
be = FakeBackend()
cm = G2.Commander(be, SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
cm.level = "normal"
cm.tac.battle = {"kind": "field", "ai": "attacker", "text": "BATTLE TYPE FIELD BATTLE: you attack."}
cm.setup_done = True
sim.step()
std = X.parse_state(sim.state_text())
std["phase"] = "deploy"
anchor0 = cm.tac.anchor
cm.deploy(std)
box = cm.pending[1] if cm.pending else {}
check("21 deployment ask (no anchor yet): the start briefing is in group form, the default plan gave the frame",
      "YOUR GROUPS" in box.get("text", "") and "OWN UNITS:" not in box.get("text", "")
      and anchor0 is None and cm.tac.anchor is not None,
      (anchor0, cm.pending is not None, [l for l in logs if "ADV7b" in l or "Package S" in l][-3:]))

# VIS1 / VIS1b in group form (the old VIS1b / VIS1c tests pin ADV7 off): E1.5 seen, then out of sight at a new spot
# (a ghost), E1.8 hidden and never seen. Groups and key units only from known enemies, the ghost at its last seen spot.
cmd, st = GD.scene_commander(ticks=6)
st2 = copy.deepcopy(st)
st2["tick"] += 3
st2["by_id"] = {u["id"]: u for u in st2["units"]}
g5 = st2["by_id"]["E1.5"]
seen5 = "(%d,%d)" % (round(g5["x"]), round(g5["z"]))
g5.update(visible=False, x=g5["x"] + 90.0, z=g5["z"] - 60.0)
bl = cmd.tac.briefing(st2, ["Review"], None, None, full=False).split("\n")
hg, gh = bl.index("HIS GROUPS (left and right as seen from your army):"), bl.index(BS.HEAD_GHOST)
cnt = next(i for i, l in enumerate(bl) if l.startswith("Enemies out of sight"))
check("22 group review keeps VIS1b: ghost E1.5 only under LAST SEEN at its last seen spot, never seen E1.8 nowhere, "
      "neither in groups, key units or briefed",
      hg < gh < cnt and bl[gh + 1].startswith("E1.5 ") and seen5 in bl[gh + 1]
      and not any("E1.5" in l for l in bl[:gh]) and "E1.8" not in "\n".join(bl)
      and "(%d,%d)" % (round(g5["x"]), round(g5["z"])) not in "\n".join(bl)
      and not {"E1.5", "E1.8"} & set(cmd.tac.briefed), bl[hg:])

GO.ADV7_ON = False
print("\nRESULT: %s" % ("OK (0)" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
