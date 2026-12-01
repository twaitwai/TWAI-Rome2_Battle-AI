"""test_twai_am1.py - AM1: ambush battles (twai_ambush2.py): the ambusher strikes at once with everything, missiles too
(ambush.2, .3); an ambushed column becomes two lines back to back (ambush.5); no enemy in sight: compact army and one
scout rider (ambush.6); level easy start plan; non ambush battles and switch off unchanged. Synthetic situations
(positions in metres, types from twai_units.json). Start: python twai_dev\\tests\\test_twai_am1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import types

import twai_ambush2 as AM
import twai_arbclaim as AC
import twai_localplan as LP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Principes_Early_Allied", "inf"), "A1.6": ("3c_Aux_Archers", "ranged"),
         "A1.7": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.4": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.5": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}
OWN = ("A1.1", "A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7")


def unit(uid, x, z, visible=True):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 150, "routing": False, "moving": False, "visible": visible, "ammo": 20 if uid == "A1.6" else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, hidden=()):
    us = [unit(k, x, z, k not in hidden) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(kind="ambush", ai="attacker", logs=None, roles=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = roles or {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "line2",
                        "A1.6": "missile", "A1.7": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": ai} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def by_unit(t):
    return {x: g for g in t.last_groups for x in g["units"]}


def sig(t):
    return json.dumps(sorted(t.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)


# ---------------------------------------------------------------- 1. the ambusher strikes at once (ambush.2, .3)
ATT = {"A1.1": (0, -60), "A1.2": (-60, 0), "A1.3": (-20, 0), "A1.4": (20, 0), "A1.5": (60, 0), "A1.6": (0, -20),
       "A1.7": (100, 0), "E1.1": (-150, 160), "E1.2": (-50, 160), "E1.3": (50, 160), "E1.4": (150, 160),
       "E1.5": (250, 160)}
lg = []
t = tactician(logs=lg)
t.step(scene(10, ATT))
g = by_unit(t)
strikers = [u for u in OWN if u != "A1.1"]
check("ambusher: every unit but the general strikes in the first battle tick, missiles too, melee at a run",
      all(g.get(u, {}).get("name", "").startswith("AM1 ") and g[u]["task"] == "attack" for u in strikers)
      and all(g[u].get("run") is True for u in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.7")),
      {u: (g.get(u) or {}).get("name") for u in OWN})
check("missile unit shoots at once (attack, keep_range_m)", g["A1.6"]["name"] == "AM1 shoot A1.6"
      and g["A1.6"]["keep_range_m"] == AM.AM1_MISSILE_KEEP_M, g["A1.6"])
check("the general stays with the engine (no AM1 group), one strike log line",
      not (g.get("A1.1") or {}).get("name", "").startswith("AM1")
      and sum(1 for x in lg if x.startswith("AM1: ambush strike at once: 6 units")) == 1,
      (g.get("A1.1"), [x for x in lg if x.startswith("AM1")]))
load = {}
for u in strikers:
    load[g[u]["target"]] = load.get(g[u]["target"], 0) + 1
check("strikers spread: at most %d per enemy" % AM.AM1_PER_TARGET, max(load.values()) <= AM.AM1_PER_TARGET, load)
first = {u: g[u]["target"] for u in strikers}
check("claims written as AM1 (class task)", (AC.claim_of(t, "A1.2") or {}).get("src") == "AM1"
      and (AC.claim_of(t, "A1.2") or {}).get("cls") == "task", AC.claim_of(t, "A1.2"))
P2 = dict(ATT, **{"A1.2": (-80, 40), "A1.5": (90, 40)})
t.step(scene(11, P2))
g = by_unit(t)
check("targets stay (sticky) on the next tick", {u: g[u]["target"] for u in strikers} == first)
P3 = dict(P2, **{"A1.3": (-50, 150)})   # A1.3 in melee with E1.2
t.step(scene(12, P3))
g = by_unit(t)
check("a unit in melee contact is left to the engine, its claim released",
      not (g.get("A1.3") or {}).get("name", "").startswith("AM1") and (AC.claim_of(t, "A1.3") or {}).get("src") != "AM1",
      (g.get("A1.3"), AC.claim_of(t, "A1.3")))
t2 = tactician(roles={"A1.1": "general", "A1.2": "ambush", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2",
                      "A1.6": "missile", "A1.7": "ambush"})
t2.plan.update(ambush_point=[400.0, -300.0], ambush_trigger_m=120)
t2.step(scene(10, ATT))
g = by_unit(t2)
check("Claude's ambush role does not wait at its point: it strikes at once",
      g["A1.2"]["name"] == "AM1 strike A1.2" and g["A1.7"]["task"] == "attack" and t2._ambush_sprung is True,
      (g["A1.2"], g["A1.7"]))
t3 = tactician()
hid = [k for k in ATT if k.startswith("E")]
t3.step(scene(10, ATT, hidden=hid))
g = by_unit(t3)
check("before the enemy is in sight the ambushers wait hidden (halt)", all(
    g.get(u, {}).get("name") == "AM1 hide" and g[u]["task"] == "halt" for u in OWN), {u: g.get(u) for u in OWN})

# ---------------------------------------------------------------- 2. the ambushed column becomes two lines (ambush.5)
COL = {"A1.2": (0, 0), "A1.3": (40, 0), "A1.4": (80, 0), "A1.1": (120, 0), "A1.5": (160, 0), "A1.6": (200, 0),
       "A1.7": (240, 0), "E1.1": (60, 220), "E1.2": (120, 220), "E1.3": (180, 220), "E1.4": (120, -230)}
lg = []
t = tactician(ai="defender", logs=lg)
t.step(scene(10, COL))
g = by_unit(t)
order = ["A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7"]
l1, l2 = order[0::2], order[1::2]
check("units 1, 3, 5 go to line 1 on the threat side and face it",
      all(g[u]["name"] == "AM1 line 1 " + u and g[u]["to"][1] > 10 and g[u]["face"][1] > g[u]["to"][1] for u in l1),
      {u: g.get(u) for u in l1})
check("units 2, 4, 6 go to line 2 on the other side and face away (back to back)",
      all(g[u]["name"] == "AM1 line 2 " + u and g[u]["to"][1] < -10 and g[u]["face"][1] < g[u]["to"][1] for u in l2),
      {u: g.get(u) for u in l2})
check("each unit keeps its place along the column (little effort)",
      all(abs(g[u]["to"][0] - COL[u][0]) < 1.0 for u in order), {u: g[u]["to"] for u in order})
gc = g["A1.1"]
check("the general stands in the middle of the column, between the lines, facing line 1's side",
      gc["name"] == "AM1 general A1.1" and abs(gc["to"][0] - 120) < 1 and abs(gc["to"][1]) < 1 and gc["face"][1] > 0, gc)
check("roles, anchor and face follow the two lines (line 1 faces the main threat)",
      all(t.roles[u] == "line1" for u in l1) and all(t.roles[u] == "line2" for u in l2) and t.face[1] > 100,
      (t.roles, t.face))
moved = dict(COL, **{"A1.3": (60, -20), "A1.4": (70, 20)})   # units walk: the order stays
t.step(scene(11, moved))
g2 = by_unit(t)
check("the line order is taken once and does not swap while units move",
      all(g2[u]["name"] == g[u]["name"] for u in order), {u: g2[u]["name"] for u in order})
inc = dict(moved, **{"E1.1": (0, 15)})   # E1.1 reaches A1.2
t.step(scene(12, inc))
g3 = by_unit(t)
check("a line unit in contact is handed to the engine (logged), the others hold",
      not g3["A1.2"]["name"].startswith("AM1") and g3["A1.7"]["name"] == "AM1 line 2 A1.7"
      and any(x == "AM1: A1.2 in contact, the engine fights on" for x in lg), g3["A1.2"])

# ---------------------------------------------------------------- 3. no enemy in sight: compact and one scout (ambush.6)
lg = []
t = tactician(logs=lg)
NOCAV = {k: v for k, v in ATT.items() if k != "E1.5"}   # no enemy rider: CS1 (cavalry sweep, class safety) stays out
t.step(scene(10, NOCAV))   # the strike first
far = dict(NOCAV, **{"A1.5": (400, 0)})
for k in (11, 12, 13, 15):
    t.step(scene(k, far, hidden=hid))
g = by_unit(t)
sc = [x for x in t.last_groups if x["name"].startswith("AM1 scout")]
check("enemies hidden: exactly one scout rider, a cavalry unit, not the general",
      len(sc) == 1 and sc[0]["units"] == ["A1.7"] and any("A1.7 scouts the" in x for x in lg), sc)
c = AM._centre([u for u in scene(15, far)["units"] if u["side"] == "A" and u["id"] != "A1.7"])
pt = sc[0]["to"] if sc else (0, 0)
check("the scout rides a flank, never deeper than %d m from the army" % AM.AM1_SCOUT_MAX_M,
      T.dist(pt, c) <= AM.AM1_SCOUT_MAX_M + 0.5 and abs(pt[0] - c[0]) > 100, (pt, c))
check("the others stay compact: far unit comes back, the near ones halt",
      g["A1.5"]["name"] == "AM1 compact A1.5" and T.dist(g["A1.5"]["to"], c) < AM.AM1_COMPACT_M
      and g["A1.2"]["name"] == "AM1 compact" and g["A1.2"]["task"] == "halt", (g["A1.5"], g["A1.2"]))
check("scout claim is class calm (JG1 and ESC1 may take the rider)",
      (AC.claim_of(t, "A1.7") or {}).get("cls") == "calm" and AC.may_take(t, "A1.7", "ESC1", 15)
      and AC.may_take(t, "A1.7", "JG1", 15), AC.claim_of(t, "A1.7"))
t.step(scene(16, far))
check("enemy in sight again: scout back to the fight, no compact group, claim released",
      not any(x["name"].startswith(("AM1 scout", "AM1 compact")) for x in t.last_groups)
      and (AC.claim_of(t, "A1.7") or {}).get("src") not in ("AM1s",)
      and any(x == "AM1: enemy in sight, scout A1.7 back to the fight" for x in lg))

# ---------------------------------------------------------------- 4. non ambush unchanged, switch off restores today
def run(kind, on, pos=ATT, ai="attacker", hidden=()):
    AM.AM1_ON = on
    try:
        tt = tactician(kind=kind, ai=ai)
        for k in (10, 11, 15):
            tt.step(scene(k, pos, hidden=hidden))
        return sig(tt)
    finally:
        AM.AM1_ON = True


check("field battle: the same groups with AM1 on and off (also with hidden enemies)",
      run("field", True) == run("field", False) and run("field", True, hidden=hid) == run("field", False, hidden=hid)
      and run(None, True, COL, "defender") == run(None, False, COL, "defender") and "AM1" not in run("field", True))
check("switch off: an ambush battle plays exactly as a field battle (today); side unknown: no AM1 group",
      run("ambush", False) == run("field", False) and run("ambush", False, COL, "defender")
      == run("field", False, COL, "defender") and "AM1 " not in run("ambush", True, ai="unknown", hidden=hid))

# ---------------------------------------------------------------- 5. level easy: local ambush start plan
t = tactician(ai="attacker")
pa = AM.local_plan(t, scene(10, ATT))
ra = {r["unit"]: r["role"] for r in pa["roles"]}
t = tactician(ai="defender")
pd = AM.local_plan(t, scene(10, COL))
rd = {r["unit"]: r["role"] for r in pd["roles"]}
AM.AM1_ON = False
off = AM.local_plan(t, scene(10, COL))
AM.AM1_ON = True
check("local plan: attacker all in (posture attack, no reserve), defender alternating lines, off or field: none",
      pa["posture"] == "attack" and pa["min_reserve"] == 0 and "reserve" not in ra.values() and ra["A1.6"] == "missile"
      and pd["posture"] == "defend" and [rd[u] for u in order] == ["line1", "line2"] * 3 and rd["A1.1"] == "general"
      and pd["face"][1] > pd["anchor"][1] and off is None and AM.local_plan(tactician(kind="field"), scene(10, ATT)) is None,
      (ra, rd))
gdir = tempfile.mkdtemp()
lg = []
cm = types.SimpleNamespace(level="easy", tac=tactician(ai="defender"), log=lg.append,
                           plan_log=os.path.join(gdir, "plans.txt"))
cm.tac.battle.update(battle_type="land_ambush")
ok = LP.step(cm, scene(10, COL))
th = tactician(ai="defender")
th.step(scene(10, COL))
held = dict(th.roles)
pk = AM.local_plan(th, scene(20, dict(COL, **{"A1.2": (300, 0), "A1.7": (-100, 0)})))   # units moved before LP1
kept = all({r["unit"]: r["role"] for r in pk["roles"]}[u] == held[u] for u in order) and T.dist(pk["face"], th.face) < 0.01
rec = [json.loads(x) for x in open(cm.plan_log, encoding="utf-8")] if os.path.exists(cm.plan_log) else []
check("level easy hook (twai_localplan.step): ambush gets the AM1 start plan, logged and recorded once",
      ok and cm.tac.plan["intent"].startswith("Local plan (ambush, AM1)") and len(rec) == 1 and rec[0]["source"] == "local"
      and any(x.startswith("LP1: local ambush start plan (AM1)") for x in lg) and not cm._lp1.get("set") and kept,
      (lg, kept))

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
