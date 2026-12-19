"""test_twai_vil4h.py - VIL4h: village defence follow-ups (twai_vildef; hooks in twai_village.groups,
twai_patharound._route, twai_vilsquare._plan/_orders, twai_relief2 and Tactician.retreat_point). Game test 07.12.
midday, session 20261207_114542 battle D: the AI defends the port village roman_minor_port_b (real map, 4 square
entries), VIL4e holds the street entries. (a) A1.3 stood 90 s alone in a street ("PA1: goes round A1.12 (own)");
(b) the quiet Southwest holder stood while the East holder fought exhausted; (c) the general stood on the capture
point while attacked; (d) the general never hammered over a free street. Types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_vil4h.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_patharound").PA1_TOWN_ON = False   # PA1T 19.12. pin: walking through own units in the village moves this chaotic proxy (map pick near-tie, the old PA1 control scene); test_twai_pa1t covers PA1T
__import__("twai_vilsquare").VIL4E_ORDER_ON = False   # VIL4e fix 08.12. pin: the lend scenes name the holder per entry by the old assignment; test_twai_vil4e_order measures the arrival order
import math
import os

import twai_patharound as PA
import twai_paths as P
import twai_tactics as T
import twai_vildef as VD
import twai_village as V
import twai_vilsquare as VS

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza                                            # (51, -169), the capture point of battle D
SW = ("A1.1", "A1.4", "A1.5", "A1.7", "A1.8")
SWITCHES = ("VIL4H_PATH_ON", "VIL4H_LEND_ON", "VIL4H_GENSIDE_ON", "VIL4H_ENDGAME_ON")


def unit(uid, x, z, men=150):
    gen = uid == "A1.1"
    typ = "Ita_Noble_Cav" if gen else ("Rom_General" if uid == "E1.1" else "Rom_Hastati")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ != "Rom_Hastati" else "inf",
            "x": float(x), "z": float(z), "bearing": 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": gen or uid == "E1.1", "gen_set": True, "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, x, z, (men or {}).get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, level="even", fat=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (300.0, -170.0)
    t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s["vil4e_latch"] = True                              # battle D: VIL4e held the square entries from 12:49
    s["mode"], s["ratio"] = "hold", 0.6                 # battle D: 38:62, VIL1 holds (no field fight)
    t.verdict.level = level
    t.verdict.update = lambda *a, **k: t.verdict.level   # the battle state under test stays as set
    fat = fat or {}
    t.fatigue.level = lambda uid, default=None: fat.get(uid, 0.0)
    return t


ENT = {x["name"]: x for x in VS.entries(T.Tactician(DB), scene(1, {}), {}, VM)}
SLOT = {k: x["slot"] for k, x in ENT.items()}


def out(p, name, k):
    x = ENT[name]
    return (p[0] + x["out"][0] * k, p[1] + x["out"][1] * k)


def base():
    """Five holders: four on the entries (VIL4e assigns them), one spare; the general at the capture point."""
    return {"A1.1": PZ, "A1.4": SLOT["East street"], "A1.5": SLOT["Northeast street"],
            "A1.8": SLOT["Northwest street"], "A1.7": SLOT["Southwest street"], "A1.9": (PZ[0] - 10, PZ[1] + 10)}


def run(t, pos, n=1, t0=20, move=None):
    st = None
    for i in range(n):
        if move:
            move(i, pos)
        st = scene(t0 + i, pos)
        t.step(st)
    return st


def boot(t, pos):
    """First tick with one far enemy only (VIL1 acts on a known enemy): VIL4e puts the holders on the entries; each
    holder then stands on its entry slot."""
    run(t, dict(pos, **{"E1.50": (PZ[0] + 600, PZ[1] - 400)}), 1, t0=10)
    by_e = {x["e"]: x for x in ENT.values()}
    for uid, e in V.state(t)["vil4e"]["hold"].items():
        pos[uid] = by_e[e]["slot"]


def groups(t):
    return {u: g for g in t.last_groups for u in g["units"]}


def holder_of(t, name):
    e = ENT[name]["e"]
    return next((u for u, x in V.state(t)["vil4e"]["hold"].items() if x == e), None)


def errors(lg):
    return [x for x in lg if "VIL4h: error" in x or "VIL1 error" in x or "H4: error" in x]


try:
    for k in SWITCHES:
        setattr(VD, k, True)
    # ---------------------------------------------------------------- (a) the street walk past own units
    lg = []
    t = tactician(lg)
    pos = base()
    boot(t, pos)
    pos.update({"A1.3": (137, -23), "A1.12": (97, -90),   # late from the north, A1.12 ahead on the same street
                "E1.9": (190, 20)})                         # E1.9 comes from the east (68 m)
    st = run(t, pos, 2)
    g3 = groups(t).get("A1.3")
    check("(a) A1.3 is a VIL1 reserve and its group units are in st['vil4h_through']",
          g3 is not None and g3["name"].startswith("VIL1 ") and "A1.3" in (st.get("vil4h_through") or ()),
          (g3 and g3["name"], st.get("vil4h_through")))
    goal = tuple(g3["to"]) if g3 and g3.get("to") else PZ

    class Ex:
        pass

    def pa(st, through):
        ex = Ex()
        ex.status = {}
        ex.speeds = {"A1.3": [3.2, 4.0]}
        s2 = dict(st, pa1_field=True)
        if through:
            s2["vil4h_through"] = ["A1.3"]
        else:
            s2.pop("vil4h_through", None)
        return PA.route(ex, st["by_id"]["A1.3"], {"group": g3}, goal, None, s2, [st["by_id"]["E1.9"]], move=True)

    check("(a) PA1: A1.3 walks its street straight to its square slot past the own A1.12 (battle D stall gone)",
          pa(st, True) is None, pa(st, True))
    check("(a) red row, the old rule: PA1 sends A1.3 to a side point 45 m beside A1.12 (it stood 90 s in battle D)",
          pa(st, False) not in (None, "hold"), pa(st, False))
    st_e = scene(30, dict(pos, **{"E1.9": (105, -68)}))
    ex = Ex()
    ex.status, ex.speeds = {}, {"A1.3": [3.2, 4.0]}
    r = PA.route(ex, st_e["by_id"]["A1.3"], {"group": g3}, goal, None,
                 dict(st_e, pa1_field=True, vil4h_through=["A1.3"]), [st_e["by_id"]["E1.9"]], move=True)
    check("(a) an enemy unit in the street still blocks (PA1 goes round it)", r is not None, r)

    # ---------------------------------------------------------------- (b) lend the quiet Southwest holder
    VD.VIL4H_ENDGAME_ON = False   # (b) and (c) alone; the hammer has its own rows below
    def lend_scene(fat_val=5.0, quiet=True, level="even"):
        lg = []
        t = tactician(lg, level, {})
        pos = base()
        pos.pop("A1.9")                                   # battle D: no free reserve ("no reliever free")
        boot(t, pos)
        pos.update({"E1.9": out(SLOT["East street"], "East street", 6),
                    "E1.2": out(SLOT["Northeast street"], "Northeast street", 6),
                    "E1.6": out(SLOT["Northwest street"], "Northwest street", 6)})
        east, sw, ne = holder_of(t, "East street"), holder_of(t, "Southwest street"), holder_of(t, "Northeast street")
        fat = {east: fat_val}
        t.fatigue.level = lambda uid, default=None: fat.get(uid, 0.0)
        if not quiet:
            pos["E1.30"] = out(SLOT["Southwest street"], "Southwest street", 80)
        return lg, t, pos, east, sw, ne

    lg, t, pos, east, sw, ne = lend_scene()
    run(t, pos, 8, t0=21)
    jobs = __import__("twai_relief2")._mem(t)["jobs"]
    check("(b) the exhausted East holder (fatigue 5, not clearly losing) asks for a relief (VIL4h trigger in H4)",
          any(x.startswith("H4: %s very tired (VIL4h)" % east) for x in lg), [x for x in lg if "H4" in x][:3])
    check("(b) the quiet Southwest holder is lent (no enemy within 100 m, none free or heading for it): an H4 Relief",
          any(x.startswith("VIL4h: %s holds the quiet Southwest street" % sw) for x in lg)
          and jobs.get(east, {}).get("rel") == sw and groups(t).get(sw, {}).get("name") == "Relief %s" % sw,
          ([x for x in lg if "VIL4h" in x][:3], jobs, groups(t).get(sw)))
    check("(b) VIL4e keeps the Southwest street for the lent holder (no refill, no 'is gone' line); the Northeast "
          "holder in melee is never lent", ne not in VD.mem(t)["lent"]
          and groups(t).get(ne, {}).get("name", "").startswith("VIL1 hold square")
          and holder_of(t, "Southwest street") == sw and not any("holder %s of the Southwest" % sw in x for x in lg),
          V.state(t)["vil4e"]["hold"])
    # the lender meets the enemy: the NR1 hand-over, the tired unit rests on the square ring
    pos[sw] = out(SLOT["East street"], "East street", 3)
    run(t, pos, 12, t0=40)
    ho = [x for x in lg if x.startswith("H4: %s handed over to %s" % (east, sw))]
    rp = t.retreat_point(scene(1, pos)["by_id"][east])
    run(t, pos, 4, t0=52)
    ge = groups(t).get(east, {})
    check("(b) hand-over by the NR1 rule; the tired unit pulls back (its Retreat group, VIL4e does not take it back "
          "into the fight) to the square ring 20 m from the capture point",
          bool(ho) and abs(V._d(rp, PZ) - VD.VIL4H_SIDE_M) < 1.0 and ge.get("name") == "Retreat %s" % east
          and V._d(tuple(ge.get("to") or (0, 0)), rp) < 3.0
          and not any(x.startswith("Retreat %s ended" % east) for x in lg),
          (ho, rp, ge, [x for x in lg if "H4" in x or "Retreat" in x][-3:]))
    # recall: an enemy comes to the Southwest street while the lender fights in the east; a late spare is there
    pos["E1.31"] = out(SLOT["Southwest street"], "Southwest street", 70)
    pos["A1.9"] = (PZ[0] - 10, PZ[1] + 10)               # two late spares: VIL4e fills the East entry (its
    pos["A1.10"] = (PZ[0] + 10, PZ[1] - 10)              # holder rests) and the recalled Southwest street
    run(t, pos, 3, t0=60)
    check("(b) recall in melee: logged, the Southwest street goes to the next free holder (VIL4e never pulls a unit "
          "out of melee)", any(x.startswith("VIL4h: %s recalled to the Southwest street" % sw) and "in melee" in x
                               for x in lg) and holder_of(t, "Southwest street") in ("A1.9", "A1.10"),
          ([x for x in lg if "VIL4h" in x][-3:], V.state(t)["vil4e"]["hold"]))

    lg, t, pos, east, sw, ne = lend_scene()
    run(t, pos, 8, t0=21)
    pos["E1.31"] = out(SLOT["Southwest street"], "Southwest street", 70)
    run(t, pos, 3, t0=30)
    gsw = groups(t).get(sw, {})
    check("(b) recall before the fight: the H4 job ends, the holder walks back to its Southwest slot",
          any("relief of %s by %s ended (VIL4h: recalled to the Southwest street" % (east, sw) in x for x in lg)
          and gsw.get("name", "").startswith("VIL1 hold square Southwest street") and gsw.get("task") == "move",
          ([x for x in lg if "VIL4h" in x or "relief of" in x][-4:], gsw.get("name")))

    lg, t, pos, east, sw, ne = lend_scene(quiet=False)
    run(t, pos, 8, t0=21)
    check("(b) an enemy 80 m from the Southwest slot: nobody is lent ('no reliever free')",
          not VD.mem(t)["lent"] and any(x.startswith("H4: %s very tired" % east) and "no reliever free" in x
                                        for x in lg), [x for x in lg if "H4" in x or "VIL4h" in x][:4])
    VD.VIL4H_LEND_ON = False
    lg, t, pos, east, sw, ne = lend_scene()
    run(t, pos, 8, t0=21)
    check("(b) switch off: the old H4 (a tired, not losing unit gets no relief, no loan, field retreat point)",
          not VD.mem(t)["lent"] and not any("very tired" in x for x in lg)
          and V._d(t.retreat_point(scene(1, pos)["by_id"][east]), PZ) != VD.VIL4H_SIDE_M)
    VD.VIL4H_LEND_ON = True

    # ---------------------------------------------------------------- (c) the general steps aside
    def gen_scene(enemy_at, waver=False):
        lg = []
        t = tactician(lg)
        pos = base()
        boot(t, pos)
        east = holder_of(t, "East street")
        if waver:   # the East holder wavers (H1 level 4): it may need his rally
            t.h1.level = lambda uid: 4 if uid == east else 1
        pos.update(enemy_at)
        run(t, pos, 2, t0=21)
        return lg, t, groups(t).get("A1.1")

    lg, t, g1 = gen_scene({"E1.5": (PZ[0] + 38, PZ[1] + 5)})
    p = tuple(g1["to"]) if g1 and g1.get("to") else None
    check("(c) an enemy 38 m east of the capture point: the general steps 20 m aside, away from it (logged)",
          p is not None and abs(V._d(p, PZ) - VD.VIL4H_SIDE_M) < 3.0 and V._d(p, (PZ[0] + 38, PZ[1] + 5)) > 50.0
          and any(x.startswith("VIL4h: general A1.1 steps to") for x in lg), (g1, [x for x in lg if "VIL4h" in x]))
    lg, t, g1 = gen_scene({"E1.5": (PZ[0] + 38, PZ[1] + 5)}, waver=True)
    p = tuple(g1["to"]) if g1 and g1.get("to") else None
    check("(c) the East holder in melee wavers: the side spot keeps it in his rally reach (70 m)",
          p is not None and V._d(p, SLOT["East street"]) <= VD.VIL4H_RALLY_M and V._d(p, PZ) < 25.0,
          (p, p and V._d(p, SLOT["East street"])))
    lg, t, g1 = gen_scene({"E1.5": (PZ[0] + 300, PZ[1])})
    check("(c) no enemy within 50 m: the general stays on the capture point (VIL4e as before)",
          g1 is not None and V._d(tuple(g1["to"]), PZ) < 3.0 and not any("steps to" in x for x in lg), g1)
    VD.VIL4H_GENSIDE_ON = False
    lg, t, g1 = gen_scene({"E1.5": (PZ[0] + 38, PZ[1] + 5)})
    check("(c) switch off: the general stays on the capture point while attacked (battle D)",
          g1 is not None and V._d(tuple(g1["to"]), PZ) < 3.0, g1)
    VD.VIL4H_GENSIDE_ON = True

    # ---------------------------------------------------------------- (d) the hammer over a free street
    VD.VIL4H_ENDGAME_ON = True
    import twai_vil5 as V5
    V5.VIL5_ON = False   # VIL5 (07.12.): the ride asks GRP1 (general >= 2.0, E1.2 here 1.97); (d) pins VIL4h's own rule
    def ham(level, crowd=0, free_enemy=False, n=2):
        lg = []
        t = tactician(lg, level)
        pos = base()
        boot(t, pos)
        pos["E1.2"] = out(SLOT["Northeast street"], "Northeast street", 6)       # bound with the NE holder
        for i in range(crowd):   # more enemies behind each target, at the Northeast and the Northwest street
            pos["E1.%d" % (20 + i)] = out(SLOT["Northeast street"], "Northeast street", 14 + 8 * i)
            pos["E1.%d" % (30 + i)] = out(SLOT["Northwest street"], "Northwest street", 16 + 8 * i)
        pos["E1.6"] = out(SLOT["Northwest street"], "Northwest street", 6)
        pos["E1.7"] = out(SLOT["Northwest street"], "Northwest street", 8)
        pos["E1.8"] = out(SLOT["Northwest street"], "Northwest street", 10)
        if free_enemy:
            pos["E1.40"] = (PZ[0] + 400, PZ[1] + 300)
        run(t, pos, n, t0=21)
        return lg, t, groups(t).get("A1.1"), pos

    lg, t, g1, pos = ham("even")
    check("(d) every enemy bound, E1.2 alone at the Northeast street: the general leaves via a free street "
          "(the Southwest or East one) and rides to its outer point",
          g1 is not None and g1["name"] == "VIL1 general out A1.1" and any(
              x.startswith("VIL4h: general A1.1 leaves the square via the free") and "hammers E1.2" in x for x in lg),
          (g1 and g1["name"], [x for x in lg if "VIL4h" in x]))
    pos["A1.1"] = tuple(g1["to"]) if g1 else PZ
    run(t, pos, 2, t0=40)
    g1 = groups(t).get("A1.1")
    check("(d) out of the square: he hammers E1.2 from its rear (attack_from rear)",
          g1 is not None and g1.get("task") == "attack" and g1.get("target") == "E1.2"
          and g1.get("attack_from") == "rear", g1)
    lg, t, g1, pos = ham("even", crowd=1)
    check("(d) battle D: another enemy stands 8 m behind each target (a bound one could break off): he stays",
          g1 is not None and not g1["name"].startswith("VIL1 general out") and not any("leaves the square" in x
                                                                                       for x in lg), g1)
    lg, t, g1, pos = ham("even", free_enemy=True)
    check("(d) not every enemy land unit is bound (a free one far out): he stays",
          g1 is not None and not g1["name"].startswith("VIL1 general out"), g1)
    lg, t, g1, pos = ham("critical", crowd=1)
    lg2, t2, g2, pos2 = ham("critical", crowd=2)
    check("(d) battle state critical ('being lost'): with one neighbour near the target he goes; battle D (critical, "
          "2+ other enemies within 40 m of every target at the fought streets) he stays",
          g1 is not None and g1["name"] == "VIL1 general out A1.1" and any("battle state critical" in x for x in lg)
          and g2 is not None and not g2["name"].startswith("VIL1 general out"), (g1, g2, [x for x in lg2 if "VIL4h" in x]))
    lg, t, g1, pos = ham("lost", crowd=2)
    check("(d) battle lost: crowd or not, he goes and hammers until the end",
          g1 is not None and g1["name"] == "VIL1 general out A1.1" and any("until the end" in x for x in lg),
          (g1, [x for x in lg if "VIL4h" in x]))
    pos["A1.1"] = tuple(g1["to"])
    run(t, pos, 1, t0=40)
    tid = (groups(t).get("A1.1") or {}).get("target")
    pos.pop(tid, None)
    run(t, pos, 2, t0=41)
    g1 = groups(t).get("A1.1")
    check("(d) lost: his target is gone, he hammers the next one",
          g1 is not None and g1.get("task") == "attack" and g1.get("target") not in (None, tid)
          and any("hammers the next one" in x for x in lg), (tid, g1))
    VD.VIL4H_ENDGAME_ON = False
    lg, t, g1, pos = ham("lost", crowd=2)
    check("(d) switch off: he never leaves the square (battle D)",
          g1 is not None and not g1["name"].startswith("VIL1 general out"), g1)
    VD.VIL4H_ENDGAME_ON = True
    V5.VIL5_ON = True

    # ---------------------------------------------------------------- guard: full step, switches on and off
    bad = []
    for on in (True, False):
        for k in SWITCHES:
            setattr(VD, k, on)
        for lvl in ("even", "critical", "lost"):
            lg = []
            t = tactician(lg, lvl, {"A1.4": 5.0})
            pos = dict(base(), **{"A1.3": (137, -23), "E1.9": out(SLOT["East street"], "East street", 6),
                                  "E1.2": out(SLOT["Northeast street"], "Northeast street", 6)})
            run(t, pos, 15)
            bad += errors(lg)
    for k in SWITCHES:
        setattr(VD, k, True)
    check("full Tactician.step, switches on and off, three battle states: no VIL4h / VIL1 / H4 error; switches "
          "default on", not bad and all(getattr(__import__("importlib").reload(VD), k) for k in SWITCHES), bad[:3])
except Exception as ex:  # noqa
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT vil4h: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
