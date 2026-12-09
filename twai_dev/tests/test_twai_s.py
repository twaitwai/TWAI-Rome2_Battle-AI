"""test_twai_s.py - Package S: start plan (prompt by battle type, START PLAN DATA, opposite, escort, focus,
general_hunt, line order, hold for the start plan, directives 30 to 90 s). Synthetic situations after the field battle
of 2026-11-10 08:10 (Rome against Epirus). Start: PYTHONPATH=. python3 test_twai_s.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_basecall").LV6B_ON = False   # pin 07.12. (LV6b): this test checks the old Package S start hold, which LV6b replaces at levels 2 and 3
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import json
import os
import re
import tempfile
import time

import twai_exec as X
import twai_formation as CO
import twai_genpos as GP
import twai_general2 as G2
import twai_promptrules as PR   # PROMPT3 (twai_dev/tools)
import twai_startplan as SP
import twai_tactics as T
import twai_plantask as PT

PT1_WAS = PT.PT1_ON   # PT1 (owner 18.11.) re-pairs crossing pairs in the deployed order: sections 3 (after the
#                       schema), 4 and 8 test Claude's crossing order of package S, so they run with PT1 off (test_twai_pt1)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.STARTPLAN_ON = True
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("inv_roman_Senator_Guard", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("3c_Aux_Archers", "ranged"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("inv_syracusan_levy_spearmen", "inf"), "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"),
         "E1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}
START = {"A1.1": (7, -260), "A1.2": (-7, -195), "A1.3": (14, -218), "A1.4": (29, -197), "A1.5": (-31, -196),
         "E1.1": (99, 240), "E1.2": (71, 237), "E1.3": (36, 240), "E1.4": (-3, 239)}


def unit(uid, x, z, men=None, visible=True, bearing=None):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing if bearing is not None else (180.0 if uid[0] == "E" else 0.0),
            "men": men or (DB.get(typ).get("men") or 150), "routing": False, "moving": False, "visible": visible,
            "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, pos, men=None, phase="battle", hidden=(), bearing=None):
    men, bearing = men or {}, bearing or {}
    us = [unit(k, x, z, men.get(k), k not in hidden, bearing.get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": phase, "last_seq": None}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.battle = {"kind": "field", "ai": "attacker", "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
    t.gabil.avail = {"com_rally": "skill", "com_inspire_unit": "skill"}
    t.gabil.known = True
    return t


ANSWER = json.loads(re.search(r"- Answer: (\{.*\})", open(os.path.join(MOD_CODE, "strategy_field.md"),
                                                            encoding="utf-8").read()).group(1))
# PT3 (18.11.): example 1 no longer crosses the deployed order; package S's crossing order is tested with the old pairs
ANSWER_X = dict(ANSWER, opposite=[{"unit": "A1.3", "enemy": "E1.3"}, {"unit": "A1.2", "enemy": "E1.2"}])

print("--- 1. prompt by battle type and side")
p, files = SP.build_system_prompt("hard", {"kind": "field", "ai": "attacker"}, MOD_CODE)
old = G2.build_system_prompt("hard", os.path.join(MOD_CODE, "rules.md"), os.path.join(MOD_CODE, "strategy.md"))
variants = PR.prompts()   # PROMPT3: every built prompt variant (field per level, sieges, settlement, village, ...)
over = {v: len(t) for v, t in variants.items() if len(t) >= PR.LIMIT}
check("field: rules_common + strategy_field; every prompt variant under the owner's 40,000 characters (25.11.), "
      "each opens with the HARD RULES blocks", files == ["strategy_field.md"] and len(p) < 40000 and not over
      and all(PR.starts_hard(t) for t in variants.values()), (files, len(p), len(old), over))
check("field prompt: no group vocabulary, no siege text, no passivity line",
      not re.search(r"\bgroups?\b|waypoint|engage_within|keep_range|shape line|occupy_zone|most answers are keep_plan", p),
      re.findall(r"\bgroups?\b|waypoint|engage_within|keep_range|occupy_zone", p)[:5])
check("field prompt: estimate, E1.1 rule, engine block and three examples",
      all(w in p for w in ("FIVE QUESTIONS", "E1.1", "WHAT THE ENGINE DOES BY ITSELF (FIELD BATTLES)", "EXAMPLE 3"))
      and p.count("- Answer: {") == 3)
kinds = {k: SP.build_system_prompt("normal", {"kind": k[0], "ai": k[1]}, MOD_CODE)[1] for k in
         (("siege", "defender"), ("siege", "attacker"), ("ambush", "unknown"), ("settlement", "attacker"), ("naval", "x"))}
check("siege defence / attack, ambush, settlement, naval pick their files", kinds == {
    ("siege", "defender"): ["strategy_siege_def.md"], ("siege", "attacker"): ["strategy_siege_att.md"],
    ("ambush", "unknown"): ["strategy_field.md", "strategy_ambush.md"],
    ("settlement", "attacker"): ["strategy_field.md", "strategy_settlement.md"], ("naval", "x"): ["strategy_naval.md"]},
      kinds)
check("level block instead of the difficulty line", "Level hard:" in p and "Difficulty" not in p)

print("--- 2. start briefing")
t = tactician()
st = scene(11, START, phase="deploy")
txt = "\n".join(SP.start_text(t, st))
check("enemy general E1.1 marked, right end of his line", "ENEMY GENERAL (the player's general): E1.1" in txt
      and "right end of his line" in txt, txt[:300])
check("facing of every enemy unit", all("%s faces you" % e in txt for e in ("E1.1", "E1.2", "E1.3", "E1.4")))
check("forces by arm with the cavalry ratio", "FORCES by arm" in txt and "missile foot yours none, his " in txt
      and "cavalry with generals: your power" in txt)
lines = re.search(r"his (E1\.\d.*)\.", txt.split("LINES")[1]).group(1)
check("his line left to right: E1.4, E1.3, E1.2, E1.1", [x.split()[0] for x in lines.split(", ")] ==
      ["E1.4", "E1.3", "E1.2", "E1.1"], lines)
row = {l.split()[0]: re.findall(r"(?:wins clearly|loses clearly|wins|even|loses|never),[yn]", l)   # EL6: 5 grades
       for l in txt.splitlines() if l.startswith("  A1.")}
check("matchup: spears lose against the pikes, cavalry never into spears or pikes, pikes win against his cavalry",
      row["A1.3"][2] == "loses,y" and row["A1.5"][1] == "never,y" and row["A1.5"][2] == "never,y"
      and row["A1.2"][3] in ("wins,n", "wins clearly,n"), row)
check("default plan with the line2 + reserve minimum", "line2 + reserve at least 1" in txt and "A1.4=line2" in txt)
b = t.briefing(st, ["Battle start (asked in the deployment)"], None, None, True)
b2 = t.briefing(st, ["Review of the objectives after 240 s"], None, None, True)
check("start briefing has START PLAN DATA, a review has not", "START PLAN DATA" in b and "START PLAN DATA" not in b2)
check("E1.1 line marked as the player's general", re.search(r"E1\.1 Molosson Agema Hippeis \| shock_cav, PLAYER'S GENERAL", b))
T.STARTPLAN_ON = False
b3 = t.briefing(st, ["Battle start"], None, None, True)
T.STARTPLAN_ON = True
check("switch off: briefing as before", "START PLAN DATA" not in b3 and "PLAYER'S GENERAL" not in b3)

print("--- 3. answer format and plan values")
sc = SP.schema(t)
dp = sc["properties"]["directives"]["items"]["properties"]
check("schema: opposite, escort, focus, general_hunt; abilities only the general's",
      all(k in sc["properties"] for k in ("opposite", "escort", "focus", "general_hunt"))
      and dp["ability"]["enum"] == ["inspire", "rally"], dp.get("ability"))
t0 = tactician()
t0.gabil.avail = {}
s0 = SP.schema(t0)["properties"]["directives"]["items"]["properties"]
check("general without abilities: no ability action", "ability" not in s0 and "ability" not in s0["action"]["enum"])
ok_keys = set(sc["properties"])
check("example 1 of strategy_field.md fits the schema", set(ANSWER) <= ok_keys
      and ANSWER["general_hunt"] in sc["properties"]["general_hunt"]["enum"])
PT.PT1_ON = False
logs = []
t = tactician(logs)
st = scene(11, START)
t.set_plan(None, st)
w = t.set_plan(dict(ANSWER_X), st)
sp = SP.state(t)
check("example 1 taken over: opposite, escort, focus, hunt", sp["opposite"] == {"A1.3": "E1.3", "A1.2": "E1.2"}
      and sp["escort"] == "A1.4" and sp["focus"] == ["E1.4", "E1.3"] and sp["hunt"] == "missiles", (sp, w))
bad = dict(ANSWER, roles=[{"unit": "A1.1", "role": "general"}, {"unit": "A1.2", "role": "line1"},
                          {"unit": "A1.3", "role": "line1"}, {"unit": "A1.4", "role": "line1"},
                          {"unit": "A1.5", "role": "hammer_left"}],
           opposite=[{"unit": "A1.2", "enemy": "E1.2"}, {"unit": "A1.4", "enemy": "E1.2"}, {"unit": "A1.5", "enemy": "E1.4"},
                     {"unit": "A1.3", "enemy": "E1.9"}], escort="A1.3", focus=["E1.9", "E1.4"])
t2 = tactician()
t2.set_plan(None, st)
w = t2.set_plan(bad, st)
check("A1.4 put back into line2 (no fewer line2 + reserve than the default plan)", t2.roles["A1.4"] == "line2"
      and any("A1.4 back to line2" in x for x in w), (t2.roles, w))
sp2 = SP.state(t2)
check("wrong opposite, escort and focus discarded with warnings", sp2["opposite"] == {"A1.2": "E1.2"}
      and sp2["escort"] is None and sp2["focus"] == ["E1.4"] and sum("discarded" in x for x in w) >= 5, (sp2, w))

print("--- 4. line order, pairings")
t = tactician()
st = scene(11, START)
t.set_plan(None, st)
t.set_plan(dict(ANSWER_X), st)
CO1_WAS, CO.CO1_ON = CO.CO1_ON, False   # Package S line order with every unit in Line 1; CO1 (owner 21.11.) holds A1.2
import twai_pikewall as PKW  # noqa: E402  (deployed 23 m ahead of A1.3) and A1.4 until the line has closed up; PHX1
PHX1_WAS, PKW.PHX1_ON = PKW.PHX1_ON, False   # (owner rule 1, 21.11.) puts the hoplites A1.2 into the block group
plan, _ = t.step(st, {})
CO.CO1_ON = CO1_WAS
g1 = next(g for g in plan["groups"] if g["name"] == "Line 1")
check("first line left to right A1.3, A1.2 (the order of E1.3, E1.2)", g1.get("order") == ["A1.3", "A1.2"], g1)
ex = X.Executor()
ex.set_plan(plan, st)
sl = next(g for g in ex.groups if g["name"] == "Line 1")["slots"]
_, lat = t.axes()
check("executor: the slot of A1.3 lies left of A1.2 although A1.2 starts left",
      T.dot((sl["A1.3"][0] - sl["A1.2"][0], sl["A1.3"][1] - sl["A1.2"][1]), lat) < 0, sl)
moved = dict(START, **{"E1.3": (120, 240), "E1.2": (20, 237)})
st2 = scene(12, moved)
plan2, _ = t.step(st2, {})
PKW.PHX1_ON = PHX1_WAS
g1b = next((g for g in (plan2 or plan)["groups"] if g["name"] == "Line 1"), {})
check("order taken once at the battle start: a late move of his units does not change it", g1b.get("order") == ["A1.3", "A1.2"])
near = {"A1.2": (50, 150), "A1.3": (10, 150), "E1.1": (99, 240), "E1.2": (71, 237), "E1.3": (36, 240), "E1.4": (-3, 239)}
ta = tactician()
ta.set_plan(None, scene(11, START))
st3 = scene(200, near)
ta.anchor, ta.face = (30.0, 150.0), (30.0, 450.0)
ta.roles.update({"A1.2": "line1", "A1.3": "line1"})
import twai_pairfront as PRF  # noqa: E402
PR1_WAS, PRF.PR1_ON = PRF.PR1_ON, False   # the matchup pairing at 87 m; PR1 (owner rule 3, 21.11.) fixes the pairs from
base = ta.update_assign(st3, [st3["by_id"]["A1.2"], st3["by_id"]["A1.3"]], ta.foes(st3))   # 100 m (before: as here)
ta.assign = {}
SP.state(ta)["opposite"] = {"A1.2": "E1.2", "A1.3": "E1.3"}
withb = ta.update_assign(st3, [st3["by_id"]["A1.2"], st3["by_id"]["A1.3"]], ta.foes(st3))
PRF.PR1_ON = PR1_WAS
check("pairing bonus: A1.2 against E1.2, A1.3 against E1.3 (without it E1.3 and E1.4)", base == {"A1.2": "E1.3", "A1.3": "E1.4"}
      and withb == {"A1.2": "E1.2", "A1.3": "E1.3"},
      (base, withb))

PT.PT1_ON = PT1_WAS
print("--- 5. focus and the hunt for his general")
th = tactician()
th.set_plan(None, scene(11, START))
th.anchor, th.face = (0.0, 0.0), (0.0, 300.0)
fp = {"A1.2": (-40, 150), "A1.3": (-10, 150), "A1.5": (-60, 100), "E1.3": (-40, 170), "E1.2": (-10, 170)}
stf = scene(300, fp)
fwd, lat = th.axes()
SP.state(th).update(focus=["E1.2"])
g = th.flank_order(stf, stf["by_id"]["A1.5"], th.foes(stf), -1, fwd, lat)
check("hammer: focus E1.2 first among two bound enemies", th.assign["A1.5"][0] == "E1.2", (th.assign, g))
th.assign.clear()
SP.state(th).update(focus=["E1.3"])
th.flank_order(stf, stf["by_id"]["A1.5"], th.foes(stf), -1, fwd, lat)
check("hammer: focus E1.3 first", th.assign["A1.5"][0] == "E1.3", th.assign)
cp = {"A1.2": (20, 150), "A1.3": (40, 150), "A1.5": (60, 100), "E1.5": (20, 172), "E1.3": (40, 170), "E1.1": (200, 400)}
stc = scene(300, cp)
th.assign.clear()
SP.state(th).update(focus=[], hunt="cavalry_first")
th.flank_order(stc, stc["by_id"]["A1.5"], th.foes(stc), 1, fwd, lat)
check("cavalry_first: his bound cavalry E1.5 before the bound foot", th.assign["A1.5"][0] == "E1.5", th.assign)
check("cavalry_first: E1.1 only once his other cavalry is gone",
      SP.focus_bonus(th, stc["by_id"]["A1.5"], stc["by_id"]["E1.1"], th.foes(stc)) == 0.0)
__import__("twai_missiletarget").MTP1_ON = False   # MTP1 (owner 06.12.) counts the general 40 m nearer without the hunt: E1.1 before and after
tm = tactician()
tm.set_plan(None, scene(11, dict(START, **{"A1.6": (60, -190)})))
tm.roles["A1.6"] = "missile"
mp = {"A1.2": (40, 150), "A1.6": (0, 100), "E1.4": (-10, 180), "E1.1": (60, 200)}
stm = scene(200, mp)
tm.anchor, tm.face = (0.0, 120.0), (0.0, 400.0)
tm.phase = "advance"
gm = tm.missile_groups(stm, tm.foes(stm), [stm["by_id"]["A1.2"]], tm.anchor, *tm.axes(), set())
t_before = next(g for g in gm if "A1.6" in g["units"]).get("target")
SP.state(tm).update(hunt="missiles")
gm = tm.missile_groups(stm, tm.foes(stm), [stm["by_id"]["A1.2"]], tm.anchor, *tm.axes(), set())
t_after = next(g for g in gm if "A1.6" in g["units"]).get("target")
check("general_hunt missiles: the archers shoot E1.1 in reach instead of the nearer E1.4", t_before == "E1.4"
      and t_after == "E1.1", (t_before, t_after))
__import__("twai_missiletarget").MTP1_ON = True

print("--- 6. escort and the general")
te = tactician()
te.set_plan(None, scene(11, START))
te.set_plan(dict(ANSWER), scene(11, START))
st = scene(12, START)
import twai_widenline as WL  # noqa: E402
WL_WAS, WL.FLD7_ON = WL.FLD7_ON, False   # pinned: these checks test GE4 (no threat, escort A1.4 free to its role); FLD7
try:                                     # (more mass, ratio 1.75) legitimately puts the free line 2 unit beyond his end
    plan, _ = te.step(st, {})
finally:
    WL.FLD7_ON = WL_WAS
ge = next((g for g in plan["groups"] if g["name"] == "Escort A1.4"), None)
_, lat = te.axes()
check("GE4: no escort wing group without a threat (A1.4 stays in line 2, not on the right wing)",
      ge is None and any("A1.4" in g["units"] and g["name"] == "Line 2" for g in plan["groups"]), ge)
gg = next(g for g in plan["groups"] if "A1.1" in g["units"])
check("GE4: the general's group is 'General behind the centre of the line (GE4)'",
      "behind the centre of the line (GE4)" in str(te.notes.get("A1.1")), te.notes.get("A1.1"))
_l1 = te.with_role(st, "line1")
_fw = te.axes()[0]
_c = (sum(u["x"] for u in _l1) / len(_l1), sum(u["z"] for u in _l1) / len(_l1))
_tp = (_c[0] - _fw[0] * T.GENERAL_BACK, _c[1] - _fw[1] * T.GENERAL_BACK)
check("GE4: the general's target lies behind the centre of line 1 (within 15 m)",
      gg["to"] and T.dist(gg["to"], _tp) < 15, (gg.get("to"), _tp))
cav_near = dict(START, **{"E1.1": (60, -100)})
stn = scene(30, cav_near)
own = te.own(stn)
sh = te.general_shadow(stn["by_id"]["A1.1"], own, te.foes(stn))
check("shadow: with his cavalry near, the general stands behind the escort first", sh and "A1.4" in sh[1], sh)

print("--- 7. directives 30 to 90 s")
td = tactician()
std = scene(100, START)
td.set_plan(None, std)
td.observe(std)
td.set_directives([{"unit": "A1.3", "action": "attack", "target": "E1.3", "seconds": 600}], std)
check("a directive lasts at most 90 s", td.directives["A1.3"][1] - 100 == 90, td.directives.get("A1.3"))
td.set_directives([{"unit": "A1.4", "action": "hold", "seconds": 5}], std)
check("... and at least 30 s", td.directives["A1.4"][1] - 100 == 30, td.directives.get("A1.4"))
st_loss = scene(110, START, men={"A1.3": 100})
td.observe(st_loss)
gs = td.directive_groups(st_loss, td.foes(st_loss), set())
check("a directive ends when its unit lost 30 % of its men", "A1.3" not in td.directives and "A1.4" in td.directives,
      list(td.directives))

PT.PT1_ON = False
print("--- 8. commander: prompt after setup, model, effort, the wait for the start plan")


class FakeBackend:
    model = "sonnet"
    exe = "/nonexistent/claude"
    usage = tokens = None

    def __init__(self, delay=0.0):
        self.system_prompt = "old"
        self.delay, self.asked, self.started = delay, [], False

    def start(self):
        self.started = True

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        time.sleep(self.delay)
        return dict(ANSWER_X), None


gdir = tempfile.mkdtemp()
logs = []
be = FakeBackend(delay=0.5)
cmd = G2.Commander(be, DB, gdir, logs.append, G2.NullDiag())
cmd.level = "hard"
cmd.tac.battle = {"kind": "field", "ai": "attacker", "text": "x"}
cmd.setup_done = True
cmd.tac.gabil.avail = {"com_rally": "x"}
cmd.setup_s()
check("setup_s: field prompt, schema with the general's abilities, opus at level hard, no effort without the flag",
      "strategy_field" in be.system_prompt and "Level hard" in be.system_prompt and be.model == "opus"
      and be.schema["properties"]["directives"]["items"]["properties"]["ability"]["enum"] == ["rally"]
      and be.effort is None, (be.model, be.effort))
SP._EFFORT_OK[be.exe] = True
cmd.setup_s()
check("... effort high when the claude version knows --effort", be.effort == "high")
std = scene(3, START, phase="deploy", hidden=("E1.4",))
cmd.deploy(std)
check("deployment: no question while an enemy unit is not visible", not be.asked and cmd.pending is None)
std = scene(4, START, phase="deploy")
cmd.deploy(std)
check("deployment: start plan asked once the situation is complete", cmd.pending is not None
      and cmd.pending[1]["why"][0].startswith("Battle start"))
out = cmd.tick(scene(5, START))
check("battle start while the answer runs: every unit holds (pure halt)", any(",halt" in l for l in out)
      and not any(",move" in l for l in out) and cmd.ex.groups and cmd.ex.groups[0]["name"] == "Waits for the start plan",
      out[:4])
time.sleep(0.7)
out = cmd.tick(scene(6, START))
check("start plan in: roles and line order of Claude, the army moves", cmd.plans == 1 and cmd.tac.roles["A1.4"] == "line2"
      and any(",move" in l for l in out) and SP.state(cmd.tac)["order"] == ["A1.3", "A1.2"], out[:4])
be2 = FakeBackend(delay=3.0)
cmd2 = G2.Commander(be2, DB, gdir, logs.append, G2.NullDiag())
cmd2.level = "normal"
cmd2.tac.battle = {"kind": "field", "ai": "attacker", "text": "x"}
cmd2.setup_done = True
cmd2.tick(scene(5, START))
cmd2.sp_t0 = time.time() - SP.WAIT_S - 1
import twai_gamespeed as _SPD3
_SPD3.SPD3_ON = False   # SPD3: this check is the old real-time rule
out = cmd2.tick(scene(6, START))
check("no answer within 25 s: the default plan moves the army", any(",move" in l for l in out) and cmd2.plans == 0, out[:3])
T.STARTPLAN_ON = False
be3 = FakeBackend(delay=3.0)
cmd3 = G2.Commander(be3, DB, gdir, logs.append, G2.NullDiag())
cmd3.tac.battle = {"kind": "field", "ai": "attacker", "text": "x"}
cmd3.setup_done = True
out = cmd3.tick(scene(5, START))
check("switch off: no wait, no new prompt", any(",move" in l for l in out) and be3.system_prompt == "old")
T.STARTPLAN_ON = True

print("\n%d checks failed" % len(fails) if fails else "\nall checks passed")
raise SystemExit(len(fails))
