"""test_twai_vis1c.py - VIS1c: a hidden enemy that shoots is a normal foe of the tactician (twai_shooterfoe.py): it is
in Tactician.foes while it shoots (never as a ghost, never when never seen), an attack on it becomes a move onto its
spot until it is visible, the unit walks on to the ghost spot after the shooting stopped (ends at 40 m, ghost
dropped, time limit, another writer), the defender reacts as to a visible archer, no second SEEK1b hunter.
Synthetic states. Start: python test_twai_vis1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import sys
from types import SimpleNamespace

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_grouporder as GO
import twai_seek as SK
import twai_shooterfoe as SF
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, GO.ADV7_ON)
VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON = True, True, True   # the regression may run this file with switches off
GO.ADV7_ON = False   # ADV7 (01.12.) swaps the briefing; this test checks the old text
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Hastati", "A1.3": "Rom_Principes", "A1.4": "Rom_Velites",
         "A1.5": "Rom_Equites", "A1.6": "Rom_Equites", "A1.7": "Rom_Hastati",
         "E1.2": "Syr_Greek_Levies", "E1.3": "GAR_Gre_Local_Archers", "E1.4": "Syr_Greek_Levies",
         "E1.5": "GAR_Gre_Local_Archers"}
MEN = {"A1.1": 100, "A1.2": 200, "A1.3": 200, "A1.4": 175, "A1.5": 100, "A1.6": 100, "A1.7": 200,
       "E1.2": 300, "E1.3": 175, "E1.4": 300, "E1.5": 175}
POS = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (0, -40), "A1.5": (-200, 0), "A1.6": (200, 0),
       "A1.7": (60, 0), "E1.2": (100, 700), "E1.3": (-100, 300), "E1.4": (0, 900)}
SPOT = (-100.0, 300.0)


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid],
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    pos, kw = pos or POS, kw or {}
    us = [unit(k, v[0], v[1], **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def shoot(tick, vis=False, uid="E1.3"):
    return {uid: {"visible": vis, "ammo": 3000 - 20 * tick}}


def quiet(vis=False, uid="E1.3"):
    """No shot: no ammo reading (the ammo drop rule sees nothing)."""
    return {uid: {"visible": vis, "ammo": None}}


def tactician(ai="defender", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "defend" if ai == "defender" else "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "line1", "A1.4": "missile",
               "A1.5": "hammer", "A1.6": "hammer"}
    t.phase, t.phase_since = "hold" if ai == "defender" else "advance", 0
    t.init_men = dict(MEN)
    t.battle = {"kind": "field", "ai": ai}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def warm(t, pos=None, t0=10, n=3):
    """E1.3 shoots hidden for n ticks (VIS1 sees the ammo drop); returns the last state."""
    st = None
    for tick in range(t0, t0 + n):
        st = scene(tick, pos, shoot(tick))
        VI.update(t, st)
    return st


def att(uid, tgt, name=None, run=True):
    return {"name": name or "Line 1 %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": run,
            "on_target_lost": "nearest"}


def gof(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or [])), None)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def ids(xs):
    return [e["id"] for e in xs]


print("--- 1. the foe list")
t = tactician()
st = warm(t)
fo = t.foes(st)
e3 = next((e for e in fo if e["id"] == "E1.3"), None)
check("1 a hidden shooter is in tac.foes while it shoots (the state entry itself, visible False)",
      e3 is not None and e3 is st["by_id"]["E1.3"] and e3["visible"] is False, ids(fo))
check("2 no id twice, the visible enemies stay", len(ids(fo)) == len(set(ids(fo)))
      and {"E1.2", "E1.4"} <= set(ids(fo)), ids(fo))
t = tactician()
pos5 = dict(POS, **{"E1.5": (100, 300)})
st = None
for tick in range(10, 14):
    st = scene(tick, pos5, dict(shoot(tick), **quiet(uid="E1.5")))
    VI.update(t, st)
check("3 a hidden enemy never seen and not shooting is never in tac.foes", "E1.5" not in ids(t.foes(st))
      and "E1.3" in ids(t.foes(st)), ids(t.foes(st)))
st = scene(30, pos5, dict(quiet(), **quiet(uid="E1.5")))
VI.update(t, st)
check("4 shooting stopped (ghost at its last seen spot): not in tac.foes, VIS1 keeps the ghost",
      "E1.3" not in ids(t.foes(st)) and "E1.3" in ids(VI.ghosts(t, st)), (ids(t.foes(st)), ids(VI.ghosts(t, st))))
t = tactician()
st = warm(t)
t.battle = {"kind": "siege", "ai": "defender"}
t.city = SimpleNamespace(walled=True, inside=[(0, 0)], pieces=[1])
check("5 a siege model (siege path of step): no shooter in tac.foes (no rewrite there)",
      "E1.3" not in ids(t.foes(st)) and SF.field(t) is False, ids(t.foes(st)))

print("--- 2. an attack on a hidden shooter becomes a walk onto its spot")
logs = []
t = tactician(logs=logs)
st = warm(t)
g = [att("A1.2", "E1.3"), att("A1.3", "E1.3", "Claude: A1.3 attack E1.3", run=False), att("A1.7", "E1.2"),
     {"name": "others", "units": ["A1.1", "A1.4", "A1.5", "A1.6"], "task": "halt"}]
SF.apply(t, st, g)
m2 = gof(g, "A1.2")
check("6 the attack becomes a move of the same group onto the shooter's spot (run kept, no target, no engage)",
      m2["name"] == "Line 1 A1.2" and m2["task"] == "move" and d2(m2["to"], SPOT) < 1 and m2["run"] is True
      and "target" not in m2 and "on_target_lost" not in m2 and m2["engage_within_m"] is None, m2)
fc = m2["face"]
check("7 it faces the shooter (facing point beyond the spot, seen from the unit)",
      abs(d2(fc, SPOT) - SF.VIS1C_FACE_M) < 1 and d2(fc, POS["A1.2"]) > d2(SPOT, POS["A1.2"]), fc)
m3 = gof(g, "A1.3")
check("8 Claude's attack on a hidden shooter walks the same way (name kept, walk kept)",
      m3["name"].startswith("Claude:") and m3["task"] == "move" and m3["run"] is False and d2(m3["to"], SPOT) < 1, m3)
check("9 an attack on a visible enemy is left alone", gof(g, "A1.7") == att("A1.7", "E1.2"), gof(g, "A1.7"))
st = scene(13, None, shoot(13))
VI.update(t, st)
SF.apply(t, st, [att("A1.2", "E1.3")])
said = [x for x in logs if x.startswith("VIS1c: A1.2 goes for hidden shooter E1.3 at (-100, 300)")]
check("10 one log line per chase", len(said) == 1, [x for x in logs if x.startswith("VIS1c")])
st = scene(14, None, shoot(14, vis=True))
VI.update(t, st)
g = [att("A1.2", "E1.3"), {"name": "others", "units": ["A1.3"], "task": "halt"}]
SF.apply(t, st, g)
check("11 the shooter is visible: the normal attack goes through, the chase ends (normal logic)",
      gof(g, "A1.2") == att("A1.2", "E1.3") and gof(g, "A1.3")["name"] == "others" and not SF.chased(t)
      and any("chase of E1.3 by A1.2 ends (E1.3 visible" in x for x in logs), logs[-3:])

print("--- 3. the walk goes on while the shooter is a ghost")


def chase_setup(logs=None):
    t = tactician(logs=logs)
    st = warm(t)
    SF.apply(t, st, [att("A1.2", "E1.3"), {"name": "others", "units": ["A1.3", "A1.4"], "task": "halt"}])
    return t


def ghost_tick(t, tick, pos=None, groups=None):
    st = scene(tick, pos, quiet())
    VI.update(t, st)
    g = groups or [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.7"], "task": "move", "to": [0, 0]},
                   {"name": "others", "units": ["A1.4"], "task": "halt"}]
    SF.apply(t, st, g)
    return st, g


logs = []
t = chase_setup(logs)
st, g = ghost_tick(t, 30)
ch = gof(g, "A1.2")
cl = AC.claim_of(t, "A1.2", 30)
check("12 shooting stopped: the unit walks on to the last seen spot (own group, claim VIS1c), the line keeps the rest",
      ch["name"] == "VIS1c chase A1.2" and ch["task"] == "move" and d2(ch["to"], SPOT) < 1 and ch["run"] is True
      and cl is not None and cl.get("src") == "VIS1c" and gof(g, "A1.3")["name"] == "Line 1",
      ([(x["name"], x["units"]) for x in g], cl))
st, g = ghost_tick(t, 31, dict(POS, **{"A1.2": (-90, 270)}))
check("13 the chaser within 40 m and the ghost not there: the chase ends, the unit is the engine's again",
      gof(g, "A1.2")["name"] == "Line 1" and not SF.chased(t)
      and any("chase of E1.3 by A1.2 ends" in x for x in logs), logs[-2:])
logs = []
t = chase_setup(logs)
ghost_tick(t, 30)
st, g = ghost_tick(t, 31, dict(POS, **{"A1.5": (-120, 290)}))
check("14 another own unit within 40 m of the spot (VIS1 drops the ghost): the chase ends",
      gof(g, "A1.2")["name"] == "Line 1" and any("VIS1 dropped it" in x for x in logs), logs[-2:])
logs = []
t = chase_setup(logs)
ghost_tick(t, 30)
st, g = ghost_tick(t, 12 + SF.VIS1C_MAX_S + 1)
check("15 the time limit VIS1C_MAX_S after the last attack order ends the chase",
      gof(g, "A1.2")["name"] == "Line 1" and any("time limit" in x for x in logs), logs[-2:])
logs = []
t = chase_setup(logs)
ghost_tick(t, 30)
st, g = ghost_tick(t, 31, None, [{"name": "Withdraw A1.2", "units": ["A1.2"], "task": "withdraw"},
                                 {"name": "Line 1", "units": ["A1.3"], "task": "halt"}])
check("16 another writer with a higher class (withdraw) takes the unit: the chase ends, its order stays",
      gof(g, "A1.2")["name"] == "Withdraw A1.2" and any("taken by Withdraw A1.2" in x for x in logs), logs[-2:])
logs = []
t = chase_setup(logs)
ghost_tick(t, 30)
st, g = ghost_tick(t, 31, None, [att("A1.2", "E1.2"), {"name": "Line 1", "units": ["A1.3"], "task": "halt"}])
check("17 the normal logic sends the unit at a visible enemy: the chase ends, the attack stays",
      gof(g, "A1.2") == att("A1.2", "E1.2") and not SF.chased(t), [(x["name"], x["units"]) for x in g])

print("--- 4. the full step: the defender reacts as to a visible archer")


def twin(ai, pos, mode, n=20, det=11):
    """mode hidden: E1.3 shoots hidden from tick 10; mode visible: E1.3 unseen (no shot) until det, then visible and
    shooting (the same moment VIS1 detects the hidden one). Returns (tactician, logs, group signatures per tick)."""
    logs = []
    tt = tactician(ai, logs)
    out = []
    for tick in range(10, 10 + n):
        if mode == "hidden":
            kw = shoot(tick)
        else:
            kw = shoot(tick, vis=True) if tick >= det else quiet()
        tt.step(scene(tick, pos, kw), {})
        out.append(json.dumps(tt.last_groups, sort_keys=True, default=str))
    return tt, logs, out


p1 = dict(POS, **{"E1.3": (-100, 140)})
_fs = sys.modules["twai_farshooter"]
_fs_save, _fs.VIS1E_ON = _fs.VIS1E_ON, False   # VIS1e off here: the VIS1c reaction alone (VIS1e: test_twai_vis1e)
_th, _lh, oh = twin("defender", p1, "hidden")
_tv, _lv, ov = twin("defender", p1, "visible")
_fs.VIS1E_ON = _fs_save
check("18 defender, a hidden archer shoots at the line from the left: the same plan as for the visible archer",
      oh == ov, [i + 10 for i in range(len(oh)) if oh[i] != ov[i]])
p2 = dict(POS, **{"E1.3": (0, 110)})
th, lh, oh = twin("defender", p2, "hidden")
tv, lv, ov = twin("defender", p2, "visible")
gh, gv = th.last_groups, tv.last_groups
mh, mv = gof(gh, "A1.4"), gof(gv, "A1.4")
rest_h = [x for x in gh if "A1.4" not in x["units"]]
rest_v = [x for x in gv if "A1.4" not in x["units"]]
check("19 archer in range of the velites: visible -> attack, hidden -> the same group walks onto its spot, rest equal",
      mv["task"] == "attack" and mv["target"] == "E1.3" and mh["name"] == mv["name"] and mh["task"] == "move"
      and d2(mh["to"], (0, 110)) < 6 and rest_h == rest_v
      and not any(x.get("task") == "attack" and x.get("target") == "E1.3" for x in gh), (mh, mv))
for tick in range(30, 42):   # last shot at tick 29, held VIS1_SHOOT_HOLD_S: a ghost from tick 38
    th.step(scene(tick, p2, quiet()), {})
ch = gof(th.last_groups, "A1.4")
check("20 full step, the archer stopped shooting (ghost): the velites walk on in 'VIS1c chase A1.4'",
      ch["name"] == "VIS1c chase A1.4" and d2(ch["to"], (0, 110)) < 6, ch)
th2, _l2, _o2 = twin("defender", p2, "hidden", n=5)
th2.battle["text"] = "Field battle, TWAI defends."
st = scene(15, p2, shoot(15))
th2.step(st, {})
br = th2.briefing(st, ["test"]).split("\n")
vis_i = next(i for i, x in enumerate(br) if x.startswith("VISIBLE ENEMIES"))
hid_i = next((i for i, x in enumerate(br) if x.startswith("HIDDEN SHOOTERS")), None)
e3_lines = [i for i, x in enumerate(br) if x.startswith("E1.3")]
check("21 briefing: E1.3 once, under HIDDEN SHOOTERS, not under VISIBLE ENEMIES",
      hid_i is not None and len(e3_lines) == 1 and e3_lines[0] > hid_i > vis_i, br[vis_i:])

print("--- 5. SEEK1b and the switch")
logs = []
t = tactician("attacker", logs)
pos = dict(POS, **{"E1.3": (-120, 70)})
vf = {"E1.2": {"visible": True}}
for tick in (10, 11):
    st = scene(tick, pos, dict(shoot(tick), **vf))
    g = [att("A1.2", "E1.3"), {"name": "others", "units": ["A1.1", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7"],
                               "task": "halt"}]
    SK.apply(t, st, g, t.foes(st))
check("22 the engine attacks the hidden shooter: SEEK1b sends no second hunter",
      not any(x["name"].startswith("SEEK1 hunt") for x in g), [(x["name"], x["units"]) for x in g])
t = tactician("attacker")
for tick in (10, 11):
    st = scene(tick, pos, dict(shoot(tick), **vf))
    g = [{"name": "others", "units": ["A1.1", "A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7"], "task": "halt"}]
    SK.apply(t, st, g, t.foes(st))
had = any(x["name"].startswith("SEEK1 hunt") for x in g)
st = scene(12, pos, dict(shoot(12), **vf))
g = [att("A1.2", "E1.3"), {"name": "others", "units": ["A1.1", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7"],
                           "task": "halt"}]
SK.apply(t, st, g, t.foes(st))
check("23 a SEEK1b hunt ends once the normal logic goes for that shooter (one unit per shooter)",
      had and not any(x["name"].startswith("SEEK1 hunt") for x in g), [(x["name"], x["units"]) for x in g])


def attacker_seek(on, n=16):
    """Attacker, the only enemies left are two hidden shooters: SEEK1 contact and gather through the full step."""
    SF.VIS1C_ON = on
    tt = tactician("attacker")
    p = dict(POS, **{"E1.3": (-200, 300), "E1.5": (200, 300)})
    tt.step(scene(5, p, {"E1.2": {"men": 0}, "E1.4": {"visible": True}}), {})
    for tick in range(10, 10 + n):
        tt.step(scene(tick, p, dict(shoot(tick), **shoot(tick, uid="E1.5"), **{"E1.2": {"men": 0}, "E1.4": {"men": 0}})), {})
    SF.VIS1C_ON = True
    return SK.state(tt), json.dumps(tt.last_groups, sort_keys=True, default=str)


s_on, s_off = attacker_seek(True), attacker_seek(False)
check("25 attacker, only hidden shooters left: SEEK1 keeps its state machine, the plan equals the one without VIS1c",
      s_on == s_off and s_on[0] in ("strike", "contact", "attack"), (s_on[0], s_off[0]))
SF.VIS1C_ON = False
t = tactician()
st = warm(t)
g = [att("A1.2", "E1.3")]
SF.apply(t, st, g)
off_foes = ids(t.foes(st))
_toff, _loff, ooff = twin("defender", p2, "hidden")
SF.VIS1C_ON = True
check("24 switch off: no shooter in tac.foes, the attack is not rewritten, the velites do not react (old engine)",
      "E1.3" not in off_foes and g == [att("A1.2", "E1.3")]
      and gof(json.loads(ooff[-1]), "A1.4")["task"] != "attack"
      and d2(gof(json.loads(ooff[-1]), "A1.4").get("to") or (9e9, 0), (0, 110)) > 20, gof(json.loads(ooff[-1]), "A1.4"))

VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, GO.ADV7_ON = SAVE
if fails:
    print("RESULT vis1c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vis1c: OK (25 checks)")
