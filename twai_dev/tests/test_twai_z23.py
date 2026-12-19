"""test_twai_z23.py - Z23: abilities of the general (rally, inspire, raise banner, war cry, battle rhythm, stand & fight).
Synthetic situations in the style of test_twai_z15b (positions in metres, types from twai_units.json); the commander's
abilities are read from prebattle lines with real keys of twai_general_effects.json (skipped when the file is missing).
Start: python test_twai_z23.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile

import twai_genabil as GA

# ATTFIX1: this test's commander data is the Rome II / DeI file (rom_general_ability_enable_*): the Rome II rules
GA.ENABLE_PREFIX, GA.ENABLE_SCOPE, GA.LEVEL_SUFFIX = "rom_general_ability_enable_", "this_general", False
GA.GA3_ON = False   # GA3 (07.12.) changed the rally/inspire reflex (H1 morale, important units) and the refusal rule; this test pins the Z23 rules
import twai_tactics as T
T.GENERAL_ONLY_ROUTING = False   # Z13z6: part 6 checks the step-up spot with the old strike rule (it passed by its timing)
T.GENERAL_NO_SPEAR_STRIKE = False   # Z13z8 defaults off (old rules checked here)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
EFF_PATH = os.path.join(MOD_CODE, "twai_general_effects.json")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Triarii_Early_Allied", "inf"), "E1.1": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.4": ("Gre_Royal_Cav", "cav")}


def unit(uid, x, z, men=150, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos, men=None, routing=()):
    men = men or {}
    us = [unit(k, x, z, men.get(k, 150), k in routing) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def tactician(logs=None, keys=("com_rally", "com_inspire_unit")):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "reserve"}
    t.phase = "engage"
    t.phase_since = 0
    t.gabil.avail = {k: "test" for k in keys}
    t.gabil.known = True
    t.gabil.probe = set()
    return t


def run(t, t0, t1, pos, men_at=lambda k: {}, routing=()):
    """Steps the tactician from t0 to t1 inclusive; returns (all ability lines by tick, last state)."""
    got, st = {}, None
    for k in range(t0, t1 + 1):
        st = scene(k, pos, men_at(k), routing)
        t.step(st)
        # step() returns (plan, abil); call abilities() through step to keep one call per tick
    return got, st


def step_lines(t, k, pos, men=None, routing=()):
    st = scene(k, pos, men, routing)
    plan, abil = t.step(st)
    return plan, abil, st


def gen_lines(abil):
    return [l for l in abil if l.startswith("o=A1.1,ability,com_")]


# melee: A1.2 in melee with E1.1 in reach of the general, A1.3 too
POS = {"A1.1": (0, -75), "A1.2": (-20, -10), "A1.3": (25, -12), "A1.4": (0, -60), "A1.5": (60, -100),
       "E1.1": (-20, 10), "E1.2": (25, 8), "E1.3": (200, 200)}

print("--- 1. availability from skills and traits ---")
if os.path.exists(EFF_PATH):
    eff = json.load(open(EFF_PATH, encoding="utf-8"))
    base = ["player_faction=Epirus", "attacker.faction=Rome", "defender.faction=Epirus", "attacker.rank=5"]
    k, known = GA.commander_abilities(base + ["attacker.trait=r2_faction_leader_republic_default level=1 points=1"], eff)
    check("faction leader trait opens rally and inspire", known and "com_rally" in k and "com_inspire_unit" in k, k)
    k, known = GA.commander_abilities(base + ["attacker.trait=dei_changing_trait_brawler level=2 points=2",
                                              "attacker.skill=general_commander_of_men_2_booming_voice"], eff)
    check("booming voice skill is a candidate for rally and inspire", "com_rally_and_inspire" in k and "com_rally" not in k, k)
    k, known = GA.commander_abilities(base + ["attacker.skill=general_commander_of_men_2_dread_commander"], eff)
    check("dread commander opens the war cry", "com_war_cry_group" in k and "com_war_cry" in k, k)
    k, known = GA.commander_abilities(["player_faction=Epirus", "attacker.faction=Epirus", "defender.faction=Greeks",
                                       "defender.trait=r2_faction_leader_republic_default level=1"], eff)
    check("the player's own commander does not count", known and "com_rally" in k, k)   # AI is the defender here
    k, known = GA.commander_abilities(["player_faction=Epirus", "attacker.faction=Epirus", "defender.faction=Greeks",
                                       "attacker.trait=r2_faction_leader_republic_default level=1"], eff)
    check("AI commander without any such trait: known, nothing from the data", known and not k, (k, known))
    gk = GA.GenAbil()
    gk.set_commander(["player_faction=Epirus", "attacker.faction=Epirus", "defender.faction=Greeks",
                      "attacker.trait=r2_faction_leader_republic_default level=1"], eff)
    check("... the basic two are only probed (once each)", gk.known and set(gk.avail) == {"com_rally", "com_inspire_unit"}
          and gk.probe == {"com_rally", "com_inspire_unit"}, (gk.avail, gk.probe))
    gk = GA.GenAbil()
    gk.set_commander(base + ["attacker.trait=r2_faction_leader_republic_default level=1"], eff)
    check("trait gives them: no probe", not gk.probe and set(gk.avail) == {"com_rally", "com_inspire_unit"}, (gk.avail, gk.probe))
    k, known = GA.commander_abilities([], eff)
    check("no file: unknown", not known)
else:
    print("SKIP  section 1 (no twai_general_effects.json)")
g = GA.GenAbil()
check("without data the basic two are assumed", set(g.avail) == {"com_rally", "com_inspire_unit"} and not g.known)
check("data from twai_abilities.json: rally recharge 180 s, 3 uses",
      GA.GenAbil(abil_path=os.path.join(MOD_CODE, "twai_abilities.json")).info["com_rally"][1:] in ((180.0, 60.0, 3), (180, 60, 3)),
      GA.GenAbil(abil_path=os.path.join(MOD_CODE, "twai_abilities.json")).info.get("com_rally"))

print("--- 2. rally: wavering unit in reach ---")
logs = []
t = tactician(logs)
sent = []
for k in range(0, 40):
    men = {"A1.2": 150 if k < 20 else 60 - (k - 20)}
    plan, abil, st = step_lines(t, k, POS, men)
    for l in gen_lines(abil):
        sent.append((k, l))
rallies = [x for x in sent if x[1].endswith("com_rally")]
check("A1.2 wavering (40 % and in melee): rally", len(rallies) >= 1, sent)
check("rally only after the unit has dropped (t>=20), the inspire at the start of the melee is the other reflex",
      rallies and rallies[0][0] >= 20 and sent[0][1].endswith("com_inspire_unit"), sent)
check("not twice in a row (recharge 180 s)", len(rallies) == 1, sent)
check("logged with the unit and its men", any("General ability: A1.1 Rally" in l and "A1.2" in l for l in logs), logs[-5:])
# cooldown over: again after 181 s
for k in range(40, 70):
    plan, abil, st = step_lines(t, k, POS, {"A1.2": 30})
    sent += [(k, l) for l in gen_lines(abil)]
check("no second rally within the recharge time", len([s for s in sent if s[1].endswith("com_rally")]) == 1, sent)
n_before = len(sent)
for k in range(225, 232):
    plan, abil, st = step_lines(t, k, POS, {"A1.2": 30})
    sent += [(k, l) for l in gen_lines(abil)]
check("second rally after the recharge", len(sent) > n_before, sent)

print("--- 3. no rally for a healthy unit, no ability without the key ---")
t = tactician()
res = []
for k in range(0, 40):
    plan, abil, st = step_lines(t, k, POS, {})
    res += gen_lines(abil)
check("healthy units: no rally", not [l for l in res if l.endswith("com_rally")], res)
t = tactician(keys=())
res = []
for k in range(0, 40):
    plan, abil, st = step_lines(t, k, POS, {"A1.2": 150 if k < 20 else 50})
    res += gen_lines(abil)
check("commander without abilities: nothing is sent", not res, res)

print("--- 4. routing men in reach ---")
t = tactician()
res = []
for k in range(0, 12):
    plan, abil, st = step_lines(t, k, dict(POS, **{"E1.1": (300, 300), "E1.2": (300, 320)}), {"A1.4": 120},
                                routing=("A1.4",))
    res += gen_lines(abil)
check("120 routing men next to the general: rally", res[:1] == ["o=A1.1,ability,com_rally"], res)

print("--- 5. inspire / raise banner / war cry / battle rhythm ---")
t = tactician(keys=("com_inspire_group", "com_inspire_unit", "com_raise_banner", "com_war_cry_group", "com_battle_rhythm"))
res = []
pos = dict(POS, **{"A1.1": (0, -35), "E1.3": (0, 15)})
for k in range(0, 60):
    plan, abil, st = step_lines(t, k, pos, {})
    res += [(k, l) for l in gen_lines(abil)]
keys = [l.split(",")[-1] for k, l in res]
check("two units in melee: the improved inspire is used", "com_inspire_group" in keys, keys)
check("war cry with three enemies in reach", "com_war_cry_group" in keys, keys)
check("battle rhythm at the first melee next to him", "com_battle_rhythm" in keys, keys)
check("the abilities are spaced by at least %d s" % GA.GAP_S,
      all(b[0] - a[0] >= GA.GAP_S for a, b in zip(res, res[1:])), res)
check("each key only once in this minute", len(keys) == len(set(keys)), keys)
t = tactician(keys=("com_raise_banner",))
res = []
three = dict(POS, **{"A1.1": (0, -45), "A1.4": (0, -8), "E1.3": (0, 12)})
for k in range(0, 30):
    plan, abil, st = step_lines(t, k, three, {})
    res += gen_lines(abil)
check("raise banner when three units in melee are not stronger than the enemy next to them",
      res == ["o=A1.1,ability,com_raise_banner"], res)

print("--- 6. out of reach: the general steps up when safe ---")
T.GR3.GEN3_ON = False   # GEN3: part 6 checks the step-up spot; a rear strike on the bound pikes would take him
FAR = {"A1.1": (0, -170), "A1.2": (-20, -10), "A1.3": (25, -12), "A1.4": (0, -60), "A1.5": (60, -100),
       "E1.1": (-20, 10), "E1.2": (25, 8), "E1.3": (200, 200)}
t = tactician()
spots = []
for k in range(0, 30):
    men = {"A1.2": 150 if k < 20 else 60}
    plan, abil, st = step_lines(t, k, FAR, men)
    if k >= 22 and plan:
        for gr in plan["groups"]:
            if gr.get("units") == ["A1.1"]:
                spots.append(gr["to"])
check("wavering A1.2 at 160 m: the general comes closer", spots and spots[-1][1] > -160 + 40, spots[-3:])
check("... but stops short of the enemy", spots and all(abs(s[1] + 10) >= 40 for s in spots), spots[-3:])
FARE = dict(FAR, **{"E1.3": (-10, -90), "E1.2": (25, -85)})
t = tactician()
spots = []
for k in range(0, 30):
    men = {"A1.2": 150 if k < 20 else 60}
    plan, abil, st = step_lines(t, k, FARE, men)
    if k >= 22 and plan:
        for gr in plan["groups"]:
            if gr.get("units") == ["A1.1"]:
                spots.append(gr["to"])
check("enemies near the spot: he stays back", not spots or all(s[1] < -100 for s in spots), spots[-3:])
T.GR3.GEN3_ON = True

print("--- 7. Claude's directive ---")
logs = []
t = tactician(logs, keys=("com_rally", "com_inspire_unit"))
st = scene(100, POS)
t.observe(st)
w = t.set_directives([{"unit": "A1.1", "action": "ability", "ability": "inspire"}], st)
check("accepted", not w, w)
plan, abil, st = step_lines(t, 101, POS)
check("sent at the next step without a trigger", gen_lines(abil) == ["o=A1.1,ability,com_inspire_unit"], abil)
w = t.set_directives([{"unit": "A1.1", "action": "ability", "ability": "inspire"}], scene(103, POS))
check("again at once: refused (recharging)", w and "not ready" in w[0], w)
w = t.set_directives([{"unit": "A1.1", "action": "ability", "ability": "war_cry"}], scene(104, POS))
check("war cry without the key: refused", w and "does not have it" in w[0], w)
w = t.set_directives([{"unit": "A1.2", "action": "ability", "ability": "rally"}], scene(105, POS))
check("ability directive for a normal unit: discarded", w and "not the general" in w[0], w)
w = t.set_directives([{"unit": "A1.1", "action": "ability", "ability": "dance"}], scene(106, POS))
check("unknown ability: refused", w and "unknown ability" in w[0], w)
check("the directive does not become a movement order", "A1.1" not in t.directives, t.directives)
schema = json.dumps(T.BATTLEPLAN_SCHEMA)
props = T.BATTLEPLAN_SCHEMA["properties"]["directives"]["items"]["properties"]
check("schema: action ability and the ability list", "ability" in props["action"]["enum"]
      and set(props["ability"]["enum"]) == set(GA.NAMES) and len(schema) > 100)

print("--- 8. learning from the bridge log ---")
logs = []
t = tactician(logs, keys=("com_rally",))
ga = t.gabil
for k in range(0, 40):
    plan, abil, st = step_lines(t, k, POS, {"A1.2": 150 if k < 20 else 60})
    if gen_lines(abil):
        break
check("rally sent", ga.used.get("com_rally") == 1, ga.used)
ga.report("A1.1", "com_rally", False, "ability failed: invalid special ability name")
check("a refused order is not a use", ga.used.get("com_rally") == 0, ga.used)
check("and waits %d s" % GA.BAD_RETRY_S, not ga.ready("com_rally", ga.last["com_rally"] + 30)
      and ga.ready("com_rally", ga.last["com_rally"] + 181), ga.bad)
ga.report("A1.1", "com_rally", False, "again")
check("second failure: off for good", not ga.ready("com_rally", 9999), ga.bad)
line = "09:37:43 [battle4f] order o=A1.1,ability,com_rally: ability failed: [string \"x\"]:646: invalid special ability name"
check("log line parsed (failure)", GA.parse_log_line(line) == ("A1.1", "com_rally", False,
      "ability failed: [string \"x\"]:646: invalid special ability name"), GA.parse_log_line(line))
check("log line parsed (success)", GA.parse_log_line("09:44:37 [battle4f] ability A1.1 com_rally") == ("A1.1", "com_rally", True, ""))
check("formations are not mistaken for general abilities", GA.parse_log_line("09:44:37 [battle4f] ability A1.2 dylans_test_2") is None)
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "twai_log.txt")
    open(p, "w").write("old line\n09:00:00 [battle4f] ability A1.1 com_old\n")
    tail = GA.LogTail(p, every_s=0)
    check("tail ignores what was there at the start", tail.poll(1.0) == [])
    with open(p, "a") as f:
        f.write("09:10:00 [battle4f] ability A1.1 com_rally\n" + line + "\nother\n")
    r = tail.poll(2.0)
    check("tail returns the new ability lines", [x[:3] for x in r] == [("A1.1", "com_rally", True), ("A1.1", "com_rally", False)], r)
    check("and nothing twice", tail.poll(3.0) == [])

print("--- 8b. probe and crash guard ---")
ga = GA.GenAbil()
check("a probe is sent once until the game accepted the key", ga.ready("com_rally", 0))
ga.used["com_rally"] = 1
ga.last["com_rally"] = 0
check("... not a second time before the answer", not ga.ready("com_rally", 500))
ga.report("A1.1", "com_rally", True)
check("... after 'ok' in the bridge log the normal rules apply", ga.ready("com_rally", 500))
with tempfile.TemporaryDirectory() as d:
    ga = GA.GenAbil(log=logs.append)
    ga.dir = d
    ga.guard_check()
    check("clean start: abilities on", not ga.disabled and ga.avail)
    st = scene(30, POS, {"A1.2": 50})
    tt = tactician(logs)
    tt.gabil.dir = d
    tt.gabil.avail = {"com_rally": "test"}
    for k in range(0, 40):
        step_lines(tt, k, POS, {"A1.2": 150 if k < 20 else 50})
    check("an unconfirmed key writes the 'trying' marker", os.path.exists(os.path.join(d, "twai_genabil_trying.txt")))
    tt.gabil.report("A1.1", "com_rally", True)
    check("the answer from the bridge removes it", not os.path.exists(os.path.join(d, "twai_genabil_trying.txt")))
    open(os.path.join(d, "twai_genabil_trying.txt"), "w").write("A1.1 com_rally tick 33\n")
    # bridge kept writing the state 60 s after the order: not a crash, the marker is just removed
    mt = os.path.getmtime(os.path.join(d, "twai_genabil_trying.txt"))
    open(os.path.join(d, "twai_state.txt"), "w").write("tick=1\n")
    os.utime(os.path.join(d, "twai_state.txt"), (mt + 60, mt + 60))
    gl = GA.GenAbil(log=logs.append)
    gl.dir = d
    gl.guard_check()
    check("state kept updating after the order: no crash, marker removed",
          not gl.disabled and not os.path.exists(os.path.join(d, "twai_genabil_trying.txt")))
    open(os.path.join(d, "twai_genabil_trying.txt"), "w").write("A1.1 com_rally tick 33\n")
    os.utime(os.path.join(d, "twai_state.txt"), (mt - 60, mt - 60))
    g2 = GA.GenAbil(log=logs.append)
    g2.dir = d
    g2.guard_check()
    check("a marker left from the last session: abilities off, bad marker written",
          g2.disabled and not g2.avail and os.path.exists(os.path.join(d, "twai_genabil_bad.txt"))
          and not os.path.exists(os.path.join(d, "twai_genabil_trying.txt")))
    g2.set_commander(["x=y"], {})
    check("set_commander does not switch it on again", not g2.avail)
    g3 = GA.GenAbil(log=logs.append)
    g3.dir = d
    g3.guard_check()
    check("the bad marker keeps them off in the next session", g3.disabled)
    os.remove(os.path.join(d, "twai_genabil_bad.txt"))
    open(os.path.join(d, "twai_genabil_off.txt"), "w").write("")
    g4 = GA.GenAbil(log=logs.append)
    g4.dir = d
    g4.guard_check()
    check("twai_genabil_off.txt switches them off by hand", g4.disabled)

print("--- 9. stand & fight ---")
t = tactician(keys=())
t.gabil.known = False
res = []
for k in range(0, 30):
    plan, abil, st = step_lines(t, k, POS, {"A1.2": 150 if k < 10 else 50})
    res += [l for l in abil if "com_we_stand_and_fight" in l]
check("A1.2 below 40 % in melee: no try (SN3c fix: Hastati have no stand & fight in active_abilities)", res == [], res)
t.gabil.report("A1.3", GA.STAND_KEY, False, "x")
t.gabil.report("A1.4", GA.STAND_KEY, False, "x")
check("two failures switch it off", t.gabil.stand_lines(scene(99, POS, {"A1.3": 10}), t, []) == [])

print("--- 10. briefing and prompt ---")
t = tactician(keys=("com_rally", "com_inspire_unit"))
st = scene(50, POS)
txt = t.briefing(st, ["test"], full=True)
check("the briefing tells Claude the abilities", "General abilities" in txt and "Rally ready" in txt, txt[:300])
import twai_general2 as G2
check("the prompt explains the directive", "second_wind" in G2.SYSTEM_PROMPT if hasattr(G2, "SYSTEM_PROMPT") else True)

print("--- 11. whole simulator battle (test_twai_tactics): reflexes run, nothing breaks ---")
import test_twai_tactics as TT
r = TT.run(os.path.join(MOD_CODE, "twai_units.json"))
gl = [l for l in r["abilities"] if l.startswith("o=A1.1,ability,com_")]
check("simulator battle runs through with the basic two abilities assumed", r["ticks"] > 100, r["ticks"])
check("the general used abilities in the battle (%d)" % len(gl), len(gl) >= 1, gl)
check("no more than the uses allow", len([l for l in gl if l.endswith("com_rally")]) <= 3
      and len([l for l in gl if l.endswith("com_inspire_unit")]) <= 3, gl)
print("      general_min_dist %.0f m, general men %.0f %%, own alive %d, foe alive %d, abilities %s" % (
    r["general_min_dist"], 100 * r["general_men"], r["own_alive"], r["foe_alive"], [l.split(",")[-1] for l in gl]))

print("\nRESULT z23: %s (%d errors)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(1 if fails else 0)
