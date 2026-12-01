"""test_twai_riv1.py - RIV1: river and bridge battles (twai_river.py, owner rules karte/battle_river.md river.1 to
river.10). A synthetic vision map (24 x 24 cells of 30 m: a river from west to east with two fords and a bridge, as
Claude's preview map gives it) and a synthetic game grid (shallow banks along the whole river, a deep middle, two real
fords). The battle type "land_bridge" stands for the real campaign string (open until the first river battle).
Start: python twai_dev\\tests\\test_twai_riv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import types

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_localplan as LP
import twai_mapfiles as M
import twai_river as RV
import twai_tactics as T
import twai_terrain as TER
import twai_terrainmap as TM

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR, SWORD = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears", "3c_Ala_Alani_Axemen"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.3": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.5": (HOPL, "inf"), "A1.6": (SPEAR, "inf"), "A1.7": (SWORD, "inf"), "A1.8": ("3c_Aux_Archers", "ranged"),
         "A1.9": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "A1.10": (HOPL, "inf"), "A1.11": (SWORD, "inf")}
for _i in range(1, 13):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied" if _i % 2 else "Rom_Hastati_Early_Allied", "inf")
FOOT = ["A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7", "A1.10", "A1.11"]
OWN = {"A1.1": (0, -290), "A1.2": (-250, -200), "A1.3": (-170, -200), "A1.4": (-90, -200), "A1.5": (-10, -200),
       "A1.6": (70, -200), "A1.7": (150, -200), "A1.10": (230, -200), "A1.11": (300, -200), "A1.8": (0, -240),
       "A1.9": (250, -260)}
HIS = {"E1.%d" % i: (-330 + 60 * (i - 1), 230) for i in range(1, 13)}
EFF = {"stat": {"shallow_water": {"stat_speed": 0.65}, "deep_water": {"stat_speed": 0.4}},
       "move": {"cavalry": {"shallow_water": 0.65, "deep_water": 0.4, "grass": 1.0}},
       "enum": {1: ["grass"], 6: ["deep_water"], 7: ["rock", "shallow_water"]}, "from": {}, "packs": [],
       "height": {}}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


def scene(tick, pos, men=None):
    men = men or {}
    us = [unit(k, x, z, men.get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


# --- Claude's preview map: river in rows 11 and 12 (z -30 to 30), fords in columns 3-4 and 19-20, a bridge at 12
ROWS = []
for _r in range(24):
    ROWS.append("".join(("F" if _c in (3, 4, 19, 20) else "R" if _c == 12 else "W") if _r in (11, 12) else "."
                        for _c in range(24)))
TER_MAP = {"terrain": ROWS, "heights": ["0" * 24] * 24, "crossings": [{"cell": [11, 12], "kind": "bridge"}],
           "lines": [], "points": []}
FRAME = TER.MapFrame(complex(30, 0), complex(-360, 360), False)
TMP = tempfile.mkdtemp(prefix="riv1_")
TER.LAST_MAP[TMP] = (TER_MAP, FRAME)


def tactician(ai="defender", logs=None, bt="land_bridge", vision=True):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -200.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend" if ai == "defender" else "attack"}
    t.roles = {"A1.1": "general", "A1.8": "missile", "A1.9": "hammer_left"}
    t.roles.update({u: ("line1" if i % 2 else "line2") for i, u in enumerate(FOOT)})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "field", "ai": ai, "battle_type": bt}
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    if vision:
        t.game_dir = TMP
        t.map_bounds = TER.bounds(TER_MAP, FRAME)
    return t


def riv(t):
    return [g for g in t.last_groups if g["name"].startswith("RIV1 ")]


def by_unit(t):
    return {x: g for g in t.last_groups for x in g["units"]}


def sig(t):
    return json.dumps(sorted(t.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)


def depth(c, p):
    """Metres beyond the far exit of crossing c towards his side."""
    return -((p[0] - c["far"][0]) * c["n"][0] + (p[1] - c["far"][1]) * c["n"][1])


try:
    print("--- 1. detection: battle type, terrain source, crossings")
    lg = []
    t = tactician(logs=lg)
    t.step(scene(10, dict(OWN, **HIS)))
    m = RV.state(t)["model"]
    cr = m.crossings if m else []
    kinds = [c["kind"] for c in cr]
    check("vision map: two fords and the bridge found where they are, logged with the raw battle type",
          kinds == ["ford", "bridge", "ford"] and abs(cr[0]["pos"][0] + 230) < 40 and abs(cr[1]["pos"][0] - 15) < 20
          and abs(cr[2]["pos"][0] - 240) < 40 and all(abs(c["pos"][1]) < 30 for c in cr)
          and any(x.startswith("RIV1: battle type land_bridge: river battle, 3 crossings") for x in lg),
          ([(c["name"], c["pos"]) for c in cr], [x for x in lg if "RIV1" in x]))

    N, CELL = 200, 5.0
    hv, wv, gv = [], [], []
    for iy in range(N):
        for ix in range(N):
            x, z = -500 + CELL * (ix + 0.5), 500 - CELL * (iy + 0.5)
            river = abs(z) <= 30
            ford = river and (-260 <= x <= -220 or 220 <= x <= 260)
            deep = river and not ford and abs(z) <= 18
            hv.append(-3.0 if deep else -0.8 if river else 0.0)
            wv.append(0.0 if river else -1000.0)
            gv.append(6 if deep else 7 if river else 1)
    TILE = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, wv), M.Grid(N, N, gv, 1.0), None, CELL)
    tg = tactician(vision=False)
    tg.tr1_game = (TILE, {"x0": -500.0, "z0": 500.0, "rot": 0.0, "cell": CELL, "dh": 0.0})
    tg.step(scene(10, dict(OWN, **HIS)))
    mg = RV.state(tg)["model"]
    cg = mg.crossings if mg else []
    raw = TM.terrain(tg).crossings()
    check("game grid with shallow banks: only the two real fords survive the walk across (no deep water)",
          TM.terrain(tg).name == "game" and len(raw) > 4 and [c["kind"] for c in cg] == ["ford", "ford"]
          and abs(cg[0]["pos"][0] + 240) < 30 and abs(cg[1]["pos"][0] - 240) < 30,
          (len(raw), [(c["name"], c["pos"]) for c in cg]))

    lg3 = []
    t3 = tactician(logs=lg3, vision=False)
    t3.step(scene(10, dict(OWN, **HIS)))
    check("live heights only: crossings unknown is logged with the battle type, the field logic leads",
          not riv(t3) and any(x.startswith("RIV1: battle type land_bridge: crossings unknown") for x in lg3), lg3)

    lg4 = []
    t4 = tactician(logs=lg4)
    t4.step(scene(10, dict(OWN, **{k: (x, -330) for k, (x, z) in HIS.items()})))
    check("the river does not lie between the armies: logged, no RIV1 group",
          not riv(t4) and any("does not lie between the armies" in x for x in lg4), [x for x in lg4 if "RIV1" in x])

    print("--- 2. defence by quality: ford blocks (river.1, river.5)")
    lg = []
    t = tactician(logs=lg)
    AC.write(t, "A1.11", "Claude", "Claude directive", 10, until=500)
    st = scene(10, dict(OWN, **HIS))
    t.step(st)
    s = RV.state(t)
    m = s["model"]
    blocks = s["blocks"] or {}
    order = RV._ranked(t, m, RV._his(st))
    rank = {u: RV.holder_rank(t, st["by_id"][u]) for v in blocks.values() for u in v}
    check("every crossing 1 to 2 blockers, only pikes and hoplites; the most threatened one gets a pike and a second",
          sorted(blocks) == ["bridge 2", "ford 1", "ford 3"] and all(1 <= len(v) <= 2 for v in blocks.values())
          and set(rank.values()) <= {0, 1} and rank.get(blocks[order[0]["name"]][0]) == 0
          and len(blocks[order[0]["name"]]) == 2 and s["mode"] == "quality"
          and any(x.startswith("RIV1: defence by quality") for x in lg), (blocks, rank, s["mode"]))
    g = by_unit(t)
    ok = True
    for cname, ids in blocks.items():
        c = m.crossing(cname)
        for u in ids:
            gu = g.get(u) or {}
            ok = ok and gu.get("name", "").startswith("RIV1 block %s" % cname) and gu.get("task") == "move" \
                and RV._d(gu["to"], c["near"]) <= 40 and m.side(gu["to"]) > m.hw and gu["face"] == list(c["far"])
    check("blockers stand at the near exit on our bank and face across", ok, {u: g.get(u) for u in rank})
    sup, gen, mis = g.get("A1.6") or {}, g.get("A1.1") or {}, g.get("A1.8") or {}
    check("support, riders and general behind the blocks, missiles behind a block",
          sup.get("name") == "RIV1 support" and m.side(sup["to"]) > m.hw + 100
          and (g.get("A1.9") or {}).get("name") == "RIV1 riders" and gen.get("name") == "RIV1 general A1.1"
          and m.side(gen["to"]) > m.side(sup["to"]) and mis.get("name", "").startswith("RIV1 missiles A1.8")
          and min(RV._d(mis["to"], c["near"]) for c in m.crossings) < 80 and m.side(mis["to"]) > m.hw,
          (sup, g.get("A1.9"), gen, mis))
    mine = {u for gr in riv(t) for u in gr["units"]}
    check("arbiter: RIV1 units hold claims of class task, the unit under a Claude directive is not taken",
          "A1.11" not in mine and mine and all((AC.claim_of(t, u) or {}).get("src") == "RIV1"
                                               and (AC.claim_of(t, u) or {}).get("cls") == "task" for u in mine),
          (sorted(mine), {u: AC.claim_of(t, u) for u in sorted(mine)}))

    b1 = blocks["ford 1"][0]
    spot = g[b1]["to"]
    c1 = m.crossing("ford 1")
    pos = dict(OWN, **HIS)
    pos[b1] = tuple(spot)
    pos["E1.1"] = (spot[0], spot[1] + 20)
    lg2 = []
    t.log = lg2.append
    t.step(scene(12, pos))
    g = by_unit(t)
    hp = [gr for gr in riv(t) if gr["name"].startswith("RIV1 help ford 1")]
    check("a blocker in melee fights its enemy and gets one helper from the support (help in the fight, river.5)",
          g[b1]["task"] == "attack" and g[b1]["target"] == "E1.1" and len(hp) == 1 and hp[0]["target"] == "E1.1"
          and hp[0]["units"][0] not in rank and any("helps the block at ford 1" in x for x in lg2),
          (g[b1], hp, lg2))
    t.step(scene(43, pos))
    hp2 = [gr for gr in riv(t) if gr["name"].startswith("RIV1 help ford 1")]
    t.step(scene(74, pos))
    hp3 = [gr for gr in riv(t) if gr["name"].startswith("RIV1 help ford 1")]
    check("help now and then: after %d s the helper goes back, the block rests, then help again" % RV.RIV1_HELP_S,
          not hp2 and len(hp3) == 1 and any("back from the block at ford 1" in x for x in lg2), (hp2, hp3))

    t2 = tactician()
    t2.step(scene(10, dict(OWN, **HIS)))
    bl2 = {u for v in RV.state(t2)["blocks"].values() for u in v}
    t2.step(scene(11, dict(OWN, **dict(HIS, **{"E1.6": (-100, -130)}))))
    belt = [gr for gr in riv(t2) if gr["name"].startswith("RIV1 belt ")]
    g2 = by_unit(t2)
    bd = RV.state(t2)["belt"]   # RIV1's choice; a later safety writer (SW1 spears take the charge) may take one
    check("a unit that came over away from the blocks gets %d attackers, the blockers keep their crossing"
          % RV.RIV1_GANG, len(bd) == RV.RIV1_GANG and set(bd.values()) == {"E1.6"} and not set(bd) & bl2
          and belt and all(gr["target"] == "E1.6" for gr in belt)
          and all(g2[u]["name"].startswith("RIV1 block ") for u in bl2), (bd, belt, {u: g2[u]["name"] for u in bl2}))

    print("--- 3. defence by mass: let him cross (river.2, river.6)")
    lg5 = []
    t5 = tactician(logs=lg5)
    RV.state(t5)["mode"] = "mass"
    t5.step(scene(10, dict(OWN, **HIS)))
    s5 = RV.state(t5)
    m5 = s5["model"]
    nb = [u for v in s5["blocks"].values() for u in v]
    wt = [gr for gr in riv(t5) if gr["name"] == "RIV1 wait"]
    check("the army waits %d m back in the open, at most one strong blocker (pike or hoplite)" % RV.RIV1_BACK_M,
          len(nb) <= 1 and all(RV.holder_rank(t5, unit(u, 0, 0)) <= 1 for u in nb) and len(wt) == 1
          and m5.side(wt[0]["to"]) > m5.hw + RV.RIV1_BACK_M - 30 and any("let him cross" in x for x in lg5),
          (nb, wt, [x for x in lg5 if "RIV1" in x]))
    c3 = m5.crossing("ford 3")
    t5.step(scene(11, dict(OWN, **dict(HIS, **{"E1.3": (-60, -140), "E1.5": (c3["pos"][0], c3["pos"][1])}))))
    belt = [gr for gr in riv(t5) if gr["name"].startswith("RIV1 belt ")]
    check("conveyor belt: the unit that came over gets %d attackers, the one still in the water none" % RV.RIV1_GANG,
          len(belt) == RV.RIV1_GANG and all(gr["target"] == "E1.3" for gr in belt), belt)
    over = dict(HIS, **{"E1.%d" % i: (-300 + 90 * i, -150) for i in range(1, 8)})
    t5.step(scene(12, dict(OWN, **over)))
    n12 = len(riv(t5))
    t5.step(scene(13, dict(OWN, **over)))
    check("he is over in force: one field battle (simple version of river.6), the field logic leads for good",
          n12 == 0 and not riv(t5) and RV.state(t5)["done"] and any("over in force" in x for x in lg5),
          [x for x in lg5 if "RIV1" in x][-2:])

    print("--- 4. attack: broad crossing, coherence, hand over (river.7, river.8, river.9)")
    lga = []
    ta = tactician("attacker", logs=lga)
    RV.state(ta)["mode"] = "mass"
    ta.step(scene(10, dict(OWN, **HIS)))
    sa = RV.state(ta)
    ma, a = sa["model"], sa["att"] or {}
    cg = [gr for gr in riv(ta) if gr["name"].startswith("RIV1 cross ")]
    used_c = {gr["name"].split()[-2] + " " + gr["name"].split()[-1] for gr in cg}
    ok = bool(cg)
    for gr in cg:
        c = ma.crossing(a["cross"][gr["units"][0]])
        ok = ok and len(gr["units"]) == 1 and gr["waypoints"] == [list(c["near"]), list(c["far"])] and gr["run"]
    th = tactician("attacker")
    RV.state(th)["mode"] = "mass"
    sth = scene(10, dict(OWN, **HIS))
    for _u in sth["units"]:
        _u["visible"] = _u["side"] != "E"          # his army out of sight: last positions only
    if VI.VIS1_ON:   # VIS1: last positions need a sighting first (a never-seen army is not known)
        th.step(scene(9, dict(OWN, **HIS)))
    th.step(sth)
    hid = [gr for gr in riv(th) if gr["name"].startswith("RIV1 cross ")]
    check("mass: the army crosses at several crossings at once, one unit groups over near and far exit, running; "
          "also with his army out of sight", a.get("mode") == "broad" and len(used_c) >= 2 and ok and hid,
          (a.get("mode"), used_c, cg[:2], len(hid)))
    ok = all(0 <= depth(ma.crossing(a["cross"][u]), p) <= RV.RIV1_AHEAD_M for u, p in a["slot"].items())
    ga = by_unit(ta)
    check("no unit far ahead: every landing slot within %d m of the far exit, general and riders wait on our bank"
          % RV.RIV1_AHEAD_M, ok and ga["A1.1"]["name"].startswith("RIV1 wait ")
          and ga["A1.9"]["name"].startswith("RIV1 wait ") and ma.side(ga["A1.1"]["to"]) > ma.hw,
          (ga.get("A1.1"), ga.get("A1.9")))
    part = ["A1.2", "A1.3", "A1.6", "A1.7", "A1.10"]
    pos = dict(OWN, **HIS)
    pos.update({u: tuple(a["slot"][u]) for u in part})
    ta.step(scene(11, pos))
    ga = by_unit(ta)
    check("half the foot over: the general and the riders follow, the units over hold the bridgehead",
          ga["A1.1"]["name"].startswith("RIV1 cross A1.1") and ga["A1.9"]["name"].startswith("RIV1 cross A1.9")
          and all(ga[u]["name"].startswith("RIV1 bridgehead ") for u in part),
          {u: ga[u]["name"] for u in ["A1.1", "A1.9"] + part})
    pos.update({u: tuple(a["slot"][u]) for u in OWN})
    ta.step(scene(12, pos))
    check("crossing done: the field logic leads (river.7), the anchor is on the far bank",
          not riv(ta) and sa["done"] and ma.side(ta.anchor) < -ma.hw and any("crossing done" in x for x in lga),
          (ta.anchor, [x for x in lga if "RIV1" in x][-2:]))

    print("--- 5. attack by quality: bridgehead, held crossing (river.9, river.10)")
    lgq = []
    tq = tactician("attacker", logs=lgq)
    stq = scene(10, dict(OWN, **HIS))
    tq.step(stq)
    sq = RV.state(tq)
    mq, aq = sq["model"], sq["att"] or {}
    cq = mq.crossing(aq["use"][0]) if aq.get("use") else None
    cgq = [gr for gr in riv(tq) if gr["name"].startswith("RIV1 cross ")]
    top = sorted((tq.power(stq["by_id"][u]) for u in FOOT), reverse=True)[:RV.RIV1_FIRST_N]
    wq = [gr for gr in riv(tq) if gr["name"] == "RIV1 wait %s" % (cq or {}).get("name")]
    check("quality: one crossing, the %d strongest foot cross first to the bridgehead, the rest waits on our bank"
          % RV.RIV1_FIRST_N, sq["mode"] == "quality" and aq.get("mode") == "head" and len(aq["use"]) == 1
          and sorted(gr["units"][0] for gr in cgq) == sorted(aq["first"])
          and sorted((tq.power(stq["by_id"][u]) for u in aq["first"]), reverse=True) == top
          and all(abs(depth(cq, aq["slot"][u]) - RV.RIV1_HEAD_M) < 1 for u in aq["first"])
          and len(wq) == 1 and mq.side(wq[0]["to"]) > mq.hw, (sq["mode"], aq.get("first"), cgq, wq))
    pos = dict(OWN, **HIS)
    pos["E1.6"] = (cq["far"][0], cq["far"][1] + 10)
    tq.step(scene(11, pos))
    fq = [gr for gr in riv(tq) if gr["name"].startswith("RIV1 first ")]
    gq = by_unit(tq)
    first = fq[0]["units"][0] if fq else None
    e16 = unit("E1.6", *pos["E1.6"])
    exp = min((stq["by_id"][u] for u in FOOT), key=lambda u: (RV.VRANK.get(RV._verdict(tq, u, e16), 1),
                                                              -tq.power(u)))["id"]
    check("held crossing: the strongest unit attacks the holder first, the others wait, the missiles shoot",
          len(fq) == 1 and fq[0]["target"] == "E1.6" and first == exp
          and all(gq[u]["name"].startswith("RIV1 wait ") for u in FOOT if u != first and u in gq
                  and gq[u]["name"].startswith("RIV1 ")) and gq["A1.8"]["name"].startswith("RIV1 missiles A1.8")
          and any("held by E1.6: %s goes first" % first in x for x in lgq), (fq, exp, gq.get("A1.8")))
    tq.step(scene(12, pos))
    n_even = len([gr for gr in riv(tq) if gr["name"].startswith("RIV1 first ")])
    tq.step(scene(13, pos, men={first: 60}))
    n_lose = len([gr for gr in riv(tq) if gr["name"].startswith("RIV1 first ")])
    sec = RV.state(tq)["fight"].get(cq["name"], {}).get("second")
    tq.step(scene(14, pos, men={first: 50, sec: 60} if sec else {first: 50}))
    n_both = len([gr for gr in riv(tq) if gr["name"].startswith("RIV1 first ")])
    check("a second from the same side only when the first is losing, never a third (river.10)",
          n_even == 1 and n_lose == 2 and n_both == 2 and any("is losing at" in x for x in lgq),
          (n_even, n_lose, n_both))
    lgb = []
    tb = tactician("attacker", logs=lgb)
    RV.state(tb)["mode"] = "mass"
    tb.step(scene(10, dict(OWN, **HIS)))
    ab = RV.state(tb)["att"]
    before = {u for u, c in ab["cross"].items() if c == "ford 1"}
    f1 = RV.state(tb)["model"].crossing("ford 1")
    tb.step(scene(11, dict(OWN, **dict(HIS, **{"E1.1": (f1["far"][0], f1["far"][1] + 10)}))))
    moved = {u for u in before if ab["cross"][u] != "ford 1"}
    check("mass against a held crossing: the strongest goes first, half of the others go to another crossing",
          moved and len(moved) <= len(before) // 2 and any("ford 1 held, %d units go to" % len(moved) in x
                                                           for x in lgb)
          and len([gr for gr in riv(tb) if gr["name"].startswith("RIV1 first ")]) == 1,
          (before, moved, [x for x in lgb if "RIV1" in x]))

    print("--- 6. unchanged without a river battle, switch off, level easy")
    ton, toff = tactician(bt="land_normal", logs=[]), tactician(bt="land_normal", logs=[])
    lon, loff = [], []
    ton.log, toff.log = lon.append, loff.append
    ton.step(scene(10, dict(OWN, **HIS)))
    RV.RIV1_ON = False
    try:
        toff.step(scene(10, dict(OWN, **HIS)))
        lgo = []
        tof = tactician(logs=lgo)
        tof.step(scene(10, dict(OWN, **HIS)))
        lp_off = RV.local_plan(tof, scene(10, dict(OWN, **HIS)))
    finally:
        RV.RIV1_ON = True
    check("land_normal on the same river map: the same groups with RIV1 on and off, no RIV1 line",
          sig(ton) == sig(toff) and not riv(ton) and not any("RIV1" in x for x in lon + loff), (len(lon), len(loff)))
    check("switch off in a river battle: no RIV1 group, no RIV1 line, no state, no local plan",
          not riv(tof) and not any("RIV1" in x for x in lgo) and "_riv1" not in tof.__dict__ and lp_off is None,
          [x for x in lgo if "RIV1" in x])
    lge = []
    cm = types.SimpleNamespace(level="easy", tac=tactician(), log=lge.append, plan_log=os.path.join(TMP, "plans.txt"))
    cm.tac.plan = None
    cm.tac.step(scene(10, dict(OWN, **HIS)))
    ok = LP.step(cm, scene(10, dict(OWN, **HIS)))
    rec = [json.loads(x) for x in open(cm.plan_log, encoding="utf-8")] if os.path.exists(cm.plan_log) else []
    me = RV.state(cm.tac)["model"]
    tpa = tactician("attacker")
    tpa.step(scene(10, dict(OWN, **HIS)))
    pa = RV.local_plan(tpa, scene(10, dict(OWN, **HIS)))
    check("level easy (twai_localplan.step): the river start plan, logged and recorded; defence anchor on our bank, "
          "attack anchor on the far bank",
          ok and cm.tac.plan["intent"].startswith("Local plan (river, RIV1)") and len(rec) == 1
          and rec[0]["situation"]["kind"] == "river"
          and any("battle type land_bridge, maybe a river crossing" in x for x in lge)
          and any(x.startswith("LP1: local river start plan (RIV1)") for x in lge)
          and me.side(cm.tac.plan["anchor"]) > me.hw and pa and pa["posture"] == "attack"
          and me.side(pa["anchor"]) < -me.hw, (ok, lge[-3:], pa))
finally:
    TER.LAST_MAP.pop(TMP, None)
    shutil.rmtree(TMP, ignore_errors=True)

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
