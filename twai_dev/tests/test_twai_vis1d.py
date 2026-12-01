"""test_twai_vis1d.py - VIS1d: walks on hidden shooters are checked for danger every tick (twai_shooterrisk.py): own
missile units stop and shoot from range once the shooter shows, melee units still walk onto the spot; known melee
foot or riders next to the shooter or near the way, or a turned power ratio, break the walk off (back walk, danger
zone); no VIS1c walk, chase or SEEK1b hunt goes into a zone; a zone ends by time or when its enemies are gone;
never seen units count for nothing; switch off = VIS1c. Synthetic states. Start: python test_twai_vis1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_seek as SK
import twai_shooterfoe as SF
import twai_shooterrisk as RK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, RK.VIS1D_ON)
VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, RK.VIS1D_ON = True, True, True, True   # pinned: the regression may switch off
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
GUARD = (-80, 330)   # E1.2 (spear levies) right next to the shooter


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


def tick_of(t, tick, pos=None, kw=None, groups=None):
    """One VIS1 update and the VIS1c/VIS1d pass on groups; returns (state, groups)."""
    st = scene(tick, pos, kw)
    VI.update(t, st)
    SF.apply(t, st, groups)
    return st, groups


def warm(t, pos=None, t0=10, n=3, kw=None):
    st = None
    for tick in range(t0, t0 + n):
        st = scene(tick, pos, dict(kw or {}, **shoot(tick)))
        VI.update(t, st)
    return st


def att(uid, tgt, name=None, run=True, **kw):
    g = {"name": name or "Line 1 %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": run,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def rest(*uids):
    return {"name": "others", "units": [u for u in POS if u[0] == "A" and u not in uids], "task": "halt"}


def gof(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or [])), None)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def vlog(logs, word=""):
    return [x for x in logs if x.startswith("VIS1d") and word in x]


print("--- 1. missile units stop and shoot once the shooter shows, melee units walk on")
logs = []
t = tactician(logs=logs)
warm(t)
st, g = tick_of(t, 13, None, shoot(13), [att("A1.4", "E1.3"), rest("A1.4")])
check("1 velites (javelin foot) sent at the hidden shooter walk to its spot (VIS1c move, no break off)",
      gof(g, "A1.4")["task"] == "move" and d2(gof(g, "A1.4")["to"], SPOT) < 1 and not vlog(logs)
      and not RK.danger_zones(t), (gof(g, "A1.4"), vlog(logs)))
st, g = tick_of(t, 14, dict(POS, **{"A1.4": (-80, 150)}), shoot(14, vis=True), [rest()])
sg = gof(g, "A1.4")
kr = round(max(40.0, SK.SEEK1_KEEP_SHARE * SK._range(t, st["by_id"]["A1.4"])))
check("2 it shows: the velites stop and shoot from range (attack E1.3 with keep_range_m, not a move onto the spot)",
      sg["name"] == "VIS1d shoot A1.4" and sg["task"] == "attack" and sg["target"] == "E1.3"
      and sg.get("keep_range_m") == kr and (AC.claim_of(t, "A1.4", 14) or {}).get("src") == "VIS1ds", sg)
check("3 log 'VIS1d: A1.4 (missile) stops at d m and shoots E1.3' once",
      len(vlog(logs, "VIS1d: A1.4 (missile) stops at 151 m and shoots E1.3")) == 1, vlog(logs))
st, g = tick_of(t, 15, dict(POS, **{"A1.4": (-85, 200)}), shoot(15, vis=True), [att("A1.4", "E1.3"), rest("A1.4")])
sg = gof(g, "A1.4")
st, g2 = tick_of(t, 16, dict(POS, **{"A1.4": (-85, 210)}), shoot(16, vis=True),
                 [att("A1.4", "E1.3", keep_range_m=70), rest("A1.4")])
check("4 a normal attack on it without keep range gets the range kept; one with keep range is left alone",
      sg["name"] == "VIS1d shoot A1.4" and sg.get("keep_range_m") == kr
      and gof(g2, "A1.4") == att("A1.4", "E1.3", keep_range_m=70), (sg, gof(g2, "A1.4")))
st, g = tick_of(t, 17, dict(POS, **{"A1.4": (-85, 210)}), shoot(17, vis=True), [att("A1.4", "E1.2"), rest("A1.4")])
check("5 the normal logic sends it at another visible enemy: the shoot order ends, that attack stays",
      gof(g, "A1.4") == att("A1.4", "E1.2") and "A1.4" not in t._vis1d["shoot"], gof(g, "A1.4"))
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.2", "E1.3"), rest("A1.2")])
st, g = tick_of(t, 14, dict(POS, **{"A1.2": (-80, 150)}), shoot(14, vis=True), [att("A1.2", "E1.3"), rest("A1.2")])
check("6 hastati (melee foot): walk onto the spot while hidden, the plain attack goes through once visible",
      gof(g, "A1.2") == att("A1.2", "E1.3") and not vlog(logs), (gof(g, "A1.2"), vlog(logs)))
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.4", "E1.3"), rest("A1.4")])
tick_of(t, 30, None, quiet(), [rest()])
st, g = tick_of(t, 31, dict(POS, **{"A1.4": (-80, 160)}), quiet(vis=True), [rest()])
check("7 the velites chase the ghost spot, the archer shows again: they stop and shoot (no walk onto the spot)",
      gof(g, "A1.4")["name"] == "VIS1d shoot A1.4" and gof(g, "A1.4").get("keep_range_m") == kr, gof(g, "A1.4"))

print("--- 2. new danger: break off, turn back, danger zone")
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.2", "E1.3"), rest("A1.2")])
st, g = tick_of(t, 14, dict(POS, **{"A1.2": (-80, 150), "E1.2": GUARD}), shoot(14), [att("A1.2", "E1.3"), rest("A1.2")])
bg = gof(g, "A1.2")
zs = RK.danger_zones(t)
check("8 spears show right next to the shooter: the walker breaks off and turns back to where its walk started",
      bg["name"] == "VIS1d back A1.2" and bg["task"] == "move" and d2(bg["to"], POS["A1.2"]) < 1
      and (AC.claim_of(t, "A1.2", 14) or {}).get("src") == "VIS1d" and not SF.chased(t), bg)
check("9 a danger zone at the spot (radius VIS1D_ZONE_M, VIS1D_ZONE_S, made by E1.2)",
      len(zs) == 1 and d2(zs[0]["c"], SPOT) < 1 and zs[0]["r"] == RK.VIS1D_ZONE_M
      and zs[0]["until"] == 14 + RK.VIS1D_ZONE_S and zs[0]["foes"] == ["E1.2"], zs)
check("10 log 'VIS1d: A1.2 breaks off the walk to E1.3: E1.2 next to the shooter, danger zone at (-100, 300) ...'",
      vlog(logs, "VIS1d: A1.2 breaks off the walk to E1.3: E1.2 next to the shooter, danger zone at (-100, 300) "
           "120 m for 180 s"), vlog(logs))
st, g = tick_of(t, 15, dict(POS, **{"A1.2": (-75, 120), "E1.2": GUARD}), shoot(15),
                [att("A1.2", "E1.3"), att("A1.3", "E1.3"), rest("A1.2", "A1.3")])
check("11 no new walk into the zone: an attack group of A1.3 on the hidden shooter there holds (on_target_lost halt)",
      gof(g, "A1.3") == att("A1.3", "E1.3", on_target_lost="halt") and "A1.3" not in SF.chased(t) and gof(g, "A1.2")["name"] == "VIS1d back A1.2",
      [(x["name"], x["units"], x.get("task")) for x in g])
st, g = tick_of(t, 16, dict(POS, **{"A1.2": (-62, 10), "E1.2": GUARD}), shoot(16), [att("A1.2", "E1.3"), rest("A1.2")])
check("12 the back walk ends at its point: the unit is the normal logic's again",
      gof(g, "A1.2") == att("A1.2", "E1.3", on_target_lost="halt") and "A1.2" not in t._vis1d["back"], gof(g, "A1.2"))
check("13 one break off line per unit and kind in 20 s", len(vlog(logs, "A1.2 breaks off")) == 1, vlog(logs))
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.2", "E1.3"), rest("A1.2")])
st, g = tick_of(t, 14, dict(POS, **{"E1.2": (-75, 120)}), shoot(14), [att("A1.2", "E1.3"), rest("A1.2")])
check("14 spears near the way (150 m short of the spot): break off too ('near the way')",
      gof(g, "A1.2")["name"] == "VIS1d back A1.2" and vlog(logs, "E1.2 near the way"), vlog(logs))
pw = dict(POS, **{"A1.2": (-100, 200), "E1.5": (-160, 330)})


def power_run(men):
    lg = []
    tt = tactician(logs=lg)
    for tick in range(10, 13):
        VI.update(tt, scene(tick, pw, dict(shoot(tick), **shoot(tick, uid="E1.5"))))
    s, gg = tick_of(tt, 13, pw, dict(shoot(13), **shoot(13, uid="E1.5"), **{"A1.2": {"men": men}}),
                    [att("A1.2", "E1.3"), rest("A1.2")])
    return tt, lg, gg


tp, lp, gp = power_run(90)
check("15 the walker alone far ahead, two hidden archer units at the spot, power turned: break off (no guard needed)",
      gof(gp, "A1.2")["name"] == "VIS1d back A1.2" and vlog(lp, "power") and RK.danger_zones(tp)[0]["foes"] == ["E1.5"],
      (vlog(lp), RK.danger_zones(tp)))
tp, lp, gp = power_run(200)
check("16 the same walker at full strength (power above the archers'): it walks on",
      gof(gp, "A1.2")["task"] == "move" and gof(gp, "A1.2")["name"] == "Line 1 A1.2" and not vlog(lp), vlog(lp))

print("--- 3. the zone ends")
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.2", "E1.3"), rest("A1.2")])
tick_of(t, 14, dict(POS, **{"A1.2": (-80, 150), "E1.2": GUARD}), shoot(14), [att("A1.2", "E1.3"), rest("A1.2")])
ok_in, _w = RK.allowed(t, scene(14, dict(POS, **{"E1.2": GUARD})), scene(14)["by_id"]["A1.3"], SPOT, "E1.3")
far = dict(POS, **{"E1.2": (300, 700)})
st, g = tick_of(t, 100, far, shoot(100), [att("A1.3", "E1.3"), rest("A1.3")])
kept = gof(g, "A1.3") == att("A1.3", "E1.3", on_target_lost="halt") and len(RK.danger_zones(t)) == 1
st, g = tick_of(t, 14 + RK.VIS1D_ZONE_S, far, shoot(14 + RK.VIS1D_ZONE_S), [att("A1.3", "E1.3"), rest("A1.3")])
check("17 the zone holds while E1.2 is alive (even far away), ends after VIS1D_ZONE_S: then the walk goes again",
      kept and not RK.danger_zones(t) and gof(g, "A1.3")["task"] == "move"
      and vlog(logs, "VIS1d: danger zone at (-100, 300) ended: time"), (kept, vlog(logs)))
check("18 API for VIS1e: allowed() refuses a spot inside the zone",
      ok_in is False and "danger zone" in _w, (ok_in, _w))
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.2", "E1.3"), rest("A1.2")])
tick_of(t, 14, dict(POS, **{"A1.2": (-80, 150), "E1.2": GUARD}), shoot(14), [att("A1.2", "E1.3"), rest("A1.2")])
tick_of(t, 20, dict(POS, **{"E1.2": (300, 700)}), dict(shoot(20), **quiet(uid="E1.2")), [rest()])
ghost_keeps = len(RK.danger_zones(t)) == 1
st, g = tick_of(t, 21, dict(POS, **{"E1.2": GUARD}), dict(shoot(21), **{"E1.2": {"routing": True}}),
                [att("A1.3", "E1.3"), rest("A1.3")])
check("19 E1.2 out of sight (a ghost) keeps the zone; E1.2 routs: the zone ends at once, the walk goes again",
      ghost_keeps and not RK.danger_zones(t) and gof(g, "A1.3")["task"] == "move"
      and vlog(logs, "ended: E1.2 gone"), vlog(logs))

print("--- 4. never seen units, SEEK1b, switch")
logs = []
t = tactician(logs=logs)
hid = {"E1.2": {"visible": False}}
warm(t, dict(POS, **{"E1.2": GUARD}), kw=hid)
st, g = tick_of(t, 13, dict(POS, **{"E1.2": GUARD}), dict(shoot(13), **hid), [att("A1.2", "E1.3"), rest("A1.2")])
check("20 never seen spears next to the shooter: no break off, no zone (VIS1c walk as before)",
      gof(g, "A1.2")["task"] == "move" and not RK.danger_zones(t) and not vlog(logs), vlog(logs))
logs = []
t = tactician("attacker", logs)
pos = dict(POS, **{"E1.3": (-120, 200)})
vf = {"E1.2": {"visible": True}}
grp = None
for tick in (10, 11):
    st = scene(tick, pos, dict(shoot(tick), **vf))
    VI.update(t, st)
    grp = [rest()]
    SK.apply(t, st, grp, t.foes(st))
hunter = next((x["units"][0] for x in grp if x["name"].startswith("SEEK1 hunt")), None)
pos2 = dict(pos, **{"E1.2": (-100, 230)})
st = scene(12, pos2, dict(shoot(12), **vf))
VI.update(t, st)
grp = [rest()]
SK.apply(t, st, grp, t.foes(st))
back = gof(grp, hunter) if hunter else None
check("21 SEEK1b: spears show next to the hunted shooter: the hunter breaks off (back walk), the hunt ends",
      hunter is not None and back["name"] == "VIS1d back %s" % hunter and not t._seek1["hunt"]
      and vlog(logs, "%s breaks off the walk to E1.3" % hunter), (hunter, back, vlog(logs)))
st = scene(13, pos2, dict(shoot(13), **vf))
VI.update(t, st)
grp = [rest()]
SK.apply(t, st, grp, t.foes(st))
check("22 SEEK1b: no new hunt into the danger zone",
      not any(x["name"].startswith("SEEK1 hunt") for x in grp) and not t._seek1["hunt"],
      [(x["name"], x["units"]) for x in grp])
RK.VIS1D_ON = False
logs = []
t = tactician(logs=logs)
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.4", "E1.3"), att("A1.2", "E1.3"), rest("A1.4", "A1.2")])
st, g = tick_of(t, 14, dict(POS, **{"A1.2": (-80, 150), "E1.2": GUARD}), shoot(14),
                [att("A1.2", "E1.3"), att("A1.4", "E1.3"), rest("A1.2", "A1.4")])
off_walk = gof(g, "A1.2")["task"] == "move" and d2(gof(g, "A1.2")["to"], SPOT) < 1
st, g = tick_of(t, 15, dict(POS, **{"A1.2": (-80, 160), "E1.2": (300, 700)}), shoot(15, vis=True), [rest()])
RK.VIS1D_ON = True
check("23 switch off: spears next to the shooter change nothing (VIS1c walk), no zone, no shoot order (VIS1c)",
      off_walk and not RK.danger_zones(t) and gof(g, "A1.4")["name"] == "others" and not vlog(logs), vlog(logs))


def full(n_hidden=20, n_after=4):
    lg = []
    tt = tactician("defender", lg)
    p2 = dict(POS, **{"E1.3": (0, 110)})
    for tick in range(10, 10 + n_hidden):
        tt.step(scene(tick, p2, shoot(tick)), {})
    for tick in range(10 + n_hidden, 10 + n_hidden + n_after):
        tt.step(scene(tick, p2, shoot(tick, vis=True)), {})
    return tt, lg


tf, lf = full()
gv = gof(tf.last_groups, "A1.4")
check("24 full step, defender: the archer shoots hidden, then shows: the velites shoot it with range kept, no error",
      gv is not None and gv["task"] == "attack" and gv.get("target") == "E1.3" and gv.get("keep_range_m")
      and not [x for x in lf if "error" in x and "VIS1" in x], (gv, [x for x in lf if "VIS1d" in x or "error" in x]))
t = tactician()
warm(t)
tick_of(t, 13, None, shoot(13), [att("A1.2", "E1.3"), rest("A1.2")])
st, g = tick_of(t, 14, dict(POS, **{"A1.2": (-80, 150), "E1.2": GUARD}), shoot(14), [att("A1.2", "E1.3"), rest("A1.2")])
st = scene(15, dict(POS, **{"E1.2": GUARD}), shoot(15))
VI.update(t, st)
in_zone = "E1.3" not in [e["id"] for e in t.foes(st)] and "E1.3" in [e["id"] for e in VI.known(t, st)]
st = scene(14 + RK.VIS1D_ZONE_S, dict(POS, **{"E1.2": GUARD}), shoot(14 + RK.VIS1D_ZONE_S))
VI.update(t, st)
back_in = "E1.3" in [e["id"] for e in t.foes(st)] and not RK.danger_zones(t)
check("25 a hidden shooter inside a zone is no normal foe (not in tac.foes, still known to VIS1); back after the zone",
      in_zone and back_in, (in_zone, back_in))

VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, RK.VIS1D_ON = SAVE
if fails:
    print("RESULT vis1d: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vis1d: OK (25 checks)")
