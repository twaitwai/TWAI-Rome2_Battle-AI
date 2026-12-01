"""test_twai_el2.py - EL2: elephant shock doctrine (twai_elshock.py, hook in twai_elephant.py). Synthetic situations
(positions in metres, types from twai_units.json), always through Tactician.step so that F3, H2, F5, SP1 and the other
filters on the final groups have run. Fix 21.11.: follows the line without a target. Start: python twai_dev\\tests\\test_twai_el2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_combatstate as CS
import twai_elshock as ES
import twai_tactics as T
import twai_giveup as GU
GU.GIVEUP_ON = False   # as test_twai_1111b: no GU1 profiles in these small scenes
__import__("twai_elescort").EL3_ON = False   # EL3 23.11.: EL2 scenes charge alone (no backup rule, test_twai_el3)
__import__("twai_cmdeleph").CMD9A_ON = False   # CMD9a 24.11.: no timing gate on free targets (test_twai_cmd9a)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

ELE = "MERC_Syri_Mercenary_Elephants_Start"
TYP = {"gen": ("Rom_General", "cav"), "pike": ("Gre_Bronze_Shield_Pike", "inf"), "hast": ("Rom_Hastati", "inf"),
       "cit": ("GAR_Gre_Armed_Citizens", "inf"), "eq": ("Rom_Equites", "cav"), "ele": (ELE, "ranged"),
       "rgen": ("Gre_Royal_Cav", "cav"), "vel": ("Rom_Velites", "ranged")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=70, bearing=None, routing=False):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": routing, "moving": False, "visible": True, "ammo": 400 if kind == "ranged" else None,
            "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False,
            "range": 180.0 if typ == "ele" else None, "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


def tactician(roles, logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def grp(t, uid):
    return next((g for g in t.last_groups if uid in g["units"]), None)


class FakeH1(CS.CombatState):
    """H1 with a fixed level and break score for the elephant A1.9."""
    def __init__(self, lvl, sc):
        CS.CombatState.__init__(self)
        self.f = (lvl, sc)

    def level(self, uid):
        return self.f[0] if uid == "A1.9" else CS.CombatState.level(self, uid)

    def score(self, uid):
        return self.f[1] if uid == "A1.9" else CS.CombatState.score(self, uid)


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left",
         "A1.6": "line2", "A1.7": "reserve", "A1.8": "line1", "A1.9": "hammer_right"}
GEN = unit("A1.1", "gen", 0, -250, 35)
FAR_FIGHT = [unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150)]   # fight_on, out of reach


def run(units, tick=100, roles=ROLES, logs=None, t=None):
    logs = [] if logs is None else logs
    t = t or tactician(roles, logs)
    t.step(scene(tick, units))
    return t, logs


print("--- 1. target choice: frontal charges allowed, never pikes from the front, no cavalry")
t, L = run([GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "hast", 60, 60, 160)] + FAR_FIGHT)
g = grp(t, "A1.9")
check("frontal charge into free Hastati (spears, bonus 17): straight in, melee (%s)" % (g and g.get("target")),
      g is not None and g["task"] == "attack" and g.get("target") == "E1.2" and not g.get("attack_from") and g.get("melee"), g)
check("group 'Elephant EL2 A1.9' kept on the final groups (F3/H2 did not re-angle it)",
      g is not None and g["name"] == "Elephant EL2 A1.9", g)
check("log 'EL2: A1.9 charges E1.2 (...)' with the reason", any(l.startswith("EL2: A1.9 charges E1.2 (") for l in L), L[-4:])
t, L = run([GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.3", "cit", 60, 60, 150)] + FAR_FIGHT)
check("frontal charge into swords/citizens", (grp(t, "A1.9") or {}).get("target") == "E1.3", grp(t, "A1.9"))
t, L = run([GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.6", "pike", 60, 60, 150), unit("E1.4", "rgen", 120, 40, 60)]
           + FAR_FIGHT)
g = grp(t, "A1.9")
check("pikes facing it and free cavalry only: no charge, it holds or follows the line (%s)" % (g and g["task"]),
      g is not None and g["task"] in ("halt", "move") and g.get("target") not in ("E1.6", "E1.4"), g)
t, L = run([GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.6", "pike", 60, 70, 150, bearing=90.0)] + FAR_FIGHT)
g = grp(t, "A1.9")
check("pikes seen from the side: charged straight in from where it stands (%s)" % (g and g.get("attack_from")),
      g is not None and g.get("target") == "E1.6" and not g.get("attack_from"), g)

print("--- 2. stays in the melee, leaves only when about to break")
own = [GEN, unit("A1.9", "ele", 60, 0, 13), unit("A1.2", "cit", 40, 30, 90)]   # A1.2 fights E1.3 too
foe = [unit("E1.3", "cit", 60, 20, 150), unit("E1.6", "cit", 60, 140, 150)]
L = []
t = tactician(ROLES, L)
seq = []
for k in range(40):
    t.step(scene(100 + k, own + foe))
    g = grp(t, "A1.9")
    seq.append((g["task"], g.get("target")))
check("40 s in the melee with E1.3, another own unit on it too: attack E1.3 every tick (E1 left after 10 s)",
      set(seq) == {("attack", "E1.3")}, set(seq))
check("note 'stays in the melee' and one log 'EL2: A1.9 in melee with E1.3: stays in until it routs'",
      "stays in the melee with E1.3" in t.notes.get("A1.9", "")
      and sum(1 for l in L if l.startswith("EL2: A1.9 in melee with E1.3: stays in")) == 1, t.notes.get("A1.9"))
t.h1 = FakeH1(4, 40)
t.step(scene(140, own + foe))
check("wavering with break 40: still stays in", (grp(t, "A1.9") or {}).get("target") == "E1.3", grp(t, "A1.9"))
t.h1 = FakeH1(4, 75)
t.step(scene(141, own + foe))
g = grp(t, "A1.9")
check("break 75 (near break): leaves to the free side ('Elephant out')", g is not None and g["task"] == "move"
      and g["name"].startswith("Elephant out") and any("leaves the melee with E1.3 (about to break)" in l for l in L), g)
t.h1 = FakeH1(4, 60)
for k in range(16):
    t.step(scene(142 + k, own + foe))
g = grp(t, "A1.9")
check("after the way out, break 60: rests, no new charge (%s)" % (g and g["name"]),
      g is not None and g["task"] == "halt" and g["name"].startswith("Elephant EL2 rests"), g)

L = []
t = tactician(ROLES, L)
t.h1 = FakeH1(3, 60)
own = [GEN, unit("A1.9", "ele", 60, 0, 13)] + FAR_FIGHT
t.step(scene(100, own + [unit("E1.3", "cit", 60, 20, 150), unit("E1.6", "cit", 60, 120, 150)]))
t.step(scene(101, own + [unit("E1.3", "cit", 60, 30, 40, routing=True), unit("E1.6", "cit", 60, 120, 150)]))
g = grp(t, "A1.9")
check("worn (level 3, break 60) without an exit: stays in, then charges E1.6 after the rout, no rest (%s)" % (
      g and g.get("target")), g is not None and g.get("target") == "E1.6" and not any("rests" in l for l in L), g)

print("--- 3. helpers on the elephant's enemy")
own = [unit("A1.1", "gen", 100, -20, 35), unit("A1.9", "ele", 60, 0, 13), unit("A1.4", "cit", 60, -80, 90),
       unit("A1.5", "eq", 140, -30, 60), unit("A1.6", "cit", -60, -40, 90), unit("A1.7", "cit", 60, -30, 90),
       unit("A1.8", "cit", -20, 40, 90)]
foe = [unit("E1.3", "cit", 60, 20, 150), unit("E1.6", "cit", -20, 60, 150)]
t, L = run(own + foe)
hel = [g for g in t.last_groups if g["name"].startswith("EL2 help")]
ids = sorted(g["units"][0] for g in hel)
check("at most EL2_HELP_MAX = %d helpers, the nearest free ones (A1.4 foot, A1.5 riders): %s" % (ES.EL2_HELP_MAX, ids),
      ids == ["A1.4", "A1.5"], [(g["name"], g.get("target")) for g in t.last_groups])
check("helpers attack E1.3 from the flank or rear on the final groups",
      len(hel) == 2 and all(g["task"] == "attack" and g["target"] == "E1.3" and g.get("attack_from") in ("flank", "rear")
                            for g in hel) and len({g["attack_from"] for g in hel}) == 2, hel)
check("not the general, not the reserve, not a unit fighting another enemy",
      not any(x in ids for x in ("A1.1", "A1.7", "A1.8")), ids)
check("log 'EL2: A1.9 in melee with E1.3: helper A1.4 sent ...'",
      any(l.startswith("EL2: A1.9 in melee with E1.3: helper A1.4 sent") for l in L), [l for l in L if "EL2" in l])
L2 = []
t2 = tactician(ROLES, L2)
t2.withdrawn.add("A1.4")
t2.step(scene(100, own + foe))
ids2 = sorted(g["units"][0] for g in t2.last_groups if g["name"].startswith("EL2 help"))
check("a withdrawn unit is no helper: A1.5 and A1.6 instead (%s)" % ids2, ids2 == ["A1.5", "A1.6"], ids2)

print("--- 1./2. next target after the rout")
own = [GEN, unit("A1.9", "ele", 60, 0, 13)] + FAR_FIGHT
L = []
t = tactician(ROLES, L)
t.step(scene(100, own + [unit("E1.3", "cit", 60, 20, 150), unit("E1.6", "cit", 60, 120, 150)]))
t.step(scene(101, own + [unit("E1.3", "cit", 60, 30, 40, routing=True), unit("E1.6", "cit", 60, 120, 150)]))
g = grp(t, "A1.9")
check("E1.3 routs: it charges E1.6 next (%s)" % (g and g.get("target")), g is not None and g.get("target") == "E1.6"
      and any(l == "EL2: A1.9: E1.3 routs, next charge" for l in L), (g, [l for l in L if "EL2" in l]))

print("--- 4. chase")
L = []
t = tactician(ROLES, L)
gave = None
for k in range(30):
    t.step(scene(100 + k, [GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "cit", 60, 150, 150)] + FAR_FIGHT))
    if gave is None and any(l.startswith("EL2: A1.9 gives up E1.2") for l in L):
        gave = k
check("blocked (no metre gained): given up after EL2_STUCK_S = %d s (%s), 'unreachable'" % (ES.EL2_STUCK_S, gave),
      gave is not None and ES.EL2_STUCK_S <= gave <= ES.EL2_STUCK_S + 2 and any("unreachable" in l for l in L), L[-3:])
L = []
t = tactician(ROLES, L)
seq = []
for k in range(86):
    t.step(scene(100 + k, [GEN, unit("A1.9", "ele", 60, float(k), 13), unit("E1.2", "cit", 60, 200, 150)] + FAR_FIGHT))
    seq.append((grp(t, "A1.9") or {}).get("target"))
check("closing in at 1 m/s on a target 200 m away: still chased after 85 s (E1 gave up at about 79 s)",
      seq[-1] == "E1.2" and not any("gives up" in l for l in L), (seq[-1], [l for l in L if "EL2" in l][-2:]))
L = []
t = tactician(ROLES, L)
t.step(scene(100, [GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "cit", 60, 220, 150)] + FAR_FIGHT))
t.step(scene(101, [GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "cit", 60, 220, 150),
                   unit("E1.7", "cit", 120, 40, 150)] + FAR_FIGHT))
g = grp(t, "A1.9")
check("a much nearer enemy replaces the far one (%s)" % (g and g.get("target")), g is not None and g.get("target") == "E1.7"
      and any(l.startswith("EL2: A1.9 takes the nearer E1.7 instead of E1.2") for l in L), [l for l in L if "EL2" in l])
L = []
t = tactician(ROLES, L)
t.step(scene(100, [GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "cit", 60, 200, 150)] + FAR_FIGHT))
for k in range(1, 101):   # the elephant routs for 100 s, then rallies where it was
    t.step(scene(100 + k, [GEN, unit("A1.9", "ele", 60, 0, 13, routing=True), unit("E1.2", "cit", 60, 200, 150)] + FAR_FIGHT))
t.step(scene(201, [GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "cit", 60, 200, 150)] + FAR_FIGHT))
check("after a rout of 100 s: fresh charge, no 'gives up ... no contact after' (game 18.11.: 114 s)",
      not any("gives up" in l for l in L) and sum(1 for l in L if l.startswith("EL2: A1.9 charges E1.2")) == 2,
      [l for l in L if "EL2" in l])

print("--- Claude's directive and switch off")
L = []
t = tactician(ROLES, L)
t.directives["A1.9"] = ({"unit": "A1.9", "action": "attack", "target": "E1.2"}, 200, 100)
t.step(scene(100, [GEN, unit("A1.9", "ele", 60, 0, 13), unit("E1.2", "hast", 60, 60, 160),
                   unit("E1.3", "cit", 160, 30, 150)] + FAR_FIGHT))
g = grp(t, "A1.9")
check("Claude's attack on free Hastati facing it is taken over (E1 dropped it)", g is not None and g.get("target") == "E1.2"
      and not any("dropped" in l for l in L), (g, L[-3:]))
LINE = [GEN, unit("A1.2", "pike", 0, 40, 90), unit("A1.3", "pike", -40, 40, 90), unit("A1.9", "ele", 60, 0, 13),
        unit("E1.4", "rgen", 150, 40, 60), unit("E1.2", "hast", 0, 60, 160)]
t, L = run(LINE)
g = grp(t, "A1.9")
check("switch on: Hastati bound by the own line, straight in (%s)" % (g and g.get("attack_from")),
      g is not None and g.get("target") == "E1.2" and not g.get("attack_from") and g["name"] == "Elephant EL2 A1.9", g)
ES.ELSHOCK_ON = False
t, L = run(LINE)
g = grp(t, "A1.9")
check("switch off: E1 as before (group 'Elephant A1.9', no EL2 log; Hastati no longer side or rear only, large.3 25.11.)",
      g is not None and g["name"] == "Elephant A1.9" and not any("EL2" in l for l in L), g)
ES.ELSHOCK_ON = True

print("--- fix 21.11.: no target within reach, fight on: follows the line (game 20261121_101943, A1.9 held 80 s)")
import twai_front2 as F2   # noqa: E402
FOL = [GEN, unit("A1.9", "ele", 60, -200, 13), unit("A1.6", "cit", 0, 100, 90), unit("A1.4", "cit", -100, 0, 90),
       unit("E1.5", "cit", 0, 130, 150)]                        # A1.6 fights E1.5, 335 m from the elephant
_FOLLOW0 = ES.EL2_FOLLOW_ON
ES.EL2_FOLLOW_ON = True    # the follow checks set the switch themselves (module default may be False)
try:
    L = []
    t = tactician(ROLES, L)
    for k in range(3):
        t.step(scene(100 + k, FOL))
    g = grp(t, "A1.9")
    check("follows behind the own unit nearest the enemy: move to (0, 70), 30 m behind A1.6 (%s)" % (g and g.get("to")),
          g is not None and g["task"] == "move" and abs(g["to"][0]) < 1.0 and abs(g["to"][1] - 70.0) < 1.0
          and "follows the line behind A1.6" in t.notes.get("A1.9", ""), g)
    check("group 'Elephant EL2 follows A1.6' (prefix kept by F2 KEEP_PREFIX), one log line in 3 ticks",
          g is not None and g["name"] == "Elephant EL2 follows A1.6" and any(g["name"].startswith(k) for k in F2.KEEP_PREFIX)
          and sum(1 for l in L if l == "EL2: A1.9 no target within 250 m: follows the line behind A1.6 (276 m)") == 1,
          (g, [l for l in L if "EL2" in l]))
    t.step(scene(103, FOL + [unit("E1.7", "cit", 60, -120, 150)]))
    g = grp(t, "A1.9")
    check("a target within reach wins at once: charges E1.7 (%s)" % (g and g.get("target")),
          g is not None and g["name"] == "Elephant EL2 A1.9" and g.get("target") == "E1.7", g)
    t, L = run([GEN, unit("A1.9", "ele", 5, 75, 13), unit("A1.6", "cit", 0, 100, 90), unit("E1.5", "pike", 0, 130, 150)])
    g = grp(t, "A1.9")
    check("near the follow point (pikes facing it, no target): holds (%s)" % (g and g["name"]),
          g is not None and g["task"] == "halt" and g["name"] == "Elephant holds A1.9", g)
    t, L = run([GEN, unit("A1.9", "ele", 60, -200, 13), unit("A1.5", "eq", 0, 100, 60), unit("E1.5", "cit", 0, 130, 150)])
    g = grp(t, "A1.9")
    check("no own foot (only riders fight): the old halt (%s)" % (g and g["name"]),
          g is not None and g["task"] == "halt" and g["name"] == "Elephant holds A1.9", g)
    t, L = run([GEN, unit("A1.9", "ele", 60, -200, 13), unit("A1.6", "cit", 0, 60, 90), unit("A1.3", "vel", 0, 100, 60),
                unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150), unit("E1.5", "cit", 0, 130, 150)])
    g = grp(t, "A1.9")
    check("a missile screen (Velites) nearer the enemy is no anchor: follows the line unit A1.6 (%s)" % (g and g["name"]),
          g is not None and g["name"] == "Elephant EL2 follows A1.6" and abs(g["to"][1] - 30.0) < 1.0, g)
    t, L = run(FOL)
    own_f = [x for x in FOL if x["id"].startswith("A1") and x["id"] != "A1.9"]
    foes_f = [x for x in FOL if x["id"].startswith("E1")]
    ele_f = FOL[1]
    st_f = {"tick": 1}
    mfar, mmid, mnear = {"said": {}}, {"said": {}}, {"said": {}}
    gfar = ES.follow(t, st_f, dict(ele_f, x=0.0, z=-200.0), foes_f, own_f, mfar)     # gap 270 m
    gmid = ES.follow(t, st_f, dict(ele_f, x=0.0, z=20.0), foes_f, own_f, mmid)       # gap 50 m, from walking
    mmid["follow_run"] = True
    gmid2 = ES.follow(t, st_f, dict(ele_f, x=0.0, z=20.0), foes_f, own_f, mmid)      # gap 50 m, from running
    gnear = ES.follow(t, st_f, dict(ele_f, x=0.0, z=50.0), foes_f, own_f, mnear)     # gap 20 m: holds
    mnear["follow_run"] = True
    gnear2 = ES.follow(t, st_f, dict(ele_f, x=0.0, z=50.0), foes_f, own_f, mnear)
    gwalk = ES.follow(t, st_f, dict(ele_f, x=0.0, z=40.0), foes_f, own_f, {"said": {}, "follow_run": True})  # gap 30 m, from running
    check("far gap (270 m) runs; gap 50 m keeps the state: walk stays walk, run stays run (%s / %s / %s)" % (
          gfar and gfar["run"], gmid and gmid["run"], gmid2 and gmid2["run"]),
          gfar is not None and gfar["run"] is True and mfar.get("follow_run") is True
          and gmid is not None and gmid["run"] is False and gmid2 is not None and gmid2["run"] is True, (gfar, gmid, gmid2))
    check("gap 30 m (below 35) walks again from running; a gap of 20 m holds (%s / %s)" % (gwalk and gwalk["run"], gnear),
          gwalk is not None and gwalk["run"] is False and gnear is None and gnear2 is None, (gwalk, gnear))
    ES.EL2_FOLLOW_ON = False   # switch off (restored below)
    t, L = run(FOL)
    g = grp(t, "A1.9")
    check("EL2_FOLLOW_ON False: the old halt, no follow log (%s)" % (g and g["name"]),
          g is not None and g["task"] == "halt" and g["name"] == "Elephant holds A1.9" and not any("follows" in l for l in L), g)
finally:
    ES.EL2_FOLLOW_ON = _FOLLOW0

print("%d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
