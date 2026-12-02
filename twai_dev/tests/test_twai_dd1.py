"""test_twai_dd1.py - DD1: defeat the enemy armies one after another (twai_detail.py, hook in Tactician.step after
PT1). Synthetic field scenes (metres, types from twai_units.json), always through Tactician.step so that F3, H2, F5,
PK1, SP1 and the other filters on the final groups have run. Start: python twai_dev\\tests\\test_twai_dd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_detail as DD
import twai_plancheck as PTC
import twai_tactics as T
import twai_giveup as GU
GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes
DD.DETAIL_ON = True    # the checks below are for the switch on (the last one turns it off)
DD.DD1B_JOIN_DEG = 0.0   # DD1b bearing rule off: these scenes put the far group straight behind the near one
                         # (the 18.11. design case: hold line between both); test_twai_ws1b checks DD1b

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

TYP = {"gen": ("Rom_General", "cav"), "hast": ("Rom_Hastati", "inf"), "cit": ("GAR_Gre_Armed_Citizens", "inf"),
       "eq": ("Rom_Equites", "cav"), "hx": ("3c_Ala_Alani_Horse_Skirmishers", "cav"), "vel": ("Rom_Velites", "ranged"),
       "ele": ("MERC_Syri_Mercenary_Elephants_Start", "ranged")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=None, routing=False):
    t, kind = TYP[typ]
    men = men if men is not None else (DB.get(t).get("men") or 100)
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": routing, "moving": False,
            "visible": True, "ammo": 400 if kind == "ranged" or typ == "hx" else None, "general": uid == "A1.1",
            "width": 20.0, "hidden": False, "under_fire": False, "range": 150.0 if typ in ("vel", "hx") else None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
         "A1.7": "hammer_left", "A1.8": "hammer_right", "A1.9": "hammer_left", "A1.10": "reserve"}


def tactician(logs, roles=ROLES):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def own(skip=()):
    us = [unit("A1.1", "gen", 0, -200), unit("A1.2", "hast", -40, 0), unit("A1.3", "hast", 0, 0),
          unit("A1.4", "hast", 40, 0), unit("A1.5", "hast", -30, -40), unit("A1.6", "hast", 30, -40),
          unit("A1.7", "eq", -130, -20), unit("A1.8", "hx", 130, -20), unit("A1.9", "ele", -170, -60),
          unit("A1.10", "eq", 0, -90)]
    return [u for u in us if u["id"] not in skip]


def near(rout=()):   # in melee with the own line
    return [unit("E1.2", "hast", -40, 20, routing="E1.2" in rout), unit("E1.3", "hast", 0, 20, routing="E1.3" in rout),
            unit("E1.4", "cit", 40, 20, routing="E1.4" in rout)]


def far(z, first="hast"):   # straight ahead, behind the near group
    return [unit("E1.6", first, 0, z), unit("E1.7", "hast", -40, z + 10), unit("E1.8", "hast", 40, z + 10)]


def grp(t, uid):
    return next((g for g in t.last_groups if uid in g["units"]), None)


def dd(t, prefix="DD1"):
    return [g for g in t.last_groups if g["name"].startswith(prefix)]


def ahead(units, k=350.0):
    """The same scene with the far group (E1.6..E1.8) k m farther away: it comes from far (pair found first)."""
    return [dict(u, z=u["z"] + k) if u["id"] in ("E1.6", "E1.7", "E1.8") else u for u in units]


def run(units, tick=100, t=None, logs=None, roles=ROLES, pre=True):
    logs = [] if logs is None else logs
    t = t or tactician(logs, roles)
    if pre:
        t.step(scene(tick - 1, ahead(units)))
    t.step(scene(tick, units))
    return t, logs


print("--- 1. groups")
t, L = run(own() + near() + far(280))
check("near and far group found (log 'DD1: 2 enemy groups: near E1 E1.2, E1.3, E1.4 (nearest ...), far ... E1.6')",
      any(l.startswith("DD1: 2 enemy groups: near E1 E1.2, E1.3, E1.4 (nearest") and "E1.6" in l for l in L), L)
P = DD.state(t)["pair"]
check("focus: near group = the one nearest the own army", P is not None and P["near"] == {"E1.2", "E1.3", "E1.4"}
      and P["far"] == {"E1.6", "E1.7", "E1.8"}, P)
pairs = [g for g in t.last_groups if g["name"].startswith("Pair ")]
check("line pairs fight the near group (focus kept by the engine pairing)", pairs and all(
    g.get("target") in P["near"] for g in pairs), pairs)
t, L = run(own() + near())
check("single army: nothing (no DD1 log, no DD1 group)", not dd(t) and not any("DD1" in l for l in L), L[-3:])
t, L = run(own() + near() + [unit("E1.6", "hast", 0, 300)])
check("a single stray unit far away is no group", DD.state(t)["pair"] is None and not dd(t), DD.state(t)["pair"])
t, L = run(own() + near() + far(600))
ok600 = DD.state(t)["pair"] is not None and not dd(t) and DD.state(t)["delay"] is None
worn = [dict(u, men=int(u["men"] * 0.3)) for u in near()]   # the near group fought alone before the far one came
L2 = []
t2 = tactician(L2)
t2.step(scene(98, own() + near()))
t2.step(scene(99, own() + worn + far(600)))
t2.step(scene(100, own() + worn + far(250)))
check("far group 600 m away: groups found, no delay yet; near group worn to 30 %% before the far one appeared: "
      "no delay at 250 m either (start power kept), no merge", ok600 and not dd(t2) and DD.state(t2)["pair"]
      is not None and not any("broken" in l for l in L2), (dd(t2), [l for l in L2 if "DD1" in l]))

print("--- 2. delay unit")
t, L = run(own() + near() + far(250))
g = dd(t, "DD1 delay")
check("arrival < 90 s: ONE delay unit, the missile cavalry A1.8", len(g) == 1 and g[0]["units"] == ["A1.8"], g)
check("missile cavalry skirmish the lead E1.6 (attack with keep_range_m)", g and g[0]["task"] == "attack"
      and g[0].get("target") == "E1.6" and g[0].get("keep_range_m") == DD.DD_SKIRMISH_M, g)
check("log 'DD1: delay unit A1.8 (missile_cav) sent against the far group (lead E1.6, ...'",
      any(l.startswith("DD1: delay unit A1.8 (missile_cav) sent against the far group (lead E1.6") for l in L), L)
t, L = run(own(skip=("A1.8",)) + near() + far(250))
g = grp(t, "A1.7")
check("without missile cavalry: the shock cavalry A1.7 (not the general, the elephant or the reserve A1.10)",
      g is not None and g["name"] == "DD1 delay A1.7" and len(dd(t, "DD1 delay")) == 1, [x["name"] for x in dd(t)])
bp = (g or {}).get("to") or [0, 1e9]
check("shock cavalry block %d m in front of the lead E1.6, facing it" % DD.DD_BLOCK_M, g and g["task"] == "move"
      and abs(T.dist(bp, (0, 250)) - DD.DD_BLOCK_M) < 6 and g.get("face") == [0.0, 250.0], g)
t, L = run(own(skip=("A1.8",)) + near() + far(250, first="vel"))
g = grp(t, "A1.7")
check("shock cavalry charge a missile lead unit (Velites E1.6)", g is not None and g["task"] == "attack"
      and g.get("target") == "E1.6" and g["name"] == "DD1 delay A1.7", g)
t, L = run(own(skip=("A1.7", "A1.8")) + near() + far(250))
check("no free fast rider (only general, elephant, reserve): no delay group, log 'DD1: no free fast unit'",
      not dd(t, "DD1 delay") and any(l.startswith("DD1: no free fast unit") for l in L), [x["name"] for x in dd(t)])
L = []
t = tactician(L)
st = scene(90, own() + near() + far(250))
t.step(scene(89, ahead(st["units"])))
ADV45_KEEP, __import__("twai_advhint").ADV45_ON = __import__("twai_advhint").ADV45_ON, False   # ADV45 pin: a 'Plan:' group (hints: test_twai_adv45)
PTC.take(t, {"intent": "x", "keep_plan": False, "tasks": [{"unit": "A1.8", "action": "attack", "target": "E1.2"}]}, st)
t.step(st)
check("Claude's task on A1.8 untouched: it stays in 'Plan: A1.8', A1.7 delays instead",
      (grp(t, "A1.8") or {}).get("name") == "Plan: A1.8" and (grp(t, "A1.7") or {}).get("name") == "DD1 delay A1.7",
      (grp(t, "A1.8"), grp(t, "A1.7")))
__import__("twai_advhint").ADV45_ON = ADV45_KEEP
L = []
t = tactician(L)
t.step(scene(99, own() + near() + far(600)))
t.step(scene(100, own() + near() + far(250)))
t.step(scene(101, own() + near() + far(250) + [unit("E1.9", "hast", 140, 20), unit("E1.10", "hast", 120, 0)]))
check("two enemies close to the delay unit: it falls back (log 'falls back to the army (2 enemies ...')",
      any(l.startswith("DD1: delay unit A1.8 falls back to the army (2 enemies") for l in L)
      and (grp(t, "A1.8") or {}).get("name") == "DD1 delay A1.8 back", (grp(t, "A1.8"), L[-4:]))
L = []
t = tactician(L)
t.step(scene(99, own() + near() + far(600)))
t.step(scene(100, own() + near() + far(250)))
t.step(scene(101, own(skip=("A1.8",)) + [unit("A1.8", "hx", 130, -20, routing=True)] + near() + far(250)))
check("delay unit routs: replaced by A1.7 at once, still only one",
      any(l.startswith("DD1: delay unit A1.8 routs") for l in L) and [x["units"] for x in dd(t, "DD1 delay")]
      == [["A1.7"]], [x["name"] for x in dd(t)])

print("--- 3. split and merge")
L = []
t = tactician(L)
t.step(scene(99, own() + near() + far(600)))
t.step(scene(100, own() + near() + far(250)))
t.step(scene(101, own() + near() + far(190)))
h = [g for g in t.last_groups if g["name"] == "DD1 hold"]
check("far group within 200 m: split (log 'DD1: split'), delay unit A1.8 joins the holding line",
      any(l.startswith("DD1: split") for l in L) and h and "A1.8" in h[0]["units"] and not dd(t, "DD1 delay"),
      (L[-4:], h))
ids = h[0]["units"] if h else []
far_p = sum(t.power(u) for u in far(190))
have = sum(t.power(u) for u in own() if u["id"] in ids)
last = next((t.power(u) for u in own() if ids and u["id"] == ids[-1]), 0.0)
check("holding line power about DD_SPLIT_SHARE of the far group (%.0f of %.0f), no more units than needed" % (
    have, far_p), have >= DD.DD_SPLIT_SHARE * far_p and have - last < DD.DD_SPLIT_SHARE * far_p, ids)
check("no unit in melee pulled out (line 1 A1.2..A1.4 stay), no general, elephant", not {"A1.1", "A1.2", "A1.3",
      "A1.4", "A1.9"} & set(ids), ids)
check("holding line faces the far group, between both fights", h and h[0]["task"] == "move" and h[0]["face"][1] > 150
      and 0 < h[0]["to"][1] < 190, h)
t.step(scene(102, own() + near() + far(150)))
h2 = [g for g in t.last_groups if g["name"] == "DD1 hold"]
# SV3 25.11. (owner S3): a missile rider in the line may evade the closing far foot early; SV1's evade claim outranks
# everything but exit and emergency (twai_skirmevade.SV1_ARB_BLOCK) and DD1 writes no claim. The detachment stays.
gone = [u for u in ids if not (h2 and u in h2[0]["units"])]
check("the detachment is kept the next tick (same units; a missile rider may evade the closing foot, S3/SV3)",
      h2 and t._dd1.get("split") == ids and all(t.db.role_of(next(x for x in own() if x["id"] == u)) == "missile_cav"
                                                 and (grp(t, u) or {}).get("name") == "Escape SV1 " + u for u in gone),
      (h2, gone, [grp(t, u) for u in gone]))
t.step(scene(103, own() + near(rout=("E1.2", "E1.3")) + far(150)))
check("near group broken (2 of 3 routing): merge log, no DD1 group any more, units back to the engine",
      any(l.startswith("DD1: near group broken") and "all on the far group" in l for l in L) and not dd(t), L[-3:])
L = []
t = tactician(L)
t.step(scene(100, own() + near() + far(600)))
t.step(scene(101, own() + near() + far(180)))
check("direct split without a delay window passes: arrival < %d s or 200 m -> split, never a delay group" %
      DD.DD_SPLIT_S, any(l.startswith("DD1: split") for l in L) and not dd(t, "DD1 delay"), L[-3:])

print("--- 5. fix round 1: Claude's directives, closing check, release, lone riders")
L = []
t = tactician(L)
t.directives = {"A1.2": ({"action": "attack", "target": "E1.7"}, 10 ** 6, 0)}
t, L = run(own() + near() + far(280), t=t, logs=L)
P = DD.state(t)["pair"]
check("Claude's directive on E1.7 makes the far one the near group, whatever the distance", P is not None
      and P["near"] == {"E1.6", "E1.7", "E1.8"} and any("Claude's plan targets it" in l for l in L), P)
riders = [unit("E1.6", "eq", 0, 400), unit("E1.7", "eq", -40, 410), unit("E1.8", "eq", 40, 410)]   # 57 s away
t, L = run(own() + near() + riders, pre=False)
t.step(scene(101, own() + near() + riders))
check("far riders 57 s away but not closing in (they stand): pair found, no delay unit, no split",
      DD.state(t)["pair"] is not None and not dd(t)
      and not any(l.startswith(("DD1: delay unit", "DD1: split")) for l in L), [x["name"] for x in dd(t)])
lone = [dict(u, x=0.0, z=200.0) if u["id"] == "A1.8" else u for u in own()]
t, L = run(lone + near() + far(380))
check("a lone rider 180 m from the far group (foot 380 m away): no split, no holding line",
      not dd(t, "DD1 hold") and not any(l.startswith("DD1: split") for l in L), [x["name"] for x in dd(t)])
L = []
t = tactician(L)
t.step(scene(99, own() + near() + far(600)))
t.step(scene(100, own() + near() + far(250)))
t.step(scene(101, own() + near() + far(190)))
held = bool(dd(t, "DD1 hold"))
for k in range(102, 135):   # the 600 m sample of tick 99 counts as closing until tick 109
    t.step(scene(k, own() + near() + far(560)))
check("holding line released after %d s without the far group closing in (480 m from the line)" % DD.DD_STALL_S,
      held and not dd(t, "DD1 hold") and any(l.startswith("DD1: holding line released") for l in L)
      and not DD.state(t)["split_on"], ([l for l in L if "DD1" in l][-3:], [x["name"] for x in dd(t)]))

print("--- 4. siege, switch off")
quiet = []
for kind in ("settlement", "siege"):
    L = []
    t = tactician(L)
    t.battle = {"kind": kind}
    t.step(scene(99, ahead(own() + near() + far(250))))
    t.step(scene(100, own() + near() + far(250)))
    quiet.append(not dd(t) and not any("DD1" in l for l in L))
check("settlement and siege kinds: nothing (no DD1 group, no DD1 log)", all(quiet), quiet)
DD.DETAIL_ON = False
t, L = run(own() + near() + far(250))
off = {g["name"] for g in t.last_groups}
check("switch off: no DD1 group, no DD1 log, A1.8 in an engine group", not dd(t) and not any("DD1" in l for l in L)
      and not (grp(t, "A1.8") or {"name": "DD1"})["name"].startswith("DD1"), off)
DD.DETAIL_ON = True

print("%d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
