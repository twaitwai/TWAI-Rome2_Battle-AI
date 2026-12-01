"""test_twai_gt2d.py - GT2 fix 4 (game test 20261129_172557 battle 2): the player's general E1.1 and his javelin rider
E1.2 rode alone round the army; "CMD4: cavalry group screens against E1.1, E1.2 (ratio 2.77 without the general, needs
1.5): A1.4, A1.5" and no rider attacked until his second general came near. EK1 (twai_easykill.py, hook in
twai_cmdcav._apply): at a group ratio of 2.0 or more an alone, catchable enemy rider (his general first) is charged.
Positions from the session at 17:44:58 (tick 90), types from twai_units.json. Start: python twai_dev\\tests\\test_twai_gt2d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_cavhold as CH
import twai_cmdcav as C4
import twai_easykill as EK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Gre_Royal_Cav", "A1.2": "Gre_Bronze_Shield_Pike", "A1.3": "AOR_9_lucanian_hoplites",
         "A1.4": "Gre_Tarantine_Cav", "A1.5": "AOR_9_Campanian_Cav", "A1.8": "AOR_10_Greek_Colonist_Levies",
         "E1.1": "Rom_General", "E1.2": "AOR_9_Campanian_Cav", "E1.3": "Rom_General", "E1.4": "Rom_Triarii",
         "E1.5": "Rom_Hastati", "E1.6": "Rom_Principes", "E1.9": "Gre_Light_Cav"}
MEN = {"A1.1": 28, "A1.2": 180, "A1.3": 149, "A1.4": 83, "A1.5": 59, "A1.8": 225, "E1.1": 29, "E1.2": 32, "E1.3": 25,
       "E1.4": 160, "E1.5": 160, "E1.6": 160, "E1.9": 100}
# E1.2 32 men: "CMD1: right own 1 (A1.4) 1072 vs 2 (E1.1,E1.2) 1199" (E1.1 29 men 551).
# 17:44:58 (tick 90): A1.4 on its DD1 slot, A1.5 riding south, his general and javelin rider riding north past them,
# his reinforcements 250 m and more to the north east
POS = {"A1.1": (-38, 414), "A1.2": (26, 354), "A1.3": (13, 400), "A1.4": (0, 269), "A1.5": (-20, 316),
       "A1.8": (-11, 351), "E1.1": (70, 215), "E1.2": (64, 220), "E1.3": (190, 440), "E1.4": (230, 500),
       "E1.5": (180, 520), "E1.6": (220, 520)}


def unit(uid, x, z, men=None):
    typ = TYPES[uid]
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ in ("Rom_General",) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN[uid], "routing": False, "moving": False,
            "visible": True, "ammo": 295.0 if uid == "A1.5" else None, "general": uid in ("A1.1", "E1.1", "E1.3"),
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos=None, drop=()):
    p = dict(POS, **(pos or {}))
    us = [unit(k, *v) for k, v in p.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (20.0, 385.0), (280.0, 575.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.8": "line2"}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.battle = {"kind": "field", "ai": "defender"}
    t.init_men = dict(MEN)
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.4", -3.0, 271.0), mv("Hammer left waits A1.5", "A1.5", -42.0, 357.0),
          mv("General", "A1.1", -38.0, 414.0), {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"},
          {"name": "Line 2", "units": ["A1.8"], "task": "halt"}]


def run(t, st):
    gs = [g for g in copy.deepcopy(GROUPS) if all(u in st["by_id"] for u in g["units"])]
    C4.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def c4(logs):
    return [x for x in logs if x.startswith("CMD4")]


print("--- 1. the session at 17:44:58: his general and javelin rider alone")
check("1a: switch on, values: ratio 2.0, alone 200 m, strike 20 s, reach 30 s",
      EK.EK1_ON is True and (EK.EK1_RATIO, EK.EK1_ALONE_M, EK.EK1_FIGHT_S, EK.EK1_REACH_S) == (2.0, 200.0, 20.0, 30.0))
logs = []
t = tactician(logs)
gs = run(t, scene(83))
ch = [x for x in c4(logs) if x.startswith("CMD4: cavalry group charges E1.1 (easy kill: ratio")]
check("1b: 'CMD4: cavalry group charges E1.1 (easy kill: ratio ..., alone ..., A1.4 7.5 vs 6.5 m/s ...)'",
      len(ch) == 1 and "A1.4 7.5 vs 6.5 m/s" in ch[0], c4(logs))
g4 = holder(gs, "A1.4")
check("1c: A1.4 (melee rider) attacks his general E1.1 at a run", g4.get("task") == "attack"
      and g4.get("target") == "E1.1" and g4.get("run") is True and not g4.get("keep_range_m"), g4)
g5 = holder(gs, "A1.5")
check("1d: the javelin rider A1.5 throws at E1.1 while it is free (attack with keep_range_m)", g5.get("task") == "attack"
      and g5.get("target") == "E1.1" and g5.get("keep_range_m"), g5)
gs = run(t, scene(84, pos={"E1.1": (66, 210), "E1.2": (60, 215)}))
check("1e: next tick the charge target E1.1 is kept", holder(gs, "A1.4").get("target") == "E1.1"
      and t._cmd4.get("state") == "charge" and t._cmd4.get("tgt") == "E1.1", t._cmd4)
EK.EK1_ON = False
logs = []
t = tactician(logs)
gs = run(t, scene(83))
EK.EK1_ON = True
check("1f: switch off reproduces the session: 'cavalry group screens against E1.1, E1.2 (ratio ...)': no attack",
      any(x.startswith("CMD4: cavalry group screens against E1.1, E1.2") for x in c4(logs))
      and holder(gs, "A1.4").get("task") != "attack", (c4(logs), holder(gs, "A1.4")))
logs = []
t = tactician(logs)
EK.EK1_ON = False
run(t, scene(83))
EK.EK1_ON = True
run(t, scene(84))
check("1g: a running screen turns into the charge ('cavalry group charges E1.1 (easy kill ...')",
      any(x.startswith("CMD4: cavalry group charges E1.1 (easy kill") for x in c4(logs))
      and t._cmd4.get("state") == "charge", c4(logs))

print("--- 2. no easy kill")
logs = []
t = tactician(logs)
gs = run(t, scene(83, pos={"E1.3": (150, 300)}))
check("2a: his second general E1.3 within 200 m of the target: no easy kill (screen)",
      not any("easy kill" in x for x in logs), c4(logs))
hs = scene(83, pos={"E1.3": (215, 360)})   # 205 m from E1.1, 6.5 m/s: there in about 30 s, before the strike ends
hctx = CH.Ctx(tactician([]), hs, {"u": {}})
check("2b: help that reaches his general before the strike is over (E1.3 205 m away, beyond 200 m, but within our "
      "time + 20 s): no easy kill on E1.1", EK.pick(hctx, [hs["by_id"]["A1.4"], hs["by_id"]["A1.5"]],
                                                    [hs["by_id"]["E1.1"]], 2.7) == (None, None))
st = scene(83)
ctx = CH.Ctx(t, st, {"u": {}})
team = [st["by_id"]["A1.4"], st["by_id"]["A1.5"]]
ens = [st["by_id"]["E1.1"], st["by_id"]["E1.2"]]
check("2c: pick() itself: E1.1 first (his general before the weaker javelin rider)", EK.pick(ctx, team, ens, 2.77)[0]
      is not None and EK.pick(ctx, team, ens, 2.77)[0]["id"] == "E1.1")
check("2d: group ratio 1.9 (CMD4 acts, but no good ratio): no easy kill", EK.pick(ctx, team, ens, 1.9) == (None, None))
check("2e: only javelin skirmishers in the group: no easy kill (no melee rider to catch it)",
      EK.pick(ctx, [st["by_id"]["A1.5"]], ens, 3.0) == (None, None))
check("2i: a group with the general riding (CMD4 mode gen): no easy kill (the general is more important)",
      EK.pick(ctx, team + [st["by_id"]["A1.1"]], ens, 3.0) == (None, None))
fast = scene(83, pos={"E1.9": (40, 185)}, drop=("E1.1", "E1.2"))
ctx2 = CH.Ctx(t, fast, {"u": {}})
check("2f: a target faster than every melee rider of the group (Gre_Light_Cav vs A1.4) is not chased",
      EK.pick(ctx2, [fast["by_id"]["A1.4"], fast["by_id"]["A1.5"]], [fast["by_id"]["E1.9"]], 3.0) == (None, None)
      if EK._speed(t, fast["by_id"]["E1.9"]) > EK._speed(t, fast["by_id"]["A1.4"]) else True,
      (EK._speed(t, fast["by_id"]["E1.9"]), EK._speed(t, fast["by_id"]["A1.4"])))
farst = scene(83, pos={"E1.1": (60, -60), "E1.2": (50, -50)})
ctx3 = CH.Ctx(t, farst, {"u": {}})
check("2g: the target more than 30 s away from the nearest melee rider: no easy kill",
      EK.pick(ctx3, [farst["by_id"]["A1.4"]], [farst["by_id"]["E1.1"], farst["by_id"]["E1.2"]], 3.0) == (None, None))
try:
    ok = EK.pick(None, team, ens, 3.0) == (None, None) and EK.pick(ctx, [], ens, 3.0) == (None, None) \
        and EK.pick(ctx, team, [], None) == (None, None)
except Exception as e:  # noqa
    ok = e
check("2h: broken input never raises ((None, None))", ok is True, ok)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
