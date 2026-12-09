"""test_twai_vil4e_fix3.py - VIL4e / VIL4h fix 09.12. (owner game test 20261209_010139 battle 1, the AI defends the
port village roman_minor_port_b, VIL4e holds the 4 street entries of the square; real map, types from twai_units.json):
(1) a 27-man town guard held the East street alone against a full unit: an entry whose arriving foe has over
    1 / VIL4E_FIT_K x its holder's power gets free foot beside the holder before contact (twai_vilsquare, VIL4E_HELP_ON);
(2) the H4 reliever A1.3 stood 10 min "PA1: goes round A1.1 (own)": in a VIL4e defence H4's foot relievers pass own
    units in PA1 (twai_vildef.through, VIL4H_RELIEF_PATH_ON);
(3) the Southwest holder (hastati) was never lent: foes already inside the square made its street "not quiet" by the
    race / far rules; now they count by the near rule only, and the lender says why it does not lend
    (twai_vildef.threat, VIL4H_INSIDE_ON);
(4) the reserve A1.2 left the Northwest fight for E1.2, which six own units already fought: an inside foe held by
    VIL4E_HELP_K x its power of own units in contact is no further reserve target (VIL4E_HELP_ON).
Start: python twai_dev\\tests\\test_twai_vil4e_fix3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_vilsquare").VIL4E_ORDER_ON = False   # pin as test_twai_vil4h: the lend scenes name the holder per entry by the old assignment; the arrival of (1) is set by hand
import os

import twai_paths as P
import twai_tactics as T
import twai_vildef as VD
import twai_village as V
import twai_vilsquare as VS

__import__("twai_rearguard").RG1_VIL_ON = False   # RG1 in the village takes free units as rear guards (test_twai_vilcity)
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza


def unit(uid, x, z, men=150):
    gen = uid in ("A1.1", "E1.1")
    typ = "Ita_Noble_Cav" if uid == "A1.1" else ("Rom_General" if uid == "E1.1" else "Rom_Hastati")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if gen else "inf",
            "x": float(x), "z": float(z), "bearing": 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": gen, "gen_set": True, "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, x, z, (men or {}).get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, fat=None):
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
    s["vil4e_latch"] = True
    s["mode"], s["ratio"] = "hold", 0.6
    t.verdict.level = "even"
    t.verdict.update = lambda *a, **k: t.verdict.level
    fat = fat or {}
    t.fatigue.level = lambda uid, default=None: fat.get(uid, 0.0)
    return t


ENT = {x["name"]: x for x in VS.entries(T.Tactician(DB), scene(1, {}), {}, VM)}
SLOT = {k: x["slot"] for k, x in ENT.items()}


def out(p, name, k):
    x = ENT[name]
    return (p[0] + x["out"][0] * k, p[1] + x["out"][1] * k)


def base():
    return {"A1.1": PZ, "A1.4": SLOT["East street"], "A1.5": SLOT["Northeast street"],
            "A1.8": SLOT["Northwest street"], "A1.7": SLOT["Southwest street"], "A1.9": (PZ[0] - 10, PZ[1] + 10)}


def run(t, pos, n=1, t0=20, men=None):
    st = None
    for i in range(n):
        st = scene(t0 + i, pos, men)
        t.step(st)
    return st


def boot(t, pos, men=None):
    run(t, dict(pos, **{"E1.50": (PZ[0] + 600, PZ[1] - 400)}), 1, t0=10, men=men)
    by_e = {x["e"]: x for x in ENT.values()}
    for uid, e in V.state(t)["vil4e"]["hold"].items():
        pos[uid] = by_e[e]["slot"]


def groups(t):
    return {u: g for g in t.last_groups for u in g["units"]}


def holder_of(t, name):
    e = ENT[name]["e"]
    return next((u for u, x in V.state(t)["vil4e"]["hold"].items() if x == e), None)


def errors(lg):
    return [x for x in lg if "error" in x and ("VIL4h" in x or "VIL4e" in x or "VIL1" in x or "H4" in x)]


# a point inside the square (within SB2_SQUARE_M of the capture point), 30+ m from every entry slot, far from the
# Southwest street (battle 1: E1.1, the enemy general, rode at (20, -148), 37 m from the capture point)
dx, dz = [sum(ENT[n]["out"][i] for n in ("Northwest street", "Northeast street")) for i in (0, 1)]
k = 40.0 / ((dx * dx + dz * dz) ** 0.5)
IN_PT = (PZ[0] + dx * k, PZ[1] + dz * k)
bad = []
try:
    check("setup: the inside point is within SB2_SQUARE_M of the capture point and over 30 m from every slot",
          V._d(IN_PT, PZ) <= __import__("twai_chokepick").SB2_SQUARE_M and min(V._d(IN_PT, p) for p in SLOT.values())
          > VD.VIL4H_SLOT_M, (IN_PT, [round(V._d(IN_PT, p)) for p in SLOT.values()]))
    # ---------------------------------------------------------------- (3) quiet street, foes inside the square
    lg = []
    t = tactician(lg)
    st = scene(30, dict(base(), **{"E1.1": IN_PT}))
    foes = [u for u in st["units"] if u["side"] == "E"]
    own = [u for u in st["units"] if u["side"] == "A"]
    x = ENT["Southwest street"]
    VS._mem(V.state(t))["on"] = True
    r_on = VD.threat(t, st, x, foes, own, 30, 15.0)
    VD.VIL4H_INSIDE_ON = False
    r_off = VD.threat(t, st, x, foes, own, 30, 15.0)
    VD.VIL4H_INSIDE_ON = True
    check("(3) the enemy general inside the square does not make the Southwest street busy (switch on)",
          r_on is None, r_on)
    check("(3) red row, switch off: the inside rider races the Southwest holder (the street was never lent)",
          r_off is not None and r_off[0]["id"] == "E1.1", r_off)
    near_pt = (x["slot"][0] - x["out"][0] * 10, x["slot"][1] - x["out"][1] * 10)   # 10 m inward from the slot
    st2 = scene(30, dict(base(), **{"E1.3": near_pt}))
    r2 = VD.threat(t, st2, x, [st2["by_id"]["E1.3"]], own, 30, 15.0)
    check("(3) the near rule stays: a foe inside the square 10 m from the Southwest slot makes it busy",
          r2 is not None and r2[0]["id"] == "E1.3" and "E1.3" in VD._inside(t, [st2["by_id"]["E1.3"]]), r2)
    st3 = scene(30, dict(base(), **{"E1.31": out(SLOT["Southwest street"], "Southwest street", 70)}))
    r3 = VD.threat(t, st3, x, [st3["by_id"]["E1.31"]], own, 30, 15.0)
    check("(3) a foe 70 m out on the Southwest street (outside the square) still makes it busy", r3 is not None, r3)

    def lend_scene(extra):
        lg = []
        t = tactician(lg)
        pos = base()
        pos.pop("A1.9")                                   # no free reserve: H4 finds no reliever
        boot(t, pos)
        pos.update({"E1.9": out(SLOT["East street"], "East street", 6),
                    "E1.2": out(SLOT["Northeast street"], "Northeast street", 6),
                    "E1.6": out(SLOT["Northwest street"], "Northwest street", 6)})
        pos.update(extra)
        east, sw = holder_of(t, "East street"), holder_of(t, "Southwest street")
        fat = {east: 5.0}
        t.fatigue.level = lambda uid, default=None: fat.get(uid, 0.0)
        return lg, t, pos, east, sw

    lg, t, pos, east, sw = lend_scene({"E1.1": IN_PT})
    run(t, pos, 8, t0=21)
    check("(3) with the enemy general inside the square the quiet Southwest holder is lent to the tired East holder",
          sw in VD.mem(t)["lent"] and any(x.startswith("VIL4h: %s holds the quiet Southwest street" % sw) for x in lg),
          ([x for x in lg if "VIL4h" in x or "H4" in x][:4], VD.mem(t)["lent"]))
    run(t, pos, 3, t0=29)
    check("(3) no flip: the same inside foe does not recall the lender on the next ticks",
          not any("recalled to the Southwest" in x for x in lg), [x for x in lg if "recalled" in x][:2])
    bad += errors(lg)
    VD.VIL4H_INSIDE_ON = False
    lg, t, pos, east, sw = lend_scene({"E1.1": IN_PT})
    run(t, pos, 8, t0=21)
    VD.VIL4H_INSIDE_ON = True
    check("(3) red row, switch off: nobody is lent (the battle 1 behaviour), no skip line",
          not VD.mem(t)["lent"] and not any("is not lent" in x for x in lg), [x for x in lg if "VIL4h" in x][:3])
    lg, t, pos, east, sw = lend_scene({"E1.30": out(SLOT["Southwest street"], "Southwest street", 80)})
    run(t, pos, 8, t0=21)
    said = [x for x in lg if x.startswith("VIL4h: %s is not lent from the Southwest street (not quiet: E1.30" % sw)]
    check("(3) a foe 80 m out on the street: not lent, the lender says why once", not VD.mem(t)["lent"] and
          len(said) == 1, ([x for x in lg if "VIL4h" in x][:3], VD.mem(t)["lent"]))
    bad += errors(lg)

    # ---------------------------------------------------------------- (2) H4 relievers walk their street (PA1)
    lg = []
    t = tactician(lg)
    VS._mem(V.state(t))["on"] = True
    jobs = __import__("twai_relief2")._mem(t)["jobs"]
    jobs.update({"A1.7": {"rel": "A1.3", "foe": "E1.15", "t0": 1, "cav": False},
                 "A1.5": {"rel": "A1.20", "foe": "E1.12", "t0": 1, "cav": True}})
    st = {"units": []}
    VD.through(t, st, [{"units": ["A1.8"]}])
    check("(2) the H4 foot reliever A1.3 passes own units in PA1 (st['vil4h_through'])",
          "A1.3" in st["vil4h_through"] and "A1.8" in st["vil4h_through"], st.get("vil4h_through"))
    check("(2) a cavalry reliever is not added (its rear ride has its own path)", "A1.20" not in st["vil4h_through"],
          st.get("vil4h_through"))
    VD.VIL4H_RELIEF_PATH_ON = False
    st = {"units": []}
    VD.through(t, st, [{"units": ["A1.8"]}])
    VD.VIL4H_RELIEF_PATH_ON = True
    check("(2) switch off: only the VIL1 group units (old rule)", st["vil4h_through"] == ["A1.8"], st)
    t.battle = dict(t.battle, ai="attacker")
    st = {"units": []}
    VD.through(t, st, [{"units": ["A1.8"]}])
    check("(2) not a VIL4e defence: the reliever is not added", st["vil4h_through"] == ["A1.8"], st)

    # ---------------------------------------------------------------- (4) and (1): the help book
    lg = []
    t = tactician(lg)
    s = V.state(t)
    cm = V._contact()
    e2 = (PZ[0], PZ[1] - 20)
    pos = {"A1.1": (PZ[0] - 30, PZ[1]), "E1.2": e2, "A1.20": (e2[0] + 3, e2[1]), "A1.21": (e2[0] - 3, e2[1]),
           "A1.22": (e2[0], e2[1] + 3), "A1.10": SLOT["East street"], "A1.9": (PZ[0] - 10, PZ[1] + 10),
           "E1.4": out(SLOT["East street"], "East street", 60)}
    st = scene(40, pos, {"A1.10": 27})
    by = st["by_id"]
    t.own = lambda st_: [u for u in st_["units"] if u["side"] == "A"]
    foes = [u for u in st["units"] if u["side"] == "E"]
    east = ENT["East street"]
    v = VS._mem(s)
    v["who"], v["times"] = {east["e"]: "E1.4"}, {east["e"]: 32.0}
    hp = VS._help(t, st, s, foes, [by["A1.10"]], [by["A1.9"]], {"A1.10": east["e"]}, list(ENT.values()), {})
    check("(4) E1.2 inside, fought by three full own units: held (no further reserve goes there)",
          hp is not None and VS._held(hp, by["E1.2"]), hp and hp["on"].get("E1.2"))
    st_b = scene(40, {"E1.2": e2, "A1.20": (e2[0] + 3, e2[1])}, {"A1.20": 27})
    hp_b = VS._help(t, st_b, s, [st_b["by_id"]["E1.2"]], [], [], {}, list(ENT.values()), {})
    check("(4) E1.2 fought by one 27-man unit only: not held (the reserve still goes)",
          hp_b is not None and not VS._held(hp_b, st_b["by_id"]["E1.2"]), hp_b and hp_b["on"])
    n = VS._need(hp, by["A1.9"])
    check("(1) the 27-man East holder against the arriving full E1.4 (32 s): the East street needs a unit beside it",
          n is not None and n["x"]["e"] == east["e"] and n["slot"], hp and hp["need"])
    st_f = scene(40, pos)
    hp_f = VS._help(t, st_f, s, [u for u in st_f["units"] if u["side"] == "E"], [st_f["by_id"]["A1.10"]], [],
                    {"A1.10": east["e"]}, list(ENT.values()), {})
    check("(1) a full holder of the same type fits: no need", hp_f is not None and not hp_f["need"], hp_f and
          hp_f["need"])
    v["times"] = {east["e"]: 60.0}
    hp_l = VS._help(t, st, s, foes, [by["A1.10"]], [], {"A1.10": east["e"]}, list(ENT.values()), {})
    check("(1) his arrival later than VIL4E_FIT_S (60 s): no need yet", hp_l is not None and not hp_l["need"],
          hp_l and hp_l["need"])
    outg, used = [], set()
    VS._to_slot(t, s, VM, outg, used, by["A1.9"], n, hp, 40)
    g = outg[0] if outg else {}
    check("(1) the helper walks beside the East holder: 'VIL1 reserve A1.9 at East street', within 20 m of the slot,"
          " logged", g.get("name") == "VIL1 reserve A1.9 at East street" and g.get("task") == "move"
          and V._d(tuple(g.get("to") or (0, 0)), east["slot"]) <= 20.0
          and any(x.startswith("VIL4e: A1.9 joins the holder of the East street: E1.4 arrives") for x in lg),
          (g, [x for x in lg if "VIL4e" in x][-2:]))

    # ---------------------------------------------------------------- (4) full Tactician.step: the reserve's target
    def fight_scene():
        lg = []
        t = tactician(lg)
        pos = base()
        boot(t, pos)
        nw = holder_of(t, "Northwest street")
        e2 = (PZ[0] + 5, PZ[1] - 25)
        pos.update({"E1.2": e2, "A1.20": (e2[0] + 4, e2[1]), "A1.21": (e2[0] - 4, e2[1]), "A1.22": (e2[0], e2[1] - 4),
                    "E1.7": out(SLOT["Northwest street"], "Northwest street", 4)})
        pos["A1.9"] = (PZ[0] + 15, PZ[1] - 10)   # E1.2 is its nearest foe (battle 1: A1.2 picked E1.2)
        return lg, t, pos, nw

    lg, t, pos, nw = fight_scene()
    run(t, pos, 3, t0=21, men={nw: 27})
    g9 = groups(t).get("A1.9", {})
    check("(4) full step: the free reserve goes to the Northwest fight (27-man holder vs E1.7), not to E1.2 that three "
          "own units already fight", g9.get("name") == "VIL1 reserve A1.9 on E1.7", (g9.get("name"),
                                                                                     groups(t).get(nw, {}).get("name")))
    bad += errors(lg)
    VS.VIL4E_HELP_ON = False
    lg, t, pos, nw = fight_scene()
    run(t, pos, 3, t0=21, men={nw: 27})
    VS.VIL4E_HELP_ON = True
    g9 = groups(t).get("A1.9", {})
    check("(4) red row, switch off: the reserve takes the nearest inside foe E1.2 (battle 1: A1.2 walked east)",
          g9.get("name") == "VIL1 reserve A1.9 on E1.2", g9.get("name"))
    bad += errors(lg)
    check("no VIL4e / VIL4h / VIL1 / H4 error line in the step scenes; switches default on",
          not bad and VS.VIL4E_HELP_ON and VD.VIL4H_INSIDE_ON and VD.VIL4H_RELIEF_PATH_ON, bad[:3])
except Exception as ex:  # noqa
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT vil4e_fix3: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
