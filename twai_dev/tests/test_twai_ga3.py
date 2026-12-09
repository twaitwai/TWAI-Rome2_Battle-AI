"""test_twai_ga3.py - GA3: general abilities in all battles (twai_genabil.py, switch GA3_ON).
Game test 20261207_114542 battle D (owner 07.12.): com_rally accepted 12:53, refused 13:00 with "does not support this
special ability" and dropped by GA2 for the battle (com_inspire_unit the same); the first rally fired on A1.6 at 138/150
men (men lost in 10 s, H1 said "break 33 steady"). Checks: a refusal after an accepted use is "not ready or used up"
(retry, 3 in a row = off), a first-try refusal gets one retry after 60 s, owner cooldowns, rally on H1 morale of
important units or 2+ units, inspire when 2+ units in melee need it, no rally and inspire on the same units within
60 s, full Tactician.step guard with the switch on and off. Start: python test_twai_ga3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_genabil as GA
# GA3 fix 09.12.: these checks test the GA3 rules, not the inspire reach: old 75 m and no target limit (see test_twai_ga3_fix.py)
GA.GA3_INSPIRE_RANGE_M = 75.0
GA.GA3_INSPIRE_TARGETS = {}
GA.GA3_INSPIRE_TARGETS_DEFAULT = 99
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
DEFAULT_ON = GA.GA3_ON


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.1": ("Gre_Bronze_Shield_Pike", "inf"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Gre_Bronze_Shield_Pike", "inf")}
NOT_SUPP = ("13:00:47 [battle4f] order A1.1,ability,com_rally: ability failed: [string \"twai/twai_battle4f.lua\"]:967: "
            "calling 'perform_special_ability' on bad self (error: unit '1' does not support this special ability)")
TEXT = GA.parse_log_line(NOT_SUPP)[3] if GA.parse_log_line(NOT_SUPP) else GA.GA2_TEXT


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


POS = {"A1.1": (0, -75), "A1.2": (-20, -10), "A1.3": (25, -12), "A1.4": (0, -30),
       "E1.1": (-20, 5), "E1.2": (25, 3), "E1.3": (300, 300)}


def scene(tick, men=None, pos=POS, routing=()):
    men = men or {}
    us = [unit(k, x, z, men.get(k, 150)) for k, (x, z) in pos.items()]
    for u in us:
        u["routing"] = u["id"] in routing
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


class FakeH1:
    def __init__(self, scores):
        self.s = scores

    def score(self, uid):
        return self.s.get(uid, 10)

    def level(self, uid):
        return 2


def tactician(logs, keys=("com_rally", "com_inspire_unit"), roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = roles or {"A1.1": "general", "A1.2": "line2", "A1.3": "line2", "A1.4": "line2"}
    t.gabil.avail = {k: "test" for k in keys}
    t.gabil.known = True
    t.gabil.probe = set()
    return t


def reflex_keys(t, tick, scores, men=None, pos=POS):
    """One GenAbil.lines call on a fixed scene with a fake H1; returns the sent keys."""
    st = scene(tick, men, pos)
    for u in st["units"]:
        t.init_men.setdefault(u["id"], 150)
    t.h1 = FakeH1(scores) if scores is not None else None
    foes = [u for u in st["units"] if u["side"] == "E"]
    return [l.split(",")[-1] for l in t.gabil.lines(st, t, foes)]


def send(ga, key, tick):
    ga.used[key] = ga.used.get(key, 0) + 1
    ga.last[key] = tick


GA.GA3_ON = True
print("--- 1. battle D: rally accepted, refused 7 min later")
logs = []
ga = tactician(logs).gabil
send(ga, "com_rally", 100)
ga.report("A1.1", "com_rally", True)
send(ga, "com_rally", 540)
ga.report("A1.1", "com_rally", False, TEXT)
check("1a: the refused rally stays in Claude's list (no GA2 drop)", "com_rally" in ga.avail and
      not any(l.startswith("GA2:") for l in logs), logs[-2:])
check("1b: logged as not ready or used up", any("GA3: com_rally refused after 1 accepted uses (not ready or used up"
                                                 in l for l in logs), logs[-1:])
check("1c: the refusal was not a use, the cooldown counts from the activation", ga.used["com_rally"] == 1 and
      ga.last["com_rally"] == 100, (ga.used, ga.last))
check("1d: retry after the 60 s floor (600), not earlier", not ga.ready("com_rally", 599) and ga.ready("com_rally", 600),
      ga.ga3.get("com_rally"))
send(ga, "com_rally", 600)
ga.report("A1.1", "com_rally", False, TEXT)
send(ga, "com_rally", 660)
ga.report("A1.1", "com_rally", False, TEXT)
check("1e: three refusals in a row: off for the battle", ga.ga3["com_rally"]["off"] and not ga.ready("com_rally", 2000)
      and any("refused 3 times in a row" in l for l in logs), logs[-1:])

print("--- 2. streak, first try, cooldowns, uses")
logs = []
ga = tactician(logs).gabil
send(ga, "com_rally", 0)
ga.report("A1.1", "com_rally", True)
send(ga, "com_rally", 200)
ga.report("A1.1", "com_rally", False, TEXT)
send(ga, "com_rally", 260)
ga.report("A1.1", "com_rally", True)
check("2a: an accepted use clears the refusal streak", ga.ga3["com_rally"]["streak"] == 0 and
      ga.ga3["com_rally"]["ok"] == 2, ga.ga3["com_rally"])
send(ga, "com_inspire_unit", 300)
ga.report("A1.1", "com_inspire_unit", False, TEXT)
check("2b: a refusal on the very first try: kept, one retry after 60 s", "com_inspire_unit" in ga.avail and
      not ga.ready("com_inspire_unit", 359) and ga.ready("com_inspire_unit", 360), ga.ga3.get("com_inspire_unit"))
send(ga, "com_inspire_unit", 360)
ga.report("A1.1", "com_inspire_unit", False, TEXT)
check("2c: the second first-try refusal: GA2 drops it (not supported)", "com_inspire_unit" not in ga.avail and
      any(l.startswith("GA2: com_inspire_unit") for l in logs), logs[-1:])
ga2 = tactician([]).gabil
send(ga2, "com_inspire_unit", 100)
ga2.report("A1.1", "com_inspire_unit", True)
check("2d: inspire cooldown 230 s from the activation (owner 07.12.)", not ga2.ready("com_inspire_unit", 329) and
      ga2.ready("com_inspire_unit", 330))
for k in range(4):
    send(ga2, "com_rally", 1000 + 200 * k)
    ga2.report("A1.1", "com_rally", True)
check("2e: no fixed use limit (4 accepted rallies, the 5th is ready after 175 s)", ga2.ready("com_rally", 1600 + 175) and
      not ga2.ready("com_rally", 1600 + 174), ga2.used)
check("2f: owner values as constants, switch on by default", GA.GA3_CD["com_rally"] == 175.0 and GA.GA3_CD["com_inspire_unit"] == 230.0 and
      GA.GA3_ACTIVE_S == 60.0 and GA.GA3_REFUSE_MAX == 3 and DEFAULT_ON is True)

print("--- 3. rally on morale, important units first")
t = tactician([], roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line2", "A1.4": "line2"})
check("3a: battle D: line 1 at 138/150 in melee, break 33 steady: no rally",
      "com_rally" not in reflex_keys(t, 10, {"A1.2": 33}, men={"A1.2": 138}))
t = tactician([], roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line2", "A1.4": "line2"})
check("3b: line 1 at break 60 (morale drops): rally", reflex_keys(t, 10, {"A1.2": 60}) == ["com_rally"])
t = tactician([])
check("3c: one line 2 unit at break 75 alone: no rally (sparingly)", "com_rally" not in reflex_keys(t, 10, {"A1.3": 75}))
t = tactician([])
check("3d: two units at break 75 at once: rally", reflex_keys(t, 10, {"A1.3": 75, "A1.4": 72}) == ["com_rally"])
t = tactician([])
t.elevated = lambda u: True if u["id"] == "A1.4" else None
wall = reflex_keys(t, 10, {"A1.4": 60})
t = tactician([])
t.siege_roles = {"A1.3": ("block", "West gate")}
block = reflex_keys(t, 10, {"A1.3": 60})
check("3e: a unit on the wall or a gate block holder at break 60: rally", wall == ["com_rally"] and
      block == ["com_rally"], (wall, block))
t = tactician([], roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line2", "A1.4": "line2"})
check("3f: without H1 the old waver rule decides (line 1 at 40 % in melee)",
      reflex_keys(t, 10, None, men={"A1.2": 60}) == ["com_rally"])
GA.GA3_ON = False
t = tactician([])
old = reflex_keys(t, 10, {"A1.2": 33}, men={"A1.2": 80})
GA.GA3_ON = True
t = tactician([])
new = reflex_keys(t, 10, {"A1.2": 33}, men={"A1.2": 80})
check("3g: 80/150 at break 33: the old rule rallied on men, GA3 does not", "com_rally" in old and
      "com_rally" not in new, (old, new))

print("--- 4. inspire and the 60 s overlap")
t = tactician([], keys=("com_inspire_unit",))
two_l2 = reflex_keys(t, 10, {"A1.2": 20, "A1.3": 20})
t = tactician([], keys=("com_inspire_unit",), roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line1"})
two_l1 = reflex_keys(t, 10, {"A1.2": 20, "A1.3": 20})
check("4a: two steady units in melee: no inspire (line 2, and owner 07.12. also two healthy line 1 units)",
      two_l2 == [] and two_l1 == [], (two_l2, two_l1))
t = tactician([], keys=("com_inspire_unit",), roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line2"})
check("4b: line 1 and a shaken unit in melee: inspire", reflex_keys(t, 10, {"A1.3": 45}) == ["com_inspire_unit"])
logs = []
t = tactician(logs, roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"})
first = reflex_keys(t, 10, {"A1.3": 45})
held = reflex_keys(t, 25, {"A1.2": 60})
check("4c: battle D: inspire at 12:53:10 on the melee units, rally 15 s later on one of them is held back",
      first == ["com_inspire_unit"] and held == [] and any("GA3: com_rally held back: inspire" in l for l in logs),
      (first, held, logs[-2:]))
later = reflex_keys(t, 71, {"A1.2": 60})
check("4d: the rally comes after the 60 s; the hold-back was logged once", later == ["com_rally"] and
      sum("held back" in l for l in logs) == 1, later)

print("--- 5. full Tactician.step guard (bridge answers through parse_log_line and report), switch on and off")
OK_LINE = "12:53:26 [battle4f] ability A1.1 com_rally"
res = {}
for on in (True, False):
    GA.GA3_ON = on
    logs = []
    t = tactician(logs, roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"})
    err, rally = None, []
    try:
        for k in range(0, 700):
            st = scene(k, {"A1.2": max(60, 150 - 2 * k), "A1.3": max(60, 150 - 2 * k)}, routing=("A1.4",))
            plan, abil = t.step(st)    # A1.4 routes next to the general the whole time: the rally reflex wants to fire
            if any(l.endswith(",ability,com_rally") for l in (abil or [])):
                rally.append(k)
                line = OK_LINE if len(rally) == 1 else NOT_SUPP      # 1st accepted, later ones refused
                r = GA.parse_log_line(line)
                t.gabil.report(r[0], r[1], r[2], r[3])
    except Exception as ex:  # noqa
        err = repr(ex)
    res[on] = (err, rally)
check("5a: GA3 on: after one accepted rally a refused one is retried, 3 refusals in a row stop it",
      res[True][0] is None and len(res[True][1]) == 4, res[True])
check("5b: GA3 off (old GA2): the first refusal drops the rally for the battle", res[False][0] is None and
      len(res[False][1]) == 2, res[False])
GA.GA3_ON = True
t = tactician([])
t.h1 = FakeH1({"A1.3": 80})
t.b2b = __import__("twai_breakuse").BreakUse()
far = {"A1.1": (0, -130), "A1.2": (-20, -10), "A1.3": (25, -12), "E1.1": (-20, 60), "E1.2": (25, 60), "E1.3": (300, 300)}
st = scene(10, pos=far)
for u in st["units"]:
    t.init_men.setdefault(u["id"], 150)
foes = [u for u in st["units"] if u["side"] == "E"]
g = st["by_id"]["A1.1"]
no_step = t.gabil.step_spot(g, (0, -130), st, t, foes)
t.roles["A1.3"] = "line1"
step = t.gabil.step_spot(g, (0, -130), st, t, foes)
check("5c: the general steps up only to an important low unit (line 2 at break 80 alone: no step-up)",
      no_step is None and step is not None, (no_step, step))
GA.GA3_ON = DEFAULT_ON

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
