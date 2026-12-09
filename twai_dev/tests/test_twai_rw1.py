"""test_twai_rw1.py - RW1: a unit leaves the field only with the withdraw order (white flag), never by walking away
(twai_retreat.py). Session 20261112_154020 (settlement defence, hold): Claude's moves at 15:51:49 (plan 5) marched the
army away and the endgame walked the general to the flee point. Scene: testdata/rw1_state_t399.txt (types from the
session's twai_state.txt, positions of tick 399 from twai_plans_log.txt plan 5), battle from rw1_prebattle.txt.
Start: python test_twai_rw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os

import twai_exec as X
import twai_general2 as G2
import twai_giveup as GU
import twai_retreat as RW
import twai_startplan as SP
import twai_tactics as T
import twai_retreat as _RT_PIN   # noqa: E402
_RT_PIN.CLAUDE_WD_BAL, _RT_PIN.CLAUDE_WD_LOSS = 100.0, 0.0   # owner 08.12.: Claude's withdraw plausibility check pinned open here

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(TD, "rw1_state_t399.txt"), "r", encoding="utf-8") as f:
    STATE = f.read()
with open(os.path.join(TD, "rw1_prebattle.txt"), "r", encoding="utf-8", errors="replace") as f:
    SESSION = T.battle_kind(kv=dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l))
FIELD_DEF = T.battle_kind(kv={"pb.battle_type": "land_normal", "pb.seige_battle": "false", "pb.naval_battle": "false",
                              "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})
PLAN5 = [{"unit": "A1.1", "action": "move", "x": 60, "z": 375, "seconds": 90},     # Claude at 15:51:49 (battle lost)
         {"unit": "A1.8", "action": "move", "x": 75, "z": 370, "seconds": 90},
         {"unit": "A1.9", "action": "move", "x": 45, "z": 370, "seconds": 90},
         {"unit": "A1.10", "action": "move", "x": 90, "z": 360, "seconds": 90}]
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick=399, caps=True):
    st = X.parse_state(STATE.replace("tick=399", "tick=%d" % tick))
    if not caps:
        st["caps"] = set()
    return st


def tactician(logs, battle, lvl="lost", caps=True):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (77.0, 172.0), (77.0, -128.0)      # posture defend, anchor [77, 172] (plan 5)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "line2", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
               "A1.7": "reserve", "A1.8": "missile", "A1.9": "missile", "A1.10": "missile"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = ({"withdraw", "rout"} if caps else set()), True
    t.battle = battle
    t.verdict.level, t.verdict.lost = lvl, lvl == "lost"
    return t


def unit(uid, typ, x, z, men=120, kind="inf", **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "men": men,
         "bearing": 0.0 if uid[0] == "A" else 180.0, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": typ == "Rom_General" and uid[0] == "A", "width": 20.0, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def endgame_scene(tick=500):
    us = [unit("A1.1", "Rom_General", 0, 300, 40, "cav"), unit("A1.2", "AOR_9_lucanian_hoplites", -40, 200, 30),
          unit("A1.3", "AOR_9_lucanian_hoplites", 40, 200, 30)]
    us += [unit("E1.%d" % i, "Rom_Hastati", -120 + 60 * i, 80, 160) for i in range(2, 6)]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


def endgame(battle, mode, logs=None):
    t = tactician(logs if logs is not None else [], battle, "lost")
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
    t.map_bounds = (-1000.0, 1000.0, -1000.0, 1000.0)
    t.endgame = mode
    t.personality = {"aggression": {"flight": 2, "cautious": 5, "strike": 8}[mode]}   # update_endgame keeps the mode
    st = endgame_scene()
    return t, st, t.endgame_group(st, st["by_id"]["A1.1"], t.foes(st))


print("--- hold (the session's settlement defence)")
L = []
t = tactician(L, SESSION)
check("session battle: settlement defend, hold profile also without hopeless (%s)" % GU.text(GU.profile(t)),
      GU.profile(t)["after"] == "hold" and GU.hold_profile(t) and not GU.hold_now(t))
st = scene()
w = t.set_directives(list(PLAN5), st)
check("plan 5 moves away from the enemy (battle lost) are refused: no directive, nobody withdrawn",
      not t.directives and not t.withdrawn and len([x for x in w if "hold" in x]) == 4, (t.directives, w))
check("log and note: 'hold: units fight on'", any("refused: A1.1 move to (60, 375)" in l and "fight on" in l for l in L), L)
w = t.set_directives([{"unit": "A1.4", "action": "withdraw"}], st)
check("withdraw directive refused in hold", not t.withdrawn and any("withdraw refused" in x for x in w), w)
groups = []
for k in range(3):
    t.wd_pass, t.kick = set(), set()
    plan, _ = t.step(scene(400 + k))
    groups += (plan or {}).get("groups", [])
check("step in hold: no withdraw group, no march of A1.1 to (60, 375)",
      not any(g["task"] == "withdraw" for g in groups)
      and not any(g.get("to") and abs(g["to"][1] - 375) < 5 for g in groups), [g["name"] for g in groups])

print("--- withdraw profile (same scene as a field defence)")
L = []
t = tactician(L, FIELD_DEF)
w = t.set_directives(list(PLAN5[:1]), st)
check("move A1.1 to (60, 375) while lost = retreat: A1.1 withdraws, no directive",
      "A1.1" in t.withdrawn and "A1.1" not in t.directives and any("withdraws from the field instead" in x for x in w), w)
used = set()
g = RW.withdrawn_groups(t, st, t.foes(st), used)
check("withdrawn_groups emits the withdraw group", [x["name"] for x in g] == ["Withdraw A1.1"] and "A1.1" in used, g)
t.set_directives([{"unit": "A1.8", "action": "withdraw"}], st)
check("Claude's withdraw for A1.8: withdrawn, log 'white flag'", "A1.8" in t.withdrawn
      and any("A1.8 leaves the battlefield (Claude: withdraw, white flag)" in l for l in L), L[-3:])
t3 = tactician([], FIELD_DEF, "critical")       # critical, not hopeless: no other withdraw emitter runs
t3.set_directives([{"unit": "A1.1", "action": "withdraw"}, {"unit": "A1.8", "action": "withdraw"}], st)   # WD3: a move away
# at critical (not lost) stays a move now, so both units get Claude's withdraw action
groups = []
for k in range(2):
    t3.wd_pass, t3.kick = set(), set()
    t3.step(scene(400 + k))
    groups.append([x["name"] for x in t3.last_groups if x["task"] == "withdraw"])
check("step sends both withdraw groups every tick outside the hopeless mode (hopeless %s)" % getattr(t3, "hopeless", False),
      not getattr(t3, "hopeless", False) and all("Withdraw A1.1" in n and "Withdraw A1.8" in n for n in groups), groups)
t2 = tactician([], FIELD_DEF, "even")
t2.set_directives([dict(PLAN5[2])], st)
check("normal move in an even battle stays a move", "A1.9" in t2.directives and not t2.withdrawn, t2.directives)
t2 = tactician([], FIELD_DEF, "lost")
t2.set_directives([{"unit": "A1.9", "action": "move", "x": 80, "z": 200}], st)
check("lost, but a move towards the enemy stays a move", "A1.9" in t2.directives and not t2.withdrawn, t2.directives)
t2 = tactician([], FIELD_DEF, "lost", caps=False)
w = t2.set_directives([{"unit": "A1.8", "action": "withdraw"}], scene(caps=False))
check("bridge without withdraw call: refused, the unit fights on", not t2.withdrawn and any("no withdraw call" in x for x in w), w)
w = t2.set_directives([{"unit": "A1.2", "action": "withdraw"}], st)
check("withdraw for a routing unit is discarded", not t2.withdrawn and any("discarded" in x for x in w), w)

print("--- endgame mode of the general")
t, est, g = endgame(SESSION, "flight")
gg = t.general_groups(est, t.foes(est), [], (0.0, 0.0), (0.0, -1.0), (1.0, 0.0), set())
check("flight in hold: no group from the endgame, no 'General retreat', not withdrawn (he fights on)",
      g is None and t.endgame == "flight" and not any(x["name"] == "General retreat" for x in gg)
      and not any(x["task"] == "withdraw" for x in gg) and not t.withdrawn, (g, t.endgame, gg))
t, est, g = endgame(FIELD_DEF, "flight")
check("flight in a field battle: withdraw (white flag)", g and g["task"] == "withdraw" and "A1.1" in t.withdrawn, g)
t, est, g = endgame(FIELD_DEF, "cautious")
c = (0.0, 200.0)
fp = t.flee_point(est["by_id"]["A1.1"], t.foes(est))
check("cautious without a target: behind the own line (%s), not at the flee point %s" % (g and g.get("to"), fp),
      g and g["name"] == "General endgame cover" and abs(T.dist(tuple(g["to"]), c) - RW.RW_COVER_M) < 1.0
      and g["to"][1] > c[1] and T.dist(tuple(g["to"]), fp) > 50, g)
out = {}
for b in (SESSION, FIELD_DEF):
    t = tactician([], b, "even")
    us = [unit("A1.1", "Rom_General", 0, 0, 40, "cav"), unit("E1.2", "Rom_Equites", 0, 60, 80, "cav")]
    s2 = {"tick": 600, "units": us, "by_id": {u["id"]: u for u in us}, "caps": {"withdraw", "rout"}}
    out[b["battle_type"]] = t.general_withdraw(s2, us[0], [us[1]], [us[0]])
check("general alone: never withdraws in a hold profile (not hopeless), still in the field profile",
      out[SESSION["battle_type"]] is None and (out["land_normal"] or {}).get("task") == "withdraw", out)

print("--- kept: R2, schema and prompt")
t = tactician([], FIELD_DEF)
t.hopeless = True
us = [unit("A1.4", "3c_Ala_Alani_Horse_Skirmishers", -300, 450, 60, "cav", ammo=300.0, range=130),
      unit("E1.2", "Rom_Hastati", -300, 560, 160)]
s3 = {"tick": 700, "units": us, "by_id": {u["id"]: u for u in us}, "caps": {"withdraw", "rout", "skirmish"}}
t.caps = s3["caps"]
gs = t.hopeless_groups(s3, [us[1]], set())
check("R2: hopeless missile cavalry still shoots and rides (no withdraw)",
      [x["name"] for x in gs] == ["Hopeless cav A1.4"] and "A1.4" not in t.withdrawn, gs)
gp = G2.build_system_prompt("normal", os.path.join(MOD_CODE, "rules.md"), os.path.join(MOD_CODE, "strategy.md"))
sp, _ = SP.build_system_prompt("normal", SESSION, MOD_CODE)
check("schema has the action withdraw; both prompts say 'withdraw action (white flag)' and hold",
      "withdraw" in SP.schema(t)["properties"]["directives"]["items"]["properties"]["action"]["enum"]
      and RW.PROMPT_NOTE in gp and RW.PROMPT_NOTE in sp and "withdraw towards the own side" not in gp
      and "pull a unit out of a lost fight" not in gp and "withdraw (the unit leaves the field, white flag" in gp)

print("--- switch off: old behaviour")
RW.RETREAT_WD_ON = False
try:
    res = {}
    for b in (SESSION, FIELD_DEF):
        t = tactician([], b)
        t.set_directives(list(PLAN5[:1]), st)
        res[b["battle_type"]] = ("A1.1" in t.directives, bool(t.withdrawn))
    check("off: the retreat move is a plain directive again (hold and field)", all(v == (True, False) for v in res.values()), res)
    t, est, g = endgame(SESSION, "flight")
    t2, est, g2 = endgame(FIELD_DEF, "cautious")
    gp = G2.build_system_prompt("normal", os.path.join(MOD_CODE, "rules.md"), os.path.join(MOD_CODE, "strategy.md"))
    check("off: endgame walks to the flee point, no withdraw in the schema, old prompt",
          g and g["name"] == "General retreat" and g2 and g2["name"] == "General retreat"
          and "withdraw" not in SP.schema(t)["properties"]["directives"]["items"]["properties"]["action"]["enum"]
          and RW.PROMPT_NOTE not in gp and "withdraw towards the own side" in gp, (g, g2))
finally:
    RW.RETREAT_WD_ON = True

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT rw1: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
