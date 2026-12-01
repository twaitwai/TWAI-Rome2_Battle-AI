"""test_twai_fort2b.py - FORT2b (owner answers 29.11., twai_fort2.py): the tower owner model (every tower starts on
the defender side, a side change after 30 s with only the other side's units in the area, logged "FORT2: tower <X>
now <side>"), any unit kind takes a tower (foot, riders, the general), the attacker stages against the towers he does
not own, the defender retakes a lost tower when stronger there (the general only without a shock threat).
Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_fort2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_fort as F
import twai_fort2 as F2
import twai_paths as P
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
F2.FORT2_ON = True   # this test pins its switch
F._MODELS.pop(KARTEN, None)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR, PRIN = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears", "Rom_Principes_Early_Allied"
LANCER = "3c_Ala_Armoured_Steppe_Lancers"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.7": ("3c_Aux_Archers", "ranged"), "A1.9": (LANCER, "cav")}
for _i in range(1, 14):
    TYPES["E1.%d" % _i] = (PRIN, "inf")
TYPES["E1.14"] = (LANCER, "cav")


def unit(uid, x, z, men=150):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 20 if kind == "ranged" else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, x, z, (men or {}).get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="defender", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.game_dir = GAME
    t.battle = {"kind": "field", "ai": ai, "battle_type": "land_normal", "text": "BATTLE TYPE FIELD BATTLE"}
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def foes(st):
    return [u for u in st["units"] if u["side"] == "E"]


def grp(uid, name):
    return {"name": "FORT1 %s" % name, "units": [uid], "task": "move", "to": list(m.plaza)}


def ss(side, lost=()):
    s = {"said": set(), "fort": side, "f2towers": {}}
    for a in lost:
        s["f2towers"][a["name"]] = {"holder": "attacker", "since": None, "by": None}
    return s


m = F.encampment(KARTEN)
TA = m.tower_areas
tw = TA[3]
IN40 = V._add(tw["pt"], V._norm(*F2._sub(m.plaza, tw["pt"])), 40.0)   # 40 m inside from the tower towards the plaza
FAR = (600.0, 600.0)

# ---------------------------------------------------------------- 1. the owner model
s0 = {"said": set(), "fort": "defender"}
check("owner model: every tower starts on the defender side (no b= lines in a fort battle)",
      len(TA) == 4 and all(F2.holder(s0, a) == "defender" for a in TA), [F2.holder(s0, a) for a in TA])
lg = []
t1 = tactician(logs=lg)
st = scene(50, {"A1.2": IN40, "E1.14": TA[0]["pt"]})
sx = {"said": set(), "fort": "defender"}
for tk in (50, 79):
    st["tick"] = tk
    F2.towers_update(t1, st, sx, m)
early = F2.holder(sx, TA[0])
st["tick"] = 80
F2.towers_update(t1, st, sx, m)
check("his rider alone 29 s: still defender; 30 s: the tower changes side (any kind takes, 30 s)",
      early == "defender" and F2.holder(sx, TA[0]) == "attacker", (early, sx["f2towers"]))
check("the side change is logged as FORT2: tower <X> now attacker",
      any(x.startswith("FORT2: tower %s now attacker" % F2.tower_name(TA[0])) for x in lg), lg)
st2 = scene(90, {"A1.2": TA[0]["pt"], "E1.14": TA[0]["pt"]})
for tk in (90, 125):
    st2["tick"] = tk
    F2.towers_update(t1, st2, sx, m)
check("both sides in the area: no side change (the clock stops)", F2.holder(sx, TA[0]) == "attacker"
      and sx["f2towers"][TA[0]["name"]]["since"] is None, sx["f2towers"][TA[0]["name"]])
st3 = scene(130, {"A1.1": TA[0]["pt"]})
for tk in (130, 160):
    st3["tick"] = tk
    F2.towers_update(t1, st3, sx, m)
check("our general alone 30 s in the lost area: the tower is ours again (logged now defender)",
      F2.holder(sx, TA[0]) == "defender" and any(x.startswith("FORT2: tower %s now defender" % F2.tower_name(TA[0]))
                                                   for x in lg), (sx["f2towers"], lg[-1:]))

# ---------------------------------------------------------------- 2. attacker: staging by the owner model
g0 = m.gaps[0]
sa = {"said": set(), "fort": "attacker"}
d_all = F2._out_of_range(None, sa, m, g0["pt"], g0["out"], V.VIL1_STAGE_M)
sb = {"said": set(), "fort": "attacker", "f2towers": {a["name"]: {"holder": "attacker", "since": None, "by": None}
                                                       for a in TA}}
d_none = F2._out_of_range(None, sb, m, g0["pt"], g0["out"], V.VIL1_STAGE_M)
check("attack staging: out of range of his towers; towers the attacker owns are ignored (staging at the VIL1 distance)",
      d_all >= F2.tower_range() and d_none == V.VIL1_STAGE_M, (d_all, d_none))

# ---------------------------------------------------------------- 3. attacker takers: any kind
la = []
res = F2.attack_post(tactician("attacker", la), scene(60, {"A1.9": IN40, "E1.1": FAR}), ss("attacker"), m,
                     [grp("A1.9", "riders A1.9 on E1.1")], [], 60)
check("attack: a rider inside takes the free tower area when stronger there (logged with its kind)",
      res[0]["name"] == "FORT1 tower %s A1.9" % tw["name"] and V._d(res[0]["to"], tw["pt"]) < 0.1
      and any(x.startswith("FORT2: A1.9 takes the %s area (cav" % tw["name"]) for x in la), (res[0], la))
lg = []
res = F2.attack_post(tactician("attacker", lg), scene(60, {"A1.1": IN40, "E1.1": FAR}), ss("attacker"), m,
                     [grp("A1.1", "South gap A1.1 to the centre")], [], 60)
near = {"A1.1": IN40, "A1.2": V._add(IN40, (0.0, 10.0)), "A1.4": V._add(IN40, (0.0, -10.0)),
        "E1.14": V._add(IN40, (30.0, 0.0)), "E1.1": FAR}   # our foot keeps the ratio good, his lancers are a threat
GMEN = {"A1.1": 60}   # a worn bodyguard: his lancers have over 0.8 of its power (twai_fort.threat)
res2 = F2.attack_post(tactician("attacker"), scene(60, near, GMEN), ss("attacker"), m,
                      [grp("A1.1", "South gap A1.1 to the centre")], [], 60)
check("attack: the general inside takes it (logged general); not with his lancers close (shock threat)",
      res[0]["name"] == "FORT1 tower %s A1.1" % tw["name"] and any("(general," in x for x in lg)
      and res2[0]["name"].endswith(" to the centre"), (res[0]["name"], res2[0]["name"]))
s_own = ss("attacker", lost=TA)
res = F2.attack_post(tactician("attacker"), scene(60, {"A1.2": IN40, "E1.1": FAR}), s_own, m,
                     [grp("A1.2", "South gap A1.2 to the centre")], [], 60)
check("attack: towers the attacker owns are no target (the group stays)", res[0]["name"].endswith(" to the centre")
      and not s_own.get("f2take"), res[0]["name"])
stf = scene(60, {"A1.2": IN40, "E1.1": V._add(IN40, (5.0, 0.0))})
res = F2.attack_post(tactician("attacker"), stf, ss("attacker"), m, [grp("A1.2", "South gap A1.2 fight")],
                     foes(stf), 60)
check("attack: a unit in a fight is no taker", res[0]["name"].endswith(" fight"), res[0]["name"])

# ---------------------------------------------------------------- 4. defender retakes a lost tower
ld = []
sd = ss("defender", lost=[tw])
res = F2.defend_post(tactician(logs=ld), scene(60, {"A1.4": IN40, "E1.1": FAR}), sd, m,
                     [grp("A1.4", "reserve A1.4")], [], 60)
check("defence: a reserve unit inside retakes the lost tower area when stronger there (logged retakes)",
      res[0]["name"] == "FORT1 tower %s A1.4" % tw["name"] and V._d(res[0]["to"], tw["pt"]) < 0.1
      and any(x.startswith("FORT2: A1.4 retakes the %s area" % tw["name"]) for x in ld) and sd["f2take"], (res[0], ld))
res = F2.defend_post(tactician(), scene(60, {"A1.7": IN40, "E1.1": FAR}), ss("defender", lost=[tw]), m,
                     [grp("A1.7", "archers %s A1.7" % tw["name"])], [], 60)
check("defence: any kind retakes (an archer at the walls)", res[0]["name"] == "FORT1 tower %s A1.7" % tw["name"],
      res[0]["name"])
res = F2.defend_post(tactician(), scene(60, {"A1.2": IN40, "E1.1": FAR}), ss("defender", lost=[tw]), m,
                     [grp("A1.2", "hold South gap A1.2")], [], 60)
check("defence: a gap holder never leaves its gap for a tower", res[0]["name"] == "FORT1 hold South gap A1.2",
      res[0]["name"])
res = F2.defend_post(tactician(), scene(60, {"A1.4": IN40, "E1.1": FAR}), ss("defender"), m,
                     [grp("A1.4", "reserve A1.4")], [], 60)
check("defence: a tower still held is no target", res[0]["name"] == "FORT1 reserve A1.4", res[0]["name"])
bad = dict({"A1.4": IN40}, **{"E1.%d" % i: V._add(tw["pt"], (4.0 * i, 0.0)) for i in range(1, 6)})
res = F2.defend_post(tactician(), scene(60, bad), ss("defender", lost=[tw]), m, [grp("A1.4", "reserve A1.4")], [], 60)
check("defence: not with his foot stronger at the tower (local ratio under 1.1)", res[0]["name"] == "FORT1 reserve A1.4",
      res[0]["name"])
lg = []
res = F2.defend_post(tactician(logs=lg), scene(60, {"A1.1": IN40, "E1.1": FAR}), ss("defender", lost=[tw]), m,
                     [grp("A1.1", "general A1.1")], [], 60)
res2 = F2.defend_post(tactician(), scene(60, near, GMEN), ss("defender", lost=[tw]), m, [grp("A1.1", "general A1.1")], [], 60)
check("defence: the general retakes with a good ratio and no shock threat; not with his lancers close",
      res[0]["name"] == "FORT1 tower %s A1.1" % tw["name"] and res2[0]["name"] == "FORT1 general A1.1",
      (res[0]["name"], res2[0]["name"]))
sk = ss("defender", lost=[tw])
F2.defend_post(tactician(), scene(60, {"A1.4": IN40, "E1.1": FAR}), sk, m, [grp("A1.4", "reserve A1.4")], [], 60)
worse = dict({"A1.4": V._add(tw["pt"], (0.0, 0.0))}, **{"E1.%d" % i: V._add(tw["pt"], (6.0 * i, 3.0))
                                                         for i in range(1, 5)})
res = F2.defend_post(tactician(), scene(61, worse), sk, m, [grp("A1.4", "reserve A1.4")], [], 61)
check("the taker gives up when the local ratio falls under 1.0 (its group stays the FORT1 one)",
      res[0]["name"] == "FORT1 reserve A1.4" and tw["name"] not in sk["f2take"], (res[0]["name"], sk["f2take"]))
sk["f2towers"][tw["name"]]["holder"] = "defender"
F2.defend_post(tactician(), scene(62, {"A1.4": IN40}), sk, m, [grp("A1.4", "reserve A1.4")], [], 62)
check("a tower back on our side clears its taker", not sk["f2take"], sk["f2take"])

# ---------------------------------------------------------------- 5. the hook and the play text
hook = open(os.path.join(MOD_CODE, "twai_fort.py"), encoding="utf-8").read()
check("hook: twai_fort.groups calls defend_post after the defence, behind FORT2 on()",
      "out = F2.defend_post(tac, st, s, m, out, foes, now)" in hook)
check("play text: the defender retakes a lost tower, the attacker takes with any unit inside",
      "lost tower is retaken" in F2.play_text(tactician(), None, "defender")
      and "a unit inside takes a tower area" in F2.play_text(tactician("attacker"), None, "attacker"))

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
